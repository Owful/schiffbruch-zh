"""The keeper's log. Salvage belongs to the journey, never to a consumable stack."""
import math


# Log order is fixed. Discovery order determines which scrap to show first.
PARTS = (
    ("黄铜灯座", "交班簿 · 三月初二", "小满又来陪我守灯。她搬了张凳子，\n说今晚进港的船，全归她数。",
     "小满在灯座底下刻了六道杠。第七道歪了，大概是船拐了个弯。"),
    ("玻璃灯罩", "交班簿 · 三月初九", "雾大，整晚只来了一条小船。小满\n在窗上画了七个人。我说，数错了。",
     "擦了半天才发现，灯罩上那七个小人是刻上去的。幸好没使劲。"),
    ("棉线灯芯", "交班簿 · 三月初十", "船主送来七只梨。小满分了我一只，\n很客气地问我，爹，船会吃梨吗？",
     "小满把灯芯打了个死结。我解了小半天，有点理解她爹了。"),
    ("弧面铜镜", "交班簿 · 二十年后", "爹，今天轮到我守灯。按你的老规矩，\n来船一艘。按我的，回家七人。\n                         —— 小满",
     "铜镜擦亮了，里头还有一个等着回家的人。胡子也该刮了。"),
)
COST = {144: 1, 149: 1}
BONUS = .25


def boxes(game):
    for x, col in enumerate(game.tiles):
        for y, tile in enumerate(col):
            if tile.cache >= 0:
                yield (x,y), tile.cache % len(PARTS)


def restore(game, data):
    if "lamp_parts" not in data:
        # Original Python islands always had one crate per part. Some
        # imported games have fewer crates, or two spares with ids 4/5.
        remaining = {i for _, i in boxes(game)}
        game.lamp_parts = [i for i in range(len(PARTS)) if i not in remaining]
        return
    parts = data["lamp_parts"]
    if (not isinstance(parts, list) or any(type(i) is not int or i not in range(len(PARTS)) for i in parts)
            or len(parts) != len(set(parts))):
        raise ValueError("存档中的岸灯零件无效")
    game.lamp_parts = parts
    p = data.get("lamp_site")
    if p is not None:
        if (not isinstance(p,list) or len(p)!=2 or len(parts)!=len(PARTS)
                or any(type(i) is not int or not 0<=i<len(game.tiles) for i in p)
                or not suitable(game,tuple(p))):
            raise ValueError("存档中的岸灯位置无效")
        game.lamp_site = tuple(p)


def salvage(game, cache):
    i = cache % len(PARTS)
    if i in game.lamp_parts:
        return ""
    game.lamp_parts.append(i)
    game.journal.mark(f"lamp{i}")
    count = len(game.lamp_parts)
    hint = "可在海边修灯" if count == len(PARTS) else "手记里有留言"
    return f"   ·   {PARTS[i][0]} {count}/{len(PARTS)}   {hint}"


def suitable(game, p):
    t = game.tile(*p)
    return (t.seen and t.art==2 and t.obj==-1 and t.cache<0 and p not in game.finds
            and any(game.tile(*q).art==1 for q in game.neighbors(*p)))


def problem(game, p):
    if game.lamp_site:
        return "岸灯已经亮了。"
    if len(game.lamp_parts)<len(PARTS):
        return "还有零件留在海边的补给箱里。"
    if not suitable(game,p):
        return "请选紧挨海水、没有物件的沙滩。"
    return game.shortage(COST)


def finish(game, job):
    issue = problem(game, job.target)
    if issue or (game.x,game.y) != job.aim:
        game.notify(issue or "走到灯座旁才能装好岸灯。")
        return
    for item,count in COST.items():
        game.inventory[item] -= count
    game.lamp_site = job.target
    game.journal.mark("beacon")
    game.notify("岸灯亮了。救援信号的积累速度提高 25%，风雨里也看得见。")


def bearing(origin, target):
    # Translate island axes to the same eight bearings the player sees.
    a,b = target[0]-origin[0],target[1]-origin[1]
    sector = round(math.atan2((a+b)/2, a-b)*4/math.pi) % 8
    return ("右","右下","下","左下","左","左上","上","右上")[sector]+"方"
