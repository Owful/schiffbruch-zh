"""A dusk vignette for the title screen. No live game or exploration state."""
import math
from random import Random

import pygame as pg

from . import actor, hearth


def mix(a, b, f):
    return tuple(round(x + (y - x) * f) for x, y in zip(a, b))


class Shore:
    def __init__(self, assets, background):
        rng = Random(815)
        self.assets = assets
        self.art = s = pg.Surface((320, 250))
        s.fill(background)
        self.tick = -1
        self.ripples = []
        self.stars = []
        # A circular sky opens out into the water below the horizon.
        for y in range(10, 231):
            radius = int(math.sqrt(max(0, 110 ** 2 - (y - 120) ** 2)))
            if y <= 121:
                color = mix((24, 54, 69), (67, 115, 125), (y / 121) ** 1.7)
                color = mix(color, (246, 172, 116), (y / 121) ** 6)
            else:
                color = mix((44, 104, 115), background, (y - 122) / 108)
                radius += int(27 * math.sin((y - 121) * .029)) + rng.randrange(-8, 8)
            pg.draw.line(s, color, (160 - radius, y), (160 + radius, y))
            if y > 122 and radius > 20:
                for _ in range(4):
                    self.ripples.append((160 + rng.randrange(-radius + 10, radius - 10),
                                         y, rng.randrange(2, 11), rng.random() * 6))
        for _ in range(72):
            x, y = rng.randrange(60, 260), rng.randrange(13, 91)
            if math.hypot(x - 160, y - 120) < 107:
                self.stars.append((x, y, rng.random() * 6))
        for r, color in ((26, (125, 142, 129)), (24, (239, 190, 129)), (22, (255, 222, 158))):
            pg.draw.circle(s, color, (205, 86), r)
        for x, y, n in [(163, 91, 27), (198, 101, 53), (176, 104, 33), (70, 95, 32), (80, 99, 59),
                        (108, 107, 55), (232, 108, 31)]:
            pg.draw.line(s, (240, 189, 142), (x, y), (x + n, y))
        for x, y in [(135, 70), (146, 65), (151, 73)]:
            pg.draw.lines(s, (35, 68, 77), False, [(x - 3, y - 1), (x, y + 1), (x + 3, y - 1)])
        pg.draw.polygon(s, (82, 107, 107), [(53, 122), (72, 114), (77, 115), (90, 108), (103, 110),
                                           (113, 107), (127, 114), (132, 113), (154, 122)])
        pg.draw.polygon(s, (54, 86, 91), [(210, 122), (227, 116), (234, 117), (252, 109), (269, 117), (269, 122)])
        self.island = land = pg.Surface(s.get_size(), pg.SRCALPHA)
        coast = [(57, 165), (81, 152), (85, 147), (124, 138), (148, 141), (175, 138),
                 (216, 147), (228, 154), (251, 159), (264, 168), (237, 176), (202, 177),
                 (179, 183), (146, 181), (121, 176), (84, 175)]
        for dy, color in [(4, (105, 160, 155)), (3, (182, 202, 171)), (2, (132, 106, 78)), (0, (210, 166, 103))]:
            pg.draw.polygon(land, color, [(x, y + dy) for x, y in coast])
        pg.draw.polygon(land, (108, 121, 67), [(68, 163), (97, 148), (132, 140), (176, 141), (212, 148),
                                               (236, 159), (214, 165), (188, 161), (157, 168), (118, 163), (90, 169)])
        for _ in range(430):
            x, y = rng.randrange(67, 248), rng.randrange(140, 179)
            if land.get_at((x, y)).a:
                pg.draw.line(land, mix(land.get_at((x, y))[:3], (62, 61, 42), rng.random() * .3),
                             (x, y), (x + rng.randrange(3), y))

    def draw(self, screen, elapsed):
        tick = int(elapsed * 10)
        if self.tick != tick:
            self.tick = tick
            s = self.art.copy()
            for x, y, phase in self.stars:
                s.set_at((x, y), mix(s.get_at((x, y)), (255, 238, 203), .54 + .35 * math.sin(phase + elapsed)))
            for x, y, n, phase in self.ripples:
                wave = math.sin(elapsed * 1.6 + phase)
                tint = (243, 180, 112) if abs(x - 203) < (y - 95) * .24 else (114, 184, 177)
                color = mix(s.get_at((x, y)), tint, (.38 + .26 * wave) * (231 - y) / 109)
                pg.draw.line(s, color, (x, y), (x + n + round(wave * 2), y))
            s.blit(self.island, (0, 0))
            def prop(item, x, y, scale=1, frame=0):
                sprite = pg.transform.scale_by(self.assets.sprite(item, frame), scale)
                s.blit(sprite, sprite.get_rect(midbottom=(x, y)))
            for i, (item, x, y, scale) in enumerate(((26, 140, 148, 1.55), (34, 110, 153, 2.1),
                                                      (27, 86, 159, 1.35), (29, 125, 157, 1.3),
                                                      (25, 215, 154, 1.6), (28, 230, 163, 1.2))):
                prop(item, x, y, scale, (tick // 6 + i) % 4 if item != 29 else 2)
            prop(39, 149, 161, 1.8)
            prop(29, 100, 167, 1.25, 2)
            traveller = actor.travel(56,elapsed)
            s.blit(*actor.project_cel(traveller,1.,(199,167)))
            s.blit(hearth.glow(4,tick%5),(151,153))
            s.blit(hearth.frame(4,tick%24),(156,132))
            prop(40, 105, 192 + round(math.sin(elapsed * 2)), 1.6)
            for i in range(4):
                rise = (tick + i * 6) % 25
                s.set_at((178 + rise // 4 + i % 2, 146 - rise), (254, 204, 114))
            self.image = pg.transform.scale_by(s, 2)
        screen.blit(self.image, (602, 102))
