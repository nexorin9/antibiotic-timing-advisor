"""
科室合规率分析模块测试
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from src.analytics import Analytics, DeptStats, TrendPoint
from src.models import DeviationRecord, DeviationType, Severity, Surgery


class TestAnalytics:
    """Analytics类的单元测试"""

    @pytest.fixture
    def sample_surgeries(self):
        """创建示例手术记录"""
        surgeries = []
        base_time = datetime(2024, 1, 1, 8, 0)

        # 科室A: 10台手术，8台合规
        for i in range(10):
            surgeries.append(Surgery(
                id=100 + i,
                patient_id=f"P{i}",
                surgery_id=f"SURG-A-{i}",
                scheduled_time=base_time + timedelta(days=i),
                incision_time=base_time + timedelta(days=i, hours=1),
                surgeon="张医生",
                dept="骨科",
                surgery_type="关节置换"
            ))

        # 科室B: 10台手术，3台合规（低合规率）
        for i in range(10):
            surgeries.append(Surgery(
                id=200 + i,
                patient_id=f"P{10 + i}",
                surgery_id=f"SURG-B-{i}",
                scheduled_time=base_time + timedelta(days=i),
                incision_time=base_time + timedelta(days=i, hours=1),
                surgeon="李医生",
                dept="心外科",
                surgery_type="搭桥"
            ))

        return surgeries

    @pytest.fixture
    def sample_deviations(self, sample_surgeries):
        """创建示例偏差记录"""
        deviations = []

        # 骨科: 8合规, 1早, 1晚
        for i in range(8):
            deviations.append(DeviationRecord(
                id=1000 + i,
                surgery_id=100 + i,
                deviation_type=DeviationType.COMPLIANT,
                severity=Severity.NONE,
                time_difference_minutes=45
            ))
        deviations.append(DeviationRecord(
            id=1008,
            surgery_id=108,
            deviation_type=DeviationType.EARLY,
            severity=Severity.MINOR,
            time_difference_minutes=15
        ))
        deviations.append(DeviationRecord(
            id=1009,
            surgery_id=109,
            deviation_type=DeviationType.LATE,
            severity=Severity.MINOR,
            time_difference_minutes=75
        ))

        # 心外科: 3合规, 2早, 3晚, 2未给药
        for i in range(3):
            deviations.append(DeviationRecord(
                id=2000 + i,
                surgery_id=200 + i,
                deviation_type=DeviationType.COMPLIANT,
                severity=Severity.NONE,
                time_difference_minutes=40
            ))
        for i in range(2):
            deviations.append(DeviationRecord(
                id=2003 + i,
                surgery_id=203 + i,
                deviation_type=DeviationType.EARLY,
                severity=Severity.MINOR,
                time_difference_minutes=20
            ))
        for i in range(3):
            deviations.append(DeviationRecord(
                id=2005 + i,
                surgery_id=205 + i,
                deviation_type=DeviationType.LATE,
                severity=Severity.SEVERE,
                time_difference_minutes=90
            ))
        for i in range(2):
            deviations.append(DeviationRecord(
                id=2008 + i,
                surgery_id=208 + i,
                deviation_type=DeviationType.NOT_GIVEN,
                severity=Severity.SEVERE
            ))

        return deviations

    def test_dept_compliance_rate(self, sample_deviations, sample_surgeries):
        """测试按科室计算合规率"""
        analytics = Analytics()
        dept_stats = analytics.dept_compliance_rate(sample_deviations, sample_surgeries)

        assert "骨科" in dept_stats
        assert "心外科" in dept_stats

        #骨科: 8/10 = 80%
        bone_dept = dept_stats["骨科"]
        assert bone_dept.total == 10
        assert bone_dept.compliant == 8
        assert bone_dept.early == 1
        assert bone_dept.late == 1
        assert bone_dept.compliance_rate == 80.0

        # 心外科: 3/10 = 30%
        heart_dept = dept_stats["心外科"]
        assert heart_dept.total == 10
        assert heart_dept.compliant == 3
        assert heart_dept.early == 2
        assert heart_dept.late == 3
        assert heart_dept.not_given == 2
        assert heart_dept.compliance_rate == 30.0

    def test_identify_poor_depts(self, sample_deviations, sample_surgeries):
        """测试识别低合规率科室"""
        analytics = Analytics(threshold=0.8)
        dept_stats = analytics.dept_compliance_rate(sample_deviations, sample_surgeries)

        poor_depts = analytics.identify_poor_depts(dept_stats)

        # 只有心外科低于80%
        assert len(poor_depts) == 1
        assert poor_depts[0].dept == "心外科"
        assert poor_depts[0].compliance_rate == 30.0

    def test_identify_poor_depts_custom_threshold(self, sample_deviations, sample_surgeries):
        """测试自定义阈值"""
        analytics = Analytics(threshold=0.9)  # 90%阈值
        dept_stats = analytics.dept_compliance_rate(sample_deviations, sample_surgeries)

        poor_depts = analytics.identify_poor_depts(dept_stats)

        # 骨科(80%)和心外科(30%)都低于90%
        assert len(poor_depts) == 2
        # 按合规率升序，所以心外科在前
        assert poor_depts[0].dept == "心外科"
        assert poor_depts[1].dept == "骨科"

    def test_generate_dept_recommendations(self, sample_deviations, sample_surgeries):
        """测试生成科室整改建议"""
        analytics = Analytics(threshold=0.8)
        dept_stats = analytics.dept_compliance_rate(sample_deviations, sample_surgeries)

        recommendations = analytics.generate_dept_recommendations(dept_stats)

        #应该有建议输出
        assert len(recommendations) > 0
        # 心外科应该在建议中
        recommendation_text = "\n".join(recommendations)
        assert "心外科" in recommendation_text
        assert "30.0%" in recommendation_text or "合规率" in recommendation_text

    def test_compliance_trend(self, sample_deviations, sample_surgeries):
        """测试合规率时序计算"""
        analytics = Analytics()
        # 指定包含示例数据日期范围的日期范围
        start_date = datetime(2024, 1, 1)
        end_date = datetime(2024, 1, 31)
        trend = analytics.compliance_trend(
            sample_deviations,
            sample_surgeries,
            date_range=(start_date, end_date)
        )

        # 应该有时序数据
        assert len(trend) > 0
        # 每个数据点应该有日期、合规率等字段
        for point in trend:
            assert hasattr(point, 'date')
            assert hasattr(point, 'compliance_rate')
            assert hasattr(point, 'total')

    def test_compliance_trend_with_date_range(self, sample_deviations, sample_surgeries):
        """测试指定日期范围的时序计算"""
        analytics = Analytics()
        start_date = datetime(2024, 1, 1)
        end_date = datetime(2024, 1, 15)

        trend = analytics.compliance_trend(
            sample_deviations,
            sample_surgeries,
            date_range=(start_date, end_date)
        )

        # 所有数据点应在日期范围内
        for point in trend:
            point_date = datetime.strptime(point.date, '%Y-%m-%d')
            assert start_date <= point_date <= end_date

    def test_get_top_performers(self, sample_deviations, sample_surgeries):
        """测试获取标杆科室"""
        analytics = Analytics()
        dept_stats = analytics.dept_compliance_rate(sample_deviations, sample_surgeries)

        top_performers = analytics.get_top_performers(dept_stats, limit=1)

        # 骨科合规率更高，应该排第一
        assert len(top_performers) == 1
        assert top_performers[0].dept == "骨科"

    def test_get_overall_stats(self, sample_deviations, sample_surgeries):
        """测试总体统计"""
        analytics = Analytics()
        dept_stats = analytics.dept_compliance_rate(sample_deviations, sample_surgeries)

        overall = analytics.get_overall_stats(dept_stats)

        assert overall['total_surgeries'] == 20
        assert overall['total_compliant'] == 11  # 8 + 3
        assert overall['dept_count'] == 2
        assert overall['overall_compliance_rate'] == pytest.approx(55.0, rel=1e-9)

    def test_empty_data(self):
        """测试空数据处理"""
        analytics = Analytics()

        dept_stats = analytics.dept_compliance_rate([], [])
        assert len(dept_stats) == 0

        poor_depts = analytics.identify_poor_depts(dept_stats)
        assert len(poor_depts) == 0

        recommendations = analytics.generate_dept_recommendations(dept_stats)
        assert "无需整改建议" in recommendations[0]

    def test_threshold_conversion(self, sample_deviations, sample_surgeries):
        """测试阈值转换（百分比vs小数）"""
        analytics = Analytics(threshold=0.8)
        dept_stats = analytics.dept_compliance_rate(sample_deviations, sample_surgeries)

        # 使用小数阈值0.8识别，科室合规率是百分比形式比较
        poor_depts = analytics.identify_poor_depts(dept_stats)
        # 心外科30% < 80%，应被识别
        assert any(d.dept == "心外科" for d in poor_depts)


class TestDeptStats:
    """DeptStats 数据类的测试"""

    def test_dept_stats_creation(self):
        """测试 DeptStats 创建"""
        stats = DeptStats(
            dept="测试科室",
            total=100,
            compliant=80,
            early=10,
            late=5,
            not_given=5,
            severe=3,
            compliance_rate=80.0
        )

        assert stats.dept == "测试科室"
        assert stats.total == 100
        assert stats.compliance_rate == 80.0

    def test_dept_stats_immutability(self):
        """测试 DeptStats 不可变性"""
        stats = DeptStats(
            dept="测试科室",
            total=100,
            compliant=80,
            early=10,
            late=5,
            not_given=5,
            severe=3,
            compliance_rate=80.0
        )

        with pytest.raises(AttributeError):
            stats.total = 50


class TestTrendPoint:
    """TrendPoint 数据类的测试"""

    def test_trend_point_creation(self):
        """测试 TrendPoint 创建"""
        point = TrendPoint(
            date="2024-01-01",
            dept=None,
            total=10,
            compliant=8,
            compliance_rate=80.0
        )

        assert point.date == "2024-01-01"
        assert point.dept is None
        assert point.total == 10
        assert point.compliance_rate == 80.0

    def test_trend_point_with_dept(self):
        """测试带科室信息的 TrendPoint"""
        point = TrendPoint(
            date="2024-01-01",
            dept="骨科",
            total=5,
            compliant=4,
            compliance_rate=80.0
        )

        assert point.dept == "骨科"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])