#!/usr/bin/env python3
"""
测试模拟数据生成器
"""
import os
import sys
import csv
import tempfile
import pytest

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.generate_mock_data import (
    MockDataGenerator,
    DEPARTMENTS,
    ANTIBIOTICS,
    DEVIATION_DISTRIBUTION
)


class TestMockDataGenerator:
    """测试 MockDataGenerator 类"""

    def test_generator_initialization(self):
        """测试生成器初始化"""
        gen = MockDataGenerator(random_seed=42)
        assert gen is not None
        assert gen.base_date.year == 2024

    def test_generate_patient_id(self):
        """测试患者ID生成"""
        gen = MockDataGenerator()
        assert gen.generate_patient_id(1) == "P00001"
        assert gen.generate_patient_id(123) == "P00123"

    def test_generate_surgery_id(self):
        """测试手术ID生成"""
        from datetime import datetime
        gen = MockDataGenerator()
        date = datetime(2024, 6, 15)
        assert gen.generate_surgery_id(1, date) == "S20240615001"
        assert gen.generate_surgery_id(123, date) == "S20240615123"

    def test_select_deviation_type_distribution(self):
        """测试偏差类型选择分布"""
        gen = MockDataGenerator(random_seed=42)

        # 收集大量样本验证分布
        samples = 10000
        counts = {'compliant': 0, 'early': 0, 'late': 0, 'not_given': 0}

        for _ in range(samples):
            dev_type = gen.select_deviation_type()
            counts[dev_type] += 1

        # 允许一定误差（5%）
        tolerance = 0.05

        for dev_type, expected_prob in DEVIATION_DISTRIBUTION.items():
            actual_prob = counts[dev_type] / samples
            assert abs(actual_prob - expected_prob) < tolerance, \
                f"{dev_type}: expected {expected_prob:.2f}, got {actual_prob:.2f}"

    def test_generate_surgeries_count(self):
        """测试生成的手术记录数量（允许±20%误差因周末减少逻辑）"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=50, days=10)
        # 周末减少逻辑导致实际数量可能低于请求数量
        assert 40 <= len(surgeries) <= 60, f"Expected ~50 surgeries, got {len(surgeries)}"

    def test_generate_surgeries_fields(self):
        """测试手术记录字段完整性"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=10, days=5)

        required_fields = ['patient_id', 'surgery_id', 'scheduled_time',
                          'incision_time', 'surgeon', 'dept', 'surgery_type', 'deviation_type']

        for surgery in surgeries:
            for field in required_fields:
                assert field in surgery, f"Missing field: {field}"
                assert surgery[field] is not None, f"None value for field: {field}"

    def test_generate_surgeries_departments(self):
        """测试手术记录科室分布"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=100, days=30)

        depts = set(s['dept'] for s in surgeries)
        assert depts.issubset(set(DEPARTMENTS)), f"Unexpected departments: {depts}"

    def test_generate_surgeries_unique_ids(self):
        """测试手术ID唯一性"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=50, days=10)

        surgery_ids = [s['surgery_id'] for s in surgeries]
        assert len(surgery_ids) == len(set(surgery_ids)), "Duplicate surgery_id found"

    def test_generate_surgeries_patient_ids(self):
        """测试患者ID唯一性"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=50, days=10)

        patient_ids = [s['patient_id'] for s in surgeries]
        assert len(patient_ids) == len(set(patient_ids)), "Duplicate patient_id found"

    def test_generate_pharmacy_records(self):
        """测试药房记录生成"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=100, days=30)
        pharmacy_records = gen.generate_pharmacy_records(surgeries)

        # 验证药房记录格式
        required_fields = ['patient_id', 'drug_name', 'dispense_time', 'dose', 'ward']

        for record in pharmacy_records:
            for field in required_fields:
                assert field in record, f"Missing field: {field}"
                assert record[field] is not None, f"None value for field: {field}"

            # 验证抗生素名称
            assert record['drug_name'] in ANTIBIOTICS, f"Unknown antibiotic: {record['drug_name']}"

    def test_not_given_no_pharmacy_records(self):
        """测试未给药情况不生成药房记录"""
        gen = MockDataGenerator(random_seed=42)

        # 创建一个全是 not_given 的手术列表
        surgeries = []
        for i in range(10):
            surgery = {
                'patient_id': f'P{i:05d}',
                'deviation_type': 'not_given',
                'incision_time': gen.base_date
            }
            surgeries.append(surgery)

        pharmacy_records = gen.generate_pharmacy_records(surgeries)
        assert len(pharmacy_records) == 0, "Should not generate pharmacy records for not_given"

    def test_write_surgeries_to_csv(self):
        """测试手术记录CSV写入"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=10, days=5)

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv', encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            gen.write_surgeries_to_csv(surgeries, temp_path)

            # 验证文件存在且可读
            assert os.path.exists(temp_path)

            # 验证内容
            with open(temp_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                rows = list(reader)

            assert len(rows) == len(surgeries)
            assert 'patient_id' in rows[0]
            assert 'surgery_id' in rows[0]
        finally:
            os.unlink(temp_path)

    def test_write_pharmacy_to_csv(self):
        """测试药房记录CSV写入"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=10, days=5)
        pharmacy_records = gen.generate_pharmacy_records(surgeries)

        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.csv', encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            gen.write_pharmacy_to_csv(pharmacy_records, temp_path)

            # 验证文件存在且可读
            assert os.path.exists(temp_path)

            # 验证内容
            with open(temp_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                rows = list(reader)

            assert len(rows) == len(pharmacy_records)
            assert 'patient_id' in rows[0]
            assert 'drug_name' in rows[0]
        finally:
            os.unlink(temp_path)

    def test_analyze_distribution(self):
        """测试分布分析"""
        gen = MockDataGenerator(random_seed=42)
        surgeries = gen.generate_surgeries(count=100, days=30)
        pharmacy_records = gen.generate_pharmacy_records(surgeries)

        stats = gen.analyze_distribution(surgeries, pharmacy_records)

        assert 'total_surgeries' in stats
        assert 'total_pharmacy_records' in stats
        assert 'compliant' in stats
        assert 'early' in stats
        assert 'late' in stats
        assert 'not_given' in stats

        # 验证总数（允许周末减少导致的误差）
        total = stats['total_surgeries']
        assert 70 <= total <= 100, f"Expected ~85 surgeries (due to weekend reduction), got {total}"

        # 验证各类别数量之和等于总数
        type_sum = stats['compliant']['count'] + stats['early']['count'] + \
               stats['late']['count'] + stats['not_given']['count']
        assert type_sum == total, f"Category sum {type_sum} doesn't match total {total}"

        # 验证百分比
        for dev_type in ['compliant', 'early', 'late', 'not_given']:
            assert 0 <= stats[dev_type]['percentage'] <= 100

    def test_reproducibility(self):
        """测试可复现性（相同种子产生相同数据）"""
        gen1 = MockDataGenerator(random_seed=42)
        surgeries1 = gen1.generate_surgeries(count=20, days=5)

        gen2 = MockDataGenerator(random_seed=42)
        surgeries2 = gen2.generate_surgeries(count=20, days=5)

        assert len(surgeries1) == len(surgeries2)

        for s1, s2 in zip(surgeries1, surgeries2):
            assert s1['patient_id'] == s2['patient_id']
            assert s1['surgery_id'] == s2['surgery_id']
            assert s1['dept'] == s2['dept']


class TestDataDistribution:
    """测试数据分布"""

    def test_timing_calculation_compliant(self):
        """测试合规给药时机计算"""
        from datetime import datetime
        gen = MockDataGenerator(random_seed=42)

        incision_time = datetime(2024, 6, 15, 10, 0, 0)

        # 测试多次生成，验证都在合规范围内
        for _ in range(20):
            dispense_time = gen.generate_compliant_timing(incision_time)
            diff = (incision_time - dispense_time).total_seconds() / 60

            assert 30 <= diff <= 60, f"Compliant timing out of range: {diff} minutes"

    def test_timing_calculation_early(self):
        """测试过早给药时机计算"""
        from datetime import datetime
        gen = MockDataGenerator(random_seed=42)

        incision_time = datetime(2024, 6, 15, 10, 0, 0)

        for _ in range(20):
            dispense_time = gen.generate_early_timing(incision_time)
            diff = (incision_time - dispense_time).total_seconds() / 60

            assert 5 <= diff < 30, f"Early timing out of range: {diff} minutes"

    def test_timing_calculation_late(self):
        """测试过晚给药时机计算"""
        from datetime import datetime
        gen = MockDataGenerator(random_seed=42)

        incision_time = datetime(2024, 6, 15, 10, 0, 0)

        for _ in range(20):
            dispense_time, is_after = gen.generate_late_timing(incision_time)

            if is_after:
                # 切皮后给药
                diff = (dispense_time - incision_time).total_seconds() / 60
                assert diff > 0, "After incision should have positive diff"
            else:
                # 切皮前过晚
                diff = (incision_time - dispense_time).total_seconds() / 60
                assert diff > 60, f"Late timing out of range: {diff} minutes"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])