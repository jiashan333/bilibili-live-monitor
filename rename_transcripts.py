"""将已有转写文件从 BVid.txt 重命名为 发布日期.txt"""
import subprocess, json, os, sys
from pathlib import Path

BASE = Path(__file__).parent / 'data' / 'video_transcripts'
os.chdir(BASE.parent.parent)

for user_dir in BASE.iterdir():
    if not user_dir.is_dir():
        continue
    print(f'\n--- {user_dir.name} ---')
    for f in sorted(user_dir.glob('*.txt')):
        if f.stem.startswith('20') or f.stem.startswith('直播'):
            continue  # 已经是日期格式
        bvid = f.stem
        if not bvid.startswith('BV'):
            continue

        # 用yt-dlp获取发布时间
        r = subprocess.run(['python', '-m', 'yt_dlp', '--dump-json',
            '--cookies', 'cookie.txt', '--no-warnings',
            f'https://www.bilibili.com/video/{bvid}'],
            capture_output=True, text=True, timeout=15)

        if r.returncode == 0 and r.stdout.strip():
            info = json.loads(r.stdout.strip())
            pub = info.get('upload_date', '')
            if pub and len(pub) == 8:
                date_str = f'{pub[:4]}-{pub[4:6]}-{pub[6:8]}'
            else:
                date_str = 'unknown'
        else:
            date_str = 'unknown'

        # 重命名
        new_name = user_dir / f'{date_str}.txt'
        if new_name.exists():
            # 同一天多个视频，追加编号
            i = 2
            while new_name.exists():
                new_name = user_dir / f'{date_str}_{i}.txt'
                i += 1

        os.rename(f, new_name)
        print(f'  {bvid}.txt -> {new_name.name}')

print('\n完成!')
