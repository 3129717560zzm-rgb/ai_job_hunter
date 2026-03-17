"""
打招呼消息生成模块
使用 LLM 生成个性化的求职问候语 (接入 Skills 引擎版)
"""
from pathlib import Path
from typing import Optional
from .llm_client import LLMClient

class GreetingGenerator:
    """打招呼消息生成器"""

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        self.skills_file = Path(__file__).parent.parent / "skills" / "greeting_skill.md"

    def _get_skill_prompt(self) -> str:
        """读取外部的 Skill 提示词文件，自动跳过 YAML frontmatter"""
        if self.skills_file.exists():
            with open(self.skills_file, 'r', encoding='utf-8') as f:
                content = f.read()
            # 剥离 YAML frontmatter（--- ... --- 块），只保留正文指令
            if content.startswith('---'):
                end = content.find('---', 3)
                if end != -1:
                    content = content[end + 3:].strip()
            return content
        return "你是一个顶级的职场沟通专家，请写一段极简的Boss直聘打招呼话术，不带具体HR姓名。"

    def generate(self, job_title: str, company: str, job_description: str,
                 resume_text: str, hr_name: Optional[str] = None) -> str:

        # ============ 构建 System Prompt ============
        system_content = self._get_skill_prompt()

        # ============ 构建 User Prompt ============
        safe_desc = str(job_description or "")[:800]
        safe_resume = str(resume_text or "")[:800]

        user_content = f"【应聘岗位】{job_title}\n【公司】{company}\n【岗位要求】\n{safe_desc}\n\n【我的简历】\n{safe_resume}"

        messages = [
            {'role': 'system', 'content': system_content},
            {'role': 'user', 'content': user_content}
        ]

        try:
            # 这里的 temperature 设为 0.7，让话术带一点点创意和温度
            response = self.llm.chat(messages, temperature=0.7, max_tokens=200)

            # 防御性转换
            if isinstance(response, list):
                response = response[0] if len(response) > 0 else ""
            if isinstance(response, dict):
                response = response.get('text', response.get('content', str(response)))

            return str(response).strip()

        except Exception as e:
            # 备用方案：极其通用的模板
            import random
            templates = [
                f"您好，我对贵公司的{job_title}岗位很感兴趣，我的经历与要求很匹配，期待能有机会进一步沟通！",
                f"您好，看到贵公司在招{job_title}，我的经验非常契合，希望能和您详细聊聊！"
            ]
            return random.choice(templates)

def generate_greeting(llm_client: LLMClient, job_title: str, company: str,
                      job_description: str, resume_text: str,
                      hr_name: Optional[str] = None) -> str:
    """快捷函数"""
    generator = GreetingGenerator(llm_client)
    return generator.generate(job_title, company, job_description, resume_text, hr_name)