"""
爬虫基类
定义所有招聘平台爬虫的统一接口
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from playwright.async_api import async_playwright, Browser, Page
import asyncio


class BaseCrawler(ABC):
    """爬虫基类"""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.is_logged_in = False

    @abstractmethod
    async def login(self, login_type: str = "qrcode") -> bool:
        """
        登录

        Args:
            login_type: 登录方式 ("qrcode" 或 "cookie")

        Returns:
            是否登录成功
        """
        pass

    @abstractmethod
    async def search_jobs(self, keywords: str, city: str, page_num: int = 1) -> List[Dict[str, Any]]:
        """
        搜索岗位

        Args:
            keywords: 搜索关键词
            city: 城市
            page_num: 页码

        Returns:
            岗位列表
        """
        pass

    @abstractmethod
    async def get_job_detail(self, job_id: str) -> Dict[str, Any]:
        """
        获取岗位详情

        Args:
            job_id: 岗位 ID

        Returns:
            岗位详细信息
        """
        pass

    async def init_browser(self, headless: bool = False) -> None:
        """初始化浏览器"""
        playwright = await async_playwright().start()

        # 反检测配置
        browser_args = [
            '--disable-blink-features=AutomationControlled',
            '--disable-dev-shm-usage',
            '--no-sandbox',
            '--disable-setuid-sandbox',
            '--disable-web-security',
            '--disable-features=IsolateOrigins,site-per-process',
            '--disable-extensions',
            '--disable-gpu',
        ]

        if headless:
            browser_args.append('--headless=new')

        self.browser = await playwright.chromium.launch(
            args=browser_args,
            headless=headless
        )

        # 创建上下文
        context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            locale='zh-CN',
            timezone_id='Asia/Shanghai'
        )

        # 注入反检测脚本
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            Object.defineProperty(navigator, 'languages', {
                get: () => ['zh-CN', 'zh']
            });
        """)

        self.page = await context.new_page()

    async def close(self) -> None:
        """关闭浏览器"""
        if self.browser:
            await self.browser.close()
            self.browser = None
            self.page = None

    async def human_like_scroll(self, times: int = 5, delay: float = 1.0) -> None:
        """模拟人类滚动行为"""
        import random

        for i in range(times):
            # 随机滚动距离
            scroll_height = random.randint(300, 800)
            await self.page.evaluate(f"window.scrollBy(0, {scroll_height})")

            # 随机延迟
            await asyncio.sleep(delay + random.uniform(-0.3, 0.3))

    async def human_like_click(self, selector: str) -> None:
        """模拟人类点击行为"""
        import random

        element = await self.page.query_selector(selector)
        if element:
            box = await element.bounding_box()
            if box:
                # 在元素范围内随机位置点击
                x = box['x'] + random.uniform(5, box['width'] - 5)
                y = box['y'] + random.uniform(5, box['height'] - 5)
                await self.page.mouse.click(x, y)
                await asyncio.sleep(random.uniform(0.3, 0.7))

    def normalize_job_data(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """标准化岗位数据"""
        import uuid
        from datetime import datetime

        # 提取薪资
        salary_text = raw_data.get('salary', '')
        min_salary = None
        max_salary = None

        import re
        salary_match = re.search(r'(\d+)K-(\d+)K', salary_text)
        if salary_match:
            min_salary = int(salary_match.group(1)) * 1000
            max_salary = int(salary_match.group(2)) * 1000
        else:
            salary_match = re.search(r'(\d+)-(\d+)', salary_text)
            if salary_match:
                min_salary = int(salary_match.group(1))
                max_salary = int(salary_match.group(2))

        return {
            'id': raw_data.get('id', str(uuid.uuid4())),
            'platform': raw_data.get('platform', 'unknown'),
            'title': raw_data.get('title', ''),
            'company': raw_data.get('company', ''),
            'city': raw_data.get('city', ''),
            'district': raw_data.get('district'),
            'salary': salary_text,
            'min_salary': min_salary,
            'max_salary': max_salary,
            'experience': raw_data.get('experience', ''),
            'education': raw_data.get('education', ''),
            'description': raw_data.get('description', ''),
            'requirements': raw_data.get('requirements', ''),
            'hr_name': raw_data.get('hr_name'),
            'hr_title': raw_data.get('hr_title'),
            'company_size': raw_data.get('company_size'),
            'industry': raw_data.get('industry'),
            'welfare': raw_data.get('welfare'),
            'url': raw_data.get('url', ''),
            'status': 'new',
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }
