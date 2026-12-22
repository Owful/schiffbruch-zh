"""Loop on the audio device. The render loop only steers the two faders."""
from functools import lru_cache
import math
import pygame as pg
from . import seasons
from .paths import ASSET_ROOT


def scene(g):
    offset = g.minute-seasons.YEAR[g.season].sunset
    light = ("night" if g.state=="night" or offset>=32 else "dusk" if offset>=-75
             else "dawn" if g.minute<114 else "day")
    sky = "snow" if g.season==seasons.WINTER and g.weather else ("","rain","storm")[g.weather]
    return light,sky


@lru_cache(maxsize=16)
def decoded(path,spec):
    return pg.mixer.Sound(str(path))


class Score:
    def __init__(self):
        self.current = None
        self.context = None
        self.last = []
        self.length = 0.
        self.active = 0
        self.levels = [0.,0.]
        self.tracks = {}
        for i in (10,11):
            pg.mixer.Channel(i).stop()
            pg.mixer.Channel(i).set_volume(0)
        self.songs = {}
        for file in sorted((ASSET_ROOT/"sounds").glob("score_*.ogg")):
            self.tracks[file] = decoded(file,pg.mixer.get_init())
            self.songs.setdefault(file.stem[6:-1],[]).append(file)

    def choose(self,g,change):
        light,sky = self.context
        pool = self.songs.get(light,[])
        weather = self.songs.get(sky,[])
        if weather and light not in ("night","dusk") and (
                change or not self.last or self.last[-1] not in weather):
            pool = weather
        fresh = [p for p in pool if p not in self.last[-3:]]
        if not fresh:
            fresh = [p for p in pool if p not in self.last[-1:]]
        if not fresh:
            fresh = self.songs.get(light,[])
        if not fresh:
            return
        path = fresh[(g.seed+g.day+len(self.last))%len(fresh)]
        if path==self.current and change:
            return
        # During a fast transition (e.g. skipping a night) never evict an
        # audible tail. Poll for the new scene again after the fade.
        sound = self.tracks[path]
        self.active = 1-self.active
        channel = pg.mixer.Channel(10+self.active)
        self.levels[self.active] = 0.
        channel.set_volume(0)
        channel.play(sound,loops=-1)
        self.current = path
        # Let the downbeat wrap once before the next variation enters.
        self.length = 2*sound.get_length()-3.8
        self.last = (self.last+[path])[-5:]

    def update(self,g,dt,paused,volume):
        if not paused:
            self.length -= dt
            context = scene(g)
            if self.levels[1-self.active]<=0 and (self.context!=context or self.length<=0):
                change = self.context!=context
                self.context = context
                self.choose(g,change)
        # Cosine and sine gains keep power steady as two independent
        # arrangements overlap. Menu ducking is handled by Audio.update.
        for i in range(2):
            channel = pg.mixer.Channel(i+10)
            target = 1. if i==self.active and self.current else 0.
            self.levels[i] += max(-dt/3.8,min(dt/3.8,target-self.levels[i]))
            gain = math.sin(self.levels[i]*math.pi/2)
            channel.set_volume(volume*gain)
            if not target and self.levels[i]<=0 and channel.get_busy():
                channel.stop()
