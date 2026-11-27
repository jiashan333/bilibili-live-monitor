"""
历史批量转写 - 每天 1:00-9:00 处理未转写的视频动态
"""
import os, sys, re, time, json, tempfile, subprocess, logging
from datetime import datetime, time as dtime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ.setdefault('MODELSCOPE_CACHE', r'D:\claude\bilibili_monitor\modelscope_cache')

BASE = r"D:\claude\bilibili_monitor"
TRANSCRIBE_DIR = os.path.join(BASE, "data", "video_transcripts")
DYNAMICS_DIR = os.path.join(BASE, "data", "dynamics")
LOG_DIR = os.path.join(BASE, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOG_DIR, 'batch_transcribe.log'), encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

UP_LIST = [
    {"name": "无敌姜神", "uid": 3706959876327428},
    {"name": "梦想早日退休的韭菜", "uid": 3546703766489098},
]

def collect_untranscribed():
    """收集所有 UP 主的未转写视频动态"""
    import requests
    batch = []
    for up in UP_LIST:
        name, uid = up["name"], up["uid"]
        # 读所有动态文件
        dyn_file = os.path.join(DYNAMICS_DIR, f"{name}_{uid}", f"{name}_all_dynamics.txt")
        if not os.path.exists(dyn_file):
            continue
        
        with open(dyn_file, encoding='utf-8') as f:
            content = f.read()
        
        # 提取 BV 号
        bv_ids = set(re.findall(r'[Bb][Vv][0-9A-Za-z]{10,}', content))
        out_dir = os.path.join(TRANSCRIBE_DIR, name)
        os.makedirs(out_dir, exist_ok=True)
        
        for bv in bv_ids:
            transcript_path = os.path.join(out_dir, f"{bv}.txt")
            if not os.path.exists(transcript_path) or os.path.getsize(transcript_path) < 50:
                batch.append({"name": name, "bv_id": bv})
    
    return batch


if __name__ == '__main__':
    start_h = datetime.now().hour
    
    # 只在 1:00-9:00 运行
    now = datetime.now()
    hour = now.hour
    if hour < 1 or hour >= 9:
        logger.info(f"当前时间 {hour}:00，不在批处理窗口(1:00-9:00)，跳过")
        exit(0)
    
    from src.asr.sensevoice_transcriber import SenseVoiceTranscriber
    t = SenseVoiceTranscriber()
    
    batch = collect_untranscribed()
    logger.info(f"发现 {len(batch)} 个未转写视频")
    
    for i, item in enumerate(batch):
        # 检查是否超出时间窗口
        if datetime.now().hour >= 9:
            logger.info("超出批处理时间窗口，停止")
            break
        
        name, bv_id = item["name"], item["bv_id"]
        logger.info(f"({i+1}/{len(batch)}) [{name}] 转写 {bv_id}")
        
        out_dir = os.path.join(TRANSCRIBE_DIR, name)
        out_path = os.path.join(out_dir, f"{bv_id}.txt")
        
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([
                'yt-dlp', '-x', '--audio-format', 'wav',
                '--audio-quality', '0',
                '-o', os.path.join(tempfile.gettempdir(), f"batch_{bv_id}").replace('.wav',''),
                f"https://www.bilibili.com/video/{bv_id}"
            ], check=True, timeout=600, capture_output=True)
            
            tmp_wav = os.path.join(tempfile.gettempdir(), f"batch_{bv_id}.wav")
            if not os.path.exists(tmp_wav):
                for f in os.listdir(tempfile.gettempdir()):
                    if f.startswith(f"batch_{bv_id}") and f.endswith('.wav'):
                        tmp_wav = os.path.join(tempfile.gettempdir(), f)
                        break
            
            pcm_out = os.path.join(out_dir, f"{bv_id}.pcm")
            subprocess.run([ffmpeg, '-y', '-i', tmp_wav,
                '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
                '-f', 's16le', pcm_out], check=True, timeout=120, capture_output=True)
            os.unlink(tmp_wav)
            
            text = t.transcribe(pcm_out)
            with open(out_path, 'w', encoding='utf-8') as f:
                f.write(text)
            os.unlink(pcm_out)
            
            wait = 5
            logger.info(f"  ✅ {len(text)}字, 等待{wait}s")
            time.sleep(wait)
            
        except Exception as e:
            logger.error(f"  ❌ {e}")
    
    t.close()
    logger.info(f"批处理完成，处理 {i+1 if 'i' in dir() else 0} 个视频")
