"""
SenseVoice 转写服务 - 用于视频动态和文字动态的语音转写
"""
import os, sys, time, re, tempfile, subprocess, json, logging
from pathlib import Path
import numpy as np

logger = logging.getLogger(__name__)

# 确保 modelscope 缓存指向 D 盘
os.environ.setdefault('MODELSCOPE_CACHE', r'D:\claude\bilibili_monitor\modelscope_cache')

BASE = r"D:\claude\bilibili_monitor"
FIRERED_PY = os.path.join(BASE, r"fireredasr\.venv\Scripts\python.exe")
FIRERED_SRV = os.path.join(BASE, r"fireredasr\server.py")

_SERVER_PROC = None


class SenseVoiceTranscriber:
    """SenseVoice 转写器 - 通过持久化 server 子进程通信"""

    def __init__(self):
        self._ensure_server()

    def _ensure_server(self):
        global _SERVER_PROC
        if _SERVER_PROC is not None and _SERVER_PROC.poll() is None:
            return
        logger.info("启动 SenseVoice 转写引擎...")
        env = os.environ.copy()
        env.pop('PYTHONPATH', None)
        env.pop('PYTHONHOME', None)
        _SERVER_PROC = subprocess.Popen(
            [FIRERED_PY, FIRERED_SRV],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, bufsize=1,
            creationflags=subprocess.CREATE_NO_WINDOW,
            env=env,
        )
        for line in iter(_SERVER_PROC.stderr.readline, ''):
            if '模型加载完成' in line:
                logger.info("SenseVoice 引擎就绪")
                break
            if line.strip():
                logger.debug(f'[SenseVoice] {line.strip()}')

    def transcribe(self, audio_path: str) -> str:
        """转写单个音频文件"""
        if not os.path.exists(audio_path):
            logger.warning(f"音频文件不存在: {audio_path}")
            return ""
        self._ensure_server()
        try:
            _SERVER_PROC.stdin.write(audio_path + '\n')
            _SERVER_PROC.stdin.flush()
            text = _SERVER_PROC.stdout.readline().strip()
            return re.sub(r'<\|[^|]+\|>', '', text).strip()
        except Exception as e:
            logger.error(f"转写失败: {e}")
            return ""

    def close(self):
        global _SERVER_PROC
        if _SERVER_PROC and _SERVER_PROC.poll() is None:
            try:
                _SERVER_PROC.stdin.write('__EXIT__\n')
                _SERVER_PROC.stdin.flush()
                _SERVER_PROC.wait(timeout=10)
            except:
                _SERVER_PROC.kill()
            _SERVER_PROC = None

    def __del__(self):
        self.close()
