"""Targeted actions share eligibility checks between the bar and the simulation."""
import math
from . import forage as f, fuel, ecology, seasons

EXTRA = {"warm":3.1,"snuff":1.8,"sleep":1.5,"repair":3.2,"sow":2.4,"water":2.,
         "pick":2.3,"seawater":2.2,"harvest":2.5,"inspect":1.9}


def cargo(obj):
    from .model import C
    return C["ROHFERNROHR" if obj==36 else "ROHKARTE"]


def nearby_wreck(g):
    x,y = g.position
    choices = []
    for i in range(max(0,x-1),min(60,x+2)):
        for j in range(max(0,y-1),min(60,y+2)):
            t = g.tile(i,j)
            if t.seen and t.obj in (36,37) and not g.own(cargo(t.obj)):
                choices.append((t.obj,math.dist((i,j),g.position),(i,j)))
    return min(choices)[-1] if choices else None


def fire_target(g,selected):
    if selected and g.tile(*selected).obj==35:
        return selected
    fires = [(x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col)
             if t.seen and t.obj==35 and t.fuel>0]
    return next((p for p in sorted(fires,key=lambda p:math.dist(g.position,p))
                 if g.path(p,adjacent=True) is not None),None)


def problem(g,p,key):
    from .model import C, NAMES
    from . import botany
    t = g.tile(*p)
    if t.unfinished and key not in ("build","destroy"):
        return "请先完成建造"
    if key in ("warm","snuff","feed","grill","salt"):
        if t.obj!=35 or t.fuel<=0:
            return "需要燃烧的篝火"
        if key=="feed" and not fuel.available(g):
            return "缺少燃料，可用树枝、棕叶或原木"
        if key in ("grill","salt"):
            return g.shortage(g.ingredients(f.GRILLED if key=='grill' else f.SALT))
    if key in ("sleep","repair","rest") and t.obj not in (39,45):
        return "需要庇护所"
    if key=="repair":
        return g.shortage({143:2,149:1}) if t.wear else "庇护所完好"
    if key in ("sow","water","harvest"):
        if t.obj!=38:
            return "需要农田"
        if key=="sow":
            if not t.fallow and botany.stage(g,p)!=4:
                return "这里已经种了作物"
            return g.shortage({f.FRUIT:1}) if not g.own(f.COCONUT) else ""
        if t.fallow:
            return "请先播种"
        if key=="water":
            if not t.crop:
                return "作物已枯萎" if botany.stage(g,p)==4 else "作物已经成熟"
            if not g.stored_water:
                return "需要一壶淡水" if not g.waterskin else "水壶空了"
        if key=="harvest" and t.crop:
            return "作物还没长熟"
    if key=="pick":
        if t.obj==29:
            return '浆果还没成熟' if t.crop or botany.stage(g,p)<2 else ''
        if t.obj not in ecology.TREES or not ecology.stock(g,p):
            return ecology.wait_label(g,p) or "这里没有可采摘的东西"
    if key=='seawater':
        if t.art!=1 or t.obj not in (-1,0):
            return '需要靠近海水'
        if not g.waterskin:
            return "需要先制作水壶"
    if key in ("inspect","salvage"):
        if t.obj not in (36,37) or not (g.boating or g.swimming==1):
            return "乘独木舟或游到沉船旁"
        if key=="salvage" and g.own(cargo(t.obj)):
            return "已经打捞过"+NAMES[cargo(t.obj)]
        if key=="inspect":
            return ecology.wait_label(g,p)
    if key=='search':
        return ecology.wait_label(g,p)
    if key=="chop" and t.obj==34 and not g.own(C["ROHSCHAUFEL"]):
        return "砍伐大榕树还需要木铲"
    if key=="light" and not g.fire_tool():
        return "需要火柴或打火石"
    if key=="fill":
        if not g.waterskin:
            return "需要先制作水壶"
        if g.stored_water>=3:
            return "水壶已经装满了"
    if key=="swim" and g.stamina<35:
        return "体力不足 35"
    tool = {"fish":"ROHANGEL","chop":"ROHAXT","open":"ROHHAMMER","hunt":"ROHSCHLEUDER",
            "uproot":"ROHSCHAUFEL","plant":"ROHSCHAUFEL"}.get(key)
    if tool and not g.own(C[tool]):
        return "需要先制作"+NAMES[C[tool]]
    return ""


def finish(g,j):
    from . import botany
    p,k = j.target,j.name
    t = g.tile(*p)
    reason = problem(g,p,k)
    if reason:
        g.notify(reason)
        return
    if k=="warm":
        heat = fuel.profile(t.blend).heat
        points = round(6*heat)
        g.health = min(100,g.health+points)
        g.stamina = min(100,g.stamina+points*2)
        g.notify("手脚暖和起来了，恢复了一些生命和体力。")
    elif k=="snuff":
        t.obj,t.fuel,t.blend = 46,0.,{}
        g.notify("盖上湿沙，火熄了。")
    elif k=="sleep":
        g.minute = seasons.BEDTIME
        g._nightfall()
    elif k=="repair":
        g.inventory[143] -= 2
        g.inventory[149] -= 1
        t.wear = 0
        g.notify('补好了屋顶。')
    elif k=="sow":
        g.inventory[f.FRUIT if g.own(f.FRUIT) else f.COCONUT] -= 1
        t.crop,t.fallow = 120.,False
        g.patches.pop(p,None)
        botany.start(g,p,0.)
        g.notify("种子埋好了。")
    elif k=="water":
        g.stored_water -= 1
        t.crop = max(0.,t.crop-40)
        g.notify("浇过水，作物长快了些。")
    elif k=="harvest":
        dry = botany.stage(g,p)==4
        g.gain(f.DRY if dry else f.FRUIT,2)
        t.fallow = True
        g.plants.pop(p,None)
        g.patches.pop(p,None)
        g.notify("收起枯枝 ×2" if dry else "收获野果 ×2，留一枚可以播种。")
    elif k=="pick" and t.obj==29:
        dry = botany.stage(g,p)==4
        g.gain(f.DRY if dry else f.FRUIT,1)
        t.crop = 90
        g.notify("捡到枯枝 ×1" if dry else "摘下浆果，野果 ×1")
    elif k in ("pick","inspect"):
        ecology.harvest(g,j)
    elif k=="seawater":
        g.gain(f.BRINE,1)
        g.notify("海水 ×1，可以在火边熬盐。")
