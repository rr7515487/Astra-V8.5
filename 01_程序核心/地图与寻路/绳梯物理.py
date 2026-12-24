"""Shared platform-to-rope geometry. Map pixels, seconds, Y increases downwards."""
from dataclasses import dataclass
from math import ceil, floor, isfinite, sqrt

PAD = 4
MIN_RUN = 28

def vertical(ph, t, g):
    v = abs(ph['v0'])
    cap = ph.get('fall_cap', 670.)
    excess = max(0., t - (v + cap) / g)
    return -v*t + g*(t*t - excess*excess)/2

def landing_time(ph, rise):
    g, v, cap = ph.get('gravity', 2000.), abs(ph['v0']), ph.get('fall_cap', 670.)
    disc = v*v - 2*g*rise
    if disc < 0:
        return None
    if disc <= cap*cap:
        return (v + sqrt(disc))/g
    return (v+cap)/g + (disc-cap*cap)/(2*g*cap)

def crossing(ph, y, distance):
    return y + vertical(ph, distance/ph['walk'], ph.get('gravity',2000.))

def intersects(rope, foot):
    return rope.y1 + PAD <= foot <= rope.y2 - PAD

def upright(ph, ground, rope):
    # Nominal feet reference. Do not invent an extra hand height.
    top = ground - ph['v0']**2/(2*ph.get('gravity',2000.))
    # A stationary vertical jump crosses Y2 during ascent. Only running jumps
    # need the inset on both ends at the instant the character crosses X.
    return top <= rope.y2 and ground >= rope.y1+PAD and rope.y2-rope.y1>=2*PAD

@dataclass(frozen=True)
class Window:
    side: int
    lo: int
    hi: int
    @property
    def width(self):
        return self.hi-self.lo

    def aim(self, preferred, pad=6):
        # Leave some room on each side for sampling and steering.
        reserve = min(self.width/2, max(0, pad))
        return min(self.hi-reserve,max(self.lo+reserve,preferred))

def intervals(valid):
    start = last = None
    for x in valid:
        if last is not None and x!=last+1:
            yield start,last
            start = None
        if start is None:
            start = x
        last = x
    if start is not None:
        yield start,last

def on_level(ph, ground, rope, preferred, gravity):
    params = dict(ph,gravity=ph.get('gravity',gravity))
    end = landing_time(params, ground-rope.y2+PAD)
    if end is None:
        return None
    return min((d for d in range(MIN_RUN, floor(end*ph['walk'])+1)
                if intersects(rope,crossing(params,ground,d))),
               default=None,key=lambda d:abs(d-preferred))

def windows(ph, platform, rope, side, *, walls=(), platforms=(), target=None):
    """Enumerate all integer launch distances from a side, split by gaps and obstacles."""
    if side not in (-1,1) or rope.y2-rope.y1 < 2*PAD:
        return ()
    x = rope.x if target is None else target
    limits = [(x-edge)*side for edge in (platform.x_min,platform.x_max)]
    lower = max(MIN_RUN,ceil(min(limits)))
    upper = floor(max(limits))
    if lower>upper:
        return ()
    # An incline may make only part of the platform reachable.
    y_min = min([platform.y]+[seg[k] for seg in getattr(platform,'segments',()) for k in ('y1','y2')])
    end = landing_time(ph, y_min-rope.y2+PAD)
    if end is None:
        return ()
    upper = min(upper, floor(end*ph['walk']+1e-8))
    if upper<lower:
        return ()
    stop = x-side*upper
    low, high = sorted((x,stop))
    barriers = [(wx,top,bottom) for wx,top,bottom in walls if low<wx<high]
    decks = [p for p in platforms if p.id!=platform.id and p.x_min<high and p.x_max>low]
    def valid(d):
        launch = x-side*d
        h = platform.surface_y_at(launch)
        foot = crossing(ph,h,d)
        if not intersects(rope,foot):
            return False
        for wx,top,bottom in barriers:
            travel = side*(wx-launch)
            if 3<travel<d-3:
                y = crossing(ph,h,travel)
                if top+4<y and y-35<bottom-4:
                    return False
        # One-way ledges intercept only the descending arc, before the target.
        apex = abs(ph['v0'])*ph['walk']/ph.get('gravity',2000.)
        if d<=apex:
            return True
        for p in decks:
            a,b = sorted(((p.x_min-launch)*side,(p.x_max-launch)*side))
            a,b = max(apex,a),min(b,d-2)
            if b<=a:
                continue
            # Check endpoints and terrain vertices on piecewise linear slopes.
            knots=[a,b]
            for seg in getattr(p,'segments',()):
                for k in ('x1','x2'):
                    at=(seg[k]-launch)*side
                    if a<at<b:knots.append(at)
            above=False
            for at in sorted(knots):
                delta=crossing(ph,h,at)-p.surface_y_at(launch+side*at)
                if above and delta>=0:
                    return False
                above=delta<=0
        return True
    return tuple(Window(side,a,b) for a,b in intervals(d for d in range(lower,upper+1) if valid(d)))

def choose(options,preferred,pad=6):
    if not options:return None
    return min(options,key=lambda w:(max(0,pad*2-w.width),abs(w.aim(preferred,pad)-preferred),-w.width))

def by_x(ladders,x):
    """Legacy X-only requests must not silently pick the wrong stacked rope."""
    if not ladders:return None
    if x is None:return ladders[0] if len(ladders)==1 else None
    nearest=min(abs(l.x-x) for l in ladders)
    matches=[l for l in ladders if abs(l.x-x)==nearest]
    return matches[0] if len(matches)==1 else None

def walls_of(md):
    result=[]
    for f in md.raw.get('footholds',{}).values():
        if abs(f['x2']-f['x1'])<2 and abs(f['y2']-f['y1'])>=8:
            result.append((f['x1'],min(f['y1'],f['y2']),max(f['y1'],f['y2'])))
    return result

@dataclass(frozen=True)
class Launch:
    window: Window
    distance: int
    x: float
    ground: float
    at_rope: float

def plan(ph, platform, rope, side, *, walls=(), platforms=(), target=None, preferred=70, lag=0):
    target=rope.x if target is None else target
    options=windows(ph,platform,rope,side,walls=walls,platforms=platforms,target=target)
    pad=max(6,min(22,ph['walk']*(.035+max(0.,lag)*.5)))
    viable=[]
    for w in options:
        # A single boundary contact cannot be used as a repeatable running jump.
        if w.width<3:continue
        d=round(w.aim(preferred,pad))
        x=target-side*d
        ground=platform.surface_y_at(x)
        at=crossing(ph,ground,d)
        room=min(x-platform.x_min,platform.x_max-x)
        risk=(max(0,pad*2-w.width)*3+max(0,14-room)*2+
              max(0,12-min(at-rope.y1,rope.y2-at))+.3*abs(d-preferred))
        viable.append((risk,Launch(w,d,x,ground,at)))
    return min(viable, key=lambda value:value[0])[1] if viable else None

def approaches(ph, platform, rope, **kw):
    return tuple(launch for side in (1,-1) if (launch:=plan(ph,platform,rope,side,**kw)))

def select(choices,x):
    if not choices:return None
    def key(c):
        space=(c.x-x)*c.window.side
        return (space<0, max(0,24-space), abs(space),-c.window.width)
    return min(choices,key=key)

def points(ph,launch,target):
    """Sample the same arc in map coordinates for preview and playback."""
    return arc_points(ph,launch.x,launch.ground,target)

def arc_points(ph,x,y,target):
    return [(x+(target-x)*i/16,crossing(ph,y,abs(target-x)*i/16)) for i in range(1,17)]

@dataclass
class Attempt:
    """A launch observation, never an instruction to adjust movement."""
    lo: float
    hi: float
    distance: float
    observed: float
    expected_speed: float
    measured_speed: float = None

    def reason(self, *, stale=False, hit=False, wrong=False, interrupted=False):
        if interrupted:return "操作中断"
        if stale:return "定位过期或不可信"
        if hit:return "受击干扰"
        if wrong:return "抓到其他绳梯"
        if self.distance>self.hi:return "起跳过早"
        if self.distance<self.lo:return "起跳过晚"
        if self.measured_speed is not None and self.expected_speed>0:
            if self.measured_speed<.65*self.expected_speed:return "助跑速度不足"
            if self.measured_speed>1.4*self.expected_speed:return "位移速度异常"
        return "窗内未确认抓绳"

def observed_speed(a,b,side):
    """Only comparable samples from one platform, never extrapolated x_eff."""
    if not (a and b and a.pid==b.pid and a.pid is not None):return None
    if not all(getattr(a,k,None)==getattr(b,k,None) for k in ('map_id85','source_epoch85')):return None
    t,u=(getattr(s,'position_time85',None) for s in (a,b))
    if t is None or u is None or not .12<=u-t<=.42:return None
    x,y=(getattr(s,'x_raw',None) if getattr(s,'x_raw',None) is not None else s.x for s in (a,b))
    if x is None or y is None:return None
    return (y-x)*side/(u-t)

def low_start85(ph,platform,rope,x):
    if platform is None or x is None:return False
    if not platform.x_min+12<=rope.x<=platform.x_max-12:return False
    feet=platform.surface_y_at(rope.x)
    return (0<feet-rope.y2<=.7*ph["height"] and upright(ph,feet,rope)
            and (platform.x_max-platform.x_min<=210 or abs(x-rope.x)<=72))

def launch_speed85(measured,expected):
    return measured is None or .65*expected<=measured<=1.4*expected

