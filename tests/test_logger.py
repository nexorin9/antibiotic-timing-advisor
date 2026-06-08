"""
测试日志模块
"""
import pytest
import os
import tempfile
from pathlib import Path
from datetime import datetime


class TestLogger:
    """日志模块测试"""

    def test_setup_logger(self, tmp_path):
        """测试日志器设置"""
        from src.logger import setup_logger, get_logger, _loggers

        # 清理已有日志器
        _loggers.clear()

        # 创建临时日志目录
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        # 设置日志器
        logger = setup_logger(
            name="test_logger",
            level="INFO",
            log_dir=str(log_dir),
            log_file="test.log"
        )

        assert logger is not None
        assert logger.name == "test_logger"
        assert logger.level == 20  # INFO level

    def test_get_logger(self, tmp_path):
        """测试获取已有日志器"""
        from src.logger import setup_logger, get_logger, _loggers

        # 清理已有日志器
        _loggers.clear()

        # 创建临时日志目录
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        # 设置日志器
        logger1 = setup_logger(
            name="test_get_logger",
            level="DEBUG",
            log_dir=str(log_dir)
        )

        # 获取已有日志器
        logger2 = get_logger("test_get_logger")

        assert logger1 is logger2

    def test_set_log_level(self, tmp_path):
        """测试动态设置日志级别"""
        from src.logger import setup_logger, set_log_level, get_logger, _loggers

        # 清理已有日志器
        _loggers.clear()

        # 创建临时日志目录
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        # 设置日志器
        logger = setup_logger(
            name="test_level",
            level="INFO",
            log_dir=str(log_dir)
        )

        # 设置为 DEBUG 级别
        set_log_level("DEBUG", "test_level")
        assert logger.level == 10 # DEBUG level

        # 设置为 WARNING 级别
        set_log_level("WARNING", "test_level")
        assert logger.level == 30  # WARNING level

    def test_log_step_start_end(self, tmp_path, capsys):
        """测试步骤日志记录"""
        from src.logger import setup_logger, log_step_start, log_step_end, get_logger, _loggers

        # 清理已有日志器
        _loggers.clear()

        # 创建临时日志目录
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        # 设置日志器
        logger = setup_logger(
            name="test_step",
            level="INFO",
            log_dir=str(log_dir)
        )

        # 测试步骤开始
        log_step_start(logger, "测试步骤", file="test.csv", count=100)

        # 测试步骤结束
        log_step_end(logger, "测试步骤", duration=1.5, saved=100)

    def test_log_data_stats(self, tmp_path, capsys):
        """测试数据统计日志"""
        from src.logger import setup_logger, log_data_stats, get_logger, _loggers

        # 清理已有日志器
        _loggers.clear()

        # 创建临时日志目录
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        # 设置日志器
        logger = setup_logger(
            name="test_stats",
            level="INFO",
            log_dir=str(log_dir)
        )

        # 测试数据统计（无错误）
        log_data_stats(logger, "测试模块", record_count=100, error_count=0)

        # 测试数据统计（有错误）
        log_data_stats(logger, "测试模块", record_count=100, error_count=5)

    def test_configure_cli_logging(self):
        """测试 CLI 日志配置"""
        from src.logger import configure_cli_logging, set_log_level, _loggers

        # 清理已有日志器
        _loggers.clear()

        # 测试 verbose 模式
        configure_cli_logging(verbose=True, quiet=False)
        # 应该设置为 DEBUG 级别 (已在 set_log_level 中实现)

        # 测试 quiet 模式
        configure_cli_logging(verbose=False, quiet=True)
        # 应该设置为 WARNING 级别

        # 测试默认模式
        configure_cli_logging(verbose=False, quiet=False)
        # 应该设置为 INFO 级别

    def test_log_file_creation(self, tmp_path):
        """测试日志文件创建"""
        from src.logger import setup_logger, get_logger, _loggers

        # 清理已有日志器
        _loggers.clear()

        # 创建临时日志目录
        log_dir = tmp_path / "logs"
        log_dir.mkdir()

        # 设置日志器
        logger = setup_logger(
            name="test_file",
            level="INFO",
            log_dir=str(log_dir),
            log_file="test_output.log"
        )

        # 写入日志
        logger.info("测试日志消息")

        # 检查日志文件是否创建
        log_file = log_dir / "test_output.log"
        assert log_file.exists()

        # 验证日志内容
        content = log_file.read_text(encoding='utf-8')
        assert "测试日志消息" in content


if __name__ == '__main__':
    pytest.main([__file__, '-v'])