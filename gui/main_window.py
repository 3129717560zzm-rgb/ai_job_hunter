"""
主窗口
智能求职助手的主界面 (终极完整版：包含去重、导出、防崩溃、流式更新、JIT延迟加载)
"""
import sys
import os
import asyncio
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
    QLabel, QPushButton, QLineEdit, QTextEdit, QFormLayout,
    QGroupBox, QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox,
    QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QProgressBar, QSplitter, QTableWidget, QTableWidgetItem,
    QHeaderView, QApplication, QFrame, QScrollArea
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QObject
from PyQt5.QtGui import QFont, QIcon, QTextCursor

from config.settings import UserConfig, LLMConfig, JobSearchConfig, MatchConfig
from models.job import Resume, Job
from database.db import DatabaseManager
from utils.logger import get_logger, init_logger


logger = get_logger()


class AsyncWorker(QThread):
    """异步工作线程"""
    progress_updated = pyqtSignal(float, str)  # progress, message
    log_updated = pyqtSignal(str, str)  # level, message
    finished = pyqtSignal(object)  # result
    error = pyqtSignal(str)  # error message

    def __init__(self, coro, loop=None):
        super().__init__()
        self.coro = coro
        self.loop = None

    def run(self):
        try:
            # 在 Windows 上使用 ProactorEventLoop 以支持子进程（Playwright 需要）
            if sys.platform == 'win32':
                pass

            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)

            result = self.loop.run_until_complete(self.coro)
            self.finished.emit(result)
        except Exception as e:
            import traceback
            error_msg = f"{str(e)}\n\n{traceback.format_exc()}"
            self.error.emit(error_msg)
        finally:
            if self.loop:
                self.loop.close()


class MainWindow(QMainWindow):
    """主窗口"""

    # ==================== 核心：全局安全通信信号 ====================
    sig_log = pyqtSignal(str, str)
    sig_status = pyqtSignal(str)
    sig_progress = pyqtSignal(int)
    sig_login_done = pyqtSignal(str, bool)
    sig_job_search_done = pyqtSignal(list)
    sig_apply_done = pyqtSignal(bool, dict)
    sig_batch_apply_done = pyqtSignal(list, int)
    sig_jobs_updated = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.user_config = UserConfig()
        self.resume = Resume()
        self.job_search_config = JobSearchConfig()
        self.current_jobs: List[Dict[str, Any]] = []
        self.applied_jobs: List[Dict[str, Any]] = []
        self.worker_thread: Optional[AsyncWorker] = None
        self.db_manager = DatabaseManager()
        self.llm_client = None
        self.active_crawlers: Dict[str, Any] = {}
        self.hr_reply_worker: Optional[QThread] = None

        # 初始化日志
        log_dir = str(Path(__file__).parent.parent.parent / "logs")
        init_logger(log_dir=log_dir)

        self._init_ui()
        self._load_saved_config()
        self._setup_log_hook()

    def _init_ui(self):
        """初始化 UI"""
        self.setWindowTitle("智能求职助手")
        self.setMinimumSize(1200, 800)
        self.resize(1400, 900)

        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(15, 15, 15, 15)

        # 标题
        title = QLabel("🤖 智能求职助手")
        title.setFont(QFont("Microsoft YaHei", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title)

        # 创建标签页
        self.tabs = QTabWidget()
        self.tabs.setFont(QFont("Microsoft YaHei", 10))

        # 添加各个标签页
        self.tabs.addTab(self._create_api_config_tab(), "API 配置")
        self.tabs.addTab(self._create_resume_tab(), "简历信息")
        self.tabs.addTab(self._create_search_config_tab(), "求职设置")
        self.tabs.addTab(self._create_platform_tab(), "平台管理")
        self.tabs.addTab(self._create_job_list_tab(), "岗位列表")
        self.tabs.addTab(self._create_apply_record_tab(), "投递记录")
        self.tabs.addTab(self._create_log_tab(), "运行日志")

        main_layout.addWidget(self.tabs)

        # 底部状态栏
        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("padding: 8px; background-color: #f0f0f0; border-radius: 4px;")
        main_layout.addWidget(self.status_label)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

    def _create_api_config_tab(self) -> QWidget:
        """创建 API 配置标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        info_label = QLabel(
            "请配置大模型 API 信息。支持通义千问（DashScope）、OpenAI、DeepSeek、Kimi 等。"
            "\nAPI Key 仅在本次会议中使用，关闭程序后不会保存。"
        )
        info_label.setStyleSheet("color: #666; padding: 10px; background-color: #f9f9f9; border-radius: 4px;")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        form_widget = QWidget()
        form_layout = QFormLayout(form_widget)
        form_layout.setSpacing(12)
        form_layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.provider_combo = QComboBox()
        self.provider_combo.addItems([
            "通义千问 (DashScope)",
            "OpenAI",
            "DeepSeek",
            "月之暗面 (Kimi)",
            "自定义 API"
        ])
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form_layout.addRow("提供商:", self.provider_combo)

        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setPlaceholderText("请输入 API Key")
        self.api_key_input.setMinimumWidth(400)
        form_layout.addRow("API Key:", self.api_key_input)

        self.toggle_api_key_btn = QPushButton("显示")
        self.toggle_api_key_btn.setFixedWidth(60)
        self.toggle_api_key_btn.clicked.connect(self._toggle_api_key_visibility)
        form_layout.addRow("", self.toggle_api_key_btn)

        self.model_name_input = QLineEdit("qwen-plus")
        self.model_name_input.setPlaceholderText("例如：qwen-plus, gpt-3.5-turbo")
        form_layout.addRow("模型名称:", self.model_name_input)

        self.base_url_input = QLineEdit()
        self.base_url_input.setPlaceholderText("留空则使用默认地址")
        form_layout.addRow("Base URL:", self.base_url_input)

        self.temperature_spin = QDoubleSpinBox()
        self.temperature_spin.setRange(0.0, 2.0)
        self.temperature_spin.setValue(0.7)
        self.temperature_spin.setSingleStep(0.1)
        form_layout.addRow("Temperature:", self.temperature_spin)

        test_btn = QPushButton("测试连接")
        test_btn.setStyleSheet("padding: 8px 20px; background-color: #4CAF50; color: white; border-radius: 4px;")
        test_btn.clicked.connect(self._test_llm_connection)
        form_layout.addRow("", test_btn)

        layout.addWidget(form_widget)
        layout.addStretch()

        return widget

    def _create_resume_tab(self) -> QWidget:
        """创建简历信息标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        info_label = QLabel(
            "请填写或上传您的简历信息。您可以选择手动填写，或上传简历图片由 AI 自动解析。"
        )
        info_label.setStyleSheet("color: #666; padding: 10px; background-color: #f9f9f9; border-radius: 4px;")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        upload_layout = QHBoxLayout()

        self.resume_file_label = QLabel("未选择文件")
        self.resume_file_label.setStyleSheet("color: #999;")

        upload_btn = QPushButton("上传简历图片")
        upload_btn.setStyleSheet("padding: 8px 20px; background-color: #2196F3; color: white; border-radius: 4px;")
        upload_btn.clicked.connect(self._upload_resume)

        parse_btn = QPushButton("AI 解析简历")
        parse_btn.setStyleSheet("padding: 8px 20px; background-color: #4CAF50; color: white; border-radius: 4px;")
        parse_btn.clicked.connect(self._parse_resume)

        upload_layout.addWidget(self.resume_file_label)
        upload_layout.addWidget(upload_btn)
        upload_layout.addWidget(parse_btn)
        layout.addLayout(upload_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        scroll_widget = QWidget()
        scroll_layout = QFormLayout(scroll_widget)
        scroll_layout.setSpacing(12)
        scroll_layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.name_input = QLineEdit()
        scroll_layout.addRow("姓名:", self.name_input)

        self.age_spin = QSpinBox()
        self.age_spin.setRange(18, 65)
        scroll_layout.addRow("年龄:", self.age_spin)

        self.phone_input = QLineEdit()
        scroll_layout.addRow("电话:", self.phone_input)

        self.email_input = QLineEdit()
        scroll_layout.addRow("邮箱:", self.email_input)

        self.location_input = QLineEdit()
        scroll_layout.addRow("所在地:", self.location_input)

        self.education_combo = QComboBox()
        self.education_combo.addItems(["请选择", "高中", "大专", "本科", "硕士", "博士"])
        scroll_layout.addRow("学历:", self.education_combo)

        self.school_input = QLineEdit()
        scroll_layout.addRow("学校:", self.school_input)

        self.major_input = QLineEdit()
        scroll_layout.addRow("专业:", self.major_input)

        self.graduation_year_spin = QSpinBox()
        self.graduation_year_spin.setRange(1990, 2030)
        self.graduation_year_spin.setValue(2024)
        scroll_layout.addRow("毕业年份:", self.graduation_year_spin)

        self.work_years_spin = QSpinBox()
        self.work_years_spin.setRange(0, 30)
        scroll_layout.addRow("工作年限:", self.work_years_spin)

        self.skills_input = QTextEdit()
        self.skills_input.setPlaceholderText("请输入技能，用逗号或换行分隔，例如：Python, Java, MySQL, Docker")
        self.skills_input.setMaximumHeight(100)
        scroll_layout.addRow("技能清单:", self.skills_input)

        self.self_eval_input = QTextEdit()
        self.self_eval_input.setPlaceholderText("请简要描述您的优势和职业目标...")
        self.self_eval_input.setMaximumHeight(100)
        scroll_layout.addRow("自我评价:", self.self_eval_input)

        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)

        save_btn = QPushButton("保存简历信息")
        save_btn.setStyleSheet("padding: 10px 30px; background-color: #4CAF50; color: white; font-size: 14px; border-radius: 4px;")
        save_btn.clicked.connect(self._save_resume)
        layout.addWidget(save_btn)

        return widget

    def _create_search_config_tab(self) -> QWidget:
        """创建求职设置标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        form_widget = QWidget()
        form_layout = QFormLayout(form_widget)
        form_layout.setSpacing(12)
        form_layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.city_input = QTextEdit()
        self.city_input.setPlaceholderText("请输入目标城市，用逗号分隔，例如：北京，上海，广州，深圳")
        self.city_input.setMaximumHeight(80)
        form_layout.addRow("目标城市:", self.city_input)

        self.keyword_input = QTextEdit()
        self.keyword_input.setPlaceholderText("请输入求职关键词，用逗号分隔，例如：Python 开发，软件工程师，后端开发")
        self.keyword_input.setMaximumHeight(80)
        form_layout.addRow("岗位关键词:", self.keyword_input)

        salary_layout = QHBoxLayout()
        self.min_salary_spin = QSpinBox()
        self.min_salary_spin.setRange(0, 100000)
        self.min_salary_spin.setSuffix(" 元")
        self.min_salary_spin.setValue(0)

        self.max_salary_spin = QSpinBox()
        self.max_salary_spin.setRange(0, 100000)
        self.max_salary_spin.setSuffix(" 元")
        self.max_salary_spin.setValue(50000)

        salary_layout.addWidget(QLabel("最低:"))
        salary_layout.addWidget(self.min_salary_spin)
        salary_layout.addWidget(QLabel("最高:"))
        salary_layout.addWidget(self.max_salary_spin)
        salary_layout.addStretch()
        form_layout.addRow("期望薪资:", salary_layout)

        self.match_score_spin = QDoubleSpinBox()
        self.match_score_spin.setRange(0, 100)
        self.match_score_spin.setValue(60)
        self.match_score_spin.setSuffix(" 分")
        form_layout.addRow("最低匹配分数:", self.match_score_spin)

        self.target_count_spin = QSpinBox()
        self.target_count_spin.setRange(1, 200)
        self.target_count_spin.setValue(15)  # 默认抓15个体验最好
        self.target_count_spin.setSuffix(" 个")
        form_layout.addRow("单次抓取数量:", self.target_count_spin)

        apply_layout = QHBoxLayout()
        self.auto_apply_check = QCheckBox("启用自动投递")
        self.auto_apply_check.setChecked(False)

        self.auto_apply_threshold_spin = QDoubleSpinBox()
        self.auto_apply_threshold_spin.setRange(0, 100)
        self.auto_apply_threshold_spin.setValue(80)
        self.auto_apply_threshold_spin.setSuffix(" 分")
        self.auto_apply_threshold_spin.setEnabled(False)

        self.auto_apply_check.stateChanged.connect(self.auto_apply_threshold_spin.setEnabled)

        apply_layout.addWidget(self.auto_apply_check)
        apply_layout.addWidget(QLabel("自动投递阈值:"))
        apply_layout.addWidget(self.auto_apply_threshold_spin)
        apply_layout.addStretch()
        form_layout.addRow("自动投递:", apply_layout)

        reply_layout = QHBoxLayout()
        self.auto_reply_check = QCheckBox("挂机：开启 Boss HR 自动回复")
        self.auto_reply_check.setChecked(False)
        self.auto_reply_check.setStyleSheet("font-weight: bold; color: #E91E63;")
        self.auto_reply_check.stateChanged.connect(self._toggle_hr_reply)

        reply_layout.addWidget(self.auto_reply_check)
        reply_layout.addStretch()
        form_layout.addRow("自动回复:", reply_layout)

        layout.addWidget(form_widget)
        layout.addStretch()

        return widget

    def _create_platform_tab(self) -> QWidget:
        """创建平台管理标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        info_label = QLabel(
            "选择您要使用的招聘平台。"
            "\n扫码登录：打开平台官网，使用手机 APP 扫描二维码完成登录。"
        )
        info_label.setStyleSheet("color: #666; padding: 10px; background-color: #f9f9f9; border-radius: 4px;")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        self.platform_list = QListWidget()
        self.platform_list.setStyleSheet("QListWidget { border: 1px solid #ddd; border-radius: 4px; }")

        platforms = [
            ("boss", "Boss 直聘", True),
            ("zhilian", "智联招聘", False),
            ("51job", "前程无忧", False),
            ("liepin", "猎聘网", False),
            ("lagou", "拉勾网", False),
        ]

        for platform_id, display_name, enabled in platforms:
            item = QListWidgetItem(f"{display_name} ({platform_id})")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            if enabled:
                item.setCheckState(Qt.Checked)
            else:
                item.setCheckState(Qt.Unchecked)
            item.setData(Qt.UserRole, platform_id)
            self.platform_list.addItem(item)

        layout.addWidget(self.platform_list)

        status_layout = QHBoxLayout()

        self.login_status_label = QLabel("登录状态：未登录")
        self.login_status_label.setStyleSheet("color: #999; padding: 8px;")

        self.login_btn = QPushButton("扫码登录 Boss 直聘")
        self.login_btn.setStyleSheet("padding: 10px 30px; background-color: #4CAF50; color: white; border-radius: 4px;")
        self.login_btn.clicked.connect(self._login_platform)

        status_layout.addWidget(self.login_status_label)
        status_layout.addStretch()
        status_layout.addWidget(self.login_btn)

        layout.addLayout(status_layout)

        layout.addStretch()

        return widget

    def _create_job_list_tab(self) -> QWidget:
        """创建岗位列表标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)

        toolbar_layout = QHBoxLayout()

        start_btn = QPushButton("🚀 开始求职")
        start_btn.setStyleSheet("padding: 12px 30px; font-size: 14px; font-weight: bold; background-color: #4CAF50; color: white; border-radius: 4px;")
        start_btn.clicked.connect(self._start_job_search)

        stop_btn = QPushButton("⏹ 停止")
        stop_btn.setStyleSheet("padding: 12px 30px; font-size: 14px; background-color: #f44336; color: white; border-radius: 4px;")
        stop_btn.clicked.connect(self._stop_job_search)

        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.setStyleSheet("padding: 12px 30px; font-size: 14px; background-color: #2196F3; color: white; border-radius: 4px;")
        refresh_btn.clicked.connect(self._refresh_job_list)

        # ============ ✨ 新增：导出表格按钮 ============
        export_btn = QPushButton("💾 导出表格")
        export_btn.setStyleSheet("padding: 12px 30px; font-size: 14px; font-weight: bold; background-color: #FF9800; color: white; border-radius: 4px;")
        export_btn.clicked.connect(self._export_job_list)

        toolbar_layout.addWidget(start_btn)
        toolbar_layout.addWidget(stop_btn)
        toolbar_layout.addWidget(refresh_btn)
        toolbar_layout.addWidget(export_btn)
        toolbar_layout.addStretch()

        layout.addLayout(toolbar_layout)

        self.job_table = QTableWidget()
        self.job_table.setColumnCount(9)
        self.job_table.setHorizontalHeaderLabels([
            "选择", "岗位名称", "公司", "城市", "薪资", "匹配度", "状态", "平台", "操作"
        ])
        self.job_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.job_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.job_table.setAlternatingRowColors(True)
        self.job_table.setStyleSheet("""
            QTableWidget {
                border: 1px solid #ddd;
                border-radius: 4px;
                gridline-color: #eee;
            }
            QTableWidget::item {
                padding: 8px;
            }
            QHeaderView::section {
                background-color: #f5f5f5;
                padding: 8px;
                border: none;
                font-weight: bold;
            }
        """)

        layout.addWidget(self.job_table)

        bottom_layout = QHBoxLayout()

        select_all_btn = QPushButton("全选")
        select_all_btn.clicked.connect(self._select_all_jobs)

        select_matched_btn = QPushButton("选择匹配的岗位")
        select_matched_btn.clicked.connect(self._select_matched_jobs)

        self.apply_selected_btn = QPushButton("投递选中岗位")
        self.apply_selected_btn.setStyleSheet("padding: 10px 25px; background-color: #4CAF50; color: white; border-radius: 4px;")
        self.apply_selected_btn.clicked.connect(self._apply_selected_jobs)

        bottom_layout.addWidget(select_all_btn)
        bottom_layout.addWidget(select_matched_btn)
        bottom_layout.addStretch()
        bottom_layout.addWidget(self.apply_selected_btn)

        layout.addLayout(bottom_layout)

        return widget

    def _create_apply_record_tab(self) -> QWidget:
        """创建投递记录标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)

        stats_layout = QHBoxLayout()

        self.total_applied_label = QLabel("已投递：0")
        self.total_applied_label.setStyleSheet("font-size: 14px; padding: 8px;")

        self.matched_label = QLabel("匹配：0")
        self.matched_label.setStyleSheet("font-size: 14px; padding: 8px;")

        stats_layout.addWidget(self.total_applied_label)
        stats_layout.addWidget(self.matched_label)
        stats_layout.addStretch()

        layout.addLayout(stats_layout)

        self.apply_table = QTableWidget()
        self.apply_table.setColumnCount(6)
        self.apply_table.setHorizontalHeaderLabels([
            "投递时间", "岗位名称", "公司", "平台", "状态", "HR 回复"
        ])
        self.apply_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.apply_table.setAlternatingRowColors(True)
        self.apply_table.setStyleSheet("""
            QTableWidget {
                border: 1px solid #ddd;
                border-radius: 4px;
                gridline-color: #eee;
            }
            QTableWidget::item {
                padding: 8px;
            }
        """)

        layout.addWidget(self.apply_table)

        refresh_btn = QPushButton("刷新记录")
        refresh_btn.setStyleSheet("padding: 8px 20px; background-color: #2196F3; color: white; border-radius: 4px;")
        refresh_btn.clicked.connect(self._refresh_apply_records)
        layout.addWidget(refresh_btn)

        return widget

    def _create_log_tab(self) -> QWidget:
        """创建运行日志标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 9))
        self.log_text.setStyleSheet("""
            QTextEdit {
                background-color: #1e1e1e;
                color: #d4d4d4;
                border: 1px solid #333;
                border-radius: 4px;
                padding: 10px;
            }
        """)

        layout.addWidget(self.log_text)

        clear_btn = QPushButton("清空日志")
        clear_btn.setStyleSheet("padding: 8px 20px; background-color: #666; color: white; border-radius: 4px;")
        clear_btn.clicked.connect(self.log_text.clear)
        layout.addWidget(clear_btn)

        return widget

    def _setup_log_hook(self):
        """设置全局信号挂钩"""
        self.sig_log.connect(self._write_log)
        self.sig_status.connect(self.status_label.setText)
        self.sig_progress.connect(self.progress_bar.setValue)
        self.sig_login_done.connect(self._handle_login_result)
        self.sig_job_search_done.connect(self._handle_job_search_result)
        self.sig_apply_done.connect(self._handle_apply_result)
        self.sig_batch_apply_done.connect(self._handle_batch_apply_result)
        self.sig_jobs_updated.connect(self._handle_jobs_updated)

    def _toggle_hr_reply(self, state):
        """开启或关闭后台自动回复线程"""
        if state == Qt.Checked:
            # 校验前置条件
            api_key = self.api_key_input.text().strip()
            if not api_key:
                QMessageBox.warning(self, "警告", "请先在【API 配置】中配置 API Key")
                self.auto_reply_check.setChecked(False)
                return
                
            provider = self._get_current_provider()
            model_name = self.model_name_input.text().strip()
            
            from llm.llm_client import create_llm_client
            self.llm_client = create_llm_client(api_key=api_key, model_name=model_name, provider=provider)
            
            # 启动线程
            from llm.hr_reply import HRReplyWorker
            self.hr_reply_worker = HRReplyWorker(self.llm_client, self.resume.to_text())
            self.hr_reply_worker.log_signal.connect(self._write_log)
            self.hr_reply_worker.status_signal.connect(self.status_label.setText)
            self.hr_reply_worker.start()
            
        else:
            # 停止线程
            if self.hr_reply_worker and self.hr_reply_worker.isRunning():
                self.hr_reply_worker.stop()
                self._write_log("info", "正在停止自动回复任务...")

    def _write_log(self, level: str, message: str):
        """写入日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        colors = {
            'info': '#4CAF50',
            'warning': '#FF9800',
            'error': '#f44336',
            'debug': '#9E9E9E'
        }
        color = colors.get(level, '#d4d4d4')

        log_line = f'<span style="color: #888;">[{timestamp}]</span> <span style="color: {color};">[{level.upper()}]</span> {message}'
        self.log_text.append(log_line)
        self.log_text.moveCursor(QTextCursor.End)

    def _on_provider_changed(self, index: int):
        models = ["qwen-plus", "gpt-3.5-turbo", "deepseek-chat", "moonshot-v1-8k", "custom"]
        self.model_name_input.setText(models[index])

    def _toggle_api_key_visibility(self):
        if self.api_key_input.echoMode() == QLineEdit.Password:
            self.api_key_input.setEchoMode(QLineEdit.Normal)
            self.toggle_api_key_btn.setText("隐藏")
        else:
            self.api_key_input.setEchoMode(QLineEdit.Password)
            self.toggle_api_key_btn.setText("显示")

    def _test_llm_connection(self):
        api_key = self.api_key_input.text().strip()
        model_name = self.model_name_input.text().strip()
        provider = self._get_current_provider()

        if not api_key:
            QMessageBox.warning(self, "警告", "请输入 API Key")
            return

        self.status_label.setText("正在测试连接...")
        self._write_log("info", f"正在测试 {provider} 连接...")

        try:
            from llm.llm_client import create_llm_client
            client = create_llm_client(api_key=api_key, model_name=model_name, provider=provider)

            if client.test_connection():
                QMessageBox.information(self, "测试结果", "连接测试成功！")
                self._write_log("info", "LLM 连接测试成功")
                self.status_label.setText("测试成功")
            else:
                QMessageBox.warning(self, "测试结果", "连接测试失败，请检查 API Key 和网络")
                self._write_log("error", "LLM 连接测试失败")
                self.status_label.setText("测试失败")
        except Exception as e:
            QMessageBox.critical(self, "测试错误", f"测试过程中出错：{str(e)}")
            self._write_log("error", f"LLM 测试错误：{str(e)}")

    def _get_current_provider(self) -> str:
        providers = ["dashscope", "openai", "deepseek", "moonshot", "custom"]
        return providers[self.provider_combo.currentIndex()]

    def _upload_resume(self):
        """上传简历图片"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择简历图片", "",
            "图片文件 (*.png *.jpg *.jpeg *.bmp);;所有文件 (*)"
        )

        if file_path:
            self.resume.resume_image_path = file_path
            self.resume_file_label.setText(f"已选择：{Path(file_path).name}")
            self._write_log("info", f"已选择简历图片：{file_path}")

    def _parse_resume(self):
        """AI 解析简历"""
        if not self.resume.resume_image_path:
            QMessageBox.warning(self, "警告", "请先选择简历图片")
            return

        api_key = self.api_key_input.text().strip()
        if not api_key:
            QMessageBox.warning(self, "警告", "请先配置 API Key")
            self.tabs.setCurrentIndex(0)
            return

        self._write_log("info", "开始解析简历...")
        self.status_label.setText("正在解析简历...")

        try:
            from llm.llm_client import create_llm_client
            from llm.resume_parser import parse_resume

            provider = self._get_current_provider()
            model_name = self.model_name_input.text().strip()
            client = create_llm_client(api_key=api_key, model_name=model_name, provider=provider)

            result = parse_resume(client, self.resume.resume_image_path)

            if 'error' not in result:
                self.name_input.setText(result.get('name', ''))
                self.age_spin.setValue(result.get('age', 0) or 0)
                self.phone_input.setText(result.get('phone', ''))
                self.email_input.setText(result.get('email', ''))
                self.location_input.setText(result.get('location', ''))

                edu = result.get('education_level', '')
                if edu:
                    idx = self.education_combo.findText(edu)
                    if idx >= 0:
                        self.education_combo.setCurrentIndex(idx)

                self.school_input.setText(result.get('school', ''))
                self.major_input.setText(result.get('major', ''))
                self.graduation_year_spin.setValue(result.get('graduation_year', 2024) or 2024)
                self.work_years_spin.setValue(result.get('work_years', 0) or 0)

                skills = result.get('skills', [])
                if skills:
                    self.skills_input.setText(', '.join(skills))

                self.self_eval_input.setText(result.get('self_evaluation', ''))

                self._write_log("info", "简历解析成功")
                self.status_label.setText("简历解析完成")
                QMessageBox.information(self, "成功", "简历解析完成！")
            else:
                self._write_log("error", f"简历解析失败：{result.get('error', '未知错误')}")
                self.status_label.setText("解析失败")
                QMessageBox.warning(self, "解析失败", result.get('error', '解析失败'))

        except Exception as e:
            self._write_log("error", f"简历解析异常：{str(e)}")
            self.status_label.setText("解析失败")
            QMessageBox.critical(self, "解析错误", f"解析过程中出错：{str(e)}")

    def _save_resume(self):
        """保存简历信息"""
        self.resume.name = self.name_input.text().strip()
        self.resume.age = self.age_spin.value()
        self.resume.phone = self.phone_input.text().strip()
        self.resume.email = self.email_input.text().strip()
        self.resume.location = self.location_input.text().strip()

        edu_text = self.education_combo.currentText()
        if edu_text != "请选择":
            self.resume.education_level = edu_text

        self.resume.school = self.school_input.text().strip()
        self.resume.major = self.major_input.text().strip()
        self.resume.graduation_year = self.graduation_year_spin.value()
        self.resume.work_years = self.work_years_spin.value()

        skills_text = self.skills_input.toPlainText().strip()
        if skills_text:
            skills = []
            for line in skills_text.replace(',', '\n').split('\n'):
                skill = line.strip()
                if skill:
                    skills.append(skill)
            self.resume.skills = skills

        self.resume.self_evaluation = self.self_eval_input.toPlainText().strip()

        QMessageBox.information(self, "成功", "简历信息已保存")
        self._write_log("info", "简历信息已保存")

    def _login_platform(self):
        """登录招聘平台 (使用信号机制)"""
        selected_platform = self._get_selected_platform()
        if not selected_platform:
            QMessageBox.warning(self, "警告", "请先选择一个平台")
            return

        self.sig_log.emit("info", f"开始唤起 {selected_platform} 登录界面...")
        self.status_label.setText(f"正在打开浏览器，请扫描二维码登录 {selected_platform}...")

        async def do_login():
            from crawler import get_crawler_for_platform
            crawler = get_crawler_for_platform(selected_platform)
            success = await crawler.login()
            if success:
                self.active_crawlers[selected_platform] = crawler
            return success

        async def login_wrapper():
            try:
                result = await do_login()
                self.sig_login_done.emit(selected_platform, result)
            except Exception as e:
                self.sig_log.emit("error", f"登录异常：{str(e)}")
                self.sig_login_done.emit(selected_platform, False)

        self.worker_thread = AsyncWorker(login_wrapper())
        self.worker_thread.start()

    def _handle_login_result(self, platform: str, success: bool):
        if success:
            self._write_log("info", f"{platform} 登录成功")
            self.login_status_label.setText(f"登录状态：{platform} 已登录")
            self.status_label.setText(f"{platform} 登录成功")
        else:
            self._write_log("error", f"{platform} 登录失败")
            self.status_label.setText("登录失败")

    def _get_selected_platform(self) -> str:
        for i in range(self.platform_list.count()):
            item = self.platform_list.item(i)
            if item.checkState() == Qt.Checked:
                return item.data(Qt.UserRole)
        return ""

    def _get_all_selected_platforms(self) -> List[str]:
        platforms = []
        for i in range(self.platform_list.count()):
            item = self.platform_list.item(i)
            if item.checkState() == Qt.Checked:
                platforms.append(item.data(Qt.UserRole))
        return platforms

    # ================= ✨ 核心改造：爬取过滤与实况打分 (完全移除生成逻辑) =================
    def _start_job_search(self):
        api_key = self.api_key_input.text().strip()
        if not api_key:
            QMessageBox.warning(self, "警告", "请先配置 API Key")
            self.tabs.setCurrentIndex(0)
            return

        if not self.resume.name and not self.resume.resume_image_path:
            QMessageBox.warning(self, "警告", "请先填写或上传简历信息")
            self.tabs.setCurrentIndex(1)
            return

        provider = self._get_current_provider()
        model_name = self.model_name_input.text().strip()
        cities_text = self.city_input.toPlainText().strip()
        cities = [c.strip() for c in cities_text.split(',') if c.strip()]
        keywords_text = self.keyword_input.toPlainText().strip()
        keywords = [k.strip() for k in keywords_text.split(',') if k.strip()]
        min_match_score = self.match_score_spin.value()

        # 获取新增的抓取数量设定，做个容错
        try:
            target_count_val = self.target_count_spin.value()
        except:
            target_count_val = 15

        platforms = self._get_all_selected_platforms()
        if not platforms:
            QMessageBox.warning(self, "警告", "请先选择一个招聘平台")
            self.tabs.setCurrentIndex(3)
            return

        self._write_log("info", "🚀 开始执行求职流程...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("正在抓取岗位...")
        self.tabs.setCurrentIndex(4)

        from llm.llm_client import create_llm_client
        self.llm_client = create_llm_client(api_key=api_key, model_name=model_name, provider=provider)

        async def do_job_search():
            from llm.matcher import match_job

            all_jobs = []
            self.sig_progress.emit(10)

            exclude_ids = self.db_manager.get_all_job_ids()
            self.sig_log.emit("info", f"🛡️ 已加载 {len(exclude_ids)} 个历史岗位去重名单")

            for platform in platforms:
                crawler = self.active_crawlers.get(platform)
                if not crawler:
                    from crawler import get_crawler_for_platform
                    crawler = get_crawler_for_platform(platform)

                for keyword in keywords:
                    for city in cities:
                        try:
                            jobs = await crawler.search_jobs(keyword, city, exclude_ids=exclude_ids, target_count=target_count_val)
                        except TypeError:
                            jobs = await crawler.search_jobs(keyword, city)

                        if jobs:
                            all_jobs.extend(jobs)
                            self.sig_log.emit("info", f"从 {platform} 搜到 {len(jobs)} 个纯全新岗位！")
                            self.sig_jobs_updated.emit(all_jobs)
                        await asyncio.sleep(1)

            self.sig_progress.emit(40)
            self.sig_status.emit("正在进行 AI 匹配打分...")
            resume_text = self.resume.to_text()

            total_jobs = len(all_jobs)
            for i, job in enumerate(all_jobs):
                if total_jobs > 0:
                    self.sig_progress.emit(40 + int(60 * (i / total_jobs)))
                
                try:
                    desc = job.get('description', '')
                    reqs = job.get('requirements', '')
                    if not desc and not reqs:
                        reqs = f"岗位：{job.get('title')}\n经验：{job.get('experience')}\n学历：{job.get('education')}\n福利：{job.get('welfare')}"

                    result = match_job(self.llm_client, desc, reqs, resume_text, self.resume.skills)

                    job['match_score'] = result['score']
                    job['match_reason'] = result['reason']

                    if result['score'] >= min_match_score:
                        job['status'] = '🌟 推荐投递'
                        self.sig_log.emit("info", f"✅ 匹配成功：{job.get('title')} ({result['score']}分)")
                    else:
                        job['status'] = '❌ 分数过低'
                        self.sig_log.emit("debug", f"淘汰岗位: {job.get('title')} ({result['score']}分)")

                except Exception as e:
                    self.sig_log.emit("error", f"匹配失败：{job.get('title')} - {str(e)}")
                    job['match_score'] = 0
                    job['status'] = '⚠️ 评估出错'

                self.sig_jobs_updated.emit(all_jobs)
                await asyncio.sleep(0.1)

            # 🔪 【核心改动】：去掉了这里生成打招呼的循环代码！搜完打完分直接结束！
            self.sig_progress.emit(100)
            self.sig_status.emit("匹配完成！请勾选心仪岗位进行投递。")
            return all_jobs

        async def job_search_wrapper():
            try:
                result = await do_job_search()
                self.sig_job_search_done.emit(result)
            except Exception as e:
                self.sig_log.emit("error", f"求职流程异常：{str(e)}")

        self.worker_thread = AsyncWorker(job_search_wrapper())
        self.worker_thread.start()

    def _handle_jobs_updated(self, jobs: list):
        self.current_jobs = jobs
        self._update_job_table()

    def _handle_job_search_result(self, all_jobs: list):
        for job in all_jobs:
            self.db_manager.save_job(job)
        self.status_label.setText("求职流程完成")
        self.sig_log.emit("info", "🎉 流程完成，数据已全部存入数据库！")

    def _stop_job_search(self):
        if self.worker_thread and self.worker_thread.isRunning():
            self.worker_thread.terminate()
            self._write_log("info", "已强行停止任务")
            self.status_label.setText("已停止")

    def _refresh_job_list(self):
        self._write_log("info", "刷新岗位列表...")
        jobs = self.db_manager.get_all_jobs(limit=100)
        self.current_jobs = jobs
        self._update_job_table()
        self._write_log("info", f"已从本地加载 {len(jobs)} 个岗位")

    def _export_job_list(self):
        current_dir = os.getcwd()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        file_path = os.path.join(current_dir, f"岗位数据导出_{timestamp}.csv")

        success = self.db_manager.export_jobs_to_csv(file_path)
        if success:
            QMessageBox.information(self, "导出成功", f"表格已成功导出至：\n{file_path}")
            self.sig_log.emit("info", f"💾 成功导出表格至: {file_path}")
        else:
            QMessageBox.warning(self, "导出失败", "导出失败，可能暂无数据或文件被其他程序占用。")
            self.sig_log.emit("error", "导出表格失败。")

    def _update_job_table(self):
        self.job_table.setRowCount(0)
        for job in self.current_jobs:
            row = self.job_table.rowCount()
            self.job_table.insertRow(row)

            checkbox = QCheckBox()
            # 根据状态自动打勾
            checkbox.setChecked(job.get('status') in ['🌟 推荐投递', 'matched'])
            self.job_table.setCellWidget(row, 0, checkbox)

            self.job_table.setItem(row, 1, QTableWidgetItem(job.get('title', '')))
            self.job_table.setItem(row, 2, QTableWidgetItem(job.get('company', '')))
            self.job_table.setItem(row, 3, QTableWidgetItem(job.get('city', '')))
            self.job_table.setItem(row, 4, QTableWidgetItem(job.get('salary', '')))

            score = job.get('match_score')
            if score is None:
                match_item = QTableWidgetItem("待评估...")
                match_item.setBackground(Qt.lightGray)
            else:
                match_item = QTableWidgetItem(f"{score:.0f}%")
                if score >= 80:
                    match_item.setBackground(Qt.green)
                elif score >= 60:
                    match_item.setBackground(Qt.yellow)
                else:
                    match_item.setBackground(Qt.red)
            self.job_table.setItem(row, 5, match_item)

            self.job_table.setItem(row, 6, QTableWidgetItem(job.get('status', 'new')))
            self.job_table.setItem(row, 7, QTableWidgetItem(job.get('platform', '')))

            apply_btn = QPushButton("投递")
            apply_btn.setStyleSheet("padding: 4px 10px; background-color: #4CAF50; color: white; border-radius: 4px;")
            apply_btn.clicked.connect(lambda checked, j=job: self._apply_single_job(j))
            self.job_table.setCellWidget(row, 8, apply_btn)

    # ================= ✨ JIT 单点投递延迟生成逻辑 =================
    def _apply_single_job(self, job: Dict[str, Any]):
        async def do_apply():
            # ============ 🚀 JIT 延迟生成启动 ============
            self.sig_log.emit("info", f"🧠 正在实时构思 {job.get('company')} 的专属话术...")
            try:
                from llm.greeting import generate_greeting
                job_desc = job.get('description', '')
                if not job_desc:
                    job_desc = f"经验：{job.get('experience')}，学历：{job.get('education')}，福利：{job.get('welfare')}"

                # 这一步耗时正好充当爬虫前置思考等待时间
                greeting = generate_greeting(
                    self.llm_client, job.get('title', ''), job.get('company', ''),
                    job_desc, self.resume.to_text(), job.get('hr_name')
                )
                job['greeting'] = greeting
                self.sig_log.emit("info", f"📝 话术已就绪，准备发送...")
            except Exception as e:
                job['greeting'] = "您好，我对贵公司的岗位很感兴趣！"
                self.sig_log.emit("warning", f"话术生成失败，使用备用: {e}")

            # ============ 执行真实投递 ============
            platform = job.get('platform', 'boss')
            crawler = self.active_crawlers.get(platform)
            if not crawler:
                from crawler import get_crawler_for_platform
                crawler = get_crawler_for_platform(platform)

            success = await crawler.apply_job(job.get('id'), job['greeting'])
            return success, job

        async def apply_wrapper():
            try:
                success, returned_job = await do_apply()
                self.sig_apply_done.emit(success, returned_job)
            except Exception as e:
                self.sig_log.emit("error", f"投递异常: {e}")

        self.worker_thread = AsyncWorker(apply_wrapper())
        self.worker_thread.start()

    def _handle_apply_result(self, success: bool, job: dict):
        if success:
            self._write_log("info", f"投递成功：{job.get('title')} - {job.get('company')}")
            self.db_manager.save_apply_record(
                job.get('id'),
                job.get('title'),
                job.get('company'),
                job.get('platform'),
                job.get('greeting')
            )
            self._refresh_apply_records()
            QMessageBox.information(self, "成功", f"已投递：{job.get('title')}")
        else:
            self._write_log("error", f"投递失败：{job.get('title')} - {job.get('company')}")
            QMessageBox.warning(self, "失败", f"投递失败：{job.get('title')}")

    def _select_all_jobs(self):
        for row in range(self.job_table.rowCount()):
            checkbox = self.job_table.cellWidget(row, 0)
            if checkbox:
                checkbox.setChecked(True)

    def _select_matched_jobs(self):
        for row in range(self.job_table.rowCount()):
            checkbox = self.job_table.cellWidget(row, 0)
            match_item = self.job_table.item(row, 5)
            if checkbox and match_item:
                try:
                    score = float(match_item.text().replace('%', ''))
                    if score >= 60:
                        checkbox.setChecked(True)
                except:
                    pass

    # ================= ✨ JIT 批量投递延迟生成逻辑 =================
    def _apply_selected_jobs(self):
        selected_jobs = []
        for row in range(self.job_table.rowCount()):
            checkbox = self.job_table.cellWidget(row, 0)
            if checkbox and checkbox.isChecked():
                selected_jobs.append(self.current_jobs[row])

        if not selected_jobs:
            QMessageBox.warning(self, "警告", "请先选择要投递的岗位")
            return

        reply = QMessageBox.question(
            self, "确认投递",
            f"确认投递选中的 {len(selected_jobs)} 个岗位吗？",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self._write_log("info", f"开始执行批量投递序列 ({len(selected_jobs)} 个岗位)...")

            async def do_batch_apply():
                success_count = 0
                for job in selected_jobs:
                    try:
                        # ============ 🚀 JIT 批量延迟生成 ============
                        self.sig_log.emit("info", f"🧠 [批处理] 正在构思 {job.get('company')} 的话术...")
                        from llm.greeting import generate_greeting

                        job_desc = job.get('description', '')
                        if not job_desc:
                            job_desc = f"经验：{job.get('experience')}，学历：{job.get('education')}，福利：{job.get('welfare')}"

                        greeting = generate_greeting(
                            self.llm_client, job.get('title', ''), job.get('company', ''),
                            job_desc, self.resume.to_text(), job.get('hr_name')
                        )
                        job['greeting'] = greeting

                        # ============ 执行投递 ============
                        platform = job.get('platform', 'boss')
                        crawler = self.active_crawlers.get(platform)
                        if not crawler:
                            from crawler import get_crawler_for_platform
                            crawler = get_crawler_for_platform(platform)

                        success = await crawler.apply_job(job.get('id'), job['greeting'])
                        if success:
                            success_count += 1
                            self.db_manager.save_apply_record(
                                job.get('id'), job.get('title'), job.get('company'),
                                job.get('platform'), job.get('greeting')
                            )

                        # AI 生成的耗时已经起到了部分仿生延时作用，这里仅加上一点微小缓冲防风控
                        await asyncio.sleep(2.0)

                    except Exception as e:
                        self.sig_log.emit("error", f"投递出错：{job.get('title')} - {str(e)}")

                return success_count

            async def batch_apply_wrapper():
                try:
                    count = await do_batch_apply()
                    self.sig_batch_apply_done.emit(selected_jobs, count)
                except Exception as e:
                    self.sig_log.emit("error", f"批量投递异常: {e}")

            self.worker_thread = AsyncWorker(batch_apply_wrapper())
            self.worker_thread.start()

    def _handle_batch_apply_result(self, selected_jobs: list, count: int):
        self._refresh_apply_records()
        QMessageBox.information(self, "投递完成", f"成功投递 {count}/{len(selected_jobs)} 个岗位")
        self._write_log("info", f"批量投递完成：成功 {count}/{len(selected_jobs)}")

    def _refresh_apply_records(self):
        records = self.db_manager.get_apply_records(limit=100)
        self.apply_table.setRowCount(0)

        for record in records:
            row = self.apply_table.rowCount()
            self.apply_table.insertRow(row)

            self.apply_table.setItem(row, 0, QTableWidgetItem(record.get('apply_time', '')[:19]))
            self.apply_table.setItem(row, 1, QTableWidgetItem(record.get('job_title', '')))
            self.apply_table.setItem(row, 2, QTableWidgetItem(record.get('company_name', '')))
            self.apply_table.setItem(row, 3, QTableWidgetItem(record.get('platform', '')))
            self.apply_table.setItem(row, 4, QTableWidgetItem(record.get('status', 'applied')))
            self.apply_table.setItem(row, 5, QTableWidgetItem(record.get('hr_response', '')[:50] if record.get('hr_response') else '-'))

        self.total_applied_label.setText(f"已投递：{len(records)}")
        matched_count = sum(1 for r in records if r.get('status') == 'matched')
        self.matched_label.setText(f"匹配：{matched_count}")

#配置配置配置

    def _load_saved_config(self):
        """从外部 JSON 文件加载初始运行参数"""
        config_path = Path(__file__).parent.parent / "config" / "user_defaults.json"
        
        if not config_path.exists():
            # 如果文件被用户删除了，则不进行任何预填，保持整洁
            return

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # 1. 填入大模型API
            llm = data.get("llm", {})
            self.api_key_input.setText(llm.get("api_key", ""))
            self.model_name_input.setText(llm.get("model_name", "qwen-max"))
            self.provider_combo.setCurrentText(llm.get("provider", "通义千问 (DashScope)"))

            # 2. 填入简历信息
            res = data.get("resume", {})
            self.name_input.setText(res.get("name", ""))
            self.age_spin.setValue(res.get("age", 20))
            self.phone_input.setText(res.get("phone", ""))
            self.email_input.setText(res.get("email", ""))
            self.location_input.setText(res.get("location", ""))
            self.education_combo.setCurrentText(res.get("education", "本科"))
            self.school_input.setText(res.get("school", ""))
            self.major_input.setText(res.get("major", ""))
            self.graduation_year_spin.setValue(res.get("graduation_year", 2026))
            self.work_years_spin.setValue(res.get("work_years", 0))
            self.skills_input.setText(res.get("skills", ""))
            self.self_eval_input.setText(res.get("self_evaluation", ""))

            # 3. 填入职位搜索配置
            search = data.get("search", {})
            self.city_input.setText(search.get("cities", ""))
            self.keyword_input.setText(search.get("keywords", ""))

            # 4. 同步到程序内部结构（JIT 准备）
            self.resume.name = self.name_input.text().strip()
            self.resume.age = self.age_spin.value()
            self.resume.phone = self.phone_input.text().strip()
            self.resume.email = self.email_input.text().strip()
            self.resume.location = self.location_input.text().strip()
            self.resume.education_level = self.education_combo.currentText()
            self.resume.school = self.school_input.text().strip()
            self.resume.major = self.major_input.text().strip()
            self.resume.graduation_year = self.graduation_year_spin.value()
            self.resume.work_years = self.work_years_spin.value()
            self.resume.skills = [s.strip() for s in self.skills_input.toPlainText().replace(',', '\n').split('\n') if s.strip()]
            self.resume.self_evaluation = self.self_eval_input.toPlainText().strip()
            
            self._write_log("info", "✅ 已从 user_defaults.json 加载预设配置")

        except Exception as e:
            self._write_log("error", f"加载 user_defaults.json 失败: {e}")

    def closeEvent(self, event):
        for platform, crawler in self.active_crawlers.items():
            try:
                asyncio.get_event_loop().run_until_complete(crawler.close())
            except Exception:
                pass
                
        if self.hr_reply_worker and self.hr_reply_worker.isRunning():
            self.hr_reply_worker.stop()
            self.hr_reply_worker.wait(2000)

        reply = QMessageBox.question(
            self, "确认退出",
            "确定要退出智能求职助手吗？",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()