"""
提醒发送渠道模块 - 支持多种发送渠道和批量发送
模拟提醒卡片发送（控制台/文件），为未来接入真实院内消息系统（钉钉/企业微信）留接口
"""
import os
import re
import time
import json
import hashlib
from typing import List, Dict, Optional, Any
from datetime import datetime
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
import logging

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from src.models import DeviationRecord, DeviationType, Severity

# 日志器
logger = logging.getLogger(__name__)


@dataclass
class ReminderMessage:
    """提醒消息结构"""
    content: str                           # 提醒内容
    deviation_record: Optional[DeviationRecord] = None  # 关联的偏差记录
    surgery_id: Optional[str] = None       # 手术ID
    surgeon: Optional[str] = None          # 主刀医生
    dept: Optional[str] = None            # 科室
    timestamp: datetime = field(default_factory=datetime.now)  # 时间戳
    priority: str = "normal"               # 优先级: normal, high, urgent
    retry_count: int = 0                   # 已重试次数
    max_retries: int = 3                  # 最大重试次数


@dataclass
class SendResult:
    """发送结果"""
    success: bool
    channel: str
    message: ReminderMessage
    error: Optional[str] = None
    sent_at: datetime = field(default_factory=datetime.now)
    retry_needed: bool = False


class NotificationChannel(ABC):
    """提醒发送渠道基类"""

    def __init__(self, name: str):
        """
        初始化渠道

        Args:
            name: 渠道名称
        """
        self.name = name
        self.logger = logging.getLogger(f"{__name__}.{name}")

    @abstractmethod
    def send(self, message: ReminderMessage) -> SendResult:
        """
        发送单条消息

        Args:
            message: 提醒消息

        Returns:
            SendResult 发送结果
        """
        pass

    @abstractmethod
    def send_batch(self, messages: List[ReminderMessage]) -> List[SendResult]:
        """
        批量发送消息

        Args:
            messages: 提醒消息列表

        Returns:
            List[SendResult] 发送结果列表
        """
        pass

    def _should_retry(self, result: SendResult) -> bool:
        """判断是否需要重试"""
        if result.success:
            return False
        if result.message.retry_count >= result.message.max_retries:
            return False
        return True


class ConsoleChannel(NotificationChannel):
    """控制台发送渠道 - 用 Rich Panel 格式打印提醒卡片"""

    def __init__(self, console: Optional[Console] = None):
        """
        初始化控制台渠道

        Args:
            console: Rich Console 实例
        """
        super().__init__("console")
        self.console = console or Console()

    def send(self, message: ReminderMessage) -> SendResult:
        """
        发送单条消息到控制台

        Args:
            message: 提醒消息

        Returns:
            SendResult 发送结果
        """
        try:
            # 根据优先级选择颜色
            priority_colors = {
                "urgent": "bold red",
                "high": "orange1",
                "normal": "cyan"
            }
            border_color = priority_colors.get(message.priority, "cyan")

            # 构建面板标题
            title_parts = []
            if message.dept:
                title_parts.append(f"{message.dept}")
            if message.surgeon:
                title_parts.append(f"{message.surgeon}")
            title = " | ".join(title_parts) if title_parts else "提醒通知"

            # 创建 Rich Panel
            panel = Panel(
                Text(message.content),
                title=f"[bold]{title}[/bold]",
                border_style=border_color,
                padding=(1, 2)
            )

            self.console.print(panel)
            self.logger.debug(f"控制台发送成功: {message.surgery_id}")

            return SendResult(
                success=True,
                channel=self.name,
                message=message
            )

        except Exception as e:
            self.logger.error(f"控制台发送失败: {e}")
            return SendResult(
                success=False,
                channel=self.name,
                message=message,
                error=str(e)
            )

    def send_batch(self, messages: List[ReminderMessage]) -> List[SendResult]:
        """
        批量发送消息到控制台

        Args:
            messages: 提醒消息列表

        Returns:
            List[SendResult] 发送结果列表
        """
        results = []
        for msg in messages:
            result = self.send(msg)
            results.append(result)
            # 每个消息之间空一行
            if msg != messages[-1]:
                self.console.print()

        return results


class FileChannel(NotificationChannel):
    """文件发送渠道 - 写入 reminders/{date}/{dept}_{surgeon}_{time}.txt"""

    def __init__(self, base_dir: str = "reminders"):
        """
        初始化文件渠道

        Args:
            base_dir: 基础目录
        """
        super().__init__("file")
        self.base_dir = Path(base_dir)
        self._ensure_base_dir()

    def _ensure_base_dir(self):
        """确保基础目录存在"""
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _generate_filename(self, message: ReminderMessage) -> str:
        """
        生成文件名

        Args:
            message: 提醒消息

        Returns:
            str 文件名
        """
        # 日期子目录
        date_str = message.timestamp.strftime('%Y-%m-%d')
        date_dir = self.base_dir / date_str
        date_dir.mkdir(parents=True, exist_ok=True)

        # 文件名：科室_医生_时间戳.txt
        dept_safe = re.sub(r'[\\/:*?"<>|]', '_', message.dept or '未知科室')
        surgeon_safe = re.sub(r'[\\/:*?"<>|]', '_', message.surgeon or '未知医生')
        time_str = message.timestamp.strftime('%H%M%S')

        filename = f"{dept_safe}_{surgeon_safe}_{time_str}.txt"
        return str(date_dir / filename)

    def send(self, message: ReminderMessage) -> SendResult:
        """
        发送单条消息到文件

        Args:
            message: 提醒消息

        Returns:
            SendResult 发送结果
        """
        try:
            filepath = self._generate_filename(message)

            # 构建文件内容
            header = f"""围手术期抗生素给药提醒
Generated: {message.timestamp.strftime('%Y-%m-%d %H:%M:%S')}
科室: {message.dept or '未知'}
主刀: {message.surgeon or '未知'}
手术ID: {message.surgery_id or '未知'}
优先级: {message.priority}
---
"""

            content = header + message.content

            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)

            self.logger.debug(f"文件发送成功: {filepath}")

            return SendResult(
                success=True,
                channel=self.name,
                message=message
            )

        except Exception as e:
            self.logger.error(f"文件发送失败: {e}")
            return SendResult(
                success=False,
                channel=self.name,
                message=message,
                error=str(e)
            )

    def send_batch(self, messages: List[ReminderMessage]) -> List[SendResult]:
        """
        批量发送消息到文件

        Args:
            messages: 提醒消息列表

        Returns:
            List[SendResult] 发送结果列表
        """
        results = []
        for msg in messages:
            result = self.send(msg)
            results.append(result)

        return results


class DingTalkChannel(NotificationChannel):
    """钉钉发送渠道 - 通过 Webhook 发送提醒卡片"""

    def __init__(self, webhook_url: Optional[str] = None,
                 secret: Optional[str] = None):
        """
        初始化钉钉渠道

        Args:
            webhook_url: 钉钉 Webhook URL
            secret: 钉钉加签密钥（可选）
        """
        super().__init__("dingtalk")
        self.webhook_url = webhook_url or os.environ.get('DINGTALK_WEBHOOK_URL')
        self.secret = secret or os.environ.get('DINGTALK_SECRET')

    def _generate_sign(self) -> Optional[str]:
        """
        生成钉钉加签

        Returns:
            str 加签字符串
        """
        if not self.secret:
            return None

        try:
            import hmac
            import hashlib
            import base64
            import urllib.parse

            timestamp = str(round(time.time() * 1000))
            secret_enc = self.secret.encode('utf-8')
            string_to_sign = f'{timestamp}\n{self.secret}'
            string_to_sign_enc = string_to_sign.encode('utf-8')
            sign = base64.b64encode(hmac.new(secret_enc, string_to_sign_enc, digestmod=hashlib.sha256).digest()).decode('utf-8')
            return urllib.parse.urlencode({'sign': sign, 'timestamp': timestamp})
        except Exception as e:
            self.logger.error(f"生成加签失败: {e}")
            return None

    def _build_card_content(self, message: ReminderMessage) -> Dict[str, Any]:
        """
        构建钉钉卡片内容

        Args:
            message: 提醒消息

        Returns:
            Dict 卡片内容
        """
        # 根据偏差类型设置颜色
        dev_type = message.deviation_record.deviation_type if message.deviation_record else None
        color_map = {
            DeviationType.EARLY: "FFFBF0",    # 黄色
            DeviationType.LATE: "FFAC5C",    # 橙色
            DeviationType.NOT_GIVEN: "FF3030",  # 红色
        }
        color = color_map.get(dev_type, "FF00FF") if dev_type else "FF00FF"

        return {
            "msgtype": "markdown",
            "markdown": {
                "title": f"【{message.dept or '科室'}】抗生素给药提醒",
                "text": f"## {message.dept or '科室'} 抗生素给药提醒\n\n"
                        f"**主刀医生**: {message.surgeon or '未知'}\n\n"
                        f"**手术ID**: {message.surgery_id or '未知'}\n\n"
                        f"**提醒内容**:\n{message.content}\n\n"
                        f"---\n"
                        f"发送时间: {message.timestamp.strftime('%Y-%m-%d %H:%M:%S')}"
            },
            "at": {
                "atMobiles": [],
                "isAtAll": False
            }
        }

    def send(self, message: ReminderMessage) -> SendResult:
        """
        发送单条消息到钉钉

        Args:
            message: 提醒消息

        Returns:
            SendResult 发送结果
        """
        if not self.webhook_url:
            return SendResult(
                success=False,
                channel=self.name,
                message=message,
                error="钉钉 Webhook URL 未配置"
            )

        try:
            import urllib.request
            import urllib.error

            # 构建请求
            url = self.webhook_url
            sign = self._generate_sign()
            if sign:
                url = f"{url}&{sign}"

            payload = json.dumps(self._build_card_content(message)).encode('utf-8')

            req = urllib.request.Request(
                url,
                data=payload,
                headers={'Content-Type': 'application/json'}
            )

            with urllib.request.urlopen(req, timeout=10) as response:
                result = json.loads(response.read().decode('utf-8'))

            if result.get('errcode') == 0:
                self.logger.debug(f"钉钉发送成功: {message.surgery_id}")
                return SendResult(
                    success=True,
                    channel=self.name,
                    message=message
                )
            else:
                error_msg = result.get('errmsg', '未知错误')
                self.logger.error(f"钉钉发送失败: {error_msg}")
                return SendResult(
                    success=False,
                    channel=self.name,
                    message=message,
                    error=error_msg
                )

        except Exception as e:
            self.logger.error(f"钉钉发送失败: {e}")
            return SendResult(
                success=False,
                channel=self.name,
                message=message,
                error=str(e)
            )

    def send_batch(self, messages: List[ReminderMessage]) -> List[SendResult]:
        """
        批量发送消息到钉钉

        Args:
            messages: 提醒消息列表

        Returns:
            List[SendResult] 发送结果列表
        """
        results = []
        for msg in messages:
            result = self.send(msg)
            results.append(result)
            # 钉钉有频率限制，间隔发送
            if msg != messages[-1]:
                time.sleep(0.5)

        return results


class NotificationQueue:
    """提醒发送队列 - 支持批量发送和重试"""

    def __init__(self, channels: List[NotificationChannel]):
        """
        初始化队列

        Args:
            channels: 发送渠道列表
        """
        self.channels = {ch.name: ch for ch in channels}
        self.pending: List[ReminderMessage] = []
        self.failed: List[ReminderMessage] = []
        self.logger = logging.getLogger(__name__)

    def add_message(self, message: ReminderMessage):
        """
        添加消息到队列

        Args:
            message: 提醒消息
        """
        self.pending.append(message)

    def add_messages(self, messages: List[ReminderMessage]):
        """
        批量添加消息到队列

        Args:
            messages: 提醒消息列表
        """
        self.pending.extend(messages)

    def send_all(self, channel_name: Optional[str] = None) -> Dict[str, List[SendResult]]:
        """
        发送队列中的所有消息

        Args:
            channel_name: 指定渠道名称（None 表示所有渠道）

        Returns:
            Dict[str, List[SendResult]] 各渠道发送结果
        """
        results_map: Dict[str, List[SendResult]] = {}

        # 确定要使用的渠道
        if channel_name:
            target_channels = [self.channels[channel_name]] if channel_name in self.channels else []
        else:
            target_channels = list(self.channels.values())

        if not target_channels:
            self.logger.warning("没有可用的发送渠道")
            return results_map

        # 通过每个渠道发送
        for channel in target_channels:
            self.logger.info(f"通过 {channel.name} 渠道发送 {len(self.pending)} 条消息")
            results = channel.send_batch(self.pending.copy())
            results_map[channel.name] = results

        # 收集失败的消息用于重试
        self.failed = []
        for channel_name, results in results_map.items():
            for result in results:
                if not result.success and result.retry_needed:
                    result.message.retry_count += 1
                    self.failed.append(result.message)

        # 清除已成功的消息，保留失败的用于重试
        self.pending = self.failed.copy()

        return results_map

    def retry_failed(self, channel_name: Optional[str] = None,
                     max_retries: int = 3) -> Dict[str, List[SendResult]]:
        """
        重试失败的消息

        Args:
            channel_name: 指定渠道名称
            max_retries: 最大重试次数

        Returns:
            Dict[str, List[SendResult]] 各渠道发送结果
        """
        if not self.failed:
            self.logger.info("没有需要重试的消息")
            return {}

        # 过滤出可以重试的消息
        retryable = [msg for msg in self.failed
                    if msg.retry_count < min(max_retries, msg.max_retries)]

        if not retryable:
            self.logger.info("所有消息已达到最大重试次数")
            return {}

        self.logger.info(f"重试 {len(retryable)} 条失败消息")
        return self.send_all(channel_name)

    def get_stats(self) -> Dict[str, Any]:
        """
        获取队列统计信息

        Returns:
            Dict 统计信息
        """
        return {
            "pending_count": len(self.pending),
            "failed_count": len(self.failed),
            "channels": list(self.channels.keys())
        }


def create_notification_queue(config: Optional[Dict[str, Any]] = None) -> NotificationQueue:
    """
    创建通知队列的便捷函数

    Args:
        config: 配置字典

    Returns:
        NotificationQueue 通知队列
    """
    config = config or {}

    channels: List[NotificationChannel] = []

    # 控制台渠道
    if config.get('enable_console', True):
        channels.append(ConsoleChannel())

    # 文件渠道
    if config.get('enable_file', True):
        file_dir = config.get('file_dir', 'reminders')
        channels.append(FileChannel(base_dir=file_dir))

    # 钉钉渠道
    webhook_url = config.get('dingtalk_webhook_url') or os.environ.get('DINGTALK_WEBHOOK_URL')
    secret = config.get('dingtalk_secret') or os.environ.get('DINGTALK_SECRET')
    if webhook_url:
        channels.append(DingTalkChannel(webhook_url=webhook_url, secret=secret))

    return NotificationQueue(channels)


def create_reminder_messages(
    reminder_texts: List[str],
    deviation_records: Optional[List[DeviationRecord]] = None
) -> List[ReminderMessage]:
    """
    从提醒文本和偏差记录创建消息列表

    Args:
        reminder_texts: 提醒文本列表
        deviation_records: 关联的偏差记录列表（可选）

    Returns:
        List[ReminderMessage] 消息列表
    """
    messages = []

    for i, text in enumerate(reminder_texts):
        deviation = deviation_records[i] if deviation_records and i < len(deviation_records) else None

        message = ReminderMessage(
            content=text,
            deviation_record=deviation,
            surgery_id=deviation.surgery.surgery_id if deviation and deviation.surgery else None,
            surgeon=deviation.surgery.surgeon if deviation and deviation.surgery else None,
            dept=deviation.surgery.dept if deviation and deviation.surgery else None,
            priority="high" if deviation and deviation.severity == Severity.SEVERE else "normal"
        )
        messages.append(message)

    return messages


if __name__ == '__main__':
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    # 测试代码
    print("=" * 50)
    print("通知渠道模块测试")
    print("=" * 50)

    # 创建测试消息
    test_message = ReminderMessage(
        content="【骨科提醒】尊敬的 张医生：\n\n您近期的一台 髋关节置换术 存在围手术期预防性抗生素给药时机问题：\n• 偏差情况：切皮前 75 分钟给药，时机偏晚，可能无法达到有效预防浓度\n• 建议：若无禁忌，建议切皮前 30-60 分钟给药\n\n此为院感科温馨提示，供您参考。",
        surgery_id="SURG-2024-001",
        surgeon="张明",
        dept="骨科",
        priority="high"
    )

    # 测试控制台渠道
    print("\n[控制台渠道测试]")
    console_ch = ConsoleChannel()
    result = console_ch.send(test_message)
    print(f"发送结果: {'成功' if result.success else '失败'}")

    # 测试文件渠道
    print("\n[文件渠道测试]")
    file_ch = FileChannel(base_dir="test_reminders")
    result = file_ch.send(test_message)
    print(f"发送结果: {'成功' if result.success else '失败'}")

    # 测试队列
    print("\n[队列测试]")
    queue = create_notification_queue({
        'enable_console': True,
        'enable_file': True
    })
    queue.add_message(test_message)
    results = queue.send_all()
    for channel_name, channel_results in results.items():
        print(f"  {channel_name}: {len(channel_results)} 条消息")

    print("\n测试完成")