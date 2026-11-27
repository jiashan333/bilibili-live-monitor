"""
共享状态管理 - 用于视频和动态之间的去重
"""
import json
from pathlib import Path
from datetime import datetime

STATE_FILE = Path(__file__).parent / 'data' / '.shared_state.json'

def _ensure():
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

def load():
    _ensure()
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding='utf-8'))
    return {'transcribed_videos': {}}  # bvid -> {time, title, up_name, uid}

def save(state: dict):
    _ensure()
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')

def mark_video_transcribed(bvid: str, title: str = '', up_name: str = '', uid: str = ''):
    state = load()
    state['transcribed_videos'][bvid] = {
        'time': datetime.now().isoformat(),
        'title': title,
        'up_name': up_name,
        'uid': uid
    }
    save(state)

def is_video_transcribed(bvid: str) -> bool:
    state = load()
    return bvid in state['transcribed_videos']

def get_transcribed_info(bvid: str) -> dict:
    state = load()
    return state['transcribed_videos'].get(bvid, {})
