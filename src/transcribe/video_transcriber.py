"""
B站视频动态音频下载 + SenseVoice 转写
"""
import os, sys, re, subprocess, json, tempfile, logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

BASE = r"D:\claude\bilibili_monitor"
os.environ.setdefault('MODELSCOPE_CACHE', os.path.join(BASE, 'modelscope_cache'))
OUT_DIR = os.path.join(BASE, "data", "video_transcripts")

# 使用 yt-dlp 下载 B站视频音频
def download_bilibili_audio(bv_id: str, output_dir: str = None) -> str:
    """下载 B站视频的音频，返回 PCM 文件路径"""
    if output_dir is None:
        output_dir = OUT_DIR
    os.makedirs(output_dir, exist_ok=True)

    url = f"https://www.bilibili.com/video/{bv_id}"
    tmp_wav = os.path.join(tempfile.gettempdir(), f"bili_{bv_id}.wav")

    try:
        subprocess.run([
            'yt-dlp', '-x', '--audio-format', 'wav',
            '--audio-quality', '0',
            '-o', tmp_wav.replace('.wav', ''),
            url
        ], check=True, timeout=300, capture_output=True)
        
        if not os.path.exists(tmp_wav):
            # yt-dlp 可能添加了额外的后缀
            for f in os.listdir(tempfile.gettempdir()):
                if f.startswith(f"bili_{bv_id}") and f.endswith('.wav'):
                    tmp_wav = os.path.join(tempfile.gettempdir(), f)
                    break
            else:
                logger.error(f"下载后找不到音频文件: {bv_id}")
                return ""
        
        # 转为 16kHz PCM
        pcm_out = os.path.join(output_dir, f"{bv_id}.pcm")
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([
            ffmpeg, '-y', '-i', tmp_wav,
            '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
            '-f', 's16le', pcm_out
        ], check=True, timeout=120, capture_output=True)
        
        os.unlink(tmp_wav)
        return pcm_out
    except subprocess.TimeoutExpired:
        logger.error(f"下载超时: {bv_id}")
        return ""
    except Exception as e:
        logger.error(f"下载失败 {bv_id}: {e}")
        return ""


def transcribe_video_dynamic(transcriber, up_name: str, bv_id: str, dynamic: dict) -> dict:
    """下载并转写单个视频动态"""
    # 检查是否已有转写
    out_dir = os.path.join(OUT_DIR, up_name)
    os.makedirs(out_dir, exist_ok=True)
    
    transcript_path = os.path.join(out_dir, f"{bv_id}.txt")
    if os.path.exists(transcript_path):
        with open(transcript_path, encoding='utf-8') as f:
            existing = f.read()
        if len(existing) > 100:  # 已有有效转写
            logger.info(f"跳过已转写: {bv_id}")
            return {'bv_id': bv_id, 'status': 'skipped', 'text': existing[:100]}

    # 下载音频
    logger.info(f"下载视频音频: {bv_id}")
    pcm = download_bilibili_audio(bv_id, out_dir)
    if not pcm:
        return {'bv_id': bv_id, 'status': 'download_failed'}

    # 转写
    logger.info(f"转写: {bv_id}")
    text = transcriber.transcribe(pcm)
    
    # 清理临时 PCM
    try: os.unlink(pcm)
    except: pass

    # 保存转写结果
    with open(transcript_path, 'w', encoding='utf-8') as f:
        f.write(text)

    title = dynamic.get('title', '')
    logger.info(f"转写完成 {bv_id}: {len(text)}字 - {title[:40]}")
    return {'bv_id': bv_id, 'status': 'done', 'text': text[:100]}


def get_untranscribed_videos(up_name: str, dynamics_data: list) -> list:
    """找出未转写的视频动态"""
    out_dir = os.path.join(OUT_DIR, up_name)
    os.makedirs(out_dir, exist_ok=True)
    
    untranscribed = []
    for dyn in dynamics_data:
        if dyn.get('type') != 'video':
            continue
        url = dyn.get('url', '')
        bv_id = None
        m = re.search(r'[Bb][Vv][0-9A-Za-z]+', url)
        if m:
            bv_id = m.group()
        
        if not bv_id:
            continue
        
        transcript_path = os.path.join(out_dir, f"{bv_id}.txt")
        if not os.path.exists(transcript_path):
            untranscribed.append({'bv_id': bv_id, 'dynamic': dyn})
        else:
            with open(transcript_path, encoding='utf-8') as f:
                if len(f.read()) < 50:  # 空或太短认为未转写
                    untranscribed.append({'bv_id': bv_id, 'dynamic': dyn})
    
    return untranscribed
