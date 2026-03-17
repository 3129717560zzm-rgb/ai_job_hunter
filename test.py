import time
import sys
import os
from DrissionPage import ChromiumPage

# 将项目根目录加入环境，以便能够引用 llm_client
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from llm.llm_client import create_llm_client

# =====================================================================
# API Key 配置：从环境变量读取，避免在代码中硬编码密钥
# 使用方式：
#   Windows CMD:  set DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxx
#   Windows PS:   $env:DASHSCOPE_API_KEY="sk-xxxxxxxxxxxxxxxx"
#   Linux/macOS:  export DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxx
# 或者在项目根目录创建 .env 文件（已加入 .gitignore），写入：
#   DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxx
# =====================================================================
def _load_api_key() -> str:
    """优先从环境变量读取 API Key，其次尝试读取 .env 文件"""
    # 1. 先查环境变量
    key = os.environ.get("DASHSCOPE_API_KEY", "")
    if key:
        return key
    # 2. 再尝试读取 .env 文件（与 test.py 同级目录）
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("DASHSCOPE_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""

class BossAutoReply:
    def __init__(self):
        self.page = ChromiumPage()
        self.chat_url = "https://www.zhipin.com/web/geek/chat"

        api_key = _load_api_key()
        if not api_key:
            print("❌ 未找到 API Key！请设置环境变量 DASHSCOPE_API_KEY 或在项目根目录创建 .env 文件。")
            sys.exit(1)

        print("🧠 正在初始化阿里云百炼 Qwen-Max 大模型...")
        self.llm = create_llm_client(
            api_key=api_key,
            model_name="qwen-max",
            provider="dashscope"
        )


    def run(self):
        print(f"🔗 正在打开 BOSS 聊天界面: {self.chat_url}")
        if self.page.url != self.chat_url:
            self.page.get(self.chat_url)
        print("⏳ 请确保已经登录 BOSS，程序将在 5 秒后开始为您挂机监听...")
        time.sleep(5)
        
        print("🛡️ 开始全自动无感打投！(按 Ctrl+C 退出程序)")
        
        while True:
            try:
                self._check_and_reply()
            except KeyboardInterrupt:
                print("👋 自动回复巡逻已手动停止。")
                break
            except Exception as e:
                print(f"⚠️ 大循环发生错误: {e}")
                time.sleep(5)
                
            time.sleep(3)
            
    def _check_and_reply(self):
        contacts = self.page.eles('.friend-content')
        if not contacts:
            return

        replied_count = 0
        has_replied_in_this_round = False
        
        for contact in contacts:
            # 1. 单轮回复上限改为 10 个
            if replied_count >= 10:
                print("✋ 已达到单轮回复上限（10个），稍后继续...")
                break

            # 寻找红点
            badge = contact.ele('.notice-badge', timeout=0.1)
            
            if badge:
                name_ele = contact.ele('.name-text', timeout=0.1)
                name = name_ele.text if name_ele else "未知HR"
                    
                print(f"🔴 发现来自 {name} 的新消息！正在自动处理...")
                
                try:
                    contact.click()
                except Exception:
                    contact.click(by_js=True)
                
                time.sleep(2)  # 等待一会儿右侧聊天框加载出数据
                
                # 判断输入框是否存在
                if self.page.ele('#chat-input', timeout=2):
                    # ==== 接入 LLM 的核心逻辑 ====
                    # 1. 尝试提取上下文内容
                    context = self._extract_chat_context()
                    print(f"📝 提取到聊天上下文内容: {context}")
                    
                    if not context:
                        prompt = "HR给你发了新消息，但我没能提取到历史记录，请替我简单回复一条高情商且具有求职礼貌的万能问候语。"
                    else:
                        prompt = f"你现在是一位正在求职的候选人，正在找工作，正在和HR对话。这是HR最新发给你的消息（或者包含你的上一句记录）：\n{context}\n\n要求：用简短、礼貌、高情商、口语化的话术回复HR。直接输出你要发送的文字即可，不要给解释，不要有多余的话。"

                    print("🤖 正在请求 Qwen-max 分析话术...")
                    try:
                        reply_text = self.llm.chat([{'role': 'user', 'content': prompt}])
                        print(f"💡 LLM 生成的回复 -> {reply_text}")
                    except Exception as e:
                        print(f"⚠️ 大模型生成时报错：{e}，使用降级回复兜底")
                        reply_text = "您好~ 收到了您的消息，请问具体是什么情况呢？"
                    
                    # 2. 执行打字和发送
                    self._send_message(name, reply_text)
                    replied_count += 1
                    has_replied_in_this_round = True
                    
                    # 每次回复完稍微停顿1秒即可
                    time.sleep(1.0)
                else:
                    print(f"⚠️ 点击 {name} 后未发现输入框，跳过...")
                
        if has_replied_in_this_round:
            print("✅ 当前处理了这一批红点。本轮回复完毕，防封控暂停 60 秒...")
            time.sleep(60)
            print("🟢 休息结束，继续待命。")
        else:
            # 如果这轮没找着红点，稍微休息下继续找，这里可以设置3-5秒
            pass
            
    def _extract_chat_context(self):
        """
        截取己方最后一句“已读”之后，HR发出的所有最新消息作为大模型的上下文
        """
        try:
            # 1. 获取右侧聊天记录的所有气泡列表 (通过最开始测试代码里获知的 im-list 结构)
            messages = self.page.eles('x://ul[@class="im-list"]/li', timeout=2)
            if not messages:
                return ""
            
            hr_messages = []
            
            # 2. 倒序遍历（从下往上，也就是从最新消息往历史消息看）
            for msg in reversed(messages):
                msg_class = msg.attr('class') or ""
                
                # 判断是不是我们自己发出的消息 (通过 item-myself)
                if "item-myself" in msg_class:
                    # 检查这条自己发出的消息中是否包含已读标志
                    status_ele = msg.ele('.message-status status-read', timeout=0) 
                    if not status_ele:
                        status_ele = msg.ele('.status-read', timeout=0)

                    if status_ele and "已读" in status_ele.text:
                        break
                else:
                    # 获取 HR 发来的话 (对应您提供的: div.class="text" > p > span)
                    text_ele = msg.ele('.text', timeout=0)
                    if text_ele:
                        text = text_ele.text.strip()
                        if text:
                            hr_messages.insert(0, text)
            
            return "\n".join(hr_messages)
        except Exception as e:
            print(f"⚠️ 提取聊天上下文时出错: {e}")
            return ""

    def _send_message(self, name, text):
        try:
            # 找到输入框并输入内容
            input_box = self.page.ele('#chat-input')
            input_box.clear() 
            input_box.input(text)
            time.sleep(0.5)
            
            # 点击发送按钮 (根据您提供的 .btn-send)
            send_btn = self.page.ele('.btn-send', timeout=1)
            if send_btn and 'disabled' not in send_btn.attr('class'):
                send_btn.click()
                print(f"📩 已成功点击发送按钮回复给: {name}")
            else:
                # 按钮若置灰，则尝试打回车发送
                print(f"⌨️ 发送按钮置灰或未找到，尝试模拟回车发送给: {name}")
                self.page.actions.type('\n')
                
        except Exception as e:
            print(f"❌ 发送消息给 {name} 时报错: {e}")

if __name__ == "__main__":
    app = BossAutoReply()
    app.run()
