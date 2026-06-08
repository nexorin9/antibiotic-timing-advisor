"""
HTML可视化看板模块 - 生成独立的HTML页面显示分析结果
支持科室合规率热图、偏差趋势图、严重偏差明细表格
"""
import os
import csv
from typing import List, Dict, Optional, Any, Union
from datetime import datetime
from collections import defaultdict
from jinja2 import Template, Environment, FileSystemLoader

from src.models import DeviationRecord, DeviationType, Severity, Surgery
from src.analytics import DeptStats
from src.reports.charts import ChartGenerator


class HtmlReporter:
    """HTML可视化看板生成器"""

    # 偏差类型到颜色的映射（用于前端显示）
    DEVIATION_COLORS = {
        'compliant': '#28a745',   # 绿色
        'early': '#ffc107',       # 黄色
        'late': '#fd7e14',        # 橙色
        'not_given': '#dc3545'    # 红色
    }

    SEVERITY_COLORS = {
        'none': '#28a745',
        'minor': '#ffc107',
        'severe': '#dc3545'
    }

    def __init__(self, template_dir: Optional[str] = None):
        """
        初始化HTML报告器

        Args:
            template_dir: 模板目录路径，默认使用项目下的 templates 目录
        """
        if template_dir is None:
            # 默认使用项目下的 templates 目录
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            template_dir = os.path.join(project_root, 'templates')

        self.template_dir = template_dir
        self.env = Environment(loader=FileSystemLoader(template_dir), autoescape=True)
        self.chart_generator = ChartGenerator()

    def generate_dashboard(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery],
        output_path: str
    ) -> str:
        """
        生成HTML可视化看板

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
            output_path: 输出HTML文件路径

        Returns:
            str: 生成的HTML文件路径
        """
        # 准备数据
        data = self._prepare_dashboard_data(deviations, surgeries)

        # 尝试加载模板，如果失败则使用内嵌模板
        try:
            template = self.env.get_template('dashboard.html')
            html_content = template.render(**data)
        except (FileNotFoundError, Exception):
            # 使用内嵌模板作为后备
            html_content = self._generate_html_standalone(data)

        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)

        # 写入文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        return output_path

    def _prepare_dashboard_data(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery]
    ) -> Dict[str, Any]:
        """
        准备看板所需的各类数据

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表

        Returns:
            Dict: 包含所有看板数据的字典
        """
        # 构建映射
        surgery_map = {s.id: s for s in surgeries}
        surgery_dept_map = {s.id: s.dept for s in surgeries}
        surgery_surgeon_map = {s.id: s.surgeon for s in surgeries}
        surgery_type_map = {s.id: s.surgery_type for s in surgeries}

        # 1. 汇总统计
        total = len(surgeries)
        compliant_count = sum(1 for d in deviations if d.deviation_type == DeviationType.COMPLIANT)
        early_count = sum(1 for d in deviations if d.deviation_type == DeviationType.EARLY)
        late_count = sum(1 for d in deviations if d.deviation_type == DeviationType.LATE)
        not_given_count = sum(1 for d in deviations if d.deviation_type == DeviationType.NOT_GIVEN)
        severe_count = sum(1 for d in deviations if d.severity == Severity.SEVERE)

        compliance_rate = (compliant_count / total * 100) if total > 0 else 0

        # 2. 科室统计数据
        dept_stats = self._calculate_dept_stats(deviations, surgery_map)

        # 3. 每日趋势数据
        daily_stats = self._calculate_daily_stats(deviations, surgery_map)

        # 4. 严重偏差明细
        severe_cases = self._prepare_severe_cases(deviations, surgery_map, surgery_dept_map, surgery_surgeon_map)

        # 5. 偏差类型分布
        # 注意：key 名避免使用 dict 方法名（values/keys/items），会被 Jinja2 优先解析为方法
        deviation_distribution = {
            'labels': ['合规', '过早', '过晚', '未给药'],
            'data_vals': [compliant_count, early_count, late_count, not_given_count],
            'colors': [
                self.DEVIATION_COLORS['compliant'],
                self.DEVIATION_COLORS['early'],
                self.DEVIATION_COLORS['late'],
                self.DEVIATION_COLORS['not_given']
            ]
        }

        # 6. 热力图数据（科室 x 偏差类型）
        heatmap_data = self._prepare_heatmap_data(deviations, surgery_map)

        # 7. 手术类型×科室 交叉热图数据
        surgery_type_dept_heatmap = self.chart_generator.surgery_type_dept_heatmap(deviations, surgeries)

        # 8. 主刀医生排行榜数据
        surgeon_league_table = self.chart_generator.surgeon_league_table(deviations, surgeries)

        return {
            'title': '围手术期抗生素给药时机分析看板',
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_surgeries': total,
            'compliance_rate': compliance_rate,
            'compliant_count': compliant_count,
            'early_count': early_count,
            'late_count': late_count,
            'not_given_count': not_given_count,
            'severe_count': severe_count,
            'dept_stats': dept_stats,
            'daily_stats': daily_stats,
            'severe_cases': severe_cases,
            'deviation_distribution': deviation_distribution,
            'heatmap_data': heatmap_data,
            'surgery_type_dept_heatmap': surgery_type_dept_heatmap,
            'surgeon_league_table': surgeon_league_table,
            'colors': {
                'compliant': self.DEVIATION_COLORS['compliant'],
                'early': self.DEVIATION_COLORS['early'],
                'late': self.DEVIATION_COLORS['late'],
                'not_given': self.DEVIATION_COLORS['not_given'],
                'severe': self.SEVERITY_COLORS['severe'],
                'minor': self.SEVERITY_COLORS['minor']
            }
        }

    def _calculate_dept_stats(
        self,
        deviations: List[DeviationRecord],
        surgery_map: Dict[int, Surgery]
    ) -> List[Dict[str, Any]]:
        """计算各科室的统计数据"""
        dept_data = defaultdict(lambda: {
            'total': 0, 'compliant': 0, 'early': 0, 'late': 0, 'not_given': 0, 'severe': 0
        })

        for dev in deviations:
            dept = surgery_map.get(dev.surgery_id, None)
            if not dept:
                continue
            dept_name = dept.dept
            dept_data[dept_name]['total'] += 1

            if dev.deviation_type == DeviationType.COMPLIANT:
                dept_data[dept_name]['compliant'] += 1
            elif dev.deviation_type == DeviationType.EARLY:
                dept_data[dept_name]['early'] += 1
            elif dev.deviation_type == DeviationType.LATE:
                dept_data[dept_name]['late'] += 1
            elif dev.deviation_type == DeviationType.NOT_GIVEN:
                dept_data[dept_name]['not_given'] += 1

            if dev.severity == Severity.SEVERE:
                dept_data[dept_name]['severe'] += 1

        # 计算合规率并排序
        result = []
        for dept_name, stats in dept_data.items():
            rate = (stats['compliant'] / stats['total'] * 100) if stats['total'] > 0 else 0
            result.append({
                'dept': dept_name,
                'total': stats['total'],
                'compliant': stats['compliant'],
                'rate': rate,
                'severe': stats['severe'],
                'early': stats['early'],
                'late': stats['late'],
                'not_given': stats['not_given']
            })

        result.sort(key=lambda x: x['rate'], reverse=True)
        return result

    def _calculate_daily_stats(
        self,
        deviations: List[DeviationRecord],
        surgery_map: Dict[int, Surgery]
    ) -> List[Dict[str, Any]]:
        """计算每日趋势数据"""
        daily_data = defaultdict(lambda: {'total': 0, 'compliant': 0})

        for dev in deviations:
            surgery = surgery_map.get(dev.surgery_id)
            if not surgery:
                continue

            # 使用 incision_time 或 scheduled_time
            date_key = None
            if surgery.incision_time:
                date_key = surgery.incision_time.strftime('%Y-%m-%d')
            elif surgery.scheduled_time:
                date_key = surgery.scheduled_time.strftime('%Y-%m-%d')

            if date_key:
                daily_data[date_key]['total'] += 1
                if dev.deviation_type == DeviationType.COMPLIANT:
                    daily_data[date_key]['compliant'] += 1

        # 转换为列表并排序
        result = []
        for date, stats in sorted(daily_data.items()):
            rate = (stats['compliant'] / stats['total'] * 100) if stats['total'] > 0 else 0
            result.append({
                'date': date,
                'total': stats['total'],
                'compliant': stats['compliant'],
                'rate': rate
            })

        return result

    def _prepare_severe_cases(
        self,
        deviations: List[DeviationRecord],
        surgery_map: Dict[int, Surgery],
        dept_map: Dict[int, str],
        surgeon_map: Dict[int, str]
    ) -> List[Dict[str, Any]]:
        """准备严重偏差明细数据"""
        severe_deviations = [d for d in deviations if d.severity == Severity.SEVERE]
        cases = []

        for dev in severe_deviations:
            surgery = surgery_map.get(dev.surgery_id)
            if not surgery:
                continue

            time_diff = dev.time_difference_minutes
            if time_diff is not None:
                if time_diff < 0:
                    time_diff_text = f"切皮后{-time_diff}分钟"
                else:
                    time_diff_text = f"切皮前{time_diff}分钟"
            else:
                time_diff_text = "N/A"

            cases.append({
                'surgery_id': surgery.surgery_id,
                'patient_id': surgery.patient_id,
                'dept': surgery.dept,
                'surgeon': surgery.surgeon or '未知',
                'surgery_type': surgery.surgery_type or '未知',
                'deviation_type': self._get_deviation_type_text(dev.deviation_type),
                'time_diff': time_diff_text,
                'time_diff_minutes': dev.time_difference_minutes,
                'note': dev.deviation_note or ''
            })

        return cases

    def _prepare_heatmap_data(
        self,
        deviations: List[DeviationRecord],
        surgery_map: Dict[int, Surgery]
    ) -> Dict[str, Any]:
        """准备热力图数据（科室 x 偏差类型）"""
        # 获取所有科室
        depts = set()
        for s in surgery_map.values():
            depts.add(s.dept)
        depts = sorted(list(depts))

        # 构建热力图矩阵
        heatmap = []
        for dept in depts:
            row = {'dept': dept, 'types': {}}
            for dev_type in ['compliant', 'early', 'late', 'not_given']:
                count = 0
                for dev in deviations:
                    surgery = surgery_map.get(dev.surgery_id)
                    if surgery and surgery.dept == dept:
                        if dev.deviation_type.value == dev_type:
                            count += 1
                row['types'][dev_type] = count
            heatmap.append(row)

        return {
            'depts': depts,
            'types': ['compliant', 'early', 'late', 'not_given'],
            'type_labels': ['合规', '过早', '过晚', '未给药'],
            'matrix': heatmap
        }

    def _get_deviation_type_text(self, dev_type: DeviationType) -> str:
        """获取偏差类型文本"""
        type_map = {
            DeviationType.COMPLIANT: '合规',
            DeviationType.EARLY: '过早',
            DeviationType.LATE: '过晚',
            DeviationType.NOT_GIVEN: '未给药'
        }
        return type_map.get(dev_type, str(dev_type))

    def export_pdf(self, html_path: str, output_path: Optional[str] = None) -> str:
        """
        将HTML看板导出为PDF格式

        Args:
            html_path: HTML文件路径
            output_path: PDF输出路径，默认将.html替换为.pdf

        Returns:
            str: 生成的PDF文件路径
        """
        if output_path is None:
            output_path = html_path.replace('.html', '.pdf')

        try:
            from weasyprint import HTML as WeasyHTML
            WeasyHTML(filename=html_path).write_pdf(output_path)
            return output_path
        except ImportError:
            # 如果没有weasyprint，尝试pdfkit
            try:
                import pdfkit
                pdfkit.from_file(html_path, output_path)
                return output_path
            except ImportError:
                raise ImportError(
                    "PDF导出需要安装 weasyprint 或 pdfkit。\n"
                    "请运行: pip install weasyprint\n"
                    "或: pip install pdfkit (还需安装 wkhtmltopdf)"
                )

    def export_dept_stats_csv(
        self,
        dept_stats: Union[List[Dict[str, Any]], Dict[str, DeptStats]],
        output_path: str
    ) -> str:
        """
        导出科室合规率统计到CSV文件

        Args:
            dept_stats: 科室统计数据（来自Analytics.dept_compliance_rate 或 HtmlReporter._calculate_dept_stats）
            output_path: CSV输出文件路径

        Returns:
            str: 生成的CSV文件路径
        """
        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)

        # 标准化数据格式
        rows = []
        if isinstance(dept_stats, dict):
            #来自 Analytics.dept_compliance_rate (Dict[str, DeptStats])
            for dept, stats in dept_stats.items():
                if isinstance(stats, DeptStats):
                    rows.append({
                        '科室': stats.dept,
                        '总手术数': stats.total,
                        '合规数': stats.compliant,
                        '过早': stats.early,
                        '过晚': stats.late,
                        '未给药': stats.not_given,
                        '严重偏差': stats.severe,
                        '合规率(%)': round(stats.compliance_rate, 2)
                    })
                else:
                    rows.append({
                        '科室': stats['dept'],
                        '总手术数': stats['total'],
                        '合规数': stats['compliant'],
                        '过早': stats['early'],
                        '过晚': stats['late'],
                        '未给药': stats['not_given'],
                        '严重偏差': stats['severe'],
                        '合规率(%)': round(stats['rate'], 2)
                    })
        else:
            # 来自 HtmlReporter._calculate_dept_stats (List[Dict])
            rows = [{
                '科室': s['dept'],
                '总手术数': s['total'],
                '合规数': s['compliant'],
                '过早': s['early'],
                '过晚': s['late'],
                '未给药': s['not_given'],
                '严重偏差': s['severe'],
                '合规率(%)': round(s['rate'], 2)
            } for s in dept_stats]

        # 写入CSV
        if rows:
            fieldnames = ['科室', '总手术数', '合规数', '过早', '过晚', '未给药', '严重偏差', '合规率(%)']
            with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)

        return output_path

    def export_deviations_csv(
        self,
        deviations: List[DeviationRecord],
        surgeries: List[Surgery],
        output_path: str
    ) -> str:
        """
        导出偏差明细到CSV文件

        Args:
            deviations: 偏差记录列表
            surgeries: 手术记录列表
            output_path: CSV输出文件路径

        Returns:
            str: 生成的CSV文件路径
        """
        # 构建手术映射
        surgery_map = {s.id: s for s in surgeries}

        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)

        # 准备数据
        rows = []
        for dev in deviations:
            surgery = surgery_map.get(dev.surgery_id)
            if not surgery:
                continue

            time_diff = dev.time_difference_minutes
            if time_diff is not None:
                if time_diff < 0:
                    time_diff_text = f"切皮后{-time_diff}分钟"
                else:
                    time_diff_text = f"切皮前{time_diff}分钟"
            else:
                time_diff_text = "N/A"

            rows.append({
                '手术ID': surgery.surgery_id,
                '患者ID': surgery.patient_id,
                '科室': surgery.dept,
                '主刀医生': surgery.surgeon or '未知',
                '手术类型': surgery.surgery_type or '未知',
                '偏差类型': self._get_deviation_type_text(dev.deviation_type),
                '严重程度': dev.severity.value,
                '时间差': time_diff_text,
                '时间差(分钟)': time_diff if time_diff is not None else '',
                '说明': dev.deviation_note or '',
                '手术时间': (surgery.incision_time or surgery.scheduled_time).strftime('%Y-%m-%d %H:%M') if surgery.incision_time or surgery.scheduled_time else ''
            })

        # 写入CSV
        if rows:
            fieldnames = ['手术ID', '患者ID', '科室', '主刀医生', '手术类型', '偏差类型', '严重程度', '时间差', '时间差(分钟)', '说明', '手术时间']
            with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)

        return output_path

    def _generate_html_standalone(self, data: Dict[str, Any]) -> str:
        """使用内嵌模板生成HTML（当模板文件不可用时）"""
        template = Template(self._get_embedded_template())
        return template.render(**data)

    def _get_embedded_template(self) -> str:
        """获取内嵌的HTML模板"""
        return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ title }}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: #f5f7fa;
            color: #333;
            line-height: 1.6;
        }

        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }

        header {
            background: linear-gradient(135deg, #0066cc 0%, #004499 100%);
            color: white;
            padding: 30px;
            border-radius: 10px;
            margin-bottom: 30px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }

        header h1 {
            font-size: 28px;
            margin-bottom: 10px;
        }

        header .subtitle {
            opacity: 0.9;
            font-size: 14px;
        }

        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }

        .stat-card {
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
            text-align: center;
        }

        .stat-card.compliant { border-top: 4px solid {{ colors.compliant }}; }
        .stat-card.early { border-top: 4px solid {{ colors.early }}; }
        .stat-card.late { border-top: 4px solid {{ colors.late }}; }
        .stat-card.not-given { border-top: 4px solid {{ colors.not_given }}; }
        .stat-card.severe { border-top: 4px solid {{ colors.severe }}; }
        .stat-card.rate { border-top: 4px solid #0066cc; }

        .stat-card .value {
            font-size: 36px;
            font-weight: bold;
            margin: 10px 0;
        }

        .stat-card .label {
            color: #666;
            font-size: 14px;
        }

        .compliance-rate {
            font-size: 48px;
            color: {% if compliance_rate >= 80 %}#28a745{% elif compliance_rate >= 60 %}#ffc107{% else %}#dc3545{% endif %};
        }

        .dashboard-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(500px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }

        .card {
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }

        .card h2 {
            font-size: 18px;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #f0f0f0;
            color: #333;
        }

        /* 科室排行榜表格 */
        .dept-table {
            width: 100%;
            border-collapse: collapse;
        }

        .dept-table th,
        .dept-table td {
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #f0f0f0;
        }

        .dept-table th {
            background: #f8f9fa;
            font-weight: 600;
            color: #666;
            font-size: 13px;
        }

        .dept-table tr:hover {
            background: #f8f9fa;
        }

        .rate-bar {
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .rate-bar .bar {
            flex: 1;
            height: 8px;
            background: #e9ecef;
            border-radius: 4px;
            overflow: hidden;
        }

        .rate-bar .bar-fill {
            height: 100%;
            background: #28a745;
            transition: width 0.3s ease;
        }

        .rate-bar .value {
            min-width: 45px;
            text-align: right;
            font-weight: 600;
        }

        /* 严重偏差表格 */
        .severe-table {
            width: 100%;
            border-collapse: collapse;
        }

        .severe-table th,
        .severe-table td {
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #f0f0f0;
            font-size: 14px;
        }

        .severe-table th {
            background: #fff5f5;
            color: #dc3545;
            font-weight: 600;
        }

        .severe-table tr:hover {
            background: #fff8f8;
        }

        .deviation-badge {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 600;
        }

        .deviation-badge.compliant { background: #d4edda; color: #155724; }
        .deviation-badge.early { background: #fff3cd; color: #856404; }
        .deviation-badge.late { background: #ffe5d0; color: #c75000; }
        .deviation-badge.not-given { background: #f8d7da; color: #721c24; }

        /* 热力图 */
        .heatmap-table {
            width: 100%;
            border-collapse: collapse;
        }

        .heatmap-table th,
        .heatmap-table td {
            padding: 10px;
            text-align: center;
            border: 1px solid #e9ecef;
        }

        .heatmap-table th {
            background: #f8f9fa;
            font-weight: 600;
            font-size: 13px;
        }

        .heatmap-table td:first-child {
            background: #f8f9fa;
            font-weight: 600;
            text-align: left;
        }

        .heatmap-cell {
            font-weight: 600;
            border-radius: 4px;
        }

        .heatmap-cell.level-0 { background: #f8f9fa; color: #666; }
        .heatmap-cell.level-1 { background: #d4edda; color: #155724; }
        .heatmap-cell.level-2 { background: #fff3cd; color: #856404; }
        .heatmap-cell.level-3 { background: #ffe5d0; color: #c75000; }
        .heatmap-cell.level-4 { background: #f8d7da; color: #721c24; }

        /* 交叉热图样式 */
        .cross-heatmap-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }

        .cross-heatmap-table th,
        .cross-heatmap-table td {
            padding: 8px 6px;
            text-align: center;
            border: 1px solid #e9ecef;
        }

        .cross-heatmap-table th {
            background: #f8f9fa;
            font-weight: 600;
            writing-mode: horizontal-tb;
        }

        .cross-heatmap-table td:first-child {
            background: #f8f9fa;
            font-weight: 600;
            text-align: left;
            position: sticky;
            left: 0;
        }

        .cross-heatmap-table th:first-child {
            position: sticky;
            left: 0;
            z-index: 2;
        }

        .cross-heatmap-cell {
            min-width: 60px;
        }

        .cross-heatmap-cell .rate {
            font-weight: 600;
            display: block;
        }

        .cross-heatmap-cell .total {
            font-size: 11px;
            color: #666;
        }

        /* 主刀医生排行榜 */
        .surgeon-table {
            width: 100%;
            border-collapse: collapse;
        }

        .surgeon-table th,
        .surgeon-table td {
            padding: 12px 10px;
            text-align: left;
            border-bottom: 1px solid #f0f0f0;
        }

        .surgeon-table th {
            background: #f8f9fa;
            font-weight: 600;
            color: #666;
            font-size: 13px;
        }

        .surgeon-table tr:hover {
            background: #f8f9fa;
        }

        .surgeon-rank {
            font-weight: bold;
            font-size: 16px;
        }

        .surgeon-rank.top-3 {
            color: #0066cc;
        }

        .surgeon-rate {
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .surgeon-rate .bar {
            flex: 1;
            height: 8px;
            background: #e9ecef;
            border-radius: 4px;
            overflow: hidden;
        }

        .surgeon-rate .bar-fill {
            height: 100%;
            transition: width 0.3s ease;
        }

        .surgeon-rate .value {
            min-width: 50px;
            text-align: right;
            font-weight: 600;
        }

        /* 图表容器 */
        .chart-container {
            position: relative;
            height: 300px;
        }

        footer {
            text-align: center;
            padding: 20px;
            color: #666;
            font-size: 13px;
        }

        @media (max-width: 768px) {
            .dashboard-grid {
                grid-template-columns: 1fr;
            }

            .stats-grid {
                grid-template-columns: repeat(2, 1fr);
            }

            .stat-card .value {
                font-size: 28px;
            }

            .compliance-rate {
                font-size: 36px;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>{{ title }}</h1>
            <div class="subtitle">生成时间: {{ generated_at }}</div>
        </header>

        <!-- 统计卡片 -->
        <div class="stats-grid">
            <div class="stat-card rate">
                <div class="label">总体合规率</div>
                <div class="value compliance-rate">{{ "%.1f"|format(compliance_rate) }}%</div>
            </div>
            <div class="stat-card compliant">
                <div class="value">{{ compliant_count }}</div>
                <div class="label">合规（30-60分钟）</div>
            </div>
            <div class="stat-card early">
                <div class="value">{{ early_count }}</div>
                <div class="label">过早（&lt;30分钟）</div>
            </div>
            <div class="stat-card late">
                <div class="value">{{ late_count }}</div>
                <div class="label">过晚（&gt;60分钟）</div>
            </div>
            <div class="stat-card not-given">
                <div class="value">{{ not_given_count }}</div>
                <div class="label">未给药</div>
            </div>
            <div class="stat-card severe">
                <div class="value">{{ severe_count }}</div>
                <div class="label">严重偏差</div>
            </div>
        </div>

        <!-- 图表区域 -->
        <div class="dashboard-grid">
            <div class="card">
                <h2>偏差类型分布</h2>
                <div class="chart-container">
                    <canvas id="distributionChart"></canvas>
                </div>
            </div>
            <div class="card">
                <h2>每日合规率趋势</h2>
                <div class="chart-container">
                    <canvas id="trendChart"></canvas>
                </div>
            </div>
        </div>

        <!-- 科室排行榜 -->
        <div class="card" style="margin-bottom: 30px;">
            <h2>科室合规率排行榜</h2>
            <table class="dept-table">
                <thead>
                    <tr>
                        <th>科室</th>
                        <th>手术数</th>
                        <th>合规数</th>
                        <th>合规率</th>
                        <th>严重偏差</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in dept_stats %}
                    <tr>
                        <td>{{ item.dept }}</td>
                        <td>{{ item.total }}</td>
                        <td>{{ item.compliant }}</td>
                        <td>
                            <div class="rate-bar">
                                <div class="bar">
                                    <div class="bar-fill" style="width: {{ item.rate }}%"></div>
                                </div>
                                <span class="value">{{ "%.1f"|format(item.rate) }}%</span>
                            </div>
                        </td>
                        <td>{{ item.severe }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>

        <!-- 热力图 -->
        <div class="card" style="margin-bottom: 30px;">
            <h2>科室偏差类型热力图</h2>
            <table class="heatmap-table">
                <thead>
                    <tr>
                        <th>科室</th>
                        {% for label in heatmap_data.type_labels %}
                        <th>{{ label }}</th>
                        {% endfor %}
                    </tr>
                </thead>
                <tbody>
                    {% for row in heatmap_data.matrix %}
                    <tr>
                        <td>{{ row.dept }}</td>
                        {% for type_name in heatmap_data.types %}
                        <td>
                            {% set count = row.types[type_name] %}
                            {% set level = 0 if count == 0 else (1 if count <= 2 else (2 if count <= 4 else (3 if count <= 6 else 4))) %}
                            <span class="heatmap-cell level-{{ level }}">{{ count }}</span>
                        </td>
                        {% endfor %}
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>

        <!-- 严重偏差明细 -->
        <div class="card" style="margin-bottom: 30px;">
            <h2>严重偏差明细</h2>
            {% if severe_cases %}
            <table class="severe-table">
                <thead>
                    <tr>
                        <th>手术ID</th>
                        <th>科室</th>
                        <th>主刀</th>
                        <th>偏差类型</th>
                        <th>时间差</th>
                        <th>说明</th>
                    </tr>
                </thead>
                <tbody>
                    {% for case in severe_cases %}
                    <tr>
                        <td>{{ case.surgery_id }}</td>
                        <td>{{ case.dept }}</td>
                        <td>{{ case.surgeon }}</td>
                        <td><span class="deviation-badge {{ case.deviation_type }}">{{ case.deviation_type }}</span></td>
                        <td>{{ case.time_diff }}</td>
                        <td>{{ case.note }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
            {% else %}
            <p style="text-align: center; color: #28a745; padding: 40px;">✓ 本期无严重偏差记录</p>
            {% endif %}
        </div>

        <!-- 手术类型×科室 交叉热图 -->
        {% if surgery_type_dept_heatmap.data.depts and surgery_type_dept_heatmap.data.surgery_types %}
        <div class="card" style="margin-bottom: 30px;">
            <h2>手术类型×科室 交叉合规率分析</h2>
            <div style="overflow-x: auto;">
            <table class="cross-heatmap-table">
                <thead>
                    <tr>
                        <th>科室 / 手术类型</th>
                        {% for st in surgery_type_dept_heatmap.data.surgery_types %}
                        <th>{{ st }}</th>
                        {% endfor %}
                    </tr>
                </thead>
                <tbody>
                    {% for row in surgery_type_dept_heatmap.data.matrix %}
                    <tr>
                        <td>{{ row[0] }}</td>
                        {% for cell in row[1:] %}
                        <td>
                            <div class="cross-heatmap-cell">
                                {% if cell.rate is not none %}
                                <span class="rate" style="color: {% if cell.rate >= 90 %}#155724{% elif cell.rate >= 80 %}#17a2b8{% elif cell.rate >= 70 %}#ffc107{% elif cell.rate >= 60 %}#fd7e14{% else %}#dc3545{% endif %}">
                                    {{ "%.0f"|format(cell.rate) }}%
                                </span>
                                <span class="total">{{ cell.compliant }}/{{ cell.total }}</span>
                                {% else %}
                                <span class="rate" style="color: #999;">-</span>
                                {% endif %}
                            </div>
                        </td>
                        {% endfor %}
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
            </div>
        </div>
        {% endif %}

        <!-- 主刀医生排行榜 -->
        {% if surgeon_league_table %}
        <div class="card" style="margin-bottom: 30px;">
            <h2>主刀医生合规率排行榜</h2>
            <table class="surgeon-table">
                <thead>
                    <tr>
                        <th>排名</th>
                        <th>主刀医生</th>
                        <th>科室</th>
                        <th>手术数</th>
                        <th>合规率</th>
                        <th>严重偏差</th>
                    </tr>
                </thead>
                <tbody>
                    {% for entry in surgeon_league_table[:20] %}
                    <tr>
                        <td>
                            <span class="surgeon-rank {% if entry.rank <= 3 %}top-3{% endif %}">
                                {% if entry.rank == 1 %}🥇
                                {% elif entry.rank == 2 %}🥈
                                {% elif entry.rank == 3 %}🥉
                                {% else %}#{{ entry.rank }}{% endif %}
                            </span>
                        </td>
                        <td>{{ entry.surgeon }}</td>
                        <td>{{ entry.dept }}</td>
                        <td>{{ entry.total }}</td>
                        <td>
                            <div class="surgeon-rate">
                                <div class="bar">
                                    <div class="bar-fill" style="width: {{ entry.rate }}%; background: {% if entry.rate >= 90 %}#28a745{% elif entry.rate >= 80 %}#17a2b8{% elif entry.rate >= 70 %}#ffc107{% elif entry.rate >= 60 %}#fd7e14{% else %}#dc3545{% endif %}"></div>
                                </div>
                                <span class="value">{{ "%.1f"|format(entry.rate) }}%</span>
                            </div>
                        </td>
                        <td>
                            {% if entry.severe > 0 %}
                            <span style="color: #dc3545; font-weight: bold;">{{ entry.severe }}</span>
                            {% else %}
                            <span style="color: #28a745;">0</span>
                            {% endif %}
                        </td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
            {% if surgeon_league_table | length > 20 %}
            <p style="text-align: center; color: #666; padding: 10px; font-size: 13px;">
                显示前20名，共 {{ surgeon_league_table | length }} 位医生
            </p>
            {% endif %}
        </div>
        {% endif %}

        <footer>
            <p>围手术期抗生素给药时机分析看板 | 数据来源：HIS手术系统 + 药房发药记录</p>
        </footer>
    </div>

    <script>
        // 偏差类型分布图
        const distributionCtx = document.getElementById('distributionChart').getContext('2d');
        new Chart(distributionCtx, {
            type: 'doughnut',
            data: {
                labels: {{ deviation_distribution.labels | tojson }},
                datasets: [{
                    data: {{ deviation_distribution.data_vals | tojson }},
                    backgroundColor: {{ deviation_distribution.colors | tojson }},
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom'
                    }
                }
            }
        });

        // 每日趋势图
        const trendCtx = document.getElementById('trendChart').getContext('2d');
        const dailyData = {{ daily_stats | tojson }};
        new Chart(trendCtx, {
            type: 'line',
            data: {
                labels: dailyData.map(d => d.date),
                datasets: [{
                    label: '合规率 (%)',
                    data: dailyData.map(d => d.rate),
                    borderColor: '#0066cc',
                    backgroundColor: 'rgba(0, 102, 204, 0.1)',
                    fill: true,
                    tension: 0.3,
                    pointRadius: 4,
                    pointBackgroundColor: '#0066cc'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true,
                        max: 100,
                        title: {
                            display: true,
                            text: '合规率 (%)'
                        }
                    },
                    x: {
                        title: {
                            display: true,
                            text: '日期'
                        }
                    }
                },
                plugins: {
                    legend: {
                        display: false
                    }
                }
            }
        });
    </script>
</body>
</html>'''


def create_reporter(template_dir: Optional[str] = None) -> HtmlReporter:
    """创建HTML报告器实例的便捷函数"""
    return HtmlReporter(template_dir=template_dir)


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
            print("无可用手术数据，请先运行数据加载和关联引擎")
        else:
            reporter = HtmlReporter()
            output_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                'data',
                'dashboard.html'
            )
            result_path = reporter.generate_dashboard(deviations, surgeries, output_path)
            print(f"HTML看板已生成: {result_path}")

    finally:
        session.close()