"""
导出功能测试 - 测试HTML看板导出、PDF导出、CSV导出功能
"""
import os
import sys
import tempfile
import csv
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

# 添加项目根目录到 path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from src.models import Surgery, PharmacyRecord, DeviationRecord, DeviationType, Severity
from src.reports.html_reporter import HtmlReporter
from src.analytics import DeptStats


class TestExportCSV:
    """CSV导出功能测试"""

    def setup_method(self):
        """设置测试数据"""
        self.reporter = HtmlReporter()
        self.temp_dir = tempfile.mkdtemp()

        # 创建模拟手术记录
        self.surgeries = [
            MagicMock(spec=Surgery)
        ]
        self.surgeries[0].id = 1
        self.surgeries[0].surgery_id = "SURG001"
        self.surgeries[0].patient_id = "P001"
        self.surgeries[0].dept = "骨科"
        self.surgeries[0].surgeon = "张医生"
        self.surgeries[0].surgery_type = "关节置换"
        self.surgeries[0].incision_time = datetime(2024, 1, 15, 9, 0)
        self.surgeries[0].scheduled_time = datetime(2024, 1, 15, 8, 30)

        # 创建模拟偏差记录
        self.deviations = [
            MagicMock(spec=DeviationRecord)
        ]
        self.deviations[0].surgery_id = 1
        self.deviations[0].deviation_type = DeviationType.EARLY
        self.deviations[0].severity = Severity.MINOR
        self.deviations[0].time_difference_minutes = 20
        self.deviations[0].deviation_note = "过早给药"

    def test_export_dept_stats_csv_list(self):
        """测试导出科室统计CSV（列表格式）"""
        dept_stats_list = [
            {
                'dept': '骨科',
                'total': 50,
                'compliant': 40,
                'early': 5,
                'late': 3,
                'not_given': 2,
                'severe': 2,
                'rate': 80.0
            },
            {
                'dept': '心外科',
                'total': 30,
                'compliant': 27,
                'early': 1,
                'late': 1,
                'not_given': 1,
                'severe': 1,
                'rate': 90.0
            }
        ]

        output_path = os.path.join(self.temp_dir, 'dept_stats.csv')
        result = self.reporter.export_dept_stats_csv(dept_stats_list, output_path)

        assert result == output_path
        assert os.path.exists(output_path)

        # 验证CSV内容
        with open(output_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 2
        assert rows[0]['科室'] == '骨科'
        assert rows[0]['总手术数'] == '50'
        assert rows[0]['合规率(%)'] == '80.0'
        assert rows[1]['科室'] == '心外科'

    def test_export_dept_stats_csv_dict(self):
        """测试导出科室统计CSV（字典格式，来自Analytics）"""
        dept_stats_dict = {
            '骨科': DeptStats(
                dept='骨科',
                total=50,
                compliant=40,
                early=5,
                late=3,
                not_given=2,
                severe=2,
                compliance_rate=80.0
            ),
            '心外科': DeptStats(
                dept='心外科',
                total=30,
                compliant=27,
                early=1,
                late=1,
                not_given=1,
                severe=1,
                compliance_rate=90.0
            )
        }

        output_path = os.path.join(self.temp_dir, 'dept_stats_dict.csv')
        result = self.reporter.export_dept_stats_csv(dept_stats_dict, output_path)

        assert result == output_path
        assert os.path.exists(output_path)

        # 验证CSV内容
        with open(output_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 2
        assert rows[0]['科室'] == '骨科'
        assert rows[1]['科室'] == '心外科'

    def test_export_deviations_csv(self):
        """测试导出偏差明细CSV"""
        output_path = os.path.join(self.temp_dir, 'deviations.csv')
        result = self.reporter.export_deviations_csv(self.deviations, self.surgeries, output_path)

        assert result == output_path
        assert os.path.exists(output_path)

        # 验证CSV内容
        with open(output_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 1
        assert rows[0]['手术ID'] == 'SURG001'
        assert rows[0]['患者ID'] == 'P001'
        assert rows[0]['科室'] == '骨科'
        assert rows[0]['偏差类型'] == '过早'
        assert rows[0]['严重程度'] == 'minor'
        assert rows[0]['时间差'] == '切皮前20分钟'
        assert rows[0]['说明'] == '过早给药'

    def test_export_deviations_csv_late(self):
        """测试导出偏差明细CSV（过晚情况）"""
        # 设置过晚的偏差
        self.deviations[0].deviation_type = DeviationType.LATE
        self.deviations[0].time_difference_minutes = 90

        output_path = os.path.join(self.temp_dir, 'deviations_late.csv')
        result = self.reporter.export_deviations_csv(self.deviations, self.surgeries, output_path)

        assert os.path.exists(output_path)

        with open(output_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert rows[0]['偏差类型'] == '过晚'
        assert rows[0]['时间差'] == '切皮前90分钟'

    def test_export_deviations_csv_not_given(self):
        """测试导出偏差明细CSV（未给药情况）"""
        self.deviations[0].deviation_type = DeviationType.NOT_GIVEN
        self.deviations[0].time_difference_minutes = None

        output_path = os.path.join(self.temp_dir, 'deviations_not_given.csv')
        result = self.reporter.export_deviations_csv(self.deviations, self.surgeries, output_path)

        assert os.path.exists(output_path)

        with open(output_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert rows[0]['偏差类型'] == '未给药'
        assert rows[0]['时间差'] == 'N/A'


class TestExportPDF:
    """PDF导出功能测试"""

    def setup_method(self):
        """设置测试数据"""
        self.reporter = HtmlReporter()
        self.temp_dir = tempfile.mkdtemp()

    def test_export_pdf_no_library(self):
        """测试PDF导出（无PDF库时抛出正确错误）"""
        html_path = os.path.join(self.temp_dir, 'test.html')
        pdf_path = os.path.join(self.temp_dir, 'test.pdf')

        # 创建测试HTML文件
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write('<html><body>Test</body></html>')

        # 模拟两个库都不可用
        with patch.dict('sys.modules', {'weasyprint': None, 'pdfkit': None}):
            with pytest.raises(ImportError) as exc_info:
                self.reporter.export_pdf(html_path, pdf_path)

            assert "PDF导出需要安装 weasyprint 或 pdfkit" in str(exc_info.value)

    def test_export_pdf_creates_file(self):
        """测试PDF导出（使用weasyprint时）"""
        html_path = os.path.join(self.temp_dir, 'test.html')
        pdf_path = os.path.join(self.temp_dir, 'test.pdf')

        # 创建测试HTML文件
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write('<html><body>Test</body></html>')

        # Mock weasyprint
        mock_weasyhtml = MagicMock()
        mock_weasyhtml.return_value.write_pdf = MagicMock()

        with patch.dict('sys.modules', {'weasyprint': MagicMock(HTML=lambda filename: mock_weasyhtml())}):
            # 重新创建reporter以避免之前的import
            from importlib import reload
            import src.reports.html_reporter as hr_module
            reload(hr_module)
            reporter = hr_module.HtmlReporter()
            result = reporter.export_pdf(html_path, pdf_path)

            assert result == pdf_path


class TestExportEdgeCases:
    """导出功能边界情况测试"""

    def setup_method(self):
        """设置测试数据"""
        self.reporter = HtmlReporter()
        self.temp_dir = tempfile.mkdtemp()

    def test_export_empty_deviations(self):
        """测试导出空的偏差列表"""
        surgeries = []
        deviations = []

        output_path = os.path.join(self.temp_dir, 'empty_deviations.csv')
        result = self.reporter.export_deviations_csv(deviations, surgeries, output_path)

        # 空列表不应创建文件
        assert not os.path.exists(output_path)

    def test_export_creates_directory(self):
        """测试导出时自动创建目录"""
        nested_path = os.path.join(self.temp_dir, 'nested', 'dept_stats.csv')
        dept_stats = [{'dept': '测试', 'total': 10, 'compliant': 8, 'early': 1, 'late': 1, 'not_given': 0, 'severe': 0, 'rate': 80.0}]

        result = self.reporter.export_dept_stats_csv(dept_stats, nested_path)

        assert result == nested_path
        assert os.path.exists(nested_path)

    def test_time_diff_negative(self):
        """测试切皮后给药（负时间差）"""
        surgeries = [MagicMock(spec=Surgery)]
        surgeries[0].id = 1
        surgeries[0].surgery_id = "SURG001"
        surgeries[0].patient_id = "P001"
        surgeries[0].dept = "骨科"
        surgeries[0].surgeon = "张医生"
        surgeries[0].surgery_type = "关节置换"
        surgeries[0].incision_time = datetime(2024, 1, 15, 9, 0)
        surgeries[0].scheduled_time = datetime(2024, 1, 15, 8, 30)

        deviations = [MagicMock(spec=DeviationRecord)]
        deviations[0].surgery_id = 1
        deviations[0].deviation_type = DeviationType.LATE
        deviations[0].severity = Severity.SEVERE
        deviations[0].time_difference_minutes = -15 # 切皮后15分钟

        output_path = os.path.join(self.temp_dir, 'late_after_incision.csv')
        self.reporter.export_deviations_csv(deviations, surgeries, output_path)

        with open(output_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert rows[0]['时间差'] == '切皮后15分钟'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])