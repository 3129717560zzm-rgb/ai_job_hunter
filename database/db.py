"""
数据库管理模块
负责 SQLite 数据库的初始化和操作 (新增去重与导出功能)
"""
import sqlite3
import csv
import os
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path


class DatabaseManager:
    """数据库管理器"""

    def __init__(self, db_path: str = None):
        if db_path is None:
            # 放在项目根目录下
            db_path = str(Path(__file__).parent.parent.parent / "job_agent.db")
        self.db_path = db_path
        self._init_database()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_database(self):
        conn = self._get_connection()
        cursor = conn.cursor()

        # 创建岗位表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                platform TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                city TEXT,
                district TEXT,
                salary TEXT,
                min_salary INTEGER,
                max_salary INTEGER,
                experience TEXT,
                education TEXT,
                description TEXT,
                requirements TEXT,
                hr_name TEXT,
                hr_title TEXT,
                company_size TEXT,
                industry TEXT,
                welfare TEXT,
                url TEXT,
                status TEXT DEFAULT 'new',
                match_score REAL,
                match_reason TEXT,
                greeting TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # 创建投递记录表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS apply_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                job_title TEXT NOT NULL,
                company_name TEXT NOT NULL,
                platform TEXT NOT NULL,
                apply_time TEXT NOT NULL,
                greeting_sent TEXT,
                status TEXT DEFAULT 'applied',
                hr_response TEXT,
                response_time TEXT,
                notes TEXT,
                FOREIGN KEY (job_id) REFERENCES jobs(id)
            )
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_jobs_platform ON jobs(platform)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_apply_records_job_id ON apply_records(job_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_apply_records_apply_time ON apply_records(apply_time)")

        conn.commit()
        conn.close()

    def save_job(self, job_data: Dict[str, Any]) -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO jobs (
                    id, platform, title, company, city, district, salary,
                    min_salary, max_salary, experience, education,
                    description, requirements, hr_name, hr_title,
                    company_size, industry, welfare, url, status,
                    match_score, match_reason, greeting, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                job_data.get('id'), job_data.get('platform'), job_data.get('title'),
                job_data.get('company'), job_data.get('city'), job_data.get('district'),
                job_data.get('salary'), job_data.get('min_salary'), job_data.get('max_salary'),
                job_data.get('experience'), job_data.get('education'), job_data.get('description'),
                job_data.get('requirements'), job_data.get('hr_name'), job_data.get('hr_title'),
                job_data.get('company_size'), job_data.get('industry'), job_data.get('welfare'),
                job_data.get('url'), job_data.get('status', 'new'), job_data.get('match_score'),
                job_data.get('match_reason'), job_data.get('greeting'),
                job_data.get('created_at', datetime.now().isoformat()),
                job_data.get('updated_at', datetime.now().isoformat())
            ))
            conn.commit()
            return True
        except Exception as e:
            print(f"保存岗位失败：{e}")
            return False
        finally:
            conn.close()

    def get_all_jobs(self, limit: int = 1000) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def save_apply_record(self, job_id: str, job_title: str, company_name: str,
                          platform: str, greeting_sent: str = None) -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO apply_records (
                    job_id, job_title, company_name, platform, apply_time, greeting_sent
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (job_id, job_title, company_name, platform, datetime.now().isoformat(), greeting_sent))
            conn.commit()
            return True
        except Exception as e:
            print(f"保存投递记录失败：{e}")
            return False
        finally:
            conn.close()

    def get_apply_records(self, limit: int = 100) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM apply_records ORDER BY apply_time DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    # ================= 🚀 新增功能区 =================

    def get_all_job_ids(self) -> set:
        """获取所有已爬取过的岗位 ID，用于去重黑名单"""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM jobs")
        rows = cursor.fetchall()
        conn.close()
        # 返回一个 Set 集合，查找速度极快 (O(1))
        return {row['id'] for row in rows}

    def export_jobs_to_csv(self, file_path: str) -> bool:
        """将所有岗位数据导出为本地 CSV 表格"""
        try:
            jobs = self.get_all_jobs(limit=10000) # 尽量全量导出
            if not jobs:
                return False

            headers = ["平台", "岗位名称", "公司名称", "工作城市", "区域", "薪资",
                       "经验要求", "学历要求", "福利待遇", "HR名字", "HR职位",
                       "AI匹配度", "匹配理由", "详情链接"]

            # 使用 utf-8-sig 防止 Excel 打开乱码
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(headers)

                for job in jobs:
                    score_str = f"{job.get('match_score', 0)}%" if job.get('match_score') is not None else "未评估"
                    writer.writerow([
                        job.get('platform', '未知'),
                        job.get('title', ''),
                        job.get('company', ''),
                        job.get('city', ''),
                        job.get('district', ''),
                        job.get('salary', ''),
                        job.get('experience', ''),
                        job.get('education', ''),
                        job.get('welfare', ''),
                        job.get('hr_name', ''),
                        job.get('hr_title', ''),
                        score_str,
                        job.get('match_reason', ''),
                        job.get('url', '')
                    ])
            return True
        except Exception as e:
            print(f"导出 CSV 失败: {e}")
            return False

    def get_apply_statistics(self) -> Dict[str, Any]:
        """获取投递效果统计数据供分析报告使用"""
        conn = self._get_connection()
        cursor = conn.cursor()
        stats = {
            'total_applied': 0,
            'by_platform': {},
            'by_status': {}
        }
        try:
            # 统计总数
            cursor.execute("SELECT COUNT(*) as count FROM apply_records")
            row = cursor.fetchone()
            if row: stats['total_applied'] = row['count']

            # 统计各平台投递数
            cursor.execute("SELECT platform, COUNT(*) as count FROM apply_records GROUP BY platform")
            for row in cursor.fetchall():
                stats['by_platform'][row['platform']] = row['count']

            # 统计各状态数量
            cursor.execute("SELECT status, COUNT(*) as count FROM apply_records GROUP BY status")
            for row in cursor.fetchall():
                stats['by_status'][row['status']] = row['count']

        except Exception as e:
            print(f"获取统计数据异常: {e}")
        finally:
            conn.close()

        return stats