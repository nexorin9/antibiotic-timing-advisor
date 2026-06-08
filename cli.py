"""
Antibiotic-Timing-Advisor CLI - 围手术期抗生素给药时机分析工具
Click CLI 主入口
"""
import os
import sys
import click
from pathlib import Path
from datetime import datetime
from typing import Optional

# 添加项目根目录到 path
PROJECT_ROOT = Path(__file__).parent.absolute()
sys.path.insert(0, str(PROJECT_ROOT))

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich.box import DOUBLE

from src.database import init_database, get_session, create_tables, get_database_path
from src.models import Surgery, PharmacyRecord, DeviationRecord, CorrelationRecord
from src.config import ConfigManager, get_config_manager, lazy_config
from src.logger import setup_logger, configure_cli_logging, get_logger

# Box style constant
DOUBLE_BOX = DOUBLE

console = Console()


# ============================================================================
# 全局选项
# ============================================================================

def option_data_dir(f):
    """数据目录选项"""
    return click.option(
        '--data-dir',
        type=click.Path(),
        default=None,
        help='数据文件目录路径'
    )(f)


def option_db_path(f):
    """数据库路径选项"""
    return click.option(
        '--db-path',
        type=click.Path(),
        default=None,
        help='SQLite 数据库文件路径'
    )(f)


def option_verbose(f):
    """详细输出选项"""
    return click.option(
        '--verbose',
        '-v',
        is_flag=True,
        help='显示详细调试信息'
    )(f)


def option_quiet(f):
    """静默输出选项"""
    return click.option(
        '--quiet',
        '-q',
        is_flag=True,
        help='静默模式，只显示警告和错误'
    )(f)


# ============================================================================
# 辅助函数
# ============================================================================

def get_data_dir(ctx):
    """获取数据目录"""
    if ctx.params.get('data_dir'):
        return Path(ctx.params['data_dir'])
    # 尝试从配置文件获取
    try:
        cfg = lazy_config()
        return Path(cfg.data_dir)
    except Exception:
        pass
    # 默认使用项目目录下的 data/
    return PROJECT_ROOT / 'data'


def get_db_path(ctx):
    """获取数据库路径"""
    if ctx.params.get('db_path'):
        return ctx.params['db_path']
    # 尝试从配置文件获取
    try:
        cfg = lazy_config()
        return cfg.db_path
    except Exception:
        pass
    return str(get_database_path())


def init_db_session(db_path: str, verbose: bool = False):
    """初始化数据库并获取 session"""
    init_database(db_path, echo=verbose)
    create_tables()
    return get_session()


def load_csv_with_progress(adapter_class, filepath: Path, session, progress: Progress, task_id, verbose: bool = False):
    """通用 CSV 加载函数，带进度条"""
    if not filepath.exists():
        raise FileNotFoundError(f"文件不存在: {filepath}")

    adapter = adapter_class()
    records = adapter.load_from_csv(str(filepath))

    with progress:
        progress.update(task_id, completed=100, total=100)
        console.print(f"  [green]✓[/green] 加载了 {len(records)} 条记录")

    return records


# ============================================================================
# CLI 命令组
# ============================================================================

@click.group()
@click.version_option(version='0.1.0', prog_name='antibiotic-timing-advisor')
def cli():
    """
    围手术期抗生素给药时机分析工具 (Antibiotic-Timing-Advisor)

    将 HIS 手术排班与药房发药记录关联，检测切皮前抗生素给药时机偏差，
    生成合规性报告和提醒卡片。
    """
    pass


# ============================================================================
# load-his 命令
# ============================================================================

@cli.command('load-his')
@option_data_dir
@option_db_path
@option_verbose
@option_quiet
@click.option('--his-path', type=click.Path(exists=True), help='HIS 手术数据 CSV 文件路径')
def load_his(data_dir, db_path, verbose, quiet, his_path):
    """
    单独加载 HIS 手术数据

    示例:
        antibiotic-advisor load-his --his-path ./data/his_surgeries.csv
        antibiotic-advisor load-his --data-dir ./data
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info("开始执行: load-his 命令")

    try:
        cfg = lazy_config()
        # 确定 HIS 文件路径
        if his_path:
            his_file = Path(his_path)
        else:
            if data_dir:
                his_file = Path(data_dir) / 'his_surgeries.csv'
            else:
                his_file = Path(cfg.his_path) if cfg.his_path else PROJECT_ROOT / 'data' / 'his_surgeries.csv'

        if not his_file.exists():
            console.print(f"[red]错误:[/red] HIS 文件不存在: {his_file}")
            sys.exit(1)

        console.print(f"\n[cyan]正在加载 HIS 手术数据...[/cyan]")
        console.print(f"  文件: {his_file}")

        if db_path:
            db = db_path
        else:
            db = cfg.db_path if cfg.db_path else str(get_database_path())
        session = init_db_session(db, verbose)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            task = progress.add_task("[cyan]加载 HIS 数据...", total=100)

            from src.adapters.his_adapter import HisAdapter
            adapter = HisAdapter()
            records = adapter.load_from_csv(str(his_file))

            for i, record in enumerate(records):
                session.add(record)
                if (i + 1) % 100 == 0:
                    progress.update(task, advance=len(records) / 10)

            session.commit()

            progress.update(task, completed=100)

        console.print(f"\n[green]✓[/green] 成功加载 {len(records)} 条 HIS 手术记录")
        logger.info(f"load-his 命令执行完成: 加载 {len(records)} 条记录")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"load-his 命令执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            session.close()
        except:
            pass
        logger.info("="*60)


# ============================================================================
# load-pharmacy 命令
# ============================================================================

@cli.command('load-pharmacy')
@option_data_dir
@option_db_path
@option_verbose
@option_quiet
@click.option('--pharmacy-path', type=click.Path(exists=True), help='药房发药数据 CSV 文件路径')
def load_pharmacy(data_dir, db_path, verbose, quiet, pharmacy_path):
    """
    单独加载药房发药数据

    示例:
        antibiotic-advisor load-pharmacy --pharmacy-path ./data/pharmacy_records.csv
        antibiotic-advisor load-pharmacy --data-dir ./data
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info("开始执行: load-pharmacy 命令")

    try:
        cfg = lazy_config()
        # 确定药房文件路径
        if pharmacy_path:
            pharmacy_file = Path(pharmacy_path)
        else:
            if data_dir:
                pharmacy_file = Path(data_dir) / 'pharmacy_records.csv'
            else:
                pharmacy_file = Path(cfg.pharmacy_path) if cfg.pharmacy_path else PROJECT_ROOT / 'data' / 'pharmacy_records.csv'

        if not pharmacy_file.exists():
            console.print(f"[red]错误:[/red] 药房文件不存在: {pharmacy_file}")
            sys.exit(1)

        console.print(f"\n[cyan]正在加载药房发药数据...[/cyan]")
        console.print(f"  文件: {pharmacy_file}")

        if db_path:
            db = db_path
        else:
            db = cfg.db_path if cfg.db_path else str(get_database_path())
        session = init_db_session(db, verbose)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            task = progress.add_task("[cyan]加载药房数据...", total=100)

            from src.adapters.pharmacy_adapter import PharmacyAdapter
            adapter = PharmacyAdapter()
            records = adapter.load_from_csv(str(pharmacy_file))

            # 统计抗生素记录数
            antibiotic_count = sum(1 for r in records if r.is_prophylactic_antibiotic)

            for i, record in enumerate(records):
                session.add(record)
                if (i + 1) % 100 == 0:
                    progress.update(task, advance=len(records) / 10)

            session.commit()

            progress.update(task, completed=100)

        console.print(f"\n[green]✓[/green] 成功加载 {len(records)} 条发药记录")
        console.print(f"  其中预防性抗生素: {antibiotic_count} 条")
        logger.info(f"load-pharmacy 命令执行完成: 加载 {len(records)} 条记录, 其中预防性抗生素 {antibiotic_count} 条")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"load-pharmacy 命令执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            session.close()
        except:
            pass
        logger.info("="*60)


# ============================================================================
# run 命令 - 运行全流程
# ============================================================================

@cli.command('run')
@option_data_dir
@option_db_path
@option_verbose
@option_quiet
@click.option('--his-path', type=click.Path(exists=True), help='HIS 手术数据 CSV 文件路径')
@click.option('--pharmacy-path', type=click.Path(exists=True), help='药房发药数据 CSV 文件路径')
@click.option('--skip-reminder', is_flag=True, help='跳过 LLM 提醒生成')
@click.option('--output-dir', type=click.Path(), default=None, help='报告输出目录')
def run(data_dir, db_path, verbose, quiet, his_path, pharmacy_path, skip_reminder, output_dir):
    """
    运行全流程分析

    步骤: HIS加载 → 药房加载 → 关联 → 偏差检测 → 提醒生成 → 报告

    示例:
        antibiotic-advisor run
        antibiotic-advisor run --his-path ./data/his.csv --pharmacy-path ./data/pharmacy.csv
        antibiotic-advisor run --verbose
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info("开始执行: run 命令 (全流程)")

    try:
        # 从配置获取默认值
        cfg = lazy_config()

        # 确定文件路径
        if his_path:
            his_file = Path(his_path)
        elif data_dir:
            his_file = Path(data_dir) / 'his_surgeries.csv'
        else:
            his_file = Path(cfg.his_path) if cfg.his_path else PROJECT_ROOT / 'data' / 'his_surgeries.csv'

        if pharmacy_path:
            pharmacy_file = Path(pharmacy_path)
        elif data_dir:
            pharmacy_file = Path(data_dir) / 'pharmacy_records.csv'
        else:
            pharmacy_file = Path(cfg.pharmacy_path) if cfg.pharmacy_path else PROJECT_ROOT / 'data' / 'pharmacy_records.csv'

        # 检查文件
        if not his_file.exists():
            console.print(f"[red]错误:[/red] HIS 文件不存在: {his_file}")
            sys.exit(1)
        if not pharmacy_file.exists():
            console.print(f"[red]错误:[/red] 药房文件不存在: {pharmacy_file}")
            sys.exit(1)

        console.print(Panel("[bold cyan]围手术期抗生素给药时机分析工具[/bold cyan]\n"
                          "全流程执行", border_style="cyan"))

        # 确定数据库路径
        if db_path:
            db = db_path
        else:
            db = cfg.db_path if cfg.db_path else str(get_database_path())
        session = init_db_session(db, verbose)

        steps = [
            ("[1/6] 加载 HIS 手术数据", "加载手术记录到数据库"),
            ("[2/6] 加载药房发药数据", "加载发药记录到数据库"),
            ("[3/6] 运行数据关联引擎", "匹配手术与抗生素给药记录"),
            ("[4/6] 检测给药时机偏差", "计算并标记偏差记录"),
            ("[5/6] 生成提醒卡片", "LLM 或模板生成提醒"),
            ("[6/6] 生成分析报告", "Rich CLI 和 HTML 报告"),
        ]

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            tasks = {step[0]: progress.add_task(step[0], total=100) for step in steps}

            # Step 1: 加载 HIS 数据
            from src.adapters.his_adapter import HisAdapter
            progress.update(tasks[steps[0][0]], description=f"{steps[0][0]} - 读取文件...")
            his_adapter = HisAdapter()
            his_records = his_adapter.load_from_csv(str(his_file))

            progress.update(tasks[steps[0][0]], description=f"{steps[0][0]} - 写入数据库...")
            for record in his_records:
                session.add(record)
            session.commit()
            progress.update(tasks[steps[0][0]], completed=100)
            console.print(f"  [green]✓[/green] 加载 {len(his_records)} 条 HIS 手术记录")

            # Step 2: 加载药房数据
            from src.adapters.pharmacy_adapter import PharmacyAdapter
            progress.update(tasks[steps[1][0]], description=f"{steps[1][0]} - 读取文件...")
            pharmacy_adapter = PharmacyAdapter()
            pharmacy_records = pharmacy_adapter.load_from_csv(str(pharmacy_file))

            progress.update(tasks[steps[1][0]], description=f"{steps[1][0]} - 写入数据库...")
            antibiotic_count = 0
            for record in pharmacy_records:
                session.add(record)
                if record.is_prophylactic_antibiotic:
                    antibiotic_count += 1
            session.commit()
            progress.update(tasks[steps[1][0]], completed=100)
            console.print(f"  [green]✓[/green] 加载 {len(pharmacy_records)} 条发药记录 (预防性抗生素: {antibiotic_count})")

            # Step 3: 关联引擎
            from src.correlation_engine import CorrelationEngine
            progress.update(tasks[steps[2][0]], description=f"{steps[2][0]} - 查询数据...")
            surgeries = session.query(Surgery).all()
            pharmacy_all = session.query(PharmacyRecord).all()

            progress.update(tasks[steps[2][0]], description=f"{steps[2][0]} - 运行关联...")
            engine = CorrelationEngine(time_window_hours=cfg.time_window_hours)
            correlations = engine.correlate(surgeries, pharmacy_all)
            engine.save_to_database(session)

            progress.update(tasks[steps[2][0]], completed=100)
            stats = engine.get_stats()
            console.print(f"  [green]✓[/green] 关联完成: 匹配 {stats['matched']} 条, 未匹配 {stats['unmatched']} 条")

            # Step 4: 偏差检测
            from src.deviation_detector import DeviationDetector
            progress.update(tasks[steps[3][0]], description=f"{steps[3][0]} - 检测偏差...")

            # 重新查询关联结果
            corr_records = session.query(CorrelationRecord).all()
            detector = DeviationDetector()

            deviation_count = 0
            for corr in corr_records:
                deviation = detector.detect_deviation(corr)
                if deviation:
                    session.add(deviation)
                    deviation_count += 1
            session.commit()

            progress.update(tasks[steps[3][0]], completed=100)
            console.print(f"  [green]✓[/green] 检测到 {deviation_count} 条偏差记录")

            # Step 5: 提醒生成
            if not skip_reminder:
                from src.llm_notifier import LLMNotifier
                progress.update(tasks[steps[4][0]], description=f"{steps[4][0]} - 生成提醒...")

                deviations = session.query(DeviationRecord).filter(
                    DeviationRecord.deviation_type != 'compliant'
                ).all()

                if deviations:
                    notifier = LLMNotifier(session=session)
                    reminders = notifier.generate_batch(deviations)

                    progress.update(tasks[steps[4][0]], completed=100)
                    console.print(f"  [green]✓[/green] 生成 {len(reminders)} 条提醒卡片")
                else:
                    progress.update(tasks[steps[4][0]], completed=100)
                    console.print(f"  [green]✓[/green] 无需生成提醒（全部合规）")
            else:
                progress.update(tasks[steps[4][0]], completed=100)
                console.print(f"  [yellow]○[/yellow] 已跳过提醒生成")

            # Step 6: 报告
            progress.update(tasks[steps[5][0]], description=f"{steps[5][0]} - 生成报告...")

            all_deviations = session.query(DeviationRecord).all()
            all_surgeries = session.query(Surgery).all()

            # Rich CLI 报告
            from src.reports.rich_reporter import RichReporter
            reporter = RichReporter()
            console.print("\n")
            reporter.report_full(all_deviations, all_surgeries)

            # HTML 报告
            output = Path(output_dir) if output_dir else PROJECT_ROOT
            html_output = output / 'dashboard.html'

            from src.reports.html_reporter import HtmlReporter
            html_reporter = HtmlReporter()
            html_reporter.generate_dashboard(all_deviations, all_surgeries, str(html_output))

            progress.update(tasks[steps[5][0]], completed=100)
            console.print(f"\n[green]✓[/green] HTML 报告已生成: {html_output}")

        console.print("\n[bold green]全流程执行完成![/bold green]")
        logger.info("run 命令 (全流程) 执行完成")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"run 命令 (全流程) 执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            session.close()
        except:
            pass
        logger.info("="*60)


# ============================================================================
# report 命令 - 只生成报告
# ============================================================================

@cli.command('report')
@option_db_path
@option_verbose
@option_quiet
@click.option('--output-dir', type=click.Path(), default=None, help='报告输出目录')
@click.option('--format', 'report_format', type=click.Choice(['rich', 'html', 'both']), default='both', help='报告格式')
def report(db_path, verbose, quiet, output_dir, report_format):
    """
    只生成报告（使用已有数据）

    示例:
        antibiotic-advisor report
        antibiotic-advisor report --format rich
        antibiotic-advisor report --format html --output-dir ./output
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info("开始执行: report 命令")

    try:
        cfg = lazy_config()
        console.print(f"\n[cyan]正在读取偏差数据...[/cyan]")

        # 确定数据库路径
        if db_path:
            db = db_path
        else:
            db = cfg.db_path if cfg.db_path else str(get_database_path())
        init_database(db, echo=verbose)

        session = get_session()

        # 查询数据
        deviations = session.query(DeviationRecord).all()
        surgeries = session.query(Surgery).all()

        if not deviations and not surgeries:
            console.print("[yellow]警告:[/yellow] 数据库中没有数据，请先运行 'run' 命令")
            sys.exit(1)

        console.print(f"读取到 {len(surgeries)} 条手术记录, {len(deviations)} 条偏差记录")

        # Rich CLI 报告
        if report_format in ('rich', 'both'):
            console.print("\n")
            from src.reports.rich_reporter import RichReporter
            reporter = RichReporter()
            reporter.report_full(deviations, surgeries)

        # HTML 报告
        if report_format in ('html', 'both'):
            output = Path(output_dir) if output_dir else PROJECT_ROOT
            html_output = output / 'dashboard.html'

            from src.reports.html_reporter import HtmlReporter
            html_reporter = HtmlReporter()
            html_reporter.generate_dashboard(deviations, surgeries, str(html_output))

            console.print(f"\n[green]✓[/green] HTML 报告已生成: {html_output}")

        console.print("\n[bold green]报告生成完成![/bold green]")
        logger.info(f"report 命令执行完成: 生成 {report_format} 格式报告")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"report 命令执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            session.close()
        except:
            pass
        logger.info("="*60)


# ============================================================================
# config 命令 - 配置管理
# ============================================================================

@cli.command('config')
@option_db_path
@option_verbose
@option_quiet
@click.option('--set', 'set_value', required=False, help='设置配置项 (格式: key=value)')
@click.option('--get', 'get_value', required=False, help='获取配置项值 (格式: key)')
@click.option('--list', 'list_all', is_flag=True, help='列出所有配置项')
@click.option('--interactive', 'interactive', is_flag=True, help='交互式配置向导')
def config(db_path, verbose, quiet, set_value, get_value, list_all, interactive):
    """
    配置管理命令

    示例:
        antibiotic-advisor config
        antibiotic-advisor config --list
        antibiotic-advisor config --set data_sources.his_path=/path/to/his.csv
        antibiotic-advisor config --get data_sources.his_path
        antibiotic-advisor config --interactive
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info("开始执行: config 命令")

    try:
        manager = get_config_manager(str(PROJECT_ROOT))
        manager.load(validate=False)

        action = 'set' if set_value else ('get' if get_value else ('interactive' if interactive else ('list' if list_all else 'show')))

        if action == 'interactive':
            from scripts.config_wizard import ConfigWizard
            wizard = ConfigWizard(manager, console)
            wizard.run()
            logger.info("config 命令执行完成: 交互式配置")
            return

        if action == 'get':
            if not get_value:
                console.print("[red]错误:[/red] 请提供要获取的配置项路径")
                sys.exit(1)
            value = manager.get(get_value)
            if value is None:
                console.print(f"[yellow]警告:[/yellow] 配置项 '{get_value}' 不存在")
            else:
                console.print(f"[cyan]{get_value}[/cyan] = [white]{value}[/white]")
            logger.info(f"config 命令执行完成: 获取 {get_value} = {value}")
            return

        if action in ('list', 'show'):
            cfg = manager.get_config()

            # 显示配置
            table = Table(title="当前配置", box=DOUBLE_BOX)
            table.add_column("配置项", style="cyan")
            table.add_column("值", style="white")

            # data_sources
            table.add_row("[data_sources]", "")
            table.add_row("  his_path", cfg.data_sources.his_path)
            table.add_row("  pharmacy_path", cfg.data_sources.pharmacy_path)
            table.add_row("  data_dir", cfg.data_sources.data_dir)

            # database
            table.add_row("[database]", "")
            table.add_row("  path", cfg.database.path)
            table.add_row("  echo", str(cfg.database.echo))

            # thresholds
            table.add_row("[thresholds]", "")
            table.add_row("  early_minutes", str(cfg.thresholds.early_minutes))
            table.add_row("  late_minutes", str(cfg.thresholds.late_minutes))
            table.add_row("  time_window_hours", str(cfg.thresholds.time_window_hours))

            # llm
            table.add_row("[llm]", "")
            api_key_display = cfg.llm.api_key[:10] + "..." if cfg.llm.api_key else "(未设置)"
            anthropic_key_display = cfg.llm.api_key_anthropic[:10] + "..." if cfg.llm.api_key_anthropic else "(未设置)"
            table.add_row("  api_key (OpenAI)", api_key_display)
            table.add_row("  api_key (Anthropic)", anthropic_key_display)
            table.add_row("  model", cfg.llm.model)
            table.add_row("  temperature", str(cfg.llm.temperature))

            # logging
            table.add_row("[logging]", "")
            table.add_row("  level", cfg.logging.level)
            table.add_row("  log_dir", cfg.logging.log_dir)

            console.print(table)
            console.print(f"\n配置文件: {manager._config._config_file_path}")
            console.print("提示: 使用环境变量覆盖配置 (ATA_DATA_SOURCES_HIS_PATH, OPENAI_API_KEY 等)")

        elif action == 'set':
            if not set_value:
                console.print("[red]错误:[/red] 请提供要设置的配置项 (格式: key.subkey=value)")
                sys.exit(1)

            if '=' not in set_value:
                console.print("[red]错误:[/red] 配置项格式错误，请使用 key.subkey=value 格式")
                sys.exit(1)

            key_path, value = set_value.split('=', 1)
            key_path = key_path.strip()
            value = value.strip()

            # 类型转换
            type_hints = {
                'database.echo': bool,
                'thresholds.early_minutes': int,
                'thresholds.late_minutes': int,
                'thresholds.time_window_hours': int,
                'llm.temperature': float,
                'llm.max_tokens': int,
                'logging.max_bytes': int,
                'logging.backup_count': int,
            }
            if key_path in type_hints:
                try:
                    value = type_hints[key_path](value)
                except (ValueError, TypeError) as e:
                    console.print(f"[red]错误:[/red] 值类型不正确: {e}")
                    sys.exit(1)

            manager.set(key_path, value)
            manager.save()

            console.print(f"[green]✓[/green] 已设置 {key_path} = {value}")
            console.print("提示: 运行 'antibiotic-advisor config --list' 查看更新后的配置")
            logger.info(f"config 命令执行完成: 设置 {key_path} = {value}")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"config 命令执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        logger.info("="*60)


# 导入需要的模块
from rich.panel import Panel
from src.deviation_detector import DeviationDetector


# ============================================================================
# export 命令组 - 导出报告
# ============================================================================

@cli.command('export')
@option_db_path
@option_verbose
@option_quiet
@click.option('--format', 'export_format', type=click.Choice(['pdf', 'csv', 'all']), default='all', help='导出格式')
@click.option('--output-dir', type=click.Path(), default=None, help='输出目录')
@click.option('--dept-stats', is_flag=True, help='导出科室统计CSV')
@click.option('--deviations', is_flag=True, help='导出偏差明细CSV')
def export(db_path, verbose, quiet, export_format, output_dir, dept_stats, deviations):
    """
    导出报告（PDF、科室统计CSV、偏差明细CSV）

    示例:
        antibiotic-advisor export
        antibiotic-advisor export --format pdf
        antibiotic-advisor export --dept-stats --deviations
        antibiotic-advisor export --format csv --output-dir ./exports
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info("开始执行: export 命令")

    try:
        cfg = lazy_config()
        console.print(f"\n[cyan]正在读取数据...[/cyan]")

        # 确定数据库路径
        if db_path:
            db = db_path
        else:
            db = cfg.db_path if cfg.db_path else str(get_database_path())
        init_database(db, echo=verbose)

        session = get_session()

        # 查询数据
        deviations_records = session.query(DeviationRecord).all()
        surgeries = session.query(Surgery).all()

        if not deviations_records and not surgeries:
            console.print("[yellow]警告:[/yellow] 数据库中没有数据，请先运行 'run' 命令")
            sys.exit(1)

        console.print(f"读取到 {len(surgeries)} 条手术记录, {len(deviations_records)} 条偏差记录")

        # 确定输出目录
        output = Path(output_dir) if output_dir else PROJECT_ROOT

        from src.reports.html_reporter import HtmlReporter
        from src.analytics import Analytics

        reporter = HtmlReporter()

        # 生成HTML（用于PDF导出）
        html_output = output / 'dashboard.html'
        html_reporter = HtmlReporter()
        html_reporter.generate_dashboard(deviations_records, surgeries, str(html_output))
        console.print(f"[green]✓[/green] HTML 看板已生成: {html_output}")

        # PDF导出
        if export_format in ('pdf', 'all'):
            pdf_output = output / 'dashboard.pdf'
            try:
                reporter.export_pdf(str(html_output), str(pdf_output))
                console.print(f"[green]✓[/green] PDF 报告已导出: {pdf_output}")
            except ImportError as e:
                console.print(f"[yellow]⚠[/yellow] PDF 导出跳过: {e}")
            except Exception as e:
                console.print(f"[red]✗[/red] PDF 导出失败: {e}")

        # CSV导出
        if export_format in ('csv', 'all') or dept_stats or deviations:
            # 科室统计CSV
            if dept_stats or export_format in ('csv', 'all'):
                analytics = Analytics()
                dept_stats_data = analytics.dept_compliance_rate(deviations_records, surgeries)
                dept_csv_output = output / 'dept_compliance_stats.csv'
                reporter.export_dept_stats_csv(dept_stats_data, str(dept_csv_output))
                console.print(f"[green]✓[/green] 科室统计CSV已导出: {dept_csv_output}")

            # 偏差明细CSV
            if deviations or export_format in ('csv', 'all'):
                dev_csv_output = output / 'deviations_detail.csv'
                reporter.export_deviations_csv(deviations_records, surgeries, str(dev_csv_output))
                console.print(f"[green]✓[/green] 偏差明细CSV已导出: {dev_csv_output}")

        console.print("\n[bold green]导出完成![/bold green]")
        logger.info("export 命令执行完成")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"export 命令执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            session.close()
        except:
            pass
        logger.info("="*60)


# ============================================================================
# history 命令 - 查看运行历史
# ============================================================================

@cli.command('history')
@option_db_path
@option_verbose
@option_quiet
@click.option('--limit', '-n', type=int, default=20, help='显示记录数量')
@click.option('--export', 'export_json', type=click.Path(), default=None, help='导出为 JSON 文件')
def history(db_path, verbose, quiet, limit, export_json):
    """
    查看运行历史记录

    示例:
        antibiotic-advisor history
        antibiotic-advisor history --limit 50
        antibiotic-advisor history --export ./run_history.json
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info("开始执行: history 命令")

    try:
        cfg = lazy_config()
        console.print(f"\n[cyan]正在读取运行历史...[/cyan]")

        # 确定数据库路径
        if db_path:
            db = db_path
        else:
            db = cfg.db_path if cfg.db_path else str(get_database_path())
        init_database(db, echo=verbose)

        session = get_session()

        from src.data_manager import DataManager
        manager = DataManager(session)

        # 获取运行历史
        runs = manager.get_run_history(limit=limit)

        if not runs:
            console.print("[yellow]警告:[/yellow] 暂无运行历史记录")
            return

        # 显示历史记录表格
        table = Table(title=f"运行历史 (共 {len(runs)} 条)", box=DOUBLE_BOX)
        table.add_column("Run ID", style="cyan", no_wrap=True)
        table.add_column("时间", style="white")
        table.add_column("HIS", justify="right", style="green")
        table.add_column("药房", justify="right", style="green")
        table.add_column("关联", justify="right", style="yellow")
        table.add_column("偏差", justify="right", style="red")
        table.add_column("状态", style="magenta")

        for run in runs:
            status_color = {
                "success": "green",
                "partial": "yellow",
                "failed": "red"
            }.get(run.status, "white")

            table.add_row(
                run.run_id,
                run.timestamp.strftime("%Y-%m-%d %H:%M"),
                str(run.his_count),
                str(run.pharmacy_count),
                str(run.correlation_count),
                str(run.deviation_count),
                f"[{status_color}]{run.status}[/{status_color}]"
            )

        console.print(table)

        # 数据统计
        stats = manager.get_data_stats()
        stats_table = Table(title="当前数据统计", box=DOUBLE_BOX)
        stats_table.add_column("表名", style="cyan")
        stats_table.add_column("记录数", justify="right", style="white")

        for table_name, count in stats.items():
            stats_table.add_row(table_name, str(count))

        console.print(stats_table)

        # 导出 JSON
        if export_json:
            from src.data_manager import DataManager
            all_runs = manager.get_run_history(limit=1000)
            export_data = [
                {
                    "run_id": r.run_id,
                    "timestamp": r.timestamp.isoformat(),
                    "his_count": r.his_count,
                    "pharmacy_count": r.pharmacy_count,
                    "correlation_count": r.correlation_count,
                    "deviation_count": r.deviation_count,
                    "status": r.status,
                    "his_file_md5": r.his_file_md5,
                    "pharmacy_file_md5": r.pharmacy_file_md5,
                }
                for r in all_runs
            ]

            with open(export_json, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2)

            console.print(f"[green]✓[/green] 运行历史已导出: {export_json}")

        console.print("\n[bold green]历史查询完成![/bold green]")
        logger.info(f"history 命令执行完成: 显示 {len(runs)} 条记录")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"history 命令执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            session.close()
        except:
            pass
        logger.info("="*60)


# ============================================================================
# rollback 命令 - 数据回滚
# ============================================================================

@cli.command('rollback')
@option_db_path
@option_verbose
@option_quiet
@click.option('--run-id', 'run_id', type=str, required=True, help='要回滚到的运行 ID')
@click.option('--dry-run', is_flag=True, help='仅显示将要执行的操作，不实际执行')
@click.option('--confirm', is_flag=True, help='跳过确认直接执行（用于脚本）')
def rollback(db_path, verbose, quiet, run_id, dry_run, confirm):
    """
    回滚数据到指定运行版本

    示例:
        antibiotic-advisor rollback --run-id run_20240609_103000
        antibiotic-advisor rollback --run-id run_20240609_103000 --dry-run
    """
    # 配置日志级别
    configure_cli_logging(verbose=verbose, quiet=quiet)
    logger = get_logger()
    logger.info("="*60)
    logger.info(f"开始执行: rollback 命令 (run_id={run_id})")

    try:
        cfg = lazy_config()

        # 确定数据库路径
        if db_path:
            db = db_path
        else:
            db = cfg.db_path if cfg.db_path else str(get_database_path())
        init_database(db, echo=verbose)

        session = get_session()

        from src.data_manager import DataManager
        manager = DataManager(session)

        # 获取指定运行记录
        run_record = manager.get_run_by_id(run_id)

        if not run_record:
            console.print(f"[red]错误:[/red] 未找到运行记录: {run_id}")
            console.print("提示: 使用 'antibiotic-advisor history' 查看可用运行")
            sys.exit(1)

        console.print(f"\n[cyan]回滚目标:[/cyan]")
        console.print(f"  Run ID: {run_record.run_id}")
        console.print(f"  时间: {run_record.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        console.print(f"  HIS 记录: {run_record.his_count}")
        console.print(f"  药房记录: {run_record.pharmacy_count}")
        console.print(f"  关联记录: {run_record.correlation_count}")
        console.print(f"  偏差记录: {run_record.deviation_count}")
        console.print(f"  状态: {run_record.status}")

        # 显示当前数据统计
        current_stats = manager.get_data_stats()
        console.print(f"\n[yellow]当前数据统计:[/yellow]")
        for table_name, count in current_stats.items():
            console.print(f"  {table_name}: {count}")

        if dry_run:
            console.print("\n[yellow]Dry-run 模式: 仅显示操作，不实际执行[/yellow]")
            console.print("以下操作将被执行:")
            console.print("  1. 清空 surgeries, pharmacy_records, correlation_records, deviations 表")
            console.print("  2. 保留 run_history 表")
            console.print("  3. 回滚点已标记")
            return

        # 确认操作
        if not confirm:
            console.print("\n[red]警告:[/red] 此操作将清空当前数据！")
            if not click.confirm(f"确认回滚到 {run_id}?"):
                console.print("[yellow]回滚已取消[/yellow]")
                return

        # 执行回滚
        console.print(f"\n[cyan]正在执行回滚...[/cyan]")

        # 清空数据
        counts = manager.clear_all_data(keep_run_history=True)

        console.print("[green]✓[/green] 数据已清空:")
        for table_name, count in counts.items():
            console.print(f"  - {table_name}: {count} 条")

        # 记录回滚操作到历史
        rollback_run_id = f"rollback_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        manager.record_run(
            run_id=rollback_run_id,
            his_count=0,
            pharmacy_count=0,
            correlation_count=0,
            deviation_count=0,
            status="success",
            error_message=f"回滚到 {run_id}"
        )

        console.print(f"\n[bold green]回滚完成![/bold green]")
        console.print(f"回滚点 Run ID: {rollback_run_id}")
        console.print("\n提示: 使用 'antibiotic-advisor history' 查看更新后的运行历史")

        logger.info(f"rollback 命令执行完成: 回滚到 {run_id}")

    except Exception as e:
        console.print(f"\n[red]错误:[/red] {str(e)}")
        logger.error(f"rollback 命令执行失败: {str(e)}")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
    finally:
        try:
            session.close()
        except:
            pass
        logger.info("="*60)


# 导入 json 模块（用于 history 命令的导出功能）
import json


if __name__ == '__main__':
    cli()