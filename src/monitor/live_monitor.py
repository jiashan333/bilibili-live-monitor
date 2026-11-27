"""
直播监控模块
实时检测UP主直播状态并录制直播流
"""
import time
import requests
import logging
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path
import ffmpeg
import threading

from ..storage.database import Database
from ..storage.file_handler import FileHandler

logger = logging.getLogger(__name__)


class LiveMonitor:
    """直播监控器"""

    def __init__(self, config: Dict[str, Any], database: Database,
                file_handler: FileHandler, asr_service):
        self.config = config
        self.database = database
        self.file_handler = file_handler
        self.asr_service = asr_service
        self.stop_event = threading.Event()
        self.active_lives = {}  # 存储当前直播信息

        # B站API配置
        self.live_api = config.get('bilibili', {}).get('live_api',
            "https://api.live.bilibili.com/xlive/web-room/v1/index/getInfoByRoom")
        self.request_delay = config.get('bilibili', {}).get('request_delay', 2)

        # 直播配置
        self.max_duration = config.get('live', {}).get('max_duration', 7200)
        self.auto_record = config.get('live', {}).get('auto_record', True)
        self.audio_format = config.get('live', {}).get('audio_format', 'm4a')

        logger.info("直播监控器初始化完成")

    def start(self):
        """启动直播监控"""
        logger.info("启动直播监控服务")
        try:
            while not self.stop_event.is_set():
                self.check_lives()
                time.sleep(self.request_delay)
        except KeyboardInterrupt:
            logger.info("直播监控服务停止")
            self.stop()

    def stop(self):
        """停止直播监控"""
        logger.info("停止直播监控服务")
        self.stop_event.set()
        self._stop_all_active_lives()

    def check_lives(self):
        """检查所有UP主的直播状态"""
        try:
            upmasters = self.database.get_upmasters(status='active')
            if not upmasters:
                logger.debug("没有活跃的UP主")
                return

            for upmaster in upmasters:
                self._check_single_upmaster(upmaster)

        except Exception as e:
            logger.error(f"检查直播状态失败: {e}")

    def _check_single_upmaster(self, upmaster: Dict):
        """检查单个UP主的直播状态"""
        try:
            mid = upmaster['mid']
            up_id = upmaster['id']
            name = upmaster['name']

            # 获取直播间信息
            room_info = self._get_room_info(mid)

            if not room_info:
                return

            live_status = room_info.get('live_status', 0)
            room_id = room_info.get('roomid', 0)

            if live_status == 1:  # 直播中
                # 获取直播信息
                title = room_info.get('title', '无标题')
                viewer_count = room_info.get('live_room', {}).get('real_viewer', 0)

                # 检查是否已有正在进行的直播
                if up_id not in self.active_lives:
                    logger.info(f"检测到直播: {name} - {title}")
                    self._start_live_recording(up_id, name, title, room_id, viewer_count)
                else:
                    # 更新观看人数
                    live_info = self.active_lives[up_id]
                    live_info['viewer_count'] = viewer_count
                    live_info['last_check'] = datetime.now()

            elif live_status == 0 and up_id in self.active_lives:
                # 直播结束
                logger.info(f"直播结束: {name} - {self.active_lives[up_id].get('title', '')}")
                self._stop_live_recording(up_id)

        except Exception as e:
            logger.error(f"检查UP主 {upmaster.get('name')} 直播状态失败: {e}")

    def _get_room_info(self, mid: int) -> Optional[Dict]:
        """获取直播间信息"""
        try:
            # 首先尝试获取直播间ID
            user_api = self.config.get('bilibili', {}).get('user_api',
                "https://api.bilibili.com/x/space/acc/info")

            response = requests.get(
                user_api,
                params={'mid': mid},
                timeout=10
            )

            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 0:
                    space_info = data.get('data', {})
                    live_status = space_info.get('live_status', 0)
                    room_id = space_info.get('live_room', {}).get('roomid', 0)

                    if live_status == 1 and room_id > 0:
                        # 获取详细的直播间信息
                        live_info_response = requests.get(
                            self.live_api,
                            params={'roomid': room_id},
                            timeout=10
                        )

                        if live_info_response.status_code == 200:
                            live_data = live_info_response.json()
                            if live_data.get('code') == 0:
                                return live_data.get('data', {})

            return None

        except Exception as e:
            logger.error(f"获取直播间信息失败: {e}")
            return None

    def _start_live_recording(self, up_id: int, name: str, title: str,
                             room_id: int, viewer_count: int = 0):
        """开始直播录制"""
        try:
            # 记录直播开始
            start_time = datetime.now()
            live_id = self.database.add_live(
                up_id=up_id,
                title=title,
                start_time=start_time,
                viewer_count=viewer_count,
                status='live'
            )

            if not live_id:
                logger.error("无法创建直播记录")
                return

            logger.info(f"开始录制直播: ID={live_id}, UP主={name}, 标题={title}")

            # 获取直播间链接
            room_url = f"https://live.bilibili.com/{room_id}"

            # 保存直播信息
            live_info = {
                'live_id': live_id,
                'up_id': up_id,
                'up_name': name,
                'title': title,
                'room_id': room_id,
                'room_url': room_url,
                'start_time': start_time.isoformat(),
                'viewer_count': viewer_count
            }

            self.file_handler.save_live_info(name, live_info)

            # 启动音频录制线程
            if self.auto_record:
                recording_thread = threading.Thread(
                    target=self._record_audio,
                    args=(live_id, name, title, room_url, start_time)
                )
                recording_thread.daemon = True
                recording_thread.start()

            # 存储活跃直播信息
            self.active_lives[up_id] = {
                'live_id': live_id,
                'up_name': name,
                'title': title,
                'room_id': room_id,
                'room_url': room_url,
                'start_time': start_time,
                'viewer_count': viewer_count,
                'recording_thread': None,
                'last_check': datetime.now()
            }

        except Exception as e:
            logger.error(f"开始直播录制失败: {e}")

    def _record_audio(self, live_id: int, up_name: str, title: str,
                     room_url: str, start_time: datetime):
        """录制直播音频"""
        try:
            # 构建文件路径
            date_str = start_time.strftime("%Y-%m-%d")
            output_dir = self.file_handler.recordings_dir / up_name / date_str
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f"{live_id}.{self.audio_format}"

            logger.info(f"开始录制音频: {output_path}")

            # 使用ffmpeg拉取直播流
            cmd = [
                'ffmpeg',
                '-i', room_url,
                '-vn',  # 不录制视频
                '-acodec', 'aac',
                '-ar', '44100',
                '-ac', '1',  # 单声道
                '-b:a', '128k',
                '-y',  # 覆盖输出文件
                str(output_path)
            ]

            process = ffmpeg.run(cmd, capture_stdout=True, capture_stderr=True)

            if process.returncode == 0:
                logger.info(f"音频录制完成: {output_path}")
            else:
                logger.error(f"音频录制失败: returncode={process.returncode}")

        except Exception as e:
            logger.error(f"录制音频时发生错误: {e}")

    def _stop_live_recording(self, up_id: int):
        """停止直播录制"""
        try:
            if up_id not in self.active_lives:
                return

            live_info = self.active_lives[up_id]
            live_id = live_info['live_id']
            end_time = datetime.now()
            start_time = live_info['start_time']

            duration = int((end_time - start_time).total_seconds())

            logger.info(f"结束直播录制: ID={live_id}, 时长={duration}秒")

            # 更新数据库
            self.database.update_live_end(
                live_id=live_id,
                end_time=end_time,
                duration=duration,
                viewer_count=live_info.get('viewer_count', 0)
            )

            # 清理活跃直播信息
            del self.active_lives[up_id]

        except Exception as e:
            logger.error(f"停止直播录制失败: {e}")

    def _stop_all_active_lives(self):
        """停止所有活跃直播"""
        logger.info(f"停止 {len(self.active_lives)} 个活跃直播")
        for up_id in list(self.active_lives.keys()):
            self._stop_live_recording(up_id)
