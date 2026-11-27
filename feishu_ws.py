"""
飞书机器人 (直接WebSocket)
"""
import json, time, asyncio, requests
from pathlib import Path
import os
os.chdir(Path(__file__).parent)

APP_ID = "YOUR_FEISHU_APP_ID"       # 开放平台 https://open.feishu.cn 创建应用获取
APP_SECRET = "YOUR_FEISHU_APP_SECRET"
GROUP_ID = "oc_afaf74a51d851b6505d541b670e5568d"

def get_token():
    r = requests.post('https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal',
        json={'app_id': APP_ID, 'app_secret': APP_SECRET}, timeout=10)
    return r.json().get('tenant_access_token', '')

def send_msg(text):
    t = get_token()
    if not t: return
    headers = {'Authorization': f'Bearer {t}', 'Content-Type': 'application/json'}
    body = {'receive_id': GROUP_ID, 'msg_type': 'text', 'content': json.dumps({'text': text})}
    requests.post('https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id',
        headers=headers, json=body, timeout=10)

async def main():
    print('飞书机器人启动...')
    # 发测试消息
    send_msg('飞书机器人已连接!\n在群里 @我 发消息即可')
    print('测试消息已发送，请查看飞书群')

    # 用WebSocket接收消息
    import websockets
    token = get_token()
    async with websockets.connect(
        'wss://open.feishu.cn/ws/events/v1?token=' + token,
        ping_interval=30
    ) as ws:
        print('WebSocket已连接，等待消息...')
        async for msg in ws:
            data = json.loads(msg)
            # 处理心跳
            if data.get('type') == 'heartbeat':
                await ws.send(json.dumps({'type': 'heartbeat_ack'}))
                continue
            # 处理消息事件
            event = data.get('event', {})
            msg_data = event.get('message', {})
            if msg_data.get('message_type') == 'text':
                content = json.loads(msg_data.get('content', '{}'))
                text = content.get('text', '').replace('@_user_1', '').strip()
                if text:
                    cmd = text.lower()
                    if cmd in ['status', '进度']:
                        log = Path('logs/batch_transcribe.log')
                        txt = '暂无数据'
                        if log.exists():
                            lines = log.read_text('utf-8').strip().split('\n')
                            done = sum(1 for l in lines if '完成]' in l or '跳过]' in l)
                            txt = f'已完成 {done} 个\n' + '\n'.join(lines[-3:])
                        send_msg(f'[进度] {txt}')
                    elif cmd in ['count', '统计']:
                        vt = sum(1 for f in Path('data/video_transcripts').rglob('*.txt'))
                        dyn = sum(1 for f in Path('data/dynamics').rglob('*.txt') if not f.name.startswith('.'))
                        send_msg(f'[统计]\n视频: {vt}\n动态: {dyn}')
                    else:
                        # 复杂指令存文件
                        Path('_cmd.txt').write_text(cmd)
                        send_msg(f'收到: {text}')

if __name__ == '__main__':
    asyncio.run(main())
