"""
关联引擎测试
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta
from src.correlation_engine import CorrelationEngine
from src.models import Surgery, PharmacyRecord


class MockSession:
    """模拟数据库 session"""
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


_surgery_counter = 0

def create_test_surgery(patient_id='P001', surgery_id='S001', incision_hour_offset=0):
    """创建测试用手术记录"""
    global _surgery_counter
    _surgery_counter += 1
    base_time = datetime(2024, 1, 15, 10, 0, 0) + timedelta(hours=incision_hour_offset)
    return Surgery(
        id=_surgery_counter,
        patient_id=patient_id,
        surgery_id=surgery_id,
        scheduled_time=base_time - timedelta(minutes=45),
        incision_time=base_time,
        surgeon='张医生',
        dept='骨科',
        surgery_type='骨折内固定'
    )


_pharmacy_counter = 0

def create_test_pharmacy_record(patient_id='P001', drug_name='头孢唑林', dispense_hour_offset=-0.5):
    """创建测试用发药记录"""
    global _pharmacy_counter
    _pharmacy_counter += 1
    base_time = datetime(2024, 1, 15, 10, 0, 0) + timedelta(hours=dispense_hour_offset)
    return PharmacyRecord(
        id=_pharmacy_counter,
        patient_id=patient_id,
        drug_name=drug_name,
        dispense_time=base_time,
        dose='1g',
        ward='骨科病房'
    )


def test_match_within_window():
    """测试：发药记录在时间窗口内"""
    engine = CorrelationEngine(time_window_hours=2)

    # 手术切皮时间 10:00，发药时间 9:30（切皮前30分钟）
    surgery = create_test_surgery(incision_hour_offset=0)
    pharmacy = create_test_pharmacy_record(dispense_hour_offset=-0.5)

    result = engine.match(surgery, [pharmacy])

    assert result is not None, "应该在时间窗口内匹配到发药记录"
    assert result.drug_name == '头孢唑林', "匹配的药品名称不正确"
    print("✓ 测试：发药记录在时间窗口内 - 通过")


def test_match_outside_window():
    """测试：发药记录在时间窗口外"""
    engine = CorrelationEngine(time_window_hours=2)

    # 手术切皮时间 10:00，发药时间 7:00（切皮前3小时，超出2小时窗口）
    surgery = create_test_surgery(incision_hour_offset=0)
    pharmacy = create_test_pharmacy_record(dispense_hour_offset=-3)

    result = engine.match(surgery, [pharmacy])

    assert result is None, "时间窗口外不应匹配"
    print("✓ 测试：发药记录在时间窗口外 - 通过")


def test_match_no_pharmacy_records():
    """测试：无发药记录"""
    engine = CorrelationEngine(time_window_hours=2)

    surgery = create_test_surgery()
    result = engine.match(surgery, [])

    assert result is None, "无发药记录时应返回 None"
    print("✓ 测试：无发药记录 - 通过")


def test_match_different_patient():
    """测试：不同患者不应匹配"""
    engine = CorrelationEngine(time_window_hours=2)

    surgery = create_test_surgery(patient_id='P001')
    pharmacy = create_test_pharmacy_record(patient_id='P002')  # 不同患者

    result = engine.match(surgery, [pharmacy])

    assert result is None, "不同患者不应匹配"
    print("✓ 测试：不同患者不应匹配 - 通过")


def test_calculate_time_difference():
    """测试：时间差计算"""
    engine = CorrelationEngine()

    surgery = create_test_surgery(incision_hour_offset=0)
    # 发药时间比切皮时间早30分钟
    pharmacy = create_test_pharmacy_record(dispense_hour_offset=-0.5)

    diff = engine.calculate_time_difference(surgery, pharmacy)

    # 新约定：切皮前给药返回正值（incision - dispense）
    assert abs(diff - 30) < 1, f"时间差应为 30 分钟，实际为 {diff}"
    print("✓ 测试：时间差计算（给药在切皮前）- 通过")


def test_correlate_multiple_surgeries():
    """测试：关联多台手术"""
    engine = CorrelationEngine(time_window_hours=2)

    # P001: 手术10:00,药房09:30 (within 2h window) -> match
    # P002: 手术12:00, 药房11:30 (within 2h window) -> match
    # P003: 手术14:00, 无药房记录 -> 不匹配
    surgeries = [
        create_test_surgery(patient_id='P001', surgery_id='S001', incision_hour_offset=0),
        create_test_surgery(patient_id='P002', surgery_id='S002', incision_hour_offset=2),
        create_test_surgery(patient_id='P003', surgery_id='S003', incision_hour_offset=4),
    ]

    pharmacy_records = [
        create_test_pharmacy_record(patient_id='P001', dispense_hour_offset=-0.5),  # 09:30
        create_test_pharmacy_record(patient_id='P002', dispense_hour_offset=1.5), # 11:30 (1.5h after 10:00 base)
    ]

    correlations = engine.correlate(surgeries, pharmacy_records)

    assert len(correlations) == 3, f"应生成3条关联记录，实际 {len(correlations)}"
    assert engine.stats['matched'] == 2, "应匹配2台手术"
    assert engine.stats['unmatched'] == 1, "应有1台手术未匹配"
    print("✓ 测试：关联多台手术 - 通过")


def test_correlate_multiple_pharmacy_records():
    """测试：一台手术多条发药记录，取最近的一条"""
    engine = CorrelationEngine(time_window_hours=2)

    surgery = create_test_surgery(patient_id='P001', incision_hour_offset=0)

    # 同一患者多个发药时间
    pharmacy_records = [
        create_test_pharmacy_record(patient_id='P001', dispense_hour_offset=-1.5),  # 1.5小时前
        create_test_pharmacy_record(patient_id='P001', dispense_hour_offset=-0.5),  # 0.5小时前（最近）
        create_test_pharmacy_record(patient_id='P001', dispense_hour_offset=-1), # 1小时前
    ]

    matched = engine.match(surgery, pharmacy_records)

    assert matched is not None, "应该匹配到发药记录"
    # 应该选择离切皮时间最近的 -0.5 小时那条
    assert matched.dispense_time == pharmacy_records[1].dispense_time, "应选择最近的发药记录"
    print("✓ 测试：一台手术多条发药记录取最近 - 通过")


def test_time_difference_before_incision():
    """测试：给药在切皮前的情况"""
    engine = CorrelationEngine()

    surgery = create_test_surgery(incision_hour_offset=0)
    #9:30 发药，10:00 切皮，差值为 +30 分钟（新约定：切皮前为正）
    pharmacy = create_test_pharmacy_record(dispense_hour_offset=-0.5)

    diff = engine.calculate_time_difference(surgery, pharmacy)

    assert diff > 0, "给药在切皮前，时间差应为正（新约定）"
    print("✓ 测试：给药在切皮前的时间差计算 - 通过")


def test_time_difference_after_incision():
    """测试：给药在切皮后的情况"""
    engine = CorrelationEngine()

    surgery = create_test_surgery(incision_hour_offset=0)
    # 10:30 发药，10:00 切皮，差值为 -30 分钟（新约定：切皮后为负）
    pharmacy = create_test_pharmacy_record(dispense_hour_offset=0.5)

    diff = engine.calculate_time_difference(surgery, pharmacy)

    assert diff < 0, "给药在切皮后，时间差应为负（新约定）"
    print("✓ 测试：给药在切皮后的时间差计算 - 通过")


def reset_counters():
    """重置计数器，确保每个测试使用独立的ID"""
    global _surgery_counter, _pharmacy_counter
    _surgery_counter = 0
    _pharmacy_counter = 0


if __name__ == '__main__':
    print("=" * 50)
    print("关联引擎测试")
    print("=" * 50)

    reset_counters()
    test_match_within_window()
    reset_counters()
    test_match_outside_window()
    reset_counters()
    test_match_no_pharmacy_records()
    reset_counters()
    test_match_different_patient()
    reset_counters()
    test_calculate_time_difference()
    reset_counters()
    test_correlate_multiple_surgeries()
    reset_counters()
    test_correlate_multiple_pharmacy_records()
    reset_counters()
    test_time_difference_before_incision()
    reset_counters()
    test_time_difference_after_incision()

    print("=" * 50)
    print("所有测试通过!")
    print("=" * 50)