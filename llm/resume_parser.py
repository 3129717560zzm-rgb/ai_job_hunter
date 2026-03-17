"""
简历解析模块
使用 LLM 从简历图片或文本中提取信息 (接入 Skills 引擎版)
"""
from typing import Dict, Any, List, Optional
from pathlib import Path
from .llm_client import LLMClient


class ResumeParser:
    """简历解析器"""

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        self.skills_file = Path(__file__).parent.parent / "skills" / "resume_parser_skill.md"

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
        # 极简兜底防崩溃
        return "请提取简历基本信息为合法的JSON格式，包含 name, age, phone, email, education_level 等字段。"

    def parse(self, image_path: str) -> Dict[str, Any]:
        """从简历图片中解析信息"""
        if not Path(image_path).exists():
            raise FileNotFoundError(f"简历图片不存在：{image_path}")

        # 对于图片视觉模型，直接把 Skill 内容作为 prompt 传过去
        prompt = self._get_skill_prompt()

        try:
            result = self.llm.extract_info(prompt, image_path)
            return self._parse_json_response(result)
        except Exception as e:
            return {
                'error': f'图片解析失败：{str(e)}',
                'raw_response': result if 'result' in dir() else None
            }

    def parse_text(self, resume_text: str) -> Dict[str, Any]:
        """从简历文本中解析结构化信息"""
        system_content = self._get_skill_prompt()
        user_content = f"【简历内容】\n{resume_text}"

        messages = [
            {'role': 'system', 'content': system_content},
            {'role': 'user', 'content': user_content}
        ]

        try:
            # temperature 设为 0.1，要求绝对理智和精准，不要给简历加戏
            result = self.llm.chat_with_json(messages, temperature=0.1)
            return self._parse_json_response(result)
        except Exception as e:
            return {
                'error': f'文本解析失败：{str(e)}',
                'raw_text': resume_text
            }

    def _parse_json_response(self, response: Any) -> Dict[str, Any]:
        import json
        import re

        # ============ 防御装甲：兼容 List 或 Dict 返回 ============
        if isinstance(response, list):
            response = response[0] if len(response) > 0 else ""
        if isinstance(response, dict):
            response = response.get('text', response.get('content', str(response)))

        text = str(response).strip()
        # ========================================================

        # 处理 markdown 包裹
        if text.startswith('```json'):
            text = text[7:]
        if text.endswith('```'):
            text = text[:-3]
        text = text.strip()

        # 暴力截取 JSON 花括号
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            text = json_match.group()

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {'error': 'JSON 解析失败', 'raw_response': text}


def parse_resume(llm_client: LLMClient, image_path: str) -> Dict[str, Any]:
    """快捷函数：解析简历图片"""
    parser = ResumeParser(llm_client)
    return parser.parse(image_path)


def parse_resume_text(llm_client: LLMClient, resume_text: str) -> Dict[str, Any]:
    """快捷函数：解析简历文本"""
    parser = ResumeParser(llm_client)
    return parser.parse_text(resume_text)