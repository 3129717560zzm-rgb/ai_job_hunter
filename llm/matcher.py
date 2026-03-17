"""
岗位匹配评估模块
使用 LLM 评估岗位与求职者简历的匹配度 (接入 Skills 引擎版)
"""
import os
from pathlib import Path
from typing import Dict, Any, Optional
from .llm_client import LLMClient

class JobMatcher:
    """岗位匹配器"""

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        # 动态定位到项目根目录下的 skills 文件夹
        self.skills_file = Path(__file__).parent.parent / "skills" / "matcher_skill.md"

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
        # 兜底防崩溃
        return "你是一个资深的HR。请客观评估简历和岗位的匹配度，严格返回JSON格式：{\"score\": 数字, \"reason\": \"理由\"}"

    def evaluate(self, job_description: str, job_requirements: str,
                 resume_text: str, user_skills: list = None) -> Dict[str, Any]:
        """评估岗位与简历的匹配度"""

        # ============ 🚀 核心优化：构建可缓存的 System Prompt ============
        # 把规则和【固定不变的简历】塞进 System，触发大模型的底层缓存机制！
        system_content = self._get_skill_prompt()
        system_content += f"\n\n【候选人简历】\n{resume_text}"
        if user_skills:
            system_content += f"\n【求职者关注技能】\n{', '.join(user_skills)}"

        # ============ 构建动态的 User Prompt ============
        # 每次循环只发极少量的新数据（岗位 JD）
        user_content = f"【岗位描述】\n{job_description}\n\n【任职要求】\n{job_requirements}"

        messages = [
            {'role': 'system', 'content': system_content},
            {'role': 'user', 'content': user_content}
        ]

        try:
            # 调低 temperature 到 0.1，让大模型的打分更理智、更稳定，少一点天马行空
            result = self.llm.chat_with_json(messages, temperature=0.1)

            score = float(result.get('score', 0))
            reason = result.get('reason', '')
            score = max(0, min(100, score))

            return {
                'score': score,
                'reason': reason,
                'is_matched': score >= 60
            }
        except Exception as e:
            # 备用方案：LLM 崩溃时保守策略 —— 不投递（is_matched=False）
            # 避免调用失败时误投不匹配的岗位，浪费投递额度
            return {
                'score': 0,
                'reason': f'LLM 评估异常，保守降级不投递。错误: {str(e)}',
                'is_matched': False
            }

def match_job(llm_client: LLMClient, job_description: str, job_requirements: str,
              resume_text: str, user_skills: list = None) -> Dict[str, Any]:
    """快捷函数：评估岗位匹配度"""
    matcher = JobMatcher(llm_client)
    return matcher.evaluate(job_description, job_requirements, resume_text, user_skills)