"""生成内存 WAV，不播放、不缓存。"""


def build_alarm_wav():
    import numpy as np
    import io
    import wave
    sr = 22050
    t = np.arange(int(sr * 0.3)) / sr
    parts = []
    for f in (1400, 950, 1400, 950):
        tone = np.sin(2 * np.pi * f * t) * np.minimum(1.0, np.minimum(t, t[::-1]) * 60)   # 头尾淡入淡出，不会喀一声
        parts.append(tone)
    sig = (np.concatenate(parts) * 32000).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(sig.tobytes())
    return buf.getvalue()
