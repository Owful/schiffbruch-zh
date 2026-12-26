"""A native-pixel detail strip for the moments that need a close look."""
import math
from functools import lru_cache
import pygame as pg
from . import ecology, fishing, shake, keepsakes, rhythm, handfish, fishtrack
from .actor import ease

BOX = pg.Rect(180,491,600,152)
INK,LINE,PAPER,MUTED = "#10272b","#53716c","#eef5e7","#acc6b9"
MINT,HONEY,CORAL = "#8ce8c5","#ffd594","#ff9977"


@lru_cache(3)
def scenery(kind):
    s = pg.Surface((280,30))
    forest = kind==2
    for y in range(30):
        c = (29+y//3,61+y,57+y//3) if forest else (28-y//3,98-y,111-y)
        pg.draw.line(s,c,(0,y),(279,y))
    if forest:
        for i in range(23):
            x = i*15%280
            pg.draw.line(s,"#1b3837",(x,0),(x-3,29),2+i%5)
            for k in range(4):
                pg.draw.circle(s,"#23504a",(x-5+k*4,3+(7*i+13*k)%13),4+k)
    for i in range(116):
        x = (113*i+31)%280
        y = (13*i)%9
        if forest:
            pg.draw.line(s,"#40724f",(x,30),(x+2,28-y))
        else:
            pg.draw.ellipse(s,"#21515a",(x,27-y//3,5+i%6,7))
            if i%9==0:
                pg.draw.lines(s,"#37766b",False,[(x,29),(x+2,24),(x-1,20-y)])
            if i%4==0:
                pg.draw.line(s,"#418a8b",(x,y),(x+7,y))
    return s


def fish_strip(j):
    d = j.duel
    hand = j.name=="scoop"
    s = scenery(int(hand)).copy()
    t = j.elapsed
    mode = fishing.state(j)
    rush = mode in ("run","warn")
    x = round(262-234*d["progress"])
    y = 15+round(3*math.sin(t*4)+2*math.sin(t*(21 if rush else 5)))
    u = 0.
    if mode=="cast":
        x += round(25*(1-ease(t,0,fishing.phases(j)[0])))
    elif mode=="done":
        u = ease(t-sum(fishing.phases(j)[:2]),0,.7)
        x += round(((26-x) if j.grade else 295)*u)
        if j.grade:
            y = round(y+(15-y)*u)
    marks = () if mode=="done" else ((fishing.safe(j),MINT),(fishing.GOLD,HONEY))
    for q,tone in marks:
        edge = round(262-234*q)
        pg.draw.rect(s,"#246d65" if tone==MINT else "#79704a",(0,0,edge,3))
        pg.draw.polygon(s,tone,[(edge-3,0),(edge+3,0),(edge,4)])
        pg.draw.line(s,tone,(edge,26),(edge,29))
        for i in range(5,26,4):
            s.set_at((edge,i),tone)
    for i in range(16):
        a = (i*63+round(t*(18 if not rush else 43)))%281
        b = 5+i*11%21
        pg.draw.line(s,"#418986",(a,b),(a+4,b))
    if not hand and not d["broken"]:
        pg.draw.lines(s,"#cdded6",False,[(0,5),(x//2,round(y/2+2+5*(1-d["grip"]))),(x-7,y)])
    if hand:
        close = max(d["grip"],1.5*u) if mode=="done" and j.grade else d["grip"]
        for side in (-1,1):
            v = 15+side*(11-round(4*close))
            pg.draw.lines(s,"#dba671",False,[(0,v+side*3),(13,v),(20,v+side),(34,v-side*2)],4)
            pg.draw.line(s,"#ffe1aa",(15,v-side),(25,v-side*3),2)
            pg.draw.line(s,"#496a6a",(0,v+side*3),(10,v),6)
    else:
        pg.draw.line(s,"#563929",(8,27),(20,12),3)
        pg.draw.ellipse(s,"#e0ba81",(13,3,24,24),2)
        for i in range(6):
            pg.draw.line(s,"#99c3b1",(14+i*3,11),(18+i*3,19))
    side = 1 if rush or mode=="done" and not j.grade else -1
    tint = CORAL if mode=="run" else HONEY if mode=="warn" else MINT
    draw_swimmer(s,x,y,t,side,tint,rush)
    return s


def branch_strip(j,items):
    s = scenery(2).copy()
    reach = 50
    x = 140+round(reach*shake.bend(j))
    i = shake.nearest(j)
    live = j.elapsed<shake.release(j) and not j.beats[i]
    good = abs(j.elapsed-shake.peak(j,i))<=shake.window(j)
    edge = round(reach*math.cos(math.pi*shake.window(j)/shake.period(j)))
    # Frame a single twig with stationary leaves. Only its tip sways.
    for k in range(23):
        u = 8+k*17%72
        if k%2:
            u = 280-u
        v = 3+(k*3%10)
        pg.draw.line(s,"#34453a",(u-6,0),(u+3,v),2)
        pg.draw.ellipse(s,("#37694d","#578452","#426e46")[k%3],(u-6,v-4,10,6))
        pg.draw.line(s,"#85a759",(u-3,v-3),(u+1,v))
    for sign in (-1,1):
        lit = live and sign==(-1)**i
        l = 140+edge if sign>0 else 140-reach-11
        w = reach+11-edge
        pg.draw.rect(s,"#517757" if lit else "#2b5350",(l,4,w,22),border_radius=8)
        pg.draw.rect(s,HONEY if lit and good else MINT if lit else "#437469",(l,4,w,22),1,border_radius=8)
        for k in (-1,1):
            v = 140+sign*(edge+8)
            pg.draw.line(s,PAPER if lit else LINE,(v,15),(v+sign*4,15+4*k))
    for n in range(25):
        u = (n*79+j.elapsed*13)%279
        s.set_at((round(u),n*43%30),"#9cbe6b")
    tip = x,14
    # The thinner end of the twig moves most. A fork follows the bend.
    points = [(round(140+(x-140)*((u/10)**1.48)),round(34-2*u)) for u in range(11)]
    pg.draw.lines(s,"#422f25",False,points,4)
    pg.draw.lines(s,"#b68a50",False,points,2)
    fork = points[5]
    for sign in (-1,1):
        v = fork[0]+sign*10
        pg.draw.line(s,"#95653e",fork,(v,19),2)
        pg.draw.ellipse(s,"#699755",(v-5,17,9,5))
    for side in (-1,1):
        pg.draw.line(s,"#aa7248",tip,(x+side*13,9),2)
        pg.draw.ellipse(s,"#83bd62" if side<0 else "#bbd774",(x+side*12-5,6,10,6))
        pg.draw.line(s,"#4d814a",(x+side*12,9),(x,13))
    pg.draw.ellipse(s,INK,(x-5,8,11,12))
    pg.draw.ellipse(s,HONEY if good else "#e49053",(x-4,9,9,10))
    pg.draw.line(s,PAPER,(x-2,11),(x,11))
    # A few motes on the side that was just caught, fading into the foliage.
    if j.beats[i]>0 and j.elapsed<shake.release(j):
        for n in range(4):
            k = (n+1)*1.41
            pg.draw.line(s,HONEY if j.beats[i]==2 else MINT,
                         (x+round(13*math.cos(k)),14+round(10*math.sin(k))),
                         (x+round(15*math.cos(k)),14+round(12*math.sin(k))))
    if j.elapsed>=shake.release(j):
        # At release the cue makes way for the same falling items shown in
        # the tree. Each lands with a small bounce, then settles on the grass.
        ground = scenery(2).copy()
        s.set_alpha(round(255*(1-ease(j.elapsed-shake.release(j),0,.29))))
        ground.blit(s,(0,round(15*ease(j.elapsed-shake.release(j),0,.29))))
        s = ground
        drops = items[:shake.quantity(j)]
        for k,item in enumerate(drops):
            u = max(0.,j.elapsed-shake.release(j)-.048*k)
            if not u:
                continue
            v = min(1.,u/.61)
            x = round(140+(k-(len(drops)-1)/2)*38*(.42+.58*v))
            y = round(-7+26*v*v-4*math.sin(math.pi*ease(u,.61,.81)))
            icon = keepsakes.icon(item)
            s.blit(icon,icon.get_rect(center=(x,y)))
        return s
    return s


def draw(a):
    g,j = a.game,a.game.job
    if fishtrack.active(j):
        return draw_gauge(a,j)
    if handfish.active(j):
        return draw_pool(a,j)
    # An empty or last branch has no timing bonus.
    if j.beats==[]:
        return
    s = a.screen
    t = j.elapsed
    dy = round(13*(1-ease(t,0,.2))+13*ease(t,j.duration-.23,j.duration))
    panel = BOX.move(0,dy)
    if j.beats:
        items = ecology.stock(g,j.target)
        i = shake.nearest(j)
        window = shake.window(j)
        delta = t-shake.peak(j,i)
        title = ecology.species(g,j.target)+"   ·   枝头 "+str(len(items))+" 件"
        end = t>=shake.release(j)
        color = MINT
        command = "轻点   空格"
        hint = "枝头进入亮框就点一下，共三次"
        if end:
            command = "正在拾取"
            title = ecology.species(g,j.target)+"   ·   收获"
            text = ("拾起来了","接得好","漂亮！")[j.grade]
            hint = "这次摇下 "+str(min(len(items),shake.quantity(j)))+" 件"
        elif j.beats[i]:
            text = {-1:"早了一点" if j.stop<0 else "慢了一步",1:"接住了",2:"正好！"}[j.beats[i]]
            color = HONEY if j.beats[i]==2 else MINT if j.beats[i]>0 else MUTED
        elif abs(delta)<=window:
            text,color = "现在点一下",HONEY
        else:
            text = "等它向"+("右" if i%2==0 else "左")+"摆" if delta<0 else "准备回摆"
        strip = branch_strip(j,items)
    else:
        d = j.duel
        hand = j.name=="scoop"
        mode = fishing.state(j)
        end = mode=="done"
        title = ("徒手捞鱼" if hand else "钓鱼")+"   ·   "+fishing.STYLES[d["seed"]%4]
        color = dict(run=CORAL,warn=HONEY,pull=MINT,cast=PAPER,done=HONEY)[mode]
        text = dict(cast="等鱼靠近" if hand else "等鱼咬钩",pull="慢慢围拢" if hand else "平稳收线",
                    warn="要冲了，松手",run="让它游" if hand else "让线",
                    done=("鱼受惊了" if hand else "鱼线断了") if d["broken"] else
                    ("溜走了","稳稳拿下","漂亮！")[j.grade])[mode]
        command = "松开" if mode in ("warn","run") else "按住   空格" if mode=="pull" else "准备" if not end else "收手" if hand else "收竿"
        hint = ("惊扰满格鱼会逃走" if hand else "拉力满格会断线")
        if end:
            hint = ("掌心一合，接住了。" if hand else "收线，摘钩。") if j.grade else (
                "下次鱼一掉头变黄就松开。" if d["broken"] else "鱼一慢下来，就按住空格。")
        if mode=="pull" and t-d.get('last_evade',-9)<.46:
            text = "好，继续围拢" if hand else "好，继续收线"
        if d["strain"]>.74 and not end:
            text,color,command = ("快吓跑了" if hand else "线快断了"),CORAL,"松开"
        strip = fish_strip(j)
    pg.draw.rect(s,INK,panel,border_radius=12)
    pg.draw.rect(s,LINE,panel,1,border_radius=12)
    y = panel.y
    a.text(title,201,y+10,15,PAPER)
    a.text(text,430,y+7,18,color)
    if j.beats:
        for k,result in enumerate(j.beats):
            missed = result<0 or not result and t>shake.peak(j,k)+window
            tint = HONEY if result==2 else MINT if result>0 else "#88534b" if missed else LINE
            pg.draw.rect(s,tint,(676+k*29,y+18,22,6),border_radius=3)
    else:
        left = max(0.,sum(fishing.phases(j)[:2])-t)
        a.text(fishing.LEVELS[j.level]+(f"   {left:.1f} 秒" if not end else ""),649,y+10,14,MUTED)
    s.blit(pg.transform.scale_by(strip,2),(200,y+39))
    if j.beats:
        a.text(hint,201,y+114,15,PAPER)
        if end:
            left = max(0,len(items)-shake.quantity(j))
            a.text(f"树上还剩 {left} 件" if left else "树上空了，过些时候再来",343,y+115,14,MUTED)
    else:
        a.text("惊扰" if hand else "拉力",201,y+106,14,PAPER)
        pg.draw.rect(s,LINE,(243,y+114,280,6),border_radius=3)
        pg.draw.rect(s,"#995c53",(454,y+114,69,6),border_radius=3)
        pg.draw.rect(s,CORAL if d["strain"]>.72 else HONEY,(243,y+114,round(280*d["strain"]),6),border_radius=3)
        a.text(hint if end else "越过绿线有收获，金线更多  ·  "+hint,201,y+126,13,MUTED)
    active = not end and (g.pulling if j.duel else abs(delta)<=window)
    btn = pg.Rect(571,y+106,188,36)
    pg.draw.rect(s,"#365953" if active else "#233f42",btn,border_radius=6)
    font = a.assets.font(16)
    s.blit(font.render(command,True,color),(btn.centerx-font.size(command)[0]//2,btn.y+6))
    def press():
        if g.job is j and not end:
            if j.duel:
                a.reel_mouse = j
            rhythm.tap(g)
    a.buttons.append((panel,press,True))

# A low bank on either side leaves room for both hands at the turn.
POOL = pg.Rect(180,454,600,189)
BANK, REACH = 31,218


def follow_pointer(j,pos):
    if POOL.collidepoint(pos) and pos[1]<POOL.bottom-39 and handfish.mode(j)!='done':
        j.duel["aim"] = max(0.,min(1.,((pos[0]-200)/2-BANK)/REACH))


def draw_swimmer(s,x,y,t,side,tint,rush):
    def dots(*points):
        return [(x+side*i,y+k) for i,k in points]
    tail = round(2.8*math.sin(t*(32 if rush else 14)))
    pg.draw.ellipse(s,"#174154",(x-9,y+5,19,3))
    pg.draw.polygon(s,tint,dots((-6,0),(-12,-4+tail),(-11,3+tail)))
    pg.draw.polygon(s,"#152c35",dots((-8,0),(-4,-4),(3,-5),(9,0),(4,4),(-4,4)))
    pg.draw.polygon(s,tint,dots((-7,0),(-3,-3),(3,-4),(8,0),(3,3),(-4,3)))
    pg.draw.lines(s,"#fff1c5",False,dots((-5,1),(2,2),(6,0)))
    pg.draw.polygon(s,"#428780",dots((-4,-3),(-3,-6),(1,-4)))
    pg.draw.rect(s,INK,(x+side*4-1,y-2,2,2))
    for i in range(5 if rush else 2):
        z = (t*1.8+i*.38)%1
        pg.draw.circle(s,"#8bcac4",(x-round(side*(12+z*13)),y-round(z*10)),1,1)


@lru_cache(2)
def pool(sea):
    s = pg.Surface((280,47))
    for y in range(47):
        pg.draw.line(s,(19,113-y,140-y if sea else 116-y),(0,y),(279,y))
    for x in (18,76,175,184,233):
        pg.draw.polygon(s,"#206e75" if sea else "#217766",[(x,0),(x+6,0),(x-9,35),(x-20,35)])
    for k in range(56):
        x,y = k*73%280,39+(k*23)%8
        pg.draw.ellipse(s,"#194655",(x,y,13,11))
        pg.draw.line(s,"#376661",(x+4,y+1),(x+9,y+1))
    for x in (6,13,24,64,150,224,258,270):
        for k in range(5):
            h = 5+(x*19+k*17)%12+10*int(x<20 or x>255)
            pg.draw.lines(s,("#286450","#408660","#549669")[k%3],False,
                          [(x,46),(x+k-2,46-h//2),(x+3*k-7,46-h)],2)
    return s


def palms(s,centre,gap,close,tone):
    for side in (-1,1):
        x = centre+side*round(gap*(1-close)+7*close)
        def at(i,y):
            return x+side*i,y
        # Cuffed sleeves, bent wrists, four fingers and an opposing thumb.
        pg.draw.line(s,"#123742",at(6,32),at(14,49),14)
        pg.draw.line(s,"#38677a",at(6,34),at(14,49),11)
        pg.draw.line(s,"#7a9e95",at(0,37),at(11,31),3)
        pg.draw.polygon(s,"#513b33",[at(7,32),at(2,36),at(-5,31),at(-4,19),at(5,17)])
        pg.draw.polygon(s,"#db9567",[at(6,32),at(2,35),at(-4,30),at(-3,20),at(4,18)])
        for i,h in enumerate((12,10,12,16)):
            u = i*2-3
            pg.draw.line(s,"#804f3d",at(u,23),at(u-2,h),3)
            pg.draw.line(s,"#ffd69b",at(u,22),at(u-2,h+1),2)
        pg.draw.lines(s,"#ffd8a0",False,[at(1,30),at(-6,27),at(-9,22)],3)
        pg.draw.line(s,"#fff1bc",at(-8,22),at(-7,25))
        pg.draw.lines(s,tone,False,[at(-5,7),at(-1,7),at(-1,4)])


def pool_strip(j,mode):
    d,t = j.duel,j.elapsed
    s = pool(j.level==3).copy()
    for k in range(22):
        x = (k*87+int(t*(10+k%5)))%280
        y = (k*13)%7
        pg.draw.line(s,"#56aaa5",(x,y),(x+5+k%6,y))
    for k in range(9):
        x = (k*49+int(math.sin(t+k)*3))%280
        y = 45-round((k*19+7*t)%45)
        pg.draw.circle(s,"#539493",(x,y),1+k%2,1)
    centre = BANK+round(REACH*d["palm"])
    x = BANK+round(REACH*handfish.path(j))
    y = 19+round(math.sin(t*3)*2)
    gap = round(REACH*handfish.radius(j))
    side = 1 if handfish.path(j)>handfish.path(j,t-.045) else -1
    aligned = mode in ("steady","close","gold")
    close = 0.
    if mode=="done":
        move = ease(t-handfish.end(j),0,.77)
        if j.grade:
            x += round((centre-x)*ease(move,0,.3))
            y -= round(7*move)
            close = ease(move,0,.35)
        else:
            x += round(side*move*300)
    elif mode=="miss":
        close = math.sin(math.pi*ease(t-d["miss"],0,.52))
    tone = MINT if aligned else CORAL if mode=="miss" else "#90c1bd"
    if mode!="done":
        pg.draw.line(s,tone,(centre-gap,6),(centre+gap,6))
        if d["progress"]>=1:
            r = round(.53*gap)
            pg.draw.line(s,HONEY,(centre-r,6),(centre+r,6),2)
        pg.draw.polygon(s,tone,[(centre-2,5),(centre+2,5),(centre,8)])
    palms(s,centre,gap,close,tone)
    draw_swimmer(s,x,y,t,side,HONEY if mode=="gold" or j.grade==2 else "#9cebc5",mode=="miss")
    return s


def draw_pool(a,j):
    s,d,t = a.screen,j.duel,j.elapsed
    state = handfish.mode(j)
    ended = state=="done"
    ready = d["progress"]>=1
    y = POOL.y
    pg.draw.rect(s,INK,POOL,border_radius=12)
    pg.draw.rect(s,LINE,POOL,1,border_radius=12)
    if ended:
        message = ("溜走了","捞到了","正中掌心！")[j.grade]
    elif state=="miss":
        message = "扑空了，再来" if ready else "别急，再跟一会儿"
    elif state=="ready":
        message = "让鱼游到双手之间"
    elif state=="follow":
        message = "双手对准鱼" if not ready else "等鱼回到掌心"
    elif state=="steady":
        message = "稳住，跟着游"
    else:
        message = "合掌！" if state=="close" else "正中，合掌！"
    tone = CORAL if state=="miss" else HONEY if state=="gold" or j.grade else MINT
    a.text(("外海" if j.level==3 else "湖中")+"捞鱼   ·   "+handfish.STYLES[d["seed"]%4],201,y+10,15,PAPER)
    a.text(message,413,y+7,18,tone)
    if not ended:
        left = handfish.end(j)-max(t,handfish.READY)
        a.text(f"剩余  {left:.1f} 秒",652,y+10,14,CORAL if left<2 else MUTED)
    s.blit(pg.transform.scale_by(pool_strip(j,state),2),(200,y+39))
    a.text("跟稳了" if ready else "跟随",201,y+138,14,HONEY if ready else PAPER)
    pg.draw.rect(s,LINE,(256,y+146,276,6),border_radius=3)
    pg.draw.rect(s,HONEY if ready else MINT,(256,y+146,round(276*d["progress"]),6),border_radius=3)
    hint = "鼠标或左右键跟住鱼，攒满后单击或按空格合掌"
    if ready:
        hint = "鱼在双手间就能抓，正对金色刻度收获更多"
    if ended:
        hint = "托住鱼，慢慢抬出水面。" if j.grade else "鱼潜下去了，等一会儿它会游回来。"
    a.text(hint,201,y+160,14,MUTED)
    live = state in ("gold","close")
    btn = pg.Rect(570,y+141,189,36)
    pg.draw.rect(s,"#526042" if state=="gold" else "#276556" if live else "#233f42",btn,border_radius=6)
    caption = "收手" if ended else "合掌   空格" if live else "对准鱼" if ready else "跟着鱼游"
    font = a.assets.font(16)
    s.blit(font.render(caption,True,tone if live else MUTED),(btn.centerx-font.size(caption)[0]//2,btn.y+6))
    def press():
        if a.game.job is j and not ended:
            handfish.tap(a.game,j)
    a.buttons.append((POOL,press,True))

# The marker, fish and band are on one scale. A separate bar shows the catch.
GAUGE = pg.Rect(211,483,538,160)


def draw_gauge(a,j):
    s,d,t = a.screen,j.duel,j.elapsed
    hand = j.name=="scoop"
    mode = fishtrack.state(j)
    done = mode=="done"
    start,span,tail = fishtrack.phases(j)
    left = min(span,max(0.,start+span-t))
    dy = round(12*(1-ease(t,0,.22))+12*ease(t,j.duration-.24,j.duration))
    panel = GAUGE.move(0,dy)
    x,y = panel.topleft
    color = HONEY if mode=="gold" else MINT if mode=="steady" else PAPER
    title = "徒手捞鱼" if hand else "钓鱼"
    hint = "按住向右    松开向左"
    if done:
        color = (MUTED,MINT,HONEY)[j.grade]
        status = ("鱼游走了","抓到了" if hand else "上钩了","漂亮！")[j.grade]
        hint = ("正在合掌" if hand else "正在收竿") if j.grade else "轻点可以微调"
    elif mode=="cast":
        status = "靠近鱼影" if hand else "等鱼咬钩"
    elif mode=="follow":
        status = "按住向右" if fishtrack.gap(j)>0 else "松开向左"
        if d["away"]>fishtrack.GRACE:
            color = CORAL
    else:
        status = "正中间" if mode=="gold" else "跟住了"
    # Render the shoal in the same pixel scale as the island, behind the rail.
    pg.draw.rect(s,"#0c2025",panel.move(0,3),border_radius=13)
    pg.draw.rect(s,"#102c31",panel,border_radius=13)
    pg.draw.rect(s,"#58766e",panel,1,border_radius=13)
    a.text(title,x+20,y+10,18,PAPER)
    a.text(fishtrack.STYLES[d["seed"]%4]+"  ·  "+fishing.LEVELS[j.level],x+112,y+13,14,MUTED)
    right = "" if done else f"{left:.1f} 秒" if left<4 else ""
    a.text(right,x+358,y+13,14,CORAL if left<2 else MUTED)
    a.text(status,x+446,y+10,16,color)
    width = panel.w-40
    scale = width-8
    origin = x+24
    goal = fishtrack.target(j)
    gx = origin+round(scale*goal)
    px = origin+round(scale*d["cursor"])
    half = round(scale*fishtrack.WINDOW[j.level])
    rail = y+82
    pond = scenery(0).copy()
    direction = 1 if goal>fishtrack.target(j,t-.05) else -1
    if done:
        direction = 1 if not j.grade else -1
    for k in range(12):
        bx = round((k*71+math.sin(t+k)*2)%246)
        by = round(24-(t*8+k*19)%25)
        pg.draw.circle(pond,"#5da5a1",(bx,by),1)
    bubble = 1.3*math.sin(t*5)
    if done:
        bubble += (-10 if j.grade else 13)*ease(t,start+span,start+span+tail*.68)
    draw_swimmer(pond,round((gx-origin+4)/2),round(10+bubble),t,direction,
                 "#ffd080" if mode=="gold" or j.grade else "#9de7d6",abs(fishtrack.gap(j))>1)
    s.blit(pg.transform.scale_by(pond.subsurface((0,0,width//2,28)),2),(x+20,y+40))
    pg.draw.rect(s,"#17383e",(x+20,rail-6,width,13),border_radius=6)
    for k in range(1,20):
        xx = origin+round(scale*k/20)
        pg.draw.line(s,"#527879",(xx,rail-3),(xx,rail+3))
    pg.draw.rect(s,"#bd8441",(gx-half,rail-8,2*half,17),border_radius=6)
    pg.draw.rect(s,"#f0b75d",(gx-half+2,rail-7,2*half-4,13),border_radius=5)
    pg.draw.rect(s,"#ffe999",(gx-half//2,rail-7,half,14),border_radius=4)
    pg.draw.polygon(s,"#fff3bb",[(gx-4,rail-12),(gx+4,rail-12),(gx,rail-9)])
    pg.draw.rect(s,"#123237",(px-5,rail-15,10,31),border_radius=4)
    pg.draw.rect(s,"#ffffff",(px-3,rail-13,6,27),border_radius=3)
    a.text("围拢" if hand else "收线",x+20,y+101,14,MUTED)
    fill = 393
    pg.draw.rect(s,"#29474a",(x+64,y+109,fill,8),border_radius=4)
    amount = round(fill*d["progress"])
    if amount:
        pg.draw.rect(s,MINT if color==PAPER else color,(x+64,y+109,amount,8),border_radius=4)
    percent = 100 if j.grade else min(99,int(d["progress"]*100))
    a.text(f"{percent}%",x+471,y+100,15,PAPER)
    if done:
        help_text = "跟得越稳，收获越多" if j.grade else (
            "进度归零，鱼溜走了" if not d["progress"] else "时间到了，鱼溜走了")
    elif mode=="follow" and d["away"]>fishtrack.GRACE:
        help_text = "快跟上，鱼要跑了！" if d["progress"]<.2 else "跟丢了，快回到金色区"
    else:
        help_text = "白线跟住金色区，满格自动"+("合掌" if hand else "收竿")
    a.text(help_text,x+20,y+129,14,CORAL if color==CORAL and not done else MUTED)
    if not done:
        label = "空格 / 左键"
        held = a.game.pulling
        pg.draw.rect(s,"#437768" if held else "#234648",(x+290,y+127,92,24),border_radius=5)
        a.text(label,x+299,y+129,14,MINT if held else PAPER)
    a.text(hint,x+391,y+129,13,MINT if not done and a.game.pulling else PAPER)
    a.buttons.append((panel,a.hold_gauge,True))
