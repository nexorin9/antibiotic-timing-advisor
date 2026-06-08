"""
Rich Reporter 测试
"""
import sys
sys.path.insert(0, '.')

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from src.reports.rich_reporter import RichReporter, DOUBLE_BOX, ROUNDED_BOX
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
    for i, surgery in enumerate(surgeries):
        dev = MagicMock(spec=DeviationRecord)
        dev.surgery_id = surgery.id
        dev.deviation_type = [DeviationType.COMPLIANT, DeviationType.EARLY, DeviationType.LATE, DeviationType.NOT_GIVEN, DeviationType.COMPLIANT][i]
        dev.severity = [Severity.NONE, Severity.MINOR, Severity.SEVERE, Severity.SEVERE, Severity.NONE][i]
        dev.time_difference_minutes = [45, 20, 90, None, 55][i]
        dev.deviation_note = ["合规：切皮前45分钟给药", "过早给药：切皮前20分钟", "过晚给药：切皮前90分钟", "未给药", "合规：切皮前55分钟给药"][i]
        deviations.append(dev)
    return deviations


class TestRichReporter:
    """RichReporter 测试类"""

    def test_reporter_init(self):
        """测试报告器初始化"""
        reporter = RichReporter()
        assert reporter is not None
        assert reporter.console is not None

    def test_report_summary_with_data(self):
        """测试汇总报告生成"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = RichReporter()
        # 不应抛出异常
        reporter.report_summary(deviations, surgeries)

    def test_report_summary_empty(self):
        """测试空数据汇总报告"""
        reporter = RichReporter()
        # 不应抛出异常
        reporter.report_summary([], [])

    def test_report_by_dept(self):
        """测试科室报告生成"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = RichReporter()
        reporter.report_by_dept(deviations, surgeries)

    def test_report_severe_cases(self):
        """测试严重偏差报告"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = RichReporter()
        reporter.report_severe_cases(deviations, surgeries)

    def test_report_severe_cases_empty(self):
        """测试无严重偏差情况"""
        surgeries = create_mock_surgeries()
        # 所有偏差都合规
        deviations = []
        for surgery in surgeries:
            dev = MagicMock(spec=DeviationRecord)
            dev.surgery_id = surgery.id
            dev.deviation_type = DeviationType.COMPLIANT
            dev.severity = Severity.NONE
            deviations.append(dev)

        reporter = RichReporter()
        reporter.report_severe_cases(deviations, surgeries)

    def test_report_timeline(self):
        """测试时间趋势报告"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = RichReporter()
        reporter.report_timeline(deviations, surgeries)

    def test_report_full(self):
        """测试完整报告生成"""
        surgeries = create_mock_surgeries()
        deviations = create_mock_deviations(surgeries)

        reporter = RichReporter()
        reporter.report_full(deviations, surgeries)

    def test_get_compliance_emoji(self):
        """测试合规率表情符号"""
        reporter = RichReporter()
        assert reporter._get_compliance_emoji(95) == "🟢"
        assert reporter._get_compliance_emoji(85) == "🟡"
        assert reporter._get_compliance_emoji(75) == "🟠"
        assert reporter._get_compliance_emoji(65) == "🔴"

    def test_get_compliance_text(self):
        """测试合规率文本"""
        reporter = RichReporter()
        assert reporter._get_compliance_text(95) == "优秀"
        assert reporter._get_compliance_text(85) == "良好"
        assert reporter._get_compliance_text(75) == "需改进"
        assert reporter._get_compliance_text(65) == "需重点整改"

    def test_get_rate_color(self):
        """测试合规率颜色"""
        reporter = RichReporter()
        assert reporter._get_rate_color(95) == "green"
        assert reporter._get_rate_color(85) == "yellow"
        assert reporter._get_rate_color(75) == "orange1"
        assert reporter._get_rate_color(65) == "red"

    def test_get_risk_level(self):
        """测试风险等级"""
        reporter = RichReporter()
        assert "低风险" in reporter._get_risk_level(95)
        assert "中风险" in reporter._get_risk_level(85)
        assert "较高风险" in reporter._get_risk_level(75)
        assert "高风险" in reporter._get_risk_level(65)

    def test_get_deviation_type_text(self):
        """测试偏差类型文本"""
        reporter = RichReporter()
        assert "合规" in reporter._get_deviation_type_text(DeviationType.COMPLIANT)
        assert "过早" in reporter._get_deviation_type_text(DeviationType.EARLY)
        assert "过晚" in reporter._get_deviation_type_text(DeviationType.LATE)
        assert "未给药" in reporter._get_deviation_type_text(DeviationType.NOT_GIVEN)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])