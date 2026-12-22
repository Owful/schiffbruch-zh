"""Saveable cinematic state advanced by the simulation clock."""
import math


def intro_frame(game, elapsed=None):
    """One continuous sea approach, six sinking frames, then the swim ashore.

    Derived from saved landing/wreck coordinates and time, so resuming or skipping
    the scene cannot move the player or relocate the wreck.
    """
    from .model import project
    t = min(8, game.state_time if elapsed is None else elapsed)
    wreck = tuple(game.intro_wreck)
    landing = game.position
    dx, dy = wreck[0] - landing[0], wreck[1] - landing[1]
    start = wreck
    for step in range(1, 7):
        p = wreck[0] + dx * step, wreck[1] + dy * step
        if not (1 <= p[0] < 59 and 1 <= p[1] < 59) or game.tile(*p).art != 1:
            break
        start = p
    end = project(*wreck)
    origin = project(*start)
    alpha = min(1, t / 3)
    ship = (origin[0] + (end[0] - origin[0]) * alpha,
            origin[1] + (end[1] - origin[1]) * alpha)
    ship_grid = start[0] + (wreck[0] - start[0]) * alpha, start[1] + (wreck[1] - start[1]) * alpha
    shore = game.world_position(*landing)
    alpha = max(0, min(1, (t - 5) / 3))
    # The camera follows the ship. Its course is the projected sea ray,
    # including while stationary on the reef, not the camera's motion.
    source, dest = (origin,end) if origin!=end else (end,shore)
    heading = (-1 if dest[0]<source[0] else 1, -1 if dest[1]<source[1] else 1)
    return {"ship": ship if t < 5 else None, "heading": heading,
            "pose": 100 if t < 3 else 101,
            "frame": int(t * 10) % 4 if t < 3 else min(5, int((t - 3) * 3)),
            "opacity": min(1, max(0, (5 - t) / .35)),
            "flip": shore[0] < end[0],
            "actor": (end[0] + (shore[0] - end[0]) * alpha,
                      end[1] + (shore[1] - end[1]) * alpha) if t >= 5 else None,
            "explorer": ship_grid if t < 5 else (wreck[0] + (landing[0] - wreck[0]) * alpha,
                                                   wreck[1] + (landing[1] - wreck[1]) * alpha),
            "actor_pose": 102 if t < 7.7 else 53}


def reveal_intro(game, *, history=False, complete=False):
    """Reveal only the 3x3 area traveled by the ship/survivor, permanently."""
    end = 8 if complete else min(8, game.state_time)
    times = [i / 10 for i in range(math.ceil(end * 10))] if history or complete else []
    for elapsed in [*times, end]:
        game.reveal(1, record=False, center=intro_frame(game, elapsed)["explorer"])


def begin_crossing(game, kind, start, end):
    game.cinematic = {"kind": kind, "start": list(start), "end": list(end), "elapsed": 0, "duration": 1.2}
    game.state = "crossing"


def advance_crossing(game, dt):
    scene = game.cinematic
    scene["elapsed"] = min(scene["duration"], scene["elapsed"] + dt)
    if scene["elapsed"] >= scene["duration"]:
        game.x, game.y = scene["end"]
        game.boating = scene["kind"] == "board"
        game.state = "play"
        game.cinematic = None
        game.reveal()


def approaches(game,dock):
    """Straight navigable lanes, shared by the lookout and the arriving ship."""
    x,y = dock
    for sea in game.neighbors(x,y):
        dx,dy = sea[0]-x,sea[1]-y
        rx,ry = sea
        while 0<=rx<60 and 0<=ry<60:
            t = game.tile(rx,ry)
            if t.art!=1 or t.obj!=0:
                break
            rx,ry = rx+dx,ry+dy
        else:
            yield sea,(rx,ry)


def start_rescue(game):
    from .model import project
    from .rescue import in_bay
    if game.state != "play":
        return False
    if game.boating or game.swimming:
        game.notify("先靠岸，再向救援船发出信号。")
        return False
    if game.signal < 360000:
        game.notify("先按 R 查看航线和船灯信号。")
        return False
    choices = []
    for x in range(1,59):
        for y in range(1,59):
            if not game.walkable(x,y):
                continue
            for sea,outside in approaches(game,(x,y)):
                priority = 0 if in_bay(game,(x,y)) else 120
                choices.append((priority+abs(x-game.x)+abs(y-game.y),(x,y),sea,outside))
    for _, dock, sea, outside in sorted(choices):
        route = game.path(dock)
        if route is None:
            continue
        game.cancel()
        game.route = route
        world = project(*sea)
        outer = project(*outside)
        game.rescue = {"dock": world, "ship": list(outer), "outer": outer,
                       "elapsed": 0, "board_start": list(dock)}
        game.state = "rescue_walk"
        game.notify("救援船来了。走到岸边，准备上船。")
        return True
    game.notify("暂时找不到可接船的岸边，先探索一段开阔海岸。")
    return False


def move_toward(point, goal, distance):
    length = math.dist(point, goal)
    if length <= distance:
        point[:] = goal
        return True
    for axis in (0, 1):
        point[axis] += (goal[axis] - point[axis]) / length * distance
    return False


def advance_rescue(game, dt):
    from .model import project, unproject
    scene = game.rescue
    if game.state == "rescue_walk":
        game._advance_route(dt)
        if not game.route:
            game.state = "rescue_approach"
    elif game.state == "rescue_approach":
        if move_toward(scene["ship"], scene["dock"], dt * 75):
            game.state = "rescue_board"
    elif game.state == "rescue_board":
        position = list(project(game.x, game.y))
        if move_toward(position, scene["dock"], dt * 40):
            scene["turn"] = 0.
            game.state = "rescue_depart"
        game.x, game.y = unproject(*position)
    elif scene.get("turn",1.)<1:
        scene["turn"] = min(1.,scene["turn"]+dt/1.45)
    elif move_toward(scene["ship"], scene["outer"], dt * 75):
        game.state = "credits"
        from .forage import CHIME
        if game.lamp_site and game.own(CHIME):
            game.audio_events.append("归岸风铃")
