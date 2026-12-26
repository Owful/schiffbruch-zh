"""Original pixel cels for the castaway. All anchors are in native island pixels.

Boot soles meet y=0. The scarf sits on the collar, so looking down never
drags the shoulders forward. Draw the rear sleeve before the pack and the
near sleeve last, allowing the hands to cross in front of the coat.
"""
from functools import lru_cache
import math
import pygame as pg

V = pg.Vector2
O = V(65,62)
# Cels are authored at a higher resolution than the island. Keep the boots
# fixed and use the same projection for props, wrists, fishing line and swim.
WIDTH, HEIGHT = .62, .74


def project_cel(pic,zoom,feet):
    w,h = pic.get_size()
    size = round(w*WIDTH*zoom),round(h*HEIGHT*zoom)
    image = pg.transform.scale(pic,size)
    pos = round(feet[0]-size[0]/2),round(feet[1]-O.y*size[1]/h)
    return image,pos


def on_island(delta):
    return V(delta.x*WIDTH,delta.y*HEIGHT)


INK = "#292637"
EDGE = "#412b34"
GOLD = "#ffce63"
PALETTE = dict(
    k=INK, b=EDGE, h="#553333", H="#864535", a="#b56b3d",
    o="#d98b36", y="#f5b943", Y="#ffdb75", L="#ffefa4",
    x="#bd6449", s="#ee9764", S="#ffbf81", F="#ffdb9b",
    r="#8b3040", R="#dc4540", c="#ff7350", w="#fff2ca",
    l="#d6ba8c", u="#a17d67", p="#593f44", v="#975638",
    t="#c88047", T="#ecae60", n="#223447", d="#28515b",
    e="#39807d", E="#63b9a0", i="#425978", I="#66839a",
)


@lru_cache(None)
def cel(*rows):
    image = pg.Surface((max(map(len,rows)),len(rows)),pg.SRCALPHA)
    for y,row in enumerate(rows):
        for x,ch in enumerate(row):
            if ch!=".":
                image.set_at((x,y),PALETTE[ch])
    return image


# The high crown, folded brim and deep blue hatband read at 1x zoom.
CROWN = (
    ".....bbbbbb.....",
    "....bYLLLYyb....",
    "...bYLYYYyyob...",
    "...byyyyyoook...",
    "..bknddddnkkob..",
    ".bYYyoookkoyYYb.",
    "bYyyYYYYYYYYyyob",
    ".booooyyyoooobb.",
)
FACE = (
    "..khHhhbxsSSSk..",
    "..khhhxSkSFSkb..",
    "...kbhxskSSSkb..",
    "...khhxSSSFFsb..",
    "....kbbsSSSSb...",
    ".....kbxssxb....",
)
FRONT = (
    "..khHhxsssxhhk..",
    "..khhsSSSSSshk..",
    "..kxSskSSkSsxb..",
    "..kbhxSFFFSxbk..",
    "...kbxsSSSsbk...",
    ".....bxssxb.....",
)
BACK = (
    "..khHHhhbhhhbk..",
    "..kHhbhhHhhhbk..",
    "...khhhbhhhbk...",
    "...kkbhhhbhbk...",
    "....kbbbhbbk....",
    ".....kkxxkk.....",
)
PROFILE = (
    "..khhhHHhxsSSb..",
    "..khhhhxbSSkSb..",
    "...khhhsxSSkSb..",
    "...kkbhxxSSFFb..",
    "....kkbhxSSSSb..",
    "......kbxxssb...",
)
AWAY = (
    "..khHHhhhhhbhk..",
    "..khhhhbHhhxsk..",
    "..kkbhhhhbhxsb..",
    "...khhhbhhhsb...",
    "....kbbbhbbk....",
    ".....kkxxkk.....",
)
# Shirt, storm vest, scarf and leather belt. Anchor at the belt's centre.
COAT = (
    "..krrrrrrk.",
    ".krRcccRRrk",
    ".kRrrRRRrrk",
    "klnEdrlwdek",
    "kwndellwdek",
    "klnedlwwdnk",
    ".knndlldnk.",
    ".kvpbbTtbk.",
    ".kbnndddnk.",
    "..kkkkkkk..",
)
JACKET = (
    "..krrrrrk..",
    ".krRcccRRk.",
    ".krRRRRrrk.",
    "kledrlrdElk",
    "kwedlwwdEwk",
    "kledlwwdelk",
    ".kndllldnk.",
    ".kpbTTTbbk.",
    ".knndddnnk.",
    "..kkkkkkk..",
)
BACK_COAT = (
    "..krrrrrk..",
    ".krRcccRRk.",
    ".krRRRRrrk.",
    "klnddEddnlk",
    "kweEdnddewk",
    "kldedddeelk",
    ".knddeddnk.",
    ".kpppppppk.",
    ".knndddnnk.",
    "..kkkkkkk..",
)
PACK = (
    ".kkkkkk.",
    "kTttttvk",
    "ktTtttvk",
    "kvvpvvpk",
    "ktvTyvvk",
    "ktvpbvvk",
    "kvtttvpk",
    "kpvvvppk",
    ".kkkkkk.",
)
KNEEL = (
    "......kkk....",
    "...kkkiIIk...",
    ".kkiiIiiikk..",
    "kkniinnnnik..",
    "kpninnkknik..",
    "kppnnkkkbbkk.",
    "kkkkk..kvtvbk",
    ".......kkkkkk",
)
SIT = (
    "......kkkk....",
    ".....kiIiik...",
    ".kkkkinnnik...",
    "kiIiinnkkikk..",
    "knnnnkk.vvtk..",
    ".kkkk...kbpbk.",
    ".........kkkk.",
)


def xy(p):
    return round(p[0]),round(p[1])


def stamp(surface, image, pos):
    surface.blit(image,xy(pos))


def line(s,color,p,q,w=1):
    pg.draw.line(s,color,xy(p),xy(q),w)


def dot(s,color,p):
    s.set_at(xy(p),color)


def ease(t,start,end):
    u = min(1.,max(0.,(t-start)/(end-start)))
    return u*u*(3-2*u)


def pulse(t,a,b,c,d):
    return ease(t,a,b)*(1-ease(t,c,d))


def track(t,*keys):
    for (a,u),(b,v) in zip(keys,keys[1:]):
        if t<=b:
            return u+(v-u)*ease(t,a,b)
    return keys[-1][1]


@lru_cache(None)
def head(view,blink,down):
    face = {"side":PROFILE,"front":FRONT,"back":BACK,"away":AWAY}.get(view,FACE)
    s = pg.Surface((16,15),pg.SRCALPHA)
    stamp(s,cel(*face),V(0,8))
    if blink and view not in ("back","away"):
        for x in {"front":(6,9),"side":(11,)}.get(view,(8,12)):
            line(s,"#ffc389",(x,9),(x,10))
            dot(s,EDGE,(x,10))
    stamp(s,cel(*CROWN),V(0,down))
    if view in ("back","away"):
        line(s,"#f6b240",(3,6),(12,6))
        line(s,"#905738",(5,7),(10,7))
    # Little sea-glass bead sewn onto the band.
    dot(s,"#b9f5cb",(4,4+down))
    dot(s,"#439f93",(5,4+down))
    return s


def limb(s,a,b,c,colors):
    # Continuous garment outline, a shadow edge, and one lit seam.
    for width,color in zip((5,3),colors):
        pg.draw.lines(s,color,False,[xy(a),xy(b),xy(c)],width)
        for p in (a,b,c):
            pg.draw.circle(s,color,xy(p),(width+1)//2-1)
    line(s,colors[2],a+V(-1,0),b+V(-1,0))


def sleeve(s,shoulder,hand,elbow,front):
    if elbow is None:
        # Fold the elbow toward the ribs when holding a tool near the chin.
        d = hand-shoulder
        elbow = shoulder+d*.49+V(-min(1.25,abs(d.y)*.25),min(3,max(0,2.8-.36*d.y)))
    cuff = elbow.lerp(hand,.33)
    limb(s,shoulder,elbow,cuff,(INK,"#f2d599" if front else "#b38460",
                                 "#fff5d2" if front else "#d3ac7e"))
    line(s,EDGE,cuff,hand,4)
    line(s,"#db8554",cuff,hand,2)
    line(s,"#ffca87",hand,hand+V(0,-1),2)
    if front:
        line(s,"#fff3cb",elbow,cuff,2)


def boot(s,p,near,straight):
    art = ("kvtbk","kppbk","kkkkk") if straight else ("kvtbk.","kpvtbk","kkkkkk")
    if not near:
        art = tuple(row.replace("t","v").replace("v","p") for row in art)
    stamp(s,cel(*art),p-V(2,2))


def shadow(s,w=14,offset=0):
    p = xy(O+V(offset-w//2,-2))
    pg.draw.ellipse(s,(25,38,47,68),(*p,w,5))
    pg.draw.ellipse(s,(24,32,37,70),(p[0]+2,p[1]+1,w-4,3))


class Pose:
    """Layout of a single hand-posed cel. Positive x faces the work."""
    def __init__(self,down=0.,lean=0.,*,view="three",look=None,bob=0.,boat=False,
                 phase=None,quiet=False,sit=False,climb=False):
        self.down,self.lean,self.view = down,lean,view
        self.look = look or view
        self.boat,self.sit,self.climb = boat,sit,climb
        self.phase = phase
        self.step = 0. if phase is None else math.sin(phase)
        self.blink = False
        self.tilt = int(down>.54)
        self.sway = 0
        self.back = view in ("back","away")
        self.straight = view in ("front","back")
        self.hip = O+V(0,-8+down*4)
        if boat:
            self.hip = O+V(-1,-3)
        elif quiet and phase is not None:
            self.hip.y += 1
        self.chest = self.hip+V(lean,-5+bob)
        self.face = self.chest+V(.4*lean,-14+.55*self.tilt)
        w = 3.2 if self.straight else 2.5-1.15*down
        self.near = self.chest+V(-w,0)
        self.far = self.chest+V(w,0)
        self.hand = self.near+V(-1,6)
        self.other = self.far+V(1.4,5)
        self.elbow = self.far_elbow = None
        self.quiet = quiet

    def legs(self,s):
        if self.boat:
            for j in (0,1):
                limb(s,self.hip,self.hip+V(4-j,1+j),self.hip+V(5-j,2+j),
                     (INK,"#304663","#496581"))
            return
        if self.sit:
            stamp(s,cel(*SIT),O+V(-5,-6))
            return
        if self.down>.77:
            stamp(s,cel(*KNEEL),O+V(-6,-7))
            return
        for side in (1,-1):
            stride = side*self.step
            lift = 0 if self.phase is None else max(0,side*math.cos(self.phase))
            stance = 2.1 if self.straight or self.phase is None else .4
            foot = O+V(side*(stance+self.down*1.8),0)
            if self.straight:
                foot.y += stride*(1.3 if self.view=="front" else -1.3)
            else:
                foot.x += stride*(2.5 if self.quiet else 3.8)
                foot.y += (-.9 if self.view=="away" else .55)*stride
            foot.y -= (1.5 if self.quiet else 2.3)*lift
            if self.climb:
                foot.y -= 2+2.2*stride
            root = self.hip+V(side*(1.8 if self.straight else 1.1),0)
            knee = root.lerp(foot,.51)+V((0 if self.straight else 1.4*lift)+side*self.down*1.3,-.6*lift)
            limb(s,root,knee,foot-V(0,1),(INK,"#455b77" if side==-1 else "#304461",
                                             "#67869a" if side==-1 else "#435972"))
            boot(s,V(foot.x,min(O.y,foot.y)),side==-1,self.straight)

    def draw(self,s):
        if not self.boat and not self.climb:
            shadow(s,15+round(2*self.down))
        self.legs(s)
        c = self.chest
        if not self.straight:
            stamp(s,cel(*PACK),c+V(-7,-1))
        sleeve(s,self.far,self.other,self.far_elbow or self.far+V(2.4,2.5),False)
        if self.back:
            sleeve(s,self.near,self.hand,self.elbow,True)
        # The loose end of the scarf trails the moving shoulder.
        if not self.straight:
            tip = c+V(-8,-1+self.sway)
            line(s,"#842d39",c+V(-2,-1),tip,3)
            line(s,"#fa5b38",c+V(-3,-2),tip-V(0,1),2)
        coat = BACK_COAT if self.back else JACKET if self.straight else COAT
        stamp(s,cel(*coat),c-V(5,3))
        line(s,"#902e39",c+V(-3,0),c+V(3,0),2)
        line(s,"#e84736",c+V(-3,-1),c+V(3,-1))
        line(s,"#ff8250",c+V(-1,-1),c+V(1,-1))
        if not self.back:
            line(s,"#c93838",c+V(0,1),c+V(1,2),2)
        if self.back:
            stamp(s,cel(*PACK),c+V(-4 if self.straight else -6,-1))
        if not self.back:
            sleeve(s,self.near,self.hand,self.elbow,True)
        if self.straight or self.back:
            dot(s,"#ffdb9b",self.other)
        if self.back:
            dot(s,"#ffdb9b",self.hand)
        stamp(s,head(self.look,self.blink,self.tilt),self.face-V(8,1))


def blank():
    return pg.Surface((131,119),pg.SRCALPHA)


def oriented(pic,left):
    return pg.transform.flip(pic,True,False) if left else pic

def heading(dx,dy):
    if not dx:
        return 53 if dy>0 else 51
    if dy<0:
        return 54 if dx<0 else 55
    if dy>0:
        return 56 if dx<0 else 57
    return 50 if dx<0 else 52


def travel(direction,clock,*,moving=False,quiet=False,boat=False,climb=False):
    vertical = direction in (51,53)
    view = {51:"back",53:"front",50:"side",52:"side",54:"away",55:"away"}.get(direction,"three")
    # A step covers about 11 island pixels. At a walk the foot that is
    # bearing weight travels back relative to the body, the other swings.
    phase = clock*math.tau*(1.17 if quiet else 1.87)
    bob = (math.cos(phase*2)-1)*.46 if moving else .56*math.sin(clock*2.35)
    pose = Pose(view=view,bob=bob,lean=0 if vertical else .8 if moving else 0.,
                phase=phase if moving else None,quiet=quiet,boat=boat,climb=climb)
    s = blank()
    pose.blink = clock%3.85>.3 and clock%3.85<.44
    pose.sway = math.sin(clock*5)*.58
    if climb:
        pose.hand = pose.near+V(-1,-2+3.2*pose.step)
        pose.other = pose.far+V(1,-2-3.2*pose.step)
    elif boat:
        stroke = clock*math.tau*1.1
        drive = math.sin(stroke) if moving else .14*math.sin(clock*2)
        lift = max(0,math.cos(stroke)) if moving else .2
        pose.hand = pose.chest+V(3-drive*1.5,3-lift)
        pose.other = pose.chest+V(5,1-lift)
        pose.draw(s)
        if vertical:
            blade = O+V(11-lift,3+drive*(5 if direction==53 else -5)-lift*4)
        else:
            tilt = -1 if direction in (54,55) else 0 if direction in (50,52) else 1
            blade = O+V(7+drive*6,6+tilt*drive*2-lift*6)
        shaft = pose.hand-(blade-pose.hand)*.43
        line(s,EDGE,shaft,blade,2)
        line(s,"#e8a352",shaft,blade)
        line(s,"#86452e",blade,blade.lerp(pose.hand,.27),3)
        dot(s,"#f9bc64",pose.hand)
        if moving and lift<.4:
            line(s,"#a9e6e9",blade-V(2,0),blade+V(3,0))
    elif moving:
        step = pose.step
        pose.sway = -1.5+math.sin(phase*2)
        if vertical:
            pose.hand.y -= 1.2*step
            pose.other.y += 1.2*step
        else:
            stride = step*(2.8 if quiet else 4.1)
            pose.hand += V(stride+1,-abs(step)*1.45)
            pose.other += V(-stride-1,-abs(step))
    if not boat:
        pose.draw(s)
    return oriented(s,direction in (50,54,56))


def swimming(clock,left,depth=None,reach=0.,scoop=None):
    s = blank()
    u = (clock-5)/3
    rise = ease(u,.59,.99) if depth is None else 1-depth
    stroke = math.sin((clock-5)*math.tau*1.3)
    pose = Pose(view="three",bob=.5*stroke,lean=1-rise,phase=clock*9)
    submerge = round((1-rise)*15)
    pose.hand += V(5*stroke,-5+2*stroke)*(1-rise)+V(6,6)*reach
    pose.other += V(9,5)*reach
    pose.other += V(-4*stroke,-5-2*stroke)*(1-rise)
    lift = 0.
    if scoop:
        # Stay level with the fish. Cup both palms at the surface, then lift
        # the catch before the ordinary swimming stroke resumes.
        from . import fishing, handfish, fishtrack
        start,span,tail = fishing.phases(scoop)
        finish = (scoop.elapsed-start-span)/tail
        ready = pulse(scoop.elapsed,0,start,scoop.duration-.26,scoop.duration)
        close = ease(finish,0,.23)
        lift = pulse(finish,.1,.49,.64,.94) if scoop.grade else 0.
        spread = (1-close)*(3.6-2*scoop.duel["grip"])
        centre = O+V(9-2*lift,-submerge-.8-5.5*lift)
        if fishtrack.active(scoop):
            centre.x += 10*(scoop.duel["cursor"]-.5)*(1-close)
            centre.y += .42*math.sin(4*scoop.elapsed)*(1-close)
        elif handfish.active(scoop):
            centre.x += 11*(scoop.duel["palm"]-.5)*(1-close)
            centre.y += .42*math.sin(4*scoop.elapsed)*(1-close)
        pose.hand = pose.hand.lerp(centre+V(-spread-1,0),ready)
        pose.other = pose.other.lerp(centre+V(spread+2,-1),ready)
        pose.tilt = 1
    pose.draw(s)
    result = blank()
    stamp(result,s,(0,submerge))
    if rise<.99:
        result.fill((0,0,0,0),(0,round(O.y+1),*result.get_size()))
        for n in (-1,1):
            x = n*(5+round(stroke*n*2))
            line(result,"#c4f6ee",O+V(x-3,0),O+V(x+3,0))
            line(result,"#69bfd2",O+V(x-1,1),O+V(x+4,1))
    if lift:
        fish = centre+V(0,submerge-1)
        wiggle = math.sin(32*scoop.elapsed)
        tail = fish+V(5,wiggle)
        line(result,"#e69551",tail-V(1,0),tail+V(1,-2),2)
        line(result,"#205352",fish-V(3,0),fish+V(3,0),4)
        line(result,"#97ecd2",fish-V(3,.5),fish+V(2,.5),2)
        dot(result,INK,fish-V(2,1))
        line(result,"#ffc97e",fish+V(-2,2),fish+V(1,2),2)
        for i in (-1,1):
            dot(result,"#b6f4ed",fish+V(i*3,2+4*((scoop.elapsed*4+i*.29)%1)))
    return oriented(result,left)
