"""
全流程管道整合模块 - 一键运行全流程
整合所有模块：加载HIS→加载药房→关联→偏差检测→提醒生成→报告
"""
import os
import sys
from typing import List, Optional, Dict, Any, Tuple
from pathlib import Path
from datetime import datetime

from src.database import get_session, init_database, create_tables
from src.models import Surgery, PharmacyRecord, DeviationRecord, CorrelationRecord, DeviationType
from src.adapters.his_adapter import HisAdapter
from src.adapters.pharmacy_adapter import PharmacyAdapter
from src.correlation_engine import CorrelationEngine
from src.deviation_detector import DeviationDetector
from src.llm_notifier import LLMNotifier
from src.reports.rich_reporter import RichReporter
from src.reports.html_reporter import HtmlReporter
from src.config import lazy_config


class PipelineError(Exception):
    """管道执行中的错误"""
    pass


class StepError(PipelineError):
    """单步执行错误"""
    def __init__(self, step_name: str, message: str, original_error: Optional[Exception] = None):
        self.step_name = step_name
        self.original_error = original_error
        super().__init__(f"[{step_name}] {message}")


class Pipeline:
    """
    全流程管道

    步骤顺序：load_his() → load_pharmacy() → run_correlation() → detect_deviations() → generate_reminders() → generate_reports()
    """

    def __init__(self,
                 his_path: Optional[str] = None,
                 pharmacy_path: Optional[str] = None,
                 db_path: Optional[str] = None,
                 output_dir: Optional[str] = None,
                 skip_reminders: bool = False,
                 verbose: bool = False):
        """
        初始化管道

        Args:
            his_path: HIS 手术数据 CSV 文件路径
            pharmacy_path:药房发药数据 CSV 文件路径
            db_path: SQLite 数据库文件路径
            output_dir: 报告输出目录
            skip_reminders: 是否跳过 LLM 提醒生成
            verbose: 是否打印详细调试信息
        """
        self.cfg = lazy_config()

        # 确定文件路径
        if his_path:
            self.his_path = his_path
        else:
            self.his_path = self.cfg.his_path if self.cfg.his_path else 'data/his_surgeries.csv'

        if pharmacy_path:
            self.pharmacy_path = pharmacy_path
        else:
            self.pharmacy_path = self.cfg.pharmacy_path if self.cfg.pharmacy_path else 'data/pharmacy_records.csv'

        if db_path:
            self.db_path = db_path
        else:
            self.db_path = self.cfg.db_path if self.cfg.db_path else 'antibiotic_timing_advisor.db'

        self.output_dir = output_dir or os.path.dirname(self.his_path) or '.'
        self.skip_reminders = skip_reminders
        self.verbose = verbose

        # 内部状态
        self.session = None
        self.his_records: List[Surgery] = []
        self.pharmacy_records: List[PharmacyRecord] = []
        self.correlations: List[CorrelationRecord] = []
        self.deviations: List[DeviationRecord] = []
        self.reminders: List[str] = []
        self.stats: Dict[str, Any] = {}

    def _init_db(self):
        """初始化数据库"""
        init_database(self.db_path, echo=self.verbose)
        create_tables()

    def _log(self, message: str):
        """打印日志"""
        if self.verbose:
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            print(f"[{timestamp}] {message}")

    # -------------------------------------------------------------------------
    # 步骤 1: 加载 HIS 数据
    # -------------------------------------------------------------------------

    def load_his(self) -> Tuple[int, List[Surgery]]:
        """
        加载 HIS 手术数据

        Returns:
            (加载数量, 手术记录列表)
        """
        self._log("开始加载 HIS 手术数据...")

        if not os.path.exists(self.his_path):
            raise StepError("load_his", f"HIS 文件不存在: {self.his_path}")

        adapter = HisAdapter()
        self.his_records = adapter.load_from_csv(self.his_path)

        if not self.his_records:
            raise StepError("load_his", "HIS 文件中未找到有效的手术记录")

        # 写入数据库
        for record in self.his_records:
            self.session.add(record)
        self.session.commit()

        count = len(self.his_records)
        self._log(f"HIS 数据加载完成: {count} 条记录")
        return count, self.his_records

    # -------------------------------------------------------------------------
    # 步骤 2: 加载药房数据
    # -------------------------------------------------------------------------

    def load_pharmacy(self) -> Tuple[int, int, List[PharmacyRecord]]:
        """
        加载药房发药数据

        Returns:
            (总加载数量, 预防性抗生素数量, 发药记录列表)
        """
        self._log("开始加载药房发药数据...")

        if not os.path.exists(self.pharmacy_path):
            raise StepError("load_pharmacy", f"药房文件不存在: {self.pharmacy_path}")

        adapter = PharmacyAdapter()
        self.pharmacy_records = adapter.load_from_csv(self.pharmacy_path)

        if not self.pharmacy_records:
            raise StepError("load_pharmacy", "药房文件中未找到有效的发药记录")

        antibiotic_count = sum(1 for r in self.pharmacy_records if r.is_prophylactic_antibiotic)

        # 写入数据库
        for record in self.pharmacy_records:
            self.session.add(record)
        self.session.commit()

        total = len(self.pharmacy_records)
        self._log(f"药房数据加载完成: 总计 {total} 条 (预防性抗生素: {antibiotic_count} 条)")
        return total, antibiotic_count, self.pharmacy_records

    # -------------------------------------------------------------------------
    # 步骤 3: 运行关联引擎
    # -------------------------------------------------------------------------

    def run_correlation(self) -> Tuple[int, int, List[CorrelationRecord]]:
        """
        运行数据关联引擎

        Returns:
            (匹配数量, 未匹配数量, 关联记录列表)
        """
        self._log("开始运行数据关联引擎...")

        surgeries = self.session.query(Surgery).all()
        pharmacy_all = self.session.query(PharmacyRecord).all()

        if not surgeries:
            raise StepError("run_correlation", "数据库中没有手术记录")

        engine = CorrelationEngine(time_window_hours=self.cfg.time_window_hours)
        self.correlations = engine.correlate(surgeries, pharmacy_all)
        engine.save_to_database(self.session)

        stats = engine.get_stats()
        self._log(f"关联完成: 匹配 {stats['matched']} 条, 未匹配 {stats['unmatched']} 条")
        return stats['matched'], stats['unmatched'], self.correlations

    # -------------------------------------------------------------------------
    # 步骤 4: 检测偏差
    # -------------------------------------------------------------------------

    def detect_deviations(self) -> Tuple[Dict[str, int], List[DeviationRecord]]:
        """
        检测给药时机偏差

        Returns:
            (统计信息字典, 偏差记录列表)
        """
        self._log("开始检测给药时机偏差...")

        corr_records = self.session.query(CorrelationRecord).all()

        if not corr_records:
            raise StepError("detect_deviations", "数据库中没有关联记录，请先运行关联引擎")

        detector = DeviationDetector()
        self.deviations = detector.detect_all(corr_records)

        # 保存到数据库
        for dev in self.deviations:
            self.session.add(dev)
        self.session.commit()

        stats = detector.get_stats()
        self._log(f"偏差检测完成: 合规 {stats['compliant']}, 过早 {stats['early']}, 过晚 {stats['late']}, 未给药 {stats['not_given']}")
        return stats, self.deviations

    # -------------------------------------------------------------------------
    # 步骤 5: 生成提醒卡片
    # -------------------------------------------------------------------------

    def generate_reminders(self) -> List[str]:
        """
        生成 LLM 提醒卡片

        Returns:
            提醒卡片文本列表
        """
        if self.skip_reminders:
            self._log("已跳过提醒生成")
            return []

        self._log("开始生成提醒卡片...")

        # 查询需要提醒的偏差记录（排除合规）
        deviations = self.session.query(DeviationRecord).filter(
            DeviationRecord.deviation_type != DeviationType.COMPLIANT
        ).all()

        if not deviations:
            self._log("无需生成提醒（全部合规）")
            return []

        notifier = LLMNotifier(session=self.session)
        self.reminders = notifier.generate_batch(deviations)

        self._log(f"提醒卡片生成完成: {len(self.reminders)} 条")
        return self.reminders

    # -------------------------------------------------------------------------
    # 步骤 6: 生成报告
    # -------------------------------------------------------------------------

    def generate_reports(self) -> Dict[str, str]:
        """
        生成 Rich CLI 和 HTML 报告

        Returns:
            报告路径字典 {'rich': ..., 'html': ...}
        """
        self._log("开始生成报告...")

        all_deviations = self.session.query(DeviationRecord).all()
        all_surgeries = self.session.query(Surgery).all()

        output_paths = {}

        # Rich CLI 报告
        reporter = RichReporter()
        reporter.report_full(all_deviations, all_surgeries)

        # HTML 报告
        output_dir = Path(self.output_dir)
        html_output = output_dir / 'dashboard.html'

        html_reporter = HtmlReporter()
        html_reporter.generate_dashboard(all_deviations, all_surgeries, str(html_output))

        output_paths['html'] = str(html_output)
        self._log(f"HTML 报告已生成: {html_output}")

        return output_paths

    # -------------------------------------------------------------------------
    # 完整流程
    # -------------------------------------------------------------------------

    def run_full_pipeline(self) -> Dict[str, Any]:
        """
        运行完整流程

        Returns:
            包含各步骤执行结果的字典
        """
        results = {
            'success': False,
            'steps': {},
            'total_time': None
        }

        start_time = datetime.now()

        try:
            # 初始化数据库
            self._init_db()
            self.session = get_session()

            # 执行各步骤
            step_results = {}

            # Step 1: 加载 HIS
            try:
                his_count, his_records = self.load_his()
                step_results['load_his'] = {
                    'success': True,
                    'count': his_count
                }
            except StepError as e:
                step_results['load_his'] = {
                    'success': False,
                    'error': str(e)
                }
                raise

            # Step 2: 加载药房
            try:
                pharm_total, antibiotic_count, pharm_records = self.load_pharmacy()
                step_results['load_pharmacy'] = {
                    'success': True,
                    'total': pharm_total,
                    'antibiotic': antibiotic_count
                }
            except StepError as e:
                step_results['load_pharmacy'] = {
                    'success': False,
                    'error': str(e)
                }
                raise

            # Step 3: 关联引擎
            try:
                matched, unmatched, correlations = self.run_correlation()
                step_results['run_correlation'] = {
                    'success': True,
                    'matched': matched,
                    'unmatched': unmatched
                }
            except StepError as e:
                step_results['run_correlation'] = {
                    'success': False,
                    'error': str(e)
                }
                raise

            # Step 4: 偏差检测
            try:
                dev_stats, deviations = self.detect_deviations()
                step_results['detect_deviations'] = {
                    'success': True,
                    'stats': dev_stats
                }
            except StepError as e:
                step_results['detect_deviations'] = {
                    'success': False,
                    'error': str(e)
                }
                raise

            # Step 5: 提醒生成
            try:
                reminders = self.generate_reminders()
                step_results['generate_reminders'] = {
                    'success': True,
                    'count': len(reminders)
                }
            except StepError as e:
                step_results['generate_reminders'] = {
                    'success': False,
                    'error': str(e)
                }
                # 不抛出，让后续步骤继续

            # Step 6: 报告生成
            try:
                report_paths = self.generate_reports()
                step_results['generate_reports'] = {
                    'success': True,
                    'paths': report_paths
                }
            except StepError as e:
                step_results['generate_reports'] = {
                    'success': False,
                    'error': str(e)
                }
                # 不抛出，让后续步骤继续

            results['steps'] = step_results
            results['success'] = True

        except Exception as e:
            results['error'] = str(e)
            if self.verbose:
                import traceback
                traceback.print_exc()

        finally:
            end_time = datetime.now()
            results['total_time'] = (end_time - start_time).total_seconds()

            if self.session:
                self.session.close()

        return results

    def get_deviations(self) -> List[DeviationRecord]:
        """获取偏差记录列表"""
        return self.deviations

    def get_reminders(self) -> List[str]:
        """获取提醒卡片列表"""
        return self.reminders


# ============================================================================
# 便捷函数
# ============================================================================

def run_pipeline(his_path: Optional[str] = None,
                 pharmacy_path: Optional[str] = None,
                 db_path: Optional[str] = None,
                 output_dir: Optional[str] = None,
                 skip_reminders: bool = False,
                 verbose: bool = False) -> Dict[str, Any]:
    """
    运行管道的便捷函数

    Args:
        his_path: HIS 手术数据文件路径
        pharmacy_path: 药房发药数据文件路径
        db_path: 数据库路径
        output_dir: 报告输出目录
        skip_reminders: 是否跳过提醒生成
        verbose: 是否打印详细日志

    Returns:
        执行结果字典
    """
    pipeline = Pipeline(
        his_path=his_path,
        pharmacy_path=pharmacy_path,
        db_path=db_path,
        output_dir=output_dir,
        skip_reminders=skip_reminders,
        verbose=verbose
    )
    return pipeline.run_full_pipeline()


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='运行围手术期抗生素给药时机分析管道')
    parser.add_argument('--his-path', help='HIS 手术数据 CSV 文件路径')
    parser.add_argument('--pharmacy-path', help='药房发药数据 CSV 文件路径')
    parser.add_argument('--db-path', help='数据库路径')
    parser.add_argument('--output-dir', help='报告输出目录')
    parser.add_argument('--skip-reminders', action='store_true', help='跳过 LLM 提醒生成')
    parser.add_argument('--verbose', '-v', action='store_true', help='显示详细日志')

    args = parser.parse_args()

    print("=" * 60)
    print("围手术期抗生素给药时机分析管道")
    print("=" * 60)

    results = run_pipeline(
        his_path=args.his_path,
        pharmacy_path=args.pharmacy_path,
        db_path=args.db_path,
        output_dir=args.output_dir,
        skip_reminders=args.skip_reminders,
        verbose=args.verbose
    )

    if results['success']:
        print("\n[bold green]管道执行成功![/bold green]")
        print(f"总耗时: {results['total_time']:.2f} 秒")

        for step_name, step_result in results['steps'].items():
            status = "✓" if step_result['success'] else "✗"
            print(f"  {status} {step_name}: {step_result}")
    else:
        print(f"\n[bold red]管道执行失败![/bold red]")
        print(f"错误: {results.get('error', '未知错误')}")
        sys.exit(1)