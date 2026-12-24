"""
人物三重定位
============
① 名牌（可连同徽章）：主定位，最稳定（换装、动作、方向都不影响）
② 整体人物：备案；名牌被挡住（梯子、其他玩家、伤害数字）时改用身体定位
③ 人物特征（脸/帽子）：判断朝向（左/右）

所有模板都可以是带透明通道的 PNG（多边形标定时挖掉背景），
比对时只看不透明的部分，背景换了也不影响。
"""
from 配置与维护 import 目录布局 as _layout

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from contextlib import contextmanager
from threading import BoundedSemaphore

_deadline = ContextVar('locator_deadline', default=None)
_parallel = BoundedSemaphore(1)
_WORKERS = min(3, max(1, (os.cpu_count() or 2) // 2))


class FrameExpired(Exception):
    """没有完成整组比对的帧不能参与投票。"""


@contextmanager
def frame_budget(captured):
    marker = _deadline.set(captured + .350)
    try:
        yield
        _check(_deadline.get())
    finally:
        _deadline.reset(marker)


def _check(end):
    if end is not None and time.monotonic() > end:
        raise FrameExpired


def _ordered(items, search, full):
    """全图独立匹配并行，按模板顺序返回。局部检索及并发调用走串行。"""
    end = _deadline.get()
    def run(item):
        _check(end)
        return search(item)
    _check(end)
    n = min(len(items), _WORKERS)
    if full and n > 1 and _parallel.acquire(blocking=False):
        try:
            with ThreadPoolExecutor(n, thread_name_prefix='定位匹配') as pool:
                results = list(pool.map(run, items))
        finally:
            _parallel.release()
    else:
        results = [run(item) for item in items]
    _check(end)
    return results

from 界面组件 import 预览性能 as timing85
from typing import Optional

import cv2
import 视觉识别.图像读写 as cvio
import numpy as np

MATCH_THRESHOLD = 0.80        # 名牌
TAG_PART_THRESHOLD = 0.88     # 名牌分块比对的门槛（部分比对要严一点，避免认错）
BODY_THRESHOLD = 0.70         # 身体（动作会变，门槛低一点）
FACING_THRESHOLD = 0.60       # 特征
FACING_MARGIN = 0.05          # 左右分数要差多少才算确定
LOCAL_SEARCH_RADIUS = 150
FEET_ABOVE_TAG = 6
BODY_HEIGHT = 75
BODY_WIDTH = 50


class Template:
    """读取模板；有透明通道就做成遮罩。"""

    def __init__(self, path):
        img = cvio.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise FileNotFoundError(path)
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        if img.shape[2] == 4:
            alpha = img[:, :, 3]
            self.mask = np.ascontiguousarray(((alpha > 127) * 255).astype(np.uint8))
            if self.mask.min() == 255:          # 全不透明 = 没遮罩
                self.mask = None
            img = img[:, :, :3]
        else:
            self.mask = None
        self.bgr = np.ascontiguousarray(img)
        self.gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        self.h, self.w = self.gray.shape
        self.path = path

    def sub(self, x, y, w, h, name=""):
        """切出模板的一部分（遮罩保留比例太低就回传 None）。"""
        if w < 8 or h < 6:
            return None
        t = Template.__new__(Template)
        t.bgr = np.ascontiguousarray(self.bgr[y:y + h, x:x + w])
        t.gray = np.ascontiguousarray(self.gray[y:y + h, x:x + w])
        t.mask = None if self.mask is None else np.ascontiguousarray(self.mask[y:y + h, x:x + w])
        if t.mask is not None and (t.mask > 0).mean() < 0.3:
            return None
        t.h, t.w, t.path = h, w, f"{self.path} ({name})"
        return t

    def flipped(self):
        t = Template.__new__(Template)
        t.bgr = np.ascontiguousarray(self.bgr[:, ::-1])
        t.gray = np.ascontiguousarray(self.gray[:, ::-1])
        t.mask = None if self.mask is None else np.ascontiguousarray(self.mask[:, ::-1])
        t.h, t.w, t.path = self.h, self.w, self.path + " (镜像)"
        return t

    def match(self, img_gray, ox=0, oy=0):
        """回传 (分数, 左上角)。"""
        if img_gray.shape[0] < self.h or img_gray.shape[1] < self.w:
            return 0.0, None
        if self.mask is not None and img_gray.size>=45000 and img_gray.dtype==np.uint8:
            # Binary mask: three correlations for numerator, sum and sum of squares.
            # Center before squaring to reduce cancellation in light regions.
            kernel=getattr(self,"_weighted85",None)
            if kernel is None:
                mask=(self.mask!=0).astype(np.float32)
                n=max(1.,float(mask.sum()))
                template=(self.gray-float(cv2.mean(self.gray,mask=self.mask)[0])).astype(np.float32)*mask
                kernel=self._weighted85=(mask,n,template,float(cv2.norm(template)))
            mask,n,template,scale=kernel
            image=img_gray.astype(np.float32)-128.
            total=cv2.matchTemplate(image,mask,cv2.TM_CCORR)
            var=cv2.matchTemplate(image*image,mask,cv2.TM_CCORR)
            var-=total*total/n
            r=cv2.matchTemplate(image,template,cv2.TM_CCORR)
            flat=var<n
            np.maximum(var,1.,out=var)
            cv2.sqrt(var,var)
            r/=var*max(1e-6,scale)
            r[flat]=0.
            np.clip(r,-1,1,out=r)
        elif self.mask is not None:
            r = cv2.matchTemplate(img_gray, self.gray, cv2.TM_CCOEFF_NORMED, mask=self.mask)
            r = np.nan_to_num(r, nan=0.0, posinf=0.0, neginf=0.0)
            np.clip(r, -1, 1, out=r)
        else:
            r = cv2.matchTemplate(img_gray, self.gray, cv2.TM_CCOEFF_NORMED)
        _, s, _, loc = cv2.minMaxLoc(r)
        self._last_r = r
        return float(s), (loc[0] + ox, loc[1] + oy)

    def peaks(self, k=4):
        """上一次 match 的前 k 个高分位置（同一处附近只取一个）。回传 [(分数, (x, y)), ...]"""
        r = getattr(self, "_last_r", None)
        if r is None:
            return []
        r = r.copy()
        out = []
        for _ in range(k):
            _, s, _, loc = cv2.minMaxLoc(r)
            if s <= 0:
                break
            out.append((float(s), loc))
            x0, y0 = max(0, loc[0] - self.w // 2), max(0, loc[1] - self.h // 2)
            r[y0:loc[1] + self.h // 2 + 1, x0:loc[0] + self.w // 2 + 1] = -1
        return out


def _load(path) -> Optional[Template]:
    try:
        return Template(path) if path and os.path.exists(_layout.locate(path)) else None
    except Exception:
        return None


HUD_CUT = 0.90     # 画面下面 10% 是聊天列 / 状态列，不在那里找角色


def name_pair65(gray,tag):
    h,w=tag.shape
    if not (56<=h<=68 and 64<=w<=106 and gray.shape[0]>h and gray.shape[1]>w):return
    a=w//2-21
    name=tag[:18,a:a+42]
    guild=tag[21:40,a+1:a+32]
    if min(name.std(),guild.std())<28:return
    scores=cv2.matchTemplate(gray[:int(gray.shape[0]*HUD_CUT)],name,cv2.TM_CCOEFF_NORMED)
    _,score,_,(x,y)=cv2.minMaxLoc(scores)
    if score<.90 or x<a or x-a+w>gray.shape[1] or y+h>int(gray.shape[0]*HUD_CUT):return
    scores[max(0,y-6):y+7,max(0,x-10):x+11]=0
    if scores.max()>score-.045:return
    region=gray[y+19:y+42,x-7:x+40]
    match=cv2.minMaxLoc(cv2.matchTemplate(region,guild,cv2.TM_CCOEFF_NORMED))[1]
    if match>=.84:return min(score,match),(x-a,y)

def reacquire85(gray,patch,last):
    # A historical patch only proposes a search center. Require a unique peak
    # across the entire play area and verify the configured tag in this frame.
    if patch is None or last is None or patch.size==0 or patch.std()<=12:return
    h,w=patch.shape
    roi=gray[:int(gray.shape[0]*HUD_CUT)]
    if roi.shape[0]<h or roi.shape[1]<w:return
    # Reject obvious occlusion cheaply. Never confirm from the reduced image.
    if min(w,h)>=16 and roi.size>=200000:
        small=cv2.pyrDown(roi)
        coarse=cv2.matchTemplate(small,cv2.pyrDown(patch),cv2.TM_CCOEFF_NORMED)
        _,score,_,(cx,cy)=cv2.minMaxLoc(coarse)
        if score<.65 or max(abs(last[0]-2*cx),abs(last[1]-2*cy))<LOCAL_SEARCH_RADIUS-4:return
        _check(_deadline.get())
        # Verify the coarse peak cheaply before paying for full-resolution
        # ambiguity rejection on a frame with no usable name tag.
        x0,y0=max(0,2*cx-4),max(0,2*cy-4)
        probe=roi[y0:2*cy+h+5,x0:2*cx+w+5]
        if probe.shape[0]<h or probe.shape[1]<w:return
        if cv2.minMaxLoc(cv2.matchTemplate(probe,patch,cv2.TM_CCOEFF_NORMED))[1]<.939:return
        _check(_deadline.get())
    scores=cv2.matchTemplate(roi,patch,cv2.TM_CCOEFF_NORMED)
    _,peak,_,(x,y)=cv2.minMaxLoc(scores)
    if peak<.94 or max(abs(last[0]-x),abs(last[1]-y))<=LOCAL_SEARCH_RADIUS:return
    scores[max(0,y-6):y+7,max(0,x-8):x+9]=-1
    # Keep the old two-radius limit on small images, scale modestly on larger views.
    if abs(last[0]-x)>max(2*LOCAL_SEARCH_RADIUS,gray.shape[1]//4):return
    if abs(last[1]-y)>max(2*LOCAL_SEARCH_RADIUS,int(gray.shape[0]*.4)):return
    if scores.max()<peak-.045:return x,y


class PlayerLocator:
    """
    detect(frame) 回传 dict：
      found, score, source("名牌"/"身体"), center, feet, bbox, tag_box,
      facing("left"/"right"/None), facing_score
    和旧的 PlayerDetector.detect() 栏位相容。
    """

    def __init__(self, nametag=None, body=None, body_tag_offset=None, feature_left=None, feature_right=None,
                 body_facing=None,dx=0,dy=0):
        self.dx,self.dy=int(dx or 0),int(dy or 0)
        self.tag = _load(nametag)
        # 名牌分块：整块比不上时（被宠物名牌、UI、前景挡住一部分），用任何一块吻合就推回整块位置
        #   上半＝泡泡　下半＝徽章　左半　右半
        self.tag_parts = []
        if self.tag is not None:
            h, w = self.tag.h, self.tag.w
            boxes = [("上半", 0, 0, w, h // 2), ("左半", 0, 0, w // 2, h), ("右半", w // 2, 0, w - w // 2, h)]
            if h >= 24:
                boxes.insert(1, ("下半", 0, h // 2, w, h - h // 2))
            # 再切 6 个互相重叠的小块（上左/上中/上右/下左/下中/下右），用来投票
            if w >= 36 and h >= 16:
                cw, chh = int(w * 0.45), h // 2
                for row, yy in (("上", 0), ("下", h - chh)):
                    for col, xx in (("左", 0), ("中", (w - cw) // 2), ("右", w - cw)):
                        boxes.append((row + col, xx, yy, cw, chh))
            for name, x, y, bw, bh in boxes:
                part = self.tag.sub(x, y, bw, bh, name)
                if part is not None:
                    self.tag_parts.append((part, x, y))
        self.body = _load(body)
        self.body_flip = self.body.flipped() if self.body is not None else None   # 转身后的身体
        self.body_facing = body_facing if body_facing in ("left", "right") else None  # 身体模板里角色面向
        self.body_tag_offset = body_tag_offset      # 名牌左上角 - 身体左上角
        fl, fr = _load(feature_left), _load(feature_right)
        # 只标定一边时，另一边用镜像
        if fl is None and fr is not None:
            fl = fr.flipped()
        if fr is None and fl is not None:
            fr = fl.flipped()
        self.feat = {"left": fl, "right": fr}
        self.last_tag = None
        self.last_body = None
        self._last_full_parts = 0.0

    # ---- 朝向防抖 ----
    def lock_facing(self, facing, seconds=0.45):
        """放技能时呼叫：技能光效会盖住脸，这段时间朝向固定，不会因为光效误判转身。"""
        if facing in ("left", "right"):
            self._facing = facing
        self._facing_lock = time.time() + seconds
        self._facing_pending = (None, 0)

    def _stable_facing(self, raw, score, margin):
        """把每帧的朝向判断变稳：很有把握就马上换；普通把握要连续 2 帧一样才换；看不出来就保留上一次。"""
        now = time.time()
        cur = getattr(self, "_facing", None)
        if now < getattr(self, "_facing_lock", 0):
            return cur
        if raw is None:
            self._facing_pending = (None, 0)
            return cur
        if cur is None or (score >= 0.75 and margin >= 0.10):
            self._facing, self._facing_pending = raw, (None, 0)
            return raw
        if raw == cur:
            self._facing_pending = (None, 0)
            return cur
        pd, n = getattr(self, "_facing_pending", (None, 0))
        n = n + 1 if pd == raw else 1
        self._facing_pending = (raw, n)
        if n >= 2:
            self._facing, self._facing_pending = raw, (None, 0)
        return self._facing

    @property
    def ready(self):
        return self.tag is not None or self.body is not None

    # ---- 局部搜寻 → 全画面 ----
    @staticmethod
    def _tag_color_cost(tpl, frame, xy):
        if frame is None or not hasattr(tpl,"bgr"):return None
        x,y=xy
        crop=frame[y:y+tpl.h,x:x+tpl.w,:3]
        if crop.shape!=tpl.bgr.shape:return None
        # Compare chromatic pixels only. Shadows and white text carry no identity.
        ref=tpl.bgr.astype(np.int16)
        use=(ref.max(2)-ref.min(2)>=38)&(ref.max(2)>60)
        if getattr(tpl,"mask",None) is not None:use &= tpl.mask>0
        if use.sum()<max(12,use.size*.07):return None
        delta=ref[use]-crop[use].astype(np.int16)
        return float(np.median(delta.max(1)-delta.min(1)))

    def _find(self, tpl, gray, last, th, color_frame=None, local_only=False):
        H, W = gray.shape
        if last is not None:
            r = LOCAL_SEARCH_RADIUS
            x0, y0 = max(0, last[0] - r), max(0, last[1] - r)
            x1, y1 = min(W, last[0] + tpl.w + r), min(H, last[1] + tpl.h + r)
            s, loc = tpl.match(gray[y0:y1, x0:x1], x0, y0)
            if s >= th or local_only:
                return s, loc
        s, loc = tpl.match(gray)
        if s < th:
            return s, loc
        # 全画面找：可能同时有好几个像的地方（例如组队视窗里也有你的名字）。
        # 分数差不多时，选离画面中间近的（镜头跟着角色，角色通常在画面中间附近）
        cands = [c for c in tpl.peaks(4) if c[0] >= th]
        if len(cands) > 1:
            cx, cy = W / 2, H * 0.55
            diag = (W * W + H * H) ** 0.5

            def cost(c):
                (px, py) = c[1]
                d = ((px + tpl.w / 2 - cx) ** 2 + (py + tpl.h / 2 - cy) ** 2) ** 0.5
                return (1 - c[0]) + 0.35 * d / diag
            if color_frame is not None:
                near=[c for c in cands if c[0]>=s-.035]
                if len(near)>1:
                    colors=[self._tag_color_cost(tpl,color_frame,c[1]) for c in near]
                    if None not in colors and min(colors)<32 and max(colors)-min(colors)>45:
                        return min((c for c,v in zip(near,colors) if v<=min(colors)+20),key=cost)
            sc, lc = min(cands, key=cost)
            return sc, lc
        return s, loc

    def _from_tag(self, tx, ty, tw, th):
        cx = tx + tw // 2
        feet = (cx, ty - FEET_ABOVE_TAG)
        center = (cx, feet[1] - BODY_HEIGHT // 2)
        bbox = (cx - BODY_WIDTH // 2, feet[1] - BODY_HEIGHT, BODY_WIDTH, BODY_HEIGHT)
        return feet, center, bbox

    def detect(self, frame):
        end = _deadline.get()
        _check(end)
        if end is None:
            return self._locate85(frame)
        keys=("_tag_patch85","last_tag","last_body","_seen_at","_last_full_parts","_facing","_facing_pending")
        saved={k:vars(self)[k] for k in keys if k in vars(self)}
        try:
            result=self._locate85(frame)
            _check(end)
            return result
        except FrameExpired:
            for key in keys:
                if key in saved:setattr(self,key,saved[key])
                else:vars(self).pop(key,None)
            raise

    def _accept_tag85(self, res, loc):
        self.last_tag = loc
        tx, ty = loc
        feet, center, bbox = self._from_tag(tx, ty, self.tag.w, self.tag.h)
        # 有身体模板时，用身体模板的大小当角色框（比预设的 50x75 准）
        if self.body is not None and self.body_tag_offset:
            bx, by = tx - self.body_tag_offset[0], ty - self.body_tag_offset[1]
            self.last_body=(bx,by)
            bbox = (bx, by, self.body.w, self.body.h)
            center = (bx + self.body.w // 2, by + self.body.h // 2)
        res.update(found=True, source="名牌", tag_box=(tx, ty, self.tag.w, self.tag.h),
                   feet=feet, center=center, bbox=bbox)

    def _locate85(self, frame):
        _check(_deadline.get())
        trace85 = timing85.token(frame)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # 画面最下面是聊天列 + 状态列（左下角也写着你的角色名字）：名牌被宠物名字挡住、改用分块比对时，
        # 『名字那一块』会对到状态列上的名字（分数 1.00），角色位置就整个跑到左下角。那一条直接不找。
        gray[int(gray.shape[0] * HUD_CUT):, :] = 0
        res = {"found": False, "score": 0.0, "source": "", "facing": None, "facing_score": 0.0}

        # 短暂遮挡时优先检查最近一次可信位置，不把预测当成识别。
        recent=time.monotonic()-getattr(self,"_seen_at",-100)<.32
        if not recent:
            self._tag_patch85=None
            self.last_tag=self.last_body=None
            if time.time() >= getattr(self, "_facing_lock", 0):
                self._facing = None
                self._facing_pending = (None, 0)
        # 预算不足时沿用过期帧处理，禁止将未完成搜索报告为人物丢失。
        deadline=_deadline.get()
        if deadline is not None and deadline-time.monotonic() < (.003 if recent and self.last_tag is not None else .015):
            raise FrameExpired
        if recent and gray.size and cv2.minMaxLoc(gray)[1]==0:
            self._facing_pending=(None,0)
            return res
        # ① 名牌
        if self.tag is not None:
            with timing85.span('名牌搜索',trace85):
                s, loc = self._find(self.tag, gray, self.last_tag, MATCH_THRESHOLD, frame, local_only=recent)
            _check(_deadline.get())
            # 分块比对：知道上次位置时只在附近找（快）；完全跟丢时全画面找，但每秒最多一次（慢）
            can_parts = self.last_tag is not None or time.time() - self._last_full_parts > 1.0
            end=_deadline.get()
            search_tag=self.last_tag
            patch=getattr(self,'_tag_patch85',None)
            if (recent and s<.70 and search_tag and patch is not None
                    and patch.shape==self.tag.gray.shape and (end is None or end-time.monotonic()>=.035)):
                tx,ty=search_tag
                if not np.array_equal(gray[ty:ty+self.tag.h,tx:tx+self.tag.w],patch):
                    hint=reacquire85(gray,patch,search_tag)
                    _check(end)
                    if hint is not None:
                        search_tag=hint
                        s,loc=self._find(self.tag,gray,hint,MATCH_THRESHOLD,frame,local_only=True)
                        res['expanded85']=True
                        if s<MATCH_THRESHOLD and abs(hint[1]-ty)>LOCAL_SEARCH_RADIUS:
                            # Only shortcut when multiple configured fragments agree
                            # on the unique full-resolution peak in this frame.
                            votes85=0
                            for piece,dx,dy in self.tag_parts:
                                _check(end)
                                px,py=hint[0]+dx,hint[1]+dy
                                x0,y0=max(0,px-6),max(0,py-6)
                                score85,at85=piece.match(gray[y0:py+piece.h+6,x0:px+piece.w+6],x0,y0)
                                if score85>=TAG_PART_THRESHOLD and at85==(px,py):
                                    votes85+=1
                                    if votes85>=2:
                                        s,loc=max(score85,MATCH_THRESHOLD),hint
                                        res['partial']='垂直复核·2块投票'
                                        break
                        _check(end)
            if s < MATCH_THRESHOLD and (end is None or end-time.monotonic()>=.025):
                with timing85.span('名字复核',trace85):
                    pair=name_pair65(gray,self.tag.gray)
                if pair:
                    s,loc=pair
                    res['partial']='名字与公会复核'
                    res.pop('expanded85',None)
            _check(end)
            if s < MATCH_THRESHOLD and can_parts and (end is None or end-time.monotonic()>=(.006 if recent else .035)):
                if self.last_tag is None:
                    self._last_full_parts = time.time()
                # 每一块各自比对 → 推回整块名牌的位置 → 投票：推出来的位置相差 6px 内算同一票
                parts_start85 = timing85.clock()
                votes = []
                def match_part(item):
                    part, ox, oy = item
                    last = (search_tag[0] + ox, search_tag[1] + oy) if search_tag else None
                    return self._find(part, gray, last, TAG_PART_THRESHOLD, local_only=recent)
                matches = _ordered(self.tag_parts, match_part, not recent and gray.size >= 200000)
                for (part, ox, oy), (s2, loc2) in zip(self.tag_parts, matches):
                    if s2 >= TAG_PART_THRESHOLD:
                        votes.append((s2, (loc2[0] - ox, loc2[1] - oy), part.path.split("(")[-1].rstrip(")")))
                timing85.record('分块搜索',(timing85.clock()-parts_start85)*1000,trace85)
                best_part = None
                if votes:
                    clusters = []
                    for v in sorted(votes, key=lambda t: -t[0]):
                        for c in clusters:
                            if abs(c[0][1][0] - v[1][0]) <= 6 and abs(c[0][1][1] - v[1][1]) <= 6:
                                c.append(v)
                                break
                        else:
                            clusters.append([v])
                    # 丢失全局位置后，不用一块可能与宠物/路人相似的名牌重建位置。
                    best_c = max(clusters, key=lambda c: (len(c), sum(t[0] for t in c)))
                    if len(best_c) == 1:
                        score, origin, _ = best_c[0]
                        if (self.last_tag is None or score < 0.90
                                or max(abs(a - b) for a, b in zip(origin, self.last_tag)) > 24):
                            best_c = []
                    if best_c:
                        xs = sorted(t[1][0] for t in best_c)
                        ys = sorted(t[1][1] for t in best_c)
                        best_part = (best_c[0][0], (xs[len(xs) // 2], ys[len(ys) // 2]),
                                     f"{len(best_c)}块投票" if len(best_c) > 1 else best_c[0][2])
                if best_part:
                    x, y = best_part[1]
                    if not (0 <= x <= gray.shape[1]-self.tag.w and
                            0 <= y <= int(gray.shape[0]*HUD_CUT)-self.tag.h):
                        best_part = None
                if best_part:
                    s, loc = max(best_part[0], MATCH_THRESHOLD), best_part[1]
                    res["partial"] = best_part[2]
            if res.get('expanded85') and s>=MATCH_THRESHOLD and max(abs(loc[0]-search_tag[0]),abs(loc[1]-search_tag[1]))>6:
                s,loc=0.,None
            res["tag_score"]=s
            res["score"] = s
            if s >= MATCH_THRESHOLD:
                self._accept_tag85(res,loc)
            elif not recent:
                self.last_tag = None

        # ② 名牌找不到 → 身体
        end=_deadline.get()
        _check(end)
        if not res["found"] and self.body is not None and (end is None or end-time.monotonic()>=(.005 if recent else .025)):
            body_start85 = timing85.clock()
            def match_body(template):
                return self._find(template, gray, self.last_body, BODY_THRESHOLD, local_only=recent)
            (s, loc), (s2, loc2) = _ordered(
                (self.body, self.body_flip), match_body, not recent and gray.size >= 200000)
            timing85.record('身体双向搜索',(timing85.clock()-body_start85)*1000,trace85)
            if s2 > s:
                s, loc = s2, loc2
            res["body_score"] = s
            if s >= BODY_THRESHOLD:
                self.last_body = loc
                bx, by = loc
                bbox = (bx, by, self.body.w, self.body.h)
                center = (bx + self.body.w // 2, by + self.body.h // 2)
                if self.body_tag_offset and self.tag is not None:
                    tx, ty = bx + self.body_tag_offset[0], by + self.body_tag_offset[1]
                    self.last_tag=(tx,ty)
                    tag_box = (tx, ty, self.tag.w, self.tag.h)
                    feet = (tx + self.tag.w // 2, ty - FEET_ABOVE_TAG)
                else:
                    tag_box = None
                    feet = (center[0], by + self.body.h)
                res.update(found=True, source="身体", score=s, tag_box=tag_box, feet=feet,
                           center=center, bbox=bbox)
            elif not recent:
                self.last_body = None

        if res.get('source')=='身体':
            self._tag_patch85=None
        if res.get('source')=='名牌' and self.last_tag is not None:
            tx,ty=self.last_tag
            self._tag_patch85=gray[ty:ty+self.tag.h,tx:tx+self.tag.w].copy()
        if not res["found"] and end is not None and end-time.monotonic() < (.006 if recent else .035):
            raise FrameExpired
        if res["found"]:
            self._seen_at=time.monotonic()
        else:
            self._facing_pending = (None, 0)
        # ③ 朝向：有特征模板就用特征；没有的话用「身体原图 vs 身体镜像」哪个比较像
        if res["found"]:
            bx, by, bw, bh = res["bbox"]
            pad = 25
            H, W = gray.shape
            x0, y0 = max(0, bx - pad), max(0, by - pad)
            x1, y1 = min(W, bx + bw + pad), min(H, by + bh + pad)
            roi = gray[y0:y1, x0:x1]
            sl = sr = None
            if self.feat["left"] is not None:
                sl, _ = self.feat["left"].match(roi)
                sr, _ = self.feat["right"].match(roi)
                res["facing_by"] = "特征"
            elif self.body is not None and self.body_facing:
                so, _ = self.body.match(roi)          # 和标定时同方向
                sf, _ = self.body_flip.match(roi)     # 反方向
                same, other = self.body_facing, ("right" if self.body_facing == "left" else "left")
                sl, sr = (so, sf) if same == "left" else (sf, so)
                res["facing_by"] = "身体"
            if sl is not None:
                best = max(sl, sr)
                raw = None
                if best >= FACING_THRESHOLD and abs(sl - sr) >= FACING_MARGIN:
                    raw = "left" if sl > sr else "right"
                res["facing_score"] = best
                res["facing_scores"] = (sl, sr)
                res["facing"] = self._stable_facing(raw, best, abs(sl - sr))
        if self.tag is not None:
            from 配置与维护.诊断与恢复 import diag
            if res.get("tag_box") and res.get("found") and (self.dx or self.dy):
                for key in ("feet","center","bbox"):
                    x,y,*tail=res[key]
                    res[key]=(x+self.dx,y+self.dy,*tail)
            diag.record(self,res)
        return res


def body_tag_offset_from(frame, nametag_path, body_box):
    """标定身体时：在同一张画面找名牌，记录名牌相对身体框的位置。"""
    tag = _load(nametag_path)
    if tag is None:
        return None
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    bx, by, bw, bh = body_box
    # 名牌在身体下方附近找
    x0, y0 = max(0, bx - 80), max(0, by)
    x1, y1 = min(gray.shape[1], bx + bw + 80), min(gray.shape[0], by + bh + 80)
    s, loc = tag.match(gray[y0:y1, x0:x1], x0, y0)
    if s < MATCH_THRESHOLD:
        return None
    return [loc[0] - bx, loc[1] - by]


def auto_mask(bgr, tol=28):
    """自动去背：取四个角的颜色当背景色，和背景颜色接近的像素挖掉（从边缘连通的才挖）。"""
    h, w = bgr.shape[:2]
    corners = np.array([bgr[0, 0], bgr[0, w - 1], bgr[h - 1, 0], bgr[h - 1, w - 1]], dtype=np.int32)
    diff = np.min(np.stack([np.abs(bgr.astype(np.int32) - c).sum(axis=2) for c in corners]), axis=0)
    bg = (diff <= tol).astype(np.uint8)
    # 只挖和边框连通的背景（避免把中间同色的部分也挖掉）
    n, labels = cv2.connectedComponents(bg, connectivity=4)
    edge = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))) - {0}
    mask = np.full((h, w), 255, np.uint8)
    for lab in edge:                       # label 0 是「非背景」像素，其他 label 是背景连通块
        mask[labels == lab] = 0
    return mask


def save_with_mask(path, bgr, mask=None):
    """存成 PNG；有遮罩就存成透明背景。"""
    if mask is None:
        cvio.imwrite(path, bgr)
    else:
        cvio.imwrite(path, np.dstack([bgr, mask]))
