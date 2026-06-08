"""
HIS手术数据适配器
从 CSV/Excel 读取 HIS 手术排班数据，解析字段，存入 Surgery 表
"""
import csv
import os
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from src.models import Surgery
from src.database import get_session


# 默认手术准备时间（分钟）
DEFAULT_PREP_MINUTES = 45


class HisAdapter:
    """HIS手术数据适配器"""

    # 必填字段
    REQUIRED_FIELDS = ['patient_id', 'surgery_id', 'scheduled_time', 'dept']

    # 时间格式列表（按优先级尝试）
    DATETIME_FORMATS = [
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y-%m-%d %H:%M:%S',
        '%Y/%m/%d %H:%M:%S',
        '%Y/%m/%d %H:%M',
        '%Y-%m-%d',
        '%Y/%m/%d',
        '%Y%m%d %H:%M:%S',
        '%Y%m%d %H:%M',
    ]

    def __init__(self, prep_minutes: int = DEFAULT_PREP_MINUTES):
        """
        初始化 HIS 适配器

        Args:
            prep_minutes: 手术准备时间（分钟），用于估算缺失的 incision_time
        """
        self.prep_minutes = prep_minutes
        self.errors: List[Dict[str, Any]] = []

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
                self.errors.append({
                    'surgery_id': record.get('surgery_id', 'UNKNOWN'),
                    'error': f'缺少必填字段: {field}'
                })
                return False

        # 检查 scheduled_time 格式
        scheduled_time = self.parse_datetime(record['scheduled_time'])
        if scheduled_time is None:
            self.errors.append({
                'surgery_id': record.get('surgery_id', 'UNKNOWN'),
                'error': f'scheduled_time 格式错误: {record["scheduled_time"]}'
            })
            return False

        # 检查 incision_time 格式（如果提供）
        if record.get('incision_time'):
            incision_time = self.parse_datetime(record['incision_time'])
            if incision_time is None:
                self.errors.append({
                    'surgery_id': record.get('surgery_id', 'UNKNOWN'),
                    'error': f'incision_time 格式错误: {record["incision_time"]}'
                })
                return False

        return True

    def estimate_incision_time(self, scheduled_time: datetime) -> datetime:
        """
        估算切皮时间

        Args:
            scheduled_time: 排程时间

        Returns:
            估算的切皮时间 = scheduled_time + 准备时间
        """
        return scheduled_time + timedelta(minutes=self.prep_minutes)

    def load_from_csv(self, filepath: str) -> List[Surgery]:
        """
        从 CSV 文件加载 HIS 手术数据

        Args:
            filepath: CSV 文件路径

        Returns:
            Surgery 记录列表
        """
        self.errors = []
        surgeries = []

        if not os.path.exists(filepath):
            raise FileNotFoundError(f"文件不存在: {filepath}")

        with open(filepath, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)

            for row in reader:
                # 跳过空行
                if not row or not row.get('surgery_id'):
                    continue

                # 验证记录
                if not self.validate_record(row):
                    continue

                # 解析 scheduled_time
                scheduled_time = self.parse_datetime(row['scheduled_time'])

                # 解析 incision_time（可能为空）
                incision_time = None
                incision_time_estimated = False
                if row.get('incision_time'):
                    incision_time = self.parse_datetime(row['incision_time'])
                else:
                    # 估算 incision_time
                    incision_time = self.estimate_incision_time(scheduled_time)
                    incision_time_estimated = True

                # 创建 Surgery 对象
                surgery = Surgery(
                    patient_id=row['patient_id'].strip(),
                    surgery_id=row['surgery_id'].strip(),
                    scheduled_time=scheduled_time,
                    incision_time=incision_time,
                    incision_time_estimated=incision_time_estimated,
                    surgeon=row.get('surgeon', '').strip() or None,
                    dept=row['dept'].strip(),
                    surgery_type=row.get('surgery_type', '').strip() or None
                )
                surgeries.append(surgery)

        return surgeries

    def load_to_database(self, filepath: str, session=None) -> Dict[str, int]:
        """
        从 CSV 加载数据并写入数据库

        Args:
            filepath: CSV 文件路径
            session: 数据库 session（可选）

        Returns:
            统计信息字典 {loaded: 已加载数量, errors: 错误数量}
        """
        close_session = False
        if session is None:
            session = get_session()
            close_session = True

        try:
            surgeries = self.load_from_csv(filepath)

            for surgery in surgeries:
                session.add(surgery)

            session.commit()
            return {
                'loaded': len(surgeries),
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


def load_his_data_from_csv(filepath: str, prep_minutes: int = DEFAULT_PREP_MINUTES) -> List[Dict[str, Any]]:
    """
    便捷函数：从 CSV 文件加载 HIS 数据并返回字典列表

    Args:
        filepath: CSV 文件路径
        prep_minutes: 手术准备时间

    Returns:
        手术记录字典列表
    """
    adapter = HisAdapter(prep_minutes=prep_minutes)
    surgeries = adapter.load_from_csv(filepath)

    result = []
    for s in surgeries:
        result.append({
            'patient_id': s.patient_id,
            'surgery_id': s.surgery_id,
            'scheduled_time': s.scheduled_time,
            'incision_time': s.incision_time,
            'incision_time_estimated': s.incision_time_estimated,
            'surgeon': s.surgeon,
            'dept': s.dept,
            'surgery_type': s.surgery_type
        })
    return result


if __name__ == '__main__':
    # 测试加载
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    test_file = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'data', 'his_surgeries.csv'
    )

    if os.path.exists(test_file):
        print(f"测试加载文件: {test_file}")
        adapter = HisAdapter()
        surgeries = adapter.load_from_csv(test_file)

        print(f"\n成功加载 {len(surgeries)} 条手术记录")
        for s in surgeries[:3]:
            print(f"  - {s.surgery_id}: {s.patient_id}, {s.dept}, 排程:{s.scheduled_time}, 切皮:{s.incision_time} {'(估算)' if s.incision_time_estimated else ''}")

        if adapter.get_errors():
            print(f"\n错误 ({len(adapter.get_errors())} 条):")
            for err in adapter.get_errors():
                print(f"  - {err}")
    else:
        print(f"测试文件不存在: {test_file}")