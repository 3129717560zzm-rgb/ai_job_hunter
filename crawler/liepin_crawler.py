"""
猎聘网爬虫
实现猎聘网的岗位抓取和自动沟通功能
"""
import asyncio
import random
import re
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime

# 动态添加项目根目录到路径
_current_dir = Path(__file__).parent
_parent_dir = _current_dir.parent
if str(_parent_dir) not in sys.path:
    sys.path.insert(0, str(_parent_dir))

from playwright.async_api import async_playwright, Browser, Page, TimeoutError as PlaywrightTimeout
from crawler.base_crawler import BaseCrawler
from utils.logger import get_logger


logger = get_logger()


class LiepinCrawler(BaseCrawler):
    """猎聘网爬虫"""

    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.base_url = "https://www.liepin.com"
        self.api_base = "https://www.liepin.com"

    async def login(self, login_type: str = "qrcode") -> bool:
        """
        登录猎聘网

        Args:
            login_type: 登录方式 ("qrcode" 扫码登录 或 "cookie" Cookie 登录)

        Returns:
            是否登录成功
        """
        await self.init_browser(headless=False)

        try:
            # 访问猎聘网
            await self.page.goto(self.base_url, wait_until='domcontentloaded')
            await asyncio.sleep(3)

            # 检查是否已登录
            if await self._check_login_status():
                logger.info("猎聘网已登录")
                self.is_logged_in = True
                return True

            # 点击登录按钮
            login_btn = await self.page.query_selector('.login-btn')
            if login_btn:
                await self.human_like_click('.login-btn')
                await asyncio.sleep(2)

            # 扫码登录
            if login_type == "qrcode":
                logger.info("请扫描屏幕上的二维码登录猎聘网...")

                try:
                    # 等待登录成功（最多 120 秒）
                    await self.page.wait_for_function(
                        '''() => {
                            const userInfo = document.querySelector('.user-info-name');
                            return userInfo !== null && userInfo.textContent.trim() !== '';
                        }''',
                        timeout=120000
                    )
                    logger.info("猎聘网登录成功！")
                    self.is_logged_in = True
                    return True
                except PlaywrightTimeout:
                    logger.error("扫码登录超时")
                    return False

            elif login_type == "cookie":
                cookie = self.config.get('liepin_cookie')
                if cookie:
                    await self._load_cookie(cookie)
                    if await self._check_login_status():
                        self.is_logged_in = True
                        return True

            return False

        except Exception as e:
            logger.error(f"猎聘网登录失败：{str(e)}")
            return False

    async def _check_login_status(self) -> bool:
        """检查登录状态"""
        try:
            # 检查是否有用户名称元素
            user_elem = await self.page.query_selector('.user-info-name')
            if user_elem:
                text = await user_elem.inner_text()
                return text.strip() != ''

            # 检查是否有用户头像
            avatar_elem = await self.page.query_selector('.user-avatar')
            if avatar_elem:
                return True

            return False
        except Exception:
            return False

    async def _load_cookie(self, cookie: str) -> None:
        """加载 Cookie"""
        if isinstance(cookie, str):
            cookies = []
            for item in cookie.split(';'):
                item = item.strip()
                if '=' in item:
                    key, value = item.split('=', 1)
                    cookies.append({
                        'name': key.strip(),
                        'value': value.strip(),
                        'domain': '.liepin.com',
                        'path': '/'
                    })
            await self.page.context.add_cookies(cookies)
        elif isinstance(cookie, list):
            await self.page.context.add_cookies(cookie)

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
        if not self.is_logged_in:
            logger.error("猎聘网未登录")
            return []

        jobs = []

        try:
            # 构建搜索 URL
            city_code = await self._get_city_code(city)
            search_url = f"{self.api_base}/job/?dq={city_code}&pubTime=&pageSize=40&searchType=all&industryType=&jobKind=&prc=&salary=&compSize=&compStage=&keyword={keywords}&page={page_num - 1}"

            logger.info(f"搜索猎聘网：{keywords} - {city}")
            await self.page.goto(search_url, wait_until='domcontentloaded')
            await asyncio.sleep(3)

            # 滚动加载更多
            scroll_times = self.config.get('scroll_times', 3)
            scroll_delay = self.config.get('scroll_delay', 1.0)
            await self.human_like_scroll(times=scroll_times, delay=scroll_delay)

            # 解析岗位列表
            jobs = await self._parse_job_list()

            logger.info(f"猎聘网搜索到 {len(jobs)} 个岗位")

        except Exception as e:
            logger.error(f"猎聘网搜索失败：{str(e)}")

        return jobs

    async def _get_city_code(self, city: str) -> str:
        """获取城市代码"""
        city_codes = {
            '北京': '010000',
            '上海': '020000',
            '广州': '050020',
            '深圳': '050090',
            '杭州': '060020',
            '成都': '080020',
            '武汉': '070020',
            '南京': '060040',
            '西安': '080040',
            '重庆': '030000',
        }
        return city_codes.get(city, '010000')  # 默认北京

    async def _parse_job_list(self) -> List[Dict[str, Any]]:
        """解析岗位列表"""
        jobs = []

        try:
            # 查找岗位列表项
            job_cards = await self.page.query_selector_all('.job-card')

            for card in job_cards:
                try:
                    job_data = await self._parse_job_card(card)
                    if job_data:
                        jobs.append(job_data)
                except Exception as e:
                    logger.warning(f"解析单个岗位失败：{str(e)}")
                    continue

        except Exception as e:
            logger.error(f"解析岗位列表失败：{str(e)}")

        return jobs

    async def _parse_job_card(self, card) -> Optional[Dict[str, Any]]:
        """解析单个岗位卡片"""
        import uuid

        try:
            # 岗位标题
            title_elem = await card.query_selector('.job-title a')
            title = await title_elem.inner_text() if title_elem else ''
            href = await title_elem.get_attribute('href') if title_elem else ''

            # 薪资
            salary_elem = await card.query_selector('.salary')
            salary = await salary_elem.inner_text() if salary_elem else ''

            # 公司名
            company_elem = await card.query_selector('.company-name')
            company = await company_elem.inner_text() if company_elem else ''

            # 城市
            location_elem = await card.query_selector('.location')
            city = await location_elem.inner_text() if location_elem else ''

            # 经验要求
            experience_elem = await card.query_selector('.experience')
            experience = await experience_elem.inner_text() if experience_elem else ''

            # 学历要求
            education_elem = await card.query_selector('.edu-level')
            education = await education_elem.inner_text() if education_elem else ''

            # 生成岗位 ID
            job_id = href.split('?')[0].split('/')[-1].replace('.shtml', '') if href else str(uuid.uuid4())

            return {
                'id': job_id,
                'platform': 'liepin',
                'title': title.strip() if title else '',
                'company': company.strip() if company else '',
                'city': city.strip() if city else '',
                'salary': salary.strip() if salary else '',
                'experience': experience.strip() if experience else '',
                'education': education.strip() if education else '',
                'hr_name': '',
                'url': href if href and href.startswith('http') else f"https:{href}",
                'description': '',
                'requirements': '',
            }

        except Exception as e:
            logger.warning(f"解析岗位卡片异常：{str(e)}")
            return None

    async def get_job_detail(self, job_id: str) -> Dict[str, Any]:
        """
        获取岗位详情

        Args:
            job_id: 岗位 ID

        Returns:
            岗位详细信息
        """
        if not self.is_logged_in:
            return {}

        try:
            # 访问岗位详情页
            detail_url = f"https://www.liepin.com/job/{job_id}.shtml"
            await self.page.goto(detail_url, wait_until='domcontentloaded')
            await asyncio.sleep(2)

            # 解析详情
            detail_data = await self._parse_job_detail()
            detail_data['id'] = job_id

            return detail_data

        except Exception as e:
            logger.error(f"获取岗位详情失败：{str(e)}")
            return {}

    async def _parse_job_detail(self) -> Dict[str, Any]:
        """解析岗位详情"""
        try:
            # 岗位描述
            desc_elem = await self.page.query_selector('.content')
            description = await desc_elem.inner_text() if desc_elem else ''

            # 任职要求
            requirements = ''
            req_elem = await self.page.query_selector('.requirements')
            if req_elem:
                requirements = await req_elem.inner_text()

            # 公司信息
            company_size = ''
            company_size_elem = await self.page.query_selector('.company-scale')
            if company_size_elem:
                company_size = await company_size_elem.inner_text()

            # 福利
            welfare_elems = await self.page.query_selector_all('.welfare-item')
            welfare = ', '.join([await elem.inner_text() for elem in welfare_elems]) if welfare_elems else ''

            return {
                'description': description.strip() if description else '',
                'requirements': requirements.strip() if requirements else '',
                'company_size': company_size.strip() if company_size else '',
                'welfare': welfare.strip() if welfare else '',
            }

        except Exception as e:
            logger.error(f"解析岗位详情失败：{str(e)}")
            return {}

    async def send_greeting(self, job_id: str, greeting: str) -> bool:
        """
        发送打招呼消息

        Args:
            job_id: 岗位 ID
            greeting: 问候语

        Returns:
            是否发送成功
        """
        if not self.is_logged_in:
            logger.error("未登录")
            return False

        try:
            # 访问岗位详情页
            detail_url = f"https://www.liepin.com/job/{job_id}.shtml"
            await self.page.goto(detail_url, wait_until='domcontentloaded')
            await asyncio.sleep(2)

            # 点击"立即沟通"按钮
            chat_btn = await self.page.query_selector('.btn-im')
            if chat_btn:
                await self.human_like_click('.btn-im')
                await asyncio.sleep(2)

                # 等待聊天窗口打开
                try:
                    await self.page.wait_for_selector('.chat-input', timeout=5000)

                    # 输入问候语
                    await self.page.fill('.chat-input', greeting)
                    await asyncio.sleep(random.uniform(0.5, 1.0))

                    # 点击发送
                    send_btn = await self.page.query_selector('.btn-send')
                    if send_btn:
                        await self.human_like_click('.btn-send')
                        await asyncio.sleep(random.uniform(1.0, 2.0))

                        logger.info(f"发送问候语成功：{job_id}")
                        return True

                except PlaywrightTimeout:
                    logger.error("等待聊天窗口超时")
                    return False

            # 如果没有 IM 按钮，尝试投递简历
            resume_btn = await self.page.query_selector('.btn-apply')
            if resume_btn:
                await self.human_like_click('.btn-apply')
                await asyncio.sleep(2)
                logger.info(f"投递简历/消息成功：{job_id}")
                return True

            return False

        except Exception as e:
            logger.error(f"发送问候语失败：{str(e)}")
            return False

    async def apply_job(self, job_id: str, greeting: str, delay: float = 3.0) -> bool:
        """
        投递岗位（发送问候语或简历）

        Args:
            job_id: 岗位 ID
            greeting: 问候语
            delay: 发送前延迟（秒）

        Returns:
            是否投递成功
        """
        await asyncio.sleep(delay + random.uniform(-1, 1))
        return await self.send_greeting(job_id, greeting)

    async def close(self):
        """关闭浏览器"""
        await super().close()
        logger.info("猎聘网爬虫已关闭")


async def crawl_liepin_jobs(
    keywords: List[str],
    cities: List[str],
    cookie: str = None,
    scroll_times: int = 3,
    need_login: bool = True
) -> List[Dict[str, Any]]:
    """
    快捷函数：抓取猎聘网岗位

    Args:
        keywords: 关键词列表
        cities: 城市列表
        cookie: 可选的 Cookie
        scroll_times: 滚动次数
        need_login: 是否需要登录

    Returns:
        岗位列表
    """
    config = {
        'scroll_times': scroll_times,
        'scroll_delay': 1.0,
        'liepin_cookie': cookie
    }

    crawler = LiepinCrawler(config)
    all_jobs = []

    try:
        if need_login:
            if cookie:
                success = await crawler.login(login_type='cookie')
                if not success:
                    success = await crawler.login(login_type='qrcode')
            else:
                success = await crawler.login(login_type='qrcode')

            if not success:
                logger.error("猎聘网登录失败")
                return []

        # 搜索岗位
        for keyword in keywords:
            for city in cities:
                jobs = await crawler.search_jobs(keyword, city)
                all_jobs.extend(jobs)
                await asyncio.sleep(random.uniform(2, 4))

        return all_jobs

    finally:
        await crawler.close()
