"""
通知渠道模块测试
"""
import os
import sys
import tempfile
import shutil
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

import pytest

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.notification_channel import (
    ReminderMessage,
    SendResult,
    NotificationChannel,
    ConsoleChannel,
    FileChannel,
    DingTalkChannel,
    NotificationQueue,
    create_notification_queue,
    create_reminder_messages
)
from src.models import DeviationRecord, DeviationType, Severity


class TestReminderMessage:
    """测试提醒消息结构"""

    def test_create_message(self):
        """测试创建消息"""
        msg = ReminderMessage(
            content="测试内容",
            surgery_id="SURG-001",
            surgeon="张三",
            dept="骨科",
            priority="high"
        )

        assert msg.content == "测试内容"
        assert msg.surgery_id == "SURG-001"
        assert msg.surgeon == "张三"
        assert msg.dept == "骨科"
        assert msg.priority == "high"
        assert msg.retry_count == 0
        assert msg.max_retries == 3

    def test_default_values(self):
        """测试默认值"""
        msg = ReminderMessage(content="测试内容")

        assert msg.deviation_record is None
        assert msg.surgery_id is None
        assert msg.surgeon is None
        assert msg.dept is None
        assert msg.priority == "normal"
        assert msg.retry_count == 0
        assert msg.max_retries == 3
        assert isinstance(msg.timestamp, datetime)


class TestSendResult:
    """测试发送结果"""

    def test_success_result(self):
        """测试成功结果"""
        msg = ReminderMessage(content="测试")
        result = SendResult(success=True, channel="test", message=msg)

        assert result.success is True
        assert result.channel == "test"
        assert result.message == msg
        assert result.error is None

    def test_failure_result(self):
        """测试失败结果"""
        msg = ReminderMessage(content="测试")
        result = SendResult(
            success=False,
            channel="test",
            message=msg,
            error="网络错误"
        )

        assert result.success is False
        assert result.error == "网络错误"


class TestConsoleChannel:
    """测试控制台渠道"""

    def test_send_message(self):
        """测试发送消息到控制台"""
        from rich.console import Console
        from io import StringIO

        # 创建 mock console
        mock_console = Mock(spec=Console)
        mock_console.print = Mock()

        channel = ConsoleChannel(console=mock_console)

        msg = ReminderMessage(
            content="测试内容",
            surgery_id="SURG-001",
            surgeon="张三",
            dept="骨科"
        )

        result = channel.send(msg)

        assert result.success is True
        assert result.channel == "console"
        mock_console.print.assert_called_once()

    def test_send_batch(self):
        """测试批量发送"""
        from rich.console import Console

        mock_console = Mock(spec=Console)
        mock_console.print = Mock()

        channel = ConsoleChannel(console=mock_console)

        messages = [
            ReminderMessage(content="测试1", dept="骨科", surgeon="张"),
            ReminderMessage(content="测试2", dept="心外", surgeon="李"),
        ]

        results = channel.send_batch(messages)

        assert len(results) == 2
        assert all(r.success for r in results)
        # 批量发送调用 print 三次：msg1 Panel + 空白行 + msg2 Panel
        assert mock_console.print.call_count == 3


class TestFileChannel:
    """测试文件渠道"""

    def setup_method(self):
        """每个测试前创建临时目录"""
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        """每个测试后清理临时目录"""
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def test_send_message(self):
        """测试发送消息到文件"""
        channel = FileChannel(base_dir=self.temp_dir)

        msg = ReminderMessage(
            content="测试内容",
            surgery_id="SURG-001",
            surgeon="张三",
            dept="骨科",
            timestamp=datetime(2024, 1, 15, 10, 30, 0)
        )

        result = channel.send(msg)

        assert result.success is True
        assert result.channel == "file"

        # 验证文件创建
        date_dir = Path(self.temp_dir) / "2024-01-15"
        assert date_dir.exists()

        files = list(date_dir.glob("骨科_张三_103000.txt"))
        assert len(files) == 1

        content = files[0].read_text(encoding='utf-8')
        assert "测试内容" in content
        assert "骨科" in content
        assert "张三" in content

    def test_filename_sanitization(self):
        """测试文件名清理"""
        channel = FileChannel(base_dir=self.temp_dir)

        msg = ReminderMessage(
            content="测试",
            surgeon="张/李*",
            dept="骨科:外科",
            timestamp=datetime(2024, 1, 15, 10, 30, 0)
        )

        result = channel.send(msg)

        assert result.success is True

        # 验证文件名不包含非法字符
        date_dir = Path(self.temp_dir) / "2024-01-15"
        files = list(date_dir.glob("*"))
        for f in files:
            assert "/" not in f.name
            assert ":" not in f.name
            assert "*" not in f.name

    def test_send_batch(self):
        """测试批量发送"""
        channel = FileChannel(base_dir=self.temp_dir)

        messages = [
            ReminderMessage(
                content=f"测试{i}",
                surgery_id=f"SURG-00{i}",
                surgeon="张三",
                dept="骨科",
                timestamp=datetime(2024, 1, 15, 10, i, 0)
            )
            for i in range(1, 4)
        ]

        results = channel.send_batch(messages)

        assert len(results) == 3
        assert all(r.success for r in results)

        # 验证文件数量
        date_dir = Path(self.temp_dir) / "2024-01-15"
        files = list(date_dir.glob("*.txt"))
        assert len(files) == 3


class TestDingTalkChannel:
    """测试钉钉渠道"""

    def test_no_webhook_url(self):
        """测试未配置 webhook URL"""
        # 确保环境变量未设置
        with patch.dict(os.environ, {}, clear=True):
            channel = DingTalkChannel()
            msg = ReminderMessage(content="测试")

            result = channel.send(msg)

            assert result.success is False
            assert "未配置" in result.error

    def test_generate_sign(self):
        """测试加签生成"""
        channel = DingTalkChannel(secret="test-secret")
        sign = channel._generate_sign()

        assert sign is not None
        assert "sign=" in sign
        assert "timestamp=" in sign

    @patch('urllib.request.urlopen')
    def test_send_success(self, mock_urlopen):
        """测试发送成功"""
        mock_response = Mock()
        mock_response.read.return_value = b'{"errcode": 0, "errmsg": "ok"}'
        mock_response.__enter__ = Mock(return_value=mock_response)
        mock_response.__exit__ = Mock(return_value=False)
        mock_urlopen.return_value = mock_response

        channel = DingTalkChannel(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=test")
        msg = ReminderMessage(content="测试", dept="骨科", surgeon="张三")

        result = channel.send(msg)

        assert result.success is True
        mock_urlopen.assert_called_once()

    @patch('urllib.request.urlopen')
    def test_send_failure(self, mock_urlopen):
        """测试发送失败"""
        mock_response = Mock()
        mock_response.read.return_value = b'{"errcode": 1, "errmsg": "invalid token"}'
        mock_response.__enter__ = Mock(return_value=mock_response)
        mock_response.__exit__ = Mock(return_value=False)
        mock_urlopen.return_value = mock_response

        channel = DingTalkChannel(webhook_url="https://oapi.dingtalk.com/robot/send?access_token=test")
        msg = ReminderMessage(content="测试")

        result = channel.send(msg)

        assert result.success is False
        assert "invalid token" in result.error


class TestNotificationQueue:
    """测试通知队列"""

    def setup_method(self):
        """每个测试前创建队列"""
        self.console_ch = ConsoleChannel()
        self.file_ch = FileChannel(base_dir=tempfile.mkdtemp())
        self.queue = NotificationQueue([self.console_ch, self.file_ch])

    def test_add_message(self):
        """测试添加单条消息"""
        msg = ReminderMessage(content="测试")
        self.queue.add_message(msg)

        assert len(self.queue.pending) == 1

    def test_add_messages(self):
        """测试批量添加消息"""
        messages = [
            ReminderMessage(content=f"测试{i}")
            for i in range(3)
        ]
        self.queue.add_messages(messages)

        assert len(self.queue.pending) == 3

    def test_send_all_console(self):
        """测试发送所有消息（仅控制台）"""
        from rich.console import Console
        from unittest.mock import Mock

        mock_console = Mock(spec=Console)
        mock_console.print = Mock()
        console_ch = ConsoleChannel(console=mock_console)

        queue = NotificationQueue([console_ch])
        queue.add_messages([
            ReminderMessage(content="测试1", dept="骨科"),
            ReminderMessage(content="测试2", dept="心外"),
        ])

        results = queue.send_all(channel_name="console")

        assert "console" in results
        assert len(results["console"]) == 2
        assert all(r.success for r in results["console"])

    def test_retry_failed(self):
        """测试重试失败消息"""
        from rich.console import Console
        from unittest.mock import Mock

        mock_console = Mock(spec=Console)
        mock_console.print = Mock()
        console_ch = ConsoleChannel(console=mock_console)

        queue = NotificationQueue([console_ch])

        # 添加一条消息
        msg = ReminderMessage(content="测试", max_retries=3)
        queue.add_message(msg)

        # 手动标记为失败
        queue.failed.append(msg)

        results = queue.retry_failed(channel_name="console")

        # 由于消息已经被清除，需要重新添加
        assert isinstance(results, dict)

    def test_get_stats(self):
        """测试获取统计信息"""
        self.queue.add_messages([
            ReminderMessage(content="测试1"),
            ReminderMessage(content="测试2"),
        ])

        stats = self.queue.get_stats()

        assert stats["pending_count"] == 2
        assert stats["failed_count"] == 0
        assert "console" in stats["channels"]
        assert "file" in stats["channels"]


class TestCreateFunctions:
    """测试创建函数"""

    def test_create_notification_queue_default(self):
        """测试默认创建队列"""
        queue = create_notification_queue({})

        assert len(queue.channels) >= 1  # 至少有一个渠道
        assert "console" in queue.channels

    def test_create_notification_queue_with_file(self):
        """测试创建队列（包含文件渠道）"""
        with tempfile.TemporaryDirectory() as temp_dir:
            queue = create_notification_queue({
                'enable_console': True,
                'enable_file': True,
                'file_dir': temp_dir
            })

            assert "console" in queue.channels
            assert "file" in queue.channels

    def test_create_reminder_messages(self):
        """测试创建提醒消息列表"""
        # 创建 mock 偏差记录
        mock_deviation = Mock()
        mock_deviation.surgery = Mock()
        mock_deviation.surgery.surgery_id = "SURG-001"
        mock_deviation.surgery.surgeon = "张三"
        mock_deviation.surgery.dept = "骨科"
        mock_deviation.severity = Severity.SEVERE

        texts = ["提醒内容1", "提醒内容2"]
        deviations = [mock_deviation]

        messages = create_reminder_messages(texts, deviations)

        assert len(messages) == 2
        assert messages[0].content == "提醒内容1"
        assert messages[0].surgery_id == "SURG-001"
        assert messages[0].priority == "high"  # 严重偏差应该高优先级
        assert messages[1].priority == "normal"  # 非严重偏差普通优先级


class TestEdgeCases:
    """测试边界情况"""

    def test_empty_batch(self):
        """测试空批量发送"""
        channel = ConsoleChannel()
        results = channel.send_batch([])

        assert len(results) == 0

    def test_queue_with_no_channels(self):
        """测试空渠道队列"""
        queue = NotificationQueue([])

        assert len(queue.channels) == 0
        results = queue.send_all()
        assert len(results) == 0

    def test_special_characters_in_content(self):
        """测试内容中的特殊字符"""
        channel = ConsoleChannel()

        msg = ReminderMessage(
            content="测试内容\n换行\t制表\\转义\"引号",
            dept="科室",
            surgeon="医生"
        )

        result = channel.send(msg)
        assert result.success is True


if __name__ == '__main__':
    pytest.main([__file__, '-v'])