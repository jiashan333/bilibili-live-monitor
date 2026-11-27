"""
飞书机器人 (长连接 v4)
"""
import os, json, time
from pathlib import Path
SCRIPT_DIR = Path(__file__).parent
os.chdir(SCRIPT_DIR)

APP_ID = "YOUR_FEISHU_APP_ID"       # 开放平台 https://open.feishu.cn 创建应用获取
APP_SECRET = "YOUR_FEISHU_APP_SECRET"
GROUP_ID = "oc_afaf74a51d851b6505d541b670e5568d"

import requests

def get_token():
    r = requests.post('https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal',
        json={'app_id': APP_ID, 'app_secret': APP_SECRET}, timeout=10)
    return r.json().get('tenant_access_token', '')

def send_msg(text):
    t = get_token()
    if not t: return
    h = {'Authorization': f'Bearer {t}', 'Content-Type': 'application/json'}
    b = {'receive_id': GROUP_ID, 'msg_type': 'text', 'content': json.dumps({'text': text})}
    requests.post('https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id', headers=h, json=b, timeout=10)

def handle(text):
    cmd = text.strip().lower()
    # 保存用户消息到日志（带时间戳）
    from datetime import datetime as dt
    ts = dt.now().strftime('%Y-%m-%d %H:%M:%S')
    msg_log = Path('logs/feishu_messages.log')
    with open(msg_log, 'a', encoding='utf-8') as f:
        f.write(f'[{ts}] {text}\n{"-"*40}\n')
    # 记录最新消息到 _cmd.txt（方便Claude读取）
    Path('_cmd.txt').write_text(text, encoding='utf-8')

    if cmd in ['status', '进度']:
        log = Path('logs/batch_transcribe.log')
        if log.exists():
            lines = log.read_text('utf-8').strip().split('\n')
            done = sum(1 for l in lines if '完成]' in l or '跳过]' in l)
            last = '\n'.join(lines[-3:])
            return f'[进度] 已完成 {done} 个\n{last}'
        return '[进度] 暂无'
    elif cmd in ['count', '统计']:
        vt = sum(1 for f in Path('data/video_transcripts').rglob('*.txt'))
        dyn = sum(1 for f in Path('data/dynamics').rglob('*.txt') if not f.name.startswith('.'))
        return f'[统计]\n视频: {vt}个\n动态: {dyn}条'
    else:
        return f'收到 ({len(text)}字): {text[:50]}...'

from lark_oapi.ws import Client as WSClient
from lark_oapi import EventDispatcherHandler

def on_message(data):
    try:
        event = data.event
        msg = event.message
        if msg.message_type == 'text':
            content = json.loads(msg.content)
            text = content.get('text', '').replace('@_user_1', '').strip()
            if text:
                reply = handle(text)
                send_msg(reply)
    except Exception as e:
        print(f'[错误] {e}')

handler = (EventDispatcherHandler.builder('', '')
    .register_p2_im_message_receive_v1(on_message)
    .build())

import threading

def reply_checker():
    """定时检查Claude的回复并发送到飞书"""
    sent = set()
    while True:
        reply_file = Path('_cmd_reply.txt')
        if reply_file.exists():
            content = reply_file.read_text('utf-8').strip()
            if content and content not in sent:
                send_msg(content)
                sent.add(content)
        time.sleep(10)

threading.Thread(target=reply_checker, daemon=True).start()

client = WSClient(app_id=APP_ID, app_secret=APP_SECRET, event_handler=handler)
print('飞书机器人(长连接)启动...')
send_msg('飞书机器人已连接! 群内 @我 即可对话')
client.start()
