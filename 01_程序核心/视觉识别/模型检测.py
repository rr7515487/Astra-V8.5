"""
YOLO 侦测器：载入你用『YOLO 模型训练器』训练出来的 best.onnx + model_meta.json
=========================================================================
- 模型格式：Ultralytics（yolo11 / yolov8）汇出的 ONNX，输出 [1, 4+类别数(+32), N]，没有内建 NMS
- 优先用 onnxruntime（有的话可以用 DirectML GPU），没有就用 OpenCV dnn
- 类别名称分成：
    主角色（含「主角」「角色」「player」）→ 用来辅助找人物、判断朝向（类别名结尾 _左/_右）
    负样本（宠物、其他玩家、NPC、怪物卡片…）→ 忽略
    掉落物（金币、枫币、铜币、掉落、drop、药水、卷轴、矿石）→ 另外回传
    其他 → 当作怪物
- detect() 回传和模板比对一样的 MobHit 清单，所以追踪器、打怪逻辑完全不用改
"""
from 配置与维护 import 目录布局 as _layout
import json
import os
import time
import threading
import 界面组件.预览性能 as _timing
from 配置与维护 import 运行状态 as _life
from typing import List

import cv2
import numpy as np

from 视觉识别.怪物检测 import MobHit

PLAYER_KEYS = ("主角", "角色", "player", "hero", "self")
NEG_KEYS = ("寵物", "宠物", "pet", "玩家", "其他人", "npc", "NPC", "卡片", "card", "負樣本", "负样本")
DROP_KEYS = ("金幣", "金币", "楓幣", "枫币", "銅幣", "铜币", "鈔票", "钞票", "錢袋", "钱袋", "掉落", "drop",
             "藥水", "药水", "卷軸", "卷轴", "礦石", "矿石", "meso", "item", "裝備", "装备", "高價值", "高价值",
             "強化", "强化", "技能書", "技能书", "[裝", "[装", "[卷", "equip", "scroll", "valuable")


def _base_and_dir(name: str):
    n = name.strip()
    for suf, d in (("_左", "left"), ("_右", "right"), ("_left", "left"), ("_right", "right"),
                   ("_Left", "left"), ("_Right", "right"), ("_中", "climb"),
                   ("_climb", "climb"), ("_爬", "climb")):
        if n.endswith(suf):
            return n[: -len(suf)], d
    return n, None


def classify(name: str) -> str:
    low = name.lower()
    if any(k.lower() in low for k in PLAYER_KEYS):
        return "player"
    if any(k.lower() in low for k in NEG_KEYS):
        return "neg"
    if any(k.lower() in low for k in DROP_KEYS):
        return "drop"
    return "mob"


class _GpuWorker85:
    """One mailbox per detector. The caller serializes submissions with _infer_lock."""
    IDLE = 1.0

    def __init__(self):
        self.cv = threading.Condition()
        self.job = None
        self.retired = False
        self.thread = threading.Thread(target=self._loop, name="Astra-GPU", daemon=True)

    def offer(self, job):
        with self.cv:
            if self.retired:
                return False
            self.job = job
            self.cv.notify()
            return True

    def retire(self):
        with self.cv:
            self.retired = True
            self.job = None
            self.cv.notify()

    def _loop(self):
        while True:
            with self.cv:
                if not self.cv.wait_for(lambda: self.retired or self.job is not None, self.IDLE):
                    self.retired = True
                if self.retired:
                    return
                job, self.job = self.job, None
            self._execute(*job)
            del job  # do not pin a frame or session during the idle interval

    @staticmethod
    def _execute(session, name, blob, tag, result, done, end, gpu):
        try:
            if _timing.clock() >= end:
                raise TimeoutError('任务已过期')
            with _timing.span('GPU执行' if gpu else 'CPU执行', tag):
                result["out"] = session.run(None, {name: blob})[0]
        except BaseException as exc:
            result["err"] = exc
        finally:
            done.set()


class YoloDetector:
    def __init__(self, model_path: str, conf: float = 0.30, iou: float = 0.45, threads: int = 2, device: str = "auto"):
        model_path = _layout.locate(model_path)
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"找不到 YOLO 模型：{model_path}")
        self.path = model_path
        self.conf, self.iou = conf, iou
        self.group_drops = True               # 掉落物信心 = 掉落物类别前 3 高加总（见 parse）
        meta_path = os.path.join(os.path.dirname(model_path), "model_meta.json")
        self.joint_y85 = False
        self.names = {}
        self.imgsz = (640, 640)
        if os.path.exists(meta_path):
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            self.names = {int(k): str(v) for k, v in (meta.get("names") or {}).items()}
            self.joint_y85 = meta.get("joint_review_y85") is True
            sz = meta.get("imgsz") or [640, 640]
            self.imgsz = (int(sz[0]), int(sz[1])) if isinstance(sz, (list, tuple)) else (int(sz), int(sz))
        self.kind = {i: classify(_base_and_dir(n)[0]) for i, n in self.names.items()}
        self.valuable_names = set()
        self._apply_class_kinds(meta_path)
        self.backend = ""
        self.on_gpu = False
        self._sess = None
        self.available_providers = ()
        self.initialization_error = ""
        self.directml_attempts = []
        self.inference_errors = 0
        self.requested_device = device
        self._infer_lock = threading.Lock()
        try:
            import onnxruntime as ort
            avail = ort.get_available_providers()
            self.available_providers = tuple(avail)
            cpu="CPUExecutionProvider"
            cuda="CUDAExecutionProvider"
            dml="DmlExecutionProvider"
            order={"cpu":[cpu],"cuda":[cuda,cpu],"directml":[dml,cpu]}.get(str(device).lower(),[cuda,dml,cpu])
            so=ort.SessionOptions()
            so.intra_op_num_threads=max(1,int(threads))
            so.inter_op_num_threads=1
            so.enable_mem_pattern=False
            so.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
            for provider in order:
                if provider not in avail:
                    if device!="auto":self.directml_attempts.append(f"{provider} 不可用，尝试下一后端")
                    continue
                for adapter in ([0,1] if provider==dml else [0]):
                    provs=[cpu] if provider==cpu else [(provider,{"device_id":adapter}),cpu]
                    try:
                        candidate=ort.InferenceSession(model_path,sess_options=so,providers=provs)
                        used=candidate.get_providers()[0]
                        if used!=provider:
                            self.directml_attempts.append(f"{provider} 适配器 {adapter} 返回 {used}，继续选择")
                            continue
                        self._sess=candidate
                        break
                    except Exception as exc:
                        self.directml_attempts.append(f"{provider} 初始化失败 {str(exc)[:150]}")
                if self._sess is not None:break
            if self._sess is None:raise RuntimeError("没有可用的 ONNX 推理后端")
            self._mk = (model_path, so, provs)            # 显卡出错时重建用
            self._in = self._sess.get_inputs()[0].name
            self._fix_from_onnx()
            used = self._sess.get_providers()[0] if self._sess.get_providers() else "?"
            self.backend = {"CUDAExecutionProvider": "onnxruntime·NVIDIA CUDA",
                            "DmlExecutionProvider": "onnxruntime·DirectML 显卡",
                            "CPUExecutionProvider": "onnxruntime·CPU"}.get(used, used)
            self.on_gpu = used != "CPUExecutionProvider"
        except Exception as exc:
            self.initialization_error = " ".join(str(exc).split())[:500]
            cv2.setNumThreads(max(1, int(threads)))
            try:
                self._net = cv2.dnn.readNetFromONNX(model_path)
            except cv2.error:                                   # 路径有中文时 OpenCV 读不到：改成先读进记忆体
                buf = np.fromfile(model_path, dtype=np.uint8)
                self._net = cv2.dnn.readNetFromONNX(buf)
            self.backend = "opencv-dnn·CPU"
        self.last_player_frame = None    # 真正喂给本次主角识别的画面
        self.last_player = None      # 最近一次侦测到的主角色 (x, y, w, h, 分数, 朝向)
        self.last_drops = []         # 最近一次侦测到的掉落物 [(x, y, w, h, 分数, 名称)]
        self.last_t = 0.0            # 最近一次侦测的时间
        self.infer_ms = 0.0          # 每张平均花几毫秒（显示在状态列，看得出有没有走显卡）

    def _fix_from_onnx(self):
        """没有 model_meta.json（例如只复制了 best.onnx 到别台电脑）或尺寸不对时，
        从模型本身读：输入尺寸（固定尺寸的模型一定要照它喂），以及 ultralytics 导出时写进去的类别名。"""
        try:
            shp = self._sess.get_inputs()[0].shape          # [1, 3, H, W]；动态尺寸会是字串/None
            h, w = shp[2], shp[3]
            if isinstance(h, int) and isinstance(w, int) and h > 0 and w > 0 and (h, w) != tuple(self.imgsz):
                self.imgsz = (h, w)
        except Exception:
            pass
        if self.names:
            return
        try:
            import ast
            md = self._sess.get_modelmeta().custom_metadata_map or {}
            names = md.get("names")
            if names:
                d = ast.literal_eval(names)
                self.names = {int(k): str(v) for k, v in (d.items() if isinstance(d, dict) else enumerate(d))}
                self.kind = {i: classify(_base_and_dir(n)[0]) for i, n in self.names.items()}
                self._apply_class_kinds(os.path.join(os.path.dirname(self.path), "model_meta.json"))
            if md.get("imgsz") and not isinstance(self._sess.get_inputs()[0].shape[2], int):
                sz = ast.literal_eval(md["imgsz"])
                self.imgsz = (int(sz[0]), int(sz[1])) if isinstance(sz, (list, tuple)) else (int(sz), int(sz))
        except Exception:
            pass

    def set_map(self, map_id, items=None):
        """换地图：掉落物只认这张图会掉的。
        items：这张图的怪会掉的物品 ID（北斗服务端掉落表）→ 换成模型的类别；
        没有就用训练集生成器设定里每张图的清单；都没有就全部类别都算。"""
        ids = None
        cmap = getattr(self, "drop_item_class", {}) or {}
        if items and cmap:
            ids = sorted({cmap[str(i)] for i in items if str(i) in cmap})
            self.allowed_src = "掉落表"
        if not ids:
            ids = (getattr(self, "map_drop_classes", {}) or {}).get(str(map_id))
            self.allowed_src = "训练设定"
        if ids:                                        # 卷轴都长得差不多：认成哪一种卷轴都算卷轴，全部保留
            ids = sorted(set(ids) | {i for i, k in self.kind.items()
                                     if k == "drop" and any(w in str(self.names.get(i, "")) for w in ("卷轴", "卷軸"))})
        self._allow_idx = np.array(sorted(ids), dtype=int) if ids else None
        self.allowed_map = str(map_id) if ids else None
        return len(ids) if ids else 0

    # 打死会变出别的怪（地图资料的出生点里没有）：企鹅王与白雪人 → 企鹅王
    MOB_SUMMONS = {"7130102": ["6130103"]}

    def set_map_mobs(self, mob_ids):
        """只认这张图的怪（地图出生点 + 会变出来的怪）。模型旁边的 model_meta.json 要有 mob_id_class（怪物ID → 类别）。
        缺少类别表或地图清单时不限制，已知无交集时禁止怪物框。回传认得的怪的名字清单。"""
        cmap = {str(k): int(v) for k, v in (getattr(self, "mob_id_class", None) or {}).items()}
        ids = {str(i) for i in (mob_ids or [])}
        for i in list(ids):
            ids.update(self.MOB_SUMMONS.get(i, []))
        allow = {cmap[i] for i in ids if i in cmap}
        self.mob_allow = allow if cmap and ids else None
        return [self.names.get(c, str(c)) for c in sorted(allow)]

    def _load_map_drops(self, man_path, man):
        """job_config_snapshot.json（和 dataset_manifest.json 同一个资料夹）：每张图选了哪些值钱物品 → 类别编号。"""
        self.map_drop_classes = {}
        try:
            with open(os.path.join(os.path.dirname(man_path), "job_config_snapshot.json"), encoding="utf-8") as f:
                job = json.load(f)
        except Exception:
            return {}
        cmap = {str(k): int(v) for k, v in (man.get("drop_class_id_map") or {}).items()}
        out = {}
        for mj in job.get("map_jobs") or []:
            mid = mj.get("map_id")
            ids = [cmap[str(i)] for i in (mj.get("selected_valuable_drop_ids") or []) if str(i) in cmap]
            if mid is not None and ids:
                out[str(mid)] = sorted(set(ids))
        self.map_drop_classes = out
        return out

    def _apply_class_kinds(self, meta_path):
        """
        掉落物『独立类别』时，类别名就是物品名（例如「赤红战神拳套」），光看名字分不出是怪还是掉落物。
        训练集生成器的 dataset_manifest.json 里有：哪些类别是怪（class_id_map）、哪些是值钱掉落物（drop_class_id_map）。
        找得到就照它分类，并把结果写回 model_meta.json 的 class_kinds（模型复制到别台电脑也认得）。
        """
        meta = {}
        try:
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            return
        kinds = meta.get("class_kinds")
        self.map_drop_classes = {k: list(v) for k, v in (meta.get("map_drop_classes") or {}).items()}
        self.drop_item_class = dict(meta.get("drop_item_class") or {})
        self.mob_id_class = dict(meta.get("mob_id_class") or {})
        if not kinds or not self.map_drop_classes or not self.drop_item_class:
            src = meta.get("source_data_yaml")
            man = None
            if src:
                p = src if os.path.isabs(src) else os.path.normpath(os.path.join(os.path.dirname(meta_path), src))
                cand = os.path.join(os.path.dirname(p), "dataset_manifest.json")
                if not os.path.exists(cand):
                    # 模型被复制到别的资料夹：到视觉系旁边的 yolo训练工具 里，用同一个训练集资料夹名去找
                    ds = os.path.basename(os.path.dirname(p))
                    for root in (os.getcwd(), os.path.dirname(os.getcwd())):
                        c2 = _layout.locate(os.path.join(root, "yolo训练工具", "1_WZ_YOLO_Generator", "outputs", ds,
                                          "dataset_manifest.json"))
                        if os.path.exists(c2):
                            cand = c2
                            break
                if os.path.exists(cand):
                    try:
                        with open(cand, encoding="utf-8") as f:
                            man = json.load(f)
                    except Exception:
                        man = None
            if man and (not self.map_drop_classes or not self.drop_item_class):
                md_ = self._load_map_drops(cand, man)
                self.drop_item_class = {str(k): int(v) for k, v in (man.get("drop_class_id_map") or {}).items()}
                meta["drop_item_class"] = self.drop_item_class
                if md_ or self.drop_item_class:
                    meta["map_drop_classes"] = md_
                    try:
                        with open(meta_path, "w", encoding="utf-8") as f:
                            json.dump(meta, f, ensure_ascii=False, indent=2)
                    except Exception:
                        pass
            if man and not kinds:
                kinds = {}
                for cid in (man.get("class_id_map") or {}).values():
                    kinds[str(cid)] = "mob"
                for cid in (man.get("drop_class_id_map") or {}).values():
                    kinds[str(cid)] = "valuable"
                if kinds:
                    meta["class_kinds"] = kinds
                    try:
                        with open(meta_path, "w", encoding="utf-8") as f:
                            json.dump(meta, f, ensure_ascii=False, indent=2)
                    except Exception:
                        pass
        for cid, k in (kinds or {}).items():
            try:
                i = int(cid)
            except ValueError:
                continue
            if i not in self.names:
                continue
            if k == "valuable":
                self.kind[i] = "drop"
                self._drop_idx = None
                self.valuable_names.add(_base_and_dir(self.names[i])[0])
            elif k == "mob" and self.kind.get(i) not in ("player", "neg"):
                self.kind[i] = "mob"

    INFER_TIMEOUT = 3.0      # 显卡推理超过几秒没回来就当成卡死

    def _run_guarded(self, blob):
        tag = _timing.model_token(blob)
        start = _timing.clock()
        deadline = start + self.INFER_TIMEOUT
        admitted = self._infer_lock.acquire(timeout=max(0.,deadline-_timing.clock()))
        try:
            _timing.record('推理等锁',(_timing.clock()-start)*1000,tag,failed=not admitted)
            if not admitted or _timing.clock() >= deadline:
                raise TimeoutError('推理排队超时')
            return self._run_serial(blob,tag,deadline)
        finally:
            if admitted:
                self._infer_lock.release()

    def _run_serial(self, blob, tag, deadline):
        if getattr(self, '_hung', False):
            if not self._rebuild(cpu=True, deadline=deadline):
                raise RuntimeError('推理会话已隔离，CPU 尚未就绪')
        gpu = self.on_gpu
        attr = '_gpu_worker85' if gpu else '_cpu_worker85'
        # Reserve time for fallback inside the same end-to-end timeout.
        reserve = min(.1,self.INFER_TIMEOUT*.20) if gpu else 0.
        end = deadline-reserve
        if _timing.clock() >= end:
            raise TimeoutError('剩余推理预算不足')
        res,done = {},threading.Event()
        job = (self._sess,self._in,blob,tag,res,done,end,gpu)
        worker = getattr(self,attr,None)
        if worker is None or not worker.offer(job):
            worker = _GpuWorker85()
            if not gpu:
                worker.thread.name = 'Astra-CPU'
            worker.offer(job)
            with _timing.span('推理线程启动',tag):
                _life.launch85(worker.thread)
            setattr(self,attr,worker)
        with _timing.span('推理等待',tag):
            completed = done.wait(max(0.,end-_timing.clock()))
        if not completed or _timing.clock()>end:
            worker.retire()
            setattr(self,attr,None)
            self._hung = True
            self.last_error = ('显卡' if gpu else 'CPU') + '推理超时'
            if gpu:
                self._rebuild(cpu=True,deadline=deadline)
            else:
                self._late_cpu85 = worker.thread
            raise RuntimeError(self.last_error)
        if "err" in res:
            if gpu and isinstance(res['err'],Exception):
                self._gpu_fail85 = getattr(self,'_gpu_fail85',0)+1
                if self._gpu_fail85 >= 3:
                    self._hung = True
                    self._rebuild(cpu=True,deadline=deadline)
            raise res['err']
        self._gpu_fail85 = 0
        return res["out"]

    def _rebuild(self, cpu=False, *, deadline=None):
        """Only the lock owner can adopt a fully validated candidate."""
        if deadline is None:
            deadline = _timing.clock()+self.INFER_TIMEOUT
        late = getattr(self,'_late_cpu85',None)
        if late is not None and late.is_alive():
            return False
        for attr in ('_gpu_worker85','_cpu_worker85'):
            worker = getattr(self,attr,None)
            if worker:
                worker.retire()
                setattr(self,attr,None)
        if _timing.clock()>=deadline:
            return False
        job = getattr(self,'_building85',None)
        if job is None:
            path,so,provs = self._mk
            if cpu:
                provs = ['CPUExecutionProvider']
            result = {}
            def build():
                try:
                    import onnxruntime as ort
                    with _timing.span('模型重建'):
                        session = ort.InferenceSession(path,sess_options=so,providers=provs or None)
                        name = session.get_inputs()[0].name
                        provider = session.get_providers()[0]
                        if not name or (cpu and provider != 'CPUExecutionProvider'):
                            raise RuntimeError('重建后端或输入无效')
                        result['candidate'] = (session,name,provider,(path,so,provs))
                except Exception as exc:
                    result['error'] = type(exc).__name__
            thread = _life.launch85(threading.Thread(target=build,name='Astra模型重建',daemon=True))
            job = self._building85 = (thread,result)
        thread,result = job
        thread.join(max(0.,deadline-_timing.clock()))
        if thread.is_alive() or _timing.clock()>=deadline:
            self.last_error = '模型重建超时'
            return False
        self._building85 = None
        if 'candidate' not in result:
            self.last_error = '重建失败 '+result.get('error','未知')
            return False
        session,name,provider,spec = result['candidate']
        self._sess,self._in,self._mk = session,name,spec
        self.on_gpu = provider != 'CPUExecutionProvider'
        if not self.on_gpu:
            self.backend = 'onnxruntime·CPU（故障回退）'
        self.rebuilt = getattr(self,'rebuilt',0)+1
        self._hung = False
        self._gpu_fail85 = 0
        return True

    # ---- 前处理：等比例缩放 + 补灰边（letterbox）----
    def _letterbox(self, img):
        ih, iw = self.imgsz
        h, w = img.shape[:2]
        r = min(iw / w, ih / h)
        nw, nh = int(round(w * r)), int(round(h * r))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((ih, iw, 3), 114, np.uint8)
        dx, dy = (iw - nw) // 2, (ih - nh) // 2
        canvas[dy:dy + nh, dx:dx + nw] = resized
        return canvas, r, dx, dy

    def _infer(self, img):
        blob = cv2.dnn.blobFromImage(img, 1 / 255.0, (img.shape[1], img.shape[0]), swapRB=True, crop=False)
        if self._sess is not None:
            try:
                with _timing.span('推理总段',_timing.model_token(img)):
                    out = self._run_guarded(blob)
                self._fails = 0
            except Exception as e:
                # 12/02：DirectML 偶尔推理失败（显卡太热 / 驱动重置 / 别的程式抢显卡），以前整个挂机就停了。
                # 现在：这一帧当作没看到东西；连续失败 3 次切换 CPU。
                self.inference_errors += 1
                self._fails = getattr(self, "_fails", 0) + 1
                self.last_error = repr(e)[:200]
                return np.zeros((1, 0, 4 + len(self.names)), np.float32)
        else:
            self._net.setInput(blob)
            with _timing.span('OpenCV执行',_timing.model_token(blob)):
                out = self._net.forward()
        return out

    def parse(self, out, r, dx, dy, frame_w, frame_h):
        """把模型输出 [1, 4+nc(+mask), N] 转成 [(x, y, w, h, 分数, 类别)]（原图座标，已做 NMS）。"""
        a = np.squeeze(out, 0)
        nc = len(self.names) if self.names else a.shape[0] - 4
        if a.shape[0] < a.shape[1] and a.shape[0] >= 4 + nc:
            a = a.T                                    # → [N, 4+nc(+...)]
        boxes, scores = a[:, :4], a[:, 4:4 + nc]
        cls = scores.argmax(1)
        conf = scores[np.arange(len(cls)), cls]
        # 掉落物分很多类时，长得像的装备会互相分掉分数（例如帽子 0.32、另一顶帽子 0.25…），
        # 单看最高那一类会偏低。这里把『掉落物类别前 3 高的分数加起来』当成「是值钱掉落物」的信心。
        di = getattr(self, "_drop_idx", None)
        if di is None:
            di = self._drop_idx = np.array([i for i, k in self.kind.items() if k == "drop" and i < nc], dtype=int)
        # 本图会掉的东西：只在这些类别里比（别张图才掉的类别不参与；没训练过的图 = 全部）
        da = getattr(self, "_allow_idx", None)
        da = di if da is None or not len(da) else da
        if len(di) and len(da):
            is_drop = np.isin(cls, di)
            ds = scores[:, da]
            best = da[ds.argmax(1)]
            top1 = ds.max(1)
            if self.group_drops and len(da) > 1:
                k = min(3, ds.shape[1])
                top = np.partition(ds, -k, axis=1)[:, -k:]
                # 最高那一类至少 0.25 才加总，避免一堆小分数凑过门槛
                g = np.where(top1 >= getattr(self, "group_top1", 0.25), np.minimum(1.0, top.sum(1)), top1)
            else:
                g = top1
            cls = np.where(is_drop, best, cls)
            conf = np.where(is_drop, g, conf)
        keep = conf >= self.conf
        if getattr(self,'joint_y85',False) and hasattr(cv2.dnn,'NMSBoxesBatched'):
            ids=[i for i,k in self.kind.items() if k=='player']
            keep |= (conf>=.20) & np.isin(cls,ids)
        mk = getattr(self, "mob_keep_conf", None)       # 怪物双门槛：低分也先留着，追踪器决定（已在追的才收）
        if mk is not None and mk < self.conf:
            mob_ids = [i for i, k_ in self.kind.items() if k_ == "mob"]
            if mob_ids:
                keep = keep | (np.isin(cls, mob_ids) & (conf >= mk))
        if di is not None and len(di):                 # 掉落物放宽到 0.15：分数低的也框出来给你看（捡不捡另外看门槛）
            keep = keep | (np.isin(cls, di) & (conf >= min(self.conf, 0.15)))
        boxes, conf, cls = boxes[keep], conf[keep], cls[keep]
        if len(conf) == 0:
            return []
        cx, cy, bw, bh = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
        x = (cx - bw / 2 - dx) / r
        y = (cy - bh / 2 - dy) / r
        w, h = bw / r, bh / r
        rects = [[float(x[i]), float(y[i]), float(w[i]), float(h[i])] for i in range(len(conf))]
        th = min(self.conf, 0.15, getattr(self, "mob_keep_conf", 1.0) or 1.0)
        idx = cv2.dnn.NMSBoxesBatched(rects, conf.tolist(), cls.tolist(), th, self.iou) \
            if hasattr(cv2.dnn, "NMSBoxesBatched") else cv2.dnn.NMSBoxes(rects, conf.tolist(), th, self.iou)
        out_list = []
        for i in np.array(idx).flatten():
            bx, by, bw_, bh_ = rects[i]
            right,bottom=min(frame_w,bx+bw_),min(frame_h,by+bh_)
            bx, by = max(0, bx), max(0, by)
            bw_,bh_=right-bx,bottom-by
            if bw_<1 or bh_<1:continue
            out_list.append((int(bx), int(by), int(bw_), int(bh_), float(conf[i]), int(cls[i])))
        return out_list

    def detect_all(self, frame):
        t0 = time.perf_counter()
        tag = _timing.token(frame)
        with _timing.span('模型缩放',tag):
            img, r, dx, dy = self._letterbox(frame)
        with _timing.model_frame(tag):
            out = self._infer(img)
        ms = (time.perf_counter() - t0) * 1000
        self.infer_ms = ms if self.infer_ms <= 0 else self.infer_ms * 0.8 + ms * 0.2
        with _timing.span('模型解析',tag):
            return self.parse(out, r, dx, dy, frame.shape[1], frame.shape[0])

    def detect(self, frame, exclude_boxes=()) -> List[MobHit]:
        """和 MobDetector.detect 一样的介面：回传怪物 MobHit 清单。主角色、掉落物另外记在属性里。"""
        H, W = frame.shape[:2]
        dets = self.detect_all(frame)
        review=[]
        mobs, drops, player, players = [], [], None, []
        for (x, y, w, h, sc, c) in dets:
            cx, cy = x + w // 2, y + h // 2
            if any(x0 <= cx <= x1 and y0 <= cy <= y1 for (x0, y0, x1, y1) in exclude_boxes):
                continue
            name = self.names.get(c, str(c))
            base, facing = _base_and_dir(name)
            k = self.kind.get(c, "mob")
            if k == "player":
                if getattr(self,'joint_y85',False):
                    review.append((x,y,w,h,sc,facing))
                    if sc<self.conf:continue
                players.append((x,y,w,h,sc,facing))
            elif k == "drop":
                drops.append((x, y, w, h, sc, base))
            elif k == "mob":
                ma = getattr(self, "mob_allow", None)
                if ma is not None and c not in ma:        # 这张图不会出现的怪（例如宠物小白雪人被认成怪）：不算
                    continue
                mobs.append(MobHit(base, x, y, w, h, sc, facing or "left"))
        # 仅剔除与更强负类高度重合的框，保留紧邻或局部重叠目标。
        negatives=[b for b in dets if self.kind.get(b[5])=="neg"]
        if negatives:
            def shadowed(m):
                for x,y,w,h,score,_ in negatives:
                    if score<m.score+.1:continue
                    iw=min(m.x+m.w,x+w)-max(m.x,x)
                    ih=min(m.y+m.h,y+h)-max(m.y,y)
                    if iw>0 and ih>0 and iw*ih>=.85*max(m.w*m.h,w*h):return True
                return False
            mobs=[m for m in mobs if not shadowed(m)]
        self.player_ambiguous70 = False
        players.sort(key=lambda p:p[4],reverse=True)
        self.candidates71 = (frame, tuple(players))
        if getattr(self,'joint_y85',False):
            self.review_y85=(frame,tuple(sorted(review,key=lambda p:-p[4])))
        if players:
            player=players[0]
            x,y,w,h=player[:4]
            # Overlapping left/right class boxes are one player. Well-separated
            # plausible player boxes are ambiguous; let the same-frame tag help.
            def separate(q):
                a,b,c,d=q[:4]
                return (abs((x+w/2)-(a+c/2))>max(22,.55*min(w,c)) or
                        abs((y+h/2)-(b+d/2))>max(26,.55*min(h,d)))
            if any(q[4]>=max(.40,player[4]-.20) and separate(q) for q in players[1:]):
                self.player_ambiguous70 = True
                player=None
        self.last_player, self.last_drops = player, drops
        self.last_player_frame = frame
        self.last_t = time.time()
        return mobs
