"""
数据验证和清洗模块
统一的数据验证和清洗逻辑，包括时间格式标准化、异常时间值检测、缺失字段处理
"""
import re
from datetime import datetime, timedelta
from typing import Optional, Tuple, List, Any


# 时间格式列表（按优先级尝试）
DATETIME_FORMATS = [
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d',
    '%Y/%m/%d %H:%M:%S',
    '%Y/%m/%d %H:%M',
    '%Y/%m/%d',
    '%Y%m%d %H:%M:%S',
    '%Y%m%d %H:%M',
    '%Y%m%d',
    '%Y-%m-%dT%H:%M:%S',
    '%Y-%m-%dT%H:%M:%SZ',
    '%Y-%m-%dT%H:%M:%S.%fZ',
]

# 默认时间范围
DEFAULT_MIN_YEAR = 2020
DEFAULT_MAX_YEAR = 2030

# Excel 日期序列号起始日期 (1900-01-01，Excel 错误地将 1900-01-01 算作第 1 天)
EXCEL_EPOCH = datetime(1899, 12, 30)


def parse_datetime(value: Any) -> Optional[datetime]:
    """
    解析时间字符串为 datetime 对象

    支持多种格式：
    - ISO 格式: 2023-12-01T10:30:00
    - 中文格式: 2023-12-01 10:30:00
    - 斜杠分隔: 2023/12/01 10:30:00
    - 纯日期: 20231201, 2023-12-01
    - Excel 序列号: 45321 (天数)

    Args:
        value: 时间值（字符串或数字）

    Returns:
        datetime 对象或 None（解析失败）
    """
    if value is None:
        return None

    # 如果已经是 datetime 对象，直接返回
    if isinstance(value, datetime):
        return value

    # 处理字符串
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None

        # 尝试标准格式
        for fmt in DATETIME_FORMATS:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue

        # 尝试纯数字（Excel 序列号）
        try:
            excel_num = float(value)
            if 1 <= excel_num <= 50000:  # 合理范围内的 Excel 日期序列号
                return EXCEL_EPOCH + timedelta(days=excel_num)
        except (ValueError, TypeError):
            pass

    # 处理数字类型（Excel 序列号）
    if isinstance(value, (int, float)):
        try:
            if 1 <= value <= 50000:
                return EXCEL_EPOCH + timedelta(days=int(value))
        except (ValueError, TypeError):
            pass

    return None


def validate_time_range(dt: datetime, min_year: int = DEFAULT_MIN_YEAR, max_year: int = DEFAULT_MAX_YEAR) -> Tuple[bool, str]:
    """
    检测异常时间值

    Args:
        dt: datetime 对象
        min_year: 最小年份（默认 2020）
        max_year: 最大年份（默认 2030）

    Returns:
        (是否正常, 错误信息)
    """
    if dt is None:
        return False, "时间为空"

    year = dt.year
    if year < min_year:
        return False, f"时间早于最小允许年份 {min_year}: {dt}"
    if year > max_year:
        return False, f"时间晚于最大允许年份 {max_year}: {dt}"

    # 检查时间逻辑：排程时间不应晚于切皮时间（除非是估算的）
    # 这个检查应该在其他上下文中进行，这里只做基本的范围检查

    return True, ""


def fill_missing_incision_time(scheduled_time: datetime, avg_prep_minutes: int = 45) -> Tuple[datetime, bool]:
    """
    用估算值填充缺失的 incision_time，并标记为估算字段

    Args:
        scheduled_time: 排程时间
        avg_prep_minutes: 平均准备时间（分钟），默认 45

    Returns:
        (估算的切皮时间, 是否为估算标记)
    """
    if scheduled_time is None:
        return None, False

    estimated_time = scheduled_time + timedelta(minutes=avg_prep_minutes)
    return estimated_time, True


def validate_patient_id(pid: str) -> Tuple[bool, str]:
    """
    检查 patient_id 格式

    合法的 patient_id 格式：
    - 纯数字: 12345678
    - 带前缀: P12345678, PAT12345678
    - 字母数字组合: A123456, 123456A

    Args:
        pid: 患者ID字符串

    Returns:
        (是否合法, 错误信息)
    """
    if pid is None or pid == "":
        return False, "patient_id 为空"

    pid = str(pid).strip()
    if not pid:
        return False, "patient_id 为空"

    # 长度检查（通常医院 ID 在 6-20 位）
    if len(pid) < 4:
        return False, f"patient_id 长度太短: {pid}"
    if len(pid) > 30:
        return False, f"patient_id 长度太长: {pid}"

    # 必须包含字母或数字（不能全是特殊字符）
    if not re.match(r'^[A-Za-z0-9]+$', pid):
        return False, f"patient_id 包含非法字符: {pid}"

    return True, ""


def validate_surgery_id(sid: str) -> Tuple[bool, str]:
    """
    检查 surgery_id 格式

    Args:
        sid: 手术ID字符串

    Returns:
        (是否合法, 错误信息)
    """
    if sid is None or sid == "":
        return False, "surgery_id 为空"

    sid = str(sid).strip()
    if not sid:
        return False, "surgery_id 为空"

    # 长度检查
    if len(sid) < 3:
        return False, f"surgery_id 长度太短: {sid}"
    if len(sid) > 50:
        return False, f"surgery_id 长度太长: {sid}"

    return True, ""


def validate_time_difference(dispense_time: datetime, incision_time: datetime) -> Tuple[bool, str, int]:
    """
    验证给药时间与切皮时间的关系

    Args:
        dispense_time: 给药时间
        incision_time: 切皮时间

    Returns:
        (是否合理, 错误信息, 时间差分钟数)
    """
    if dispense_time is None or incision_time is None:
        return False, "给药时间或切皮时间为空", 0

    diff = incision_time - dispense_time
    diff_minutes = int(diff.total_seconds() / 60)

    # 给药时间晚于切皮时间（负值表示晚于切皮）
    if diff_minutes < 0:
        return False, f"给药时间晚于切皮时间: {abs(diff_minutes)} 分钟", diff_minutes

    # 给药时间早于切皮时间超过 2 小时（过早的预防性给药可能效果不佳）
    if diff_minutes > 120:
        return False, f"给药时间早于切皮时间超过 120 分钟: {diff_minutes} 分钟", diff_minutes

    return True, "", diff_minutes


def normalize_drug_name(drug_name: str) -> str:
    """
    标准化药品名称（去除空格、统一大小写）

    Args:
        drug_name: 药品名称

    Returns:
        标准化后的药品名称
    """
    if not drug_name:
        return ""

    # 去除首尾空格
    name = drug_name.strip()

    # 统一为空格分隔，首字母大写
    name = ' '.join(name.split())
    name = name.title()

    return name


def validate_dose(dose: str) -> Tuple[bool, str]:
    """
    验证剂量格式

    Args:
        dose: 剂量字符串

    Returns:
        (是否合法, 错误信息)
    """
    if not dose or dose == "":
        return True, ""  # 剂量可选

    dose = str(dose).strip()

    # 常见剂量格式：1.5g, 2ml, 100mg, 0.5g
    dose_pattern = r'^\d+(\.\d+)?\s*(g|mg|ml|ug|mcg|L|mL)$'
    if re.match(dose_pattern, dose, re.IGNORECASE):
        return True, ""

    # 检查是否只包含数字和单位（带空格或无空格）
    simple_pattern = r'^[\d.]+\s*[a-zA-Z]+$'
    if re.match(simple_pattern, dose):
        return True, ""  # 格式不标准但可能是合法的

    return False, f"剂量格式不标准: {dose}"


class ValidationResult:
    """验证结果容器"""

    def __init__(self):
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.fixed_values: dict = {}

    def add_error(self, field: str, message: str):
        self.errors.append(f"{field}: {message}")

    def add_warning(self, field: str, message: str):
        self.warnings.append(f"{field}: {message}")

    def add_fixed_value(self, field: str, original: Any, fixed: Any):
        self.fixed_values[field] = {"original": original, "fixed": fixed}

    def is_valid(self) -> bool:
        return len(self.errors) == 0

    def __repr__(self):
        return f"<ValidationResult(errors={len(self.errors)}, warnings={len(self.warnings)})>"


def validate_record(record: dict, record_type: str = "surgery") -> ValidationResult:
    """
    验证单条记录（手术或药房）

    Args:
        record: 记录字典
        record_type: 记录类型 ("surgery" 或 "pharmacy")

    Returns:
        ValidationResult 对象
    """
    result = ValidationResult()

    if record_type == "surgery":
        # 验证 patient_id
        pid = record.get('patient_id')
        valid, msg = validate_patient_id(pid)
        if not valid:
            result.add_error('patient_id', msg)

        # 验证 surgery_id
        sid = record.get('surgery_id')
        valid, msg = validate_surgery_id(sid)
        if not valid:
            result.add_error('surgery_id', msg)

        # 验证 scheduled_time
        scheduled = record.get('scheduled_time')
        if isinstance(scheduled, str):
            parsed = parse_datetime(scheduled)
            if parsed:
                record['scheduled_time'] = parsed
                valid, msg = validate_time_range(parsed)
                if not valid:
                    result.add_error('scheduled_time', msg)
            else:
                result.add_error('scheduled_time', f"无法解析时间: {scheduled}")

        # 验证 incision_time（如果存在）
        incision = record.get('incision_time')
        if incision:
            if isinstance(incision, str):
                parsed = parse_datetime(incision)
                if parsed:
                    record['incision_time'] = parsed
                    valid, msg = validate_time_range(parsed)
                    if not valid:
                        result.add_error('incision_time', msg)
                else:
                    result.add_error('incision_time', f"无法解析时间: {incision}")

    elif record_type == "pharmacy":
        # 验证 patient_id
        pid = record.get('patient_id')
        valid, msg = validate_patient_id(pid)
        if not valid:
            result.add_error('patient_id', msg)

        # 验证 drug_name
        drug = record.get('drug_name')
        if not drug or drug.strip() == "":
            result.add_error('drug_name', "药品名称为空")
        else:
            record['drug_name'] = normalize_drug_name(drug)

        # 验证 dispense_time
        dispense = record.get('dispense_time')
        if isinstance(dispense, str):
            parsed = parse_datetime(dispense)
            if parsed:
                record['dispense_time'] = parsed
                valid, msg = validate_time_range(parsed)
                if not valid:
                    result.add_error('dispense_time', msg)
            else:
                result.add_error('dispense_time', f"无法解析时间: {dispense}")

        # 验证 dose（可选）
        dose = record.get('dose')
        if dose:
            valid, msg = validate_dose(dose)
            if not valid:
                result.add_warning('dose', msg)

    return result