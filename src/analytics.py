"""
科室合规率分析模块 - 按科室统计抗生素给药合规率，识别合规率低于阈值的科室，输出科室级整改建议
"""
from typing import List, Dict, Optional, NamedTuple
from datetime import datetime, timedelta
from collections import defaultdict

from src.models import DeviationRecord, DeviationType, Severity, Surgery


class DeptStats(NamedTuple):
    """科室统计数据"""
    dept: str
    total: int
    compliant: int
    early: int
    late: int
    not_given: int
    severe: int
    compliance_rate: float


class TrendPoint(NamedTuple):
    """合规率时序数据点"""
    date: str
    dept: Optional[str]  # None 表示总体
    total: int
    compliant: int
    compliance_rate: float


class Analytics:
    """科室合规率分析器"""

    # 默认合规率阈值（80%）
    DEFAULT_THRESHOLD = 0.8

    def __init__(self, threshold: float = DEFAULT_THRESHOLD):
        """
        初始化分析器

        Args:
            threshold: 合规率阈值，低于此值认为科室需要整改（默认 0.8 即 80%）
        """
        self.threshold = threshold

    def dept_compliance_rate(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery]
    ) -> Dict[str, DeptStats]:
        """
        按科室计算合规率、偏差数、手术数

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表

        Returns:
            Dict[str, DeptStats] 科室统计数据字典，key 为科室名
        """
        # 构建手术ID到科室/日期的映射
        surgery_dept_map: Dict[int, str] = {s.id: s.dept for s in surgeries}
        surgery_date_map: Dict[int, Optional[datetime]] = {s.id: s.incision_time or s.scheduled_time for s in surgeries}

        # 按科室统计
        dept_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {
            'total': 0, 'compliant': 0, 'early': 0, 'late': 0, 'not_given': 0, 'severe': 0
        })

        for dev in deviations:
            dept = surgery_dept_map.get(dev.surgery_id, '未知')
            dept_stats[dept]['total'] += 1

            if dev.deviation_type == DeviationType.COMPLIANT:
                dept_stats[dept]['compliant'] += 1
            elif dev.deviation_type == DeviationType.EARLY:
                dept_stats[dept]['early'] += 1
            elif dev.deviation_type == DeviationType.LATE:
                dept_stats[dept]['late'] += 1
            elif dev.deviation_type == DeviationType.NOT_GIVEN:
                dept_stats[dept]['not_given'] += 1

            if dev.severity == Severity.SEVERE:
                dept_stats[dept]['severe'] += 1

        # 转换为 DeptStats 对象
        result: Dict[str, DeptStats] = {}
        for dept, stats in dept_stats.items():
            rate = (stats['compliant'] / stats['total'] * 100) if stats['total'] > 0 else 0.0
            result[dept] = DeptStats(
                dept=dept,
                total=stats['total'],
                compliant=stats['compliant'],
                early=stats['early'],
                late=stats['late'],
                not_given=stats['not_given'],
                severe=stats['severe'],
                compliance_rate=rate
            )

        return result

    def identify_poor_depts(
        self,
        dept_stats: Dict[str, DeptStats],
        threshold: Optional[float] = None
    ) -> List[DeptStats]:
        """
        识别合规率低于阈值的科室

        Args:
            dept_stats: 科室统计数据
            threshold: 合规率阈值（百分比），默认为 None 使用初始化时的阈值

        Returns:
            List[DeptStats] 低合规率科室列表，按合规率升序排列
        """
        if threshold is None:
            threshold = self.threshold * 100  # 转换为百分比

        poor_depts = [
            stats for stats in dept_stats.values()
            if stats.compliance_rate < threshold
        ]

        # 按合规率升序排列（最差的排在前面）
        poor_depts.sort(key=lambda x: x.compliance_rate)
        return poor_depts

    def generate_dept_recommendations(
        self,
        dept_stats: Dict[str, DeptStats]
    ) -> List[str]:
        """
        为每个低合规率科室生成整改建议（基于偏差类型分布）

        Args:
            dept_stats: 科室统计数据

        Returns:
            List[str] 整改建议列表
        """
        recommendations: List[str] = []
        poor_depts = self.identify_poor_depts(dept_stats)

        if not poor_depts:
            recommendations.append("✓ 所有科室合规率均达标，无需整改建议。")
            return recommendations

        for stats in poor_depts:
            rec = self._generate_single_dept_recommendation(stats)
            recommendations.append(rec)

        return recommendations

    def _generate_single_dept_recommendation(self, stats: DeptStats) -> str:
        """
        为单个科室生成整改建议

        Args:
            stats: 科室统计数据

        Returns:
            str 整改建议
        """
        dept = stats.dept
        total = stats.total
        rate = stats.compliance_rate

        # 计算各偏差类型占比
        early_ratio = (stats.early / total * 100) if total > 0 else 0
        late_ratio = (stats.late / total * 100) if total > 0 else 0
        not_given_ratio = (stats.not_given / total * 100) if total > 0 else 0

        lines = [f"【{dept}】合规率 {rate:.1f}%（{stats.compliant}/{total}台手术）"]

        # 根据主要问题类型生成建议
        if stats.not_given > 0 and not_given_ratio >= 20:
            lines.append(f"  ▸ 未给药问题突出（{not_given_ratio:.0f}%）：建议检查药房发药系统与HIS手术排程对接情况，")
            lines.append(f"    确认护士在接到手术通知后是否及时领取预防性抗生素。")
        elif stats.not_given > 0:
            lines.append(f"  ▸存在未给药情况（{stats.not_given}例）：建议核实手术通知流程，确认抗生素领用时效。")

        if stats.early > 0 and early_ratio >= 20:
            lines.append(f"  ▸ 过早给药问题突出（{early_ratio:.0f}%）：建议调整给药时机，")
            lines.append(f"    切皮前30-60分钟给药为最佳窗口，可在手术室门口设置提醒提示。")
        elif stats.early > 0:
            lines.append(f"  ▸ 存在过早给药情况（{stats.early}例）：建议加强术前抗生素给药时机培训。")

        if stats.late > 0 and late_ratio >= 20:
            lines.append(f"  ▸ 过晚给药问题突出（{late_ratio:.0f}%）：建议评估手术准备流程，")
            lines.append(f"    考虑提前领药或改变给药顺序，确保切皮前60分钟内完成给药。")
        elif stats.late > 0:
            lines.append(f"  ▸ 存在过晚给药情况（{stats.late}例）：建议优化手术室流程管理。")

        if stats.severe > 0:
            lines.append(f"  ▸ 严重偏差共{stats.severe}例，需重点关注并跟踪整改效果。")

        # 综合建议
        if rate < 70:
            lines.append(f"  → 综合建议：该科室合规率偏低，建议科主任牵头组织专题培训，")
            lines.append(f"    重点讲解围手术期抗生素使用规范，加强质控跟踪。")
        elif rate < 80:
            lines.append(f"  → 综合建议：该科室合规率有提升空间，建议针对性改进薄弱环节。")

        return "\n".join(lines)

    def compliance_trend(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery],
        date_range: Optional[tuple] = None
    ) -> List[TrendPoint]:
        """
        计算科室合规率时序变化

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
            date_range: 可选的日期范围 (start_date, end_date)，默认为最近30天

        Returns:
            List[TrendPoint] 时序数据点列表，按日期升序排列
        """
        # 构建手术ID到日期的映射
        surgery_date_map: Dict[int, str] = {}
        for s in surgeries:
            date = s.incision_time or s.scheduled_time
            if date:
                surgery_date_map[s.id] = date.strftime('%Y-%m-%d')

        # 确定日期范围
        if date_range:
            start_date, end_date = date_range
            start_str = start_date.strftime('%Y-%m-%d') if isinstance(start_date, datetime) else start_date
            end_str = end_date.strftime('%Y-%m-%d') if isinstance(end_date, datetime) else end_date
        else:
            # 默认最近30天
            end_date = datetime.now()
            start_date = end_date - timedelta(days=30)
            start_str = start_date.strftime('%Y-%m-%d')
            end_str = end_date.strftime('%Y-%m-%d')

        # 按日期统计（总体）
        date_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {'total': 0, 'compliant': 0})

        for dev in deviations:
            date = surgery_date_map.get(dev.surgery_id)
            if not date:
                continue
            # 过滤日期范围
            if date < start_str or date > end_str:
                continue

            date_stats[date]['total'] += 1
            if dev.deviation_type == DeviationType.COMPLIANT:
                date_stats[date]['compliant'] += 1

        # 转换为 TrendPoint 列表
        trend_points: List[TrendPoint] = []
        for date, stats in sorted(date_stats.items()):
            rate = (stats['compliant'] / stats['total'] * 100) if stats['total'] > 0 else 0.0
            trend_points.append(TrendPoint(
                date=date,
                dept=None,  # 总体趋势
                total=stats['total'],
                compliant=stats['compliant'],
                compliance_rate=rate
            ))

        return trend_points

    def dept_compliance_trend(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery],
        dept: str,
        date_range: Optional[tuple] = None
    ) -> List[TrendPoint]:
        """
        计算特定科室的合规率时序变化

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
            dept: 科室名称
            date_range: 可选的日期范围 (start_date, end_date)

        Returns:
            List[TrendPoint] 科室时序数据点列表
        """
        #过滤指定科室的手术
        surgery_ids = {s.id for s in surgeries if s.dept == dept}
        filtered_deviations = [d for d in deviations if d.surgery_id in surgery_ids]
        filtered_surgeries = [s for s in surgeries if s.dept == dept]

        return self.compliance_trend(filtered_deviations, filtered_surgeries, date_range)

    def get_top_performers(
        self,
        dept_stats: Dict[str, DeptStats],
        limit: int = 3
    ) -> List[DeptStats]:
        """
        获取合规率最高的科室（标杆科室）

        Args:
            dept_stats: 科室统计数据
            limit: 返回数量，默认3

        Returns:
            List[DeptStats] 标杆科室列表，按合规率降序排列
        """
        sorted_depts = sorted(
            dept_stats.values(),
            key=lambda x: x.compliance_rate,
            reverse=True
        )
        return sorted_depts[:limit]

    def get_overall_stats(
        self,
        dept_stats: Dict[str, DeptStats]
    ) -> Dict[str, any]:
        """
        获取总体统计数据

        Args:
            dept_stats: 科室统计数据

        Returns:
            Dict 总体统计信息
        """
        total_surgeries = sum(s.total for s in dept_stats.values())
        total_compliant = sum(s.compliant for s in dept_stats.values())
        total_severe = sum(s.severe for s in dept_stats.values())

        overall_rate = (total_compliant / total_surgeries * 100) if total_surgeries > 0 else 0.0

        return {
            'total_surgeries': total_surgeries,
            'total_compliant': total_compliant,
            'total_severe': total_severe,
            'overall_compliance_rate': overall_rate,
            'dept_count': len(dept_stats)
        }


def create_analytics(threshold: float = 0.8) -> Analytics:
    """
    创建分析器实例的便捷函数

    Args:
        threshold: 合规率阈值

    Returns:
        Analytics 分析器实例
    """
    return Analytics(threshold=threshold)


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

        if not surgeries:
            print("无可用手术数据")
            sys.exit(0)

        analytics = Analytics()

        print("=" * 60)
        print("科室合规率分析测试")
        print("=" * 60)

        # 科室统计
        dept_stats = analytics.dept_compliance_rate(deviations, surgeries)
        print(f"\n共分析 {len(dept_stats)} 个科室")

        for dept, stats in sorted(dept_stats.items(), key=lambda x: x[1].compliance_rate, reverse=True):
            print(f"  {dept}: {stats.compliance_rate:.1f}% ({stats.compliant}/{stats.total})")

        # 识别低合规率科室
        poor_depts = analytics.identify_poor_depts(dept_stats)
        print(f"\n低合规率科室（<80%）共 {len(poor_depts)} 个:")
        for stats in poor_depts:
            print(f"  - {stats.dept}: {stats.compliance_rate:.1f}%")

        # 生成整改建议
        if poor_depts:
            print("\n整改建议:")
            recommendations = analytics.generate_dept_recommendations(dept_stats)
            for rec in recommendations:
                print(f"\n{rec}")

        # 总体统计
        overall = analytics.get_overall_stats(dept_stats)
        print(f"\n总体统计:")
        print(f"  - 总手术数: {overall['total_surgeries']}")
        print(f"  -总体合规率: {overall['overall_compliance_rate']:.1f}%")
        print(f"  - 严重偏差: {overall['total_severe']}")

        # 时序趋势
        trend = analytics.compliance_trend(deviations, surgeries)
        print(f"\n每日合规率趋势（共 {len(trend)} 天）:")
        for point in trend[-5:]:  # 显示最近5天
            print(f"  {point.date}: {point.compliance_rate:.1f}%")

    finally:
        session.close()