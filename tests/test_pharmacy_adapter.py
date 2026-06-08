"""
测试药房发药数据适配器
"""
import os
import sys
import tempfile
import csv
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.adapters.pharmacy_adapter import PharmacyAdapter, ANTIBIOTIC_KEYWORDS


class TestIsProphylacticAntibiotic:
    """测试 is_prophylactic_antibiotic 方法"""

    def test_recognizes_first_generation_cephalosporin(self):
        """测试识别一代头孢"""
        adapter = PharmacyAdapter()
        assert adapter.is_prophylactic_antibiotic('头孢唑林钠') is True
        assert adapter.is_prophylactic_antibiotic('头孢唑林') is True

    def test_recognizes_second_generation_cephalosporin(self):
        """测试识别二代头孢"""
        adapter = PharmacyAdapter()
        assert adapter.is_prophylactic_antibiotic('头孢呋辛钠') is True
        assert adapter.is_prophylactic_antibiotic('头孢呋辛') is True

    def test_recognizes_other_cephalosporins(self):
        """测试识别其他代头孢"""
        adapter = PharmacyAdapter()
        assert adapter.is_prophylactic_antibiotic('头孢西丁') is True
        assert adapter.is_prophylactic_antibiotic('头孢美唑') is True
        assert adapter.is_prophylactic_antibiotic('头孢噻肟') is True
        assert adapter.is_prophylactic_antibiotic('头孢曲松') is True

    def test_rejects_non_antibiotic_drugs(self):
        """测试拒绝非抗生素药品"""
        adapter = PharmacyAdapter()
        assert adapter.is_prophylactic_antibiotic('庆大霉素') is False
        assert adapter.is_prophylactic_antibiotic('阿莫西林') is False
        assert adapter.is_prophylactic_antibiotic('青霉素') is False
        assert adapter.is_prophylactic_antibiotic('布洛芬') is False

    def test_rejects_empty_drug_name(self):
        """测试拒绝空药品名"""
        adapter = PharmacyAdapter()
        assert adapter.is_prophylactic_antibiotic('') is False
        assert adapter.is_prophylactic_antibiotic(None) is False

    def test_partial_match_in_drug_name(self):
        """测试药品名中包含关键词"""
        adapter = PharmacyAdapter()
        # 假设药品名格式为"药品名(规格)"
        assert adapter.is_prophylactic_antibiotic('注射用头孢唑林钠') is True
        assert adapter.is_prophylactic_antibiotic('头孢唑林钠粉针') is True


class TestLoadFromCsv:
    """测试 load_from_csv 方法"""

    def create_temp_csv(self, data: list) -> str:
        """创建临时 CSV 文件"""
        fd, path = tempfile.mkstemp(suffix='.csv')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['patient_id', 'drug_name', 'dispense_time', 'dose', 'ward'])
            writer.writeheader()
            writer.writerows(data)
        return path

    def test_loads_valid_records(self):
        """测试加载有效记录"""
        data = [
            {'patient_id': 'P001', 'drug_name': '头孢唑林钠', 'dispense_time': '2024-06-01 08:05:00', 'dose': '1g', 'ward': '骨科病房'},
            {'patient_id': 'P002', 'drug_name': '头孢呋辛钠', 'dispense_time': '2024-06-01 09:10:00', 'dose': '1.5g', 'ward': '心外ICU'},
        ]
        path = self.create_temp_csv(data)

        try:
            adapter = PharmacyAdapter()
            records = adapter.load_from_csv(path)

            assert len(records) == 2
            assert records[0].patient_id == 'P001'
            assert records[0].drug_name == '头孢唑林钠'
            assert records[0].dispense_time == datetime(2024, 6, 1, 8, 5, 0)
            assert records[1].patient_id == 'P002'
        finally:
            os.unlink(path)

    def test_filters_non_antibiotic_records(self):
        """测试过滤非抗生素记录"""
        data = [
            {'patient_id': 'P001', 'drug_name': '头孢唑林钠', 'dispense_time': '2024-06-01 08:05:00', 'dose': '1g', 'ward': '骨科病房'},
            {'patient_id': 'P002', 'drug_name': '庆大霉素', 'dispense_time': '2024-06-01 09:10:00', 'dose': '8万单位', 'ward': '骨科病房'},
            {'patient_id': 'P003', 'drug_name': '头孢呋辛钠', 'dispense_time': '2024-06-01 10:10:00', 'dose': '1.5g', 'ward': '心外ICU'},
        ]
        path = self.create_temp_csv(data)

        try:
            adapter = PharmacyAdapter()
            records = adapter.load_from_csv(path)

            assert len(records) == 2  # 只加载了头孢类
            assert adapter.filtered_out_count == 1  # 过滤了1条庆大霉素
            assert all('头孢' in r.drug_name for r in records)
        finally:
            os.unlink(path)

    def test_rejects_missing_required_fields(self):
        """测试拒绝缺失必填字段的记录"""
        data = [
            {'patient_id': 'P001', 'drug_name': '头孢唑林钠', 'dispense_time': '2024-06-01 08:05:00', 'dose': '1g', 'ward': '骨科病房'},
            {'patient_id': '', 'drug_name': '头孢呋辛钠', 'dispense_time': '2024-06-01 09:10:00', 'dose': '1.5g', 'ward': '心外ICU'},
        ]
        path = self.create_temp_csv(data)

        try:
            adapter = PharmacyAdapter()
            records = adapter.load_from_csv(path)

            assert len(records) == 1  # 只有一条有效
            assert len(adapter.get_errors()) == 1  # 有一条错误
        finally:
            os.unlink(path)

    def test_rejects_invalid_datetime(self):
        """测试拒绝无效时间格式"""
        data = [
            {'patient_id': 'P001', 'drug_name': '头孢唑林钠', 'dispense_time': '2024-06-01 08:05:00', 'dose': '1g', 'ward': '骨科病房'},
            {'patient_id': 'P002', 'drug_name': '头孢呋辛钠', 'dispense_time': 'invalid-date', 'dose': '1.5g', 'ward': '心外ICU'},
        ]
        path = self.create_temp_csv(data)

        try:
            adapter = PharmacyAdapter()
            records = adapter.load_from_csv(path)

            assert len(records) == 1
            assert len(adapter.get_errors()) == 1
        finally:
            os.unlink(path)


class TestDateTimeParsing:
    """测试日期时间解析"""

    def test_parses_multiple_formats(self):
        """测试多种日期格式"""
        adapter = PharmacyAdapter()

        formats = [
            ('2024-06-01 08:05:00', datetime(2024, 6, 1, 8, 5, 0)),
            ('2024-06-01 08:05', datetime(2024, 6, 1, 8, 5, 0)),
            ('2024/06/01 08:05:00', datetime(2024, 6, 1, 8, 5, 0)),
            ('2024/06/01 08:05', datetime(2024, 6, 1, 8, 5, 0)),
            ('2024-06-01', datetime(2024, 6, 1, 0, 0, 0)),
            ('2024/06/01', datetime(2024, 6, 1, 0, 0, 0)),
        ]

        for date_str, expected in formats:
            result = adapter.parse_datetime(date_str)
            assert result == expected, f"Failed to parse {date_str}"

    def test_returns_none_for_invalid_format(self):
        """测试无效格式返回 None"""
        adapter = PharmacyAdapter()
        assert adapter.parse_datetime('invalid') is None
        assert adapter.parse_datetime('') is None
        assert adapter.parse_datetime(None) is None


if __name__ == '__main__':
    import pytest
    pytest.main([__file__, '-v'])