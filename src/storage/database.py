"""
数据库操作模块
"""
import sqlite3
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class Database:
    """数据库管理类"""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = None
        self._init_database()
        # 确保连接保持打开状态
        if not self.conn:
            self.connect()

    def connect(self):
        """连接数据库"""
        try:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            logger.info(f"数据库连接成功: {self.db_path}")
            return self.conn
        except sqlite3.Error as e:
            logger.error(f"数据库连接失败: {e}")
            raise

    def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()
            logger.info("数据库连接已关闭")

    def _init_database(self):
        """初始化数据库表结构"""
        try:
            self.connect()
            cursor = self.conn.cursor()

            # UP主表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS upmasters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    mid INTEGER UNIQUE NOT NULL,
                    status TEXT DEFAULT 'inactive',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # 动态表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS dynamics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    up_id INTEGER,
                    title TEXT,
                    content TEXT,
                    dynamic_type TEXT,
                    cover_url TEXT,
                    url TEXT,
                    publish_time TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (up_id) REFERENCES upmasters(id)
                )
            """)

            # 直播表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS lives (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    up_id INTEGER,
                    title TEXT,
                    start_time TIMESTAMP,
                    end_time TIMESTAMP,
                    duration INTEGER,
                    viewer_count INTEGER,
                    status TEXT,
                    recording_path TEXT,
                    transcript TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (up_id) REFERENCES upmasters(id)
                )
            """)

            # 索引
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_dynamics_up_id ON dynamics(up_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_dynamics_publish_time ON dynamics(publish_time)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_lives_up_id ON lives(up_id)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_lives_start_time ON lives(start_time)
            """)

            self.conn.commit()
            logger.info("数据库初始化完成")
        except sqlite3.Error as e:
            logger.error(f"数据库初始化失败: {e}")
            raise

    def get_connection(self):
        """获取数据库连接"""
        if not self.conn:
            self.connect()
        return self.conn

    # UP主管理
    def add_upmaster(self, name: str, mid: int) -> Optional[int]:
        """添加UP主"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO upmasters (name, mid, status) VALUES (?, ?, ?)",
                (name, mid, 'active')
            )
            conn.commit()
            up_id = cursor.lastrowid
            logger.info(f"添加UP主: {name} (ID: {mid}, DB ID: {up_id})")
            return up_id
        except sqlite3.IntegrityError:
            logger.warning(f"UP主已存在: {name} ({mid})")
            cursor = self.get_connection().cursor()
            cursor.execute("SELECT id FROM upmasters WHERE mid = ?", (mid,))
            result = cursor.fetchone()
            return result[0] if result else None
        except sqlite3.Error as e:
            logger.error(f"添加UP主失败: {e}")
            return None

    def get_upmaster_by_mid(self, mid: int) -> Optional[Dict]:
        """根据mid获取UP主信息"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM upmasters WHERE mid = ?", (mid,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            return None
        except sqlite3.Error as e:
            logger.error(f"查询UP主失败: {e}")
            return None

    def get_upmasters(self, status: str = None) -> List[Dict]:
        """获取所有UP主"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            if status:
                cursor.execute("SELECT * FROM upmasters WHERE status = ?", (status,))
            else:
                cursor.execute("SELECT * FROM upmasters")
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as e:
            logger.error(f"查询UP主列表失败: {e}")
            return []

    def update_upmaster_status(self, up_id: int, status: str) -> bool:
        """更新UP主状态"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE upmasters SET status = ? WHERE id = ?",
                (status, up_id)
            )
            conn.commit()
            logger.info(f"更新UP主状态: ID={up_id}, Status={status}")
            return True
        except sqlite3.Error as e:
            logger.error(f"更新UP主状态失败: {e}")
            return False

    # 动态管理
    def add_dynamic(self, up_id: int, title: str, content: str,
                   dynamic_type: str, cover_url: str, url: str,
                   publish_time: datetime) -> Optional[int]:
        """添加动态"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO dynamics (
                    up_id, title, content, dynamic_type,
                    cover_url, url, publish_time
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (up_id, title, content, dynamic_type, cover_url, url, publish_time))
            conn.commit()
            dynamic_id = cursor.lastrowid
            logger.info(f"添加动态: ID={dynamic_id}, Type={dynamic_type}")
            return dynamic_id
        except sqlite3.Error as e:
            logger.error(f"添加动态失败: {e}")
            return None

    def get_last_dynamics(self, up_id: int, limit: int = 10) -> List[Dict]:
        """获取最新动态"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM dynamics
                WHERE up_id = ?
                ORDER BY publish_time DESC
                LIMIT ?
            """, (up_id, limit))
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as e:
            logger.error(f"查询动态失败: {e}")
            return []

    def has_dynamic(self, up_id: int, dynamic_type: str, content_hash: str) -> bool:
        """检查动态是否已存在"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id FROM dynamics
                WHERE up_id = ? AND dynamic_type = ? AND content_hash = ?
                LIMIT 1
            """, (up_id, dynamic_type, content_hash))
            result = cursor.fetchone()
            return result is not None
        except sqlite3.Error as e:
            logger.error(f"检查动态失败: {e}")
            return False

    # 直播管理
    def add_live(self, up_id: int, title: str, start_time: datetime,
                viewer_count: int = 0, status: str = 'live',
                recording_path: str = '') -> Optional[int]:
        """添加直播记录"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO lives (
                    up_id, title, start_time, viewer_count,
                    status, recording_path
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (up_id, title, start_time, viewer_count, status, recording_path))
            conn.commit()
            live_id = cursor.lastrowid
            logger.info(f"添加直播记录: ID={live_id}, Title={title}")
            return live_id
        except sqlite3.Error as e:
            logger.error(f"添加直播记录失败: {e}")
            return None

    def update_live_end(self, live_id: int, end_time: datetime,
                       duration: int, viewer_count: int = None,
                       transcript: str = None, status: str = 'ended') -> bool:
        """更新直播结束信息"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            fields = ['end_time = ?', 'status = ?', 'duration = ?']
            values = [end_time, status, duration]

            if viewer_count is not None:
                fields.append('viewer_count = ?')
                values.append(viewer_count)

            if transcript:
                fields.append('transcript = ?')
                values.append(transcript)

            values.append(live_id)

            query = f"UPDATE lives SET {', '.join(fields)} WHERE id = ?"
            cursor.execute(query, values)
            conn.commit()
            logger.info(f"更新直播记录: ID={live_id}, Duration={duration}秒")
            return True
        except sqlite3.Error as e:
            logger.error(f"更新直播记录失败: {e}")
            return False

    def get_lives(self, up_id: int = None, status: str = None,
                  limit: int = None) -> List[Dict]:
        """获取直播记录"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            query = "SELECT * FROM lives WHERE 1=1"
            params = []

            if up_id:
                query += " AND up_id = ?"
                params.append(up_id)

            if status:
                query += " AND status = ?"
                params.append(status)

            query += " ORDER BY start_time DESC"

            if limit:
                query += " LIMIT ?"
                params.append(limit)

            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as e:
            logger.error(f"查询直播记录失败: {e}")
            return []

    def get_active_lives(self) -> List[Dict]:
        """获取当前直播中的记录"""
        return self.get_lives(status='live')

    def get_live_by_recording_path(self, recording_path: str) -> Optional[Dict]:
        """根据录制路径获取直播记录"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM lives WHERE recording_path = ?",
                (recording_path,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None
        except sqlite3.Error as e:
            logger.error(f"查询直播记录失败: {e}")
            return None

    # 数据统计
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计数据"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            total_upmasters = cursor.execute("SELECT COUNT(*) FROM upmasters").fetchone()[0]
            total_dynamics = cursor.execute("SELECT COUNT(*) FROM dynamics").fetchone()[0]
            total_lives = cursor.execute("SELECT COUNT(*) FROM lives").fetchone()[0]
            active_lives = cursor.execute(
                "SELECT COUNT(*) FROM lives WHERE status = 'live'"
            ).fetchone()[0]

            return {
                'total_upmasters': total_upmasters,
                'total_dynamics': total_dynamics,
                'total_lives': total_lives,
                'active_lives': active_lives
            }
        except sqlite3.Error as e:
            logger.error(f"获取统计数据失败: {e}")
            return {}

    def clear_old_records(self, days: int = 30) -> Dict[str, int]:
        """清理旧记录"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cutoff_time = datetime.now().timestamp() - (days * 86400)

            deleted_dynamics = cursor.execute(
                "DELETE FROM dynamics WHERE publish_time < ?",
                (cutoff_time,)
            ).rowcount

            deleted_lives = cursor.execute(
                "DELETE FROM lives WHERE end_time < ?",
                (cutoff_time,)
            ).rowcount

            conn.commit()
            logger.info(f"清理旧记录: 删除{deleted_dynamics}条动态, {deleted_lives}条直播记录")
            return {
                'dynamics': deleted_dynamics,
                'lives': deleted_lives
            }
        except sqlite3.Error as e:
            logger.error(f"清理旧记录失败: {e}")
            return {'dynamics': 0, 'lives': 0}
