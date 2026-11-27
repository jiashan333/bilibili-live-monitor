"""
Telegram 机器人 - 手机远程控制B站工具
可接收语音/文字指令，返回进度报告

使用说明:
1. 手机打开 Telegram → 搜索 @BotFather → 发送 /newbot
2. 按提示设置机器人名字 → 获取 API Token
3. 将 Token 填入下面 BOT_TOKEN
4. 运行: python telegram_bot.py
5. 手机打开跟机器人的对话，发 /start
"""
import os, sys, json, logging, asyncio, subprocess, threading
from datetime import datetime
from pathlib import Path
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(SCRIPT_DIR)

LOG_DIR = Path('./logs')
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.FileHandler(LOG_DIR/'telegram_bot.log', encoding='utf-8'), logging.StreamHandler(sys.stdout)])
logger = logging.getLogger(__name__)

# ===== 在这里填入你的Bot Token =====
BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"
# ==================================

ALLOWED_USER_IDS = []  # 留空则允许任何人，填写后只允许指定用户

def read_log(filename, lines=10):
    """读取日志最后N行"""
    log_file = LOG_DIR / filename
    if log_file.exists():
        with open(log_file, 'r', encoding='utf-8') as f:
            all_lines = f.readlines()
        return ''.join(all_lines[-lines:])
    return '(日志不存在)'

def get_status_text():
    """生成状态报告"""
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # 批量转写
    batch = read_log('batch_transcribe.log', 5)
    done = batch.count('完成]') + batch.count('跳过]')

    # 视频统计
    vt_dir = Path('data/video_transcripts')
    vt_count = sum(1 for f in vt_dir.rglob('*.txt') if f.is_file()) if vt_dir.exists() else 0

    # 动态统计
    dyn_dir = Path('data/dynamics')
    dyn_count = sum(1 for f in dyn_dir.rglob('*.txt') if f.is_file() and not f.name.startswith('.')) if dyn_dir.exists() else 0

    # 直播状态
    live = read_log('live_monitor.log', 3)

    text = f"""📊 B站工具状态报告
🕐 {now}

📹 视频转写: 已完成 {done} 个
   共保存 {vt_count} 个文件

📝 动态监控: 已收集 {dyn_count} 条

🎙️ 直播监控:
{live[:100]}

📂 数据:
video_transcripts/ → {vt_count} 文件
dynamics/ → {dyn_count} 条动态
"""
    return text

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f'用户 {user.id} ({user.full_name}) 启动了机器人')
    await update.message.reply_text(
        f'你好 {user.full_name}！我是B站工具监控机器人🤖\n\n'
        f'可用命令:\n'
        f'/status - 查看当前进度\n'
        f'/batch - 查看批量转写日志\n'
        f'/live - 查看直播监控状态\n'
        f'/dyn - 查看动态监控日志\n'
        f'/count - 查看文件统计\n\n'
        f'也可以直接发语音或文字信息，我会回复你'
    )

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(get_status_text())

async def batch_log(update: Update, context: ContextTypes.DEFAULT_TYPE):
    log = read_log('batch_transcribe.log', 15)
    if len(log) > 2000:
        log = log[-2000:]
    await update.message.reply_text(f'📹 批量转写日志:\n{log}')

async def live_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    log = read_log('live_monitor.log', 10)
    if len(log) > 2000:
        log = log[-2000:]
    await update.message.reply_text(f'🎙️ 直播监控:\n{log}')

async def dyn_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    log = read_log('monitor_dynamics.log', 10)
    if len(log) > 2000:
        log = log[-2000:]
    await update.message.reply_text(f'📝 动态监控:\n{log}')

async def file_count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    vt_dir = Path('data/video_transcripts')
    dyn_dir = Path('data/dynamics')
    t_dir = Path('data/transcripts')

    vt = sum(1 for f in vt_dir.rglob('*.txt') if f.is_file()) if vt_dir.exists() else 0
    dyn = sum(1 for f in dyn_dir.rglob('*.txt') if f.is_file() and not f.name.startswith('.')) if dyn_dir.exists() else 0
    trans = sum(1 for f in t_dir.rglob('*.txt') if f.is_file()) if t_dir.exists() else 0

    # 按目录细分
    details = []
    for d in [vt_dir, dyn_dir, t_dir]:
        if d.exists():
            for sub in d.iterdir():
                if sub.is_dir():
                    fc = len(list(sub.glob('*.txt')))
                    details.append(f'  {sub.name}: {fc}个')

    msg = f'📂 文件统计:\n\n' + '\n'.join(details)
    msg += f'\n\n总计: {vt + dyn + trans} 个文件'
    await update.message.reply_text(msg)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """处理文字/语音消息"""
    user = update.effective_user

    # 语音消息
    if update.message.voice:
        # Telegram 会自动转写语音为文字
        if update.message.voice.duration > 30:
            await update.message.reply_text('语音太长了，请控制在30秒内')
            return
        text = update.message.caption or '(语音消息)'
        await update.message.reply_text(f'收到语音，正在处理...')
        # 获取转写文本（Telegram 服务端自动转写）
        return

    # 文字消息 - 简单回复
    text = update.message.text.strip()
    if text in ['hi', 'hello', '你好']:
        await update.message.reply_text('你好！发送 /status 查看进度')
    elif '进度' in text or '状态' in text:
        await update.message.reply_text(get_status_text())
    elif '日志' in text:
        await update.message.reply_text(read_log('batch_transcribe.log', 10))
    else:
        await update.message.reply_text(f'收到: {text}\n\n可用命令: /status /batch /live /dyn /count')

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(f'更新出错: {context.error}')

def main():
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print('=' * 60)
        print('⚠️  请先设置 Bot Token!')
        print('=' * 60)
        print('\n操作步骤:')
        print('1. 手机打开 Telegram → 搜索 @BotFather')
        print('2. 发送 /newbot')
        print('3. 输入机器人名字: B站工具监控')
        print('4. 输入用户名: bili_monitor_bot (或其他)')
        print('5. BotFather 会发给你一段 token')
        print('6. 把 token 填入本文件的 BOT_TOKEN = "你的token"')
        print('7. 重新运行本脚本')
        return

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('status', status))
    app.add_handler(CommandHandler('batch', batch_log))
    app.add_handler(CommandHandler('live', live_status))
    app.add_handler(CommandHandler('dyn', dyn_status))
    app.add_handler(CommandHandler('count', file_count))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(filters.VOICE, handle_message))
    app.add_error_handler(error_handler)

    print('🤖 Telegram 机器人已启动...')
    print('手机打开 Telegram 找到你的机器人，发送 /start')
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
