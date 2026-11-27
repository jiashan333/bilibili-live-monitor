"""
飞书Webhook服务器 - 接收飞书群聊消息
监听 8889 端口，通过 localhost.run 暴露到公网
"""
import json, os, sys, time, requests
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
os.chdir(SCRIPT_DIR)

APP_ID = "YOUR_FEISHU_APP_ID"       # 开放平台 https://open.feishu.cn 创建应用获取
APP_SECRET = "YOUR_FEISHU_APP_SECRET"
GROUP_CHAT_ID = "oc_afaf74a51d851b6505d541b670e5568d"

_token = None
_token_expire = 0

def get_token():
    global _token, _token_expire
    if time.time() < _token_expire:
        return _token
    r = requests.post('https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal',
        json={'app_id': APP_ID, 'app_secret': APP_SECRET}, timeout=10)
    data = r.json()
    if data.get('code') == 0:
        _token = data['tenant_access_token']
        _token_expire = time.time() + data.get('expire', 7200) - 60
        return _token
    return None

def send_to_group(text):
    token = get_token()
    if not token:
        return
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    body = {
        'receive_id': GROUP_CHAT_ID,
        'msg_type': 'text',
        'content': json.dumps({'text': text})
    }
    requests.post('https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id',
        headers=headers, json=body, timeout=10)

def handle_command(cmd):
    """处理指令"""
    cmd = cmd.strip().lower()
    if cmd in ['status', '进度', '状态']:
        log_file = Path('logs/batch_transcribe.log')
        if log_file.exists():
            lines = log_file.read_text('utf-8').strip().split('\n')
            done = sum(1 for l in lines if '完成]' in l or '跳过]' in l)
            last = '\n'.join(lines[-3:])
            return f'[进度] 已完成 {done} 个\n最近:\n{last}'
        return '[进度] 无数据'
    elif cmd in ['count', '统计']:
        vt = sum(1 for f in Path('data/video_transcripts').rglob('*.txt') if f.is_file())
        dyn = sum(1 for f in Path('data/dynamics').rglob('*.txt') if f.is_file() and not f.name.startswith('.'))
        return f'[统计]\n视频转写: {vt} 个\n动态: {dyn} 条'
    elif cmd in ['help', '帮助']:
        return '可用指令:\nstatus - 进度\ncount - 统计\nhelp - 帮助'
    else:
        return f'收到: {cmd}\n可用: status / count / help'

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        """飞书验证URL用"""
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        # 返回飞书要求的挑战验证
        query = self.path
        if 'challenge' in query:
            self.wfile.write(json.dumps({'challenge': 'ok'}).encode())
        else:
            self.wfile.write(json.dumps({'msg': 'B站工具飞书桥'}).encode())

    def do_POST(self):
        """接收飞书事件推送"""
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length).decode('utf-8')

        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'code': 0}).encode())

        try:
            data = json.loads(body)
            # 飞书事件回调格式
            if data.get('type') == 'url_verification':
                challenge = data.get('challenge', '')
                # Already sent 200 above, need to respond with challenge
                return

            # 处理消息事件
            event = data.get('event', {})
            msg_type = event.get('message', {}).get('message_type', '')
            content_str = event.get('message', {}).get('content', '{}')
            sender = event.get('sender', {}).get('sender_id', {}).get('open_id', '')

            if msg_type == 'text':
                content = json.loads(content_str)
                text = content.get('text', '').replace('@_user_1', '').strip()
                if text:
                    result = handle_command(text)
                    send_to_group(result)
        except:
            pass

    def log_message(self, *a):
        pass

if __name__ == '__main__':
    port = 8889
    print(f'飞书Webhook服务器启动在端口 {port}')
    print(f'公网地址: https://fc8b27f932b1f4.lhr.life')
    print(f'请在飞书开发者后台配置事件回调地址为此URL')
    print('按 Ctrl+C 停止')
    HTTPServer(('0.0.0.0', port), Handler).serve_forever()
