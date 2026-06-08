"""
数据库模型定义 - SQLAlchemy
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, DateTime, Float, Boolean,
    ForeignKey, Text, Enum as SQLEnum
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
import enum

Base = declarative_base()


class DeviationType(enum.Enum):
    """偏差类型枚举"""
    COMPLIANT = "compliant"           # 合规：切皮前30-60分钟
    EARLY = "early"                  # 过早：<30分钟
    LATE = "late"                    # 过晚：>60分钟
    NOT_GIVEN = "not_given"          # 未给药


class Severity(enum.Enum):
    """严重程度枚举"""
    NONE = "none"                    # 无偏差
    MINOR = "minor"                  # 轻微
    SEVERE = "severe"               # 严重


class Surgery(Base):
    """HIS手术记录表"""
    __tablename__ = 'surgeries'

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(String(50), nullable=False, index=True)
    surgery_id = Column(String(50), unique=True, nullable=False, index=True)
    scheduled_time = Column(DateTime, nullable=False)
    incision_time = Column(DateTime, nullable=True)  # 可能为空，需估算
    incision_time_estimated = Column(Boolean, default=False)  # 标记是否估算
    surgeon = Column(String(100), nullable=True)
    dept = Column(String(100), nullable=False, index=True)
    surgery_type = Column(String(100), nullable=True)

    # 关联关系
    correlations = relationship("CorrelationRecord", back_populates="surgery")
    deviations = relationship("DeviationRecord", back_populates="surgery")

    def __repr__(self):
        return f"<Surgery(surgery_id={self.surgery_id}, patient={self.patient_id}, dept={self.dept})>"


class PharmacyRecord(Base):
    """药房发药记录表"""
    __tablename__ = 'pharmacy_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(String(50), nullable=False, index=True)
    drug_name = Column(String(200), nullable=False)
    dispense_time = Column(DateTime, nullable=False, index=True)
    dose = Column(String(100), nullable=True)
    ward = Column(String(100), nullable=True)
    is_prophylactic_antibiotic = Column(Boolean, default=True)  # 是否为预防性抗生素

    # 关联关系
    correlations = relationship("CorrelationRecord", back_populates="pharmacy_record")

    def __repr__(self):
        return f"<PharmacyRecord(patient={self.patient_id}, drug={self.drug_name}, time={self.dispense_time})>"


class CorrelationRecord(Base):
    """关联对照记录表 - HIS手术与药房发药记录关联"""
    __tablename__ = 'correlation_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    surgery_id = Column(Integer, ForeignKey('surgeries.id'), nullable=False)
    pharmacy_record_id = Column(Integer, ForeignKey('pharmacy_records.id'), nullable=False)

    # 关联结果
    time_difference_minutes = Column(Integer, nullable=True)  # 给药到切皮的时间差（分钟）
    is_matched = Column(Boolean, default=True)
    match_note = Column(String(500), nullable=True)

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow)

    # 关联关系
    surgery = relationship("Surgery", back_populates="correlations")
    pharmacy_record = relationship("PharmacyRecord", back_populates="correlations")

    def __repr__(self):
        return f"<CorrelationRecord(surgery={self.surgery_id}, pharmacy={self.pharmacy_record_id}, diff={self.time_difference_minutes}min)>"


class DeviationRecord(Base):
    """偏差记录表 - 检测到的给药时机偏差"""
    __tablename__ = 'deviation_records'

    id = Column(Integer, primary_key=True, autoincrement=True)
    surgery_id = Column(Integer, ForeignKey('surgeries.id'), nullable=False)
    correlation_id = Column(Integer, ForeignKey('correlation_records.id'), nullable=True)

    # 偏差信息
    deviation_type = Column(SQLEnum(DeviationType), nullable=False)
    severity = Column(SQLEnum(Severity), nullable=False)
    time_difference_minutes = Column(Integer, nullable=True)  # 实际时间差
    deviation_note = Column(String(500), nullable=True)

    # 是否已发送提醒
    reminder_sent = Column(Boolean, default=False)
    reminder_sent_at = Column(DateTime, nullable=True)

    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow)

    # 关联关系
    surgery = relationship("Surgery", back_populates="deviations")

    def __repr__(self):
        return f"<DeviationRecord(surgery={self.surgery_id}, type={self.deviation_type.value}, severity={self.severity.value})>"


class RunHistory(Base):
    """运行历史记录表"""
    __tablename__ = 'run_history'

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(100), unique=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)

    # 数据统计
    his_count = Column(Integer, default=0)
    pharmacy_count = Column(Integer, default=0)
    correlation_count = Column(Integer, default=0)
    deviation_count = Column(Integer, default=0)

    # 数据指纹（用于追溯）
    his_file_md5 = Column(String(64), nullable=True)
    pharmacy_file_md5 = Column(String(64), nullable=True)

    # 运行状态
    status = Column(String(50), nullable=True)  # success, partial, failed
    error_message = Column(Text, nullable=True)

    def __repr__(self):
        return f"<RunHistory(run_id={self.run_id}, timestamp={self.timestamp}, status={self.status})>"