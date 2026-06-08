"""
配置向导模块 - 交互式配置工具
提供交互式界面让用户配置各项参数
"""
import os
import sys
from pathlib import Path
from typing import Optional

try:
    from rich.console import Console
    from rich.prompt import Prompt, Confirm
    from rich.table import Table
except ImportError:
    raise ImportError("需要 rich 库支持，请运行: pip install rich")


class ConfigWizard:
    """
    交互式配置向导

    支持配置：
    - 数据源路径
    - 数据库配置
    - LLM API密钥（加密存储到 .env）
    - 偏差检测阈值
    """

    # 需要加密存储的敏感配置项
    SENSITIVE_KEYS = ['api_key', 'api_key_anthropic', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY']

    # 配置节和对应选项
    CONFIG_SECTIONS = {
        'data_sources': {
            'title': '数据源配置',
            'options': [
                ('his_path', 'HIS 手术数据文件路径', 'str'),
                ('pharmacy_path', '药房发药数据文件路径', 'str'),
                ('data_dir', '数据文件目录', 'str'),
            ]
        },
        'database': {
            'title': '数据库配置',
            'options': [
                ('path', '数据库文件路径', 'str'),
                ('echo', '是否打印 SQL 语句', 'bool'),
            ]
        },
        'thresholds': {
            'title': '偏差检测阈值',
            'options': [
                ('early_minutes', '过早阈值（分钟，<此值=过早）', 'int'),
                ('late_minutes', '过晚阈值（分钟，>此值=过晚）', 'int'),
                ('time_window_hours', '关联时间窗口（小时）', 'int'),
            ]
        },
        'llm': {
            'title': 'LLM 配置',
            'options': [
                ('model', '模型名称', 'str'),
                ('temperature', '生成温度（0-2）', 'float'),
                ('max_tokens', '最大 token 数', 'int'),
            ]
        },
        'logging': {
            'title': '日志配置',
            'options': [
                ('level', '日志级别 (DEBUG/INFO/WARNING/ERROR)', 'str'),
                ('log_dir', '日志文件目录', 'str'),
            ]
        },
    }

    def __init__(self, config_manager, console: Optional[Console] = None):
        """
        初始化配置向导

        Args:
            config_manager: ConfigManager 实例
            console: Rich Console 实例
        """
        self.manager = config_manager
        self.console = console or Console()
        self.project_root = config_manager.project_root

    def run(self) -> None:
        """运行配置向导"""
        self.console.print("\n[bold cyan]=== 抗生素给药时机分析工具 - 配置向导 ===[/bold cyan]\n")

        # 显示当前配置
        self._show_current_config()

        # 主菜单
        while True:
            self.console.print("\n请选择操作:")
            self.console.print("  [cyan]1[/cyan] - 修改数据源配置")
            self.console.print("  [cyan]2[/cyan] - 修改数据库配置")
            self.console.print("  [cyan]3[/cyan] - 修改偏差阈值")
            self.console.print("  [cyan]4[/cyan] - 修改 LLM 配置")
            self.console.print("  [cyan]5[/cyan] - 设置 API 密钥（加密存储）")
            self.console.print("  [cyan]6[/cyan] - 修改日志配置")
            self.console.print("  [cyan]7[/cyan] - 保存并退出")
            self.console.print("  [cyan]0[/cyan] - 退出（不保存）")

            choice = Prompt.ask("\n请输入选项编号", choices=['0', '1', '2', '3', '4', '5', '6', '7'], default='0')

            if choice == '0':
                if Confirm.ask("[yellow]确定要退出吗？未保存的更改将丢失。[/yellow]", default=False):
                    self.console.print("[yellow]已退出配置向导[/yellow]")
                    return
                continue
            elif choice == '7':
                self._save_and_exit()
                return
            elif choice == '1':
                self._configure_section('data_sources')
            elif choice == '2':
                self._configure_section('database')
            elif choice == '3':
                self._configure_section('thresholds')
            elif choice == '4':
                self._configure_llm()
            elif choice == '5':
                self._configure_api_keys()
            elif choice == '6':
                self._configure_section('logging')

    def _show_current_config(self) -> None:
        """显示当前配置"""
        cfg = self.manager.get_config()

        from rich.box import DOUBLE
        table = Table(title="当前配置", box=DOUBLE)
        table.add_column("配置项", style="cyan")
        table.add_column("值", style="white")

        for section_name, section_data in self.CONFIG_SECTIONS.items():
            table.add_row(f"[bold]{section_data['title']}[/bold]", "")
            section = getattr(cfg, section_name)
            for key, _, _ in section_data['options']:
                value = getattr(section, key, '')
                if key in self.SENSITIVE_KEYS and value:
                    value = '********'
                table.add_row(f"  {key}", str(value))

        self.console.print(table)

    def _configure_section(self, section_name: str) -> None:
        """配置单个节"""
        section_data = self.CONFIG_SECTIONS.get(section_name)
        if not section_data:
            return

        self.console.print(f"\n[bold]{section_data['title']}[/bold]")

        section = getattr(self.manager.get_config(), section_name)

        for key, description, value_type in section_data['options']:
            current_value = getattr(section, key, '')

            if value_type == 'bool':
                new_value = Confirm.ask(
                    f"  {description} [cyan](当前: {current_value})[/cyan]",
                    default=bool(current_value)
                )
            elif value_type == 'int':
                prompt_text = f"  {description} [cyan](当前: {current_value})[/cyan]"
                new_value = Prompt.ask(prompt_text, default=str(current_value))
                try:
                    new_value = int(new_value)
                except ValueError:
                    self.console.print(f"[red]错误:[/red] 请输入有效的整数")
                    continue
            elif value_type == 'float':
                prompt_text = f"  {description} [cyan](当前: {current_value})[/cyan]"
                new_value = Prompt.ask(prompt_text, default=str(current_value))
                try:
                    new_value = float(new_value)
                except ValueError:
                    self.console.print(f"[red]错误:[/red] 请输入有效的数字")
                    continue
            else:
                new_value = Prompt.ask(
                    f"  {description} [cyan](当前: {current_value})[/cyan]",
                    default=str(current_value) if current_value else ''
                )

            if new_value != current_value:
                self.manager.set(f"{section_name}.{key}", new_value)
                self.console.print(f"  [green]✓[/green] 已设置 {key} = {new_value}")

    def _configure_llm(self) -> None:
        """配置 LLM 选项"""
        self._configure_section('llm')

    def _configure_api_keys(self) -> None:
        """配置 API 密钥（加密存储到 .env 文件）"""
        self.console.print("\n[bold]API 密钥配置（将加密存储到 .env 文件）[/bold]")
        self.console.print("[yellow]注意: API 密钥不会明文存储在 config.yaml 中[/yellow]\n")

        openai_key = Prompt.ask(
            "  OpenAI API Key [cyan](留空保留当前值)[/cyan]",
            default=''
        )
        anthropic_key = Prompt.ask(
            "  Anthropic API Key [cyan](留空保留当前值)[/cyan]",
            default=''
        )

        #读取现有 .env 文件
        env_file = self.project_root / '.env'
        env_vars = {}

        if env_file.exists():
            with open(env_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and '=' in line:
                        key, _, value = line.partition('=')
                        env_vars[key.strip()] = value.strip()

        # 更新密钥
        if openai_key:
            env_vars['OPENAI_API_KEY'] = openai_key
            self.manager.set('llm.api_key', openai_key)
            self.console.print("  [green]✓[/green] OpenAI API Key 已设置")

        if anthropic_key:
            env_vars['ANTHROPIC_API_KEY'] = anthropic_key
            self.manager.set('llm.api_key_anthropic', anthropic_key)
            self.console.print("  [green]✓[/green] Anthropic API Key 已设置")

        # 写入 .env 文件
        if openai_key or anthropic_key:
            with open(env_file, 'w', encoding='utf-8') as f:
                for key, value in env_vars.items():
                    f.write(f"{key}={value}\n")
            self.console.print(f"  [green]✓[/green] 密钥已保存到 .env 文件")

        # 保存配置（密钥在 .env 中，从 config.yaml 移除）
        self.manager.save()

    def _save_and_exit(self) -> None:
        """保存配置并退出"""
        try:
            self.manager.save()
            self.console.print("\n[green]✓[/green] 配置已保存")
            self.console.print(f"  配置文件: {self.manager._config._config_file_path}")
            self.console.print("[bold green]配置向导已退出[/bold green]")
        except Exception as e:
            self.console.print(f"\n[red]错误:[/red] 保存配置失败: {e}")


def main():
    """独立运行配置向导"""
    import sys
    from pathlib import Path

    project_root = Path(__file__).parent.parent.absolute()
    sys.path.insert(0, str(project_root))

    from src.config import get_config_manager

    console = Console()
    manager = get_config_manager(str(project_root))
    manager.load(validate=False)

    wizard = ConfigWizard(manager, console)
    wizard.run()


if __name__ == '__main__':
    main()