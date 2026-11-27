"""
UP主管理模块
管理监控的UP主列表
"""
import logging
from typing import List, Dict, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class UpManager:
    """UP主管理器"""

    def __init__(self, config: Dict[str, any], database=None):
        self.config = config
        self.database = database
        self.upmasters = self._load_upmasters()

        logger.info(f"UP主管理器初始化完成, 加载了 {len(self.upmasters)} 个UP主")

    def _load_upmasters(self) -> List[Dict]:
        """从配置文件加载UP主列表"""
        upmasters_config = self.config.get('monitoring', {}).get('upmasters', [])
        upmasters = []

        for upmaster in upmasters_config:
            name = upmaster.get('name')
            mid = upmaster.get('mid')

            if name and mid:
                upmasters.append({'name': name, 'mid': mid})

        return upmasters

    def add_upmaster(self, name: str, mid: int) -> bool:
        """添加UP主"""
        try:
            # 检查是否已存在
            for upmaster in self.upmasters:
                if upmaster['name'] == name or upmaster['mid'] == mid:
                    logger.warning(f"UP主已存在: {name} (mid: {mid})")
                    return False

            # 添加到配置
            self.upmasters.append({'name': name, 'mid': mid})
            self._save_upmasters()

            logger.info(f"添加UP主: {name} (mid: {mid})")
            return True

        except Exception as e:
            logger.error(f"添加UP主失败: {e}")
            return False

    def remove_upmaster(self, name: str) -> bool:
        """移除UP主"""
        try:
            original_count = len(self.upmasters)
            self.upmasters = [up for up in self.upmasters if up['name'] != name]

            if len(self.upmasters) < original_count:
                self._save_upmasters()
                logger.info(f"移除UP主: {name}")
                return True
            else:
                logger.warning(f"未找到UP主: {name}")
                return False

        except Exception as e:
            logger.error(f"移除UP主失败: {e}")
            return False

    def get_upmasters(self) -> List[Dict]:
        """获取所有UP主"""
        return self.upmasters

    def get_upmaster(self, name: str) -> Optional[Dict]:
        """获取指定UP主"""
        for upmaster in self.upmasters:
            if upmaster['name'] == name:
                return upmaster
        return None

    def contains(self, name: str) -> bool:
        """检查UP主是否在列表中"""
        return any(up['name'] == name for up in self.upmasters)

    def save_to_file(self, file_path: str = None):
        """保存UP主列表到文件"""
        try:
            if not file_path:
                file_path = Path(__file__).parent.parent.parent / 'config' / 'upmasters.json'

            # 加载现有配置
            config_data = self.config.copy()

            # 更新UP主列表
            if 'monitoring' not in config_data:
                config_data['monitoring'] = {}

            config_data['monitoring']['upmasters'] = self.upmasters

            # 写入文件
            import yaml
            with open(file_path, 'w', encoding='utf-8') as f:
                yaml.dump(config_data, f, allow_unicode=True, default_flow_style=False)

            logger.info(f"UP主列表已保存到: {file_path}")

        except Exception as e:
            logger.error(f"保存UP主列表失败: {e}")

    def _save_upmasters(self):
        """保存UP主列表（内部方法）"""
        if self.database:
            # 保存到数据库
            for upmaster in self.upmasters:
                self.database.add_upmaster(upmaster['name'], upmaster['mid'])

    @classmethod
    def load_from_file(cls, file_path: str) -> 'UpManager':
        """从文件加载UP主列表"""
        try:
            import yaml
            with open(file_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)

            return cls(config)

        except Exception as e:
            logger.error(f"从文件加载UP主列表失败: {e}")
            return cls(config={})
