"""
日志和错误追踪模块 - 统一日志管理
记录各步骤的运行状态、错误信息、数据处理统计
日志输出到 logs/antibiotic_advisor.log
"""
import os
import sys
import logging
from pathlib import Path
from logging.handlers import RotatingFileHandler
from datetime import datetime
from typing import Optional, Dict, Any
from functools import wraps


# ============================================================================
# 日志配置常量
# ============================================================================

LOG_DIR = "logs"
LOG_FILE = "antibiotic_advisor.log"
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
MAX_BYTES = 10 * 1024 * 1024  # 10MB
BACKUP_COUNT = 5

# 全局日志器字典，用于不同模块获取自己的日志器
_loggers: Dict[str, logging.Logger] = {}


# ============================================================================
# 日志器工厂函数
# ============================================================================

def setup_logger(
    name: str = "antibiotic_advisor",
    level: str = "INFO",
    log_dir: str = LOG_DIR,
    log_file: str = LOG_FILE,
    console: bool = True
) -> logging.Logger:
    """
    设置并返回一个日志器

    Args:
        name: 日志器名称（通常用模块名）
        level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: 日志目录
        log_file: 日志文件名
        console: 是否同时输出到控制台

    Returns:
        配置好的 logging.Logger 实例
    """
    # 如果已经存在同名日志器，直接返回
    if name in _loggers:
        return _loggers[name]

    # 获取根日志器或创建新的日志器
    logger = logging.getLogger(name)

    # 设置日志级别
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 创建日志格式器
    formatter = logging.Formatter(LOG_FORMAT, DATE_FORMAT)

    # 确保日志目录存在
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # 添加文件处理器（带轮转）
    file_handler = RotatingFileHandler(
        log_path / log_file,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding='utf-8'
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # 添加控制台处理器
    if console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    #记录到全局字典
    _loggers[name] = logger

    return logger


def get_logger(name: str = "antibiotic_advisor") -> logging.Logger:
    """
    获取已配置的日志器

    Args:
        name: 日志器名称

    Returns:
        logging.Logger 实例
    """
    if name in _loggers:
        return _loggers[name]
    return setup_logger(name)


def set_log_level(level: str, logger_name: Optional[str] = None) -> None:
    """
    动态设置日志级别

    Args:
        level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        logger_name: 日志器名称（None 表示设置所有已配置的日志器）
    """
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    if logger_name:
        if logger_name in _loggers:
            logger = _loggers[logger_name]
            logger.setLevel(numeric_level)
            for handler in logger.handlers:
                handler.setLevel(numeric_level)
    else:
        # 设置所有日志器
        for logger in _loggers.values():
            logger.setLevel(numeric_level)
            for handler in logger.handlers:
                handler.setLevel(numeric_level)


# ============================================================================
# 结构化日志记录函数
# ============================================================================

def log_step_start(logger: logging.Logger, step_name: str, **kwargs) -> None:
    """记录步骤开始"""
    extra_info = " | ".join(f"{k}={v}" for k, v in kwargs.items()) if kwargs else ""
    if extra_info:
        logger.info(f"[START] {step_name} | {extra_info}")
    else:
        logger.info(f"[START] {step_name}")


def log_step_end(logger: logging.Logger, step_name: str, duration: float = None, **kwargs) -> None:
    """记录步骤结束"""
    extra_info = " | ".join(f"{k}={v}" for k, v in kwargs.items()) if kwargs else ""
    msg = f"[END] {step_name}"
    if duration is not None:
        msg += f" | 耗时: {duration:.2f}秒"
    if extra_info:
        msg += f" | {extra_info}"
    logger.info(msg)


def log_step_error(logger: logging.Logger, step_name: str, error: Exception, **kwargs) -> None:
    """记录步骤错误"""
    extra_info = " | ".join(f"{k}={v}" for k, v in kwargs.items()) if kwargs else ""
    msg = f"[ERROR] {step_name} | 错误: {str(error)}"
    if extra_info:
        msg += f" | {extra_info}"
    logger.error(msg)


def log_data_stats(logger: logging.Logger, module: str, record_count: int, error_count: int = 0, **kwargs) -> None:
    """记录数据处理统计"""
    extra_info = " | ".join(f"{k}={v}" for k, v in kwargs.items()) if kwargs else ""
    msg = f"[STATS] {module} | 处理: {record_count} 条 | 错误: {error_count} 条"
    if extra_info:
        msg += f" | {extra_info}"

    if error_count > 0:
        logger.warning(msg)
    else:
        logger.info(msg)


# ============================================================================
# 步骤装饰器
# ============================================================================

def log_step(step_name: str, log_args: bool = True):
    """
    步骤日志装饰器

    Args:
        step_name: 步骤名称
        log_args: 是否记录函数参数

    Usage:
        @log_step("加载HIS数据")
        def load_his_data(filepath):
            ...
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            logger = get_logger()
            start_time = datetime.now()

            # 记录开始
            if log_args:
                args_str = ", ".join(str(a) for a in args[:3]) # 只记录前3个参数避免过长
                kwargs_str = ", ".join(f"{k}={v}" for k, v in list(kwargs.items())[:3])
                extra = f"参数: {args_str}" + (f" | {kwargs_str}" if kwargs_str else "")
                logger.info(f"[START] {step_name} | {extra}")
            else:
                logger.info(f"[START] {step_name}")

            # 执行函数
            try:
                result = func(*args, **kwargs)
                duration = (datetime.now() - start_time).total_seconds()

                # 记录结束
                if isinstance(result, (list, tuple)):
                    logger.info(f"[END] {step_name} | 耗时: {duration:.2f}秒 | 结果: {len(result)} 条")
                else:
                    logger.info(f"[END] {step_name} | 耗时: {duration:.2f}秒")

                return result

            except Exception as e:
                duration = (datetime.now() - start_time).total_seconds()
                logger.error(f"[ERROR] {step_name} | 耗时: {duration:.2f}秒 | 错误: {str(e)}")
                raise

        return wrapper
    return decorator


# ============================================================================
# CLI 日志配置
# ============================================================================

def configure_cli_logging(verbose: bool = False, quiet: bool = False) -> None:
    """
    根据 CLI 选项配置日志级别

    Args:
        verbose: 详细模式 (DEBUG级别)
        quiet: 静默模式 (WARNING级别)
    """
    if verbose:
        level = "DEBUG"
    elif quiet:
        level = "WARNING"
    else:
        level = "INFO"

    set_log_level(level)


# ============================================================================
# 主函数入口（测试用）
# ============================================================================

if __name__ == '__main__':
    # 测试日志功能
    print("测试日志模块...")

    # 设置日志
    logger = setup_logger("test", level="DEBUG")

    # 测试基本日志
    logger.debug("这是一条 DEBUG 日志")
    logger.info("这是一条 INFO 日志")
    logger.warning("这是一条 WARNING 日志")
    logger.error("这是一条 ERROR 日志")

    # 测试结构化日志
    log_step_start(logger, "加载HIS数据", file="his_surgeries.csv", count=100)
    log_data_stats(logger, "HIS适配器", record_count=100, error_count=0)
    log_step_end(logger, "加载HIS数据", duration=1.5, saved=100)

    # 测试获取已存在的日志器
    logger2 = get_logger("test")
    logger2.info("使用 get_logger 获取已存在的日志器")

    print(f"\n日志已写入: {Path(LOG_DIR) / LOG_FILE}")
    print("测试完成!")