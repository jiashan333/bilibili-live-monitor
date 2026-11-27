"""
简化版监控 - 只检查动态，不需要持续运行
"""
import yaml
import time
import logging
from datetime import datetime

from storage.database import Database
from storage.file_handler import FileHandler
from monitor.up_manager import UpManager
from monitor.dynamic_monitor import DynamicMonitor

logger = logging.getLogger(__name__)


def main():
    """主函数"""
    print("=" * 60)
    print("B站动态监控 - 简化版")
    print("=" * 60)

    # 加载配置
    with open('config/config.yaml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # 初始化组件
    database = Database(config['database']['path'])
    file_handler = FileHandler(base_dir='./data')
    up_manager = UpManager(config, database)
    dynamic_monitor = DynamicMonitor(config, database, file_handler)

    # 执行一次检查
    print("\n开始检查动态...")
    dynamic_monitor.check_dynamics()

    # 显示统计信息
    stats = database.get_statistics()
    print("\n" + "=" * 60)
    print("统计信息:")
    print("=" * 60)
    print(f"UP主数量: {stats.get('total_upmasters', 0)}")
    print(f"动态总数: {stats.get('total_dynamics', 0)}")
    print(f"直播记录: {stats.get('total_lives', 0)}")
    print(f"正在直播: {stats.get('active_lives', 0)}")

    # 显示最近动态
    if stats.get('total_dynamics', 0) > 0:
        print("\n最近动态:")
        upmasters = up_manager.get_upmasters()
        for upmaster in upmasters:
            dynamics = database.get_last_dynamics(upmaster['id'], limit=5)
            if dynamics:
                print(f"\n{upmaster['name']}:")
                for dynamic in dynamics[:3]:  # 显示最新3条
                    time_str = dynamic['publish_time'].strftime('%Y-%m-%d %H:%M')
                    print(f"  [{time_str}] {dynamic.get('title', '无标题')}")

    print("\n" + "=" * 60)
    print("检查完成！")
    print("=" * 60)

    database.close()


if __name__ == '__main__':
    main()
