"""
数据验证和清洗模块测试
"""
import pytest
from datetime import datetime, timedelta
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.validators import (
    parse_datetime,
    validate_time_range,
    fill_missing_incision_time,
    validate_patient_id,
    validate_surgery_id,
    validate_time_difference,
    normalize_drug_name,
    validate_dose,
    ValidationResult,
    validate_record
)


class TestParseDatetime:
    """测试时间解析功能"""

    def test_parse_iso_format(self):
        """测试 ISO 格式解析"""
        result = parse_datetime("2024-01-15T10:30:00")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15
        assert result.hour == 10
        assert result.minute == 30

    def test_parse_chinese_format(self):
        """测试中文格式解析"""
        result = parse_datetime("2024-01-15 10:30:00")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_slash_format(self):
        """测试斜杠分隔格式解析"""
        result = parse_datetime("2024/01/15 10:30")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_date_only(self):
        """测试纯日期格式"""
        result = parse_datetime("2024-01-15")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_compact_format(self):
        """测试紧凑格式解析"""
        result = parse_datetime("20240115")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_parse_excel_serial(self):
        """测试 Excel 日期序列号解析"""
        # 2024-01-15 对应的 Excel 序列号大约是 45292
        result = parse_datetime("45292")
        assert result is not None
        assert result.year == 2024

    def test_parse_none(self):
        """测试 None 输入"""
        assert parse_datetime(None) is None

    def test_parse_empty_string(self):
        """测试空字符串输入"""
        assert parse_datetime("") is None
        assert parse_datetime("   ") is None

    def test_parse_invalid_format(self):
        """测试无效格式"""
        assert parse_datetime("not a date") is None
        assert parse_datetime("2024-13-45") is None  # 不存在的日期

    def test_parse_already_datetime(self):
        """测试已经是 datetime 对象的输入"""
        dt = datetime(2024, 1, 15, 10, 30)
        assert parse_datetime(dt) == dt


class TestValidateTimeRange:
    """测试时间范围验证"""

    def test_valid_range(self):
        """测试有效时间范围"""
        dt = datetime(2024, 6, 15, 10, 30)
        valid, msg = validate_time_range(dt)
        assert valid is True
        assert msg == ""

    def test_too_early(self):
        """测试时间过早"""
        dt = datetime(2019, 6, 15, 10, 30)
        valid, msg = validate_time_range(dt, min_year=2020)
        assert valid is False
        assert "早于最小允许年份" in msg

    def test_too_late(self):
        """测试时间过晚"""
        dt = datetime(2031, 6, 15, 10, 30)
        valid, msg = validate_time_range(dt, max_year=2030)
        assert valid is False
        assert "晚于最大允许年份" in msg

    def test_none_input(self):
        """测试 None 输入"""
        valid, msg = validate_time_range(None)
        assert valid is False
        assert "为空" in msg


class TestFillMissingIncisionTime:
    """测试缺失切皮时间填充"""

    def test_normal_estimation(self):
        """测试正常估算"""
        scheduled = datetime(2024, 6, 15, 8, 0)
        estimated, is_estimated = fill_missing_incision_time(scheduled, avg_prep_minutes=45)
        assert estimated == datetime(2024, 6, 15, 8, 45)
        assert is_estimated is True

    def test_custom_prep_time(self):
        """测试自定义准备时间"""
        scheduled = datetime(2024, 6, 15, 8, 0)
        estimated, is_estimated = fill_missing_incision_time(scheduled, avg_prep_minutes=60)
        assert estimated == datetime(2024, 6, 15, 9, 0)
        assert is_estimated is True

    def test_none_scheduled(self):
        """测试 None 排程时间"""
        estimated, is_estimated = fill_missing_incision_time(None)
        assert estimated is None
        assert is_estimated is False


class TestValidatePatientId:
    """测试患者ID验证"""

    def test_valid_numeric(self):
        """测试纯数字ID"""
        valid, msg = validate_patient_id("12345678")
        assert valid is True
        assert msg == ""

    def test_valid_with_prefix(self):
        """测试带前缀ID"""
        valid, msg = validate_patient_id("P12345678")
        assert valid is True
        assert msg == ""

    def test_valid_alphanumeric(self):
        """测试字母数字组合ID"""
        valid, msg = validate_patient_id("A1234567B")
        assert valid is True
        assert msg == ""

    def test_empty(self):
        """测试空ID"""
        valid, msg = validate_patient_id("")
        assert valid is False
        assert "为空" in msg

    def test_none(self):
        """测试 None ID"""
        valid, msg = validate_patient_id(None)
        assert valid is False

    def test_too_short(self):
        """测试过短ID"""
        valid, msg = validate_patient_id("123")
        assert valid is False
        assert "太短" in msg

    def test_too_long(self):
        """测试过长ID"""
        valid, msg = validate_patient_id("A" * 35)
        assert valid is False
        assert "太长" in msg

    def test_invalid_characters(self):
        """测试包含非法字符"""
        valid, msg = validate_patient_id("123-456-789")
        assert valid is False
        assert "非法字符" in msg


class TestValidateSurgeryId:
    """测试手术ID验证"""

    def test_valid_surgery_id(self):
        """测试有效手术ID"""
        valid, msg = validate_surgery_id("SURG-2024-001")
        assert valid is True
        assert msg == ""

    def test_empty(self):
        """测试空ID"""
        valid, msg = validate_surgery_id("")
        assert valid is False
        assert "为空" in msg

    def test_too_short(self):
        """测试过短ID"""
        valid, msg = validate_surgery_id("AB")
        assert valid is False
        assert "太短" in msg


class TestValidateTimeDifference:
    """测试时间差验证"""

    def test_normal_difference(self):
        """测试正常时间差"""
        dispense = datetime(2024, 6, 15, 7, 30)  # 07:30 给药
        incision = datetime(2024, 6, 15, 8, 0)   # 08:00 切皮
        valid, msg, diff = validate_time_difference(dispense, incision)
        assert valid is True
        assert diff == 30  # 30 分钟

    def test_early_giving(self):
        """测试过早给药（早于切皮 2 小时以上）"""
        dispense = datetime(2024, 6, 15, 5, 0)   # 05:00 给药（早 3 小时）
        incision = datetime(2024, 6, 15, 8, 0)  # 08:00 切皮
        valid, msg, diff = validate_time_difference(dispense, incision)
        assert valid is False
        assert "超过 120 分钟" in msg

    def test_late_giving(self):
        """测试过晚给药（晚于切皮）"""
        dispense = datetime(2024, 6, 15, 9, 30)  # 09:30 给药（晚 90 分钟）
        incision = datetime(2024, 6, 15, 8, 0)   # 08:00 切皮
        valid, msg, diff = validate_time_difference(dispense, incision)
        assert valid is False
        assert "晚于切皮时间" in msg

    def test_none_inputs(self):
        """测试 None 输入"""
        valid, msg, diff = validate_time_difference(None, datetime.now())
        assert valid is False
        assert "为空" in msg


class TestNormalizeDrugName:
    """测试药品名称标准化"""

    def test_normal_name(self):
        """测试正常名称"""
        assert normalize_drug_name("头孢唑林") == "头孢唑林"

    def test_lowercase(self):
        """测试小写转换"""
        assert normalize_drug_name("cefazolin") == "Cefazolin"

    def test_extra_spaces(self):
        """测试多余空格"""
        assert normalize_drug_name("  头孢   唑林  ") == "头孢 唑林"

    def test_empty(self):
        """测试空名称"""
        assert normalize_drug_name("") == ""
        assert normalize_drug_name(None) == ""


class TestValidateDose:
    """测试剂量验证"""

    def test_valid_grams(self):
        """测试有效克剂量"""
        valid, msg = validate_dose("1.5g")
        assert valid is True
        assert msg == ""

    def test_valid_milligrams(self):
        """测试有效毫克剂量"""
        valid, msg = validate_dose("100mg")
        assert valid is True
        assert msg == ""

    def test_valid_ml(self):
        """测试有效毫升剂量"""
        valid, msg = validate_dose("10ml")
        assert valid is True
        assert msg == ""

    def test_empty_dose(self):
        """测试空剂量（可选）"""
        valid, msg = validate_dose("")
        assert valid is True
        assert msg == ""

    def test_invalid_format(self):
        """测试无效格式"""
        valid, msg = validate_dose("abc")
        assert valid is False
        assert "格式不标准" in msg


class TestValidationResult:
    """测试验证结果容器"""

    def test_empty_result(self):
        """测试空结果"""
        result = ValidationResult()
        assert result.is_valid() is True
        assert len(result.errors) == 0
        assert len(result.warnings) == 0

    def test_add_error(self):
        """测试添加错误"""
        result = ValidationResult()
        result.add_error('field1', 'error message')
        assert result.is_valid() is False
        assert len(result.errors) == 1
        assert 'field1' in result.errors[0]

    def test_add_warning(self):
        """测试添加警告"""
        result = ValidationResult()
        result.add_warning('field1', 'warning message')
        assert result.is_valid() is True
        assert len(result.warnings) == 1

    def test_add_fixed_value(self):
        """测试添加修复值"""
        result = ValidationResult()
        result.add_fixed_value('field1', 'old', 'new')
        assert 'field1' in result.fixed_values


class TestValidateRecord:
    """测试记录验证"""

    def test_validate_surgery_record(self):
        """测试手术记录验证"""
        record = {
            'patient_id': 'P12345678',
            'surgery_id': 'SURG-001',
            'scheduled_time': '2024-06-15 08:00:00',
            'incision_time': '2024-06-15 08:45:00',
            'dept': '骨科'
        }
        result = validate_record(record, record_type='surgery')
        assert result.is_valid() is True

    def test_validate_surgery_missing_fields(self):
        """测试手术记录缺失字段"""
        record = {
            'patient_id': 'P12345678',
            # 缺少 surgery_id
            'scheduled_time': '2024-06-15 08:00:00'
        }
        result = validate_record(record, record_type='surgery')
        assert result.is_valid() is False
        assert any('surgery_id' in err for err in result.errors)

    def test_validate_pharmacy_record(self):
        """测试药房记录验证"""
        record = {
            'patient_id': 'P12345678',
            'drug_name': '头孢唑林',
            'dispense_time': '2024-06-15 07:30:00',
            'dose': '1g'
        }
        result = validate_record(record, record_type='pharmacy')
        assert result.is_valid() is True

    def test_validate_pharmacy_missing_drug(self):
        """测试药房记录缺失药品"""
        record = {
            'patient_id': 'P12345678',
            'drug_name': '',
            'dispense_time': '2024-06-15 07:30:00'
        }
        result = validate_record(record, record_type='pharmacy')
        assert result.is_valid() is False
        assert any('drug_name' in err for err in result.errors)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])