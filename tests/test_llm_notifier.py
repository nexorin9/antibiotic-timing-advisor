"""
LLM提醒生成器测试
"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.llm_notifier import LLMNotifier
from src.models import DeviationRecord, DeviationType, Severity


class MockDeviationRecord:
    """模拟偏差记录"""
    def __init__(self, deviation_type=DeviationType.EARLY, severity=Severity.MINOR,
                 time_difference_minutes=15, surgery_id=1):
        self.id = 1
        self.surgery_id = surgery_id
        self.deviation_type = deviation_type
        self.severity = severity
        self.time_difference_minutes = time_difference_minutes
        self.deviation_note = "测试偏差"
        self.correlation_id = 1


class MockSurgery:
    """模拟手术记录"""
    def __init__(self):
        self.id = 1
        self.patient_id = "P001"
        self.surgery_id = "S001"
        self.scheduled_time = datetime(2024, 1, 15, 9, 0)
        self.incision_time = datetime(2024, 1, 15, 10, 0)
        self.incision_time_estimated = False
        self.surgeon = "张医生"
        self.dept = "骨科"
        self.surgery_type = "髋关节置换术"


class TestLLMNotifierProviderDetection:
    """测试 provider 检测"""

    def test_detect_openai_when_only_openai_key(self):
        """只有 OpenAI key 时应使用 OpenAI"""
        notifier = LLMNotifier(openai_api_key="sk-test")
        assert notifier.provider == 'openai'

    def test_detect_anthropic_when_only_anthropic_key(self):
        """只有 Anthropic key 时应使用 Anthropic"""
        notifier = LLMNotifier(anthropic_api_key="sk-ant-test")
        assert notifier.provider == 'anthropic'

    def test_detect_template_when_no_keys(self):
        """没有 API key 时应使用模板"""
        notifier = LLMNotifier()
        assert notifier.provider == 'template'

    def test_openai_priority_over_anthropic(self):
        """同时有 key 时，OpenAI 优先"""
        notifier = LLMNotifier(openai_api_key="sk-test", anthropic_api_key="sk-ant-test")
        assert notifier.provider == 'openai'


class TestTemplateReminderGeneration:
    """测试模板降级生成"""

    def test_generate_early_deviation_reminder(self):
        """测试过早偏差的模板提醒生成"""
        notifier = LLMNotifier()
        deviation = MockDeviationRecord(
            deviation_type=DeviationType.EARLY,
            severity=Severity.MINOR,
            time_difference_minutes=15
        )

        reminder = notifier._generate_template_reminder(deviation, {
            'surgeon': '张医生',
            'dept': '骨科',
            'surgery_type': '髋关节置换术'
        })

        assert '张医生' in reminder
        assert '骨科' in reminder
        assert '偏早' in reminder or '提前' in reminder
        assert '15' in reminder
        assert len(reminder) < 300  # 不应过长

    def test_generate_late_deviation_reminder(self):
        """测试过晚偏差的模板提醒生成"""
        notifier = LLMNotifier()
        deviation = MockDeviationRecord(
            deviation_type=DeviationType.LATE,
            severity=Severity.SEVERE,
            time_difference_minutes=90
        )

        reminder = notifier._generate_template_reminder(deviation, {
            'surgeon': '李医生',
            'dept': '普外科',
            'surgery_type': '腹腔镜手术'
        })

        assert '李医生' in reminder
        assert '普外科' in reminder
        assert '偏晚' in reminder
        assert '90' in reminder

    def test_generate_not_given_reminder(self):
        """测试未给药的模板提醒生成"""
        notifier = LLMNotifier()
        deviation = MockDeviationRecord(
            deviation_type=DeviationType.NOT_GIVEN,
            severity=Severity.SEVERE,
            time_difference_minutes=None
        )

        reminder = notifier._generate_template_reminder(deviation, {
            'surgeon': '王医生',
            'dept': '心外科',
            'surgery_type': '心脏搭桥术'
        })

        assert '王医生' in reminder
        assert '未给药' in reminder or '未发现' in reminder

    def test_compliant_returns_empty(self):
        """合规记录不生成提醒"""
        notifier = LLMNotifier()
        deviation = MockDeviationRecord(
            deviation_type=DeviationType.COMPLIANT,
            severity=Severity.NONE,
            time_difference_minutes=45
        )

        reminder = notifier._generate_template_reminder(deviation, {
            'surgeon': '赵医生',
            'dept': '泌尿外科',
            'surgery_type': '经尿道手术'
        })

        assert reminder == ""


class TestGenerateReminderCard:
    """测试 generate_reminder_card 方法"""

    def test_compliant_deviation_returns_empty(self):
        """合规偏差不生成提醒"""
        notifier = LLMNotifier()
        deviation = MockDeviationRecord(deviation_type=DeviationType.COMPLIANT)

        result = notifier.generate_reminder_card(deviation)
        assert result == ""

    def test_template_fallback_when_no_api(self):
        """无 API 时降级到模板"""
        notifier = LLMNotifier()  # 无 API key
        notifier.provider = 'template'  # 强制设为 template

        deviation = MockDeviationRecord(
            deviation_type=DeviationType.EARLY,
            severity=Severity.MINOR,
            time_difference_minutes=20
        )

        result = notifier.generate_reminder_card(deviation)
        assert result != ""
        assert '医生' in result  # 默认 surgeon
        assert '偏早' in result  # 过早偏差模板使用"偏早"描述

    @patch('src.llm_notifier.LLMNotifier._call_openai')
    def test_openai_fallback_to_template_on_error(self, mock_call):
        """OpenAI 调用失败时降级到模板"""
        mock_call.return_value = None  # API 调用失败

        notifier = LLMNotifier(openai_api_key="sk-test")
        notifier.provider = 'openai'

        deviation = MockDeviationRecord(
            deviation_type=DeviationType.LATE,
            severity=Severity.SEVERE,
            time_difference_minutes=120
        )

        result = notifier.generate_reminder_card(deviation)
        # 应该降级到模板
        assert result != ""
        assert '偏晚' in result  # 过晚偏差模板使用"偏晚"描述


class TestBatchGeneration:
    """测试批量生成"""

    def test_generate_batch_filters_compliant(self):
        """批量生成过滤合规记录"""
        notifier = LLMNotifier()
        notifier.provider = 'template'

        deviations = [
            MockDeviationRecord(deviation_type=DeviationType.EARLY),
            MockDeviationRecord(deviation_type=DeviationType.COMPLIANT),
            MockDeviationRecord(deviation_type=DeviationType.LATE),
            MockDeviationRecord(deviation_type=DeviationType.NOT_GIVEN),
        ]

        results = notifier.generate_batch(deviations)

        # 合规记录不应包含在结果中
        assert len(results) == 3

    def test_empty_input_returns_empty(self):
        """空输入返回空列表"""
        notifier = LLMNotifier()
        results = notifier.generate_batch([])
        assert results == []


class TestLLMPromptBuilding:
    """测试 LLM prompt 构建"""

    def test_build_prompt_contains_surgery_info(self):
        """prompt 应包含手术信息"""
        notifier = LLMNotifier()
        deviation = MockDeviationRecord(
            deviation_type=DeviationType.EARLY,
            severity=Severity.MINOR,
            time_difference_minutes=20
        )

        prompt = notifier._build_llm_prompt(deviation, {
            'patient_id': 'P001',
            'surgery_id': 'S001',
            'scheduled_time': datetime(2024, 1, 15, 9, 0),
            'incision_time': datetime(2024, 1, 15, 10, 0),
            'surgeon': '张医生',
            'dept': '骨科',
            'surgery_type': '髋关节置换术'
        })

        assert 'P001' in prompt
        assert '张医生' in prompt
        assert '骨科' in prompt
        assert '髋关节置换术' in prompt


class TestOpenAICall:
    """测试 OpenAI API 调用"""

    @patch('openai.OpenAI')
    def test_call_openai_success(self, mock_openai_class):
        """OpenAI 调用成功"""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="提醒卡片内容"))]
        mock_client.chat.completions.create.return_value = mock_response
        mock_openai_class.return_value = mock_client

        notifier = LLMNotifier(openai_api_key="sk-test")
        result = notifier._call_openai("测试 prompt")

        assert result == "提醒卡片内容"
        mock_client.chat.completions.create.assert_called_once()

    @patch('openai.OpenAI')
    def test_call_openai_error(self, mock_openai_class):
        """OpenAI 调用失败返回 None"""
        mock_openai_class.return_value.chat.completions.create.side_effect = Exception("API Error")

        notifier = LLMNotifier(openai_api_key="sk-test")
        result = notifier._call_openai("测试 prompt")

        assert result is None


class TestAnthropicCall:
    """测试 Anthropic API 调用"""

    @patch('anthropic.Anthropic')
    def test_call_anthropic_success(self, mock_anthropic_class):
        """Anthropic 调用成功"""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="提醒卡片内容")]
        mock_client.messages.create.return_value = mock_response
        mock_anthropic_class.return_value = mock_client

        notifier = LLMNotifier(anthropic_api_key="sk-ant-test")
        notifier.provider = 'anthropic'
        result = notifier._call_anthropic("测试 prompt")

        assert result == "提醒卡片内容"
        mock_client.messages.create.assert_called_once()

    @patch('anthropic.Anthropic')
    def test_call_anthropic_error(self, mock_anthropic_class):
        """Anthropic 调用失败返回 None"""
        mock_anthropic_class.return_value.messages.create.side_effect = Exception("API Error")

        notifier = LLMNotifier(anthropic_api_key="sk-ant-test")
        notifier.provider = 'anthropic'
        result = notifier._call_anthropic("测试 prompt")

        assert result is None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])