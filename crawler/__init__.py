"""
Crawler 模块
招聘网站爬虫集合
"""
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional

# 动态添加项目根目录到路径，解决导入问题
_current_dir = Path(__file__).parent
_parent_dir = _current_dir.parent
if str(_parent_dir) not in sys.path:
    sys.path.insert(0, str(_parent_dir))

# 直接导入爬虫类（使用绝对路径）
from crawler.base_crawler import BaseCrawler
from crawler.boss_crawler import BossCrawler, crawl_boss_jobs
from crawler.zhilian_crawler import ZhilianCrawler, crawl_zhilian_jobs
from crawler.wuyou_crawler import WuyouCrawler, crawl_wuyou_jobs
from crawler.liepin_crawler import LiepinCrawler, crawl_liepin_jobs
from crawler.lagou_crawler import LagouCrawler, crawl_lagou_jobs


# 平台映射
PLATFORM_MAP: Dict[str, type] = {
    'boss': BossCrawler,
    'zhilian': ZhilianCrawler,
    '51job': WuyouCrawler,
    'liepin': LiepinCrawler,
    'lagou': LagouCrawler,
}

# 快捷函数映射
CRAWL_FUNCTIONS: Dict[str, callable] = {
    'boss': crawl_boss_jobs,
    'zhilian': crawl_zhilian_jobs,
    '51job': crawl_wuyou_jobs,
    'liepin': crawl_liepin_jobs,
    'lagou': crawl_lagou_jobs,
}


def get_crawler_for_platform(platform: str, config: Dict[str, Any] = None) -> BaseCrawler:
    """
    根据平台获取爬虫实例

    Args:
        platform: 平台标识 (boss, zhilian, 51job, liepin, lagou)
        config: 爬虫配置

    Returns:
        爬虫实例
    """
    crawler_class = PLATFORM_MAP.get(platform)
    if not crawler_class:
        raise ValueError(f"不支持的平台：{platform}")
    return crawler_class(config or {})


async def crawl_all_platforms(
    keywords: List[str],
    cities: List[str],
    platforms: List[str] = None,
    config: Dict[str, Any] = None
) -> List[Dict[str, Any]]:
    """
    从多个平台抓取岗位

    Args:
        keywords: 关键词列表
        cities: 城市列表
        platforms: 平台列表，默认为所有平台
        config: 配置信息

    Returns:
        岗位列表
    """
    if platforms is None:
        platforms = list(PLATFORM_MAP.keys())

    all_jobs = []
    config = config or {}

    for platform in platforms:
        try:
            crawl_func = CRAWL_FUNCTIONS.get(platform)
            if crawl_func:
                jobs = await crawl_func(keywords, cities, config=config)
                all_jobs.extend(jobs)
        except Exception as e:
            print(f"抓取平台 {platform} 失败：{e}")

    return all_jobs


__all__ = [
    'BaseCrawler',
    'BossCrawler',
    'ZhilianCrawler',
    'WuyouCrawler',
    'LiepinCrawler',
    'LagouCrawler',
    'crawl_boss_jobs',
    'crawl_zhilian_jobs',
    'crawl_wuyou_jobs',
    'crawl_liepin_jobs',
    'crawl_lagou_jobs',
    'get_crawler_for_platform',
    'crawl_all_platforms',
    'PLATFORM_MAP',
]
