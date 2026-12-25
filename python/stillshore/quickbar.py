"""One focused object, independent of the cursor or the camera."""
import math
import pygame as pg
from . import timing, rescue, botany, ecology, encounters, fuel, garden, critters, beacon, waters, forage as f
from .model import TREES, BUILDINGS, NAMES, C, LAKE

INK,GOLD,SOFT = "#142d31","#f4cd88","#b7cfc1"
NAMES_UI = dict(watch="观测航线",respond="回应船灯",grill="烤鱼",salt="熬盐",feed="添加燃料",warm="取暖",snuff="熄灭",repair="修复",
                sleep="睡到清晨",sow="播种",water="浇水",harvest="收获",pick="采摘",seawater="取海水",
                inspect="搜船舱",salvage="打捞",uproot="带土挖出",plant="种下",treehouse="搭建树屋",
                stop="停止",catch="捕捉 F",gather="拾取")


def tree_label(g,p):
    if p in g.patches and len(g.patches[p].items)==1:
        return "取下最后一件"
    return "摇树搜索"


def describe(g,p):
    t = g.tile(*p)
    if not t.seen:
        return None
    obj = t.obj
    if obj in (36,37):
        if not (g.boating or g.swimming==1):
            return 8,"沉船",["salvage","inspect"]
        rank = 0 if obj==36 else .15
        return (rank if not g.own(encounters.cargo(obj)) else 6,'沉船',['salvage','inspect'])
    if g.swimming:
        return None
    if g.boating:
        if (t.art not in (1,3,LAKE) and obj==-1 and t.cache<0 and p!=g.lamp_site
                and any(g.tile(*q).art==1 for q in g.neighbors(*p))):
            return 3,"海岸",["land"]
        return (8,"海面",["fish","seawater","search"]) if p==g.position else None
    find = g.find_at(p)
    if find:
        return 1,NAMES[find],["gather"]
    if t.cache>=0:
        return 2,"漂流补给",["open","search"]
    if t.unfinished:
        return 2,BUILDINGS[obj],["build","destroy"]
    if obj==35:
        name = "前灯 " if g.bay and rescue.front(g,p) else "篝火 "
        return 2,name+str(t.fire_id),["grill","feed","warm","snuff"]+(["salt"] if g.own(f.BRINE) else [])+["destroy"]
    if obj==46:
        return 3,"篝火堆",["light","destroy"]
    if obj in TREES:
        keys = ["search","chop","pick"]
        if g.own(C["ROHSCHLEUDER"]):
            keys.append("hunt")
        if obj==34:
            keys.append("treehouse")
        return 5,ecology.species(g,p),keys
    if obj==29:
        return 3,"浆果丛",["pick","eat","search"]
    if obj in (39,45):
        return 3,BUILDINGS[obj]+('·漏雨' if t.wear==3 else '·磨损' if t.wear else ''),["rest","sleep","repair","destroy"]
    if obj==38:
        return 3,"农田",["sow","water","harvest","eat","destroy"]
    if obj==40:
        return 3,"独木舟",["board","destroy"]
    if g.freshwater(t):
        return 7,"淡水",["drink","fill","fish"]+(["swim"] if waters.open_water(t) else [])+(["destroy"] if obj==41 else [])
    if t.art==1:
        if any(g.walkable(*n,explored=False) for n in g.neighbors(*p)):
            return 8,'海边',['fish','seawater','swim']
        return None
    if obj in BUILDINGS:
        return 4,BUILDINGS[obj],["destroy"]
    if p in g.flowers or p in g.roots:
        return (6,"野花",["search"]) if p in g.flowers else (6,"树根",["uproot"])
    if p==g.position and g.plant and not garden.problem(g,p):
        return 4,'空地',['plant']
    return None


def focus(a,cycle=False):
    g = a.game
    cx,cy = g.position
    last = getattr(a,"focus_object",None)
    lock = getattr(a,"lock_object",None)
    candidates = {}
    for x in range(max(0,cx-2),min(60,cx+3)):
        for y in range(max(0,cy-2),min(60,cy+3)):
            p = x,y
            d = math.hypot(x-g.x,y-g.y)
            if d>(1.92 if p==last else 1.54):
                continue
            desc = describe(g,p)
            if desc:
                candidates[p] = desc
    selected = a.selected
    if selected not in candidates and (g.route or selected!=g.position and not getattr(a,'walking',False) and selected!=getattr(a,'auto_selected',None)):
        desc = describe(g,selected)
        if desc and (not g.boating or desc[1] in ("沉船","海岸")):
            candidates[selected] = desc
    def rank(p):
        priority = candidates[p][0]
        return (priority if priority<1 else 1+math.dist((g.x,g.y),p)+priority*.22-(.29 if p==last else 0),p)
    ordered = sorted(candidates,key=rank)
    chosen = ordered[0] if ordered else None
    if lock in candidates and selected==lock:
        chosen = lock
    elif selected in candidates and (selected!=g.position or g.route or not g.boating and candidates[selected][0]<=5) and (
            not chosen or candidates[chosen][0]>=1 or candidates[selected][0]==0):
        chosen = selected
    if cycle and len(ordered)>1:
        ordered = sorted(ordered)
        chosen = ordered[(ordered.index(chosen)+1)%len(ordered)]
        a.lock_object = a.auto_selected = a.selected = chosen
    elif lock not in candidates:
        a.lock_object = None
    a.focus_object = chosen
    _,title,keys = candidates.get(chosen,(9,"",[]))
    if chosen and botany.kind(g,chosen) is not None:
        title += "·"+botany.PHASES[botany.stage(g,chosen)]
    if g.swimming:
        keys = [] if g.returning else keys+(['ashore'] if waters.busy(g) else ['scoop','ashore'])
    elif not g.boating:
        if critters.closest(g) and len(keys)<6:
            keys.append('catch')
        if g.own(C["ROHSCHAUFEL"]):
            if g.plant and not garden.problem(g,selected):
                chosen,title = selected,"移栽"
                keys = ["plant"]
            elif chosen and garden.source(g,chosen) and "uproot" not in keys:
                keys.append("uproot")
        if getattr(a,"transplant",False) and "uproot" in keys:
            keys.remove("uproot")
            keys.insert(0,"uproot")
        if not g.lamp_site and len(g.lamp_parts)==len(beacon.PARTS) and beacon.suitable(g,selected):
            keys.insert(0,"beacon")
        if not (g.job or g.queued or g.route):
            if rescue.HAIL<=g.signal<rescue.RESCUED and rescue.coastal(g,g.position):
                keys.insert(0,"respond")
            elif not rescue.can_watch(g,g.position):
                keys.insert(0,"watch")
    if (g.job or g.queued or g.route) and not g.returning:
        keys.append("stop")
    return chosen or selected,title,keys,len(ordered)


def run(a,key,p):
    g = a.game
    if key=="watch":
        return g.request("watch",g.position)
    if key=="respond":
        if reason := rescue.missing(g):
            g.notify(reason)
            return
        from . import voyage
        voyage.open_log(a)
        voyage.replay(a)
        return
    if key=="stop":
        return g.cancel()
    if key=="catch":
        return g.request(key,critters.closest(g))
    if key=="beacon":
        return g.request(key,a.selected)
    if key in ("scoop","ashore"):
        return g.request(key)
    reason = reason_for(g,p,key)
    if reason:
        g.notify(reason)
        return
    a.auto_selected = a.selected = p
    if key=="treehouse":
        return a.show_treehouse()
    if key=="feed":
        a.fuel_order = p,{}
        return
    if key in ("grill","salt"):
        return g.request("craft",p,f.GRILLED if key=="grill" else f.SALT)
    if key=="plant":
        return a.command(key)
    return g.request(key,p)


def reason_for(g,p,k):
    if k in ('stop','catch','ashore'):
        return ''
    if k=="respond":
        return rescue.missing(g)
    if k=="watch":
        return rescue.can_watch(g,g.position)
    if k=='scoop':
        return '' if waters.fish(g) else '游近鱼影再试'
    if k=='beacon':
        return beacon.problem(g,p)
    t = g.tile(*p)
    if k=='uproot' and garden.problem(g,p,True):
        return garden.problem(g,p,True)
    if k=='destroy' and t.art==1:
        return '停泊在水面的独木舟不能拆除'
    if k=='fish' and t.obj==41:
        return '需要河流、湖泊或海面'
    if k=='eat' and (t.crop>0 or t.fallow or botany.stage(g,p) not in (2,3)):
        return "没有熟透的果实"
    if k=='build' and t.remaining and not any(g.own(i) for i in t.remaining):
        return g.shortage(t.remaining)
    if k=="board" and not g.launch_cell(p):
        return "没有空旷水面"
    return encounters.problem(g,p,k)


def draw(a,labels):
    g = a.game
    p,title,keys,total = focus(a)
    entries = a.actionbar.update(keys if g.state=="play" else [],a.frame_dt)
    if not entries:
        return entries
    slots = max(len(entries),len(keys),1)
    width = min(145,767//slots)
    hint = ""
    for e in entries:
        k = e.key
        label = NAMES_UI.get(k,labels.get(k,""))
        if k=="salvage":
            label = '打捞'+NAMES[encounters.cargo(g.tile(*p).obj)] if k in keys else '打捞'
        elif k=="gather":
            label = '拾取'+('枯枝' if botany.stage(g,p)==4 else NAMES.get(g.find_at(p),''))
        elif k=="search" and g.tile(*p).obj in TREES:
            label = tree_label(g,p)
        elif k=="plant" and g.plant:
            label = f"种下 {garden.rating(g,p)[0]}%"
        elif k=="catch":
            animal = critters.closest(g)
            if animal:
                label = "捕捉"+g.animals[animal].name+" F"
        elif k=="inspect":
            label = "搜索船舱"
        if k in ("search","inspect") and ecology.wait(g,p):
            label = ecology.wait_label(g,p)
        reason = reason_for(g,a.selected if k=='beacon' else p,k) if k in keys else ''
        if reason:
            e.enabled = False
        rect = pg.Rect(18+(e.x-18)*width/145,670,width-8,38)
        if reason and rect.collidepoint(a.pointer()):
            hint = reason
        if a.assets.font(16).size(label)[0]>rect.width-14:
            label = {'chop':'砍伐','search':'搜索','treehouse':'树屋','destroy':'拆除','catch':'捕捉 F','gather':'拾取','feed':'添燃料','grill':'烤鱼'}.get(k,label)
        a.button(label,rect,lambda k=k,q=p:run(a,k,q),e.enabled and not reason,e.opacity)
    if title and g.state=='play':
        if total>1:
            if a.assets.font(16).size(title+"  · Tab")[0]>145:
                title = title.replace("·","").replace("大榕树","榕树")
            a.button(title+"  · Tab",(790,665,161,36),lambda:focus(a,True),opacity=max(e.opacity for e in entries))
        else:
            a.text(title,800,674,14,GOLD)
    if hint:
        a.action_hint = hint
    return entries


def picker(a):
    order = getattr(a,"fuel_order",None)
    if not order:
        return
    g = a.game
    p,mix = order
    t = g.tile(*p)
    if t.obj!=35 or g.state!='play' or g.boating or g.swimming:
        a.fuel_order = None
        return
    items = fuel.available(g)
    for i,n in tuple(mix.items()):
        if i not in items:
            del mix[i]
        else:
            mix[i] = min(g.inventory[i],n)
    rows = (len(items)+2)//3
    y = 648-142-rows*56
    box = pg.Rect(70,y,820,648-y)
    a.fuel_rect = box
    pg.draw.rect(a.screen,INK,box,border_radius=12)
    pg.draw.rect(a.screen,"#577e74",box,1,border_radius=12)
    a.buttons.append((box,lambda:None,True))
    a.text("往火里添什么？",93,y+14,20,GOLD)
    front = g.bay and rescue.front(g,p)
    can_signal = front and p in rescue.leading(g,rescue.lights(g)[1])
    hint = ("前灯  ·  添一份棕叶、藤蔓、漂木或芦苇，升起 90 秒白烟" if can_signal else
            "前灯  ·  先在至少 6 格外点亮后灯，再来升烟" if front else "点击叠加，减号取回  ·  可混合")
    a.text(hint,277,y+19,14,GOLD if can_signal else SOFT)
    def adjust(i,n):
        mix[i] = min(g.inventory.get(i,0),max(0,mix.get(i,0)+n))
        if not mix[i]:
            del mix[i]
    for idx,i in enumerate(items):
        x,v = 92+263*(idx%3),y+56+idx//3*56
        spec = fuel.TYPES[i]
        n = mix.get(i,0)
        a.button(f"{NAMES[i]}  {n}/{g.inventory[i]}"+("  升烟" if can_signal and i in rescue.SMOKE else ""),(x,v,183,34),lambda i=i:adjust(i,1),
                 n<g.inventory[i],active=bool(n),icon=i)
        a.button("−",(x+186,v,39,34),lambda i=i:adjust(i,-1),n>0)
        a.text(f"+{round(spec.units/spec.rate/g.fire_rate())} 秒   热量 {round(spec.heat*100)}   "+("浓烟" if spec.smoke>1 else "轻烟"),x+5,v+34,12,SOFT)
    profile = fuel.profile(fuel.mix(t,mix))
    seconds = math.ceil(profile.units/profile.rate/g.fire_rate())
    a.text(f"合计约 {seconds//60}:{seconds%60:02}     热量 {round(profile.heat*100)}    火势 {round(profile.size*100)}%",
           94,592,16,GOLD)
    def close():
        a.fuel_order = None
    def send():
        if g.request("feed",p,mix=mix):
            close()
    a.button("取消",(600,584,103,41),close)
    a.button("添入火中",(712,584,147,41),send,bool(mix),active=bool(mix))


def reward(a):
    from . import keepsakes
    g = a.game
    life = min(1,g.spark/.42,(2.65-g.spark)/.22)
    card = pg.Surface((284,62),pg.SRCALPHA)
    pg.draw.rect(card,"#183132",(8,5,268,52),border_radius=12)
    pg.draw.rect(card,GOLD,(8,5,268,52),1,border_radius=12)
    pg.draw.circle(card,"#685632",(48,31),21)
    if g.rare in f.NAMES:
        keepsakes.draw_icon(card,g.rare,48,31,1.65)
    else:
        art = a.assets.sprite(g.rare)
        if art:
            card.blit(art,art.get_rect(center=(48,31)))
    for i in range(7):
        angle = math.tau*i/7
        x,y = 48+round(29*math.cos(angle)),31+round(25*math.sin(angle))
        r = round(2+2*math.sin(7*g.spark+i))
        pg.draw.line(card,GOLD,(x-r,y),(x+r,y))
        pg.draw.line(card,GOLD,(x,y-r),(x,y+r))
    card.blit(a.assets.font(17).render("发现了  "+NAMES[g.rare],True,GOLD),(91,18))
    card.set_alpha(round(255*life))
    a.screen.blit(card,(338,round(80-9*life)))


def boat_panel(a,y):
    g = a.game
    target,title,keys,_ = focus(a)
    t = g.tile(*target)
    wreck = t.obj in (36,37)
    a.text("独木舟",982,y+6,21,GOLD)
    a.text("正在靠近 "+title if g.route else "附近  ·  "+(title or "海面"),982,y+46,15,SOFT)
    item = encounters.cargo(t.obj) if wreck else None
    a.button(("已打捞" if g.own(item) else "打捞")+NAMES[item] if wreck else "打捞沉船",
             (980,y+86,279,43),lambda:run(a,"salvage",target),wreck and not g.own(item),active=wreck and not g.own(item))
    site = target if wreck else g.position
    wait = ecology.wait_label(g,site)
    a.button(wait or ("搜索船舱" if wreck else "搜索海面"),(980,y+141,133,42),
             lambda:run(a,"inspect" if wreck else "search",site),not wait)
    a.button("钓鱼" if g.own(C["ROHANGEL"]) else "需要鱼竿",(1122,y+141,137,42),
             lambda:run(a,"fish",g.position),g.own(C["ROHANGEL"]))
    a.button("在这里靠岸" if "land" in keys else "选一处空旷海岸",(980,y+197,279,42),
             lambda:run(a,"land",target),"land" in keys)
    if timing.sea_steps(g,g.job):
        hint = "等收绳后再划船，离开会中断打捞。" if wreck else "正在搜索海面，划走会中断搜索。"
    elif wreck:
        hint = "船舱里的零散物资可以单独搜索。" if g.own(item) else "按 E 打捞"+NAMES[item]+"，也可以直接点沉船。"
    else:
        hint = "点岸边空地，再按 E 上岸。" if g.own(C["ROHFERNROHR"]) else "沿海岸寻找沉船。靠近后按 E 打捞，或直接点船身。"
    a.text(hint,982,y+263,15,SOFT,268)
    a.text("Tab  切换附近目标",982,y+327,14,GOLD)
