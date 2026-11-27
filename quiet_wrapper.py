#!/usr/bin/env python3
"""静默包装：运行 dyn_transcribe.py，仅在有实际新内容时输出，否则完全静默"""
import subprocess
import sys

PY = r"C:/Users/Administrator/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe"
SCRIPT = r"D:/claude/bilibili_monitor/dyn_transcribe.py"

try:
    result = subprocess.run(
        [PY, SCRIPT],
        capture_output=True, text=True, timeout=300,
        cwd=r"D:/claude/bilibili_monitor"
    )
    out = (result.stdout or "") + (result.stderr or "")
    # 逐行过滤：例行 INFO 行静默，真实新内容（保存/转写完成/新动态）才输出
    keywords = ["新视频", "保存", "转写完成", "新动态"]
    for line in out.splitlines():
        if any(k in line for k in keywords) and "0 个新视频" not in line:
            print(line)
except Exception as e:
    print(f"监控脚本异常: {e}")
