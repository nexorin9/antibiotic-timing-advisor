"""
Rich CLI 彩色报告输出模块
用 Rich 库生成彩色 CLI 报告，显示偏差汇总统计、各科室合规率排名、严重偏差明细
"""
from typing import List, Dict, Optional
from datetime import datetime
from collections import defaultdict

from rich.console import Console
from rich.table import Table, Column
from rich.panel import Panel
from rich.progress import Progress, BarColumn, TextColumn, TimeRemainingColumn
from rich.text import Text
from rich.box import DOUBLE, ROUNDED, Box
from rich.align import Align

from src.models import DeviationRecord, DeviationType, Severity, Surgery
from src.analytics import Analytics, DeptStats


# 使用 Double 边框样式，更适合医疗报告
DOUBLE_BOX: Box = DOUBLE
ROUNDED_BOX: Box = ROUNDED


class RichReporter:
    """Rich CLI 彩色报告生成器"""

    # 颜色方案（医疗场景适合的配色）
    COLOR_COMPLIANT = "green"
    COLOR_EARLY = "yellow"
    COLOR_LATE = "orange1"
    COLOR_NOT_GIVEN = "red"
    COLOR_SEVERE = "bold red"
    COLOR_HEADER = "cyan"
    COLOR_TITLE = "bold cyan"
    COLOR_WARNING = "bold yellow"

    def __init__(self, console: Optional[Console] = None):
        """
        初始化 Rich 报告器

        Args:
            console: Rich Console 实例，默认创建新实例
        """
        self.console = console or Console()

    def report_summary(self, deviations: List[DeviationRecord], surgeries: List[Surgery]) -> None:
        """
        显示总体统计报告

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
        """
        if not surgeries:
            self.console.print("[yellow]无可用手术数据[/yellow]")
            return

        total = len(surgeries)
        compliant = sum(1 for d in deviations if d.deviation_type == DeviationType.COMPLIANT)
        early = sum(1 for d in deviations if d.deviation_type == DeviationType.EARLY)
        late = sum(1 for d in deviations if d.deviation_type == DeviationType.LATE)
        not_given = sum(1 for d in deviations if d.deviation_type == DeviationType.NOT_GIVEN)
        severe_count = sum(1 for d in deviations if d.severity == Severity.SEVERE)

        compliance_rate = (compliant / total * 100) if total > 0 else 0

        # 统计卡片
        stats_table = Table(box=DOUBLE_BOX, show_header=False)
        stats_table.add_column("指标", style="cyan", width=20)
        stats_table.add_column("数值", justify="right", width=15)
        stats_table.add_column("说明", style="white", width=40)

        stats_table.add_row("总手术数", str(total), "本期统计范围内手术总数")
        stats_table.add_row("合规数", str(compliant), f"[{self.COLOR_COMPLIANT}]30-60分钟内给药[/{self.COLOR_COMPLIANT}]")
        stats_table.add_row("过早给药", str(early), f"[{self.COLOR_EARLY}]切皮前<30分钟[/{self.COLOR_EARLY}]")
        stats_table.add_row("过晚给药", str(late), f"[{self.COLOR_LATE}]切皮前>60分钟[/{self.COLOR_LATE}]")
        stats_table.add_row("未给药", str(not_given), f"[{self.COLOR_NOT_GIVEN}]未找到发药记录[/{self.COLOR_NOT_GIVEN}]")
        stats_table.add_row("严重偏差", str(severe_count), f"[{self.COLOR_SEVERE}]需重点关注[/{self.COLOR_SEVERE}]")
        stats_table.add_row(
            "合规率",
            f"[bold]{compliance_rate:.1f}%[/bold]",
            self._get_compliance_emoji(compliance_rate) + " " + self._get_compliance_text(compliance_rate)
        )

        title = Text("围手术期抗生素给药时机统计报告", style=self.COLOR_TITLE)
        self.console.print(Align.center(title))
        self.console.print()

        panel = Panel(
            stats_table,
            title="[bold]汇总统计[/bold]",
            border_style=self.COLOR_HEADER,
            box=DOUBLE_BOX
        )
        self.console.print(panel)
        self.console.print()

    def report_by_dept(self, deviations: List[DeviationRecord], surgeries: List[Surgery]) -> None:
        """
        按科室显示合规率排行榜（使用 Analytics 模块）

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
        """
        # 使用 Analytics 模块计算科室统计
        analytics = Analytics()
        dept_stats = analytics.dept_compliance_rate(deviations, surgeries)

        # 转换为列表并按合规率降序排列
        dept_list = sorted(
            dept_stats.values(),
            key=lambda x: x.compliance_rate,
            reverse=True
        )

        if not dept_list:
            self.console.print("[yellow]无可用科室数据[/yellow]")
            return

        # 创建表格
        table = Table(
            title="[bold]科室合规率排行榜[/bold]",
            box=DOUBLE_BOX,
            header_style="bold cyan",
            show_lines=True
        )
        table.add_column("排名", justify="center", width=6)
        table.add_column("科室", width=15)
        table.add_column("手术数", justify="right", width=8)
        table.add_column("合规数", justify="right", width=8)
        table.add_column("合规率", justify="right", width=10)
        table.add_column("严重偏差", justify="right", width=10)
        table.add_column("风险等级", width=15)

        for i, stats in enumerate(dept_list, 1):
            rate = stats.compliance_rate
            rate_color = self._get_rate_color(rate)
            risk_level = self._get_risk_level(rate)

            row = [
                str(i),
                stats.dept,
                str(stats.total),
                str(stats.compliant),
                f"[{rate_color}]{rate:.1f}%[/{rate_color}]",
                str(stats.severe),
                risk_level
            ]
            table.add_row(*row)

        panel = Panel(
            table,
            border_style=self.COLOR_HEADER,
            box=DOUBLE_BOX
        )
        self.console.print(panel)
        self.console.print()

        # 显示低合规率科室整改建议
        poor_depts = analytics.identify_poor_depts(dept_stats)
        if poor_depts:
            self.console.print("[bold yellow]低合规率科室整改建议:[/bold yellow]")
            recommendations = analytics.generate_dept_recommendations(dept_stats)
            for rec in recommendations:
                self.console.print(f"[dim]{rec}[/dim]")
            self.console.print()

    def report_severe_cases(self, deviations: List[DeviationRecord], surgeries: List[Surgery]) -> None:
        """
        显示所有严重偏差明细

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
        """
        severe_deviations = [d for d in deviations if d.severity == Severity.SEVERE]

        if not severe_deviations:
            panel = Panel(
                Text("✓ 本期无严重偏差记录", style="bold green"),
                title="[bold]严重偏差明细[/bold]",
                border_style="green",
                box=DOUBLE_BOX
            )
            self.console.print(panel)
            self.console.print()
            return

        # 构建映射
        surgery_map = {s.id: s for s in surgeries}

        # 创建表格
        table = Table(
            title=f"[bold]严重偏差明细（共 {len(severe_deviations)} 项）[/bold]",
            box=DOUBLE_BOX,
            header_style="bold red",
            show_lines=True
        )
        table.add_column("手术ID", width=15)
        table.add_column("科室", width=10)
        table.add_column("主刀", width=10)
        table.add_column("偏差类型", width=12)
        table.add_column("时间差", justify="right", width=10)
        table.add_column("偏差说明", width=30)

        for dev in severe_deviations:
            surgery = surgery_map.get(dev.surgery_id)
            if not surgery:
                continue

            dev_type_text = self._get_deviation_type_text(dev.deviation_type)
            time_diff = dev.time_difference_minutes
            if time_diff is not None:
                if time_diff < 0:
                    time_diff_text = f"切皮后{-time_diff}分钟"
                else:
                    time_diff_text = f"切皮前{time_diff}分钟"
            else:
                time_diff_text = "N/A"

            row = [
                surgery.surgery_id,
                surgery.dept,
                surgery.surgeon or "未知",
                dev_type_text,
                time_diff_text,
                dev.deviation_note or ""
            ]
            table.add_row(*row)

        panel = Panel(
            table,
            border_style="red",
            box=DOUBLE_BOX
        )
        self.console.print(panel)
        self.console.print()

    def report_timeline(self, deviations: List[DeviationRecord], surgeries: List[Surgery]) -> None:
        """
        显示偏差趋势（按日期的合规率）

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
        """
        # 构建手术ID到日期的映射
        surgery_date_map: Dict[int, str] = {}
        for s in surgeries:
            if s.incision_time:
                surgery_date_map[s.id] = s.incision_time.strftime('%Y-%m-%d')
            elif s.scheduled_time:
                surgery_date_map[s.id] = s.scheduled_time.strftime('%Y-%m-%d')

        # 按日期统计
        date_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {'total': 0, 'compliant': 0})

        for dev in deviations:
            date = surgery_date_map.get(dev.surgery_id)
            if not date:
                continue
            date_stats[date]['total'] += 1
            if dev.deviation_type == DeviationType.COMPLIANT:
                date_stats[date]['compliant'] += 1

        # 按日期排序
        date_list = []
        for date, stats in sorted(date_stats.items()):
            rate = (stats['compliant'] / stats['total'] * 100) if stats['total'] > 0 else 0
            date_list.append({
                'date': date,
                'total': stats['total'],
                'compliant': stats['compliant'],
                'rate': rate
            })

        if not date_list:
            self.console.print("[yellow]无可用日期趋势数据[/yellow]")
            return

        # 创建表格
        table = Table(
            title="[bold]每日合规率趋势[/bold]",
            box=DOUBLE_BOX,
            header_style="bold cyan",
            show_lines=True
        )
        table.add_column("日期", width=12)
        table.add_column("手术数", justify="right", width=8)
        table.add_column("合规数", justify="right", width=8)
        table.add_column("合规率", width=60)

        for data in date_list:
            rate = data['rate']
            rate_color = self._get_rate_color(rate)
            bar_length = int(rate / 5)  # 每 5% 一个字符

            table.add_row(
                data['date'],
                str(data['total']),
                str(data['compliant']),
                f"[{rate_color}]{'█' * bar_length}[/{rate_color}] {rate:.1f}%"
            )

        panel = Panel(
            table,
            border_style=self.COLOR_HEADER,
            box=DOUBLE_BOX
        )
        self.console.print(panel)
        self.console.print()

    def report_full(self, deviations: List[DeviationRecord], surgeries: List[Surgery]) -> None:
        """
        生成完整报告（包含所有部分）

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
        """
        self.report_summary(deviations, surgeries)
        self.report_by_dept(deviations, surgeries)
        self.report_severe_cases(deviations, surgeries)
        self.report_timeline(deviations, surgeries)

        # 打印结尾信息
        self.console.print(
            Align.center(
                Text(f"报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", style="dim")
            )
        )

    def _get_compliance_emoji(self, rate: float) -> str:
        """获取合规率对应的表情符号"""
        if rate >= 90:
            return "🟢"
        elif rate >= 80:
            return "🟡"
        elif rate >= 70:
            return "🟠"
        else:
            return "🔴"

    def _get_compliance_text(self, rate: float) -> str:
        """获取合规率对应的文本描述"""
        if rate >= 90:
            return "优秀"
        elif rate >= 80:
            return "良好"
        elif rate >= 70:
            return "需改进"
        else:
            return "需重点整改"

    def _get_rate_color(self, rate: float) -> str:
        """获取合规率对应的颜色"""
        if rate >= 90:
            return self.COLOR_COMPLIANT
        elif rate >= 80:
            return "yellow"
        elif rate >= 70:
            return self.COLOR_LATE
        else:
            return self.COLOR_NOT_GIVEN

    def _get_risk_level(self, rate: float) -> str:
        """获取风险等级文本"""
        if rate >= 90:
            return "[green]低风险[/green]"
        elif rate >= 80:
            return "[yellow]中风险[/yellow]"
        elif rate >= 70:
            return "[orange1]较高风险[/orange1]"
        else:
            return "[bold red]高风险[/bold red]"

    def _get_deviation_type_text(self, dev_type: DeviationType) -> str:
        """获取偏差类型文本"""
        type_map = {
            DeviationType.COMPLIANT: "[green]合规[/green]",
            DeviationType.EARLY: f"[{self.COLOR_EARLY}]过早[/{self.COLOR_EARLY}]",
            DeviationType.LATE: f"[{self.COLOR_LATE}]过晚[/{self.COLOR_LATE}]",
            DeviationType.NOT_GIVEN: f"[{self.COLOR_NOT_GIVEN}]未给药[/{self.COLOR_NOT_GIVEN}]"
        }
        return type_map.get(dev_type, str(dev_type))


def create_reporter() -> RichReporter:
    """创建报告器实例的便捷函数"""
    return RichReporter()


if __name__ == '__main__':
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    from src.database import get_session
    from src.models import DeviationRecord, Surgery

    session = get_session()

    try:
        surgeries = session.query(Surgery).all()
        deviations = session.query(DeviationRecord).all()

        print("=" * 60)
        print("Rich CLI 彩色报告测试")
        print("=" * 60)

        reporter = RichReporter()
        reporter.report_full(deviations, surgeries)

    finally:
        session.close()