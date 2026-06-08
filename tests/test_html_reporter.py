"""
HTML Reporter 测试
"""
import sys
sys.path.insert(0, '.')

import pytest
import os
import tempfile
from datetime import datetime, timedelta
from unittest.mock import MagicMock

from src.reports.html_reporter import HtmlReporter
from src.models import DeviationRecord, DeviationType, Severity, Surgery


def create_mock_surgeries():
    """创建模拟手术数据"""
    base_time = datetime(2024, 6, 1, 8, 0, 0)
    surgeries = []
    for i in range(5):
        s = MagicMock(spec=Surgery)
        s.id = i + 1
        s.surgery_id = f"S2024060{i+1}"
        s.patient_id = f"P00{i+1}"
        s.scheduled_time = base_time + timedelta(days=i)
        s.incision_time = base_time + timedelta(days=i, minutes=45)
        s.surgeon = f"张{i+1}主任"
        s.dept = ["骨科", "心外科", "普外科", "泌尿外科", "骨科"][i]
        s.surgery_type = "髋关节置换"
        surgeries.append(s)
    return surgeries


def create_mock_deviations(surgeries):
    """创建模拟偏差数据"""
    deviations = []
    deviation_types = [DeviationType.COMPLIANT, DeviationType.EARLY, DeviationType.LATE, DeviationType.NOT_GIVEN, DeviationType.COMPLIANT]
    severities = [Severity.NONE, Severity.MINOR, Severity.SEVERE, Severity.SEVERE, Severity.NONE]
    time_diffs = [45, 20, 90, None, 55]
    notes = ["合规：切皮前45分钟给药", "过早给药：切皮前20分钟", "过晚给药：切皮前90分钟", "未给药", "合规：切皮前55分钟给药"]

    for i, surgery in enumerate(surgeries):
        dev = MagicMock()
        dev.surgery_id = surgery.id
        dev.deviation_type = deviation_types[i]
        dev.severity = severities[i]
        dev.time_difference_minutes = time_diffs[i]
        dev.deviation_note = notes[i]
        deviations.append(dev)
    return deviations


class TestHtmlReporter:
    """HtmlReporter 测试类"""

    def test_reporter_init(self):
        """测试报告器初始化"""
        reporter = HtmlReporter()
        assert reporter is not None
        assert reporter.template_dir is not None

    def test_reporter_init_with_template_dir(self):
        """测试指定模板目录初始化"""
        temp_dir = tempfile.mkdtemp()
        reporter = HtmlReporter(template_dir=temp_dir)
        assert reporter.template_dir == temp_dir

    def test_prepare_dashboard_data(self):
        """测试数据准备"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = HtmlReporter()
        data = reporter._prepare_dashboard_data(deviations, surgeries)

        assert 'title' in data
        assert 'generated_at' in data
        assert 'total_surgeries' in data
        assert 'compliance_rate' in data
        assert 'dept_stats' in data
        assert 'daily_stats' in data
        assert 'severe_cases' in data
        assert 'deviation_distribution' in data
        assert 'heatmap_data' in data

    def test_prepare_dashboard_data_empty(self):
        """测试空数据准备"""
        reporter = HtmlReporter()
        data = reporter._prepare_dashboard_data([], [])

        assert data['total_surgeries'] == 0
        assert data['compliance_rate'] == 0
        assert data['dept_stats'] == []
        assert data['severe_cases'] == []

    def test_calculate_dept_stats(self):
        """测试科室统计计算"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)
        surgery_map = {s.id: s for s in surgeries}

        reporter = HtmlReporter()
        dept_stats = reporter._calculate_dept_stats(deviations, surgery_map)

        assert len(dept_stats) > 0
        for stat in dept_stats:
            assert 'dept' in stat
            assert 'total' in stat
            assert 'compliant' in stat
            assert 'rate' in stat

    def test_calculate_daily_stats(self):
        """测试每日统计计算"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)
        surgery_map = {s.id: s for s in surgeries}

        reporter = HtmlReporter()
        daily_stats = reporter._calculate_daily_stats(deviations, surgery_map)

        assert len(daily_stats) > 0
        for stat in daily_stats:
            assert 'date' in stat
            assert 'total' in stat
            assert 'compliant' in stat
            assert 'rate' in stat

    def test_prepare_severe_cases(self):
        """测试严重偏差明细准备"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)
        surgery_map = {s.id: s for s in surgeries}
        dept_map = {s.id: s.dept for s in surgeries}
        surgeon_map = {s.id: s.surgeon for s in surgeries}

        reporter = HtmlReporter()
        severe_cases = reporter._prepare_severe_cases(deviations, surgery_map, dept_map, surgeon_map)

        # 应该有2个严重偏差（索引2和3）
        assert len(severe_cases) == 2
        for case in severe_cases:
            assert 'surgery_id' in case
            assert 'dept' in case
            assert 'surgeon' in case
            assert 'deviation_type' in case
            assert 'time_diff' in case

    def test_prepare_heatmap_data(self):
        """测试热力图数据准备"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)
        surgery_map = {s.id: s for s in surgeries}

        reporter = HtmlReporter()
        heatmap_data = reporter._prepare_heatmap_data(deviations, surgery_map)

        assert 'depts' in heatmap_data
        assert 'types' in heatmap_data
        assert 'type_labels' in heatmap_data
        assert 'matrix' in heatmap_data
        assert len(heatmap_data['depts']) > 0
        assert len(heatmap_data['types']) == 4

    def test_get_deviation_type_text(self):
        """测试偏差类型文本获取"""
        reporter = HtmlReporter()
        assert reporter._get_deviation_type_text(DeviationType.COMPLIANT) == '合规'
        assert reporter._get_deviation_type_text(DeviationType.EARLY) == '过早'
        assert reporter._get_deviation_type_text(DeviationType.LATE) == '过晚'
        assert reporter._get_deviation_type_text(DeviationType.NOT_GIVEN) == '未给药'

    def test_generate_dashboard(self):
        """测试HTML看板生成"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = HtmlReporter()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, 'dashboard.html')
            result_path = reporter.generate_dashboard(deviations, surgeries, output_path)

            assert result_path == output_path
            assert os.path.exists(output_path)

            # 验证HTML内容
            with open(output_path, 'r', encoding='utf-8') as f:
                content = f.read()
                assert '围手术期抗生素给药时机分析看板' in content
                assert 'Chart.js' in content or 'chart.js' in content.lower()

    def test_generate_dashboard_creates_directory(self):
        """测试HTML生成时自动创建目录"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = HtmlReporter()

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, 'subdir', 'dashboard.html')
            result_path = reporter.generate_dashboard(deviations, surgeries, output_path)

            assert result_path == output_path
            assert os.path.exists(output_path)

    def test_generate_html_standalone(self):
        """测试内嵌模板生成HTML"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = HtmlReporter()
        data = reporter._prepare_dashboard_data(deviations, surgeries)
        html_content = reporter._generate_html_standalone(data)

        assert '围手术期抗生素给药时机分析看板' in html_content
        assert '<!DOCTYPE html>' in html_content
        assert 'Chart.js' in html_content or 'chart.js' in html_content.lower()
        assert '</html>' in html_content

    def test_colors_defined(self):
        """测试颜色配置"""
        reporter = HtmlReporter()

        assert reporter.DEVIATION_COLORS['compliant'] == '#28a745'
        assert reporter.DEVIATION_COLORS['early'] == '#ffc107'
        assert reporter.DEVIATION_COLORS['late'] == '#fd7e14'
        assert reporter.DEVIATION_COLORS['not_given'] == '#dc3545'

    def test_create_reporter_function(self):
        """测试便捷函数"""
        reporter = HtmlReporter()
        assert reporter is not None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])