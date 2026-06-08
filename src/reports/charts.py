"""
可视化图表增强模块 - 生成高级图表（手术类型×科室热图、偏差类型饼图、主刀医生排行榜）
使用 Chart.js 进行渲染
"""
from typing import List, Dict, Any, Optional
from collections import defaultdict

from src.models import DeviationRecord, DeviationType, Severity, Surgery


class ChartGenerator:
    """高级图表生成器"""

    # 偏差类型颜色映射
    DEVIATION_COLORS = {
        'compliant': '#28a745',   # 绿色 - 合规
        'early': '#ffc107',       # 黄色 - 过早
        'late': '#fd7e14',        # 橙色 - 过晚
        'not_given': '#dc3545'    # 红色 - 未给药
    }

    # 合规率颜色梯度（用于排行榜）
    COMPLIANCE_COLORS = [
        ('#d4edda', '#155724'),   # >=90% 深绿
        ('#c3e6cb', '#1e7e34'),   # >=80% 中绿
        ('#fff3cd', '#856404'),   # >=70% 黄色
        ('#ffe5d0', '#c75000'),   # >=60% 橙色
        ('#f8d7da', '#721c24'),   # <60% 红色
    ]

    def __init__(self):
        """初始化图表生成器"""
        pass

    def surgery_type_dept_heatmap(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery]
    ) -> Dict[str, Any]:
        """
        生成手术类型×科室 交叉热图数据

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表

        Returns:
            Dict: 包含热图配置的数据字典，可直接传给 Chart.js
        """
        # 构建映射
        surgery_map: Dict[int, Surgery] = {s.id: s for s in surgeries}

        # 收集所有科室和手术类型
        depts: set = set()
        surgery_types: set = set()

        for s in surgeries:
            if s.dept:
                depts.add(s.dept)
            if s.surgery_type:
                surgery_types.add(s.surgery_type)

        depts = sorted(list(depts))
        surgery_types = sorted(list(surgery_types))

        # 构建交叉矩阵：dept -> surgery_type -> {total, compliant, early, late, not_given}
        cross_data: Dict[str, Dict[str, Dict[str, int]]] = defaultdict(
            lambda: defaultdict(lambda: {'total': 0, 'compliant': 0, 'early': 0, 'late': 0, 'not_given': 0})
        )

        for dev in deviations:
            surgery = surgery_map.get(dev.surgery_id)
            if not surgery:
                continue

            dept = surgery.dept or '未知'
            surgery_type = surgery.surgery_type or '未知'

            cross_data[dept][surgery_type]['total'] += 1

            if dev.deviation_type == DeviationType.COMPLIANT:
                cross_data[dept][surgery_type]['compliant'] += 1
            elif dev.deviation_type == DeviationType.EARLY:
                cross_data[dept][surgery_type]['early'] += 1
            elif dev.deviation_type == DeviationType.LATE:
                cross_data[dept][surgery_type]['late'] += 1
            elif dev.deviation_type == DeviationType.NOT_GIVEN:
                cross_data[dept][surgery_type]['not_given'] += 1

        # 构建矩阵数据
        matrix: List[List[Any]] = []
        for dept in depts:
            row: List[Any] = [dept]
            for surgery_type in surgery_types:
                stats = cross_data[dept][surgery_type]
                total = stats['total']
                compliant = stats['compliant']

                # 计算合规率
                rate = (compliant / total * 100) if total > 0 else None

                row.append({
                    'total': total,
                    'compliant': compliant,
                    'rate': rate,
                    'early': stats['early'],
                    'late': stats['late'],
                    'not_given': stats['not_given']
                })
            matrix.append(row)

        # 计算每个单元格的严重偏差数
        severe_matrix: List[List[int]] = []
        for dept in depts:
            row: List[int] = []
            for surgery_type in surgery_types:
                # 统计该单元格内的严重偏差数
                severe_count = 0
                for dev in deviations:
                    surgery = surgery_map.get(dev.surgery_id)
                    if surgery and surgery.dept == dept and surgery.surgery_type == surgery_type:
                        if dev.severity == Severity.SEVERE:
                            severe_count += 1
                row.append(severe_count)
            severe_matrix.append(row)

        return {
            'type': 'heatmap',
            'data': {
                'depts': depts,
                'surgery_types': surgery_types,
                'matrix': matrix,
                'severe_matrix': severe_matrix
            },
            'options': {
                'responsive': True,
                'maintainAspectRatio': False,
                'plugins': {
                    'legend': {
                        'display': True,
                        'position': 'bottom'
                    },
                    'tooltip': {
                        'callbacks': {
                            'label': 'tooltip callback'
                        }
                    }
                }
            }
        }

    def deviation_type_pie(
        self,
        deviations: List[DeviationRecord]
    ) -> Dict[str, Any]:
        """
        生成偏差类型分布饼图配置

        Args:
            deviations: 偏差记录列表

        Returns:
            Dict: Chart.js 饼图配置
        """
        # 统计各类型数量
        counts = {
            'compliant': 0,
            'early': 0,
            'late': 0,
            'not_given': 0
        }

        for dev in deviations:
            if dev.deviation_type == DeviationType.COMPLIANT:
                counts['compliant'] += 1
            elif dev.deviation_type == DeviationType.EARLY:
                counts['early'] += 1
            elif dev.deviation_type == DeviationType.LATE:
                counts['late'] += 1
            elif dev.deviation_type == DeviationType.NOT_GIVEN:
                counts['not_given'] += 1

        labels = ['合规', '过早', '过晚', '未给药']
        data = [counts['compliant'], counts['early'], counts['late'], counts['not_given']]
        colors = [
            self.DEVIATION_COLORS['compliant'],
            self.DEVIATION_COLORS['early'],
            self.DEVIATION_COLORS['late'],
            self.DEVIATION_COLORS['not_given']
        ]

        total = sum(data)
        percentages = [(v / total * 100) if total > 0 else 0 for v in data]

        return {
            'type': 'pie',
            'data': {
                'labels': labels,
                'datasets': [{
                    'data': data,
                    'backgroundColor': colors,
                    'borderWidth': 2,
                    'borderColor': '#ffffff'
                }]
            },
            'metadata': {
                'counts': counts,
                'percentages': percentages,
                'total': total
            },
            'options': {
                'responsive': True,
                'maintainAspectRatio': False,
                'plugins': {
                    'legend': {
                        'position': 'bottom',
                        'labels': {
                            'padding': 15,
                            'usePointStyle': True,
                            'pointStyle': 'circle'
                        }
                    },
                    'tooltip': {
                        'callbacks': {
                            'label': lambda ctx: f' {ctx.label}: {ctx.raw}例 ({percentages[ctx.dataIndex]:.1f}%)'
                        }
                    }
                }
            }
        }

    def surgeon_league_table(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery],
        min_surgeries: int = 3
    ) -> List[Dict[str, Any]]:
        """
        生成主刀医生合规率排行榜

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
            min_surgeries: 最小手术数量（低于此数量的医生不纳入排行榜）

        Returns:
            List[Dict]: 医生排行榜数据，按合规率降序排列
        """
        # 构建映射
        surgery_map: Dict[int, Surgery] = {s.id: s for s in surgeries}

        # 按医生统计
        surgeon_stats: Dict[str, Dict[str, int]] = defaultdict(
            lambda: {'total': 0, 'compliant': 0, 'early': 0, 'late': 0, 'not_given': 0, 'severe': 0}
        )

        for dev in deviations:
            surgery = surgery_map.get(dev.surgery_id)
            if not surgery or not surgery.surgeon:
                continue

            surgeon = surgery.surgeon

            surgeon_stats[surgeon]['total'] += 1

            if dev.deviation_type == DeviationType.COMPLIANT:
                surgeon_stats[surgeon]['compliant'] += 1
            elif dev.deviation_type == DeviationType.EARLY:
                surgeon_stats[surgeon]['early'] += 1
            elif dev.deviation_type == DeviationType.LATE:
                surgeon_stats[surgeon]['late'] += 1
            elif dev.deviation_type == DeviationType.NOT_GIVEN:
                surgeon_stats[surgeon]['not_given'] += 1

            if dev.severity == Severity.SEVERE:
                surgeon_stats[surgeon]['severe'] += 1

        # 构建排行榜
        league_table: List[Dict[str, Any]] = []

        for surgeon, stats in surgeon_stats.items():
            total = stats['total']
            if total < min_surgeries:
                continue  # 跳过手术数量不足的医生

            compliant = stats['compliant']
            rate = (compliant / total * 100) if total > 0 else 0.0

            # 获取该医生的科室信息（取最近一台手术的科室）
            surgeon_dept = None
            for s in surgeries:
                if s.surgeon == surgeon:
                    surgeon_dept = s.dept
                    break

            league_table.append({
                'surgeon': surgeon,
                'dept': surgeon_dept or '未知',
                'total': total,
                'compliant': compliant,
                'rate': rate,
                'severe': stats['severe'],
                'early': stats['early'],
                'late': stats['late'],
                'not_given': stats['not_given'],
                'rank_change': 0  # 预留字段，用于未来对比历史排名
            })

        # 按合规率降序排列
        league_table.sort(key=lambda x: x['rate'], reverse=True)

        # 添加排名
        for i, entry in enumerate(league_table):
            entry['rank'] = i + 1

        return league_table

    def get_compliance_color(self, rate: float) -> tuple:
        """
        根据合规率获取颜色

        Args:
            rate: 合规率（百分比）

        Returns:
            tuple: (背景色, 文字色)
        """
        if rate >= 90:
            return self.COMPLIANCE_COLORS[0]
        elif rate >= 80:
            return self.COMPLIANCE_COLORS[1]
        elif rate >= 70:
            return self.COMPLIANCE_COLORS[2]
        elif rate >= 60:
            return self.COMPLIANCE_COLORS[3]
        else:
            return self.COMPLIANCE_COLORS[4]

    def generate_chart_config(
        self,
        chart_type: str,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery]
    ) -> Optional[Dict[str, Any]]:
        """
        根据图表类型生成配置

        Args:
            chart_type: 图表类型 ('heatmap', 'pie', 'surgeon_table')
            deviations: 偏差记录列表
            surgeries: 手术记录列表

        Returns:
            Dict: Chart.js 配置字典
        """
        if chart_type == 'heatmap':
            return self.surgery_type_dept_heatmap(deviations, surgeries)
        elif chart_type == 'pie':
            return self.deviation_type_pie(deviations)
        elif chart_type == 'surgeon_table':
            return {'type': 'table', 'data': self.surgeon_league_table(deviations, surgeries)}
        return None

    def export_surgeon_csv(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery],
        output_path: str,
        min_surgeries: int = 3
    ) -> str:
        """
        导出医生排行榜到CSV

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
            output_path: CSV输出路径
            min_surgeries: 最小手术数量

        Returns:
            str: 生成的CSV文件路径
        """
        import csv
        import os

        league_table = self.surgeon_league_table(deviations, surgeries, min_surgeries)

        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)

        # 写入CSV
        with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=[
                '排名', '主刀医生', '科室', '手术数', '合规数', '合规率(%)',
                '严重偏差', '过早', '过晚', '未给药'
            ])
            writer.writeheader()

            for entry in league_table:
                writer.writerow({
                    '排名': entry['rank'],
                    '主刀医生': entry['surgeon'],
                    '科室': entry['dept'],
                    '手术数': entry['total'],
                    '合规数': entry['compliant'],
                    '合规率(%)': round(entry['rate'], 2),
                    '严重偏差': entry['severe'],
                    '过早': entry['early'],
                    '过晚': entry['late'],
                    '未给药': entry['not_given']
                })

        return output_path


def create_chart_generator() -> ChartGenerator:
    """创建图表生成器实例的便捷函数"""
    return ChartGenerator()


if __name__ == '__main__':
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

    from src.database import get_session
    from src.models import DeviationRecord, Surgery

    session = get_session()

    try:
        surgeries = session.query(Surgery).all()
        deviations = session.query(DeviationRecord).all()

        if not surgeries:
            print("无可用手术数据")
            sys.exit(0)

        generator = ChartGenerator()

        print("=" * 60)
        print("可视化图表增强模块测试")
        print("=" * 60)

        # 测试手术类型×科室热图
        heatmap = generator.surgery_type_dept_heatmap(deviations, surgeries)
        print(f"\n手术类型×科室热图:")
        print(f"  科室数: {len(heatmap['data']['depts'])}")
        print(f"  手术类型数: {len(heatmap['data']['surgery_types'])}")

        # 测试偏差类型饼图
        pie = generator.deviation_type_pie(deviations)
        print(f"\n偏差类型分布饼图:")
        for label, count in zip(pie['data']['labels'], pie['data']['datasets'][0]['data']):
            pct = pie['metadata']['percentages'][pie['data']['labels'].index(label)]
            print(f"  {label}: {count}例 ({pct:.1f}%)")

        # 测试医生排行榜
        league = generator.surgeon_league_table(deviations, surgeries)
        print(f"\n主刀医生排行榜（共 {len(league)} 位医生）:")
        for entry in league[:5]:
            print(f"  #{entry['rank']} {entry['surgeon']}({entry['dept']}): {entry['rate']:.1f}% ({entry['compliant']}/{entry['total']})")

    finally:
        session.close()