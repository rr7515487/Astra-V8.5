"""低音量、渐入渐出的本地提示音。"""
import io, wave
from functools import lru_cache
import numpy as np

NOTES = {"枫叶风铃": (659,988,831,1175), "星光轻铃": (523,659,784), "晨间木琴": (392,523,392), "柔和双音": (440,554), "低音提醒": (330,294,330)}
CHOICES = (*NOTES, "原版警报")

@lru_cache(maxsize=12)
def tone(name="", volume=100):
    rate = 22050
    notes = NOTES.get(name, NOTES["星光轻铃"])
    t = np.arange(int(rate*.66))/rate
    y = np.zeros(rate*2)
    for i, freq in enumerate(notes):
        start = int(i*.32*rate)
        env = np.minimum(1,t/.035)*np.exp(-5*t)*np.minimum(1,(.66-t)/.08)
        if name == "枫叶风铃":
            phase = 2*np.pi*freq*t
            bell = np.sin(phase)+.19*np.sin(phase*2.01)*np.exp(-7*t)+.06*np.sin(phase*3.98)*np.exp(-12*t)
            env = np.minimum(1,t/.013)*np.exp(-5.6*t)*np.minimum(1,(.66-t)/.09)
            y[start:start+len(t)] += .72*env*bell
        else:
            y[start:start+len(t)] += env*np.sin(2*np.pi*freq*t)
    out = io.BytesIO()
    with wave.open(out,"wb") as f:
        f.setparams((1,2,rate,0,"NONE",""))
        f.writeframes((y*9200*max(0,min(volume,100))/100).astype("<i2").tobytes())
    return out.getvalue()
