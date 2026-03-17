import time
import os
import sys
from PyQt5.QtCore import QThread, pyqtSignal

# 从 drissionpage 和我们的项目模块中导入
from DrissionPage import ChromiumPage
from llm.llm_client import LLMClient

class HRReplyWorker(QThread):
    """
    独立于主投递流程之外的自动回复后台线程。
    可以被 GUI 的“开启 HR 自动回复”按钮随时启动或停止，完全无感挂机。
    """
    
    # 定义跟 GUI 交互的信号
    log_signal = pyqtSignal(str, str)  # (level, message)
    status_signal = pyqtSignal(str)    # StatusBar 提示
    finished_signal = pyqtSignal()
    
    def __init__(self, llm_client: LLMClient, resume_text: str):
        super().__init__()
        self.llm_client = llm_client
        self.resume_text = resume_text
        self.is_running = True
        
        # 加载外置大脑 Skill
        self.system_prompt = self._load_skill()
        
    def _load_skill(self) -> str:
        """读取 skills/hr_reply_skill.md 作为 System Prompt，自动跳过 YAML frontmatter"""
        try:
            skill_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 
                "skills", 
                "hr_reply_skill.md"
            )
            with open(skill_path, 'r', encoding='utf-8') as f:
                content = f.read()
            # 剥离 YAML frontmatter（--- ... --- 块），只保留正文指令
            if content.startswith('---'):
                end = content.find('---', 3)
                if end != -1:
                    content = content[end + 3:].strip()
            return content
        except Exception as e:
            self.log_signal.emit("warning", f"无法加载 hr_reply_skill.md，使用内置默认设定: {e}")
            return "你是一个正在求职的高情商候选人。请用极其简短、自然、礼貌的语言回复HR。"

    def stop(self):
        """提供给 GUI 安全停止的接口"""
        self.is_running = False
        self.log_signal.emit("info", "接收到停止信号，等待当前循环结束后退出...")

    def run(self):
        self.log_signal.emit("info", "🚀 后台 HR 自动回复巡逻线程已启动！")
        self.status_signal.emit("正在打开 Boss 聊天页...")
        
        try:
            self.page = ChromiumPage()
            chat_url = "https://www.zhipin.com/web/geek/chat"
            
            if self.page.url != chat_url:
                self.page.get(chat_url)
                
            self.log_signal.emit("info", "等待 5 秒确认页面加载...")
            time.sleep(5)
            
            self.status_signal.emit("自动巡逻中...")
            
            while self.is_running:
                try:
                    self._check_and_reply()
                except Exception as e:
                    self.log_signal.emit("warning", f"巡逻时发生异常: {e}")
                    time.sleep(5)
                    
                # 每次完整巡逻列表后休息 3 秒
                for _ in range(3):
                    if not self.is_running:
                        break
                    time.sleep(1)
                    
        except Exception as e:
             self.log_signal.emit("error", f"自动回复驱动崩溃: {e}")
             
        self.log_signal.emit("info", "👋 自动回复巡逻已停止。")
        self.status_signal.emit("就绪")
        self.finished_signal.emit()

    def _check_and_reply(self):
        contacts = self.page.eles('.friend-content')
        if not contacts:
            return

        replied_count = 0
        has_replied_in_this_round = False
        
        for contact in contacts:
            if not self.is_running:
                break
                
            if replied_count >= 10:
                self.log_signal.emit("warning", "✋ 已达到单轮回复上限（10个），主动熔断休眠...")
                break

            # 寻找红点
            badge = contact.ele('.notice-badge', timeout=0.1)
            
            if badge:
                name_ele = contact.ele('.name-text', timeout=0.1)
                name = name_ele.text if name_ele else "未知HR"
                    
                self.log_signal.emit("info", f"🔴 发现来自 {name} 的新消息！正在自动处理...")
                
                try:
                    contact.click()
                except Exception:
                    contact.click(by_js=True)
                
                time.sleep(2)  # 等待右侧聊天框加载
                
                # 判断输入框是否存在
                if self.page.ele('#chat-input', timeout=2):
                    # 尝试提取上下文内容
                    context = self._extract_chat_context()
                    self.log_signal.emit("debug", f"📝 提取到 {name} 的消息内容: {context}")
                    
                    prompt = self._build_prompt(context)

                    try:
                        self.log_signal.emit("info", f"🤖 正在请求大模型分析 {name} 的意图...")
                        # 合并 System Prompt 和 User Prompt
                        messages = [
                            {"role": "system", "content": self.system_prompt},
                            {"role": "user", "content": prompt}
                        ]
                        reply_text = self.llm_client.chat(messages)
                        self.log_signal.emit("info", f"💡 决定回复 {name} -> {reply_text}")
                    except Exception as e:
                        self.log_signal.emit("warning", f"大模型生成报错：{e}，走默认回答")
                        reply_text = "您好~ 收到了您的消息，可以详细沟通一下吗？"
                    
                    # 执行打字和发送
                    self._send_message(name, reply_text)
                    replied_count += 1
                    has_replied_in_this_round = True
                    
                    time.sleep(1.0)
                else:
                    self.log_signal.emit("warning", f"⚠️ 点击 {name} 后未发现输入框，跳过...")
                
        if has_replied_in_this_round and self.is_running:
            self.log_signal.emit("info", "✅ 本轮回复完毕，防封控强制暂停 60 秒...")
            self.status_signal.emit("防封控冷冻中... (60s)")
            
            for _ in range(60):
                if not self.is_running:
                    break
                time.sleep(1)
                
            self.status_signal.emit("自动巡逻中...")

    def _build_prompt(self, context: str) -> str:
        """构建给 LLM 的具体 User Prompt"""
        if not context:
             return (
                 f"这是我目前的简历摘要：\n{self.resume_text}\n\n"
                 "HR刚刚给我发了新消息，但我没法获取内容。请替我简单回复一条高情商的、表明求职意愿的万能问候语。"
             )
             
        return (
            f"这是我的基本情况/简历摘要：\n{self.resume_text}\n\n"
            f"以下是 HR 最新发给我的消息（或包含上下文）：\n{context}\n\n"
            "请直接输出回复给HR的话术，不要有多余的客套或者解释格式。"
        )
            
    def _extract_chat_context(self):
        """精准提取己方最后一句已读之后，HR 发出的最新消息"""
        try:
            messages = self.page.eles('x://ul[@class="im-list"]/li', timeout=2)
            if not messages:
                return ""
            
            hr_messages = []
            
            # 倒序遍历
            for msg in reversed(messages):
                msg_class = msg.attr('class') or ""
                
                if "item-myself" in msg_class:
                    status_ele = msg.ele('.message-status status-read', timeout=0) 
                    if not status_ele:
                        status_ele = msg.ele('.status-read', timeout=0)

                    if status_ele and "已读" in status_ele.text:
                        break
                else:
                    text_ele = msg.ele('.text', timeout=0)
                    if text_ele:
                        text = text_ele.text.strip()
                        if text:
                            hr_messages.insert(0, text)
            
            return "\n".join(hr_messages)
        except Exception as e:
            self.log_signal.emit("error", f"提取聊天上下文时出错: {e}")
            return ""

    def _send_message(self, name, text):
        try:
            input_box = self.page.ele('#chat-input')
            input_box.clear() 
            input_box.input(text)
            time.sleep(0.5)
            
            send_btn = self.page.ele('.btn-send', timeout=1)
            if send_btn and 'disabled' not in send_btn.attr('class'):
                send_btn.click()
                self.log_signal.emit("info", f"📩 [按钮] 已成功回复给: {name}")
            else:
                self.log_signal.emit("info", f"⌨️ [回车] 尝试使用回车回复给: {name}")
                self.page.actions.type('\n')
                
        except Exception as e:
            self.log_signal.emit("error", f"发送消息给 {name} 时报错: {e}")
