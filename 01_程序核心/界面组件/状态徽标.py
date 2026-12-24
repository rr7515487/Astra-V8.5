"""Original 22-pixel class portraits. A fixed palette per career."""
from functools import lru_cache
from 数据与分析.职业目录 import JOBS, named_job

COLORS = ('8fc8d7','eb9856','ee6965','ca4352','82aaff','6183d9','72d9c4','32ab9b',
          'a091ef','f47855','ee4048','7bc8fa','409aec','ffd86d','f0a941',
          '82d77e','b9e85e','75c841','64d9aa','21b794','ac8eed','8a89fa',
          '7355e8','e68bdd','cb4eb9','e8be72','ef8462','cc553f','72d2ee','39a6d4')


def resolve(value):
    aliases={'龙骑':'龙骑士','冰雷':'冰雷法师','火毒':'火毒法师','标飞':'刺客','刀飞':'侠客'}
    return named_job(aliases.get(value,value)) or JOBS[0]


@lru_cache(maxsize=32)
def sprite(name):
    from PIL import Image,ImageDraw
    job=resolve(name)
    ink='#101c2d'
    color='#'+COLORS[JOBS.index(job)]
    gem='#ffe482' if job.rank==3 else '#e3f6ff'
    im=Image.new('RGBA',(22,22))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((0,0,21,21),4,'#22394c',color)
    def poly(points,c):
        d.polygon(points,fill=c,outline=ink)
    poly([(2,21),(3,18),(9,15),(14,15),(19,18),(20,21)],color)
    poly([(5,8),(16,8),(17,13),(15,16),(12,18),(8,18),(5,15)],'#ffce9c')
    d.rectangle((6,10,15,11),'#db895e')
    for x in (8,13):
        d.rectangle((x,12,x+1,14),ink)
        d.point((x,12),'white')
    d.line((10,16,11,16),'#ad5242')
    family=job.key.split('.')[1]
    if family=='mage':
        poly([(2,10),(5,8),(9,2),(15,2),(18,5),(14,4),(16,8),(20,10)],color)
    elif family=='warrior':
        poly([(4,14),(4,6),(7,3),(14,3),(17,6),(17,14),(15,12),(15,9),(11,11),(6,9),(6,13)],color)
        for a in (0,1):
            poly([((21-x if a else x),y) for x,y in [(1,4),(6,7),(6,10),(3,9)]],gem)
    elif family=='archer':
        poly([(3,13),(4,7),(7,4),(14,3),(17,7),(18,13),(13,9),(5,10)],color)
        poly([(14,8),(16,3),(20,1),(18,6)],gem)
    elif family=='rogue':
        poly([(3,11),(5,5),(11,2),(16,5),(19,12),(12,9),(8,11)],color)
        poly([(5,14),(11,15),(16,14),(14,18),(9,19)],'#41516e')
    elif family=='pirate':
        poly([(2,5),(7,6),(8,3),(14,3),(16,6),(20,5),(17,10),(4,10)],color)
        d.line((6,11,15,14),ink)
        d.rectangle((12,12,15,14),ink)
    else:
        poly([(3,10),(6,5),(13,4),(17,8),(20,10)],color)
    d.line((7,8,14,8),ink)
    poly([(9,7),(11,4),(13,7),(11,10)],gem)
    d.point((11,7),'white')
    for i in range(job.rank):
        d.line((3+2*i,19,3+2*i,20),gem)
    return im.resize((44,44),Image.Resampling.NEAREST)
