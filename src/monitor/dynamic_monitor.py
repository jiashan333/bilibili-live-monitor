"""
动态监控模块
定期检查UP主的新动态
"""
import time
import requests
import hashlib
import json
import logging
from datetime import datetime
from typing import List, Dict, Optional
from pathlib import Path

from ..storage.database import Database
from ..storage.file_handler import FileHandler

logger = logging.getLogger(__name__)


class DynamicMonitor:
    """动态监控器"""

    def __init__(self, config: Dict[str, Any], database: Database,
                file_handler: FileHandler):
        self.config = config
        self.database = database
        self.file_handler = file_handler

        # B站API配置
        self.dynamics_api = config.get('bilibili', {}).get('user_dynamics',
            "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space")
        self.api_url = config.get('bilibili', {}).get('api_url',
            "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/all")
        self.request_delay = config.get('bilibili', {}).get('request_delay', 2)

        # 检查间隔
        self.check_interval = config.get('monitoring', {}).get('check_interval', 300)

        logger.info("动态监控器初始化完成")

    def start(self):
        """启动动态监控"""
        logger.info("启动动态监控服务")
        try:
            while True:
                self.check_dynamics()
                time.sleep(self.check_interval)
        except KeyboardInterrupt:
            logger.info("动态监控服务停止")

    def check_dynamics(self):
        """检查所有UP主的动态"""
        try:
            upmasters = self.database.get_upmasters(status='active')
            if not upmasters:
                logger.debug("没有活跃的UP主")
                return

            for upmaster in upmasters:
                self._check_single_upmaster(upmaster)

            # 清理超过30天的动态数据
            self._cleanup_old_dynamics()

        except Exception as e:
            logger.error(f"检查动态失败: {e}")

    def _check_single_upmaster(self, upmaster: Dict):
        """检查单个UP主的动态"""
        try:
            mid = upmaster['mid']
            up_id = upmaster['id']
            name = upmaster['name']

            logger.debug(f"检查UP主 {name} 的动态")

            # 获取UP主动态列表
            dynamics = self._get_upmaster_dynamics(mid)

            if not dynamics:
                logger.debug(f"UP主 {name} 没有动态")
                return

            # 处理每条动态
            dynamics_data = []
            for dynamic in dynamics:
                self._process_single_dynamic(up_id, dynamic, dynamics_data)

            # 保存所有动态
            if dynamics_data:
                self._save_dynamics(name, dynamics_data)

        except Exception as e:
            logger.error(f"检查UP主 {upmaster.get('name')} 动态失败: {e}")

    def _get_upmaster_dynamics(self, mid: int) -> List[Dict]:
        """获取UP主动态列表"""
        try:
            params = {
                'host_mid': mid,
                'offset': '',
                'timezone': '8'
            }

            response = requests.get(
                self.dynamics_api,
                params=params,
                timeout=10
            )

            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 0:
                    # 获取动态列表
                    result = data.get('data', {})
                    items = result.get('items', [])

                    # 解析动态内容
                    dynamics = []
                    for item in items:
                        dynamic = self._parse_dynamic_item(item)
                        if dynamic:
                            dynamics.append(dynamic)

                    return dynamics
                else:
                    logger.warning(f"获取动态失败: code={data.get('code')}, message={data.get('message')}")

            return []

        except Exception as e:
            logger.error(f"获取UP主动态失败: {e}")
            return []

    def _parse_dynamic_item(self, item: Dict) -> Optional[Dict]:
        """解析动态条目"""
        try:
            type = item.get('type', 'unknown')
            card = item.get('card', {})
            desc = item.get('desc', {})

            if type == 'DYNAMIC_TYPE_AV':
                # 视频/图文动态
                dynamic_type = 'video'
                title = card.get('title', '')
                content = card.get('description', '')
                cover_url = card.get('pic', '')
                url = card.get('page', {}).get('url', '')

                # 移除描述中的换行和多余空格
                content = content.replace('\n', ' ').strip()

            elif type == 'DYNAMIC_TYPE_DRAW':
                # 图文动态
                dynamic_type = 'image'
                title = card.get('title', '')
                content = card.get('desc', '')
                cover_url = card.get('cover', '')
                url = card.get('page', {}).get('url', '')
                content = content.replace('\n', ' ').strip()

            elif type == 'DYNAMIC_TYPE_FORWARD':
                # 转发动态
                dynamic_type = 'forward'
                content = desc.get('text', '')
                cover_url = card.get('pic', '')

            elif type == 'DYNAMIC_TYPE_NORMAL':
                # 普通动态
                dynamic_type = 'normal'
                content = desc.get('text', '')
                cover_url = ''

            else:
                logger.warning(f"未知的动态类型: {type}")
                return None

            # 计算内容哈希值
            content_text = f"{dynamic_type}:{content}:{type}"
            content_hash = hashlib.md5(content_text.encode('utf-8')).hexdigest()

            # 获取发布时间
            publish_time_str = desc.get('pub_ts', '')
            publish_time = datetime.fromtimestamp(int(publish_time_str)) if publish_time_str else datetime.now()

            # 构建动态信息
            return {
                'type': dynamic_type,
                'title': title,
                'content': content,
                'content_hash': content_hash,
                'cover_url': cover_url,
                'url': url,
                'publish_time': publish_time,
                'raw_item': item
            }

        except Exception as e:
            logger.error(f"解析动态条目失败: {e}")
            return None

    def _process_single_dynamic(self, up_id: int, dynamic: Dict, dynamics_data: List):
        """处理单个动态"""
        try:
            dynamic_type = dynamic.get('type', 'unknown')
            content_hash = dynamic.get('content_hash', '')

            # 检查动态是否已存在
            if self.database.has_dynamic(up_id, dynamic_type, content_hash):
                logger.debug(f"动态已存在: type={dynamic_type}, hash={content_hash[:8]}")
                return

            # 添加到数据库
            title = dynamic.get('title', '')
            content = dynamic.get('content', '')
            cover_url = dynamic.get('cover_url', '')
            url = dynamic.get('url', '')
            publish_time = dynamic.get('publish_time')

            dynamic_id = self.database.add_dynamic(
                up_id=up_id,
                title=title,
                content=content,
                dynamic_type=dynamic_type,
                cover_url=cover_url,
                url=url,
                publish_time=publish_time
            )

            if dynamic_id:
                # 添加到动态列表
                dynamics_data.append(dynamic)
                logger.info(f"添加新动态: ID={dynamic_id}, Type={dynamic_type}")

        except Exception as e:
            logger.error(f"处理动态失败: {e}")

    def _save_dynamics(self, up_name: str, dynamics: List[Dict]):
        """保存所有动态"""
        try:
            # 过滤掉已存在的动态（在处理过程中已经过滤，这里直接保存）
            if not dynamics:
                return

            # 获取最近的动态（包括已存在的）
            up_id = self.database.get_upmaster_by_mid(
                next((up['mid'] for up in self.database.get_upmasters()
                     if up['name'] == up_name), None)
            )

            if not up_id:
                logger.error(f"找不到UP主: {up_name}")
                return

            all_dynamics = self.database.get_last_dynamics(up_id, limit=100)

            # 保存到文件
            file_path = self.file_handler.save_all_dynamics(up_name, all_dynamics)
            logger.info(f"保存动态文件: {file_path}")

        except Exception as e:
            logger.error(f"保存动态失败: {e}")

    def _cleanup_old_dynamics(self):
        """清理旧动态数据"""
        try:
            # 获取所有动态的发布时间
            rows = self.database.get_lives(status=None, limit=1000)

            if rows:
                oldest_time = min(
                    datetime.fromisoformat(row.get('publish_time', row.get('created_at', '')))
                    for row in rows
                )

                # 删除30天前的动态
                days_to_remove = 30
                cutoff_time = datetime.now().timestamp() - (days_to_remove * 86400)

                if oldest_time.timestamp() < cutoff_time:
                    deleted = self.database.clear_old_records(days=days_to_remove)
                    logger.info(f"清理旧动态: 删除{deleted.get('dynamics', 0)}条")

        except Exception as e:
            logger.error(f"清理旧动态失败: {e}")
