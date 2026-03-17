"""
数据模型定义
"""
from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class Platform(Enum):
    """招聘平台枚举"""
    BOSS = "boss"
    ZHILIAN = "zhilian"
    WUYOU = "51job"
    LIEPIN = "liepin"
    LAGOU = "lagou"


class ExperienceLevel(Enum):
    """经验要求"""
    UNLIMITED = "不限"
    FRESH = "应届生"
    ONE_TO_THREE = "1-3 年"
    THREE_TO_FIVE = "3-5 年"
    FIVE_TO_TEN = "5-10 年"
    ABOVE_TEN = "10 年以上"


class JobStatus(Enum):
    """岗位状态"""
    NEW = "new"  # 新抓取
    FILTERED = "filtered"  # 已筛选
    MATCHED = "matched"  # 已匹配
    APPLIED = "applied"  # 已投递
    REJECTED = "rejected"  # 已拒绝


@dataclass
class Job:
    """岗位数据模型"""
    id: str  # 岗位唯一 ID
    platform: str  # 平台标识
    title: str  # 岗位名称
    company: str  # 公司名称
    city: str  # 城市
    district: Optional[str] = None  # 区域
    salary: Optional[str] = None  # 薪资范围
    min_salary: Optional[int] = None  # 最低薪资
    max_salary: Optional[int] = None  # 最高薪资
    experience: Optional[str] = None  # 经验要求
    education: Optional[str] = None  # 学历要求
    description: str = ""  # 岗位描述
    requirements: str = ""  # 任职要求
    hr_name: Optional[str] = None  # HR 姓名
    hr_title: Optional[str] = None  # HR 职位
    company_size: Optional[str] = None  # 公司规模
    industry: Optional[str] = None  # 行业
    welfare: Optional[str] = None  # 福利待遇
    url: str = ""  # 岗位链接
    status: str = JobStatus.NEW.value  # 状态
    match_score: Optional[float] = None  # 匹配分数
    match_reason: Optional[str] = None  # 匹配理由
    greeting: Optional[str] = None  # 打招呼消息
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "id": self.id,
            "platform": self.platform,
            "title": self.title,
            "company": self.company,
            "city": self.city,
            "district": self.district,
            "salary": self.salary,
            "min_salary": self.min_salary,
            "max_salary": self.max_salary,
            "experience": self.experience,
            "education": self.education,
            "description": self.description,
            "requirements": self.requirements,
            "hr_name": self.hr_name,
            "hr_title": self.hr_title,
            "company_size": self.company_size,
            "industry": self.industry,
            "welfare": self.welfare,
            "url": self.url,
            "status": self.status,
            "match_score": self.match_score,
            "match_reason": self.match_reason,
            "greeting": self.greeting,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Job":
        """从字典创建"""
        if "created_at" in data and isinstance(data["created_at"], str):
            data["created_at"] = datetime.fromisoformat(data["created_at"])
        if "updated_at" in data and isinstance(data["updated_at"], str):
            data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        return cls(**data)


@dataclass
class Resume:
    """简历数据模型"""
    # 基本信息
    name: Optional[str] = None
    age: Optional[int] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    location: Optional[str] = None

    # 教育经历
    education_level: Optional[str] = None  # 学历
    school: Optional[str] = None  # 学校
    major: Optional[str] = None  # 专业
    graduation_year: Optional[int] = None  # 毕业年份

    # 工作经历
    work_years: Optional[int] = None  # 工作年限
    work_experience: List[dict] = field(default_factory=list)
    # 每项工作经历：{company, position, start_date, end_date, description}

    # 技能清单
    skills: List[str] = field(default_factory=list)

    # 项目经历
    projects: List[dict] = field(default_factory=list)
    # 每个项目：{name, description, technologies, role}

    # 自我评价
    self_evaluation: Optional[str] = None

    # 原始简历图片路径
    resume_image_path: Optional[str] = None

    def to_text(self) -> str:
        """将简历转换为文本格式，用于 LLM 处理"""
        parts = []

        # 基本信息
        basic = []
        if self.name:
            basic.append(f"姓名：{self.name}")
        if self.age:
            basic.append(f"年龄：{self.age}")
        if self.phone:
            basic.append(f"电话：{self.phone}")
        if self.email:
            basic.append(f"邮箱：{self.email}")
        if self.location:
            basic.append(f"所在地：{self.location}")
        if basic:
            parts.append("【基本信息】\n" + "\n".join(basic))

        # 教育经历
        edu = []
        if self.education_level:
            edu.append(f"学历：{self.education_level}")
        if self.school:
            edu.append(f"学校：{self.school}")
        if self.major:
            edu.append(f"专业：{self.major}")
        if self.graduation_year:
            edu.append(f"毕业年份：{self.graduation_year}")
        if edu:
            parts.append("【教育经历】\n" + "\n".join(edu))

        # 工作经历
        if self.work_years:
            parts.append(f"【工作年限】\n{self.work_years}年")

        if self.work_experience:
            exp_parts = []
            for exp in self.work_experience:
                exp_text = f"{exp.get('company', '')} - {exp.get('position', '')}"
                if exp.get('start_date') and exp.get('end_date'):
                    exp_text += f" ({exp['start_date']} - {exp['end_date']})"
                if exp.get('description'):
                    exp_text += f"\n{exp['description']}"
                exp_parts.append(exp_text)
            parts.append("【工作经历】\n" + "\n\n".join(exp_parts))

        # 技能清单
        if self.skills:
            parts.append("【技能清单】\n" + ", ".join(self.skills))

        # 项目经历
        if self.projects:
            proj_parts = []
            for proj in self.projects:
                proj_text = f"{proj.get('name', '')}"
                if proj.get('technologies'):
                    proj_text += f" ({', '.join(proj['technologies'])})"
                if proj.get('role'):
                    proj_text += f"\n担任角色：{proj['role']}"
                if proj.get('description'):
                    proj_text += f"\n{proj['description']}"
                proj_parts.append(proj_text)
            parts.append("【项目经历】\n" + "\n\n".join(proj_parts))

        # 自我评价
        if self.self_evaluation:
            parts.append("【自我评价】\n" + self.self_evaluation)

        return "\n\n".join(parts)
