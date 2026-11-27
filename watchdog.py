"""
服务守护进程 - 每60秒检查服务状态，崩溃自动重启
以 pythonw watchdog.py 方式运行
"""
import os, sys, time, subprocess, logging
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).parent
os.chdir(BASE)

# 设置模型缓存到D盘（避免占用C盘空间）
os.environ.setdefault('XDG_CACHE_HOME', str(BASE / '.cache'))

LOG_DIR = Path('./logs')
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.FileHandler(LOG_DIR/'watchdog.log', encoding='utf-8')]
)
logger = logging.getLogger(__name__)

SERVICES = [
    {'name': '动态监控', 'script': 'monitor_dynamics.py'},
    {'name': '直播监控', 'script': 'live_monitor.py'},
    {'name': '批量转写', 'script': 'batch_transcribe.py'},
    {'name': '飞书机器人', 'script': 'feishu_bot_lc.py'},
]

def is_running(script_name):
    """检查脚本是否在运行（精确匹配pythonw进程）"""
    try:
        r = subprocess.run(
            ['wmic', 'process', 'where', "name='pythonw.exe'", 'get', 'commandline'],
            capture_output=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        # 处理GBK编码（Windows中文系统）
        try:
            out = r.stdout.decode('gbk')
        except:
            out = r.stdout.decode('utf-8', errors='replace')
        return script_name in out
    except:
        return False

def start_service(script_name):
    """启动服务（WMIC创建进程，100%无窗口）"""
    try:
        PYW = r'C:\\Users\\Administrator\\AppData\\Local\\Python\\pythoncore-3.14-64\\pythonw.exe'
        script_path = str(BASE / script_name)
        subprocess.run(['wmic', 'process', 'call', 'create', f'{PYW} {script_path}'],
                       capture_output=True, timeout=15,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        return True
    except Exception as e:
        logger.error(f'启动失败 {script_name}: {e}')
        return False

def main():
    logger.info('守护进程启动')

    # 先启动所有服务
    for svc in SERVICES:
        if not is_running(svc['script']):
            start_service(svc['script'])
            time.sleep(2)  # 等进程注册到WMI
            logger.info(f'已启动 {svc["name"]}')

    # 等所有服务稳定再开始巡检
    time.sleep(5)

    # 每60秒检查
    while True:
        for svc in SERVICES:
            running = is_running(svc['script'])
            if not running:
                # 二次确认，避免WMI延迟误判
                time.sleep(2)
                if not is_running(svc['script']):
                    logger.warning(f'{svc["name"]} 已停止，正在重启...')
                    start_service(svc['script'])
            else:
                logger.debug(f'{svc["name"]} 运行正常')
        time.sleep(60)

if __name__ == '__main__':
    main()
