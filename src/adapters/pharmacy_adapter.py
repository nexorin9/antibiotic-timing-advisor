"""
药房发药数据适配器
从 CSV/Excel 读取药房发药记录，识别预防性抗生素，过滤非目标药品，存入 PharmacyRecord 表
"""
import csv
import os
from datetime import datetime
from typing import List, Optional, Dict, Any
from src.models import PharmacyRecord
from src.database import get_session


# 预防性抗生素关键词（用于识别目标药品）
ANTIBIOTIC_KEYWORDS = [
    '头孢唑林',
    '头孢呋辛',
    '头孢西丁',
    '头孢美唑',
    '头孢噻肟',
    '头孢曲松',
]


class PharmacyAdapter:
    """药房发药数据适配器"""

    # 必填字段
    REQUIRED_FIELDS = ['patient_id', 'dispense_time']

    # 时间格式列表（按优先级尝试）
    DATETIME_FORMATS = [
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y/%m/%d %H:%M:%S',
        '%Y/%m/%d %H:%M',
        '%Y-%m-%d',
        '%Y/%m/%d',
        '%Y%m%d %H:%M:%S',
        '%Y%m%d %H:%M',
    ]

    def __init__(self, antibiotic_keywords: List[str] = None):
        """
        初始化药房适配器

        Args:
            antibiotic_keywords: 预防性抗生素关键词列表
        """
        self.antibiotic_keywords = antibiotic_keywords or ANTIBIOTIC_KEYWORDS
        self.errors: List[Dict[str, Any]] = []
        self.filtered_out_count = 0  # 被过滤的非目标药品数量

    def parse_datetime(self, value: str) -> Optional[datetime]:
        """
        解析时间字符串

        Args:
            value: 时间字符串

        Returns:
            datetime 对象或 None（解析失败）
        """
        if not value or not isinstance(value, str):
            return None

        value = value.strip()
        for fmt in self.DATETIME_FORMATS:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return None

    def is_prophylactic_antibiotic(self, drug_name: str) -> bool:
        """
        判断药品是否为预防性抗生素

        Args:
            drug_name: 药品名称

        Returns:
            是否为预防性抗生素
        """
        if not drug_name:
            return False

        drug_name_lower = drug_name.lower()
        for keyword in self.antibiotic_keywords:
            if keyword in drug_name:
                return True
        return False

    def validate_record(self, record: Dict[str, Any]) -> bool:
        """
        验证记录是否包含必填字段且格式正确

        Args:
            record: 单条记录字典

        Returns:
            是否通过验证
        """
        # 检查必填字段
        for field in self.REQUIRED_FIELDS:
            if field not in record or not record[field]:
                patient_id = record.get('patient_id', 'UNKNOWN')
                self.errors.append({
                    'patient_id': patient_id,
                    'error': f'缺少必填字段: {field}'
                })
                return False

        # 检查 dispense_time 格式
        dispense_time = self.parse_datetime(record['dispense_time'])
        if dispense_time is None:
            self.errors.append({
                'patient_id': record.get('patient_id', 'UNKNOWN'),
                'error': f'dispense_time 格式错误: {record["dispense_time"]}'
            })
            return False

        return True

    def load_from_csv(self, filepath: str) -> List[PharmacyRecord]:
        """
        从 CSV 文件加载药房发药数据

        Args:
            filepath: CSV 文件路径

        Returns:
            PharmacyRecord 记录列表（仅包含预防性抗生素记录）
        """
        self.errors = []
        self.filtered_out_count = 0
        pharmacy_records = []

        if not os.path.exists(filepath):
            raise FileNotFoundError(f"文件不存在: {filepath}")

        with open(filepath, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)

            for row in reader:
                # 跳过完全空行（无任何数据）
                if not row:
                    continue

                # 检查是否为预防性抗生素（非目标药品直接跳过，不记错误）
                drug_name = row.get('drug_name', '').strip()
                if not self.is_prophylactic_antibiotic(drug_name):
                    self.filtered_out_count += 1
                    continue

                # 验证记录（validate_record 会记录缺失字段错误）
                if not self.validate_record(row):
                    continue

                # 解析 dispense_time
                dispense_time = self.parse_datetime(row['dispense_time'])

                # 创建 PharmacyRecord 对象
                pharmacy_record = PharmacyRecord(
                    patient_id=row['patient_id'].strip(),
                    drug_name=drug_name,
                    dispense_time=dispense_time,
                    dose=row.get('dose', '').strip() or None,
                    ward=row.get('ward', '').strip() or None,
                    is_prophylactic_antibiotic=True
                )
                pharmacy_records.append(pharmacy_record)

        return pharmacy_records

    def load_to_database(self, filepath: str, session=None) -> Dict[str, int]:
        """
        从 CSV 加载数据并写入数据库

        Args:
            filepath: CSV 文件路径
            session: 数据库 session（可选）

        Returns:
            统计信息字典 {loaded: 已加载数量, filtered: 被过滤数量, errors: 错误数量}
        """
        close_session = False
        if session is None:
            session = get_session()
            close_session = True

        try:
            pharmacy_records = self.load_from_csv(filepath)

            for record in pharmacy_records:
                session.add(record)

            session.commit()
            return {
                'loaded': len(pharmacy_records),
                'filtered': self.filtered_out_count,
                'errors': len(self.errors)
            }
        except Exception as e:
            session.rollback()
            raise e
        finally:
            if close_session:
                session.close()

    def get_errors(self) -> List[Dict[str, Any]]:
        """获取错误列表"""
        return self.errors.copy()

    def clear_errors(self):
        """清空错误列表"""
        self.errors = []


def load_pharmacy_data_from_csv(filepath: str) -> List[Dict[str, Any]]:
    """
    便捷函数：从 CSV 文件加载药房数据并返回字典列表

    Args:
        filepath: CSV 文件路径

    Returns:
        发药记录字典列表
    """
    adapter = PharmacyAdapter()
    records = adapter.load_from_csv(filepath)

    result = []
    for r in records:
        result.append({
            'patient_id': r.patient_id,
            'drug_name': r.drug_name,
            'dispense_time': r.dispense_time,
            'dose': r.dose,
            'ward': r.ward,
            'is_prophylactic_antibiotic': r.is_prophylactic_antibiotic
        })
    return result


if __name__ == '__main__':
    # 测试加载
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    test_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'data', 'pharmacy_records.csv'
    )

    if os.path.exists(test_file):
        print(f"测试加载文件: {test_file}")
        adapter = PharmacyAdapter()
        records = adapter.load_from_csv(test_file)

        print(f"\n成功加载 {len(records)} 条预防性抗生素记录（过滤了 {adapter.filtered_out_count} 条非目标药品）")
        for r in records[:5]:
            print(f"  - {r.patient_id}: {r.drug_name}, {r.dispense_time}, {r.dose}, {r.ward}")

        if adapter.get_errors():
            print(f"\n错误 ({len(adapter.get_errors())} 条):")
            for err in adapter.get_errors():
                print(f"  - {err}")
    else:
        print(f"测试文件不存在: {test_file}")