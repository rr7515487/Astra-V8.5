# -*- coding: utf-8 -*-
"""
经验效率曲线（PIL 画，先画 2 倍大再缩小 → 线条平滑不锯齿）。
样式：蓝色折线 + 每个点小圆点 + 往下淡出的蓝色面积 + 虚线平均线 + 最后一点放大；
漏段画斜线阴影、线断开；big=True 时加 Y 轴刻度、时间、峰值标注。
"""
import time

from PIL import Image, ImageDraw, ImageFont

GOLD = (128, 187, 255)
GOLD_LINE = (104, 170, 250)
AVG = (107, 221, 177)
GRID = (56, 57, 64)
TXT = (140, 150, 170)
_FONTS = {}


def _font(size):
    if size not in _FONTS:
        f = None
        for fp in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf",
                   "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                   "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
            try:
                f = ImageFont.truetype(fp, size)
                break
            except Exception:
                continue
        _FONTS[size] = f or ImageFont.load_default()
    return _FONTS[size]


def _wan(v):
    if v >= 1e8:
        return f"{v / 1e8:.1f}亿"
    if v >= 1e4:
        return f"{v / 1e4:.0f}万" if v >= 1e5 else f"{v / 1e4:.1f}万"
    return f"{v:.0f}"


def render(w, h, pts, avg=None, bg=(15, 20, 30), big=False, empty_text="收集中…（约 20 秒后出现曲线）",
           window_sec=None):
    """pts：[(时间, 每小时速度, 前面有漏段)]。回传 PIL RGB 图（w×h）。"""
    S = 2
    W, H = max(20, int(w)) * S, max(16, int(h)) * S
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img, "RGBA")
    if window_sec and pts:
        t_end = pts[-1][0]
        pts = [p for p in pts if p[0] >= t_end - window_sec]
    if len(pts) < 2:
        f = _font(11 * S)
        tw = d.textlength(empty_text, font=f)
        d.text(((W - tw) / 2, H / 2 - 8 * S), empty_text, fill=TXT, font=f)
        return img.resize((W // S, H // S), Image.LANCZOS)

    left = 46 * S if big else 4 * S
    right = W - (8 * S if big else 6 * S)
    top = (18 if big else 6) * S
    bot = H - (18 * S if big else 4 * S)
    vals = [p[1] for p in pts]
    hi, lo = max(vals + [avg or 0]), min(vals + ([avg] if avg else []))
    span = max(hi - lo, hi * 0.2, 1.0)
    vmax, vmin = hi + span * 0.15, max(0.0, lo - span * 0.25)
    t0, t1 = pts[0][0], pts[-1][0]
    tspan = max(t1 - t0, 1.0)

    def X(t):
        return left + (t - t0) / tspan * (right - left)

    def Y(v):
        return bot - (v - vmin) / (vmax - vmin) * (bot - top)

    # 格线（＋刻度）
    for k in range(4):
        v = vmin + (vmax - vmin) * (k + 0.5) / 4
        y = Y(v)
        d.line([(left, y), (right, y)], fill=GRID, width=S)
        if big:
            lab = _wan(v)
            f = _font(10 * S)
            d.text((left - 6 * S - d.textlength(lab, font=f), y - 7 * S), lab, fill=TXT, font=f)
    if big:                                                    # 时间刻度
        f = _font(10 * S)
        n = 4
        for k in range(n + 1):
            t = t0 + tspan * k / n
            lab = time.strftime("%H:%M", time.localtime(t))
            x = X(t)
            tw = d.textlength(lab, font=f)
            d.text((min(max(left, x - tw / 2), right - tw), bot + 3 * S), lab, fill=TXT, font=f)

    # 分段（漏段把线断开）
    segs, cur = [], []
    for p in pts:
        if p[2] and cur:
            segs.append(cur)
            cur = []
        cur.append((X(p[0]), Y(p[1])))
    if cur:
        segs.append(cur)
    # 漏段：斜线阴影
    for a, b in zip(segs, segs[1:]):
        x0, x1 = a[-1][0], b[0][0]
        d.rectangle([x0, top, x1, bot], fill=(255, 255, 255, 10))
        step = 7 * S
        x = x0 - (bot - top)
        while x < x1:
            d.line([(max(x, x0), bot - max(0, x0 - x)), (min(x + (bot - top), x1), bot - min(bot - top, x1 - x))],
                   fill=(255, 255, 255, 22), width=S)
            x += step

    # 面积（往下淡出）
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    for sg in segs:
        if len(sg) >= 2:
            md.polygon([(sg[0][0], bot)] + sg + [(sg[-1][0], bot)], fill=255)
    grad = Image.new("L", (1, H), 0)
    for y in range(H):
        a = 0 if y > bot else int(70 * (1 - (y - top) / max(1, bot - top)) ** 1.3) if y >= top else 70
        grad.putpixel((0, y), max(0, a))
    grad = grad.resize((W, H))
    from PIL import ImageChops
    alpha = ImageChops.multiply(mask, grad)
    img.paste(Image.new("RGB", (W, H), GOLD), (0, 0), alpha)
    d = ImageDraw.Draw(img, "RGBA")

    # 平均线
    if avg:
        y = Y(avg)
        x = left
        while x < right:
            d.line([(x, y), (min(x + 5 * S, right), y)], fill=AVG, width=S)
            x += 9 * S
    # 曲线 + 点
    lw = 2 * S
    for sg in segs:
        if len(sg) >= 2:
            d.line(sg, fill=GOLD_LINE, width=lw, joint="curve")
    spacing = (right - left) / max(1, len(pts) - 1)
    if spacing >= 7 * S:
        r = 2 * S
        for sg in segs:
            for (x, y) in sg:
                d.ellipse([x - r, y - r, x + r, y + r], fill=GOLD, outline=bg, width=S)
    x, y = segs[-1][-1]
    r = 4.5 * S
    d.ellipse([x - r - S, y - r - S, x + r + S, y + r + S], fill=bg)
    d.ellipse([x - r, y - r, x + r, y + r], fill=GOLD)
    if big:                                                    # 峰值
        pk = max(pts, key=lambda p: p[1])
        px, py = X(pk[0]), Y(pk[1])
        f = _font(11 * S)
        lab = f"峰值 {_wan(pk[1])}/小时"
        tw = d.textlength(lab, font=f)
        d.line([(px, top), (px, bot)], fill=(255, 255, 255, 40), width=S)
        d.text((min(max(left, px - tw / 2), right - tw), max(0, py - 20 * S)), lab, fill=(235, 235, 235), font=f)
    return img.resize((W // S, H // S), Image.LANCZOS)
