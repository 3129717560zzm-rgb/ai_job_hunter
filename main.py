"""
智能求职助手
主入口文件
"""
import sys
import asyncio
from pathlib import Path

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from gui.main_window import MainWindow
from utils.logger import init_logger
from config.settings import UserConfig


def main():
    """主函数"""
    # 初始化日志
    log_dir = Path(__file__).parent / "logs"
    log_dir.mkdir(exist_ok=True)
    init_logger(log_dir=str(log_dir))

    # 创建应用
    app = QApplication(sys.argv)
    app.setApplicationName("智能求职助手")
    app.setOrganizationName("AI Job Hunter")

    # 设置应用样式
    app.setStyle("Fusion")

    # 设置全局字体
    font = QFont("Microsoft YaHei", 10)
    app.setFont(font)

    # 设置高 DPI 支持
    app.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    # 创建主窗口
    window = MainWindow()
    window.show()

    # 运行应用
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
