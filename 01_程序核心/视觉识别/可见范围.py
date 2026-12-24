"""Evidence scoped to one planner. Partial views never train respawn counts."""
EMPTY_TTL = .5
SWEEP_TTL = 6.5

class Sweep:
    def __init__(self):
        self.reset()

    def reset(self):
        self.pid = None
        self.times = {}

    def bind(self, pid):
        if pid != self.pid:
            self.reset()
            self.pid = pid

    def observe(self, motion, platform, frames, now):
        if len(frames) < 3 or platform.id != self.pid:
            return False
        mid = (platform.x_min + platform.x_max) / 2
        limits = ((platform.x_min, mid), (mid, platform.x_max))
        stamp = frames[-1][0]
        for i, bounds in enumerate(limits):
            empty=motion.route_station_empty(platform, bounds)
            if getattr(motion,"_route_frames",frames) is not frames:
                self.times.clear()
                return False
            if empty:
                self.times[i] = stamp
        return self.complete(now, stamp)

    def complete(self, now, stamp):
        return (len(self.times) == 2 and max(self.times.values()) == stamp
                and 0 <= now - stamp <= EMPTY_TTL
                and 0 <= now - min(self.times.values()) <= SWEEP_TTL)

    def covered(self, index, now):
        return index in self.times and 0 <= now - self.times[index] <= SWEEP_TTL
