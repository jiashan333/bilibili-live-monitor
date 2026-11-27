"""
silero-vad 语音活动检测(VAD)处理器
从原始 PCM 中提取有效语音段，去除静音/背景音乐/噪声片段

用法:
    from vad_processor import extract_speech_segments, estimate_speech_coverage
    speech_data, segments = extract_speech_segments(pcm_bytes, sr=16000)
    stats = estimate_speech_coverage(pcm_bytes, sr=16000)
"""
import sys, os, struct
import numpy as np
import torch
from silero_vad import load_silero_vad, get_speech_timestamps

# 全局单例 VAD 模型（只加载一次）
_VAD_MODEL = None

def get_vad_model():
    global _VAD_MODEL
    if _VAD_MODEL is None:
        _VAD_MODEL = load_silero_vad()
    return _VAD_MODEL

def _pcm_to_tensor(pcm_bytes: bytes, sr: int = 16000) -> torch.Tensor:
    """将 PCM s16le 字节转为 float32 torch 1D 张量"""
    raw = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    raw /= 32768.0
    return torch.from_numpy(raw)

def extract_speech_segments(
    pcm_bytes: bytes,
    sr: int = 16000,
    min_speech_duration_ms: int = 250,
    min_silence_duration_ms: int = 100,
    threshold: float = 0.5,
    padding_ms: int = 30,
    max_gap_ms: int = 1500,
) -> tuple:
    """
    从原始 PCM 中提取语音段。

    参数:
        pcm_bytes: raw PCM s16le 字节
        sr: 采样率 (默认 16000)
        min_speech_duration_ms: 最短语音段 (ms)
        min_silence_duration_ms: 最短静音段 (ms)
        threshold: VAD 阈值 (0~1, 越低越敏感)
        padding_ms: 在每段前后追加的静音填充 (ms)
        max_gap_ms: 小于此间隔的语音段合并为一段 (ms)

    返回:
        (concatenated_bytes, segments)
        concatenated_bytes: 拼接后的 PCM 字节(段间加 100ms 静音)
        segments: [(start_sample, end_sample), ...] 原始音频中的语音段位置
    """
    model = get_vad_model()
    audio_tensor = _pcm_to_tensor(pcm_bytes, sr)

    speech_ts = get_speech_timestamps(
        audio_tensor, model,
        threshold=threshold,
        min_speech_duration_ms=min_speech_duration_ms,
        min_silence_duration_ms=min_silence_duration_ms,
        speech_pad_ms=padding_ms,
        return_seconds=False,
    )

    if not speech_ts:
        return b'', []

    # 合并间隔小于 max_gap_ms 的相邻段
    max_gap_samples = int(sr * max_gap_ms / 1000)
    merged = [speech_ts[0]]
    for seg in speech_ts[1:]:
        if seg['start'] - merged[-1]['end'] <= max_gap_samples:
            merged[-1]['end'] = seg['end']
        else:
            merged.append(seg)

    segments = [(seg['start'], seg['end']) for seg in merged]
    concatenated = bytearray()

    for start, end in segments:
        seg_pcm = pcm_bytes[start * 2:end * 2]
        concatenated.extend(seg_pcm)
        # 100ms 静音间隔
        concatenated.extend(b'\x00' * (sr // 10 * 2))

    return bytes(concatenated), segments


def estimate_speech_coverage(pcm_bytes: bytes, sr: int = 16000) -> dict:
    """估计语音覆盖率，返回统计信息。"""
    combined, segments = extract_speech_segments(pcm_bytes, sr=sr)
    total_samples = len(pcm_bytes) // 2
    speech_samples = sum(end - start for start, end in segments)
    return {
        "total_seconds": total_samples / sr,
        "speech_seconds": speech_samples / sr,
        "silence_seconds": (total_samples - speech_samples) / sr,
        "speech_ratio": speech_samples / total_samples if total_samples > 0 else 0,
        "num_segments": len(segments),
        "after_vad_bytes": len(combined),
        "after_vad_seconds": len(combined) // 2 / sr,
    }


if __name__ == '__main__':
    sr = 16000
    print("VAD Processor 加载成功")
    model = get_vad_model()
    print(f"VAD 模型类型: {type(model).__name__}")
    
    # 合成测试音频: 2s静音 + 3s正弦波(模拟语音) + 2s静音 + 2s噪声
    silence = np.zeros(sr * 2, dtype=np.int16)
    speech = (np.sin(2 * np.pi * 200 * np.arange(sr * 3) / sr) * 8000).astype(np.int16)
    noise = (np.random.randn(sr * 2) * 2000).astype(np.int16)
    audio = np.concatenate([silence, speech, silence, noise, np.zeros(sr, dtype=np.int16)])
    pcm_bytes = audio.tobytes()
    
    stats = estimate_speech_coverage(pcm_bytes, sr)
    print(f"测试音频: {stats['total_seconds']:.0f}s 总长")
    print(f"语音检测: {stats['speech_seconds']:.1f}s ({stats['speech_ratio']*100:.0f}%) — {stats['num_segments']} 段")
    print(f"VAD 后: {stats['after_vad_seconds']:.1f}s")
    
    combined, segs = extract_speech_segments(pcm_bytes, sr=sr)
    print(f"\n提取的段:")
    for i, (s, e) in enumerate(segs):
        print(f"  seg{i}: {s/sr:.1f}s - {e/sr:.1f}s ({e-s} samples)")
