"""
B站直播监控与语音转文字工具主程序
"""
import logging
import sys
import yaml
from pathlib import Path
from datetime import datetime
import threading
import signal
import time

from apscheduler.schedulers.background import BackgroundScheduler

from .storage.database import Database
from .storage.file_handler import FileHandler
from .monitor.up_manager import UpManager
from .monitor.dynamic_monitor import DynamicMonitor
from .monitor.live_monitor import LiveMonitor
from .asr.asr_service import ASRManager


def setup_logging(config: dict):
    """配置日志"""
    log_config = config.get('logging', {})
    log_level = getattr(logging, log_config.get('level', 'INFO'))
    log_file = log_config.get('file', 'logs/app.log')

    # 创建日志目录
    log_path = Path(log_file).parent
    log_path.mkdir(parents=True, exist_ok=True)

    # 配置日志格式
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )

    return logging.getLogger(__name__)


def load_config(config_path: str = None) -> dict:
    """加载配置文件"""
    if not config_path:
        config_path = Path(__file__).parent.parent / 'config' / 'config.yaml'

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    return config


def initialize_components(config: dict, logger):
    """初始化所有组件"""
    logger.info("=" * 50)
    logger.info("初始化系统组件...")
    logger.info("=" * 50)

    # 初始化数据库
    db_path = config.get('database', {}).get('path', './data/db/bilibili_monitor.db')
    database = Database(db_path)
    logger.info(f"数据库初始化完成: {db_path}")

    # 初始化文件处理器
    storage_config = config.get('storage', {})
    file_handler = FileHandler(base_dir=Path(storage_config.get('recordings_dir', './data')))
    logger.info("文件存储初始化完成")

    # 初始化UP主管理器
    up_manager = UpManager(config, database)
    logger.info(f"UP主管理器初始化完成, 加载了 {len(up_manager.upmasters)} 个UP主")

    # 初始化ASR服务
    try:
        asr_config = config.get('asr', {})
        asr_manager = ASRManager(asr_config)
        logger.info(f"ASR服务初始化完成: {asr_manager.get_service_info()}")
    except Exception as e:
        logger.error(f"ASR服务初始化失败: {e}")
        asr_manager = None

    # 初始化监控器
    dynamic_monitor = DynamicMonitor(config, database, file_handler)
    logger.info("动态监控器初始化完成")

    live_monitor = LiveMonitor(config, database, file_handler, asr_manager)
    logger.info("直播监控器初始化完成")

    return {
        'database': database,
        'file_handler': file_handler,
        'up_manager': up_manager,
        'asr_manager': asr_manager,
        'dynamic_monitor': dynamic_monitor,
        'live_monitor': live_monitor
    }


def print_statistics(logger, database):
    """打印统计数据"""
    stats = database.get_statistics()
    logger.info("=" * 50)
    logger.info("当前统计数据:")
    logger.info(f"  - UP主数量: {stats.get('total_upmasters', 0)}")
    logger.info(f"  - 动态总数: {stats.get('total_dynamics', 0)}")
    logger.info(f"  - 直播记录: {stats.get('total_lives', 0)}")
    logger.info(f"  - 正在直播: {stats.get('active_lives', 0)}")
    logger.info("=" * 50)


def main():
    """主函数"""
    # 加载配置
    config = load_config()
    logger = setup_logging(config)

    logger.info("=" * 50)
    logger.info("B站直播监控与语音转文字工具")
    logger.info(f"启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 50)

    # 初始化组件
    try:
        components = initialize_components(config, logger)
    except Exception as e:
        logger.error(f"初始化组件失败: {e}")
        return 1

    # 打印统计信息
    print_statistics(logger, components['database'])

    # 设置信号处理
    stop_event = threading.Event()

    def signal_handler(signum, frame):
        logger.info(f"收到信号 {signum}, 准备关闭...")
        stop_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # 创建定时任务调度器
    scheduler = BackgroundScheduler()
    scheduler.start()

    # 添加统计信息定时任务（每小时）
    scheduler.add_job(
        lambda: print_statistics(logger, components['database']),
        'interval',
        hours=1
    )

    logger.info("定时任务调度器启动")

    # 启动监控线程
    dynamic_thread = threading.Thread(
        target=components['dynamic_monitor'].start,
        daemon=True,
        name='DynamicMonitor'
    )
    dynamic_thread.start()
    logger.info("动态监控线程已启动")

    live_thread = threading.Thread(
        target=components['live_monitor'].start,
        daemon=True,
        name='LiveMonitor'
    )
    live_thread.start()
    logger.info("直播监控线程已启动")

    logger.info("=" * 50)
    logger.info("所有服务已启动, 开始监控...")
    logger.info("按 Ctrl+C 停止服务")
    logger.info("=" * 50)

    # 等待停止信号
    try:
        while not stop_event.is_set():
            time.sleep(1)
    except Exception as e:
        logger.error(f"运行时错误: {e}")
    finally:
        logger.info("正在停止服务...")
        scheduler.shutdown()
        components['live_monitor'].stop()
        components['database'].close()
        logger.info("服务已停止")

    return 0


if __name__ == '__main__':
    import time
    sys.exit(main())
