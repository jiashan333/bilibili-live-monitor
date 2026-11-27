"""直接调 SenseVoice 转写长音频文件"""
import os, sys, re, time, json

PCM = sys.argv[1]
OUT = sys.argv[2]

os.environ.pop('PYTHONPATH', None)
os.environ['MODELSCOPE_CACHE'] = r'D:\claude\bilibili_monitor\modelscope_cache'

from funasr import AutoModel

model = AutoModel(
    model="iic/SenseVoiceSmall",
    vad_model="iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
    disable_update=True,
    device="cuda:0",
)

t0 = time.time()
result = model.generate(input=PCM)
elapsed = time.time() - t0

# 拼接结果
chunks = []
for seg in result:
    if isinstance(seg, dict):
        text = seg.get('text', '')
        if text:
            chunks.append(text)
    elif isinstance(seg, str):
        chunks.append(seg)
    elif isinstance(seg, list):
        for s in seg:
            if isinstance(s, dict):
                chunks.append(s.get('text', ''))
            else:
                chunks.append(str(s))

raw = '\n'.join(chunks)
clean = re.sub(r'<\|[^|]+\|>', '', raw).strip()

with open(OUT, 'w', encoding='utf-8') as f:
    f.write(clean)

print(f'✅ {elapsed:.0f}s, {len(clean)}字, 输出: {OUT}')
