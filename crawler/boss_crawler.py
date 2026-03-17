"""
Boss 直聘爬虫
包含：城市自动转换、历史岗位去重过滤、仿生学滚动阅读防封、自动投递
"""
from DrissionPage.common import Keys
import asyncio
import random
import sys
import time
from pathlib import Path
from typing import List, Dict, Any, Optional

_current_dir = Path(__file__).parent
_parent_dir = _current_dir.parent
if str(_parent_dir) not in sys.path:
    sys.path.insert(0, str(_parent_dir))

from DrissionPage import ChromiumPage, ChromiumOptions
from crawler.base_crawler import BaseCrawler
from utils.logger import get_logger

logger = get_logger()

class BossCrawler(BaseCrawler):
    def __init__(self, config: Dict[str, Any] = None):
        super().__init__(config)
        self.base_url = "https://www.zhipin.com"
        self.api_base = "https://www.zhipin.com"
        self.dp_page: Optional[ChromiumPage] = None

    async def init_browser(self, headless: bool = False) -> None:
        logger.info(" 启动 DrissionPage 浏览器...")
        def _init():
            co = ChromiumOptions()
            co.set_local_port(9222)
            if headless:
                co.headless()
            co.set_argument('--no-sandbox')
            co.set_argument('--disable-gpu')
            co.set_user_agent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
            return ChromiumPage(co)
        self.dp_page = await asyncio.to_thread(_init)
        logger.info("✅ 浏览器接管成功！")

    async def close(self) -> None:
        if self.dp_page:
            await asyncio.to_thread(self.dp_page.quit)
            self.dp_page = None

    async def login(self, login_type: str = "qrcode") -> bool:
        if not self.dp_page:
            await self.init_browser(headless=False)
        try:
            logger.info("🌐 正在访问 Boss 直聘首页...")
            await asyncio.to_thread(self.dp_page.get, self.base_url)
            is_login = await asyncio.to_thread(self._check_login_status)
            if is_login:
                logger.info("🎉 检测到 Boss 直聘已登录！")
                self.is_logged_in = True
                return True
            logger.info("🛑 请在弹出的浏览器中手动扫码登录，你有 60 秒...")
            start_time = time.time()
            while time.time() - start_time < 60:
                is_login = await asyncio.to_thread(self._check_login_status)
                if is_login:
                    logger.info("🎉 登录成功！")
                    self.is_logged_in = True
                    return True
                await asyncio.sleep(2)
            logger.error("❌ 登录超时！")
            return False
        except Exception as e:
            logger.error(f"登录异常: {e}")
            return False

    def _check_login_status(self) -> bool:
        try:
            if self.dp_page.ele('.nav-user-name', timeout=2) or self.dp_page.ele('.nav-figure', timeout=1):
                return True
            return False
        except:
            return False

    
    async def search_jobs(self, keywords: str, city: str, page_num: int = 1, exclude_ids: set = None, target_count: int = 50) -> List[Dict[str, Any]]:
        """搜索岗位：加入去重机制与仿生学浏览机制"""
        if not self.is_logged_in:
            logger.error("未登录，无法搜索")
            return []

        city_codes = {
            '北京': '101010100', '上海': '101020100', '广州': '101280100', '深圳': '101280600',
            '杭州': '101210100', '成都': '101270100', '长沙': '101250100', '武汉': '101200100',
            '西安': '101110100', '重庆': '101040100', '郑州': '101180100', '南京': '101190100',
            '湖南': '101250100', '广东': '101280100', '浙江': '101210100'
        }
        
        # 采用方案二：动态语义复合检索
        if city in city_codes:
            city_code = city_codes[city]
            search_query = keywords
        else:
            city_code = '100010000'  # 100010000 为全国代码
            search_query = f"{city} {keywords}"  # 未知城市则自动拼接为 "达州 保安"
            
        search_url = f"{self.base_url}/web/geek/job?query={search_query}&city={city_code}&page={page_num}"
        logger.info(f"🔍 准备跨域搜索: [{search_query}] (城市代码通道: {city_code})")

        exclude_set = exclude_ids if exclude_ids else set()

        def _scrape():
            jobs_result = []
            self.dp_page.listen.start('joblist.json')
            self.dp_page.get(search_url)

            while len(jobs_result) < target_count:
                try:
                    packet = self.dp_page.listen.wait(timeout=10)
                    if not packet:
                        logger.warning("⚠️ 等待数据包超时，可能已经到底或遇到验证码。")
                        break

                    data = packet.response.body
                    if data and 'zpData' in data and 'jobList' in data['zpData']:
                        job_list = data['zpData']['jobList']

                        # 如果返回的列表为空，说明真的到底了没有更多岗位了
                        if not job_list:
                            logger.info("🛑 已经没有更多岗位数据了。")
                            break

                        for job in job_list:
                            if len(jobs_result) >= target_count:
                                break

                            # ============ 去重过滤 ============
                            job_id = job.get('encryptJobId', '')
                            if not job_id or job_id in exclude_set:
                                logger.info(f"♻️ 跳过历史旧岗位: {job.get('jobName')} - {job.get('brandName')}")
                                continue
                            # =================================

                            raw_data = {
                                'id': job_id,
                                'platform': 'boss',
                                'title': job.get('jobName', ''),
                                'company': job.get('brandName', ''),
                                'city': job.get('cityName', ''),
                                'district': job.get('areaDistrict', ''),
                                'salary': job.get('salaryDesc', ''),
                                'experience': job.get('jobExperience', ''),
                                'education': job.get('jobDegree', ''),
                                'hr_name': job.get('bossName', ''),
                                'hr_title': job.get('bossTitle', ''),
                                'welfare': ','.join(job.get('welfareList', [])),
                                'url': f"{self.base_url}/job_detail/{job_id}.html"
                            }
                            normalized = self.normalize_job_data(raw_data)
                            jobs_result.append(normalized)

                    logger.info(f"✅ 成功提取新岗位，当前累计: {len(jobs_result)}/{target_count}")

                    if len(jobs_result) >= target_count:
                        break

                    # ============ 快速翻页向下滚动 ============
                    logger.info("👀 快速向下滚动...")
                    self.dp_page.scroll.down(500)
                    time.sleep(random.uniform(1.5, 2.5))

                    # 确保滚到底部，触发下一次数据包请求（如果是瀑布流的话）
                    self.dp_page.scroll.to_bottom()
                    time.sleep(random.uniform(0.5, 1.5))

    
                except Exception as e:
                    logger.error(f"抓取异常: {e}")
                    break

            self.dp_page.listen.stop()
            return jobs_result

        return await asyncio.to_thread(_scrape)

    async def get_job_detail(self, job_id: str) -> Dict[str, Any]:
        return {}

    async def human_like_scroll(self, times: int = 5, delay: float = 1.0) -> None:
        pass

    async def human_like_click(self, selector: str) -> None:
        pass

    async def apply_job(self, job_id: str, greeting: str, delay: float = 3.0) -> bool:
        """投递岗位并发送打招呼语 (仿生学加强版)"""
        if not self.dp_page:
            return False

        def _do_apply():
            try:
                
                detail_url = f"{self.base_url}/job_detail/{job_id}.html"
                logger.info(f"👉 前往详情页: {detail_url}")
                self.dp_page.get(detail_url)

                

                # ============ 模拟阅读 JD (简化版) ============
                logger.info("👀 快速扫视岗位详情...")
                self.dp_page.scroll.down(300)
                time.sleep(random.uniform(1.5, 2.5))
                self.dp_page.scroll.to_top()
                # ======================================

                chat_btn = self.dp_page.ele('text:立即沟通', timeout=5)
                if not chat_btn:
                    chat_btn = self.dp_page.ele('text:继续沟通', timeout=2)

                if not chat_btn:
                    logger.warning(f"⚠️ 找不到沟通按钮 (可能已下线或不支持在线沟通)")
                    return False

                chat_btn.click(by_js=True)

                logger.info("💭 正在思考如何打招呼...")
                # time.sleep(random.uniform(3.0, 5.0))

                chat_input = self.dp_page.ele('x://div[@class="chat-input"]', timeout=15)
                if chat_input:
                    chat_input.click()
                    time.sleep(0.5)
                    # greeting = "你好"
                    # 2. 纯净输入文字
                    chat_input.input(greeting)
                    time.sleep(1.0)  # 稍微停顿，让 Boss 直聘的 Vue 框架监听到文字已输入完毕

                    # 3. 【终极必杀】直接模拟敲击物理键盘的 Enter 键
                    chat_input.input(Keys.ENTER)

                    logger.info(f"✅ 成功用物理回车键发送打招呼信息！")
                    return True

                logger.error("❌ 打开了沟通框，但没找到输入框")
                return False

            except Exception as e:
                logger.error(f"❌ 投递异常: {e}")
                return False

        return await asyncio.to_thread(_do_apply)

async def crawl_boss_jobs(
    keywords: List[str], cities: List[str], cookie: str = None, scroll_times: int = 3, need_login: bool = True
) -> List[Dict[str, Any]]:
    config = {'scroll_times': scroll_times, 'scroll_delay': 1.0, 'boss_cookie': cookie}
    crawler = BossCrawler(config)
    all_jobs = []
    try:
        if need_login:
            success = await crawler.login()
            if not success: return []
        for keyword in keywords:
            for city in cities:
                jobs = await crawler.search_jobs(keyword, city, page_num=1)
                all_jobs.extend(jobs)
                await asyncio.sleep(random.uniform(2.0, 4.0))
        return all_jobs
    finally:
        await crawler.close()

if __name__ == "__main__":
    async def test():
        pass
    asyncio.run(test())