"""One intact root ball. Digging and planting are separate, interruptible jobs."""
from dataclasses import asdict, dataclass
from . import ecology, forage, seasons


@dataclass
class Plant:
    name: str
    kind: int
    progress: float = 0.
    age: float = .45
    stock: list | None = None


FLOWER = -1
WILD = (forage.REED,forage.HERB,forage.CAP,149)
NAMES = {FLOWER:"野花",29:"浆果丛",149:"藤蔓",**{i:forage.NAMES[i] for i in WILD if i!=149}}


def seed(g):
    from . import habitats as h
    from .model import variation
    for x,col in enumerate(g.tiles):
        for y,t in enumerate(col):
            p = x,y
            if (t.art not in (0,4) or t.kind or t.obj!=-1 or t.cache>=0 or p in g.finds
                    or p in g.roots or p==g.lamp_site or variation(g.seed,x,y)%64%5!=2):
                continue
            if h.zone(g.seed,x,y,t) in (h.MARSH,h.GROVE,h.MEADOW,h.FOREST):
                g.flowers.add(p)


def source(g,p):
    t = g.tile(*p)
    if t.obj==29:
        return Plant(NAMES[29],29,t.crop)
    if t.obj!=-1 or t.cache>=0 or p==g.lamp_site:
        return None
    if p in g.roots and p not in g.finds:
        r = g.roots[p]
        return Plant(r.name,r.obj,r.age)
    item = g.find_at(p)
    if item in WILD:
        return Plant(NAMES[item],item)
    if p in g.flowers and not item:
        return Plant(NAMES[FLOWER],FLOWER)


def problem(g,p,dig=False):
    if dig:
        if g.plant:
            return "一次只能带一株，先种下手里的"+g.plant.name+"。"
        if g.tile(*p).obj in ecology.TREES:
            return "先砍树、拾取木料，再挖带根的树桩。"
        if not source(g,p):
            return "请选择浆果丛、野花、草药、芦苇、山菇、藤蔓或树桩。"
        return ""
    if not g.plant:
        return "用木铲挖出一株植物，再选择新位置。"
    t = g.tile(*p)
    if t.art not in (0,2,4) or t.kind:
        return "需要平坦的陆地"
    if (t.cache>=0 or t.obj!=-1 or p in g.roots or p==g.lamp_site or p in g.finds
            or p in g.flowers):
        return "选一块没有植物和物件的空地"
    return ""


def rating(g,p):
    from . import habitats as h
    name = g.plant.name
    t = g.tile(*p)
    nearby = [g.tile(*q) for q in g.neighbors(*p)]
    shade = sum(u.obj in ecology.TREES for u in nearby)
    wet = t.art==4 or any(g.freshwater(u) for u in nearby)
    sand = t.art==2
    zone = h.zone(g.seed,*p,t)
    sun = not shade
    chance = 10+(10,4,0,-16)[g.season]
    tips = []
    if name in ("椰树","海桐"):
        soil,advice = sand,"选沙滩"
    elif name in ("山松","风剪松","金合欢","枯木"):
        soil,advice = not wet and not sand,"选干爽的土坡下"
    else:
        soil,advice = wet and not sand,"靠近淡水或水管"
    if soil:
        chance += 34
    else:
        tips.append(advice)
    if name in ("山菇","藤蔓","药草","水杉","榕树","大榕树","阔叶树","芭蕉"):
        light,advice = 0<shade<4,"移到树荫边"
    else:
        light,advice = sun,"避开树荫"
    if light:
        chance += 17
    else:
        tips.append(advice)
    if name in h.SPECIES[zone] or name in ("野花","浆果丛","野果树") and zone==h.MEADOW:
        chance += 10
    if any(u.obj==35 for u in nearby):
        chance -= 30
        tips.insert(0,"远离火堆")
    if g.season==seasons.WINTER:
        tips.append("等春暖再种")
    return max(5,min(88,chance)), "、".join(tips[:2]) or "土壤与光照合适"


def finish(g,job):
    p = job.target
    t = g.tile(*p)
    digging = job.name=="uproot"
    why = problem(g,p,digging)
    if why:
        g.notify(why)
        return
    if digging:
        from . import botany
        g.plant = source(g,p)
        g.plant.age = botany.age_at(g,p)
        g.plants.pop(p,None)
        patch = g.patches.pop(p,None)
        if patch:
            g.plant.stock = [list(patch.items),patch.ready,patch.refill,patch.cycle]
        if g.plant.kind==29:
            t.obj,t.crop,t.phase,t.offset = -1,0.,0,None
        g.roots.pop(p,None)
        g.flowers.discard(p)
        g.finds.pop(p,None)
        g.regrow.pop(p,None)
        g.notify("已带土挖出"+g.plant.name+"。指向空地看成活率，选好位置再点「种下」。")
        return
    chance,tip = rating(g,p)
    plant,g.plant = g.plant,None
    if g.rng.randrange(100)>=chance:
        g.notify(f"{plant.name}没能扎根（成活率 {chance}%）。"+("下次试试春天移栽。" if "合适" in tip else tip+"。"))
        return
    if plant.kind in ecology.TREES:
        g.patches.pop(p,None)
        g.roots[p] = ecology.Root(plant.kind,plant.name,plant.progress)
    elif plant.kind==29:
        t.obj,t.crop,t.phase,t.offset = 29,plant.progress,0,None
    elif plant.kind==FLOWER:
        g.flowers.add(p)
    else:
        g.finds[p] = plant.kind
    from . import botany
    botany.start(g,p,plant.age)
    g.patches.pop(p,None)
    if plant.stock:
        items,ready,refill,cycle = plant.stock
        g.patches[p] = ecology.Patch(tuple(items),ready,refill,cycle)
    g.journal.mark("plant")
    g.notify(f"{plant.name}移栽成活了，原来的生长进度已保留。")


def save(g):
    return dict(flowers=[[x,y,1] for x,y in sorted(g.flowers)],plant=asdict(g.plant) if g.plant else None)


def restore(g,data):
    from .habitats import SPECIES
    if "flowers" not in data:
        seed(g)
    else:
        g.flowers = {p for p,_ in ecology.rows(data,"flowers")}
    if data.get("plant") is not None:
        v = Plant(**data["plant"])
        if v.kind in ecology.TREES:
            valid = v.name in {"大榕树","野果树"}.union(*SPECIES) and 0<=v.progress<=1
        else:
            valid = v.kind in NAMES and v.name==NAMES[v.kind] and 0<=v.progress<=120
        if v.stock:
            items,ready,refill,cycle = v.stock
            if len(items)>5 or any(i not in ecology.LOOT for i in items) or not 0<=ready<=refill or type(cycle)!=int:
                raise ValueError("移栽物资错误")
        if not valid or type(v.kind)!=int or not 0<=v.age<1:
            raise ValueError("移植记录无效")
        g.plant = v
