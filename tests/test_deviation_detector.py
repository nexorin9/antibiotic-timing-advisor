"""
偏差检测规则引擎测试
验证偏差分级逻辑：合规（30-60分钟）、过早（<30分钟）、过晚（>60分钟）、未给药
"""
import sys
import os
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.deviation_detector import DeviationDetector
from src.models import DeviationType, Severity, CorrelationRecord


class TestDeviationClassification(unittest.TestCase):
    """测试偏差分类逻辑"""

    def setUp(self):
        """设置测试"""
        self.detector = DeviationDetector(early_threshold=30, late_threshold=60)

    def _create_correlation(self, time_diff_minutes: int, is_matched: bool = True) -> CorrelationRecord:
        """创建测试用关联记录"""
        corr = CorrelationRecord(
            id=1,
            surgery_id=1,
            pharmacy_record_id=1,
            time_difference_minutes=time_diff_minutes,
            is_matched=is_matched,
            match_note=None
        )
        return corr

    # ===== 合规测试 =====
    def test_compliant_exactly_30_minutes(self):
        """测试：切皮前恰好 30 分钟给药 = 合规"""
        corr = self._create_correlation(time_diff_minutes=30)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.COMPLIANT)
        self.assertEqual(deviation.severity, Severity.NONE)

    def test_compliant_exactly_60_minutes(self):
        """测试：切皮前恰好 60 分钟给药 = 合规"""
        corr = self._create_correlation(time_diff_minutes=60)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.COMPLIANT)
        self.assertEqual(deviation.severity, Severity.NONE)

    def test_compliant_45_minutes(self):
        """测试：切皮前 45 分钟给药 = 合规"""
        corr = self._create_correlation(time_diff_minutes=45)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.COMPLIANT)
        self.assertEqual(deviation.severity, Severity.NONE)

    # ===== 过早测试 =====
    def test_early_29_minutes(self):
        """测试：切皮前 29 分钟给药 = 过早（轻微）"""
        corr = self._create_correlation(time_diff_minutes=29)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.EARLY)
        self.assertEqual(deviation.severity, Severity.MINOR)

    def test_early_15_minutes(self):
        """测试：切皮前 15 分钟给药 = 过早（轻微）"""
        corr = self._create_correlation(time_diff_minutes=15)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.EARLY)
        self.assertEqual(deviation.severity, Severity.MINOR)

    def test_early_zero_minutes(self):
        """测试：切皮前 0 分钟给药 = 过早（轻微）"""
        corr = self._create_correlation(time_diff_minutes=0)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.EARLY)
        self.assertEqual(deviation.severity, Severity.MINOR)

    # ===== 过晚测试 =====
    def test_late_61_minutes(self):
        """测试：切皮前 61 分钟给药 = 过晚（轻微）"""
        corr = self._create_correlation(time_diff_minutes=61)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.LATE)
        self.assertEqual(deviation.severity, Severity.MINOR)

    def test_late_90_minutes(self):
        """测试：切皮前 90 分钟给药 = 过晚（严重）"""
        corr = self._create_correlation(time_diff_minutes=90)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.LATE)
        self.assertEqual(deviation.severity, Severity.SEVERE)

    def test_late_after_incision(self):
        """测试：切皮后给药 = 过晚（严重）"""
        corr = self._create_correlation(time_diff_minutes=-30)  # 切皮后30分钟
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.LATE)
        self.assertEqual(deviation.severity, Severity.SEVERE)

    # ===== 未给药测试 =====
    def test_not_given_unmatched(self):
        """测试：未匹配到发药记录 = 未给药（严重）"""
        corr = self._create_correlation(time_diff_minutes=None, is_matched=False)
        deviation = self.detector.detect_deviation(corr)
        self.assertEqual(deviation.deviation_type, DeviationType.NOT_GIVEN)
        self.assertEqual(deviation.severity, Severity.SEVERE)


class TestDeviationNoteGeneration(unittest.TestCase):
    """测试偏差说明生成"""

    def setUp(self):
        """设置测试"""
        self.detector = DeviationDetector(early_threshold=30, late_threshold=60)

    def _create_correlation(self, time_diff_minutes: int, is_matched: bool = True) -> CorrelationRecord:
        """创建测试用关联记录"""
        corr = CorrelationRecord(
            id=1,
            surgery_id=1,
            pharmacy_record_id=1,
            time_difference_minutes=time_diff_minutes,
            is_matched=is_matched,
            match_note=None
        )
        return corr

    def test_compliant_note(self):
        """测试：合规说明"""
        corr = self._create_correlation(time_diff_minutes=45)
        deviation = self.detector.detect_deviation(corr)
        self.assertIn("合规", deviation.deviation_note)
        self.assertIn("45", deviation.deviation_note)

    def test_early_note(self):
        """测试：过早说明"""
        corr = self._create_correlation(time_diff_minutes=15)
        deviation = self.detector.detect_deviation(corr)
        self.assertIn("过早", deviation.deviation_note)
        self.assertIn("15", deviation.deviation_note)

    def test_late_note(self):
        """测试：过晚说明"""
        corr = self._create_correlation(time_diff_minutes=90)
        deviation = self.detector.detect_deviation(corr)
        self.assertIn("过晚", deviation.deviation_note)
        self.assertIn("90", deviation.deviation_note)

    def test_late_after_incision_note(self):
        """测试：切皮后给药说明"""
        corr = self._create_correlation(time_diff_minutes=-30)
        deviation = self.detector.detect_deviation(corr)
        self.assertIn("过晚", deviation.deviation_note)
        self.assertIn("30", deviation.deviation_note)
        self.assertIn("切皮后", deviation.deviation_note)


class TestDetectAll(unittest.TestCase):
    """测试批量偏差检测"""

    def setUp(self):
        """设置测试"""
        self.detector = DeviationDetector(early_threshold=30, late_threshold=60)

    def _create_correlation(self, time_diff_minutes: int, is_matched: bool = True, corr_id: int = 1) -> CorrelationRecord:
        """创建测试用关联记录"""
        corr = CorrelationRecord(
            id=corr_id,
            surgery_id=corr_id,
            pharmacy_record_id=corr_id,
            time_difference_minutes=time_diff_minutes,
            is_matched=is_matched,
            match_note=None
        )
        return corr

    def test_detect_all_mixed(self):
        """测试：混合偏差类型检测"""
        correlations = [
            self._create_correlation(45, True, 1),    # 合规
            self._create_correlation(15, True, 2),    # 过早
            self._create_correlation(90, True, 3),    # 过晚（严重）
            self._create_correlation(None, False, 4), # 未给药
            self._create_correlation(60, True, 5),    # 合规
        ]

        deviations = self.detector.detect_all(correlations)

        self.assertEqual(len(deviations), 5)

        stats = self.detector.get_stats()
        self.assertEqual(stats['total'], 5)
        self.assertEqual(stats['compliant'], 2)
        self.assertEqual(stats['early'], 1)
        self.assertEqual(stats['late'], 1)
        self.assertEqual(stats['not_given'], 1)
        self.assertEqual(stats['severe_count'], 2)  # 过晚90分钟 + 未给药

    def test_compliance_rate(self):
        """测试：合规率计算"""
        correlations = [
            self._create_correlation(45, True, 1),    # 合规
            self._create_correlation(15, True, 2),    # 过早
            self._create_correlation(90, True, 3),    # 过晚
            self._create_correlation(60, True, 4),    # 合规
        ]

        self.detector.detect_all(correlations)
        compliance_rate = self.detector.get_compliance_rate()

        # 4条中2条合规 = 50%
        self.assertEqual(compliance_rate, 50.0)


class TestGetDeviationsByType(unittest.TestCase):
    """测试按类型筛选偏差"""

    def setUp(self):
        """设置测试"""
        self.detector = DeviationDetector(early_threshold=30, late_threshold=60)

    def _create_correlation(self, time_diff_minutes: int, is_matched: bool = True, corr_id: int = 1) -> CorrelationRecord:
        """创建测试用关联记录"""
        corr = CorrelationRecord(
            id=corr_id,
            surgery_id=corr_id,
            pharmacy_record_id=corr_id,
            time_difference_minutes=time_diff_minutes,
            is_matched=is_matched,
            match_note=None
        )
        return corr

    def test_get_severe_deviations(self):
        """测试：获取严重偏差"""
        correlations = [
            self._create_correlation(45, True, 1),    # 合规
            self._create_correlation(15, True, 2),    # 过早（轻微）
            self._create_correlation(90, True, 3),    # 过晚（严重）
            self._create_correlation(None, False, 4), # 未给药（严重）
        ]

        self.detector.detect_all(correlations)
        severe = self.detector.get_severe_deviations()

        self.assertEqual(len(severe), 2)
        for dev in severe:
            self.assertEqual(dev.severity, Severity.SEVERE)


if __name__ == '__main__':
    unittest.main()