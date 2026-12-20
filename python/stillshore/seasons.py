"""Calendar and daylight, measured in game minutes since 06:00."""
from dataclasses import dataclass

DAYBREAK = 6
BEDTIME = (21-DAYBREAK)*60
REMINDER = BEDTIME-60
DAYS = 3
SPRING, SUMMER, AUTUMN, WINTER = range(4)


@dataclass(frozen=True)
class Season:
    name: str
    sunset: int
    weather: tuple
    color: tuple
    detail: str
    evening: str
    journal: str


YEAR = (
    Season("春", 720, (0,0,1), (161,219,150), "春雨润土，农田生长快 20%。",
           "溪边浮起第一群流萤。", "天一暖，连鞋缝里都冒出了新芽。再走慢点，我就要在这儿扎根了。"),
    Season("夏", 765, (0,2,0), (255,201,102), "长日照让浆果成熟快 25%。",
           "晴夜流萤最盛，阵雨会把它们赶回草丛。", "今天的太阳迟迟不下班。好在它一走，草丛里的虫子就来接班了。"),
    Season("秋", 675, (1,0,0), (245,160,90), "林下山菇丰收，每次多采一份。",
           "天黑得早，沿着落叶往林子里走。", "一路踩着干叶子回去。明明只有我一个人，听起来倒像带了支队伍。"),
    Season("冬", 630, (1,0,2), (166,214,246), "积雪让农田生长慢 15%，溪水仍可饮用。",
           "雪夜没有流萤，月露花依旧会开。", "往手心哈了口气，眼前忽然多了一朵小云。岛上的冬天真小，捧得住。"),
)


def clock(minute):
    minute = int(minute)
    return f"{DAYBREAK + minute//60:02}:{minute%60:02}"


def index(day,start):
    return ((day-1)//DAYS + start)%len(YEAR)


def weather(day,start):
    return YEAR[index(day,start)].weather[(day-1)%DAYS]


def forecast(day,start):
    names = ("晴朗","小雪","风雪") if index(day,start)==WINTER else ("晴朗","小雨","风暴")
    return names[weather(day,start)]


def rise(value,start,end):
    t = min(1,max(0,(value-start)/(end-start)))
    return t*t*(3-2*t)


def light(season,minute):
    """Golden hour, blue hour. No abrupt switch at the calendar boundary."""
    offset = minute-YEAR[season].sunset
    evening = rise(offset,-105,-10)*(1-rise(offset,-10,48))
    night = rise(offset,-38,56)
    return evening,night


def bloom(g):
    return g.minute>=YEAR[g.season].sunset


def insects(g):
    if g.weather or g.season==WINTER:
        return 0.
    return (1,1.25,.47,0)[g.season]*rise(g.minute-YEAR[g.season].sunset,-22,32)


def growth(season,weather,obj):
    rain = 1.4 if weather and season!=WINTER else 1.
    if obj==38:
        return rain*(1.2,1.,1.,.85)[season]
    return rain*(1.,1.25,.86,.48)[season]


def sapling(season,weather):
    return (1.45,1.1,.75,.32)[season]*(1.16 if weather==1 and season!=WINTER else 1.)
