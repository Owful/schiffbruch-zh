"""Foot-anchored island sprites and the small sea vignette on the last page."""
from functools import lru_cache
import math

import pygame as pg

from . import timing
from .actor import ease, pulse


INK = "#322237"
BRASS = "#d88a43"
GILT = "#ffda81"
TAGS = ("#f29a59","#8edef1","#ffd99b","#92cea1")
# Silhouettes read both in the book and at the smaller size inside a box.
ICONS = (
    ("     ####     ",
     "    #yggb#    ",
     "     #bb#     ",
     "    #ygbb#    ",
     "   #yggbbr#   ",
     "  #ygggbrbr#  ",
     " #yyygggggbb# ",
     "#ggrrrrrrrrbb#",
     "#yyyyggggbbbr#",
     "  ##########  "),
    ("   ######   ",
     "   #mwwc#   ",
     "  #wcttmm#  ",
     " #wcctttsm# ",
     " #wcttttsm# ",
     " #wtttctsm# ",
     " #cttcctsm# ",
     " #mttttssm# ",
     "  #mccssm#  ",
     "  #wwcccm#  ",
     "   ######   "),
    ("    #####     ",
     "   #yggrb#    ",
     "  #yrrrbb#    ",
     "   #wwyp#     ",
     "  #ypwwpp#    ",
     "  #wwyppp#    ",
     "  #yypwwp#    ",
     "  #wwyppy#ppp#",
     "   #ppyp##  p#",
     "  #yygggb#  y#",
     "   ######   p "),
    ("    ####    ",
     "  ##yggg##  ",
     " #yywwmggb# ",
     "#yywwccmygb#",
     "#gwccmsssgb#",
     "#gcmmswwsgb#",
     "#gmmswwssbr#",
     " #bssmssbb# ",
     "  ##bbrr##  ",
     "    ####    "),
)
PAINT = {"#":INK,"g":BRASS,"y":GILT,"b":"#99502f","r":"#6f3933","w":"#fff8df",
         "c":"#9ae3e2","m":"#568c9a","s":"#355367","p":"#d79858","t":(110,192,196,140)}


@lru_cache(None)
def icon(index,scale=1):
    rows = ICONS[index]
    pic = pg.Surface((max(map(len,rows)),len(rows)),pg.SRCALPHA)
    for y,row in enumerate(rows):
        for x,c in enumerate(row):
            if c!=" ":
                pic.set_at((x,y),PAINT[c])
    return pg.transform.scale_by(pic,scale)


def glint(s,x,y,r):
    pg.draw.line(s,GILT,(x-r,y),(x+r,y))
    pg.draw.line(s,"#fff7cf",(x,y-r-1),(x,y+r+1))


def crate(index,clock,t):
    # The root is at (18,32). Keep the shadow on the ground when the lid moves.
    pic = pg.Surface((36,37),pg.SRCALPHA)
    pg.draw.ellipse(pic,(50,34,38,90),(5,29,27,6))
    knock = max(pulse(t,h-.006,h+.008,h+.019,h+.056) for h in timing.BOX_HITS)
    lid = min(1,max(0,(t-timing.BOX_HITS[-1])/.088))
    x,y = 18+round(knock),32-round(knock)
    def poly(color,*points):
        pg.draw.polygon(pic,color,[(x+i,y+j) for i,j in points])
    def stroke(color,i,j,u,v):
        pg.draw.line(pic,color,(x+i,y+j),(x+u,y+v))
    poly(INK,(-11,-11),(-3,-15),(10,-12),(10,-2),(4,2),(-11,-1))
    poly("#ad6032",(-10,-9),(3,-6),(3,0),(-10,-2))
    poly("#784132",(4,-6),(9,-10),(9,-3),(4,0))
    for a in (-7,-4):
        stroke("#5d3230",-10,a,3,a+2)
        stroke("#e9954c",-10,a+1,3,a+3)
        stroke("#4a2a32",4,a+2,9,a-1)
    for i,j in [(-9,-8),(1,-6),(8,-9)]:
        pg.draw.rect(pic,"#473039",(x+i,y+j,2,7))
        stroke(BRASS,i,j,i,j+5)
        pic.set_at((x+i,y+j+1),GILT)
    poly("#43293a",(-10,-10),(-3,-14),(9,-11),(3,-7))
    stroke("#f5bd6b",-9,-10,3,-7)
    # Hinge along the back slat. The front edge swings up and away,
    # exposing the dark lining before the find clears the rim.
    if lid:
        u = ease(lid,0,1)
        i,j = round(-11+9*u), round(-10-14*u)
        poly(INK,(-4,-14),(10,-11),(i+14,j+3),(i,j))
        poly("#924635",(-3,-15),(9,-12),(i+13,j+3),(i+1,j+1))
        stroke("#d68a46",i,j,i+13,j+3)
        stroke("#653538",i+3,j+1,-1,-14)
        stroke("#653538",i+10,j+2,6,-13)
        if lid>.45:
            rise = ease(t,.78,.875)
            py = 22-round(13*rise-2*ease(t,.88,.98))
            part = icon(index)
            if t>.94:
                part = pg.transform.scale_by(part,1-.85*ease(t,.94,1))
            pic.blit(part,part.get_rect(center=(18,py)))
            if .83<t<.95:
                glint(pic,7,py-3,1)
                glint(pic,28,py+1,2)
    else:
        poly(INK,(-11,-11),(-3,-16),(10,-13),(10,-11),(3,-6),(-11,-9))
        poly("#e5a353",(-10,-11),(-3,-15),(9,-12),(3,-8))
        stroke("#ffe28e",-10,-11,3,-8)
        stroke(BRASS,-7,-12,4,-10)
        for i in (-9,0):
            j = -10 if i<0 else -8
            stroke("#744537",i,j,i+7,j-5)
            stroke("#ffc861",i+1,j,i+8,j-5)
        poly(TAGS[index],(-6,-10),(0,-14),(2,-13),(-4,-9))
        stroke(TAGS[index],-5,-9,-5,-6)
        stroke(GILT,-4,-8,-4,-6)
        if (clock+index*.8)%5<.27:
            glint(pic,23,20,1)
    return pic


@lru_cache(1)
def box_mask():
    s = pg.Surface((36,37),pg.SRCALPHA)
    pg.draw.polygon(s,INK,[(7,21),(15,16),(28,19),(28,30),(22,34),(7,31)])
    return s


@lru_cache(8)
def halo(level):
    s = pg.Surface((67,67),pg.SRCALPHA)
    for r in range(33,0,-1):
        pg.draw.circle(s,(255,165,59,int((1-r/34)**2*(106+level*10))),(33,33),r)
    return s


def lantern(clock,t=1):
    # Drive in a timber, set the copper reflector, raise the glass, strike a light.
    s = pg.Surface((28,33),pg.SRCALPHA)
    rect = pg.draw.rect
    if t<.08:
        return s
    pg.draw.ellipse(s,(45,29,44,88),(3,26,22,6))
    top = 26-round(14*ease(t,.08,.21))+2*sum(t>=h for h in timing.LAMP_TAPS)
    rect(s,INK,(11,top,6,30-top))
    rect(s,"#a45d35",(12,top,3,29-top))
    rect(s,"#dc924b",(12,top,1,28-top))
    if t<.4:
        return s
    for d in (-1,1):
        end = (14+d*6,28)
        pg.draw.line(s,INK,(14,21),end,3)
        pg.draw.line(s,"#c38546",(14,21),end)
    for y in (20,22):
        rect(s,"#f1c879",(11,y,6,1))
    if t<.5:
        return s
    y = 16+round(10*(1-ease(t,.5,.69)))
    rect(s,INK,(7,y,14,3))
    rect(s,GILT,(8,y,12,1))
    rect(s,INK,(9,y-9,10,9))
    rect(s,"#47868b",(10,y-8,8,8))
    rect(s,"#8dc3b6",(11,y-7,3,6))
    if t>=.81:
        rect(s,"#e6772f",(10,y-8,8,8))
        rect(s,"#ffb531",(11,y-7,6,7))
        h = 5+round(math.sin(clock*10))
        pg.draw.polygon(s,"#fffda0",[(11,y-1),(12,y-4),(14+round(math.sin(clock*7)),y-h-1),(16,y-1)])
        rect(s,"#fffdec",(13,y-4,2,4))
    for x in (9,17):
        rect(s,BRASS,(x,y-8,1,8))
        rect(s,GILT,(x,y-8,1,3))
    pg.draw.polygon(s,INK,[(6,y-8),(12,y-14),(15,y-14),(21,y-8)])
    pg.draw.polygon(s,"#99402e",[(8,y-9),(13,y-13),(15,y-13),(19,y-9)])
    pg.draw.line(s,BRASS,(9,y-9),(13,y-13))
    rect(s,GILT,(13,y-14,2,1))
    return s


def ending(screen,clock):
    """A last, moving view from the stern. Same lamp as on the player's shore."""
    s = pg.Surface((320,90),pg.SRCALPHA)
    for i in range(27):
        x,y = (i*89+2)%282+19,(i*41)%38+4
        s.set_at((x,y),(224,225,181,round(128+80*math.sin(i+clock))))
    for i in range(45):
        x,y = (i*37+48)%266+18,58+(i*11)%28
        pg.draw.line(s,"#24464d",(x,y),(x+round(4+3*math.sin(clock*2+i)),y))
    pg.draw.polygon(s,"#24444a",[(76,56),(117,43),(135,46),(157,33),(188,48),(202,44),(240,56)])
    pg.draw.polygon(s,"#10282f",[(89,57),(138,48),(178,52),(209,47),(239,57)])
    for x in (125,136,141,204,210):
        pg.draw.polygon(s,"#10282f",[(x-4,51),(x+1,33+x%11),(x+4,51)])
    s.blit(halo(int(3+2*math.sin(clock*3))),(144,4))
    s.blit(lantern(clock),(163,26))
    for i in range(11):
        x = 177+round(math.sin(i*.8+clock*3)*(i+2)*.39)
        length = round(5+math.sin(i*2+clock*2)*2-i*.29)
        pg.draw.line(s,("#ffc361","#d39043","#ffdd89")[i%3],(x-length,58+2*i),(x+length,58+2*i))
    x,y = 71+round(4*math.cos(clock*.39)),72+round(math.sin(clock*2))
    pg.draw.polygon(s,"#b87a48",[(x-13,y-3),(x+13,y-3),(x+8,y+1),(x-7,y+1)])
    pg.draw.line(s,"#9b885a",(x,y-25),(x,y-3))
    pg.draw.polygon(s,"#f1d7a0",[(x-1,y-24),(x-1,y-5),(x-10,y-6)])
    pg.draw.polygon(s,"#ae885c",[(x+2,y-20),(x+2,y-5),(x+9,y-6)])
    screen.blit(pg.transform.scale_by(s,2),(320,3))
