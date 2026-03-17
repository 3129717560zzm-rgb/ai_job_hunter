"""
日志工具模块
统一管理日志输出
"""
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional


class Logger:
    """日志管理器"""

    _instance: Optional['Logger'] = None
    _logger: Optional[logging.Logger] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, name: str = "ai_job_agent", log_dir: str = None, level: int = logging.INFO):
        if self._logger is not None:
            return

        self._logger = logging.getLogger(name)
        self._logger.setLevel(level)
        self._logger.handlers.clear()

        # 控制台处理器
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_formatter = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        self._logger.addHandler(console_handler)

        # 文件处理器（如果指定了日志目录）
        if log_dir:
            log_path = Path(log_dir)
            log_path.mkdir(parents=True, exist_ok=True)
            log_file = log_path / f"job_agent_{datetime.now().strftime('%Y%m%d')}.log"

            file_handler = logging.FileHandler(log_file, encoding='utf-8')
            file_handler.setLevel(level)
            file_formatter = logging.Formatter(
                '%(asctime)s | %(levelname)-8s | %(module)s:%(lineno)d | %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            file_handler.setFormatter(file_formatter)
            self._logger.addHandler(file_handler)

    def get_logger(self) -> logging.Logger:
        """获取 logger 实例"""
        return self._logger

    def debug(self, msg: str):
        self._logger.debug(msg)

    def info(self, msg: str):
        self._logger.info(msg)

    def warning(self, msg: str):
        self._logger.warning(msg)

    def error(self, msg: str):
        self._logger.error(msg)

    def critical(self, msg: str):
        self._logger.critical(msg)

    def set_level(self, level: int):
        """设置日志级别"""
        self._logger.setLevel(level)
        for handler in self._logger.handlers:
            handler.setLevel(level)


# 全局 logger 实例
logger: Optional[Logger] = None


def get_logger() -> logging.Logger:
    """获取全局 logger 实例"""
    global logger
    if logger is None:
        logger = Logger()
    return logger.get_logger()


def init_logger(log_dir: str = None, level: int = logging.INFO):
    """初始化全局 logger"""
    global logger
    logger = Logger(log_dir=log_dir, level=level)
    return get_logger()
