"""Fuel values are dry burn units. Each active component contributes to the flame."""
from dataclasses import dataclass
from math import ceil, isfinite
from . import forage as f


@dataclass(frozen=True)
class Fuel:
    units: int
    rate: float
    heat: float
    size: float
    smoke: float


TYPES = {
    144: Fuel(240,1,1,1,.52), 143: Fuel(48,1.22,.8,1.12,.35),
    f.DRY: Fuel(58,1.35,.87,1.26,.23), f.DEADWOOD: Fuel(195,1.11,.91,1.13,.32),
    f.HARDWOOD: Fuel(300,.76,1.35,.86,.18), f.DRIFT: Fuel(150,.91,.76,.84,1.36),
    f.REED: Fuel(32,1.6,.49,1.23,.82), 147: Fuel(26,1.65,.4,1.18,1.36),
    149: Fuel(42,.93,.58,.68,1.52), f.HERB: Fuel(22,1.16,.36,.66,1.42),
    f.RESIN: Fuel(100,1.5,1.74,1.59,1.15), f.KINDLING: Fuel(288,1.2,1.45,1.49,.67),
    f.TORCH: Fuel(150,1.15,1.21,1.22,.78), f.MAT: Fuel(110,1.36,.7,1.31,.92),
    f.BASKET: Fuel(125,1.24,.79,1.08,.86), f.MARK: Fuel(113,1,.82,.89,.65),
    f.BUG_NET: Fuel(70,1.35,.7,.94,.9), f.CRAB_NET: Fuel(88,1.2,.8,.96,.8),
}


def available(g):
    return [i for i in TYPES if g.own(i)]


def default(g,product):
    if product in TYPES:
        return {product:1}
    item = next(iter(available(g)),None)
    if item is None:
        return {}
    return {item:2 if item==143 and g.inventory[item]>=2 else 1}


def check(values,stock=False):
    if not isinstance(values,dict):
        raise ValueError("燃料记录错误")
    result = {}
    for i,n in values.items():
        if int(i) not in TYPES or type(n) not in ((int,float) if stock else (int,)) or not isfinite(n) or not 0<n<=1000000:
            raise ValueError("燃料数量错误")
        result[int(i)] = n
    return result


def mix(t,add=None):
    # Before the first addition a legacy hearth is a bed of logs.
    blend = dict(t.blend or ({144:t.fuel} if t.fuel else {}))
    for item,n in (add or {}).items():
        blend[item] = blend.get(item,0)+TYPES[item].units*n
    return blend


def profile(blend):
    if not blend:
        return TYPES[144]
    total = sum(blend.values())
    # Weight each fuel by the share of time it can sustain a flame.
    seconds = sum(n/TYPES[i].rate for i,n in blend.items())
    def mean(key):
        return sum(getattr(TYPES[i],key)*n for i,n in blend.items())/total
    return Fuel(total,total/seconds,mean('heat'),mean('size'),mean('smoke'))


def stage(t):
    return min(7,max(1,round(min(5,ceil(t.fuel/160))*profile(t.blend).size)))


def burn(g,t,dt):
    before = t.fuel
    t.fuel = max(0.,before-dt*g.fire_rate(t))
    if t.blend:
        t.blend = {i:v*t.fuel/before for i,v in t.blend.items()} if t.fuel else {}
    if not t.fuel:
        t.obj = 46
        g.changed += 1


def feed(g,t,job):
    from .model import NAMES
    items = job.mix or default(g,job.product)
    if t.obj!=35 or t.fuel<=0 or not items or g.shortage(items):
        g.notify("火已经熄灭或燃料不足，没有消耗材料。")
        return
    t.blend = mix(t,items)
    t.fuel = sum(t.blend.values())
    for i,n in items.items():
        g.inventory[i] -= n
    g.journal.mark("feed")
    receipt = "、".join(f"{NAMES[i]} ×{n}" for i,n in list(items.items())[:3])
    if len(items)>3:
        receipt += f"等 {len(items)} 种燃料"
    seconds = ceil(t.fuel/g.fire_rate(t))
    g.notify(f"添入 {receipt} · 约能烧 {seconds//60} 分 {seconds%60:02} 秒")
    from . import rescue
    rescue.send_smoke(g,job.target,items)
