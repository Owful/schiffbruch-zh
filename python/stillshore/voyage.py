"""The skipper's log and the passing steamer's lantern."""
import math
import pygame as pg
from . import rescue, beacon, shorelight, seasons
from .model import C

PAPER,GOLD,MUTED,INK,SEA = '#e4ede3','#f6d394','#aac2b7','#12292f','#81d8c2'


NOTES = ("短闪","长闪")
INTERVAL = 1.15


def ready_at(g):
    return .4+len(rescue.code(g))*INTERVAL


def open_log(a):
    if a.game.state!='play':
        return
    a.buttons.clear()
    a.menu = "passage"
    a.turn_started = None
    a.reply_start = None
    a.answer = []
    a.reply_error = False


def replay(a,delay=0.):
    a.last_flash = -1
    a.reply_start = a.elapsed+delay
    a.reply_error = False
    a.answer = []


def send(a,bit):
    if a.menu!='passage' or a.reply_start is None or a.elapsed-a.reply_start<ready_at(a.game) or a.reply_error:
        return
    a.answer.append(bit)
    if len(a.answer)<len(rescue.code(a.game)):
        return
    if rescue.reply(a.game,a.answer):
        if a.game.signal>=rescue.RESCUED:
            a.back()
        else:
            a.turn_started = a.elapsed
            replay(a,.95)
    else:
        a.reply_error = True


def key(a,k):
    if k in (pg.K_ESCAPE,pg.K_r):
        a.back()
    elif k==pg.K_m and a.reply_start is None:
        a.back()
        a.toggle_map()
    elif a.reply_start is not None:
        if k==pg.K_SPACE:
            replay(a)
        elif k==pg.K_BACKSPACE and a.answer and not a.reply_error:
            a.answer.pop()
        elif k in (pg.K_1,pg.K_2,pg.K_KP1,pg.K_KP2):
            send(a,int(k in (pg.K_2,pg.K_KP2)))


def flash(g,t):
    signals = rescue.code(g)
    idx = int((t-.28)/INTERVAL)
    if t>=.28 and idx<len(signals):
        return idx, (t-.28)%INTERVAL < (.77 if signals[idx] else .26)
    return -1,False


def horizon(g,time,observations):
    """Each new bearing separates two breakers that appeared joined."""
    s = pg.Surface((354,58))
    evening,night = seasons.light(g.season,g.minute)
    def shade(day,dusk,dark):
        return tuple(round((v*(1-evening)+w*evening)*(1-night)+z*night)
                     for v,w,z in zip(day,dusk,dark))
    top = shade((64,127,155),(106,83,115),(16,39,58))
    rim = shade((236,231,182),(255,176,101),(59,83,98))
    water = shade((28,111,128),(54,86,100),(17,57,67))
    for y in range(38):
        color = tuple(round(p+(q-p)*y/38) for p,q in zip(top,rim))
        pg.draw.line(s,color,(0,y),(354,y))
    s.fill(water,(0,38,354,20))
    if night>.55:
        for i in range(21):
            s.set_at((10+i*73%340,4+i*19%25),'#adbbc0')
    else:
        for k in range(5):
            x,y = round((25+k*109+time*1.3)%385)-20,7+5*(k%3)
            for i in range(5):
                pg.draw.ellipse(s,rim,(x+i*4,y-i%3,8,2+i%3))
    pg.draw.circle(s,'#ffe2ac' if night>.55 else '#fff4ce',(74,26),7)
    pg.draw.polygon(s,'#203c47',[(0,38),(0,16),(15,24),(28,21),(51,32),(106,38)])
    pg.draw.polygon(s,'#182f39',[(302,39),(332,24),(353,20),(353,39)])
    for i in range(86):
        x,y = 4+i*37%341,40+i*31%17
        w = round(4+3*math.sin(time*2+i))
        pg.draw.line(s,'#ceac7d' if abs(x-74)<8 else '#38777c',(x,y),(x+w,y))
    gap = int(42*seasons.rise(observations,3,4))
    for k in range(18):
        x = 68+12*k
        if abs(x-161)<gap:
            continue
        y = (49 if x>161 else 46)+k%3
        h = 2+k*13%5
        light = math.sin(time*3-k*.44)
        if observations>=(.45 if k%3==0 else 1.55 if k<8 else 2.45) and k%3!=2:
            pg.draw.polygon(s,"#243b43",[(x-6,y),(x-2,y-h),(x+2,y-h+1),(x+6,y)])
        pg.draw.line(s,"#7bb9b3",(x-5,y),(x+6,y))
        pg.draw.line(s,"#fbf1d7",(x-4,y-round(light)),(x+round(2+light*4),y))
    if gap>36:
        for i in range(5):
            x = 161+int(3*math.sin(i+time*2))
            pg.draw.line(s,"#ffdf95",(x-3-i,41+i*3),(x+3+i,41+i*3))
    return s


def sightline(a):
    g,j = a.game,a.game.job
    u = j.elapsed/j.duration
    if u<=.1 or u>=.96:
        return
    count = len(g.observations)
    shift = seasons.rise(u,.22,.71)
    pic = horizon(g,a.elapsed,count+shift)
    frame = pg.Surface((556,120),pg.SRCALPHA)
    pg.draw.rect(frame,INK,frame.get_rect(),border_radius=11)
    pg.draw.rect(frame,"#547674",frame.get_rect(),1,border_radius=11)
    frame.blit(pg.transform.scale(pic,(526,77)),(15,10))
    hint = rescue.NOTES[count] if shift>.55 else "等一阵浪过去……"
    frame.blit(a.assets.font(15).render(hint,True,GOLD),(25,90))
    frame.blit(a.assets.font(14).render(f"辨礁   {count+1} / {rescue.VIEWS}",True,MUTED),(450,91))
    frame.set_alpha(round(255*seasons.rise(u,.1,.25)*(1-seasons.rise(u,.86,.96))))
    a.screen.blit(frame,(202,515))


def seascape(a,lit):
    time = a.elapsed
    g = a.game
    s = horizon(g,time,rescue.VIEWS if g.surveyed and not g.rechart else len(g.observations))
    if g.signal<rescue.HAIL:
        a.screen.blit(pg.transform.scale_by(s,2),(286,139))
        return
    # In the second exchange the steamer has rounded the headland.
    near = float(rescue.acknowledged(g))
    if a.turn_started is not None:
        near *= seasons.rise(time-a.turn_started,0,1.1)
    x,y = 217+round(2*math.sin(time*.48)-56*near),37+round(.6*math.sin(time*2)+6*near)
    pg.draw.polygon(s,'#0d252e',[(x-26,y-5),(x+23,y-5),(x+16,y+1),(x-22,y+1)])
    pg.draw.line(s,'#b07a5c',(x-23,y-4),(x+20,y-4))
    pg.draw.rect(s,'#193139',(x-12,y-12,22,7))
    pg.draw.rect(s,'#192933',(x-10,y-17,5,6))
    pg.draw.line(s,'#162e39',(x+7,y-22),(x+7,y-9))
    for k in range(3):
        pg.draw.rect(s,'#d09b64',(x-3+4*k,y-10,2,2))
    for k in range(7):
        u = (time*.35+k/7)%1
        pg.draw.circle(s,'#395563',(x-8-round(u*26),y-18-round(u*8)),1+int(3*u))
    if lit:
        s.blit(shorelight.halo(6),(x-26,y-55))
        pg.draw.line(s,GOLD,(x-1,y-22),(x+15,y-22))
        pg.draw.line(s,GOLD,(x+7,y-28),(x+7,y-19))
        pg.draw.rect(s,'#ffffe3',(x+5,y-24,5,5))
        for i in range(6):
            u = x+7+round(2*math.sin(time*3+i))
            pg.draw.line(s,GOLD,(u-4+i//2,y+4+i*2),(u+4-i//2,y+4+i*2))
    a.screen.blit(pg.transform.scale_by(s,2),(286,139))


def run_reply(a,t):
    g = a.game
    idx,lit = flash(g,t)
    seascape(a,lit)
    call = rescue.code(g)
    count = len(call)
    if lit and a.last_flash!=idx and a.focused:
        a.last_flash = idx
        a.audio.effect(NOTES[call[idx]])
    ready = t>=ready_at(g) and not a.reply_error
    prompt = ("船已转向，记住接下来的五次闪光" if count==5 else "记住远处的四次闪光")
    title = "这次没对上，船还在等" if a.reply_error else "轮到我了" if ready else prompt
    a.text(title,305,279,24,GOLD)
    if g.bay:
        a.text("2 / 2   引船进湾" if count==5 else "1 / 2   报出方位",820,289,16,SEA)
    a.text("高音是短闪，低音是长闪。照原顺序回信。",305,324,16,PAPER)
    stride = 676//count
    for i in range(count):
        x = 306+i*stride
        mid = x+(stride-14)//2
        active = i==idx and lit
        wrong = a.reply_error and i<len(a.answer) and a.answer[i]!=call[i]
        shade = "#714c42" if wrong else "#486a69" if active else "#203c40"
        pg.draw.rect(a.screen,shade,(x,375,stride-14,65),border_radius=6)
        if i<len(a.answer) or active:
            long = a.answer[i] if i<len(a.answer) else call[i]
            a.text(NOTES[long],mid-17,382,17,GOLD)
            w = 83 if long else 26
            pg.draw.rect(a.screen,GOLD,(mid-w//2,421,w,4),border_radius=2)
        else:
            a.text(str(i+1),mid-5,394,17,MUTED)
    a.button("短闪   1",(305,475,150,43),lambda:send(a,0),ready,active=ready)
    a.button("长闪   2",(470,475,150,43),lambda:send(a,1),ready,active=ready)
    a.button("再看一次   空格",(707,475,262,43),lambda:replay(a))
    hint = ("红色的那几次没对上。按空格重看这一段。" if a.reply_error else
            "按 1 或 2 回信。按退格键可撤回上一次。" if a.answer else
            "按数字键或点击按钮回信。这时岛上的时间会暂停。")
    a.text(hint,306,548,15,MUTED)
    if a.answer and ready:
        a.button("撤回",(635,475,60,43),lambda:key(a,pg.K_BACKSPACE))


def draw(a):
    g,s = a.game,a.screen
    a.draw_world()
    s.set_clip(None)
    veil = pg.Surface(s.get_size(),pg.SRCALPHA)
    veil.fill((6,19,26,173))
    s.blit(veil,(0,0))
    pg.draw.rect(s,INK,(264,59,752,604),border_radius=13)
    pg.draw.line(s,GOLD,(280,60),(998,60),2)
    a.text("远处有一盏灯",300,84,25,GOLD)
    a.text(f"救援信号    {int(g.signal/3600)}%",771,93,16,PAPER)
    a.button("×",(941,82,44,39),a.back)
    if a.reply_start is not None:
        run_reply(a,a.elapsed-a.reply_start)
        return
    seascape(a,False)
    sos,fires = rescue.lights(g)
    chart = rescue.has_chart(g) or g.surveyed
    issue = rescue.can_watch(g,g.position)
    pair = rescue.relay(g,fires)
    seen = g.own(C['ROHFERNROHR'])
    ship = next(((x,y) for x,col in enumerate(g.tiles) for y,t in enumerate(col)
                 if t.obj==(37 if seen else 36)),None)
    ship_dir = '往画面'+beacon.bearing(g.position,ship)+'找沉船。' if ship else ''
    old = g.surveyed and not g.bay
    done_chart = g.surveyed and not g.rechart
    count = len(g.observations)
    first = "望远镜已到手。建好求救标记，点燃篝火。" if seen else ship_dir+"打捞望远镜，再建求救标记、点火。"
    clues = "找到入港的旧航线。浪花下面藏着两道礁脊。" if chart else "从另一艘船捞图，或敲开两个补给箱。"+(ship_dir if seen else "")
    sight = (f"接船湾 · {rescue.course(g)}。按 M 查看金旗范围。" if rescue.destination(g) else "已记下航向。" if old else
             "这里能看清海面，举镜看看。" if not issue else
             issue+"。" if seen and chart else "走遍四面海岸，从不同山脊看浪花。")
    fires_hint = ("间隔 6 格，一堆火离海 2 格内。岸灯可代替它。" if old else
                  "湾内距海 2 格内点前灯，至少 6 格外点后灯。岸灯可替一处。")
    smoke = (f"前灯白烟还剩 {math.ceil(g.smoke)} 秒，留在湾内回应船灯。" if g.smoke else
             "岸灯整夜都亮着。到湾内岸边回信。" if g.bay and rescue.smoke_ready(g) else
             "两处火都亮着时，在海边回应船灯。" if old else
             "85% 时给前灯添棕叶或藤蔓。到 95% 后，在湾内岸边回信。")
    steps = (
        ("第一缕烟",seen and sos and bool(fires),25,first),
        ("残缺海图",chart,50,clues),
        ("辨礁" if done_chart else f"辨礁 {count}/{rescue.VIEWS}",done_chart,75,sight),
        ("双火引航",pair,85 if not old else 95,fires_hint),
        ("守灯回信",g.signal>=rescue.RESCUED,100,smoke))
    for i,(name,done,cap,desc) in enumerate(steps):
        y = 272+i*55
        current = not done and all(row[1] for row in steps[:i])
        tone = SEA if done else GOLD if current else MUTED
        pg.draw.line(s,'#2d494c',(302,y+49),(974,y+49))
        a.text("已成" if done else f"0{i+1}",304,y+11,14,tone)
        a.text(name,361,y+8,18,tone)
        a.text(f"{cap}%",457,y+11,14,tone)
        a.text(desc,523,y+4,14,PAPER if current else MUTED,450)
    ready = not rescue.missing(g)
    label = ("回应船灯" if ready else "举镜观测" if not issue else "返回岛上")
    def act():
        if ready:
            replay(a)
        else:
            a.back()
            if not issue:
                g.request('watch',g.position)
    a.text(a.objective(),304,572,17,GOLD)
    tip = ("方位已确认。只要再回最后一串灯号。" if rescue.acknowledged(g) else
           "白烟维持 90 秒。湾内有岸灯就不必升烟。" if g.bay and pair else
           "手记里有守灯人的留言。找两页就能拼出航线。" if not count and not seen else
           "按 M 看已经观测过的山头，按 H 看地势。" if not g.surveyed else "火熄后，已经积累的信号仍会保留。")
    if rescue.can_revisit(g):
        def revisit():
            g.rechart = not g.rechart
            a.buttons.clear()
        if not (g.job and g.job.name=="watch"):
            a.button("暂停重勘" if g.rechart else "继续重勘" if count else "重勘海岸",
                     (852,386,119,37),revisit)
        tip = ("重勘中，接船湾暂时隐藏。暂停可恢复原航线。" if g.rechart else
               "可自选重勘四面海岸，保留原接船湾和信号。")
    a.text(tip,304,604,14,MUTED)
    if g.bay or (chart and seen):
        def show_map():
            a.back()
            a.toggle_map()
        a.button("地图 M",(663,573,106,49),show_map)
    a.button(label,(784,573,188,49),act,active=ready or not issue)


def homeward(a):
    """Let the last exchange and the voyage read as one continuous scene."""
    g,s = a.game,a.screen
    state = g.state
    s.fill("#0c1d25",(0,0,1280,64))
    s.fill("#0c1d25",(0,658,1280,62))
    a.text("余岸",26,14,27,GOLD)
    a.text(f"第 {g.day} 天    ·    {seasons.clock(g.minute)}",149,26,15,PAPER)
    a.button("菜单 Esc",(1145,12,115,40),lambda:setattr(a,"menu","pause"))
    pg.draw.rect(s,INK,(960,64,320,594))
    a.text("归航",995,104,26,GOLD)
    a.text("船灯已确认",995,154,15,SEA)
    pg.draw.line(s,"#44605e",(995,196),(1244,196))
    line = {"rescue_walk":"听见汽笛了。我得去岸边。","rescue_approach":"它从两排白浪中间穿了过来，正朝我开。" if g.bay else "它朝岸边开过来了。",
            "rescue_board":"有人从甲板上伸出一只手。","rescue_depart":"终于能坐下来，好好看一眼这座岛了。"}[state]
    a.text(line,995,224,18,PAPER,229)
    if g.bay:
        a.text("接船湾",995,405,16,GOLD)
        a.text("离岸前的最后一笔",995,438,14,MUTED)
        a.text("几座山头，一条水道。\n下一艘船就不会像我一样，\n撞上那排礁石了。",995,483,15,PAPER,233)
    else:
        a.text("灯火还亮着。",995,438,15,MUTED)
    pg.draw.line(s,"#34504f",(0,659),(1280,659))
    a.text("远处有一盏灯",26,678,16,GOLD)
    a.text("海风终于从身后吹来了。" if state=="rescue_depart" else "这次，它看见我了。",241,678,16,PAPER)
