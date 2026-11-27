"""
邮件 + 飞书 双向桥梁
- 自动检查邮箱新邮件（每2分钟）
- 识别指令并执行
- 结果发送到飞书群

使用前需配置邮箱和飞书webhook
"""
import os, sys, time, json, subprocess, imaplib, email, smtplib
from email.header import decode_header
from email.mime.text import MIMEText
from datetime import datetime
from pathlib import Path
import requests

SCRIPT_DIR = Path(__file__).parent
os.chdir(SCRIPT_DIR)

# ===== 配置 =====
# 你把这些填上即可
EMAIL_ACCOUNT = "your_account@qq.com"
EMAIL_PASSWORD = "your_smtp_auth_code"  # QQ邮箱设置-账户-开启SMTP后生成的授权码
IMAP_SERVER = "imap.qq.com"
SMTP_SERVER = "smtp.qq.com"
SMTP_PORT = 465

FEISHU_WEBHOOK = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_WEBHOOK_KEY"

CHECK_INTERVAL = 120  # 每2分钟检查一次
# =================

CHECKED_FILE = Path('_checked_emails.txt')

def load_checked():
    if CHECKED_FILE.exists():
        return set(CHECKED_FILE.read_text().strip().split('\n'))
    return set()

def save_checked(ids):
    CHECKED_FILE.write_text('\n'.join(sorted(ids)))

def send_feishu(text):
    """发送消息到飞书群"""
    if not FEISHU_WEBHOOK:
        return
    try:
        payload = {"msg_type": "text", "content": {"text": text}}
        requests.post(FEISHU_WEBHOOK, json=payload, timeout=10)
    except Exception as e:
        print(f'[飞书] 发送失败: {e}')

def execute_command(cmd):
    """执行指令并返回结果"""
    cmd = cmd.strip().lower()

    if cmd in ['status', '进度', '状态']:
        # 查看批量转写进度
        log_file = LOG_DIR / 'batch_transcribe.log'
        if log_file.exists():
            lines = log_file.read_text(encoding='utf-8').strip().split('\n')
            done = sum(1 for l in lines if '完成]' in l or '跳过]' in l)
            last = lines[-5:] if len(lines) >= 5 else lines
            return f'【进度】已完成 {done} 个视频\n最新:\n' + '\n'.join(last[-5:])

    elif cmd in ['count', '统计']:
        vt = len(list(Path('data/video_transcripts').rglob('*.txt')))
        dyn = len(list(Path('data/dynamics').rglob('*.txt')))
        return f'【统计】\n视频转写: {vt} 个文件\n动态监控: {dyn} 条记录'

    elif cmd in ['ls', '目录']:
        result = []
        for d in ['data/video_transcripts', 'data/dynamics', 'data/transcripts']:
            p = Path(d)
            if p.exists():
                dirs = [str(x.name) for x in p.iterdir() if x.is_dir()]
                result.append(f'{d}/: {", ".join(dirs)}')
        return '\n'.join(result) if result else '(空)'

    elif cmd.startswith('help') or cmd in ['帮助', '?']:
        return '''可用指令:
status/进度/状态 - 查看转写进度
count/统计 - 查看文件数量
ls/目录 - 查看数据目录
help/帮助 - 显示本帮助'''

    else:
        return f'收到指令: {cmd}\n可用指令: help, status, count, ls'

def check_email():
    """检查新邮件并处理"""
    try:
        checked = load_checked()
        mail = imaplib.IMAP4_SSL(IMAP_SERVER)
        mail.login(EMAIL_ACCOUNT, EMAIL_PASSWORD)
        mail.select('INBOX')

        status, messages = mail.search(None, 'UNSEEN')
        if status != 'OK':
            mail.logout()
            return

        msg_ids = messages[0].split() if messages[0] else []
        for mid in msg_ids[-5:]:  # 最多处理最近5封
            mid_str = mid.decode()
            if mid_str in checked:
                continue

            status, data = mail.fetch(mid, '(RFC822)')
            if status != 'OK':
                continue

            msg = email.message_from_bytes(data[0][1])
            subject = decode_header(msg['Subject'])[0][0]
            if isinstance(subject, bytes):
                subject = subject.decode()

            # 提取正文
            body = ''
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == 'text/plain':
                        body = part.get_payload(decode=True).decode()
                        break
            else:
                body = msg.get_payload(decode=True).decode()

            subject_clean = subject.strip().lower()
            body_clean = body.strip()[:200]

            # 指令来源：主题或正文
            cmd = subject_clean if subject_clean in ['status','count','ls','help','进度','统计','目录','帮助'] else body_clean

            print(f'[邮件] 收到: {subject_clean}')
            result = execute_command(cmd)
            checked.add(mid_str)

            # 回复邮件
            reply = MIMEText(result, 'plain', 'utf-8')
            reply['Subject'] = f'Re: {subject}'
            reply['From'] = EMAIL_ACCOUNT
            reply['To'] = msg['From']
            with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT) as smtp:
                smtp.login(EMAIL_ACCOUNT, EMAIL_PASSWORD)
                smtp.send_message(reply)

            # 也发飞书
            send_feishu(f'📬 收到指令: {cmd}\n{result}')

        save_checked(checked)
        mail.logout()

    except Exception as e:
        print(f'[邮件] 检查失败: {e}')

if __name__ == '__main__':
    LOG_DIR = Path('./logs')
    LOG_DIR.mkdir(exist_ok=True)

    print('邮件桥梁启动')
    print(f'邮箱: {EMAIL_ACCOUNT}')
    print(f'飞书: {"已配置" if FEISHU_WEBHOOK else "未配置"}')
    print(f'检查间隔: {CHECK_INTERVAL}秒')

    while True:
        check_email()
        time.sleep(CHECK_INTERVAL)
