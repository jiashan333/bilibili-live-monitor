"""
文件存储模块
"""
import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class FileHandler:
    """文件存储管理类"""

    def __init__(self, base_dir: str = "./data"):
        self.base_dir = Path(base_dir)
        self.recordings_dir = self.base_dir / "recordings"
        self.dynamics_dir = self.base_dir / "dynamics"
        self.logs_dir = self.base_dir / "logs"

        self._create_directories()

    def _create_directories(self):
        """创建必要的目录"""
        for directory in [self.recordings_dir, self.dynamics_dir, self.logs_dir]:
            directory.mkdir(parents=True, exist_ok=True)
            logger.info(f"创建目录: {directory}")

    # 直播录音文件管理
    def save_audio_recording(self, up_name: str, live_id: int, audio_data: bytes) -> str:
        """
        保存直播音频录制

        Args:
            up_name: UP主名称
            live_id: 直播ID
            audio_data: 音频数据

        Returns:
            保存的文件路径
        """
        try:
            # 创建UP主目录: recordings/{up_name}/{date}/{live_id}.m4a
            date_str = datetime.now().strftime("%Y-%m-%d")
            up_dir = self.recordings_dir / up_name / date_str
            up_dir.mkdir(parents=True, exist_ok=True)

            file_path = up_dir / f"{live_id}.m4a"
            file_path.write_bytes(audio_data)

            logger.info(f"保存音频录制: {file_path}")
            return str(file_path)
        except Exception as e:
            logger.error(f"保存音频录制失败: {e}")
            raise

    def save_transcript(self, up_name: str, live_id: int, transcript: str) -> str:
        """
        保存直播文字转录

        Args:
            up_name: UP主名称
            live_id: 直播ID
            transcript: 转录文字

        Returns:
            保存的文件路径
        """
        try:
            # 创建UP主目录: recordings/{up_name}/{date}/{live_id}.transcript.txt
            date_str = datetime.now().strftime("%Y-%m-%d")
            up_dir = self.recordings_dir / up_name / date_str
            up_dir.mkdir(parents=True, exist_ok=True)

            file_path = up_dir / f"{live_id}.transcript.txt"
            file_path.write_text(transcript, encoding='utf-8')

            logger.info(f"保存转录文件: {file_path}")
            return str(file_path)
        except Exception as e:
            logger.error(f"保存转录文件失败: {e}")
            raise

    def save_all_dynamics(self, up_name: str, dynamics: List[Dict]) -> str:
        """
        保存所有动态到JSON文件

        Args:
            up_name: UP主名称
            dynamics: 动态列表

        Returns:
            保存的文件路径
        """
        try:
            date_str = datetime.now().strftime("%Y-%m-%d")
            up_dir = self.dynamics_dir / up_name / date_str
            up_dir.mkdir(parents=True, exist_ok=True)

            file_path = up_dir / f"{date_str}_all_dynamics.json"
            data = {
                'up_name': up_name,
                'update_time': datetime.now().isoformat(),
                'dynamics': dynamics
            }
            file_path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                encoding='utf-8')

            logger.info(f"保存所有动态: {file_path}")
            return str(file_path)
        except Exception as e:
            logger.error(f"保存动态文件失败: {e}")
            raise

    def save_live_info(self, up_name: str, live_info: Dict) -> str:
        """
        保存直播信息到JSON文件

        Args:
            up_name: UP主名称
            live_info: 直播信息

        Returns:
            保存的文件路径
        """
        try:
            date_str = datetime.now().strftime("%Y-%m-%d")
            up_dir = self.recordings_dir / up_name / date_str
            up_dir.mkdir(parents=True, exist_ok=True)

            file_path = up_dir / f"{live_info.get('live_id', '')}_info.json"
            file_path.write_text(json.dumps(live_info, ensure_ascii=False, indent=2),
                                encoding='utf-8')

            logger.info(f"保存直播信息: {file_path}")
            return str(file_path)
        except Exception as e:
            logger.error(f"保存直播信息失败: {e}")
            raise

    # 读取文件
    def read_audio_recording(self, file_path: str) -> Optional[bytes]:
        """读取音频录制文件"""
        try:
            path = Path(file_path)
            if path.exists():
                return path.read_bytes()
            return None
        except Exception as e:
            logger.error(f"读取音频文件失败: {e}")
            return None

    def read_transcript(self, file_path: str) -> Optional[str]:
        """读取转录文件"""
        try:
            path = Path(file_path)
            if path.exists():
                return path.read_text(encoding='utf-8')
            return None
        except Exception as e:
            logger.error(f"读取转录文件失败: {e}")
            return None

    def read_all_dynamics(self, up_name: str, date_str: str) -> Optional[List[Dict]]:
        """读取所有动态"""
        try:
            file_path = self.dynamics_dir / up_name / date_str / f"{date_str}_all_dynamics.json"
            if file_path.exists():
                content = file_path.read_text(encoding='utf-8')
                return json.loads(content)
            return None
        except Exception as e:
            logger.error(f"读取动态文件失败: {e}")
            return None

    # 文件清理
    def cleanup_old_recordings(self, days: int = 30) -> Dict[str, int]:
        """
        清理旧的录制文件

        Args:
            days: 保留天数

        Returns:
            清理统计信息
        """
        try:
            cutoff_time = datetime.now().timestamp() - (days * 86400)
            deleted_count = 0

            for recording_dir in self.recordings_dir.iterdir():
                if recording_dir.is_dir():
                    for date_dir in recording_dir.iterdir():
                        if date_dir.is_dir():
                            # 检查目录修改时间
                            if date_dir.stat().st_mtime < cutoff_time:
                                for file in date_dir.iterdir():
                                    if file.is_file():
                                        file.unlink()
                                date_dir.rmdir()
                                deleted_count += 1
                                logger.info(f"删除过期目录: {date_dir}")

            logger.info(f"清理完成,删除{deleted_count}个过期目录")
            return {'deleted_dirs': deleted_count}
        except Exception as e:
            logger.error(f"清理录制文件失败: {e}")
            return {'deleted_dirs': 0}

    # 获取文件列表
    def get_recordings_by_up(self, up_name: str) -> List[str]:
        """获取指定UP主的录制文件列表"""
        try:
            up_dir = self.recordings_dir / up_name
            if not up_dir.exists():
                return []

            recordings = []
            for date_dir in up_dir.iterdir():
                if date_dir.is_dir():
                    for file in date_dir.glob("*.m4a"):
                        recordings.append(str(file))

            return sorted(recordings)
        except Exception as e:
            logger.error(f"获取录制文件列表失败: {e}")
            return []

    def get_ups(self) -> List[str]:
        """获取所有UP主列表"""
        try:
            if not self.recordings_dir.exists():
                return []

            ups = []
            for item in self.recordings_dir.iterdir():
                if item.is_dir() and item.name not in ['.', '..']:
                    ups.append(item.name)

            return sorted(ups)
        except Exception as e:
            logger.error(f"获取UP主列表失败: {e}")
            return []
