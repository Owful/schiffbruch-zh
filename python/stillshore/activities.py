"""Pose scores for the island traveller. Normalized time is the saved job clock."""
import math
import pygame as pg

from . import foley, forage, timing
from .actor import (V, O, WIDTH, HEIGHT, EDGE, INK, GOLD, Pose, blank, oriented, xy, stamp, dot,
                    cel, line, ease, pulse, track)
from .model import BUILD_WORK, FIREPITS, LAKE, TREES, TRUNKS

ORIGIN = O
ACTIONS = {"watch","warm","snuff","inspect","repair","sleep","seawater","sow","water","harvest","pick","search","gather","fish","drink","fill","catch","eat","use","bandage",
           "craft","chop","destroy","open","build","dig","plant","uproot","light","feed","rest",
           "hunt","board","land","beacon"}


def water_target(g,job):
    """Use the actual near bank even if the player clicked the far side of a lake."""
    def water(p):
        t = g.tile(*p)
        return t.seen and (t.art in (1,LAKE) or 1<=t.obj<=24)
    candidates = [p for p in g.neighbors(*g.position) if water(p)]
    if candidates:
        bank = min(candidates,key=lambda p:math.dist(p,job.target))
        offset = V(g.world_position(*bank))-g.world_position()
        if offset.length()>35:
            offset.scale_to_length(35)
        return offset
    if water(g.position) and not g.boating:
        return V(11,2)
    return V(22,7)


def ripple(s,p,t):
    if not 0<t<1:
        return
    w = 1+round(6*t)
    box = pg.Rect(0,0,2*w+1,2+round(4*t))
    box.center = xy(p)
    pg.draw.arc(s,(206,248,240,round(210*(1-t))),box,.25,2.7)
    pg.draw.arc(s,(177,238,245,round(210*(1-t))),box,3.4,5.8)


def trace(s,point,u,kind,side):
    """Small, short-lived contacts at the working hand."""
    if not 0<u<1:
        return
    if kind=="water":
        ripple(s,point,u)
    for i in range(3):
        k = u-i*.11
        if not 0<k<.79:
            continue
        pos = point+V(side*(i+2)*2*k,-(3+i)*math.sin(k*math.pi*1.24))
        if kind=="water":
            dot(s,"#b4e7e7",pos)
        elif kind=="sand":
            dot(s,("#eecb7c","#a57847","#fff5c3")[i],pos)
        elif kind=="forest":
            line(s,("#bf9741","#9d622c","#bca348")[i],pos,pos+V(1,i%2))
        elif kind=="rock":
            dot(s,"#b9baa4",pos)
        else:
            line(s,("#7baa40","#b8d864","#629043")[i],pos,pos+V(-1,1))


def search(s,t,kind,variant,boat):
    # Plant the forward foot before kneeling. Hold the hips still during the
    # actual search. Only the eyes, wrists and elbows follow the second pass.
    high = variant >= 2
    down = pulse(t,.10,.34,.66,.93)
    reach = pulse(t,.21,.38,.60,.76)
    glance = pulse(t,.015,.09,.14,.25)
    inspect = pulse(t,.62,.77,.80,.94)
    second = pulse(t,.40,.48,.49,.57)
    sweep = math.sin(math.tau*(t-.36)*(2.7 if high else 3.5))*reach
    lean = down*(2.1 if kind!="forest" else 1.3)-.95*second
    view = "side" if reach>.42 else "front" if glance>.5 or inspect>.75 else "three"
    p = Pose(down,lean,look=view,boat=boat)
    p.sway = -.9*down+.5*sweep
    p.tilt = int(down>.44 and second<.6)
    p.face.x += .65*sweep
    p.face.y -= .7*inspect
    work = O+V(7,-1)
    if high:
        p.hand = p.hand.lerp(p.face+V(5,7),glance)
    else:
        p.other += V(2,-3)*glance
    # The free hand supports the raised knee unless it is moving a branch.
    support = O+V(5,-5)
    if kind=="sand":
        contact = work+V(3*sweep,-1.8*second)
        p.elbow = p.near+V(-1+2*reach,4)
        support += V(1.2+sweep,-second)
        if reach>.3:
            for j in range(3):
                line(s,("#af7546","#fff2c7","#d19956")[j],work+V(-1+j,j-1),work+V(2+j,j-1))
    elif kind=="forest":
        contact = work+V(1.5*sweep,-2.5+2*second)
        support += V(4+2*reach,-1+1.5*sweep)
        if down>.18:
            stem = O+V(9,0)
            tip = stem+V(1+reach*4,-9+2*sweep)*down
            line(s,"#305a3a",stem,tip)
            for j in range(3):
                leaf = stem.lerp(tip,.47+j*.25)
                line(s,("#8ba64c","#507637","#c7d06c")[j],leaf,leaf+V(3-5*(j%2),-2)*down,2)
    elif kind=="water":
        contact = work+V(2.6*sweep,1.4-3*second)
        support += V(2,-1.2*second)
        ripple(s,work,(t-.3)/.42)
    elif kind=="rock":
        lift = pulse(t,.37,.47,.57,.67)
        contact = work+V(-1,-3*lift)
        support = work+V(3,-1-3*lift)
        if down>.35:
            stone = cel(".kkkk.","kIIlik","kiiiik",".nnnn.")
            stamp(s,stone,contact-V(1,2))
    else:
        contact = work+V(-1.5+2.7*sweep,-1.6+1.3*sweep)
        support += V(4-2*sweep,1)
        if down>.25:
            for j in range(-2,3):
                root = O+V(8+j,0)
                blade = V(j*(.7+reach)+sweep,-4-abs(j)+reach)
                line(s,("#4a6d35","#c0ce5a","#779839")[j%3],root,root+blade*down)
    if boat:
        contact.y += 2
        support = O+V(5,-4)
    p.hand = p.hand.lerp(contact,reach)
    p.other = p.other.lerp(support,down)
    if kind not in ("rock","water"):
        p.hand.y -= second*(2 if high else 3.4)
    p.hand = p.hand.lerp(p.chest+V(4,-.7),inspect)
    p.other = p.other.lerp(p.chest+V(5,1),inspect)
    for i,when in enumerate((.35,.54)):
        trace(s,work,(t-when)/.20,kind,1 if i else -1)
    p.draw(s)
    if inspect>.22:
        stamp(s,cel(".Yb","bTo",".b."),p.hand-V(0,2))


def fishing(s,t,water,boat,grade=0,stress=0.,surge=0.,caught=True):
    # Raise, load the rod, cast, watch the float, strike, reel, unhook and pack.
    hold = pulse(t,.014,.102,.895,.98)
    cast = ease(t,.14,.26)
    strike = ease(t,.56,.64)
    reel = ease(t,.64,.793)
    stow = ease(t,.835,.965)
    wave = math.sin(t*math.tau*4)
    lean = track(t,(0,0),(.12,-1.4),(.23,1.4),(.48,.6),(.56,1.5),
                 (.65,-1.7),(.72,.3),(.84,1),(.96,0))
    p = Pose(0,lean,look="side" if .12<t<.78 else "three",boat=boat)
    p.tilt = int(.77<t<.90)
    p.sway = -abs(lean)*.8
    grip = p.chest+V(5,2+.5*wave)
    grip += V(-2.6,-3.5)*ease(t,.07,.13)*(1-cast)
    grip += V(-1,-3)*strike*(1-reel)
    p.hand = p.hand.lerp(grip,hold)
    grip = p.hand
    p.other = p.other.lerp(grip+V(1,-1),hold)
    theta = math.radians(track(t,(0,71),(.08,86),(.137,121),(.23,28),(.31,42),
                               (.52,39),(.56,23),(.65,98),(.72,65),(.82,87),
                               (.87,83),(.945,12),(1,-10))+wave)
    axis = V(math.cos(theta),-math.sin(theta))
    taut = max(stress,pulse(t,.50,.56,.625,.70))
    length = 24*ease(t,.02,.097)*(1-ease(t,.901,.985))
    tip = grip+axis*length+V(4,6)*taut
    mid = grip.lerp(tip,.57)+V(-1,-2.7)*taut
    weight = O+water+V(surge*4,math.sin(t*33)*.7+ease(t,.51,.555)*3+surge*2)
    bob = (tip+V(-1,6)).lerp(weight,cast)
    bob.y -= 7*math.sin(math.pi*cast)
    landing = grip+V(3,-2)
    bob = bob.lerp(landing,reel)
    bob.y -= math.sin(reel*math.pi)*9
    bob = bob.lerp(tip,stow)
    for when in (.24,.49):
        ripple(s,weight,(t-when)/.16)
    trace(s,O+water,(t-.585)/.157,"water",1)
    if length>1:
        slack = tip.lerp(bob,.46)+V(0,2.5*(1-taut)*(1-stow))
        line(s,(235,248,232,192),tip,slack)
        line(s,(235,248,232,192),slack,bob)
        if .12<t<.615:
            dot(s,"#fffdb5",bob)
            line(s,"#ec4638",bob+V(0,-2),bob+V(0,-1))
    p.draw(s)
    if length>1:
        line(s,EDGE,grip-axis*min(3,length),mid,2)
        line(s,"#e3b161",grip,mid)
        line(s,EDGE,mid,tip)
        dot(s,"#f6d68a",tip)
        stamp(s,cel("bk","Tb"),grip+V(0,1))
        dot(s,"#ffc384",grip)
    if caught and .615<t<.884:
        fish = bob if t<.81 else landing.lerp(p.hip+V(2,0),ease(t,.81,.884))
        if .765<t:
            line(s,EDGE,p.other,fish,3)
            line(s,"#ffbb75",p.other,fish)
        catch = cel(".kk.","kwEk","klek",".Ek.","k.k")
        stamp(s,pg.transform.scale_by(catch,1+grade*.48),fish-V(1+grade,0))
        dot(s,INK,fish+V(1,1))
        dot(s,"#88debf",fish+V(round(math.sin(t*106)*2),4))


def catch_pose(t,net,boat=False):
    reach = pulse(t,.025,.42,.54,.98)
    high = net==forage.BUG_NET
    p = Pose((.09 if high else .63)*reach,1.9*reach,boat=boat)
    p.hand = p.hand.lerp(p.chest+V(5,-1) if high else O+V(7,-4),reach)
    p.other = p.other.lerp(p.hand+V(2,-1),reach)
    return p


def provisions(s,t,job,boat):
    name = job.name
    if name=="use":
        name = {forage.BALM:"bandage", forage.MARK:"mark",forage.TORCH:'light'}.get(job.product,"eat")
    work = pulse(t,.015,.27,.74,.976)
    dip = name in ("mark","feed","light","fill") or name=="drink" and job.product!=180
    low = work*(1-ease(t,.34,.64)) if name=="drink" else work
    p = Pose(low if dip else 0.,low*1.55 if dip else .2*work,boat=boat)
    wave = math.sin(t*math.tau*3)
    prop = None
    if name=="catch":
        p = catch_pose(t,job.product)
    elif name in ("eat","drink"):
        lift = pulse(t,.30 if dip else .10,.52,.69,.9)
        p.face.y -= lift*.64
        p.blink = .50<t<.59
        point = O+V(8,0) if dip else p.hip+V(3,0)
        mouth = p.chest+V(5,-2+wave*.5)
        p.hand = p.hand.lerp(point,work).lerp(mouth,lift)
        p.other = p.other.lerp(p.hand+V(1,1),work)
        if dip:
            ripple(s,point,(t-.20)/.30)
        elif name=="drink":
            prop = cel(".b..","klk.","kEek","kddk",".kk.")
        else:
            if job.product in (forage.FRUIT,forage.COCONUT,forage.GRILLED):
                from .keepsakes import icon
                prop = pg.transform.scale(icon(job.product),(7,6))
            else:
                prop = cel(".e.", "crc","rRr",".b.") if job.name in ('eat','pick','harvest') else cel(".TTb","bttt",".bb.")
    elif name=="bandage":
        p.other = p.other.lerp(p.chest+V(3,3),work)
        p.hand = p.hand.lerp(p.other+V(-2+wave,-1+wave),work)
        prop = cel("lll","www","wll")
        p.tilt = int(work>.6)
    elif name=="fill":
        p.hand = p.hand.lerp(O+V(8,-1)-V(1,4)*ease(t,.52,.71),work)
        ripple(s,O+V(8,0),(t-.22)/.29)
        prop = cel(".b..","klk.","kEek","kddk",".kk.")
    else:
        p.hand = p.hand.lerp(O+V(7, -3+wave),work)
        p.other = p.other.lerp(O+V(8,-4),work)
        if name=="light":
            prop = cel(".oo.", "oYYo", ".tt.", ".bb.", ".bb.", ".tb.")
            for i in range(4):
                f = (t*4+i*.22)%1
                if .27<t<.83:
                    dot(s,GOLD,p.hand+V(i*1.5, -6*f))
        elif name=="mark":
            prop = cel(".wyw","..l.", "..t.","..v.")
        else:
            prop = cel(".bbbbbb","bTttttv","bovvbbb")
    p.draw(s)
    if prop and .10<t<.89:
        if name=="drink" and .4<t<.75:
            prop = pg.transform.rotate(prop,90)
        stamp(s,prop,p.hand-V(0,2))
        dot(s,"#ffd18b",p.hand)


def workbench(s,t,job):
    # Bring a short workpiece up to the raised knee. The hands meet on
    # the workpiece, then gather it against the vest before standing.
    down = pulse(t,.02,.21,.80,.98)
    p = Pose(down,1.1*down)
    grip = O+V(6,-6)
    phase = job.elapsed*math.tau
    strike = job.product in (146,148,151,153,154,forage.STRIKER)
    wave = math.sin(phase*(2.1 if strike else 1.6))
    p.tilt = int(down>.4)
    p.hand = p.hand.lerp(grip+V(-2,-2+2*wave) if strike else grip+V(2*wave,0),down)
    p.other = p.other.lerp(grip+V(2,1),down)
    p.draw(s)
    if down>.35:
        item = job.product
        if strike:
            stamp(s,cel("bbbbbbbb","tTTtttvb","bbbbbbbb"),p.other-V(6,1))
            stamp(s,cel(".kkk.","kiIIk",".nnk."),p.hand+V(0,-1))
        else:
            art = ("ktTTtk","ktvttk","kvttvk",".kkkk.")
            if item in (181,forage.BALM):
                art = (".wwlw","wllwl","lwwll",".uuu.")
            elif item==forage.TORCH:
                art = ("....ttT","...ttTo","..ttobb",".tTb...","bb.....")
            elif item==forage.LANTERN:
                art = ("..yy..",".ykky.","kyyyyk","kEwwEk","kdEEdk",".tyyt.")
            elif item in (forage.RATION,forage.ROAST,forage.GRILLED):
                art = (".Ttv.","tTtto","eEEed",".ndd.")
            elif item in (forage.BUG_NET,forage.CRAB_NET,forage.BASKET):
                art = ("yYYYYy","l.l..l",".ll.l.",".l.ll.","..ll..")
            stamp(s,cel(*art),p.other-V(4,3))
            dot(s,"#ffcf92",p.hand+V(1,0))


def salvage(s,t,install):
    """Drive the stake or break the clasp, then lower the tool and reach."""
    hits = timing.LAMP_TAPS if install else timing.BOX_HITS
    reach = pulse(t,.02 if install else .13,hits[0]-.05,hits[-1]+.02,hits[-1]+.09)
    drop = max(pulse(t,h-.074,h,h+.02,h+.095) for h in hits)
    lift = pulse(t,.42,.56,.82,.96) if install else pulse(t,.755,.803,.84,.90)
    high = pulse(t,.54,.70,.87,.96) if install else 0
    p = Pose((.44+.32*drop)*reach+(.78-.77*high)*lift,
             (.65+1.7*drop)*reach+2.2*lift,look="side")
    p.sway = -drop
    angle = math.radians(74-(67 if install else 84)*drop)
    axis = V(math.cos(angle),-math.sin(angle))
    hand = p.chest+V(4+1.9*drop,-5+drop*(-1 if install else 4))
    p.hand = p.hand.lerp(hand,reach)
    p.other = p.other.lerp(hand+axis*2,reach)
    mount = O+V(11,-8-13*high if install else -13)
    p.hand = p.hand.lerp(mount,lift)
    p.other = p.other.lerp(mount+V(1,-3),lift)
    p.draw(s)
    if reach>.1:
        tip = p.hand+axis*6*reach
        n = V(-axis.y,axis.x)*2
        line(s,INK,p.hand-axis*2,tip,3)
        line(s,"#df9852",p.hand-axis*2,tip)
        line(s,INK,tip-n,tip+n,5)
        line(s,"#72888d",tip-n,tip+n,3)
        line(s,"#c8d9c7",tip-n,tip)
        line(s,"#ffc27f",p.hand,p.hand+V(1,0),2)


def tool(s,t,job,elapsed):
    action = job.name
    axe = action=="destroy"
    spade = action in ("dig","plant","uproot") or action=="build" and job.product==38
    # Contact is tied to the existing impact samples, including the heavier
    # downbeat in the looping woodcutting recording.
    cycle = .61533 if axe else .86 if spade else .62
    lead = .12 if axe else .14 if spade else .24
    phase = ((elapsed-lead)/cycle+.54)%1
    drop = track(phase,(0,.45),(.30,0),(.54,1),(.63,.96),(.78,.69),(1,.45))
    active = pulse(t,.004,.086,.90,.989)
    swing = (drop-.5)*active
    bend = (.14 if axe else .52 if spade else .75)*active
    p = Pose(bend,(.55+1.9*swing)*active,look="side" if active>.45 else "three")
    p.sway = -.5-1.3*drop
    angle = math.radians((76-83*drop) if axe else (30-94*drop) if spade else (84-112*drop))
    axis = V(math.cos(angle),-math.sin(angle))
    hand = p.chest+V(4.5+drop*1.3,-2+drop*5.7)
    p.hand = p.hand.lerp(hand,active)
    p.other = p.other.lerp(hand+axis*2.8,active)
    p.draw(s)
    if active<.09:
        return
    # The grip is in front of the vest. Head, blade and grip use one shaft.
    length = (8 if axe else 7 if spade else 6)*active
    tip = p.hand+axis*length
    base = p.hand-axis*(3 if axe else 2)
    line(s,INK,base,tip,3)
    line(s,"#d49559",base,tip)
    normal = V(-axis.y,axis.x)
    if axe:
        blade = [tip-axis*2-normal*1.4,tip+axis-normal*1.7,
                 tip+axis*2+normal*3,tip-axis*2.8+normal*2]
        pg.draw.polygon(s,INK,[xy(v) for v in blade])
        line(s,"#9cbdc6",blade[3],blade[2],2)
        line(s,"#f5efc9",blade[3],blade[2])
    elif spade:
        line(s,INK,tip,tip+axis*3,5)
        line(s,"#899b9c",tip,tip+axis*3,3)
        line(s,"#e6e1ad",tip+axis*3-normal,tip+axis*3+normal)
    else:
        line(s,INK,tip-normal*2,tip+normal*2,5)
        line(s,"#677d8a",tip-normal*2,tip+normal*2,3)
        line(s,"#bdccbc",tip-normal*2,tip+normal)
    for grip in (p.hand,p.other):
        line(s,"#ffc27f",grip,grip+V(1,0),2)
    if .54<phase<.84 and active>.8:
        trace(s,tip+normal*1.5,(phase-.54)/.30,"forest" if axe else "sand",1)


def sling(s,t):
    aim = pulse(t,.02,.32,.68,.96)
    pull = pulse(t,.22,.53,.58,.62)
    p = Pose(0,-pull,look="side" if aim>.5 else "three")
    p.other = p.other.lerp(p.chest+V(8,-2),aim)
    p.hand = p.hand.lerp(p.other-V(2+8*pull,1-pull*3),aim)
    p.draw(s)
    if aim>.18:
        peak = p.other+V(0,-4)
        line(s,EDGE,peak,p.other,2)
        for side in (-1,1):
            tip = peak+V(2*side,-2)
            line(s,EDGE,peak,tip,2)
            line(s,"#edc175",tip,p.hand)
        dot(s,"#ffd597",p.hand)
        if .61<t<.77:
            q = peak+V(27,-23)*ease(t,.61,.77)
            line(s,"#f9e2a7",q,q+V(1,0),2)


def settle(s,t,*,faint=False):
    down = ease(t,0,.56) if faint else pulse(t,.01,.27,.73,.99)
    p = Pose(down,down if faint else -.3*down,sit=down>.77)
    p.blink = down>.73
    p.tilt = int(down>.64 and faint)
    p.other = p.other.lerp(O+V(4,-5),down)
    p.hand = p.hand.lerp(O+V(2,-4 if faint else -6),down)
    p.draw(s)


def inspect_tree(s,t,variant,item=143,swing=None):
    # Brace against the bark, reach for a branch, follow what falls, then
    # sweep the litter around the roots, staying on the same side of the trunk.
    touch = pulse(t,.105,.225,.69,.79)
    pull = pulse(t,.20,.29,.31,.39)
    knock = variant>=2 and swing is None
    if swing is not None:
        pull = (.5+.43*swing)*pulse(t,.12,.22,.317,.40)
    if knock:
        pull = pulse(t,.13,.19,.205,.244)+pulse(t,.245,.283,.288,.32)
    knee = pulse(t,.405,.57,.765,.93)
    reach = pulse(t,.48,.6,.72,.82)
    look = pulse(t,.73,.83,.855,.945)
    sweep = math.cos(math.pi*ease(t,.54,.73))*reach
    weight = (.52 if swing is not None else 1.1)*pull
    p = Pose(knee,1.8*touch+1.25*knee-weight,look="side" if touch>.5 else "three")
    p.tilt = int(.42<t<.87)
    p.face.y -= .52*weight
    p.sway = -.65*weight-knee
    p.other = p.other.lerp(O+V(10,-13+6*knee),touch)
    if knock:
        p.hand = p.hand.lerp(O+V(11-8*pull,-12-4*pull),pulse(t,.11,.185,.345,.465))
    else:
        p.hand = p.hand.lerp(O+V(10-1.55*pull,-17-1.3*(variant%2)+2.45*pull),pulse(t,.12,.214,.345,.47))
    p.hand = p.hand.lerp(O+V(6+sweep*2,-1.5-abs(sweep)),reach)
    p.hand = p.hand.lerp(p.chest+V(5,-1),look)
    p.draw(s)
    if item and .68<t<.89:
        from .keepsakes import icon
        stamp(s,pg.transform.scale(icon(item),(9,8)),p.hand-V(4,4))
    trace(s,O+V(8,-1),(t-.62)/.15,"forest",-1)


def harvest(s,t,crop,eat=True):
    knee = pulse(t,.12,.30,.50,.705)
    reach = pulse(t,.19,.32,.395,.57)
    taste = pulse(t,.52,.675,.767,.87) if eat else 0.
    tug = pulse(t,.32,.39,.405,.465)
    p = Pose(knee,2.45*knee-1.1*tug,look="side" if knee>.25 else "three")
    p.tilt = int(knee>.37)
    p.blink = .695<t<.752
    p.face.y -= taste*.65
    p.other = p.other.lerp(O+V(9,-3.8+tug),knee)
    p.hand = p.hand.lerp(O+V(11-2*tug,-6-1.5*tug),reach)
    p.hand = p.hand.lerp(p.chest+V(4,2),pulse(t,.4,.54,.60,.705))
    p.hand = p.hand.lerp(p.chest+V(4.8,-2.2+.45*math.sin(61*t)),taste)
    p.draw(s)
    if .37<t<.724:
        fruit = cel("..Y.",".YT.","yTo.","ot..") if crop else cel(".EEe.","rccrr","cRrRr","rRRrr",".rrr.")
        stamp(s,fruit,p.hand-V(1,3))
        dot(s,"#ffca89",p.hand)


def pickup_pose(g,job):
    """Reach for a particular pixel on the find, even across a slope."""
    t = job.elapsed/job.duration
    contact = timing.PICKUP_CONTACT
    large = job.product in (forage.WOODPILE,forage.DRIFT,forage.MARK,145)
    plant = job.product in forage.PLANTS
    down = pulse(t,.036,.34,.50,.79)
    reach = pulse(t,.145,contact-.055,.54,.76)
    lift = ease(t,contact,.69)
    stow = ease(t,.73,.91)
    hold = 1-ease(t,.9,.986)
    p = Pose(down,2.45*down-.45*lift*hold,look="side" if down>.28 else "three")
    p.tilt = int(down>.28 or .56<t<.76)
    p.sway = -down
    # The upright icon is centred seven pixels above its footprint.
    # Pinch low stems, brace firewood with both hands, raise keepsakes to look.
    delta = target_offset(g,job)
    point = V(abs(delta.x),delta.y-7)
    grip = V(0,2) if plant else V(-1.3,1.3) if large else V(-.65,.6)
    chest = V(4.7,-12 if job.product in forage.STORY else -9)
    centre = point.lerp(chest,lift).lerp(V(-2.7,-8),stow)
    if plant:
        centre.y -= 1.75*pulse(t,contact,.52,.54,.65)
    scale = (1-(.24 if large else .35)*lift)*(1-.87*stow)
    def at(offset):
        v = centre+offset*scale
        return O+V(v.x/WIDTH,v.y/HEIGHT)
    p.hand = p.hand.lerp(at(grip),min(1,reach+lift)*hold)
    p.other = p.other.lerp(O+V(4,-4),down)
    support = pulse(t,.22,.405,.69,.85) if large else pulse(t,.49,.67,.71,.84)
    p.other = p.other.lerp(at(V(1,1.7)),support)
    return p,centre,scale


def chop(s,when):
    work = pulse(when,.41,.68,timing.BREAK+.06,timing.BREAK+.42)
    step = pulse(when,timing.BREAK,timing.BREAK+.34,timing.LAND,timing.LAND+.42)
    last = min(when,timing.STROKES[-1]+.15)
    phase = ((last-timing.STROKES[0])/timing.AXE_CYCLE+.54)%1
    drop = track(phase,(0,.48),(.305,0),(.54,1),(.62,.985),(.8,.69),(1,.48))
    p = Pose(.24*work*drop,(2.05*drop-.75)*work-step,look="side" if work>.55 else "three")
    p.sway = -drop*work*2
    p.face.y -= step*.8
    hand = p.chest+V(5+drop*1.2,-2.8+drop*7.2)
    angle = math.radians(82-91*drop)
    shaft = V(math.cos(angle),-math.sin(angle))
    p.hand = p.hand.lerp(hand,work)
    p.other = p.other.lerp(hand+shaft*3.1,work)
    p.draw(s)
    if work>.12:
        tip = p.hand+shaft*(9.5*work)
        base = p.hand-shaft*3
        normal = V(-shaft.y,shaft.x)
        line(s,INK,base,tip,3)
        line(s,"#de9c51",base,tip)
        blade = [tip-shaft*2-normal*1.8,tip+shaft-normal*2,
                 tip+shaft*2+normal*3,tip-shaft*3+normal*2]
        pg.draw.polygon(s,INK,[xy(v) for v in blade])
        line(s,"#96b3c2",blade[3],blade[2],3)
        line(s,"#f9efce",blade[3],blade[2])
        for grip in (p.hand,p.other):
            line(s,"#ffc27f",grip,grip+V(1,0),2)


def tend(s,t,feed,dy):
    down = pulse(t,.10,.31,.69,.88)
    push = pulse(t,.25,.51,.575,.765)
    p = Pose(down,1.45*down+1.8*push,look="side" if down>.6 else "three")
    p.tilt = int(down>.52)
    end = O+V(11,-4+min(1,max(-3,dy*.2)))
    p.hand = p.hand.lerp(O+V(4,-5),down).lerp(end-V(2,0),push)
    p.other = p.other.lerp(O+V(7,-5),down).lerp(end,push)
    p.draw(s)
    if down>.26 and t<.695:
        tip = p.other+V(6+7*push,(-1 if dy<0 else 1)+push*(-3 if dy<0 else 9))
        line(s,EDGE,p.hand-V(2,0),tip,5 if feed else 3)
        line(s,"#b77740",p.hand-V(2,0),tip,3 if feed else 1)
        line(s,"#fed484",p.hand-V(2,1),tip-V(0,1))
        for hand in (p.hand,p.other):
            dot(s,"#ffd48b",hand)
        if not feed and t>.33:
            line(s,"#ff7133",tip,tip-V(0,4),3)
            line(s,GOLD,tip,tip-V(0,2))


def haul(s,t,delta,loaded=True):
    # Cast a line from the seated pose, then pull the load over the gunwale.
    cast = pulse(t,.08,.33,.49,.75)
    tug = pulse(t,.38,.57,.74,.93)
    p = Pose(.12,1.9*cast-1.2*tug,look="side",boat=True)
    p.hand += V(7*cast,-3*tug)
    p.other += V(5*tug,-4*tug)
    p.draw(s)
    if .12<t<.89:
        end = p.hand.lerp(O+V(min(51,abs(delta.x)/WIDTH),delta.y/HEIGHT),cast)
        line(s,EDGE,p.hand,end,2)
        line(s,"#d7c48c",p.hand,end)
        ripple(s,end,(t-.32)/.31)
        if loaded and .45<t<.85:
            stamp(s,cel("bbbbb","yoyoy","ooYoo","bbbbb"),end-V(2,3))


def lookout(s,t):
    lift = pulse(t,.03,.23,.8,.98)
    slope = math.sin(t*10)*.18
    axis = V(1,slope)
    p = Pose(0,.85*lift,look="side" if lift>.42 else "three")
    eye = p.face+V(6,2)
    base = p.hip.lerp(eye,lift)
    p.hand = p.hand.lerp(base+V(2,2),lift)
    p.other = p.other.lerp(base+axis*9+V(0,1),lift)
    p.draw(s)
    if lift>.06:
        tip = base+axis*(5+9*lift)
        line(s,INK,base,tip,5)
        line(s,'#b9844b',base,tip,3)
        line(s,'#ffe295',base+V(0,-1),tip+V(0,-1))
        line(s,INK,tip-V(0,2),tip+V(0,2),3)
        line(s,'#97dddc',tip-V(0,1),tip+V(0,1))
        if .36<t<.74:
            dot(s,'#f9facc',tip+V(1,-2))


def cultivate(s,t,water):
    bend = pulse(t,.10,.32,.69,.9)
    wave = math.sin(t*14)
    p = Pose(.93*bend,2.3*bend,look="side" if bend>.3 else "three")
    p.hand = p.hand.lerp(O+V(8+wave*2,-7 if water else -3),bend)
    p.other = p.other.lerp(O+V(6,-5),bend)
    p.draw(s)
    if water and .17<t<.8:
        stamp(s,cel(".b..","klk.","kEek","kddk",".kk."),p.hand-V(2,3))
    if .32<t<.69:
        for i in range(4):
            u = (t*6+i*.32)%1
            dot(s,"#8ad0eb" if water else "#fbd478",p.hand+V(2+u*3,u*(7 if water else 3)))


def cook(s,t,job,dy):
    reach = pulse(t,.1,.32,.74,.89)
    turn = math.sin(5*math.pi*t)
    p = Pose(.77*reach,1.47*reach,look="side" if reach>.3 else "three")
    p.hand = p.hand.lerp(O+V(7,-6+turn),reach)
    p.other = p.other.lerp(O+V(8,-7-turn),reach)
    p.draw(s)
    if reach<.1 or job.name=="warm":
        return
    tip = p.hand.lerp(O+V(17/WIDTH,-1 if dy>0 else -16/HEIGHT),reach)
    if job.name=="snuff":
        trace(s,tip,(t-.2)*1.65,"sand",1)
        return
    line(s,EDGE,p.hand,tip,3)
    line(s,"#dfaa65",p.hand,tip)
    color = "#c1e2e0" if t<.55 else "#f4a34d"
    if job.product==forage.GRILLED:
        line(s,EDGE,tip-V(3,0),tip+V(3,0),5)
        line(s,color,tip-V(3,0),tip+V(3,0),2+int(turn>0))
        dot(s,EDGE,tip+V(2,0))
        line(s,color,tip-V(4,0),tip-V(6,2),2)
    else:
        line(s,INK,tip-V(4,0),tip+V(4,0),5)
        line(s,color,tip-V(3,1),tip+V(3,1))
    for i in range(3):
        vapor = (t*4+i/3)%1
        dot(s,"#eadfc1",tip+V(i*2-2+turn,-4-vapor*5))


def stance(g,job,face):
    """Local foot placement for a timed gesture. Never change the navigation grid."""
    tree = by_tree(g,job)
    fire = by_fire(g,job)
    if not (tree or fire or job.name in ("chop","open","destroy","build","dig","eat","uproot","plant","pick","harvest","water","sow","repair")):
        return V(),None
    dx,dy = target_offset(g,job)
    elapsed,total = work_clock(g,job)
    t = elapsed/total
    side = -1 if face==56 else 1
    reach,y = 7.5,1.6
    start,stop = .15,.85
    if tree:
        reach = 7.7 if g.tile(*job.target).obj!=34 else 9.
        start,stop = .14,.91
    elif job.name=="chop":
        when = timing.chop_time(job)
        reach = 11.3 + 2.3*pulse(when,timing.BREAK,timing.BREAK+.37,timing.LAND,timing.LAND+.23)
        y = .5
        start,stop = .092,timing.LAND/timing.LOGS_READY
        t = when/timing.LOGS_READY
    elif job.name in ('eat','pick','harvest'):
        reach = 17 if g.tile(*job.target).obj==38 else 12
        start,stop = .145,.87
    elif fire:
        # Stay on the rim, including while lighting a previously cold hearth.
        reach,y = 17., 7. if dy<0 else -7.
        start,stop = .18,.82
    elif job.name=="open":
        reach,y = 14.,2.
        start,stop = .16,.88
    elif job.name=="destroy":
        reach = 9.
    raw = V(dx-side*reach,dy+y)
    move = pulse(t,0,start,stop,1)
    walk = None
    if raw.length()>6 and job.name!="dig" and .02<move<.98:
        if t>.5:
            walk = 50 if raw.x>0 else 52
        else:
            walk = 52 if raw.x>0 else 50
    return raw*move,walk


def by_tree(g,job):
    return job.name in ('search','pick') and g.tile(*job.target).obj in TREES


def by_fire(g,job):
    return (job.name in ("light","feed","warm","snuff")
            or job.name=="craft" and job.product in forage.COOKING or job.name=="build" and job.product==46
            or job.name=="destroy" and g.tile(*job.target).obj in FIREPITS)


def target_offset(g,job):
    if job.name in ("uproot","plant"):
        from . import ecology
        if job.target in g.roots or job.name=="plant" and g.plant and g.plant.kind in ecology.TREES:
            return V(g.world_position(*g.tree_root(*job.target)))-g.world_position()
        if g.tile(*job.target).obj==29 or job.name=="plant" and g.plant and g.plant.kind==29:
            return V(g.bush_root(*job.target))-g.world_position()
        return V(g.world_position(*g.find_root(job.target,-1)))-g.world_position()
    if job.name in ("gather","beacon"):
        offset = g.find_root(job.target,job.product)
    elif job.aim:
        offset = job.aim
    elif job.name=="chop" or g.tile(*job.target).obj in TRUNKS:
        offset = g.tree_root(*job.target)
    else:
        offset = job.target
    if job.name in ('eat','pick','harvest') and g.tile(*job.target).obj==29:
        return V(g.bush_root(*job.target))-g.world_position()
    if job.name in ('eat','pick','harvest') and g.tile(*job.target).offset is not None:
        from .model import project
        tile = g.tile(*job.target)
        meta = g.data["sprites"][tile.obj]
        ox,oy = tile.offset
        return V(project(*offset,tile.height))+V(ox-27+meta[3]/2,oy-29+meta[4]-5)-g.world_position()
    return V(g.world_position(*offset))-g.world_position()


def facing_left(g,job):
    if job.name=="search":
        return target_offset(g,job).x<0 if by_tree(g,job) or g.tile(*job.target).obj in (36,37) else bool(job.variant%2)
    if job.name in ("fish","fill") or job.name=="drink" and job.product!=180:
        return water_target(g,job).x<0
    return target_offset(g,job).x<0


def work_clock(g,job):
    """Join the timed stages of a build, unless work will pause for supplies."""
    if job.name=="build":
        tile = g.tile(*job.target)
        if tile.unfinished:
            costs = tile.remaining.items()
            remaining = tile.work
        else:
            costs = enumerate(g.data["sprites"][job.product][9])
            remaining = BUILD_WORK
        if all(not n or g.inventory.get(item,0)>=n for item,n in costs):
            # Work is stored in the old six units. Scale the animation to the
            # real time of this particular job, including pre-update saves.
            rate = job.duration/timing.STAGE_WORK
            return (BUILD_WORK-remaining)*rate+job.elapsed, BUILD_WORK*rate
    return job.elapsed, job.duration


def frame(g,job):
    """Return a foot-anchored cel. The endpoints use the regular idle pose."""
    elapsed,duration = work_clock(g,job)
    t = min(1.,elapsed/duration)
    if job.name not in ACTIONS or t<.012 or t>=.985:
        return None
    s = blank()
    if job.name=="chop":
        chop(s,timing.chop_time(job))
    elif job.name=="gather":
        pose,_,_ = pickup_pose(g,job)
        pose.draw(s)
    elif by_tree(g,job):
        from .ecology import stock,pick_order
        items = stock(g,job.target)
        if job.name=='pick':
            items = pick_order(items)
        from . import shake
        inspect_tree(s,timing.tree_progress(job),job.variant,items[0] if items else None,
                     shake.bend(job)*(1 if facing_left(g,job) else -1) if job.beats else None)
    elif job.name in ('eat','pick','harvest'):
        harvest(s,t,g.tile(*job.target).obj==38,job.name=='eat')
    elif job.name in ("warm","snuff") or job.name=="craft" and job.product in forage.COOKING:
        cook(s,t,job,target_offset(g,job).y)
    elif job.name in ("light","feed"):
        tend(s,t,job.name=="feed",target_offset(g,job).y)
    elif job.name in ("search","inspect") and g.tile(*job.target).obj in (36,37):
        i,u,n = timing.sweep(job,timing.sea_steps(g,job))
        haul(s,u,target_offset(g,job)*(.72+.28*(i+1)/n),i==n-1)
    elif job.name in ("search","inspect","seawater"):
        kind = foley.surface(g,job.target)
        if kind=='water' and not g.boating and job.name!='seawater' and not (1<=g.tile(*job.target).obj<=24):
            kind = "grass"
        i,u,_ = timing.sweep(job,timing.sea_steps(g,job))
        search(s,u,kind,(job.variant+2*i)%4,g.boating)
    elif job.name=="fish":
        water = water_target(g,job)
        water.x = abs(water.x)/WIDTH
        water.y /= HEIGHT
        if job.duel:
            from . import fishing as angling
            u = angling.pose_time(job)
            stress = job.duel['strain']*pulse(u,.25,.32,.56,.65)
            mode = angling.state(job)
            u2 = pulse(u,.26,.29,.55,.65)
            water *= 1.-.58*job.duel["progress"]*u2
            surge = math.sin(job.elapsed*24) if mode=="run" else .53*math.sin(job.elapsed*18) if mode=="warn" else 0.
            if angling.fishtrack.active(job):
                x = angling.fishtrack.target(job)
                surge = (x-.5)*u2*1.7
            stress = min(1.,stress+.17*u2*job.duel.get("grip",0))
            fishing(s,u,water,g.boating,job.grade,stress,surge,bool(job.grade))
        else:
            fishing(s,t,water,g.boating,job.grade)
    elif job.name=="craft":
        workbench(s,t,job)
    elif job.name in ("open","beacon"):
        salvage(s,t,job.name=="beacon")
    elif job.name=="watch":
        lookout(s,t)
    elif job.name in ("sow","water"):
        cultivate(s,t,job.name=='water')
    elif job.name in ("build","dig","destroy","uproot","plant","repair"):
        tool(s,t,job,elapsed)
    elif job.name=="hunt":
        sling(s,t)
    elif job.name in ('rest','sleep'):
        settle(s,t)
    elif job.name in ("board","land"):
        preparatory = pulse(t,0,.42,.66,1)
        p = Pose(.25*preparatory,preparatory,boat=g.boating)
        p.other += V(3,-2)*preparatory
        p.draw(s)
    else:
        provisions(s,timing.catch_progress(job) if job.name=="catch" else t,job,g.boating)
    return oriented(s,facing_left(g,job))
