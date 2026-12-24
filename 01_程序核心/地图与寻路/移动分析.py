import statistics


def calibrated(base, samples):
    recent = [v for v in samples[-16:] if .72*base <= v <= 1.28*base]
    if len(recent)<8:
        return base
    med = statistics.median(recent)
    if statistics.median(abs(v-med) for v in recent) > .09*base:
        return base
    return min(base*1.12,max(base*.88,med))


def retry_distance(base, failures):
    if not failures:
        return base
    return max(28,base + (-9 if failures%2 else 9))


def boundary_hold(memory, key, now, tracks, near, minimum):
    # Do not extend from another estimated frame or an unrelated target.
    if not memory.last or memory.streak<2 or memory.last[0]!=key:
        return False
    if not 0 <= now-memory.last[1] < .28 or not tracks:
        return False
    return len(memory.last[2].intersection(t[0] for t in near))>=minimum

    
def uncertain_suffix(expected,observed):
    """仅忽略编号缺失或编号后孤立的噪点，保留不同楼层和完整的其他地图名。"""
    import re
    match=re.fullmatch(r"(.+?[\u3400-\u9fff])([ivx]+)",expected)
    if not match:return False
    stem,number=match.groups()
    if observed==stem:return True
    if stem=="天空楼梯" and observed==stem+"乡":return True
    if not observed.startswith(expected) or len(observed)!=len(expected)+1:return False
    if observed[-1].isalnum() and not "\u3400"<=observed[-1]<="\u9fff":return False
    from 地图与寻路.地图名称 import _load
    import unicodedata
    known=_load()
    if any("".join(unicodedata.normalize("NFKC",name).split()).casefold()==observed
           for name in known.values() if isinstance(name,str)):return False
    return True

class MapCheck:
    source = warning = last = label = None
    streak = 0
    stamp = -100.

    def active(self,mid,now):
        return self.source and self.source[-1]==mid and self.warning and 0<=now-self.stamp<2

    def update(self,source,label,current,stamp,now):
        import unicodedata
        def norm(name):
            return ''.join(unicodedata.normalize('NFKC',name).split()).casefold()
        if self.source!=source or label!=self.label or not current or stamp is None or now-self.stamp>=2:
            self.source,self.label=source,label
            self.streak,self.last,self.warning,self.stamp=0,None,None,-100.
        if not current or stamp is None or not 0<=now-stamp<2 or not source[-1]:
            return None
        if stamp<=self.stamp:
            return self.warning
        self.stamp=stamp
        self.streak=self.streak+1 if self.last==norm(current) else 1
        self.last=norm(current)
        partial=uncertain_suffix(norm(label),self.last)
        self.warning=current if not partial and self.streak>=3 and self.last!=norm(label) and not label.isdigit() else None
        return self.warning
