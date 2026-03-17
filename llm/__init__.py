"""
LLM 模块
大模型调用接口
"""
from .llm_client import LLMClient, create_llm_client, get_supported_providers, LLMProvider
from .matcher import JobMatcher, match_job
from .greeting import GreetingGenerator, generate_greeting
from .resume_parser import ResumeParser, parse_resume, parse_resume_text
from .hr_reply import HRReplyWorker

__all__ = [
    'LLMClient',
    'create_llm_client',
    'get_supported_providers',
    'LLMProvider',
    'JobMatcher',
    'match_job',
    'GreetingGenerator',
    'generate_greeting',
    'ResumeParser',
    'parse_resume',
    'parse_resume_text',
    'HRReplyWorker',
]
