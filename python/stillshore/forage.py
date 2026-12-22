"""Handwork and island finds. Seeded separately from survival and terrain."""
from random import Random
from . import seasons

DRIFT, SHELL, REED, HERB, RESIN, FLINT, CAP = range(190,197)
BALM, RATION, KINDLING, MAT, BASKET, STRIKER, MARK, CHIME = range(200,208)
BOTTLE, BELL, TAG = range(210,213)
CRAB_NET, BUG_NET, CRAB, ROAST = range(214,218)
WOODPILE = 218  # Only dropped by a cut tree. Never spawned or put in the pack.
MOON, LANTERN = 219,220
FRUIT, COCONUT, FISH, TORCH, GRILLED = 221,222,223,224,225
DRY, DEADWOOD, HARDWOOD, PEARL, BRINE, SALT, CURED, SILVER = range(226,234)
MATERIALS = {143:"树枝",144:"原木",145:"石头",147:"棕叶",149:"藤蔓"}
NAMES = {DRIFT:"漂木", SHELL:"扇贝壳", REED:"芦苇", HERB:"药草", RESIN:"松脂",
         FLINT:"燧石", CAP:"山菇", BALM:"草药膏", RATION:"烤菇包", KINDLING:"松脂柴束",
         MOON:"月露花", LANTERN:"月露灯", MAT:"芦苇睡垫", BASKET:"藤编采集篮", STRIKER:"燧石生火器", MARK:"贝壳路标",
         BOTTLE:"漂流瓶", BELL:"小铜铃", TAG:"刻字木牌", CHIME:"归岸风铃",
         CRAB_NET:"抄蟹网", BUG_NET:"捕虫网", CRAB:"沙蟹", ROAST:"烤沙蟹", WOODPILE:"木料", **MATERIALS}
NAMES.update({FRUIT:"野果",COCONUT:"椰果",FISH:"鲜鱼",TORCH:"松脂火把",GRILLED:"烤鱼"})
NAMES.update({SILVER:'银鳞鱼',CURED:'盐渍鱼',DRY:"枯枝",DEADWOOD:"枯木",HARDWOOD:"硬芯木",PEARL:"海珠",BRINE:"海水",SALT:"海盐"})
COOKING = (RATION,ROAST,GRILLED,SALT)
RECIPES = {
    BALM: {HERB:2,SHELL:1}, RATION: {CAP:2,147:1},
    LANTERN: {MOON:1,SHELL:1,149:1}, TORCH:{143:1,RESIN:1}, GRILLED:{FISH:1},
    CRAB_NET: {143:2,149:2,147:1}, BUG_NET: {143:1,149:1,REED:2},
    ROAST: {CRAB:1}, KINDLING: {DRIFT:1,RESIN:1},
    MARK: {DRIFT:1,SHELL:1}, MAT: {REED:3,149:1}, BASKET: {REED:2,149:2,143:1},
    STRIKER: {FLINT:2,DRIFT:1,RESIN:1}, CHIME: {BELL:1,TAG:1,SHELL:2},
    SALT:{BRINE:1}, CURED:{SALT:1,FISH:1},
}
USES = {
    TORCH:'背包点燃，晴夜照明 120 秒',GRILLED:'近火烤制，饱食 +24',
    LANTERN:"入夜自动照路，月露花在药草上开",
    CRAB_NET:"自动用于捞沙蟹，触及邻格", BUG_NET:"自动用于捕蜻蜓和粉蝶",
    ROAST:"近火制作，饱食 +22",
    BALM:"背包涂抹，生命 +18", RATION:"近火制作，饱食 +26", KINDLING:'烧得旺，适合混入原木',
    MARK:"标记脚下，可回收", MAT:"露宿少损失 12 生命", BASKET:"采植物时多收一份",
    STRIKER:"可反复点燃篝火", CHIME:"集齐三件遗物，信号快 25%",
}
USES.update({SILVER:'烤熟可分两份',CURED:'鲜鱼用盐腌制，饱食 +36',SALT:'在火边熬制，海盐可用来腌鱼',BRINE:'在篝火边熬成海盐',PEARL:'少见的天然珍珠',HARDWOOD:'耐烧的优质木材'})
STACK = (CURED,SALT,BALM,RATION,KINDLING,MARK,ROAST,TORCH,GRILLED)
USABLE = {CURED:'食用',BALM:"涂抹",RATION:"食用",MARK:"立路标",ROAST:"食用"}
USABLE.update({FRUIT:"食用",COCONUT:"打开",TORCH:"点燃",GRILLED:"食用"})
PLANTS = (REED,HERB,CAP,147,149)
RENEWABLE = (*PLANTS,DRIFT,SHELL)
SOURCES = {DRIFT:"沙滩",SHELL:"潮线",REED:"水边",HERB:"草甸",RESIN:"林中",
           FLINT:"岩岭",CAP:"林荫",143:"林地",145:"山坡",147:"林地",149:"林地"}
STORY = {
    BOTTLE: ("潮线上的瓶子","纸上写着「雾大，别下海找我。沿着溪水往上走，我把铃系在了岸边。」"),
    BELL: ("溪边的铃铛","抠掉铃里的盐块，小铃响了。铜绿下有一行小字「去高处，听得更远。」"),
    TAG: ("高处的木牌","背面刻着「爹，我等到了船。你回来时，也摇三下吧。」木牌上有两个穿绳的小孔。"),
}
HINTS = {BOTTLE:"沿沙滩找一只蓝瓶", BELL:"沿淡水岸寻找小铜铃", TAG:"到高处寻找刻字木牌"}
NOTES = {BOTTLE:"我捡到一封没写收信人的信。海风把纸吹得哗哗响，像是在催我往上游走。",
         BELL:"小铃还会响。我在溪边摇了两下，又等了一会儿。第三声是山谷替我摇的。",
         TAG:"原来有人从这座岛回了家。今晚我想把木牌和铃铛穿在一起。",
         CHIME:"我把风铃挂好了。风吹了两声，我伸手补上第三声。"}
FIND_TYPES = set(SOURCES) | set(STORY)
PICKABLE = FIND_TYPES | {MARK,WOODPILE}
# Search supplies common materials. Leave enough regional ingredients to make
# the specialist equipment without covering the whole island in collectibles.
LIMIT = {DRIFT:5,SHELL:5,REED:7,HERB:4,RESIN:4,FLINT:3,CAP:4,143:2,145:2,147:2,149:2}


def spaced(pool, count, occupied):
    """The caller reserves each yielded cell before we check the next gap."""
    for gap in (3,2,1):
        for x,y in pool:
            if count<=0:
                return
            if any((x+u,y+v) in occupied for u in range(1-gap,gap) for v in range(1-gap,gap)):
                continue
            yield x,y
            count -= 1


def thin_existing(g,data):
    """Migrate .11 once. Keep in-progress actions, player markers and regrowth."""
    if data.get("sparse_finds"):
        return
    protected = set(g.regrow)
    for key in ("job","queued"):
        job = data.get(key)
        if job and job.get("name") == "gather":
            protected.add(tuple(job["target"]))
    keep = {p for p,i in g.finds.items() if i not in LIMIT or p in protected}
    for item,quota in LIMIT.items():
        candidates = [p for p,i in g.finds.items() if i==item and p not in keep]
        Random(g.seed ^ item).shuffle(candidates)
        count = quota-sum(g.finds[p]==item for p in keep)
        for p in spaced(candidates,count,keep):
            keep.add(p)
    g.finds = {p:i for p,i in g.finds.items() if p in keep}


def seed_finds(g, *, reserved=()):
    from . import habitats as h
    rng = Random(g.seed ^ 0xD121FA)
    zones = {DRIFT:(h.BEACH,), SHELL:(h.BEACH,), REED:(h.MARSH,h.MEADOW),
             HERB:(h.MEADOW,h.MARSH,h.DRY), RESIN:(h.FOREST,h.GROVE,h.ROCK),
             FLINT:(h.ROCK,h.DRY), CAP:(h.GROVE,h.FOREST), 143:(h.FOREST,h.DRY),
             145:(h.ROCK,h.BEACH),147:(h.BEACH,h.FOREST),149:(h.FOREST,h.GROVE,h.MARSH)}
    ground, regions = [], {}
    for x,col in enumerate(g.tiles):
        for y,t in enumerate(col):
            if (t.obj != -1 or t.cache >= 0 or t.art not in (0,2,4)
                    or (x,y)==tuple(g.treasure) or (x,y) in reserved):
                continue
            if t.kind and t.kind not in (3,4):
                continue
            p = x,y
            ground.append(p)
            regions[p] = h.zone(g.seed,x,y,t)
    def distance(p):
        return abs(p[0]-g.position[0])+abs(p[1]-g.position[1])
    def rank(item,p):
        t = g.tile(*p)
        if item == BOTTLE:
            return (t.art == 2, -abs(distance(p)-6))
        if item == BELL:
            return (t.art == 4 and any(g.freshwater(g.tile(*n)) for n in g.neighbors(*p)), t.art == 4, not t.kind, -t.height)
        return (t.height, not t.kind, distance(p)//5)
    rng.shuffle(ground)
    for item in STORY:
        if ground:
            p = max(ground,key=lambda q:rank(item,q))
            g.finds[p] = item
            ground.remove(p)
    if ground:
        p = min(ground,key=distance)
        g.finds[p] = rng.choice((DRIFT,SHELL))
    for item,quota in LIMIT.items():
        count = quota-sum(i==item for i in g.finds.values())
        pool = [p for p in ground if p not in g.finds]
        rng.shuffle(pool)
        preference = {zone:i for i,zone in enumerate(zones[item])}
        pool.sort(key=lambda p:(preference.get(regions[p],10),bool(g.tile(*p).kind)))
        for candidates in ([p for p in pool if regions[p] in preference],pool):
            for p in spaced(candidates,count,g.finds):
                g.finds[p] = item
                count -= 1


def blocked(g,item,target=None):
    if item == CHIME and not all(i in g.memories for i in STORY):
        return "先找齐三件遗物，线索见手记。"
    if item in COOKING and target is not None:
        fire = g.tile(*target)
        return "" if fire.obj==35 and fire.fuel>0 else "火已熄灭，食材还在背包里。"
    if item in COOKING and not any(g.tile(*p).obj == 35 and g.tile(*p).fuel > 0
                                  for p in (g.position,*g.neighbors(*g.position))):
        return NAMES[item]+"要在燃烧的篝火旁制作。"
    return ""


def use_problem(g,item):
    if item not in USABLE or not g.own(item):
        return "背包中没有这件物品。"
    if item == BALM and g.health >= 100 or item in (RATION,ROAST,GRILLED,CURED) and g.food >= 100:
        return "状态已满，先留着吧。"
    if item==TORCH:
        if g.own(LANTERN) or g.torch:
            return "已有照明，先留着这支火把。"
        if not seasons.bloom(g):
            return "等日落后再点火把。"
    if item in (FRUIT,COCONUT) and g.food>=100 and g.water>=100:
        return "现在不饿也不渴，先留着吧。"
    if item == MARK:
        t = g.tile(*g.position)
        if g.position == g.lamp_site:
            return "岸灯已经标在海图上了。"
        if g.position in g.regrow and not g.find_at(g.position):
            return "这里会重新出现物资，请换一处空地立路标。"
        if t.art not in (0,2,4) or t.obj != -1 or t.cache >= 0 or g.position in g.finds:
            return "请在没有物件的空地立路标。"
    return ""


def collect(g,job):
    p,item = job.target,job.product
    if (g.find_at(p) != item or g.position != p or (g.x,g.y) != job.aim
            or job.aim not in g.pickup_spots(p,item)):
        g.notify("物件已不在这里了。")
        return False
    if item == WOODPILE:
        del g.finds[p]
        bundle = g.piles.pop(p,(144,144,143))
        for i in bundle:
            g.gain(i,1)
        g.journal.mark("wood")
        g.notify("拾取 "+"，".join(f"{NAMES[i]} ×{bundle.count(i)}" for i in dict.fromkeys(bundle)))
        return True
    count = 2 if item in PLANTS and g.own(BASKET) else 1
    if item==CAP and g.season==seasons.AUTUMN:
        count += 1
    if item == MARK:
        del g.finds[p]
        g.inventory[item] = g.inventory.get(item,0)+1
        g.notify("收回贝壳路标。")
        return True
    if item in PLANTS:
        from . import botany
        phase = botany.stage(g,p)
        if phase==4:
            g.regrow[p] = g.day+2
            g.gain(DRY,1)
            botany.start(g,p,0.)
            g.notify("拾取 枯枝 ×1")
            return True
        botany.start(g,p,0.)
    if item in RENEWABLE:
        g.regrow[p] = g.day+(3 if item in PLANTS else 4)
    else:
        del g.finds[p]
    g.gain(item,count)
    if item in STORY:
        if item not in g.memories:
            g.memories.append(item)
        g.journal.mark(f"story{item}")
        g.notify(f"拾得{NAMES[item]} ×1  ·  遗物 {len(g.memories)}/3，打开手记查看。")
    else:
        g.journal.mark("gather")
        g.journal.gathered += count
        g.notify(f"拾取 {NAMES[item]} ×{count}。")
        if item==HERB and seasons.bloom(g) and phase==2:
            job.variant = 1
            g.gain(MOON,1)
            g.journal.gathered += 1
            g.journal.mark("moonflower")
            g.notify(f"药草 ×{count}、月露花 ×1  ·  可在「制作 → 野外手工」编一盏月露灯。")
    return True


def use(g,item):
    reason = use_problem(g,item)
    if reason:
        g.notify(reason)
        return
    g.inventory[item] -= 1
    if item == BALM:
        g.health = min(100,g.health+18)
        g.journal.mark("care")
        g.notify("涂上药膏，恢复了些体力。")
    elif item in (FRUIT,COCONUT):
        food,water = g.food,g.water
        g.food = min(100,food+(14 if item==FRUIT else 10))
        g.water = min(100,water+(4 if item==FRUIT else 18))
        g.journal.mark("food")
        g.notify(f"{NAMES[item]}  ·  饱食 +{round(g.food-food)}，水分 +{round(g.water-water)}。")
    elif item==TORCH:
        g.torch = 120.
        g.notify('松脂火把点燃了。雨雪天烧得更快，下水会熄灭。')
    elif item in (RATION,ROAST,GRILLED,CURED):
        g.food = min(100,g.food+(36 if item==CURED else 26 if item==RATION else 24 if item==GRILLED else 22))
        g.journal.mark("food")
        g.notify("吃了一份"+NAMES[item]+"。")
    else:
        g.finds[g.position] = MARK
        g.notify("已在岛屿地图标记此处。按 E 可以收回。")


def restore(g,data):
    if "finds" not in data:
        seed_finds(g)
        return
    if not isinstance(data["finds"],list) or len(data["finds"])>3600:
        raise ValueError("地表物品记录错误")
    for x,y,item,day in data["finds"]:
        if (not all(type(k) is int for k in (x,y,item,day)) or not (0<=x<60 and 0<=y<60)
                or item not in PICKABLE or (x,y) in g.finds
                or day<0 or day and item not in RENEWABLE):
            raise ValueError("地表物品位置错误")
        g.finds[x,y] = item
        if day:
            g.regrow[x,y] = day
    g.memories = data.get("memories",[])
    thin_existing(g,data)
    if (not isinstance(g.memories,list) or any(i not in STORY for i in g.memories)
            or len(set(g.memories))!=len(g.memories)):
        raise ValueError("手记内容错误")
