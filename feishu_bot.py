"""
飞书机器人集成
- 主动发送消息到群
- 配合邮件桥梁实现双向通信
"""
import requests, json, time, os
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
os.chdir(SCRIPT_DIR)

APP_ID = "YOUR_FEISHU_APP_ID"       # 开放平台 https://open.feishu.cn 创建应用获取
APP_SECRET = "YOUR_FEISHU_APP_SECRET"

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

def send_message(content, receive_id_type='chat_id', receive_id=''):
    """发送消息到群或个人"""
    token = get_token()
    if not token:
        return None
    headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
    body = {
        'receive_id': receive_id,
        'msg_type': 'text',
        'content': json.dumps({'text': content})
    }
    r = requests.post(
        f'https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={receive_id_type}',
        headers=headers, json=body, timeout=10
    )
    return r.json()

def get_group_list():
    """获取群列表（找群ID）"""
    token = get_token()
    if not token:
        return []
    headers = {'Authorization': f'Bearer {token}'}
    r = requests.get('https://open.feishu.cn/open-apis/im/v1/chats', headers=headers, timeout=10)
    return r.json().get('data', {}).get('items', [])

def send_to_group(group_id, text):
    return send_message(text, 'chat_id', group_id)

if __name__ == '__main__':
    # 测试：列出所有群
    groups = get_group_list()
    print(f'找到 {len(groups)} 个群:')
    for g in groups:
        print(f'  {g.get("name")} (chat_id: {g.get("chat_id")})')

    # 发送测试消息
    if groups:
        gid = groups[0]['chat_id']
        r = send_to_group(gid, '🤖 B站工具飞书机器人已上线!\n邮件指令: 发到328720007@qq.com\n主题写 status 查看进度')
        print(f'发送结果: {r}')
