"""Pixel-art dugout. Hull, waterline and wake use one ground-plane bearing."""
from functools import lru_cache
import math
import pygame as pg
from . import actor


def unit(degrees):
    rad = math.radians(degrees)
    return round(math.cos(rad),6),round(math.sin(rad),6)


def facing(degrees):
    dx,dy = unit(degrees)
    return actor.heading(dx,dy*.5)


@lru_cache(maxsize=192)
def hull(degrees,tick=-1):
    dx,dy = unit(degrees)
    s = pg.Surface((72,42),pg.SRCALPHA)
    def at(u,v=0,z=0):
        return round(36+u*dx-v*dy),round(21+(u*dy+v*dx)*.5-z)
    def line(color,pts,width=1):
        pg.draw.lines(s,color,False,[at(*p) for p in pts],width)
    def poly(color,pts):
        pg.draw.polygon(s,color,[at(*p) for p in pts])
    edge = "#482d25"
    for sign in (-1,1):
        line((18,63,82,130),[(-18,sign, -3),(-9,6*sign,-3),(8,6*sign,-3),(19,0,-3)],2)
        if tick>=0:
            phase = tick%6
            line("#87ccd2",[(13,4*sign,-3),(3,(6+phase*.2)*sign,-3),(-12,8*sign,-3)])
            for k in range(3):
                d = (7*k+phase*1.3)%21
                v = (6+d*.28)*sign
                line((197,239,230,round(240-8*d)),[(-10-d,v,-3),(-15-d,v+sign,-3)])
    # Two full rims form the cut log. Lift the pointed prow above the flat stern.
    shape = [(-18,-2,2),(-10,-5,1),(5,-5,1),(13,-3,2),(20,0,4),
             (13,3,2),(5,5,1),(-10,5,1),(-18,2,2)]
    for depth,tone in ((5,edge),(4,"#814027"),(2,"#bd6d33"),(1,edge),(0,"#f3b95c")):
        poly(tone,[(u*(1-depth*.052),v*(1-depth*.036),z-depth) for u,v,z in shape])
    pg.draw.lines(s,edge,True,[at(*p) for p in shape],1)
    poly("#633826",[(-16,-1,1),(-9,-3,1),(6,-3,1),(15,0,2),(6,3,1),(-9,3,1),(-16,1,1)])
    for u in (-11,-3,7):
        line("#b57239",[(u,-3,1),(u,3,1)],2)
        line("#ffc66b",[(u,-3,2),(u,3,2)])
    line("#ffe294",[(-16,-2,2),(-8,-5,1),(6,-5,1),(14,-3,2)])
    poly("#b74929",[(12,-3,2),(20,0,4),(12,3,2)])
    line("#fff0b4",[(12,-3,2),(12,3,2)])
    line("#ff8842",[(14,-2,3),(19,0,4)])
    line("#c34522",[(15,-1,3),(16,1,3)],2)
    return s
