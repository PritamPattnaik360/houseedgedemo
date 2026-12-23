"""animations.py - everything that moves for the sake of feel.

Generic, game-agnostic building blocks, in the spirit of Balatro's juice:

  * easing curves, tweens and timers
  * damped springs (for pops, lifts and settles)
  * sprite-frame animation
  * Juice: per-sprite squash / stretch / wobble / white flash / knockback
  * draw_sprite: blits a sprite from its feet with scale, rotation, flash
  * Shake and ScreenFlash
  * Particles: square pixels with gravity, sparks and chunks
  * Pops: numbers that pop in at 2.4x, jitter, shrink and drift up
  * Tally: slot-machine counters that roll up with a tick per step
  * Stamp: big words that slam onto the screen
  * CardAnim: cards that deal in, flip with squash, tilt, lift and shake
  * Effects: rings, arcs, beams, lightning and afterimages
"""
import math
import random

import pygame


# ------------------------------------------------------------------ easing
def linear(t):
    return t


def in_quad(t):
    return t * t


def out_quad(t):
    return 1 - (1 - t) * (1 - t)


def in_out_quad(t):
    return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2


def in_cubic(t):
    return t * t * t


def out_cubic(t):
    return 1 - (1 - t) ** 3


def in_out_cubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def out_back(t, s=1.70158):
    t -= 1
    return t * t * ((s + 1) * t + s) + 1


def in_back(t, s=1.70158):
    return t * t * ((s + 1) * t - s)


def out_elastic(t):
    if t in (0, 1):
        return t
    return 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * (2 * math.pi) / 3) + 1


def out_bounce(t):
    n, d = 7.5625, 2.75
    if t < 1 / d:
        return n * t * t
    if t < 2 / d:
        t -= 1.5 / d
        return n * t * t + 0.75
    if t < 2.5 / d:
        t -= 2.25 / d
        return n * t * t + 0.9375
    t -= 2.625 / d
    return n * t * t + 0.984375


EASE = {f.__name__: f for f in (linear, in_quad, out_quad, in_out_quad, in_cubic, out_cubic,
                                in_out_cubic, out_back, in_back, out_elastic, out_bounce)}


# ------------------------------------------------------------------ tweens
class Tween:
    def __init__(self, obj, attr, end, dur, ease='out_cubic', delay=0.0, on_done=None, start=None):
        self.obj, self.attr = obj, attr
        self.end = end
        self.dur = max(1e-6, dur)
        self.ease = EASE[ease] if isinstance(ease, str) else ease
        self.delay = delay
        self.on_done = on_done
        self.t = 0.0
        self.start = start
        self.done = False

    def _get(self):
        return self.obj[self.attr] if isinstance(self.obj, dict) else getattr(self.obj, self.attr)

    def _set(self, v):
        if isinstance(self.obj, dict):
            self.obj[self.attr] = v
        else:
            setattr(self.obj, self.attr, v)

    def update(self, dt):
        if self.delay > 0:
            self.delay -= dt
            if self.delay > 0:
                return False
            dt = -self.delay
        if self.start is None:
            self.start = self._get()
        self.t = min(self.dur, self.t + dt)
        k = self.ease(self.t / self.dur)
        self._set(self.start + (self.end - self.start) * k)
        if self.t >= self.dur:
            self.done = True
            if self.on_done:
                self.on_done()
        return self.done


class Tweener:
    """Owns tweens and delayed calls. update() it with whatever clock
    should drive them (game time for the world, real time for UI)."""

    def __init__(self):
        self.tweens = []
        self.timers = []

    def to(self, obj, attr, end, dur, ease='out_cubic', delay=0.0, on_done=None, start=None):
        tw = Tween(obj, attr, end, dur, ease, delay, on_done, start)
        self.tweens.append(tw)
        return tw

    def after(self, delay, fn):
        self.timers.append([delay, fn])

    def update(self, dt):
        for tw in list(self.tweens):
            if tw.update(dt):
                self.tweens.remove(tw)
        fire = []
        for tm in self.timers:
            tm[0] -= dt
            if tm[0] <= 0:
                fire.append(tm)
        for tm in fire:
            self.timers.remove(tm)
            tm[1]()

    def busy(self):
        return bool(self.tweens or self.timers)

    def clear(self):
        self.tweens.clear()
        self.timers.clear()


# ----------------------------------------------------------------- springs
class Spring:
    """A damped spring toward target. kick() adds velocity, so a value can
    pop past its rest and settle, which is most of what 'juice' is."""

    def __init__(self, value=0.0, k=320.0, d=16.0):
        self.value = value
        self.target = value
        self.vel = 0.0
        self.k, self.d = k, d

    def update(self, dt):
        # semi-implicit Euler, sub-stepped for stiff springs
        n = 2
        h = dt / n
        for _ in range(n):
            a = (self.target - self.value) * self.k - self.vel * self.d
            self.vel += a * h
            self.value += self.vel * h
        return self.value

    def kick(self, v):
        self.vel += v

    def set(self, v):
        self.value = self.target = v
        self.vel = 0.0


# ----------------------------------------------------------- sprite frames
class SpriteAnim:
    """A list of frames with per-frame durations (seconds)."""

    def __init__(self, frames, durations=0.1, loop=True):
        self.frames = frames
        if isinstance(durations, (int, float)):
            durations = [durations] * len(frames)
        self.durations = durations
        self.loop = loop
        self.t = 0.0
        self.index = 0
        self.done = False

    def reset(self):
        self.t = 0.0
        self.index = 0
        self.done = False

    def update(self, dt):
        if self.done:
            return
        self.t += dt
        while self.t >= self.durations[self.index]:
            self.t -= self.durations[self.index]
            self.index += 1
            if self.index >= len(self.frames):
                if self.loop:
                    self.index = 0
                else:
                    self.index = len(self.frames) - 1
                    self.done = True
                    break

    @property
    def frame(self):
        return self.frames[self.index]

    @property
    def length(self):
        return sum(self.durations)


# -------------------------------------------------------------------- juice
class Juice:
    """Squash/stretch, wobble, flash and knockback for one sprite.

    squash(a): wider and shorter (anticipation, landing)
    stretch(a): taller and thinner (launch, strike)
    hit(): white flash + squash + decaying wobble
    """

    def __init__(self):
        self.sx = Spring(1.0, k=520, d=20)
        self.sy = Spring(1.0, k=520, d=20)
        self.wob_amp = 0.0
        self.wob_t = 0.0
        self.flash = 0.0
        self.flash_col = (255, 252, 244)
        self.kx = Spring(0.0, k=300, d=22)
        self.ky = Spring(0.0, k=300, d=22)
        self.lean = 0.0

    def squash(self, a=0.2):
        self.sx.value = 1 + a
        self.sy.value = 1 - a * 0.8
        self.sx.vel = self.sy.vel = 0

    def stretch(self, a=0.12):
        self.sy.value = 1 + a
        self.sx.value = 1 - a * 0.6
        self.sx.vel = self.sy.vel = 0

    def pop(self, a=0.3):
        self.sx.value = self.sy.value = 1 + a

    def wobble(self, deg=12):
        self.wob_amp = deg
        self.wob_t = 0.0

    def hit(self, kx=0.0, ky=0.0, flash=0.07, wob=12, col=(255, 252, 244)):
        self.flash = flash
        self.flash_col = col
        self.squash(0.22)
        self.wobble(wob)
        self.kx.value += kx
        self.ky.value += ky

    def update(self, dt):
        self.sx.update(dt)
        self.sy.update(dt)
        self.kx.update(dt)
        self.ky.update(dt)
        self.wob_t += dt
        self.wob_amp *= math.exp(-dt * 9)
        if self.wob_amp < 0.3:
            self.wob_amp = 0.0
        self.flash = max(0.0, self.flash - dt)
        self.lean *= math.exp(-dt * 12)

    @property
    def rot(self):
        return self.wob_amp * math.sin(self.wob_t * 38) + self.lean

    @property
    def scale(self):
        return max(0.3, self.sx.value), max(0.3, self.sy.value)

    @property
    def offset(self):
        return self.kx.value, self.ky.value


def draw_sprite(surf, img, x, y, sx=1.0, sy=1.0, rot=0.0, flip=False, alpha=255,
                anchor='feet', white=None):
    """Blit img so that its anchor point lands on (x, y).
    anchor 'feet' = bottom centre, 'center' = middle. white: a silhouette
    surface to draw instead (hit flash)."""
    src = white if white is not None else img
    if flip:
        src = pygame.transform.flip(src, True, False)
    w, h = src.get_size()
    if sx != 1.0 or sy != 1.0:
        nw, nh = max(1, int(round(w * sx))), max(1, int(round(h * sy)))
        src = pygame.transform.scale(src, (nw, nh))
        w, h = nw, nh
    if abs(rot) > 0.5:
        # rotate around the feet: rotate, then re-anchor the bottom centre
        r = pygame.transform.rotate(src, rot)
        rw, rh = r.get_size()
        if anchor == 'feet':
            # feet were at (w/2, h); after rotation around centre:
            ang = math.radians(rot)
            fx, fy = 0.0, h / 2.0
            rx = fx * math.cos(ang) + fy * math.sin(ang)
            ry = -fx * math.sin(ang) + fy * math.cos(ang)
            bx, by = x - rw / 2 - rx, y - rh / 2 - ry
        else:
            bx, by = x - rw / 2, y - rh / 2
        src = r
    else:
        if anchor == 'feet':
            bx, by = x - w / 2, y - h
        else:
            bx, by = x - w / 2, y - h / 2
    if alpha < 255:
        src = src.copy()
        src.set_alpha(alpha)
    surf.blit(src, (int(round(bx)), int(round(by))))


# ------------------------------------------------------------ screen shake
class Shake:
    """Shake that scales with the hit and decays over ~6 frames."""

    def __init__(self):
        self.power = 0.0
        self.rng = random.Random(3)

    def add(self, px):
        self.power = min(10.0, max(self.power, px) + px * 0.15)

    def update(self, dt):
        self.power *= math.exp(-dt * 16)
        if self.power < 0.25:
            self.power = 0.0

    def offset(self, t=0.0):
        if self.power <= 0:
            return 0, 0
        p = self.power
        return int(round(self.rng.uniform(-p, p))), int(round(self.rng.uniform(-p, p)))


class ScreenFlash:
    def __init__(self):
        self.col = (255, 255, 255)
        self.alpha = 0.0
        self.decay = 1.0
        self._surf = None

    def trigger(self, col=(255, 252, 244), alpha=160, dur=0.18):
        self.col = col
        self.alpha = alpha
        self.decay = alpha / max(0.01, dur)

    def update(self, dt):
        self.alpha = max(0.0, self.alpha - self.decay * dt)

    def draw(self, surf):
        if self.alpha <= 1:
            return
        if self._surf is None or self._surf.get_size() != surf.get_size():
            self._surf = pygame.Surface(surf.get_size())
        self._surf.fill(self.col)
        self._surf.set_alpha(int(self.alpha))
        surf.blit(self._surf, (0, 0))


# --------------------------------------------------------------- particles
class Particle:
    __slots__ = ('x', 'y', 'vx', 'vy', 'life', 'max_life', 'col', 'size', 'grav', 'drag',
                 'floor', 'kind', 'spin')

    def __init__(self, x, y, vx, vy, life, col, size=1, grav=0.0, drag=0.0, floor=None, kind='sq'):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.life = self.max_life = life
        self.col = col
        self.size = size
        self.grav = grav
        self.drag = drag
        self.floor = floor
        self.kind = kind
        self.spin = 0.0


class Particles:
    """Square pixel particles with gravity. Capped so the swarm stays readable."""

    def __init__(self, cap=140):
        self.items = []
        self.cap = cap
        self.rng = random.Random(11)

    def add(self, p):
        if len(self.items) >= self.cap:
            self.items.pop(0)
        self.items.append(p)

    def burst(self, x, y, n, cols, speed=(30, 90), life=(0.25, 0.5), size=(1, 2), grav=160.0,
              drag=1.5, up=0.0, floor_drop=10, kind='sq', angle=None, spread=math.pi * 2):
        r = self.rng
        for _ in range(n):
            a = (angle if angle is not None else 0.0) + r.uniform(-spread / 2, spread / 2)
            s = r.uniform(*speed)
            col = cols[r.randrange(len(cols))] if isinstance(cols, (list, tuple)) and \
                isinstance(cols[0], (list, tuple)) else cols
            self.add(Particle(x, y, math.cos(a) * s, math.sin(a) * s * 0.7 - up, r.uniform(*life), col,
                              r.randint(*size), grav, drag, None if floor_drop is None else y + floor_drop, kind))

    def sparks(self, x, y, col, n=8, speed=(60, 140)):
        self.burst(x, y, n, [col, (255, 252, 244)], speed=speed, life=(0.12, 0.28), size=(1, 1),
                   grav=0.0, drag=6.0, kind='spark')

    def chunks(self, x, y, col, n=10):
        self.burst(x, y, n, [col, (255, 252, 244), col], speed=(40, 110), life=(0.4, 0.8), size=(1, 3),
                   grav=260.0, drag=0.6, up=70, floor_drop=8)

    def stars(self, x, y, col, n=6, speed=(30, 90), up=40, life=(0.4, 0.8)):
        """Twinkling four-point sparkles that float up and fade."""
        self.burst(x, y, n, [col, (255, 252, 244), col], speed=speed, life=life, size=(1, 3),
                   grav=-30.0, drag=3.0, up=up, floor_drop=None, kind='star')

    def confetti(self, x, y, n=30, cols=None):
        cols = cols or [(111, 168, 220), (229, 86, 109), (244, 185, 66), (95, 211, 141), (243, 235, 216)]
        self.burst(x, y, n, cols, speed=(80, 220), life=(0.8, 1.6), size=(1, 3), grav=180.0,
                   drag=1.2, up=120, floor_drop=400)

    def update(self, dt):
        keep = []
        for p in self.items:
            p.life -= dt
            if p.life <= 0:
                continue
            p.vy += p.grav * dt
            k = math.exp(-p.drag * dt)
            p.vx *= k
            p.vy *= k if p.grav == 0 else 1.0
            p.x += p.vx * dt
            p.y += p.vy * dt
            if p.floor is not None and p.y > p.floor and p.vy > 0:
                p.y = p.floor
                p.vy *= -0.35
                p.vx *= 0.6
            keep.append(p)
        self.items = keep

    def draw(self, surf, ox=0, oy=0):
        for p in self.items:
            x, y = int(p.x - ox), int(p.y - oy)
            if p.kind == 'spark':
                ex = int(p.x - p.vx * 0.03 - ox)
                ey = int(p.y - p.vy * 0.03 - oy)
                pygame.draw.line(surf, p.col, (x, y), (ex, ey))
            elif p.kind == 'star':
                # twinkle: the arms pulse, the core stays white-hot
                r = p.size if int(p.life * 20) % 3 else p.size + 1
                if p.life < p.max_life * 0.3:
                    r = max(1, r - 1)
                pygame.draw.line(surf, p.col, (x - r, y), (x + r, y))
                pygame.draw.line(surf, p.col, (x, y - r), (x, y + r))
                surf.set_at((x, y), (255, 252, 244))
            else:
                s = p.size if p.life > p.max_life * 0.3 else max(1, p.size - 1)
                surf.fill(p.col, (x, y, s, s))

    def clear(self):
        self.items.clear()


# ------------------------------------------------------------- pop numbers
POP_SCALE = [2.4, 1.9, 1.5, 1.2, 1.05]


class Pop:
    __slots__ = ('x', 'y', 'text', 'col', 'life', 'max_life', 't', 'scale', 'vy', 'jit')

    def __init__(self, x, y, text, col, scale, life, vy):
        self.x, self.y = x, y
        self.text, self.col = text, col
        self.life = self.max_life = life
        self.t = 0.0
        self.scale = scale
        self.vy = vy
        self.jit = 0


class Pops:
    """Numbers pop in at about 2.4x, jitter for 5 frames, shrink to normal,
    then drift up as they fade."""

    def __init__(self, cap=60):
        self.items = []
        self.cap = cap
        self.rng = random.Random(5)

    def add(self, x, y, text, col=(243, 235, 216), scale=1, life=0.75, vy=-26):
        if len(self.items) >= self.cap:
            self.items.pop(0)
        p = Pop(x + self.rng.uniform(-3, 3), y, str(text), col, scale, life, vy)
        self.items.append(p)
        return p

    def remove(self, p):
        """Retire a pop early, e.g. when a bigger callout replaces it."""
        if p in self.items:
            self.items.remove(p)

    def update(self, dt):
        keep = []
        for p in self.items:
            p.t += dt
            p.life -= dt
            if p.life <= 0:
                continue
            if p.t > 0.08:
                p.y += p.vy * dt
                p.vy *= math.exp(-dt * 2)
            keep.append(p)
        self.items = keep

    def draw(self, surf, font, ox=0, oy=0):
        for p in self.items:
            f = int(p.t * 60)
            k = POP_SCALE[f] if f < len(POP_SCALE) else 1.0
            img = font.render(p.text, p.col)
            s = k * p.scale
            if s != 1:
                img = pygame.transform.scale(img, (max(1, int(img.get_width() * s)), max(1, int(img.get_height() * s))))
            fade = min(1.0, p.life / (p.max_life * 0.35))
            if fade < 1:
                img = img.copy()
                img.set_alpha(int(255 * fade))
            jx = jy = 0
            if f < 5:
                jx, jy = self.rng.randint(-1, 1), self.rng.randint(-1, 1)
            surf.blit(img, (int(p.x - ox - img.get_width() / 2 + jx), int(p.y - oy - img.get_height() / 2 + jy)))


# ------------------------------------------------------------------- tally
class Tally:
    """A slot-machine counter. set()/add() move the target; the shown value
    rolls toward it, firing on_tick for every visible step (a click per
    tick, pitched by how far through the roll it is) and popping its scale.

    Large changes roll in about `roll_time` seconds whatever the size, so
    +12 and +12,000 both feel like a jackpot."""

    def __init__(self, value=0, roll_time=0.7, on_tick=None, tick_gap=0.035):
        self.target = value
        self.shown = float(value)
        self.roll_time = roll_time
        self.on_tick = on_tick
        self.tick_gap = tick_gap
        self._gap = 0.0
        self._from = value
        self.pop = Spring(0.0, k=500, d=14)
        self.rng = random.Random(9)
        self.flash = 0.0
        self.rolling = False
        self.direction = 0

    def set(self, v, instant=False):
        v = int(round(v))
        if v != self.target:
            self._from = int(self.shown)
            self.target = v
            self.direction = 1 if v > self.shown else -1
        if instant:
            self.shown = float(v)

    def add(self, n):
        self.set(self.target + n)

    def snap(self):
        self.shown = float(self.target)

    def update(self, dt):
        diff = self.target - self.shown
        self.flash = max(0.0, self.flash - dt)
        if abs(diff) < 0.5:
            if self.rolling:
                self.pop.kick(9)
                self.flash = 0.15
            self.shown = float(self.target)
            self.rolling = False
        else:
            self.rolling = True
            total = max(1.0, abs(self.target - self._from))
            rate = max(abs(diff) * 5.0, total / self.roll_time, 8.0)
            step = math.copysign(min(abs(diff), rate * dt), diff)
            before = int(self.shown)
            self.shown += step
            if int(self.shown) != before:
                self._gap -= dt
                if self._gap <= 0:
                    self._gap = self.tick_gap
                    self.pop.kick(5)
                    if self.on_tick:
                        prog = 1.0 - abs(self.target - self.shown) / total
                        self.on_tick(prog, self.direction)
        self.pop.update(dt)

    @property
    def value(self):
        return int(round(self.shown))

    @property
    def scale(self):
        return 1.0 + max(-0.2, min(0.6, self.pop.value * 0.04))

    def jitter(self):
        if self.rolling:
            return self.rng.randint(-1, 1), self.rng.randint(-1, 1)
        return 0, 0


def fmt(n):
    """12345 -> '12,345'."""
    n = int(n)
    s = f'{abs(n):,}'
    return ('-' if n < 0 else '') + s


# ------------------------------------------------------------------- stamp
class Stamp:
    """A word that slams onto the screen: starts huge, snaps to size with
    an overshoot, shakes, holds, then fades."""

    def __init__(self, text, x, y, col, scale=3, hold=0.7, sub=None, sub_col=None, big=6.0, band=False):
        self.text, self.x, self.y, self.col = text, x, y, col
        self.band = band            # a dark strip behind it, for a stamp that lands on busy UI
        self.scale = scale
        self.hold = hold
        self.t = 0.0
        self.sub = sub
        self.sub_col = sub_col or col
        self.big = big
        self.life = 0.16 + hold + 0.25
        self.rng = random.Random(len(text))

    def update(self, dt):
        self.t += dt
        return self.t < self.life

    def box(self):
        """Roughly where it sits once it has landed (6 px per letter per scale)."""
        w = len(self.text) * 6 * self.scale
        h = 7 * self.scale + (12 if self.sub else 0)
        if self.sub:
            w = max(w, len(self.sub) * 6)
        return pygame.Rect(int(self.x - w / 2), int(self.y - 7 * self.scale / 2), int(w), int(h))

    def overlaps(self, other):
        return self.t < self.life - 0.25 and self.box().colliderect(other.box())

    def fade_now(self):
        """Skip to the fade (0.25 s), keeping its slam if it is still landing."""
        start = max(0.16, self.t)
        self.hold = start - 0.16
        self.life = start + 0.25

    def draw(self, surf, font):
        t = self.t
        if t < 0.16:
            k = self.big - (self.big - 1) * out_back(t / 0.16, 1.2)
        else:
            k = 1.0
        a = 255
        if t > 0.16 + self.hold:
            a = int(255 * max(0, 1 - (t - 0.16 - self.hold) / 0.25))
        jx = jy = 0
        if 0.16 <= t < 0.32:
            jx, jy = self.rng.randint(-2, 2), self.rng.randint(-2, 2)
        if self.band:
            box = self.box().inflate(0, 12)
            strip = pygame.Surface((surf.get_width(), box.h), pygame.SRCALPHA)
            strip.fill((10, 8, 14, int(215 * a / 255)))
            surf.blit(strip, (0, box.y))
            if a > 80:
                surf.fill(self.col, (0, box.y, surf.get_width(), 1))
                surf.fill(self.col, (0, box.bottom - 1, surf.get_width(), 1))
        img = font.render(self.text, self.col, scale=self.scale)
        if k != 1:
            img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
        if a < 255:
            img = img.copy()
            img.set_alpha(a)
        surf.blit(img, (int(self.x - img.get_width() / 2 + jx), int(self.y - img.get_height() / 2 + jy)))
        if self.sub and t > 0.12:
            s = font.render(self.sub, self.sub_col)
            if a < 255:
                s = s.copy()
                s.set_alpha(a)
            surf.blit(s, (int(self.x - s.get_width() / 2), int(self.y + self.scale * 5 + 2)))


class Stamps:
    def __init__(self):
        self.items = []

    def add(self, *a, **k):
        st = Stamp(*a, **k)
        for old in self.items:
            if old.overlaps(st):
                old.fade_now()            # the new word takes the spot; the old one bows out
        self.items.append(st)
        return st

    def update(self, dt):
        self.items = [s for s in self.items if s.update(dt)]

    def draw(self, surf, font):
        for s in self.items:
            s.draw(surf, font)

    def clear(self):
        self.items.clear()


# -------------------------------------------------------------- juicy card
class CardAnim:
    """Motion state for one card on screen.

    The card glides to (tx, ty) on springs, lifts when hovered or active,
    tilts toward the cursor, flips with a horizontal squash, wobbles when
    picked up and shakes when it's powerful."""

    def __init__(self, x=0.0, y=0.0, face_up=True):
        self.x = Spring(x, k=180, d=17)
        self.y = Spring(y, k=180, d=17)
        self.lift = Spring(0.0, k=400, d=20)
        self.tilt = Spring(0.0, k=200, d=14)
        self.scale = Spring(1.0, k=420, d=16)
        self.flip_t = 1.0 if face_up else 0.0
        self.flip_to = self.flip_t
        self.flip_speed = 6.0
        self.on_flip = None
        self.power = 0.0
        self.t = random.random() * 10
        self.alpha = 255
        self.rng = random.Random()
        self.dim = 0.0

    def move(self, tx, ty, instant=False):
        self.x.target, self.y.target = tx, ty
        if instant:
            self.x.set(tx)
            self.y.set(ty)

    def flip(self, face_up=True, on_flip=None):
        self.flip_to = 1.0 if face_up else 0.0
        self.on_flip = on_flip

    def wobble(self, deg=10):
        self.tilt.kick(deg * 30)

    def bump(self, a=0.25):
        self.scale.kick(a * 30)

    def update(self, dt, mouse=None, hovered=False, lifted=0.0):
        self.t += dt
        self.x.update(dt)
        self.y.update(dt)
        self.lift.target = lifted + (3 if hovered else 0)
        self.lift.update(dt)
        tilt_target = 0.0
        if hovered and mouse is not None:
            tilt_target = max(-8, min(8, (mouse[0] - self.x.value) * 0.6))
        self.tilt.target = tilt_target
        self.tilt.update(dt)
        self.scale.update(dt)
        if self.flip_t != self.flip_to:
            before = self.flip_t
            self.flip_t += math.copysign(min(abs(self.flip_to - self.flip_t), self.flip_speed * dt),
                                         self.flip_to - self.flip_t)
            if (before - 0.5) * (self.flip_t - 0.5) <= 0 and self.on_flip:
                self.on_flip()
                self.on_flip = None

    @property
    def face_up(self):
        return self.flip_t >= 0.5

    @property
    def width_scale(self):
        """Horizontal squash during a flip (1 -> 0 -> 1)."""
        return max(0.05, abs(self.flip_t - 0.5) * 2)

    def pos(self):
        sx = sy = 0
        if self.power > 0:
            sx = self.rng.uniform(-self.power, self.power)
            sy = self.rng.uniform(-self.power, self.power)
        bob = math.sin(self.t * 2.2) * 0.8
        return self.x.value + sx, self.y.value - self.lift.value + sy + bob

    def draw(self, surf, face, back, anchor='center'):
        """Draw a card surface (face or back) with all the motion applied."""
        img = face if self.face_up else back
        w, h = img.get_size()
        ws = self.width_scale * self.scale.value
        hs = self.scale.value * (1.0 + (1 - self.width_scale) * 0.08)
        nw, nh = max(1, int(w * ws)), max(1, int(h * hs))
        if (nw, nh) != (w, h):
            img = pygame.transform.scale(img, (nw, nh))
        rot = self.tilt.value
        if abs(rot) > 0.6:
            img = pygame.transform.rotate(img, -rot)
        if self.alpha < 255:
            img = img.copy()
            img.set_alpha(self.alpha)
        x, y = self.pos()
        surf.blit(img, (int(x - img.get_width() / 2), int(y - img.get_height() / 2)))
        return x, y


# ----------------------------------------------------------------- effects
class Effect:
    """Something drawn in scene pixels that lives for a short while."""

    def __init__(self, dur):
        self.t = 0.0
        self.dur = dur

    @property
    def k(self):
        return min(1.0, self.t / self.dur)

    def update(self, dt):
        self.t += dt
        return self.t < self.dur

    def draw(self, surf, ox, oy):
        pass


class RingFX(Effect):
    """An expanding flat (isometric) ring with a white inner edge."""

    def __init__(self, x, y, r0, r1, dur, col, width=3, flat=0.5, core=True):
        super().__init__(dur)
        self.x, self.y, self.r0, self.r1 = x, y, r0, r1
        self.col, self.width, self.flat, self.core = col, width, flat, core

    def draw(self, surf, ox, oy):
        k = out_cubic(self.k)
        r = self.r0 + (self.r1 - self.r0) * k
        w = max(1, int(self.width * (1 - self.k) + 1))
        rect = pygame.Rect(0, 0, int(r * 2), int(r * 2 * self.flat))
        rect.center = (int(self.x - ox), int(self.y - oy))
        if rect.w > 2 and rect.h > 2:
            pygame.draw.ellipse(surf, self.col, rect, w)
            if self.core and w > 1:
                inner = rect.inflate(-w * 2, -w * 2 * self.flat)
                if inner.w > 2 and inner.h > 2:
                    pygame.draw.ellipse(surf, (255, 252, 244), inner, 1)


class ArcFX(Effect):
    """A slash: a crescent swept across an aim angle (screen space,
    flattened for the iso floor)."""

    def __init__(self, x, y, angle, spread, radius, dur, col, flat=0.6, full=False):
        super().__init__(dur)
        self.x, self.y, self.a, self.spread, self.r = x, y, angle, spread, radius
        self.col, self.flat, self.full = col, flat, full

    def draw(self, surf, ox, oy):
        k = self.k
        if self.full:
            a0, a1 = self.a, self.a + math.pi * 2 * out_cubic(min(1, k * 1.4))
        else:
            sweep = out_cubic(min(1.0, k * 1.6))
            a0 = self.a - self.spread / 2
            a1 = a0 + self.spread * sweep
        thick = self.r * 0.35 * (1 - k * 0.7)
        pts_o, pts_i = [], []
        n = 16
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            taper = math.sin(math.pi * i / n) if not self.full else 1.0
            ro = self.r
            ri = self.r - thick * taper - 1
            pts_o.append((self.x - ox + math.cos(a) * ro, self.y - oy + math.sin(a) * ro * self.flat))
            pts_i.append((self.x - ox + math.cos(a) * ri, self.y - oy + math.sin(a) * ri * self.flat))
        poly = pts_o + pts_i[::-1]
        if len(poly) >= 3:
            pygame.draw.polygon(surf, self.col, poly)
            pygame.draw.lines(surf, (255, 252, 244), False, pts_o, 1)


class BeamFX(Effect):
    def __init__(self, x0, y0, x1, y1, col, width=3, dur=0.12):
        super().__init__(dur)
        self.p0, self.p1 = (x0, y0), (x1, y1)
        self.col, self.width = col, width

    def draw(self, surf, ox, oy):
        w = max(1, int(self.width * (1 - self.k)))
        a = (self.p0[0] - ox, self.p0[1] - oy)
        b = (self.p1[0] - ox, self.p1[1] - oy)
        pygame.draw.line(surf, self.col, a, b, w + 2)
        pygame.draw.line(surf, (255, 252, 244), a, b, max(1, w - 1))


class LightningFX(Effect):
    def __init__(self, pts, col, dur=0.25):
        super().__init__(dur)
        self.col = col
        self.rng = random.Random()
        self.base = pts

    def draw(self, surf, ox, oy):
        if len(self.base) < 2:
            return
        pts = []
        for i in range(len(self.base) - 1):
            (x0, y0), (x1, y1) = self.base[i], self.base[i + 1]
            for s in range(4):
                t = s / 4
                j = 0 if s == 0 else 4
                pts.append((x0 + (x1 - x0) * t - ox + self.rng.uniform(-j, j),
                            y0 + (y1 - y0) * t - oy + self.rng.uniform(-j, j)))
        pts.append((self.base[-1][0] - ox, self.base[-1][1] - oy))
        if self.t < self.dur * 0.7 or int(self.t * 60) % 2:
            pygame.draw.lines(surf, self.col, False, pts, 3)
            pygame.draw.lines(surf, (255, 252, 244), False, pts, 1)


class AfterImage(Effect):
    def __init__(self, img, x, y, dur=0.25, alpha=160):
        super().__init__(dur)
        self.img, self.x, self.y, self.alpha = img, x, y, alpha

    def draw(self, surf, ox, oy):
        im = self.img.copy()
        im.set_alpha(int(self.alpha * (1 - self.k)))
        surf.blit(im, (int(self.x - ox - im.get_width() / 2), int(self.y - oy - im.get_height())))


class TrailFX(Effect):
    """A tapered streak between two points with a hot white core."""

    def __init__(self, x0, y0, x1, y1, col, width=6, dur=0.25):
        super().__init__(dur)
        self.a, self.b = (x0, y0), (x1, y1)
        self.col, self.width = col, width

    def draw(self, surf, ox, oy):
        k = 1 - self.k
        dx, dy = self.b[0] - self.a[0], self.b[1] - self.a[1]
        d = math.hypot(dx, dy) or 1
        nx, ny = -dy / d, dx / d
        w = self.width * k
        ax, ay = self.a[0] - ox, self.a[1] - oy
        bx, by = self.b[0] - ox, self.b[1] - oy
        poly = [(ax, ay), (bx + nx * w / 2, by + ny * w / 2), (bx - nx * w / 2, by - ny * w / 2)]
        pygame.draw.polygon(surf, self.col, poly)
        pygame.draw.line(surf, (255, 252, 244), (ax, ay), (bx, by), max(1, int(w / 3)))


class Effects:
    def __init__(self):
        self.items = []

    def add(self, fx):
        self.items.append(fx)
        return fx

    def update(self, dt):
        self.items = [f for f in self.items if f.update(dt)]

    def draw(self, surf, ox=0, oy=0):
        for f in self.items:
            f.draw(surf, ox, oy)

    def clear(self):
        self.items.clear()


# ------------------------------------------------------------- text motion
def wave_text(surf, font, text, x, y, col, t, amp=2.0, speed=6.0, scale=1, align='center', shadow=(10, 8, 14)):
    """Each letter bobs on a sine wave, like Balatro's title text."""
    w = font.width(text, scale)
    if align == 'center':
        x -= w // 2
    cx = x
    for i, ch in enumerate(str(text)):
        img = font.render(ch, col, shadow=shadow, scale=scale)
        dy = math.sin(t * speed + i * 0.6) * amp
        surf.blit(img, (int(cx), int(y + dy)))
        cx += 6 * scale
