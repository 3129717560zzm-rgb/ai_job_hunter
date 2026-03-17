"""
LLM 客户端模块
统一封装与大模型的调用接口，支持多家提供商
"""
from typing import List, Dict, Any, Optional
from enum import Enum
import json


class LLMProvider(Enum):
    DASHSCOPE = "dashscope"
    OPENAI = "openai"
    DEEPSEEK = "deepseek"
    MOONSHOT = "moonshot"
    CUSTOM = "custom"


class LLMClient:
    """大模型客户端基类"""

    def __init__(
        self,
        api_key: str,
        model_name: str = "qwen-plus",
        base_url: str = None,
        provider: str = "dashscope"
    ):
        self.api_key = api_key
        self.model_name = model_name
        self.base_url = base_url
        self.provider = LLMProvider(provider) if isinstance(provider, str) else provider
        self._client = None

    def _get_client(self):
        if self._client is None:
            if self.provider == LLMProvider.DASHSCOPE:
                self._init_dashscope()
            elif self.provider == LLMProvider.OPENAI:
                self._init_openai()
            elif self.provider == LLMProvider.DEEPSEEK:
                self._init_deepseek()
            elif self.provider == LLMProvider.MOONSHOT:
                self._init_moonshot()
            else:
                self._init_custom()
        return self._client

    def _init_dashscope(self):
        import dashscope
        dashscope.api_key = self.api_key
        if self.base_url:
            dashscope.base_url = self.base_url
        self._client = dashscope

    def _init_openai(self):
        try:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url or "https://api.openai.com/v1"
            )
        except ImportError:
            raise ImportError("请安装 openai 包：pip install openai")

    def _init_deepseek(self):
        try:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url or "https://api.deepseek.com/v1"
            )
        except ImportError:
            raise ImportError("请安装 openai 包：pip install openai")

    def _init_moonshot(self):
        try:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url or "https://api.moonshot.cn/v1"
            )
        except ImportError:
            raise ImportError("请安装 openai 包：pip install openai")

    def _init_custom(self):
        try:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url
            )
        except ImportError:
            raise ImportError("请安装 openai 包：pip install openai")

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        client = self._get_client()
        temperature = kwargs.get('temperature', 0.7)
        max_tokens = kwargs.get('max_tokens', 2000)

        if self.provider == LLMProvider.DASHSCOPE:
            return self._chat_dashscope(client, messages, temperature, max_tokens)
        else:
            return self._chat_openai_compatible(client, messages, temperature, max_tokens)

    def _chat_dashscope(self, client, messages: List[Dict[str, str]], temperature: float, max_tokens: int) -> str:
        response = client.Generation.call(
            model=self.model_name,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            result_format='message'
        )

        if response.status_code == 200:
            return response.output.choices[0].message.content
        else:
            raise Exception(f"LLM 调用失败：{response.code} - {response.message}")

    def _chat_openai_compatible(self, client, messages: List[Dict[str, str]], temperature: float, max_tokens: int) -> str:
        response = client.chat.completions.create(
            model=self.model_name,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens
        )
        return response.choices[0].message.content

    def chat_with_json(self, messages: List[Dict[str, str]], **kwargs) -> Dict[str, Any]:
        """发送聊天请求并解析 JSON 响应 (优化版)"""
        system_prompt = "请务必严格使用合法的 JSON 格式回复，不要包含任何多余的 ```json 标记或前言后语。"

        # 确保 System 提示词始终在首位，且合并了强 JSON 要求
        if messages and messages[0].get('role') == 'system':
            messages[0]['content'] += "\n\n" + system_prompt
        else:
            messages.insert(0, {'role': 'system', 'content': system_prompt})

        response_text = self.chat(messages, **kwargs)

        import re
        text = response_text.strip()

        # 处理 markdown 包裹
        if text.startswith('```json'):
            text = text[7:]
        elif text.startswith('```'):
            text = text[3:]

        if text.endswith('```'):
            text = text[:-3]

        text = text.strip()

        # 使用正则暴力提取花括号内的内容，防止大模型胡言乱语
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            text = json_match.group()

        return json.loads(text)

    def extract_info(self, prompt: str, image_path: str = None, **kwargs) -> str:
        if image_path:
            if self.provider == LLMProvider.DASHSCOPE:
                return self._extract_dashscope_vl(prompt, image_path)
            else:
                return self._extract_openai_vl(prompt, image_path)
        else:
            return self.chat([{'role': 'user', 'content': prompt}], **kwargs)

    def _extract_dashscope_vl(self, prompt: str, image_path: str) -> str:
        import dashscope
        from dashscope import MultiModalConversation

        dashscope.api_key = self.api_key

        messages = [{
            'role': 'user',
            'content': [
                {'image': image_path},
                {'text': prompt}
            ]
        }]

        response = MultiModalConversation.call(
            model='qwen-vl-plus',
            messages=messages
        )

        if response.status_code == 200:
            return response.output.choices[0].message.content
        else:
            raise Exception(f"视觉模型调用失败：{response.code} - {response.message}")

    def _extract_openai_vl(self, prompt: str, image_path: str) -> str:
        import base64
        with open(image_path, 'rb') as f:
            image_data = base64.b64encode(f.read()).decode('utf-8')

        mime_type = self._get_mime_type(image_path)
        messages = [{
            'role': 'user',
            'content': [
                {
                    'type': 'image_url',
                    'image_url': {
                        'url': f'data:{mime_type};base64,{image_data}'
                    }
                },
                {'type': 'text', 'text': prompt}
            ]
        }]

        vision_model = self._get_vision_model()
        client = self._get_client()

        response = client.chat.completions.create(
            model=vision_model,
            messages=messages,
            max_tokens=2000
        )

        return response.choices[0].message.content

    def _get_mime_type(self, file_path: str) -> str:
        if file_path.endswith('.png'):
            return 'image/png'
        elif file_path.endswith('.jpg') or file_path.endswith('.jpeg'):
            return 'image/jpeg'
        elif file_path.endswith('.webp'):
            return 'image/webp'
        else:
            return 'image/jpeg'

    def _get_vision_model(self) -> str:
        vision_models = {
            LLMProvider.DASHSCOPE: 'qwen-vl-plus',
            LLMProvider.OPENAI: 'gpt-4o',
            LLMProvider.DEEPSEEK: 'deepseek-chat',
            LLMProvider.MOONSHOT: 'moonshot-v1-8k',
        }
        return vision_models.get(self.provider, 'gpt-4o')

    def test_connection(self) -> bool:
        try:
            response = self.chat([
                {'role': 'user', 'content': '你好'}
            ], max_tokens=10)
            return bool(response)
        except Exception:
            return False

def create_llm_client(
    api_key: str,
    model_name: str = "qwen-plus",
    base_url: str = None,
    provider: str = "dashscope"
) -> LLMClient:
    return LLMClient(
        api_key=api_key,
        model_name=model_name,
        base_url=base_url,
        provider=provider
    )

def get_supported_providers() -> List[Dict[str, str]]:
    return [
        {'id': 'dashscope', 'name': '通义千问 (DashScope)', 'default_model': 'qwen-plus'},
        {'id': 'openai', 'name': 'OpenAI', 'default_model': 'gpt-3.5-turbo'},
        {'id': 'deepseek', 'name': 'DeepSeek', 'default_model': 'deepseek-chat'},
        {'id': 'moonshot', 'name': '月之暗面 (Kimi)', 'default_model': 'moonshot-v1-8k'},
        {'id': 'custom', 'name': '自定义 API', 'default_model': 'custom'},
    ]