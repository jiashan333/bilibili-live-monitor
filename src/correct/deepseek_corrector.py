"""DeepSeek/GPT 纠错 - 读取待纠错文本 → LLM 修正 → 写回"""
import os, sys, re, json, time, requests
from datetime import datetime

BASE = r"D:\claude\bilibili_monitor"
CORRECT_DIR = os.path.join(BASE, "data", "pending_correction")
LOG_DIR = os.path.join(BASE, "logs")
os.makedirs(CORRECT_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

CORRECT_PROMPT = """请修正以下语音转写文本中的同音错字/词。

常见错误示例：
- 苹果盒来 → 苹果核
- 纯薄底 → 纯保底  
- 舰掌/店长 → 舰长
- 意色 → 异色
- 小得了/都小得了 → 晓得了
- 铁路 → 提督
- 上线了 → 上限了
- 寡 → 哇

要求：只修正明显的同音错字，不要改写原文。输出修正后的完整文本。

文本：
{text}

修正后："""

API_URL = "https://www.ddshub.cc/v1/chat/completions"
API_MODEL = "gpt-5.5"


def correct_text(text: str, api_key: str) -> str:
    r = requests.post(API_URL,
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        json={'model': API_MODEL, 'messages': [{'role': 'user', 'content': CORRECT_PROMPT.format(text=text)}],
              'max_tokens': 1024, 'temperature': 0.01},
        timeout=30)
    if r.status_code == 200:
        return r.json()['choices'][0]['message']['content'].strip()
    raise Exception(f"API {r.status_code}: {r.text[:200]}")


def main():
    api_key = os.environ.get('DAIDAI_GPT_KEY', '') or os.environ.get('DAIDAI_API_KEY', '')
    if not api_key:
        log("[纠错] 无 API key")
        return -1

    if not os.path.isdir(CORRECT_DIR):
        return 0

    files = sorted([f for f in os.listdir(CORRECT_DIR) if f.endswith('.txt')])
    if not files:
        return 0

    done = 0
    for fname in files:
        fpath = os.path.join(CORRECT_DIR, fname)
        try:
            raw = open(fpath, encoding='utf-8').read().strip()
            if not raw or len(raw) < 5:
                os.unlink(fpath); continue

            result = correct_text(raw, api_key)
            out_name = fname.replace('.txt', '_corrected.txt')
            out_path = os.path.join(CORRECT_DIR, out_name)
            with open(out_path, 'w', encoding='utf-8') as f:
                f.write(result)
            os.unlink(fpath)
            done += 1
            log(f"✅ {fname}: {len(raw)}字→{len(result)}字")
        except Exception as e:
            log(f"❌ {fname}: {e}")

    log(f"完成: 修正 {done}/{len(files)}")
    return done


def log(msg):
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with open(os.path.join(LOG_DIR, 'correction.log'), 'a', encoding='utf-8') as f:
        f.write(f'{ts} {msg}\n')
    print(f'{ts} {msg}', flush=True)


if __name__ == '__main__':
    main()
