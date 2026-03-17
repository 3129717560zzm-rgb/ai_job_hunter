"""
系统配置模块
提供用户可配置的所有参数
"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class LLMConfig:
    """大模型配置"""
    api_key: str = ""
    model_name: str = "qwen-plus"
    base_url: Optional[str] = None
    temperature: float = 0.7
    max_tokens: int = 2000


@dataclass
class JobSearchConfig:
    """求职搜索配置"""
    cities: List[str] = field(default_factory=lambda: ["北京", "上海", "广州", "深圳"])
    job_keywords: List[str] = field(default_factory=lambda: ["Python", "软件开发"])
    min_salary: Optional[int] = None
    max_salary: Optional[int] = None
    experience_levels: List[str] = field(default_factory=lambda: ["不限", "1-3 年", "3-5 年"])
    industries: List[str] = field(default_factory=list)
    company_sizes: List[str] = field(default_factory=list)


@dataclass
class MatchConfig:
    """匹配配置"""
    min_match_score: float = 60.0  # 最低匹配分数 (0-100)
    auto_apply_threshold: float = 80.0  # 自动投递阈值 (0-100)，0 表示不自动投递


@dataclass
class CrawlerConfig:
    """爬虫配置"""
    scroll_times: int = 5  # 滚动加载次数
    scroll_delay: float = 1.0  # 滚动间隔 (秒)
    page_load_timeout: int = 30  # 页面加载超时时间 (秒)
    anti_detection: bool = True  # 启用反检测


@dataclass
class ApplyConfig:
    """投递配置"""
    auto_apply: bool = False  # 是否自动投递
    apply_interval: float = 3.0  # 投递间隔 (秒)，防止被封
    confirm_mode: bool = True  # 批量确认模式


@dataclass
class UserConfig:
    """用户完整配置"""
    llm: LLMConfig = field(default_factory=LLMConfig)
    job_search: JobSearchConfig = field(default_factory=JobSearchConfig)
    match: MatchConfig = field(default_factory=MatchConfig)
    crawler: CrawlerConfig = field(default_factory=CrawlerConfig)
    apply: ApplyConfig = field(default_factory=ApplyConfig)

    # 运行时状态
    selected_platforms: List[str] = field(default_factory=lambda: ["boss"])
    is_running: bool = False
