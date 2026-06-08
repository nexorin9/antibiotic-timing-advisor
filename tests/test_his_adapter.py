"""
HIS 适配器测试
"""
import os
import sys
import tempfile
import csv
from datetime import datetime, timedelta

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.adapters.his_adapter import HisAdapter, load_his_data_from_csv


class TestHisAdapter:
    """HIS 适配器测试类"""

    def test_parse_datetime(self):
        """测试时间解析"""
        adapter = HisAdapter()

        # 测试各种时间格式
        test_cases = [
            ('2024-06-01 08:00:00', True),
            ('2024-06-01 08:00', True),
            ('2024/06/01 08:00:00', True),
            ('2024-06-01', True),
            ('invalid', False),
            ('', False),
            (None, False),
        ]

        for value, should_succeed in test_cases:
            result = adapter.parse_datetime(value)
            if should_succeed:
                assert result is not None, f"Failed to parse: {value}"
            else:
                assert result is None, f"Should not parse: {value}"

        print("  [PASS] test_parse_datetime")

    def test_validate_record(self):
        """测试记录验证"""
        adapter = HisAdapter()

        # 有效记录
        valid_record = {
            'patient_id': 'P001',
            'surgery_id': 'S001',
            'scheduled_time': '2024-06-01 08:00:00',
            'dept': '骨科'
        }
        assert adapter.validate_record(valid_record) is True

        # 缺少必填字段
        invalid_record = {
            'patient_id': 'P001',
            'surgery_id': 'S001',
            'dept': '骨科'
            # 缺少 scheduled_time
        }
        adapter.clear_errors()
        assert adapter.validate_record(invalid_record) is False
        assert len(adapter.get_errors()) > 0

        print("  [PASS] test_validate_record")

    def test_estimate_incision_time(self):
        """测试切皮时间估算"""
        adapter = HisAdapter(prep_minutes=45)

        scheduled = datetime(2024, 6, 1, 8, 0, 0)
        estimated = adapter.estimate_incision_time(scheduled)

        expected = scheduled + timedelta(minutes=45)
        assert estimated == expected, f"Expected {expected}, got {estimated}"

        print("  [PASS] test_estimate_incision_time")

    def test_load_from_csv(self):
        """测试从 CSV 加载数据"""
        # 创建临时 CSV 文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'patient_id', 'surgery_id', 'scheduled_time', 'incision_time',
                'surgeon', 'dept', 'surgery_type'
            ])
            writer.writeheader()
            writer.writerows([
                {
                    'patient_id': 'P001',
                    'surgery_id': 'S001',
                    'scheduled_time': '2024-06-01 08:00:00',
                    'incision_time': '2024-06-01 08:45:00',
                    'surgeon': '张主任',
                    'dept': '骨科',
                    'surgery_type': '髋关节置换'
                },
                {
                    'patient_id': 'P002',
                    'surgery_id': 'S002',
                    'scheduled_time': '2024-06-01 09:00:00',
                    'incision_time': '',  # 缺失，使用估算
                    'surgeon': '李主任',
                    'dept': '心外科',
                    'surgery_type': '心脏搭桥'
                },
            ])
            temp_path = f.name

        try:
            adapter = HisAdapter(prep_minutes=45)
            surgeries = adapter.load_from_csv(temp_path)

            assert len(surgeries) == 2, f"Expected 2 records, got {len(surgeries)}"

            # 检查第一条记录
            s1 = surgeries[0]
            assert s1.surgery_id == 'S001'
            assert s1.patient_id == 'P001'
            assert s1.incision_time_estimated is False
            assert s1.incision_time == datetime(2024, 6, 1, 8, 45, 0)

            # 检查第二条记录（incision_time 被估算）
            s2 = surgeries[1]
            assert s2.surgery_id == 'S002'
            assert s2.incision_time_estimated is True
            assert s2.incision_time == datetime(2024, 6, 1, 9, 45, 0)  # 9:00 + 45min

            print("  [PASS] test_load_from_csv")
        finally:
            os.unlink(temp_path)

    def test_load_from_csv_with_errors(self):
        """测试加载包含错误数据的 CSV"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'patient_id', 'surgery_id', 'scheduled_time', 'incision_time',
                'surgeon', 'dept', 'surgery_type'
            ])
            writer.writeheader()
            writer.writerows([
                {
                    'patient_id': 'P001',
                    'surgery_id': 'S001',
                    'scheduled_time': '2024-06-01 08:00:00',
                    'incision_time': '2024-06-01 08:45:00',
                    'surgeon': '张主任',
                    'dept': '骨科',
                    'surgery_type': '髋关节置换'
                },
                {
                    'patient_id': 'P002',
                    'surgery_id': 'S002',
                    'scheduled_time': 'invalid-time',  # 无效时间格式
                    'incision_time': '',
                    'surgeon': '李主任',
                    'dept': '心外科',
                    'surgery_type': '心脏搭桥'
                },
                {
                    'patient_id': 'P003',
                    'surgery_id': 'S003',
                    'scheduled_time': '2024-06-01 10:00:00',
                    'incision_time': '',
                    'surgeon': '',
                    'dept': '普外科',
                    'surgery_type': ''
                },
            ])
            temp_path = f.name

        try:
            adapter = HisAdapter()
            surgeries = adapter.load_from_csv(temp_path)

            # 第一条有效，第三条有效（dept/surgery_type/surgeon 可以为空）
            assert len(surgeries) == 2, f"Expected 2 valid records, got {len(surgeries)}"
            assert len(adapter.get_errors()) == 1, f"Expected 1 error, got {len(adapter.get_errors())}"
            assert adapter.get_errors()[0]['surgery_id'] == 'S002'

            print("  [PASS] test_load_from_csv_with_errors")
        finally:
            os.unlink(temp_path)

    def test_load_from_csv_file_not_found(self):
        """测试文件不存在"""
        adapter = HisAdapter()
        try:
            adapter.load_from_csv('/nonexistent/file.csv')
            assert False, "Should raise FileNotFoundError"
        except FileNotFoundError:
            print("  [PASS] test_load_from_csv_file_not_found")

    def test_convenience_function(self):
        """测试便捷函数"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'patient_id', 'surgery_id', 'scheduled_time', 'incision_time',
                'surgeon', 'dept', 'surgery_type'
            ])
            writer.writeheader()
            writer.writerow({
                'patient_id': 'P001',
                'surgery_id': 'S001',
                'scheduled_time': '2024-06-01 08:00:00',
                'incision_time': '2024-06-01 08:45:00',
                'surgeon': '张主任',
                'dept': '骨科',
                'surgery_type': '髋关节置换'
            })
            temp_path = f.name

        try:
            result = load_his_data_from_csv(temp_path)

            assert len(result) == 1
            assert result[0]['surgery_id'] == 'S001'
            assert result[0]['patient_id'] == 'P001'
            assert isinstance(result[0]['scheduled_time'], datetime)

            print("  [PASS] test_convenience_function")
        finally:
            os.unlink(temp_path)


def run_tests():
    """运行所有测试"""
    print("=" * 60)
    print("HIS 适配器测试")
    print("=" * 60)

    test = TestHisAdapter()

    test.test_parse_datetime()
    test.test_validate_record()
    test.test_estimate_incision_time()
    test.test_load_from_csv()
    test.test_load_from_csv_with_errors()
    test.test_load_from_csv_file_not_found()
    test.test_convenience_function()

    print("=" * 60)
    print("所有测试通过!")
    print("=" * 60)


if __name__ == '__main__':
    run_tests()