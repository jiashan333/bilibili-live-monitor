"""
B站工具管理脚本
Usage:
  python manage.py status          - 查看所有任务状态
  python manage.py restart monitor - 重启动态监控
  python manage.py restart live    - 重启直播转写
  python manage.py stop live       - 停止直播转写
  python manage.py transcribe <uid/BV> - 转写视频
"""
import os, sys, json, time
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).parent
LOG_DIR = BASE / 'logs'
DATA_DIR = BASE / 'data'

def cmd_status():
    print('=' * 60)
    print(f'B站工具状态报告 - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print('=' * 60)

    # 检查日志更新时间
    for name, log_file, label in [
        ('monitor_dynamics', 'monitor_dynamics.log', '动态监控'),
        ('live_transcribe', 'transcribe_25638333.log', '直播转写(仙客Cc)'),
        ('video_transcribe', 'transcribe_video.log', '视频转写工具'),
    ]:
        lf = LOG_DIR / log_file
        if lf.exists():
            mtime = datetime.fromtimestamp(lf.stat().st_mtime)
            age = (datetime.now() - mtime).total_seconds()
            age_str = f'{int(age//60)}分{int(age%60)}秒前' if age < 3600 else f'{age/3600:.1f}小时前'
            # 读取最后几行
            lines = lf.read_text(encoding='utf-8').strip().split('\n')
            last = lines[-1] if lines else '(空)'
            print(f'\n[{label}]')
            print(f'  最后更新: {age_str}')
            print(f'  最后日志: {last[:80]}')
        else:
            print(f'\n[{label}] (未启动)')

    # 输出目录统计
    print(f'\n--- 数据目录 ---')
    for d in ['dynamics', 'video_transcripts', 'transcripts']:
        dp = DATA_DIR / d
        if dp.exists():
            files = list(dp.rglob('*'))
            files = [f for f in files if f.is_file() and not f.name.startswith('.')]
            print(f'  {d}/: {len(files)} 个文件')

def cmd_restart(name):
    if name == 'monitor':
        print('重启动态监控...')
        os.system(f'start /B python "{BASE / "monitor_dynamics.py"}"')
    elif name == 'live':
        print('重启直播转写...')
        os.system(f'start /B python "{BASE / "transcribe_full_25638333.py"}"')
    else:
        print(f'未知: {name}')

if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] == 'status':
        cmd_status()
    elif sys.argv[1] == 'restart' and len(sys.argv) > 2:
        cmd_restart(sys.argv[2])
    else:
        print(f'用法: python manage.py [status|restart]')
