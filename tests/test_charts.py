"""
可视化图表增强模块测试
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from datetime import datetime, timedelta
from collections import namedtuple

from src.reports.charts import ChartGenerator
from src.models import DeviationRecord, DeviationType, Severity, Surgery


def create_mock_surgeries():
    """创建模拟手术数据"""
    base_time = datetime(2026, 6, 1, 8, 0, 0)
    surgeries = []

    # 科室列表
    depts = ['骨科', '心外科', '普外科', '泌尿外科']
    # 手术类型列表
    surgery_types = ['关节置换', '心脏搭桥', '胆囊切除', '前列腺切除', '骨折内固定', '阑尾切除']
    # 医生列表
    surgeons = ['张医生', '李医生', '王医生', '赵医生', '刘医生', '陈医生']

    for i in range(50):
        surgery = Surgery(
            id=i + 1,
            patient_id=f'P{i+1:04d}',
            surgery_id=f'S{i+1:06d}',
            scheduled_time=base_time + timedelta(days=i % 30, hours=i % 12),
            incision_time=base_time + timedelta(days=i % 30, hours=i % 12 + 1),
            surgeon=surgeons[i % len(surgeons)],
            dept=depts[i % len(depts)],
            surgery_type=surgery_types[i % len(surgery_types)]
        )
        surgeries.append(surgery)

    return surgeries


def create_mock_deviations(surgeries):
    """创建模拟偏差数据"""
    deviations = []

    for i, surgery in enumerate(surgeries):
        # 模拟不同偏差类型分布
        if i % 10 == 0:
            dev_type = DeviationType.COMPLIANT
            severity = Severity.NONE
        elif i % 10 == 1:
            dev_type = DeviationType.EARLY
            severity = Severity.MINOR
        elif i % 10 == 2:
            dev_type = DeviationType.LATE
            severity = Severity.MINOR
        elif i % 10 == 3:
            dev_type = DeviationType.NOT_GIVEN
            severity = Severity.SEVERE
        else:
            dev_type = DeviationType.COMPLIANT
            severity = Severity.NONE

        deviation = DeviationRecord(
            id=i + 1,
            surgery_id=surgery.id,
            deviation_type=dev_type,
            severity=severity,
            time_difference_minutes=45 if dev_type == DeviationType.COMPLIANT else (20 if dev_type == DeviationType.EARLY else (90 if dev_type == DeviationType.LATE else None))
        )
        deviations.append(deviation)

    return deviations


class TestChartGenerator:
    """图表生成器测试"""

    def setup_method(self):
        """测试前准备"""
        self.generator = ChartGenerator()
        self.surgeries = create_mock_surgeries()
        self.deviations = create_mock_deviations(self.surgeries)

    def test_init(self):
        """测试初始化"""
        assert self.generator is not None
        assert hasattr(self.generator, 'DEVIATION_COLORS')
        assert 'compliant' in self.generator.DEVIATION_COLORS
        assert 'early' in self.generator.DEVIATION_COLORS
        assert 'late' in self.generator.DEVIATION_COLORS
        assert 'not_given' in self.generator.DEVIATION_COLORS

    def test_surgery_type_dept_heatmap(self):
        """测试手术类型×科室交叉热图"""
        result = self.generator.surgery_type_dept_heatmap(self.deviations, self.surgeries)

        assert result['type'] == 'heatmap'
        assert 'data' in result
        assert 'depts' in result['data']
        assert 'surgery_types' in result['data']
        assert 'matrix' in result['data']

        # 验证数据结构
        assert len(result['data']['depts']) > 0
        assert len(result['data']['surgery_types']) > 0
        assert len(result['data']['matrix']) > 0

        # 验证矩阵行数等于科室数
        assert len(result['data']['matrix']) == len(result['data']['depts'])

        # 验证每行数据
        for row in result['data']['matrix']:
            assert len(row) == len(result['data']['surgery_types']) + 1  # +1 for dept name

    def test_deviation_type_pie(self):
        """测试偏差类型分布饼图"""
        result = self.generator.deviation_type_pie(self.deviations)

        assert result['type'] == 'pie'
        assert 'data' in result
        assert 'labels' in result['data']
        assert 'datasets' in result['data']

        # 验证标签
        assert '合规' in result['data']['labels']
        assert '过早' in result['data']['labels']
        assert '过晚' in result['data']['labels']
        assert '未给药' in result['data']['labels']

        # 验证数据
        assert len(result['data']['datasets']) == 1
        data = result['data']['datasets'][0]['data']
        assert len(data) == 4

        # 验证总数
        assert result['metadata']['total'] == len(self.deviations)

        # 验证百分比
        assert len(result['metadata']['percentages']) == 4
        assert sum(result['metadata']['percentages']) == pytest.approx(100, abs=0.1)

    def test_surgeon_league_table(self):
        """测试主刀医生排行榜"""
        result = self.generator.surgeon_league_table(self.deviations, self.surgeries)

        assert isinstance(result, list)

        # 验证排序（按合规率降序）
        if len(result) > 1:
            for i in range(len(result) - 1):
                assert result[i]['rate'] >= result[i + 1]['rate']

        # 验证字段
        for entry in result:
            assert 'rank' in entry
            assert 'surgeon' in entry
            assert 'dept' in entry
            assert 'total' in entry
            assert 'compliant' in entry
            assert 'rate' in entry
            assert entry['total'] >= 3  # 最小手术数过滤

    def test_surgeon_league_table_min_surgeries(self):
        """测试主刀医生排行榜最小手术数过滤"""
        # 测试 min_surgeries=5
        result = self.generator.surgeon_league_table(self.deviations, self.surgeries, min_surgeries=5)

        for entry in result:
            assert entry['total'] >= 5

    def test_get_compliance_color(self):
        """测试合规率颜色获取"""
        # 测试不同合规率区间
        assert self.generator.get_compliance_color(95) == ('#d4edda', '#155724')  # >=90%
        assert self.generator.get_compliance_color(85) == ('#c3e6cb', '#1e7e34')  # >=80%
        assert self.generator.get_compliance_color(75) == ('#fff3cd', '#856404')  # >=70%
        assert self.generator.get_compliance_color(65) == ('#ffe5d0', '#c75000')  # >=60%
        assert self.generator.get_compliance_color(55) == ('#f8d7da', '#721c24')  # <60%

    def test_generate_chart_config(self):
        """测试图表配置生成"""
        # 测试热图配置
        heatmap_config = self.generator.generate_chart_config('heatmap', self.deviations, self.surgeries)
        assert heatmap_config is not None
        assert heatmap_config['type'] == 'heatmap'

        # 测试饼图配置
        pie_config = self.generator.generate_chart_config('pie', self.deviations, self.surgeries)
        assert pie_config is not None
        assert pie_config['type'] == 'pie'

        # 测试排行榜配置
        table_config = self.generator.generate_chart_config('surgeon_table', self.deviations, self.surgeries)
        assert table_config is not None
        assert table_config['type'] == 'table'

        # 测试无效类型
        invalid_config = self.generator.generate_chart_config('invalid', self.deviations, self.surgeries)
        assert invalid_config is None

    def test_export_surgeon_csv(self):
        """测试医生排行榜CSV导出"""
        import tempfile

        # 创建临时文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8-sig') as f:
            temp_path = f.name

        try:
            result_path = self.generator.export_surgeon_csv(
                self.deviations,
                self.surgeries,
                temp_path,
                min_surgeries=3
            )

            assert result_path == temp_path
            assert os.path.exists(temp_path)

            # 验证CSV内容
            import csv
            with open(temp_path, 'r', encoding='utf-8-sig') as f:
                reader = csv.DictReader(f)
                rows = list(reader)

                assert len(rows) > 0
                assert '排名' in rows[0]
                assert '主刀医生' in rows[0]
                assert '科室' in rows[0]
                assert '手术数' in rows[0]
                assert '合规率(%)' in rows[0]

        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_empty_data(self):
        """测试空数据处理"""
        # 空偏差数据
        result = self.generator.deviation_type_pie([])
        assert result['metadata']['total'] == 0

        # 空手术数据
        result = self.generator.surgery_type_dept_heatmap([], [])
        assert result['data']['depts'] == []
        assert result['data']['surgery_types'] == []

        # 空医生数据
        result = self.generator.surgeon_league_table([], [])
        assert result == []


class TestChartIntegration:
    """图表集成测试（与HtmlReporter集成）"""

    def setup_method(self):
        """测试前准备"""
        self.generator = ChartGenerator()
        self.surgeries = create_mock_surgeries()
        self.deviations = create_mock_deviations(self.surgeries)

    def test_data_consistency(self):
        """测试数据一致性"""
        # 饼图数据
        pie = self.generator.deviation_type_pie(self.deviations)
        pie_total = sum(pie['data']['datasets'][0]['data'])

        # 排行榜数据
        league = self.generator.surgeon_league_table(self.deviations, self.surgeries)
        league_surgeons = {entry['surgeon'] for entry in league}
        league_total_surgeries = sum(entry['total'] for entry in league)

        # 热图数据
        heatmap = self.generator.surgery_type_dept_heatmap(self.deviations, self.surgeries)

        # 基本一致性检查
        assert pie_total == len(self.deviations)
        assert len(league_surgeons) > 0
        assert len(heatmap['data']['depts']) > 0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])