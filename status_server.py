"""
简易状态服务器 - 手机可查看转写进度
启动: python status_server.py
访问: http://你的电脑IP:8888
"""
import http.server
import json
import os
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).parent
LOG_DIR = BASE / 'logs'
DATA_DIR = BASE / 'data'

def get_status():
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # 批量转写进度
    batch_log = LOG_DIR / 'batch_transcribe.log'
    batch_info = '未运行'
    if batch_log.exists():
        lines = batch_log.read_text(encoding='utf-8').strip().split('\n')
        recent = [l for l in lines if '完成' in l or '跳过' in l or '转写' in l and '开始' not in l]
        batch_info = f'{len([l for l in recent if "完成" in l])}个完成'
        if recent:
            batch_info += f' | 最新: {recent[-1][:60]}'

    # 视频统计
    video_dirs = list((DATA_DIR / 'video_transcripts').iterdir()) if (DATA_DIR / 'video_transcripts').exists() else []
    video_total = 0
    for d in video_dirs:
        if d.is_dir():
            video_total += len(list(d.glob('*.txt')))

    # 动态统计
    dyn_dirs = list((DATA_DIR / 'dynamics').iterdir()) if (DATA_DIR / 'dynamics').exists() else []
    dyn_total = 0
    for d in dyn_dirs:
        if d.is_dir():
            dyn_total += len([f for f in d.glob('*.txt') if not f.name.startswith('.')])

    # 直播状态
    live_log = LOG_DIR / 'live_monitor.log'
    live_status = '等待直播'
    if live_log.exists():
        last = live_log.read_text(encoding='utf-8').strip().split('\n')[-1] if live_log.stat().st_size > 0 else ''
        if '检测到直播' in last:
            live_status = '直播录制中'
        elif '转写' in last:
            live_status = '转写中'

    return f'''<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>B站工具状态</title>
<style>
body{{font-family:sans-serif;max-width:600px;margin:auto;padding:20px;background:#f5f5f5}}
.card{{background:white;border-radius:12px;padding:16px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,0.1)}}
.green{{color:#4CAF50}} .blue{{color:#2196F3}} .gray{{color:#999}}
h1{{font-size:20px}} h2{{font-size:16px;margin:0 0 8px}}
.status{{font-size:14px;line-height:1.6}}
.footer{{color:#999;font-size:12px;text-align:center;margin-top:20px}}
</style></head><body>
<h1>📊 B站工具状态</h1>
<div class="card">
  <h2>📹 批量视频转写</h2>
  <div class="status">{batch_info}</div>
  <div class="status">已保存: {video_total} 个文件</div>
</div>
<div class="card">
  <h2>📝 动态监控</h2>
  <div class="status">已收集: {dyn_total} 条动态</div>
</div>
<div class="card">
  <h2>🎙️ 直播监控</h2>
  <div class="status">{live_status}</div>
</div>
<div class="card">
  <h2>📂 数据目录</h2>
  <div class="status">
    video_transcripts/ ({video_total} 个)<br>
    dynamics/ ({dyn_total} 条)
  </div>
</div>
<div class="footer">更新: {now} | 自动刷新</div>
<script>setTimeout(()=>location.reload(),30000)</script>
</body></html>'''

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(get_status().encode('utf-8'))
    def log_message(self, *a): pass

if __name__ == '__main__':
    import socket
    hostname = socket.gethostname()
    ip = socket.gethostbyname(hostname)
    port = 8888
    print(f'状态页面启动: http://{ip}:{port}')
    print(f'手机在同一WiFi下访问此地址即可查看')
    print('按 Ctrl+C 停止')
    http.server.HTTPServer(('0.0.0.0', port), Handler).serve_forever()
