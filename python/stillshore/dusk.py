"""Local illumination, luminous plants and seasonal motion on the island only."""
from functools import lru_cache
from math import sin, cos
import pygame as pg

from . import seasons, habitats
from .model import variation
from .relief import blend


VIEW = pg.Rect(0,64,960,594)
SCALE = 3
WARM = (255,155,52)
MOON = (93,246,234)
FLY = (221,249,98)


def clock_icon(s,x,y,night,color):
    if night:
        pg.draw.circle(s,"#ffe8ac",(x,y),11)
        pg.draw.circle(s,s.get_at((x+13,y)),(x+5,y-4),9)
        pg.draw.line(s,"#ffdc83",(x+6,y-1),(x+10,y-1))
        pg.draw.line(s,"#ffdc83",(x+8,y-3),(x+8,y+1))
    else:
        for i in range(8):
            v = pg.Vector2(1,0).rotate(i*45)
            pg.draw.line(s,color,(x+9*v.x,y+9*v.y),(x+13*v.x,y+13*v.y),2)
        pg.draw.circle(s,"#ffd16b",(x,y),7)


LIGHTS = {
    # Ground radius, colour returned to the daylight pixels, scattered radiance.
    "fire": (110,(211,111,25),(88,31,3)),
    "lamp": (135,(230,155,44),(94,53,6)),
    "door": (53,(163,92,16),(77,27,1)),
    "bloom": (34,(18,112,124),(1,53,58)),
    'traveller': (37,(66,73,80),(3,7,9)),
    'torch': (95,(207,113,44),(68,24,3)),
    "carried": (119,(111,173,139),(4,27,22)),
}


@lru_cache(180)
def spread(rx,ry,rgb):
    s = pg.Surface((rx*2+1,ry*2+1))
    for k in range(48,0,-1):
        a = k/48
        x,y = round(rx*a),round(ry*a)
        color = tuple(round(c*(1-a*a)**3) for c in rgb)
        pg.draw.ellipse(s,color,(rx-x,ry-y,x*2+1,y*2+1))
    return s


@lru_cache(128)
def glow(color,level):
    r = 8 if color==FLY else 13
    return spread(r,r,tuple(round(c*level/23) for c in color))


def shine(screen,x,y,color,energy,radius=1):
    level = round(10*min(1,energy))
    if level<=0:
        return
    halo = glow(color,level)
    screen.blit(halo,halo.get_rect(center=(x,y)),special_flags=pg.BLEND_RGB_ADD)
    bright = blend((0,0,0),color,level/10)
    wick = pg.Rect(x-radius+1,y-radius+1,2*radius-1,2*radius-1)
    screen.fill(bright,wick,special_flags=pg.BLEND_RGB_ADD)


def window(image,obj,night):
    """Add a lamp under the tent flap or behind the treehouse window."""
    if not night:
        return image
    s = image.copy()
    if obj==39:
        # A dim pool at the opening, leaving the palm leaves unlit.
        pg.draw.polygon(s,"#603e35",[(2,14),(6,9),(9,18)])
        pg.draw.polygon(s,"#dc7e38",[(3,14),(6,11),(7,16)])
        pg.draw.line(s,"#ffdb7b",(5,13),(6,15),2)
    else:
        pg.draw.rect(s,"#543338",(22,17,6,6))
        pg.draw.rect(s,"#ffab48",(23,18,4,4))
        pg.draw.line(s,"#fff0a0",(23,18),(26,18))
        pg.draw.line(s,"#873c2d",(25,18),(25,21))
    return s


class Light:
    """Two reusable low-resolution maps, independent of the terrain cache."""
    def __init__(self):
        self.shade = pg.Surface((VIEW.w//SCALE,VIEW.h//SCALE))
        self.scatter = pg.Surface(self.shade.get_size())
        self.layer = pg.Surface(VIEW.size)

    def begin(self,app):
        self.zoom,self.time = app.zoom,app.elapsed
        g = app.game
        self.gold,self.night = seasons.light(g.season,g.minute)
        self.insects = seasons.insects(g)
        self.wind = g.weather
        self.season = g.season
        self.sparks = []
        self.after = []
        self.centres = []
        self.pool = []
        self.lantern = self.torch = None
        self.dim = self.night>.001 or self.gold>.001 or bool(self.wind)
        if not self.dim:
            return
        sky = blend((255,255,255),(255,190,156),self.gold)
        sky = blend(sky,(34,55,109) if self.season!=seasons.WINTER else (33,49,87),self.night)
        self.base = tuple(round(v*(1-.061*self.wind)) for v in sky)
        self.air = blend(blend((0,0,0),(25,7,8),self.gold),(3,5,17),self.night)
        self.shade.fill(self.base)
        self.scatter.fill(self.air)

    def source(self,kind,pos,level=1.):
        if self.night<.005:
            return
        x,y = map(round,pos)
        size,lit,haze = LIGHTS[kind]
        if not VIEW.inflate(size*4,size*4).collidepoint(x,y):
            return
        self.centres.append((kind,x,y))
        u,v = round(x/SCALE),round((y-VIEW.y)/SCALE)
        rx = max(1,round(size*self.zoom*level/SCALE))
        ry = max(1,round(rx*(.72 if kind in ("carried","traveller","bloom") else .60)))
        for dst,color in ((self.shade,lit),(self.scatter,haze)):
            spot = spread(rx,ry,color)
            dst.blit(spot,(u-rx,v-ry),special_flags=pg.BLEND_RGB_ADD)

    def emitter(self,kind,pos,level=1.):
        z = self.zoom
        x,y = pos
        self.source(kind,pos,level)
        if kind=="fire":
            self.sparks.append((x,y-6*z,WARM,.72))
        elif kind in ("door","lamp"):
            self.sparks.append((x,y,WARM,.68))
        elif kind=="bloom":
            self.sparks.append((x,y,MOON,.94+.06*sin(self.time*4)))

    def habitat(self,g,x,y,screen_pos):
        """Particles belong to a known cell. Do not spawn on UI or hidden land."""
        t = g.tile(x,y)
        if not t.seen or t.cache>=0 or t.art not in (0,4) or t.obj not in (-1,25,26,27,28,29,34):
            return
        n = variation(g.seed,x,y)
        if self.insects and (t.art==4 and n%9==0 or
                n%35==1 and habitats.zone(g.seed,x,y,t) in (habitats.FOREST,habitats.GROVE,habitats.MEADOW)):
            cx,cy = screen_pos
            for j in range(2+n%2):
                k = n*.73 + j*2.37
                pulse = (.5+.5*sin(self.time*(1.78+.15*j)+k))**2
                power = self.insects*(.18+pulse*.79)
                if power<.17:
                    continue
                # Two sinusoids and a slow drift, no abrupt reset at a period.
                dx = 14*sin(k+self.time*(.41+j*.11))+6*cos(k*4+self.time*.93)
                dy = 8*sin(self.time*(.65+j*.12)+k*3.3)+2.7*cos(k*3+self.time*1.48)-11
                self.after.append((cx+dx*self.zoom,cy+dy*self.zoom,FLY,power))
        if t.obj not in (25,26,27,28) or self.season not in (seasons.SPRING,seasons.AUTUMN):
            return
        if n%4:
            return
        cycle = (self.time*(.18+.025*self.wind)+n*.0057)%1
        if cycle>.82:
            return
        u = cycle/.82
        px,py = screen_pos
        dx = 6*sin(n+u*10)-u*(6+5*self.wind)
        color = (255,196,201) if self.season==seasons.SPRING else (255,155,49)
        self.pool.append((round(px+dx*self.zoom),round(py+(-30+30*u)*self.zoom),color,n))

    def ripple(self,n,x,y):
        if self.night and not self.wind and n%3==1:
            self.after.append((x,y,None,n))

    def traveller(self,feet,carrying,moving,face,torch=False):
        if self.night<.005:
            return
        x,y = feet
        z = self.zoom
        if carrying:
            # The light is tied to the actual animated boots, including turns.
            side = -1 if face in (52,55,57) else 1
            x += z*side*(4.3+(.75*sin(self.time*10) if moving else 0))
            y -= z*(7+(.8*cos(self.time*10) if moving else 0))
            self.lantern = round(x),round(y)
            self.source("carried",self.lantern)
        elif torch:
            x += (-6 if face in (52,55,57) else 6)*z
            y -= z*(14+sin(self.time*9)*.5)
            self.torch = round(x),round(y)
            self.source("torch",self.torch,(1-.15*self.wind)+.029*sin(self.time*13))
        else:
            self.source("traveller",(x,y-z*7))

    def finish(self,app):
        screen = app.screen
        z,clock = self.zoom,self.time
        for x,y,c,n in self.pool:
            pg.draw.line(screen,c,(x,y),(x+round(z),y+round(z*sin(clock*6+n))),round(z))
        if self.dim:
            # Mix local lights by a smooth global exposure so twilight never
            # jumps when a torch first begins lighting up the surroundings.
            for field,base,mode in ((self.shade,self.base,pg.BLEND_RGB_MULT),
                                    (self.scatter,self.air,pg.BLEND_RGB_ADD)):
                if self.night<1:
                    field.fill((round(255*self.night),)*3,special_flags=pg.BLEND_RGB_MULT)
                    field.fill(tuple(round((1-self.night)*v) for v in base),special_flags=pg.BLEND_RGB_ADD)
                pg.transform.smoothscale(field,VIEW.size,self.layer)
                screen.blit(self.layer,VIEW.topleft,special_flags=mode)
        for x,y,c,level in self.sparks:
            shine(screen,round(x),round(y),c,level*self.night,max(1,round(z)))
        if self.torch:
            x,y = self.torch
            r = round(2*z)
            pg.draw.line(screen,"#ab6734",(x,y),(x,y+r*3),max(1,r//2))
            pg.draw.circle(screen,"#fa6224",(x,y),r)
            pg.draw.circle(screen,"#ffec78",(x,y-1),max(1,r-1))
            pg.draw.line(screen,"#ffa13c",(x,y-1),(x+round(sin(clock*16)*r),y-2*r),2)
            shine(screen,x,y,WARM,self.night)
        if self.lantern and self.night>.24:
            x,y = self.lantern
            r = max(2,round(z*1.65))
            pg.draw.line(screen,"#e5c579",(x,y-2*r),(x,y))
            pg.draw.circle(screen,"#1c424b",(x,y),r+1)
            pg.draw.circle(screen,"#94f2de",(x,y),r)
            pg.draw.line(screen,"#dba450",(x-r,y+r),(x+r,y+r))
            shine(screen,x,y,MOON,self.night)
        for x,y,c,level in self.after:
            if c:
                shine(screen,round(x),round(y),c,level,2 if z>1.6 and level>.79 else 1)
            else:
                # Moonlight breaks across water, anchored to each wave.
                t = clock*2+level*.13
                w = round(z*(3.5+sin(t)))
                i,j = round(x+z*3*sin(t*.63)),round(y)
                a = (.5+.5*cos(t))*self.night
                if a>.12:
                    pg.draw.line(screen,blend((26,72,121),(142,209,236),a),(i-w,j),(i+w,j))
                    if a>.78:
                        pg.draw.line(screen,"#98cbdf",(i-1,j+3),(i+2,j+3))
        if self.wind:
            self.weather(screen)

    def weather(self,screen):
        snow = self.season==seasons.WINTER
        clock = self.time
        for i in range((110 if snow else 90)*self.wind):
            speed = .5+(i%9)*.092
            if snow:
                x = ((i*2654435761 & 0xffffffff)%960-clock*(18+22*self.wind)*speed+15*sin(clock*.85+i))%960
                y = 64+(((i*1267611) ^ (i*13717>>3))%594+clock*42*speed)%594
                c = ("#a1baca","#e2f4fb","#c6dce9")[i%3]
                pg.draw.circle(screen,c,(round(x),round(y)),1 if i%8 else 2)
            else:
                x = ((i*2654435761 & 0xffffffff)%960-clock*(80+25*self.wind)*speed)%960
                y = 64+(((i*1267611) ^ (i*13717>>3))%594+clock*390*speed)%594
                length = round(speed*10)
                pg.draw.line(screen,blend((116,152,165),(65,98,143),self.night),
                             (x,y),(x-length*.29,y+length))
