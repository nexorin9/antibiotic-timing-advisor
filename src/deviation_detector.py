"""
偏差检测规则引擎 - 检测围手术期抗生素给药时机偏差
根据关联记录计算给药时机偏差：合规（切皮前30-60分钟）、过早（<30分钟）、过晚（>60分钟或切皮后）、未给药
"""
from typing import List, Dict, Optional
from datetime import datetime
from sqlalchemy.orm import Session

from src.models import (
    DeviationRecord, DeviationType, Severity,
    Surgery, CorrelationRecord, PharmacyRecord
)


class DeviationDetector:
    """偏差检测规则引擎"""

    # 偏差检测阈值（分钟）
    EARLY_THRESHOLD = 30   # 切皮前 < 30 分钟视为过早
    LATE_THRESHOLD = 60    # 切皮前 > 60 分钟视为过晚
    LATE_SEVERE_THRESHOLD = 30  # 过晚 > 30 分钟视为严重

    def __init__(self, early_threshold: int = 30, late_threshold: int = 60):
        """
        初始化偏差检测引擎

        Args:
            early_threshold: 过早阈值（分钟），默认 30
            late_threshold: 过晚阈值（分钟），默认 60
        """
        self.early_threshold = early_threshold
        self.late_threshold = late_threshold
        self.deviations: List[DeviationRecord] = []
        self.stats: Dict[str, int] = {
            'total': 0,
            'compliant': 0,
            'early': 0,
            'late': 0,
            'not_given': 0,
            'severe_count': 0
        }

    def detect_deviation(self, correlation_record: CorrelationRecord) -> DeviationRecord:
        """
        检测单条关联记录的偏差

        Args:
            correlation_record: 关联记录

        Returns:
            DeviationRecord 偏差记录
        """
        deviation_type = self._classify_deviation(correlation_record)
        severity = self._determine_severity(deviation_type, correlation_record)
        deviation_note = self._generate_deviation_note(deviation_type, correlation_record)

        deviation = DeviationRecord(
            surgery_id=correlation_record.surgery_id,
            correlation_id=correlation_record.id if correlation_record.id else None,
            deviation_type=deviation_type,
            severity=severity,
            time_difference_minutes=correlation_record.time_difference_minutes,
            deviation_note=deviation_note
        )

        return deviation

    def _classify_deviation(self, correlation_record: CorrelationRecord) -> DeviationType:
        """
        根据关联记录分类偏差类型

        Args:
            correlation_record: 关联记录

        Returns:
            DeviationType 偏差类型
        """
        # 未匹配记录视为未给药
        if not correlation_record.is_matched:
            return DeviationType.NOT_GIVEN

        time_diff = correlation_record.time_difference_minutes

        # 无时间差记录（应该不会发生，但做防御）
        if time_diff is None:
            return DeviationType.NOT_GIVEN

        # 切皮后给药（负值表示给药在切皮之后）→ 过晚（严重）
        if time_diff < 0:
            return DeviationType.LATE

        # 合规：30 <= diff <= 60（切皮前 30-60 分钟给药）
        if self.early_threshold <= time_diff <= self.late_threshold:
            return DeviationType.COMPLIANT

        # 过早：diff < 30（切皮前不足 30 分钟）
        if time_diff < self.early_threshold:
            return DeviationType.EARLY

        # 过晚：diff > 60（切皮前超过 60 分钟给药）
        if time_diff > self.late_threshold:
            return DeviationType.LATE

        # 默认归类为合规（理论上不会走到这里）
        return DeviationType.COMPLIANT

    def _determine_severity(self, deviation_type: DeviationType, correlation_record: CorrelationRecord) -> Severity:
        """
        确定偏差严重程度

        Args:
            deviation_type: 偏差类型
            correlation_record: 关联记录

        Returns:
            Severity 严重程度
        """
        # 无偏差 = 合规
        if deviation_type == DeviationType.COMPLIANT:
            return Severity.NONE

        # 未给药 = 严重
        if deviation_type == DeviationType.NOT_GIVEN:
            return Severity.SEVERE

        # 过早 = 轻微
        if deviation_type == DeviationType.EARLY:
            return Severity.MINOR

        # 过晚：根据时间差判断严重程度
        if deviation_type == DeviationType.LATE:
            time_diff = correlation_record.time_difference_minutes
            if time_diff is None:
                return Severity.SEVERE

            # 切皮后给药（负值）= 严重
            if time_diff < 0:
                return Severity.SEVERE

            # 过晚 >= 90 分钟 = 严重（超过合规时间60分钟30分钟以上）
            # 过晚 60-90 分钟 = 轻微
            if time_diff >= self.late_threshold + self.LATE_SEVERE_THRESHOLD:  # >= 90 分钟
                return Severity.SEVERE
            if time_diff > self.late_threshold:  # 60 < diff < 90 分钟
                return Severity.MINOR

            return Severity.MINOR

        return Severity.NONE

    def _generate_deviation_note(self, deviation_type: DeviationType, correlation_record: CorrelationRecord) -> str:
        """
        生成偏差说明文本

        Args:
            deviation_type: 偏差类型
            correlation_record: 关联记录

        Returns:
            str 偏差说明
        """
        time_diff = correlation_record.time_difference_minutes

        if deviation_type == DeviationType.COMPLIANT:
            return f"合规：切皮前 {time_diff} 分钟给药"

        if deviation_type == DeviationType.EARLY:
            return f"过早给药：切皮前 {time_diff} 分钟（< {self.early_threshold} 分钟）"

        if deviation_type == DeviationType.LATE:
            if time_diff is not None and time_diff < 0:
                return f"过晚给药：切皮后 {-time_diff} 分钟"
            return f"过晚给药：切皮前 {time_diff} 分钟（> {self.late_threshold} 分钟）"

        if deviation_type == DeviationType.NOT_GIVEN:
            if correlation_record.match_note:
                return correlation_record.match_note
            return "未给药：未找到匹配的预防性抗生素发药记录"

        return "未知偏差类型"

    def detect_all(self, correlation_records: List[CorrelationRecord]) -> List[DeviationRecord]:
        """
        检测所有关联记录的偏差

        Args:
            correlation_records: 关联记录列表

        Returns:
            List[DeviationRecord] 偏差记录列表
        """
        self.deviations = []
        self.stats = {
            'total': len(correlation_records),
            'compliant': 0,
            'early': 0,
            'late': 0,
            'not_given': 0,
            'severe_count': 0
        }

        for corr in correlation_records:
            deviation = self.detect_deviation(corr)
            self.deviations.append(deviation)

            # 统计
            if deviation.deviation_type == DeviationType.COMPLIANT:
                self.stats['compliant'] += 1
            elif deviation.deviation_type == DeviationType.EARLY:
                self.stats['early'] += 1
            elif deviation.deviation_type == DeviationType.LATE:
                self.stats['late'] += 1
            elif deviation.deviation_type == DeviationType.NOT_GIVEN:
                self.stats['not_given'] += 1

            if deviation.severity == Severity.SEVERE:
                self.stats['severe_count'] += 1

        return self.deviations

    def save_to_database(self, session: Session) -> Dict[str, int]:
        """
        将偏差结果保存到数据库

        Args:
            session: 数据库 session

        Returns:
            Dict 保存统计信息
        """
        saved_count = 0
        for dev in self.deviations:
            session.add(dev)
            saved_count += 1

        session.commit()
        return {
            'saved': saved_count,
            'compliant': self.stats['compliant'],
            'early': self.stats['early'],
            'late': self.stats['late'],
            'not_given': self.stats['not_given'],
            'severe_count': self.stats['severe_count']
        }

    def get_stats(self) -> Dict[str, int]:
        """获取偏差检测统计信息"""
        return self.stats.copy()

    def get_compliance_rate(self) -> float:
        """计算合规率"""
        if self.stats['total'] == 0:
            return 0.0
        return self.stats['compliant'] / self.stats['total'] * 100

    def get_deviations_by_type(self, deviation_type: DeviationType) -> List[DeviationRecord]:
        """获取指定类型的偏差记录"""
        return [d for d in self.deviations if d.deviation_type == deviation_type]

    def get_severe_deviations(self) -> List[DeviationRecord]:
        """获取所有严重偏差记录"""
        return [d for d in self.deviations if d.severity == Severity.SEVERE]


def run_detection(session: Session, early_threshold: int = 30, late_threshold: int = 60) -> tuple:
    """
    运行偏差检测的便捷函数

    Args:
        session: 数据库 session
        early_threshold: 过早阈值（分钟）
        late_threshold: 过晚阈值（分钟）

    Returns:
        (偏差记录列表, 统计信息)
    """
    from src.models import CorrelationRecord

    # 查询所有关联记录
    correlations = session.query(CorrelationRecord).all()

    if not correlations:
        return [], {'total': 0, 'compliant': 0, 'early': 0, 'late': 0, 'not_given': 0, 'severe_count': 0}

    detector = DeviationDetector(early_threshold=early_threshold, late_threshold=late_threshold)
    deviations = detector.detect_all(correlations)
    detector.save_to_database(session)

    return deviations, detector.get_stats()


if __name__ == '__main__':
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    from src.database import get_session

    session = get_session()

    try:
        from src.models import CorrelationRecord

        correlation_count = session.query(CorrelationRecord).count()
        print(f"数据库中现有 {correlation_count} 条关联记录")

        if correlation_count > 0:
            deviations, stats = run_detection(session)
            print(f"\n偏差检测完成:")
            print(f"  - 总记录数: {stats['total']}")
            print(f"  - 合规: {stats['compliant']}")
            print(f"  - 过早: {stats['early']}")
            print(f"  - 过晚: {stats['late']}")
            print(f"  - 未给药: {stats['not_given']}")
            print(f"  - 严重偏差: {stats['severe_count']}")

            compliance_rate = (stats['compliant'] / stats['total'] * 100) if stats['total'] > 0 else 0
            print(f"  - 合规率: {compliance_rate:.1f}%")
        else:
            print("请先运行关联引擎生成关联记录")

    finally:
        session.close()