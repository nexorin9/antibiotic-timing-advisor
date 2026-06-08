"""
数据关联引擎 - 将 HIS 手术记录与药房发药记录关联
以 patient_id + 时间窗口（手术前后2小时）匹配手术与抗生素给药记录
"""
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Tuple
from sqlalchemy.orm import Session

from src.models import Surgery, PharmacyRecord, CorrelationRecord


class CorrelationEngine:
    """数据关联引擎"""

    def __init__(self, time_window_hours: int = 2, post_incision_window_hours: int = 1):
        """
        初始化关联引擎

        Args:
            time_window_hours: 时间窗口（小时），匹配手术前该时间范围内的发药记录
            post_incision_window_hours: 切皮后时间窗口（小时），用于捕获过晚给药情况
        """
        self.time_window_hours = time_window_hours
        self.time_window_delta = timedelta(hours=time_window_hours)
        self.post_incision_window_hours = post_incision_window_hours
        self.post_incision_delta = timedelta(hours=post_incision_window_hours)
        self.correlations: List[CorrelationRecord] = []
        self.unmatched_surgeries: List[Surgery] = []
        self.stats: Dict[str, int] = {
            'total_surgeries': 0,
            'matched': 0,
            'unmatched': 0,
            'multiple_matches': 0
        }

    def match(self, surgery: Surgery, pharmacy_records: List[PharmacyRecord]) -> Optional[PharmacyRecord]:
        """
        为一台手术匹配最合适的发药记录

        Args:
            surgery: 手术记录
            pharmacy_records: 该患者的所有发药记录

        Returns:
            匹配的发药记录，或 None（无匹配）
        """
        if not pharmacy_records or not surgery.incision_time:
            return None

        # 优先查找切皮前的发药记录（合规/过早）
        pre_window_start = surgery.incision_time - self.time_window_delta
        pre_window_end = surgery.incision_time

        pre_candidates = []
        for pr in pharmacy_records:
            if pr.patient_id != surgery.patient_id:
                continue
            if pre_window_start <= pr.dispense_time <= pre_window_end:
                pre_candidates.append(pr)

        # 如果找到切皮前的记录，选择离切皮时间最近的一个
        if pre_candidates:
            if len(pre_candidates) == 1:
                return pre_candidates[0]
            return min(pre_candidates, key=lambda pr: abs((pr.dispense_time - surgery.incision_time).total_seconds()))

        # 如果没有找到切皮前的记录，查找切皮后的记录（过晚给药）
        post_window_start = surgery.incision_time
        post_window_end = surgery.incision_time + self.post_incision_delta

        post_candidates = []
        for pr in pharmacy_records:
            if pr.patient_id != surgery.patient_id:
                continue
            if post_window_start <= pr.dispense_time <= post_window_end:
                post_candidates.append(pr)

        if post_candidates:
            if len(post_candidates) == 1:
                return post_candidates[0]
            # 选择离切皮时间最近的一个（取绝对值最小）
            return min(post_candidates, key=lambda pr: abs((pr.dispense_time - surgery.incision_time).total_seconds()))

        return None

    def calculate_time_difference(self, surgery: Surgery, pharmacy_record: PharmacyRecord) -> int:
        """
        计算给药时机与切皮时间的时间差（分钟）

        Args:
            surgery: 手术记录
            pharmacy_record: 发药记录

        Returns:
            时间差（分钟），正值表示给药在切皮之前，负值表示给药在切皮之后
        """
        if not surgery.incision_time or not pharmacy_record.dispense_time:
            return 0

        diff = (surgery.incision_time - pharmacy_record.dispense_time).total_seconds()
        return int(diff / 60)

    def correlate(self, surgeries: List[Surgery], pharmacy_records: List[PharmacyRecord]) -> List[CorrelationRecord]:
        """
        对所有手术进行关联

        Args:
            surgeries: 手术记录列表
            pharmacy_records: 发药记录列表

        Returns:
            关联记录列表
        """
        self.correlations = []
        self.unmatched_surgeries = []
        self.stats = {
            'total_surgeries': len(surgeries),
            'matched': 0,
            'unmatched': 0,
            'multiple_matches': 0
        }

        # 按 patient_id 分组发药记录，提高查询效率
        records_by_patient: Dict[str, List[PharmacyRecord]] = {}
        for pr in pharmacy_records:
            if pr.patient_id not in records_by_patient:
                records_by_patient[pr.patient_id] = []
            records_by_patient[pr.patient_id].append(pr)

        for surgery in surgeries:
            patient_records = records_by_patient.get(surgery.patient_id, [])
            matched_record = self.match(surgery, patient_records)

            if matched_record:
                time_diff = self.calculate_time_difference(surgery, matched_record)
                correlation = CorrelationRecord(
                    surgery_id=surgery.id,
                    pharmacy_record_id=matched_record.id,
                    time_difference_minutes=time_diff,
                    is_matched=True,
                    match_note=None
                )
                self.correlations.append(correlation)
                self.stats['matched'] += 1
            else:
                # 无匹配记录
                correlation = CorrelationRecord(
                    surgery_id=surgery.id,
                    pharmacy_record_id=0,  # 0 表示无匹配
                    time_difference_minutes=None,
                    is_matched=False,
                    match_note=f"在 {self.time_window_hours} 小时时间窗口内未找到发药记录"
                )
                self.correlations.append(correlation)
                self.unmatched_surgeries.append(surgery)
                self.stats['unmatched'] += 1

        return self.correlations

    def save_to_database(self, session: Session) -> Dict[str, int]:
        """
        将关联结果保存到数据库

        Args:
            session: 数据库 session

        Returns:
            统计信息
        """
        saved_count = 0
        for corr in self.correlations:
            session.add(corr)
            saved_count += 1

        session.commit()
        return {
            'saved': saved_count,
            'matched': self.stats['matched'],
            'unmatched': self.stats['unmatched']
        }

    def get_stats(self) -> Dict[str, int]:
        """获取关联统计信息"""
        return self.stats.copy()

    def get_correlations_by_surgery(self, surgery_id: int) -> List[CorrelationRecord]:
        """获取指定手术的所有关联记录"""
        return [c for c in self.correlations if c.surgery_id == surgery_id]

    def get_unmatched_surgeries(self) -> List[Surgery]:
        """获取无匹配记录的手术列表"""
        return self.unmatched_surgeries


def run_correlation(session: Session, time_window_hours: int = 2, post_incision_window_hours: int = 1) -> Tuple[List[CorrelationRecord], Dict[str, int]]:
    """
    运行关联引擎的便捷函数

    Args:
        session: 数据库 session
        time_window_hours: 时间窗口（小时）
        post_incision_window_hours: 切皮后时间窗口（小时）

    Returns:
        (关联记录列表, 统计信息)
    """
    from src.models import Surgery, PharmacyRecord

    # 查询所有手术和发药记录
    surgeries = session.query(Surgery).all()
    pharmacy_records = session.query(PharmacyRecord).all()

    engine = CorrelationEngine(time_window_hours=time_window_hours, post_incision_window_hours=post_incision_window_hours)
    correlations = engine.correlate(surgeries, pharmacy_records)
    engine.save_to_database(session)

    return correlations, engine.get_stats()


if __name__ == '__main__':
    # 测试关联引擎
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    from src.database import get_session, init_database, create_tables

    #初始化数据库
    init_database()
    create_tables()

    session = get_session()

    try:
        # 检查是否有数据
        from src.models import Surgery, PharmacyRecord
        surgery_count = session.query(Surgery).count()
        pharmacy_count = session.query(PharmacyRecord).count()

        print(f"数据库中现有 {surgery_count} 条手术记录，{pharmacy_count} 条发药记录")

        if surgery_count > 0 and pharmacy_count > 0:
            # 运行关联
            correlations, stats = run_correlation(session, time_window_hours=2)
            print(f"\n关联完成:")
            print(f"  - 总手术数: {stats['total_surgeries']}")
            print(f"  - 匹配成功: {stats['matched']}")
            print(f"  - 无匹配: {stats['unmatched']}")

            # 显示部分关联结果
            print("\n关联结果示例:")
            for corr in correlations[:5]:
                surgery = session.query(Surgery).get(corr.surgery_id)
                if surgery:
                    print(f"  - 手术 {surgery.surgery_id}: 时间差 {corr.time_difference_minutes} 分钟,匹配={'是' if corr.is_matched else '否'}")
        else:
            print("请先加载 HIS 和药房数据")

    finally:
        session.close()