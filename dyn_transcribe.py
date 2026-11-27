"""
动态转写 - 检查 UP 主新视频 → SenseVoice 转写
使用 requests（无需 ac_time_value）
"""
import os, sys, re, json, time, tempfile, subprocess, logging, traceback
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('MODELSCOPE_CACHE', r'D:\claude\bilibili_monitor\modelscope_cache')

BASE = r"D:\claude\bilibili_monitor"
LOG_DIR = os.path.join(BASE, "logs")
TRANSCRIBE_DIR = os.path.join(BASE, "data", "video_transcripts")
SEEN_DB = os.path.join(BASE, "data", "seen_dynamics.json")
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.FileHandler(os.path.join(LOG_DIR, 'dynamic_transcribe.log'), encoding='utf-8'), logging.StreamHandler()])
logger = logging.getLogger(__name__)

UP_LIST = [
    {"name": "无敌姜神", "uid": 3706959876327428},
    {"name": "梦想早日退休的韭菜", "uid": 3546703766489098},
]


def _cookies():
    import yaml
    with open(os.path.join(BASE, "config", "config.yaml")) as f:
        cfg = yaml.safe_load(f) or {}
    raw = cfg.get("bilibili", {}).get("cookie", "")
    c = {}
    for p in raw.split(';'):
        p = p.strip()
        if '=' in p:
            k, v = p.split('=', 1)
            c[k.strip()] = v.strip()
    return c


def fetch_dynamics(uid):
    import requests
    r = requests.get(f"https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space?host_mid={uid}",
        headers={"User-Agent": "Mozilla/5.0", "Referer": f"https://space.bilibili.com/{uid}"},
        cookies=_cookies(), timeout=15, proxies={"http": None, "https": None})
    d = r.json()
    if d.get('code') != 0:
        return []
    return d.get('data', {}).get('items', [])


DYNAMICS_DIR = os.path.join(BASE, "data", "dynamics")

_OPUS_CACHE: dict[str, str] = {}


def _extract_opus_texts(obj) -> list[str]:
    """从 opus detail 响应中提取所有 TEXT_NODE_TYPE_WORD 文本"""
    texts = []
    if isinstance(obj, dict):
        if obj.get('type') == 'TEXT_NODE_TYPE_WORD':
            w = obj.get('word', {})
            if isinstance(w, dict) and w.get('words'):
                texts.append(w['words'])
        for v in obj.values():
            texts.extend(_extract_opus_texts(v))
    elif isinstance(obj, list):
        for v in obj:
            texts.extend(_extract_opus_texts(v))
    return texts


def fetch_opus_text(did: str) -> str:
    """通过 opus detail API 获取动态的完整文字（图文动态的文字在 TEXT_NODE_TYPE_WORD 中）"""
    if did in _OPUS_CACHE:
        return _OPUS_CACHE[did]
    try:
        import requests
        r = requests.get(
            f"https://api.bilibili.com/x/polymer/web-dynamic/v1/opus/detail?id={did}",
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"},
            cookies=_cookies(), timeout=10, proxies={"http": None, "https": None})
        d = r.json()
        if d.get('code') != 0:
            return ''
        texts = _extract_opus_texts(d.get('data', {}))
        result = '\n'.join(texts)
        _OPUS_CACHE[did] = result
        return result
    except Exception:
        return ''


def _get_text(item: dict, did: str = '') -> str:
    """提取动态的文字内容（对 DRAW 类型尝试 opus API 获取完整文本）"""
    m = (item.get('modules', {}).get('module_dynamic', {}).get('major') or {})
    t = m.get('type', '')
    if t == 'MAJOR_TYPE_VIDEO':
        a = m.get('archive', {})
        return f"[视频] {a.get('title', '')}"
    elif t == 'MAJOR_TYPE_ARCHIVE':
        a = m.get('archive', {})
        bv = a.get('bvid', '')
        return f"[视频] {a.get('title', '')}" + (f" ({bv})" if bv else '')
    elif t == 'MAJOR_TYPE_DRAW':
        if did:
            opus = fetch_opus_text(did)
            if opus:
                return f"[图文] {opus[:300]}"
        return m.get('draw', {}).get('text', '') or '[图片动态]'
    elif t == 'MAJOR_TYPE_FORWARD':
        desc = item.get('modules', {}).get('module_dynamic', {}).get('desc', {}).get('text', '') or ''
        return f"[转发] {desc[:200]}"
    elif t == 'MAJOR_TYPE_NORMAL':
        return item.get('modules', {}).get('module_dynamic', {}).get('desc', {}).get('text', '') or ''
    return json.dumps(m, ensure_ascii=False)[:100]




def _kill_other_servers():
    """杀掉所有其他 fireredasr server 进程，避免 GPU 显存竞争导致模型加载卡死"""
    try:
        out = subprocess.run(['wmic', 'process', 'where', "name='python.exe'", 'get', 'processid,commandline'],
                             capture_output=True, text=True, timeout=20).stdout or ''
        for line in out.splitlines():
            if 'fireredasr' in line and 'server.py' in line:
                parts = line.strip().split()
                pid = parts[-1] if parts else ''
                if pid.isdigit():
                    subprocess.run(['taskkill', '/F', '/PID', pid], capture_output=True, timeout=20)
                    logger.info(f"  已清理其他 SenseVoice server (PID {pid})")
    except Exception as e:
        logger.warning(f"清理 SenseVoice server 失败: {e}")

def main():
    seen = json.load(open(SEEN_DB)) if os.path.exists(SEEN_DB) else {}
    total = 0

    for up in UP_LIST:
        name, uid = up["name"], up["uid"]
        sk = str(uid)
        if sk not in seen:
            seen[sk] = []

        items = fetch_dynamics(uid)
        if not items:
            continue

        # --- 1. 保存非视频动态（文字/图片/转发）---
        dyn_dir = os.path.join(DYNAMICS_DIR, f"{name}_{uid}")
        os.makedirs(dyn_dir, exist_ok=True)
        dyn_file = os.path.join(dyn_dir, f"{name}_all_dynamics.txt")
        known_ids_file = os.path.join(dyn_dir, ".known_ids.json")
        known_ids = set(json.load(open(known_ids_file)) if os.path.exists(known_ids_file) else [])

        for item in items:
            did = item.get('id_str', '')
            if not did or did in known_ids:
                continue

            m = item.get('modules', {}).get('module_dynamic', {}).get('major') or {}
            is_video = m.get('type') == 'MAJOR_TYPE_VIDEO'
            text = _get_text(item, did)
            if not text.strip() or text in ['[图片动态]']:
                known_ids.add(did)
                continue

            pub_ts = item.get('modules', {}).get('module_author', {}).get('pub_ts', 0)
            ts = datetime.fromtimestamp(int(pub_ts)).isoformat() if pub_ts else datetime.now().isoformat()
            cat = 'video' if is_video else m.get('type', 'unknown').replace('MAJOR_TYPE_', '').lower()

            entry = f"\n{'='*70}\n[{ts}] 类型: {cat} | ID: {did}\n{'-'*70}\n{text}\n"
            with open(dyn_file, 'a', encoding='utf-8') as f:
                f.write(entry)
            known_ids.add(did)
            logger.info(f"[{name}] 动态已保存: {cat} {did[:12]}...")

        json.dump(sorted(known_ids), open(known_ids_file, 'w'))

        # --- 2. 视频转写 ---
        videos = []
        for item in items:
            m = item.get('modules', {}).get('module_dynamic', {}).get('major') or {}
            if m.get('type') not in ('MAJOR_TYPE_VIDEO', 'MAJOR_TYPE_ARCHIVE'):
                continue
            a = m.get('archive', {})
            bv = a.get('bvid', '')
            if bv:
                videos.append({'bv': bv, 'title': a.get('title', ''), 'ts': a.get('pubdate', 0)})

        if not videos:
            continue

        for v in videos:
            if v['bv'] in seen[sk]:
                continue

            logger.info(f"[{name}] 新视频: {v['title'][:50]} ({v['bv']})")

            out_dir = os.path.join(TRANSCRIBE_DIR, name)
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, f"{v['bv']}.txt")

            try:
                import imageio_ffmpeg
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
                clean_env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
                tmp = os.path.join(tempfile.gettempdir(), f"bili_{v['bv']}.wav")
                subprocess.run(['yt-dlp', '-x', '--audio-format', 'wav', '--audio-quality', '0',
                    '-o', tmp.replace('.wav', ''), f"https://www.bilibili.com/video/{v['bv']}"],
                    check=True, timeout=300, capture_output=True, env=clean_env)
                if not os.path.exists(tmp):
                    tmp2 = tmp.replace('.wav', '') + '.wav'
                    if os.path.exists(tmp2):
                        tmp = tmp2
                if not os.path.exists(tmp):
                    for f in os.listdir(tempfile.gettempdir()):
                        if f.startswith(f"bili_{v['bv']}") and f.endswith('.wav'):
                            tmp = os.path.join(tempfile.gettempdir(), f); break
                    else:
                        seen[sk].append(v['bv']); continue

                pcm = os.path.join(out_dir, f"{v['bv']}.pcm")
                subprocess.run([ffmpeg, '-y', '-i', tmp, '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1', '-f', 's16le', pcm],
                    check=True, timeout=120, capture_output=True, env=clean_env)
                os.unlink(tmp)

                # SenseVoice 转写：独立 worker 进程（不杀 live_monitor 的常驻 server，避免互杀冲突）
                worker = "D:/claude/bilibili_monitor/fireredasr/worker.py"
                wpython = "D:/claude/bilibili_monitor/fireredasr/.venv/Scripts/python.exe"
                r = subprocess.run([wpython, worker, pcm, out_path],
                                   timeout=600, capture_output=True, text=True, env=clean_env)
                if r.returncode != 0:
                    raise RuntimeError(f"worker 转写失败 rc={r.returncode}: {(r.stderr or r.stdout)[-300:]}")
                text = open(out_path, encoding='utf-8').read().strip()
                os.unlink(pcm)
                logger.info(f"  ✅ {len(text)}字 - {v['title'][:30]}")
                total += 1

            except Exception as e:
                logger.error(f"  ❌ {v['bv']}: {e}")
                for tb_line in traceback.format_exc().splitlines()[:6]:
                    logger.error(f"    {tb_line}")

            seen[sk].append(v['bv'])
            json.dump(seen, open(SEEN_DB, 'w'))

    logger.info(f"本轮转写 {total} 个新视频")
    return total


if __name__ == '__main__':
    main()
