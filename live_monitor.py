"""
统一直播监控转写 - 多房间支持
- 每60秒检查直播状态
- 开播后 ffmpeg 连续录制 + SenseVoice 定期转写
- 连续录制到管道，转写与录音并行，零音频间隙
- 每场直播只生成一个 TXT 文件
- 按 {姓名}_{UID} 目录存储
"""
import os, sys, time, json, logging, subprocess, tempfile, requests, threading, queue, struct
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault('MODELSCOPE_CACHE', r'D:\claude\bilibili_monitor\modelscope_cache')

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(SCRIPT_DIR)

import imageio_ffmpeg
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
os.environ['PATH'] = os.path.dirname(FFMPEG) + os.pathsep + os.environ.get('PATH', '')

import yaml, streamlink
import quality_filter

LOG_DIR = Path('./logs')
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.FileHandler(LOG_DIR/'live_monitor.log', encoding='utf-8'), logging.StreamHandler(sys.stdout)])
logger = logging.getLogger(__name__)

# ===== 配置：要监控的房间 =====
ROOMS = [
    {'room_id': '22332459', 'uid': '289706107', 'name': '淘沙博士'},
    {'room_id': '22083396', 'uid': '36267054',  'name': '赤焰男人'},
    {'room_id': '25638333', 'uid': '696948746', 'name': '仙客cc'},
]

# ===== SenseVoice 引擎 =====
FIRERED_DIR = Path(SCRIPT_DIR) / 'fireredasr'
FIRERED_PYTHON = str(FIRERED_DIR / '.venv' / 'Scripts' / 'python.exe')
FIRERED_SERVER = str(FIRERED_DIR / 'server.py')

_firered_proc = None
_firered_lock = threading.Lock()

def _ensure_firered_server():
    global _firered_proc
    if _firered_proc is not None and _firered_proc.poll() is None:
        return _firered_proc
    # 旧进程已死，清理
    if _firered_proc is not None:
        try: _firered_proc.kill()
        except: pass
        _firered_proc = None

    logger.info('启动 SenseVoice 转写引擎...')
    clean_env = os.environ.copy()
    clean_env.pop('PYTHONPATH', None)
    _firered_proc = subprocess.Popen(
        [FIRERED_PYTHON, FIRERED_SERVER],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, bufsize=1,
        env=clean_env,
        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
    )
    for line in iter(_firered_proc.stderr.readline, ''):
        if '模型加载完成' in line:
            logger.info('SenseVoice 引擎就绪')
            break
        if line.strip():
            logger.info(f'[SenseVoice] {line.strip()}')
    return _firered_proc

def transcribe_with_firered(wav_path):
    with _firered_lock:
        proc = _ensure_firered_server()
        if proc is None:
            return ''
        try:
            proc.stdin.write(wav_path + '\n')
            proc.stdin.flush()
        except Exception:
            logger.error('SenseVoice server stdin 异常，重启...')
            _stop_firered_server()
            return ''
        # 带超时的 readline（防 server 无响应导致永久阻塞）
        text = ''
        result_buf = []
        def _reader():
            try:
                line = proc.stdout.readline()
                if line:
                    result_buf.append(line.strip())
            except Exception:
                pass
        rt = threading.Thread(target=_reader, daemon=True)
        rt.start()
        rt.join(timeout=60)
        if rt.is_alive():
            logger.error('SenseVoice server 60s无响应，强行重启...')
            _stop_firered_server()
            return ''
        text = result_buf[0] if result_buf else ''
    return text

def _stop_firered_server():
    global _firered_proc
    if _firered_proc is not None and _firered_proc.poll() is None:
        try:
            _firered_proc.stdin.write('__EXIT__\n')
            _firered_proc.stdin.flush()
            _firered_proc.wait(timeout=10)
        except:
            _firered_proc.kill()
        _firered_proc = None
        logger.info('SenseVoice 引擎已关闭')

# ===== 已知错误纠正词典（ASR 偶尔也会听错）=====
CORRECTIONS = {
    '质朴AI': '智谱AI', '质朴': '智谱', 'Artistic': '智谱',
    '复同版': '覆铜板', '富同版': '覆铜板',
    'EPF': 'ETF', 'E P F': 'ETF',
    '光膜化': '光模块', '光膜块': '光模块',
    '丹马锡': '淡马锡',
    '算理中心': '算力中心',
    '助宠编辑料': '蛀虫边角料', '助宠': '蛀虫',
    '傻丢': '傻屌',
    '中他': '重仓', '中仓': '重仓',
    '麦他': 'Meta', '迈塔': 'Meta',
    '侠锗关': '相关的',
    '意志上': '官网上', '艺术上': '官网上',
    'Fable5': 'Claude 5',
}

def apply_corrections(text):
    for wrong, right in CORRECTIONS.items():
        text = text.replace(wrong, right)
    return text

# ===== B站直播检测 =====
def is_live(room_id):
    try:
        streams = streamlink.streams(f'https://live.bilibili.com/{room_id}')
        return streams is not None and (streams.get('best') or streams.get('worst'))
    except:
        return None

# ===== 构建 WAV 头 =====
def build_wav_header(data_size, sample_rate=16000, channels=1, bits_per_sample=16):
    """构建标准 WAV 文件头"""
    byte_rate = sample_rate * channels * bits_per_sample // 8
    block_align = channels * bits_per_sample // 8
    header = struct.pack('<4sI4s', b'RIFF', 36 + data_size, b'WAVE')
    header += struct.pack('<4sIHHIIHH', b'fmt ', 16, 1, channels,
                          sample_rate, byte_rate, block_align, bits_per_sample)
    header += struct.pack('<4sI', b'data', data_size)
    return header

# ===== 连续录制与零间隙转写 =====
def record_and_transcribe(room_info):
    room_id = room_info['room_id']
    name = room_info['name']
    uid = room_info['uid']

    out_dir = Path(f'./data/transcripts/{name}_{uid}')
    out_dir.mkdir(parents=True, exist_ok=True)

    date_str = datetime.now().strftime('%Y-%m-%d')
    out_file = out_dir / f'直播转写_{date_str}.txt'

    logger.info(f'[{name}] 直播开始! 录制中...')

    try:
        with open(out_file, 'w', encoding='utf-8') as f:
            f.write(f'直播语音转写 - {name} (UID: {uid})\n')
            f.write(f'{"="*60}\n')
            f.write(f'房间: {room_id}\n')
            f.write(f'开始时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n')
            f.write(f'引擎: SenseVoiceSmall - 零间隙连续录制\n')
            f.write(f'{"="*60}\n\n')

        # 预加载 SenseVoice 引擎
        _ensure_firered_server()

        # 获取初始流URL
        streams = streamlink.streams(f'https://live.bilibili.com/{room_id}')
        if not streams or not streams.get('best'):
            logger.info(f'[{name}] 无法获取直播流')
            return
        stream_url = streams.get('best').url

        # ===== 启动连续录制进程（输出到 stdout，后台线程 drain）=====
        ffmpeg_proc = subprocess.Popen(
            [FFMPEG, '-y',
             '-re',
             '-i', stream_url,
             '-vn',
             '-acodec', 'pcm_s16le',
             '-ar', '16000',
             '-ac', '1',
             '-f', 's16le',
             '-'],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=2**20
        )

        SAMPLE_RATE = 16000
        BYTES_PER_SEC = SAMPLE_RATE * 2
        CHUNK_SEC = 30
        CHUNK_BYTES = BYTES_PER_SEC * CHUNK_SEC

        # 后台线程：持续 drain ffmpeg stdout 到环形 bytearray
        audio_buf = bytearray()
        buf_lock = threading.Lock()
        ffmpeg_alive = [True]  # list hack for closure

        def drain_pipe():
            while ffmpeg_alive[0]:
                try:
                    data = ffmpeg_proc.stdout.read(65536)
                    if not data:
                        break
                    with buf_lock:
                        audio_buf.extend(data)
                except:
                    break
            ffmpeg_alive[0] = False

        drain_thread = threading.Thread(target=drain_pipe, daemon=True)
        drain_thread.start()

        segment_num = 0
        last_text = ""           # 用于去重
        from difflib import SequenceMatcher
        ongoing_transcriptions = []       # 正在转写的线程列表
        stop_event = threading.Event()
        transcribe_lock = threading.Lock()
        pending_dir = os.path.join(out_dir, f'{name}_{uid}', 'pending')
        os.makedirs(pending_dir, exist_ok=True)

        def process_pending():
            """处理积压的待转写音频"""
            pending_files = sorted(os.listdir(pending_dir)) if os.path.isdir(pending_dir) else []
            for pf in pending_files:
                pp = os.path.join(pending_dir, pf)
                try:
                    txt = transcribe_with_firered(pp)
                    if txt and quality_filter.is_valid_transcript(txt):
                        with open(out_file, 'a', encoding='utf-8') as f:
                            f.write(f'[积压补转] {pf}: {txt}\n')
                        logger.info(f'[{name}] 积压补转 ✅: {pf}')
                except Exception as e:
                    logger.warning(f'[{name}] 积压补转失败 {pf}: {e}')
                finally:
                    try: os.unlink(pp)
                    except: pass

        def transcribe_chunk(wav_path, seg_idx, seg_start, prev_text_ref):
            """在后台线程中转写一段音频（串行访问 server）"""
            nonlocal last_text
            try:
                with transcribe_lock:
                    text = transcribe_with_firered(wav_path)
                text = apply_corrections(text)

                # 去重
                if prev_text_ref and text and len(text) > 3 and len(prev_text_ref) > 3:
                    sim = SequenceMatcher(None, text, prev_text_ref).ratio()
                    if sim > 0.85:
                        logger.info(f'[{name}] 第{seg_idx}段: 重复(相似度{sim:.2f}), 跳过')
                        return

                if text and quality_filter.is_valid_transcript(text):
                    ts = seg_start.strftime('%H:%M:%S')
                    ts_end = (seg_start + timedelta(seconds=CHUNK_SEC)).strftime('%H:%M:%S')
                    last_text = text  # 更新去重缓存

                    import re
                    sentences = re.split(r'(?<=[。！？])', text)
                    formatted_text = ''
                    for s in sentences:
                        s = s.strip()
                        if s:
                            formatted_text += f'    {s}\n'

                    with open(out_file, 'a', encoding='utf-8') as f:
                        f.write(f'[{ts}->{ts_end}] 第{seg_idx}段\n')
                        f.write(formatted_text + '\n')
                    logger.info(f'[{name}] 第{seg_idx}段: ✅ {len(text)}字: {text[:60]}')
                    # 同时保存到待纠错队列
                    try:
                        pending_correct_dir = os.path.join(out_dir, f'{name}_{uid}', 'pending_correction')
                        os.makedirs(pending_correct_dir, exist_ok=True)
                        ts_now = datetime.now().strftime('%H%M%S')
                        pf = os.path.join(pending_correct_dir, f'{ts_now}_{seg_idx:04d}.txt')
                        with open(pf, 'w', encoding='utf-8') as f:
                            f.write(text)
                    except:
                        pass
                elif text:
                    logger.info(f'[{name}] 第{seg_idx}段: ⚠️ {len(text)}字(过短): {text[:60]}')
            except Exception as e:
                logger.error(f'[{name}] 第{seg_idx}段转写失败: {e}')
                # 转写失败时保存到积压队列，不丢弃
                try:
                    pending_path = os.path.join(pending_dir, f'seg{seg_idx:04d}_{seg_start.strftime("%H%M%S")}.wav')
                    import shutil
                    shutil.copy2(wav_path, pending_path)
                    logger.info(f'[{name}] 已保存到积压: {pending_path}')
                except Exception as pe:
                    logger.error(f'[{name}] 保存积压失败: {pe}')
            finally:
                try:
                    os.unlink(wav_path)
                except:
                    pass

        try:
            while True:
                # 先处理积压
                process_pending()

                # 从缓冲区取一段（阻塞等待直到够 CHUNK_BYTES）
                with buf_lock:
                    avail = len(audio_buf)
                while avail < CHUNK_BYTES:
                    if not ffmpeg_alive[0]:
                        break
                    time.sleep(1)
                    with buf_lock:
                        avail = len(audio_buf)

                # 如果 ffmpeg 已退且 buffer 不足，尝试重连
                if not ffmpeg_alive[0] and avail < BYTES_PER_SEC * 5:
                    logger.info(f'[{name}] 流中断，尝试重连...')
                    try:
                        fresh_streams = streamlink.streams(f'https://live.bilibili.com/{room_id}')
                        if fresh_streams and fresh_streams.get('best'):
                            new_url = fresh_streams.get('best').url
                            logger.info(f'[{name}] 重连成功，重启 ffmpeg')
                            ffmpeg_proc = subprocess.Popen(
                                [FFMPEG, '-y', '-re', '-i', new_url, '-vn',
                                 '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
                                 '-f', 's16le', '-'],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=2**20
                            )
                            ffmpeg_alive = [True]
                            drain_thread = threading.Thread(target=drain_pipe, daemon=True)
                            drain_thread.start()
                            continue
                        else:
                            logger.info(f'[{name}] 直播已结束')
                            break
                    except Exception as e:
                        logger.error(f'[{name}] 重连失败: {e}')
                        break

                if avail < BYTES_PER_SEC * 5:  # 少于5秒，视为流结束
                    logger.info(f'[{name}] 直播流已结束（最后一段过短，丢弃）')
                    break

                segment_num += 1
                seg_start_time = datetime.now() - timedelta(seconds=CHUNK_SEC)

                # 从缓冲区取一段（加锁复制，避免 drain 线程干扰）
                with buf_lock:
                    chunk_data = bytes(audio_buf[:CHUNK_BYTES])
                    del audio_buf[:CHUNK_BYTES]  # 移除已读部分

                # 将 PCM 数据包装成 WAV 文件
                wav_data = build_wav_header(len(chunk_data)) + chunk_data
                seg_wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False).name
                with open(seg_wav, 'wb') as f:
                    f.write(wav_data)

                # 在后台线程中转写，不阻塞录音
                t = threading.Thread(target=transcribe_chunk,
                                     args=(seg_wav, segment_num, seg_start_time, last_text if last_text else ""),
                                     daemon=True)
                t.start()
                ongoing_transcriptions.append(t)

                # 清理已完成的线程
                ongoing_transcriptions = [t for t in ongoing_transcriptions if t.is_alive()]

                # 定期刷新流URL（每60段约30分钟）
                if segment_num % 60 == 0:
                    try:
                        fresh_streams = streamlink.streams(f'https://live.bilibili.com/{room_id}')
                        if fresh_streams and fresh_streams.get('best'):
                            new_url = fresh_streams.get('best').url
                            if new_url != stream_url:
                                logger.info(f'[{name}] 流URL已更新')
                                stream_url = new_url
                                # 停旧 ffmpeg + drain
                                ffmpeg_alive[0] = False
                                ffmpeg_proc.kill()
                                ffmpeg_proc.wait()
                                drain_thread.join(timeout=5)
                                # 清缓冲区
                                with buf_lock:
                                    audio_buf.clear()
                                # 重新开始
                                ffmpeg_proc = subprocess.Popen(
                                    [FFMPEG, '-y', '-re', '-i', stream_url, '-vn',
                                     '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
                                     '-f', 's16le', '-'],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=2**20
                                )
                                ffmpeg_alive = [True]
                                drain_thread = threading.Thread(target=drain_pipe, daemon=True)
                                drain_thread.start()
                    except Exception as e:
                        logger.warning(f'[{name}] 刷新流URL失败: {e}')

        except Exception as e:
            logger.error(f'[{name}] 录制循环异常: {e}')
        finally:
            if ffmpeg_proc.poll() is None:
                ffmpeg_proc.kill()
                ffmpeg_proc.wait()

        # 等待所有转写完成
        for t in ongoing_transcriptions:
            t.join(timeout=60)

        with open(out_file, 'a', encoding='utf-8') as f:
            f.write(f'\n{"="*60}\n')
            f.write(f'直播结束: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n')
            f.write(f'共转写 {segment_num} 段\n')

        logger.info(f'[{name}] 直播转写完成: {out_file}')

    except Exception as e:
        logger.error(f'[{name}] 录制异常: {e}')

# ===== 主监控循环 =====
def monitor_loop():
    logger.info(f'直播监控启动 | 目标: {[r["name"] for r in ROOMS]} | 引擎: SenseVoice')
    active_sessions = {}

    try:
        while True:
            for room in ROOMS:
                room_id = room['room_id']
                name = room['name']

                if room_id in active_sessions and active_sessions[room_id].is_alive():
                    continue

                live = is_live(room_id)
                if live:
                    logger.info(f'[{name}] 检测到直播!')
                    t = threading.Thread(target=record_and_transcribe, args=(room,), daemon=True)
                    t.start()
                    active_sessions[room_id] = t
                else:
                    if room_id in active_sessions:
                        del active_sessions[room_id]

            time.sleep(60)
    except KeyboardInterrupt:
        logger.info('监控已停止')
    finally:
        _stop_firered_server()

if __name__ == '__main__':
    LOCK_FILE = Path(SCRIPT_DIR) / '.live_monitor.lock'
    MY_PID = os.getpid()

    # 检查是否有其他实例在运行
    if LOCK_FILE.exists():
        try:
            old_pid = int(LOCK_FILE.read_text().strip())
            # 检查 PID 是否还活着
            import subprocess
            r = subprocess.run(['tasklist', '/FI', f'PID eq {old_pid}', '/NH', '/V'],
                             capture_output=True, text=True, timeout=5)
            if str(old_pid) in r.stdout and 'live_monitor' in r.stdout:
                print(f'[live_monitor] 已有实例 PID={old_pid} 在运行，退出')
                sys.exit(0)
            # 也检查 pythonw.exe 进程名
            if str(old_pid) in r.stdout and 'pythonw.exe' in r.stdout:
                print(f'[live_monitor] 已有实例 PID={old_pid}(pythonw) 在运行，退出')
                sys.exit(0)
        except:
            pass
    LOCK_FILE.write_text(str(MY_PID))
    print(f'[live_monitor] PID={MY_PID} 启动')

    # 心跳：每30秒更新锁时间戳
    def _heartbeat():
        while True:
            try:
                if LOCK_FILE.exists():
                    LOCK_FILE.touch()
            except:
                pass
            time.sleep(30)
    import threading as _t
    _t.Thread(target=_heartbeat, daemon=True).start()

    try:
        monitor_loop()
    finally:
        # 退出时只删自己的锁（防止多实例竞争）
        try:
            if LOCK_FILE.exists() and LOCK_FILE.read_text().strip() == str(MY_PID):
                LOCK_FILE.unlink()
        except:
            pass
        _stop_firered_server()
