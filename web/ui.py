"""ui.py - card faces, panels, animated buttons, the felt background,
the paw cursor and the in-run HUD."""
import math
import random

import pygame

import animations as A
import content as C
import engine as E

# HUD: the weapon names over the hole cards sit here (card tops reach y 197 when lifted)
HAND_LABEL_Y = E.H - 82

WHITE = (255, 252, 244)
PANEL_BG = (16, 24, 22)
PANEL_EDGE = (217, 180, 74)


# ------------------------------------------------------------------ panels
def panel(surf, rect, edge=PANEL_EDGE, bg=PANEL_BG, shadow=True, alpha=235):
    r = pygame.Rect(rect)
    if shadow:
        sh = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        sh.fill((0, 0, 0, 120))
        surf.blit(sh, (r.x + 2, r.y + 2))
    if alpha < 255:
        s = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        s.fill(bg + (alpha,))
        surf.blit(s, r.topleft)
    else:
        surf.fill(bg, r)
    pygame.draw.rect(surf, (8, 8, 12), r, 1)
    pygame.draw.rect(surf, edge, r.inflate(-2, -2), 1)


def bar(surf, rect, frac, col, bg=(30, 34, 40), edge=(8, 8, 12)):
    r = pygame.Rect(rect)
    surf.fill(edge, r)
    surf.fill(bg, r.inflate(-2, -2))
    w = int((r.w - 2) * max(0.0, min(1.0, frac)))
    if w > 0:
        surf.fill(col, (r.x + 1, r.y + 1, w, r.h - 2))
        hi = tuple(min(255, c + 50) for c in col)
        surf.fill(hi, (r.x + 1, r.y + 1, w, 1))


def keycap(surf, font, x, y, label, lit=False, pressed=False, pulse=0.0):
    w = max(9, font.width(label) + 5)
    r = pygame.Rect(int(x), int(y) + (1 if pressed else 0), w, 10)
    if not pressed:
        surf.fill((8, 8, 12), r.move(0, 1))
    col = (40, 44, 54)
    if pulse > 0:
        g = int(80 * pulse)
        col = (40, 44 + g, 54)
    surf.fill(col, r)
    pygame.draw.rect(surf, (8, 8, 12), r, 1)
    font.draw(surf, label, r.centerx, r.y + 2, C.GOLD if lit else (220, 216, 230), shadow=None, align='center')
    return w


def text_len(s):
    """Visible width in 6 px cells: '~s' pips count as one cell."""
    return len(s) - s.count('~')


def wrap(text, n):
    """Split text into lines of at most n visible cells."""
    lines, cur = [], ''
    for wd in text.split():
        if cur and text_len(cur) + 1 + text_len(wd) > n:
            lines.append(cur)
            cur = wd
        else:
            cur = (cur + ' ' + wd).strip()
    if cur:
        lines.append(cur)
    return lines


def heart(surf, font, x, y, on=True, gold=False):
    col = (255, 200, 90) if gold else ((229, 86, 109) if on else (60, 40, 56))
    g = font._pip('v', col)
    surf.blit(font._pip('v', (10, 8, 14)), (x + 1, y + 1))
    surf.blit(g, (x, y))


# ------------------------------------------------------------- card faces
class CardArt:
    """Draws and caches card faces at three sizes."""
    SIZES = {'s': (16, 22), 'm': (22, 30), 'l': (32, 44), 'xl': (44, 60)}

    def __init__(self, font):
        self.font = font
        self.cache = {}

    def face(self, card, size='m', dim=False, spent=False, glow=False):
        enh = getattr(card, 'enh', None)
        k = (card.rank, card.suit, card.wild, card.weapon_suit, size, dim, spent, glow, enh)
        if k in self.cache:
            return self.cache[k]
        w, h = self.SIZES[size]
        s = pygame.Surface((w + 2, h + 2), pygame.SRCALPHA)
        r = pygame.Rect(1, 1, w, h)
        base = (243, 235, 216) if not card.wild else (255, 240, 200)
        pygame.draw.rect(s, (10, 8, 14), r.inflate(2, 2), border_radius=3)
        pygame.draw.rect(s, base, r, border_radius=2)
        if glow:
            pygame.draw.rect(s, C.GOLD_HI, r.inflate(2, 2), 1, border_radius=3)
        font = self.font
        if card.wild:
            self._wild(s, r, size)
        else:
            col = C.CARD_SUIT_COL[card.suit]
            lab = card.label
            sc = 2 if size in ('l', 'xl') else 1
            font.draw(s, lab, r.x + 2, r.y + 2, col, shadow=None, scale=sc)
            if size == 's':
                font.small_pip(s, r.x + 2, r.y + 10, card.suit, col)
            else:
                font.small_pip(s, r.x + 2, r.y + 3 + 7 * sc + 1, card.suit, col)
                big = 2 if size == 'm' else 3 if size == 'l' else 4
                px = r.centerx - 7 * big // 2
                py = r.centery - 7 * big // 2 + (2 if size != 'm' else 3)
                font.big_pip(s, px, py, card.suit.lower(), col, big)
                font.small_pip(s, r.right - 7, r.bottom - 7, card.suit, col)
        if enh:
            self._enhance(s, r, size, enh)
        if dim or spent:
            ov = pygame.Surface(s.get_size(), pygame.SRCALPHA)
            ov.fill((10, 14, 18, 130 if dim else 170))
            s.blit(ov, (0, 0))
        if spent:
            pygame.draw.line(s, (229, 86, 109), (r.x + 3, r.y + 3), (r.right - 4, r.bottom - 4), 2)
            pygame.draw.line(s, (229, 86, 109), (r.right - 4, r.y + 3), (r.x + 3, r.bottom - 4), 2)
        self.cache[k] = s
        return s

    def _enhance(self, s, r, size, enh):
        """Enhanced cards wear a coloured rim and a mark in the bottom-left:
        gold a coin, glass a diagonal sheen, steel rivets, lucky a clover."""
        col = C.ENHANCEMENTS[enh][2]
        t = 1 if size == 's' else 2
        pygame.draw.rect(s, col, r, t, border_radius=2)
        x, y = r.x + 3, r.bottom - 3
        if enh == 'gold':
            pygame.draw.circle(s, (10, 8, 14), (x + 2, y - 2), 3)
            pygame.draw.circle(s, col, (x + 2, y - 2), 2)
        elif enh == 'glass':
            sheen = pygame.Surface(s.get_size(), pygame.SRCALPHA)
            for i in range(0, r.w + r.h, 7):
                pygame.draw.line(sheen, (200, 235, 255, 70), (r.x + i, r.y), (r.x + i - r.h, r.bottom), 2)
            s.blit(sheen, (0, 0))
        elif enh == 'steel':
            for px, py in ((r.x + 2, r.y + 2), (r.right - 3, r.y + 2), (r.x + 2, r.bottom - 3), (r.right - 3, r.bottom - 3)):
                pygame.draw.rect(s, (90, 96, 110), (px, py, 2, 2))
        elif enh == 'lucky':
            self.font.small_pip(s, x - 1, y - 6, 'C', (40, 150, 80))

    def _wild(self, s, r, size):
        font = self.font
        cols = [C.CARD_SUIT_COL[x] for x in 'SHDC']
        sc = 2 if size in ('l', 'xl') else 1
        font.draw(s, 'W', r.x + 2, r.y + 2, (200, 140, 30), shadow=None, scale=sc)
        cx, cy = r.centerx, r.centery
        off = 4 if size in ('s', 'm') else 7
        for (dx, dy), su in zip(((-off, -off), (off, -off), (-off, off), (off, off)), 'SHDC'):
            font.small_pip(s, cx + dx - 2, cy + dy - 2, su, C.CARD_SUIT_COL[su])
        if size != 's':
            font.draw(s, 'WILD', cx, r.bottom - 9, (200, 140, 30), shadow=None, align='center')

    def back(self, size='m'):
        k = ('back', size)
        if k in self.cache:
            return self.cache[k]
        w, h = self.SIZES[size]
        s = pygame.Surface((w + 2, h + 2), pygame.SRCALPHA)
        r = pygame.Rect(1, 1, w, h)
        pygame.draw.rect(s, (10, 8, 14), r.inflate(2, 2), border_radius=3)
        pygame.draw.rect(s, (180, 36, 56), r, border_radius=2)
        inner = r.inflate(-4, -4)
        pygame.draw.rect(s, (243, 235, 216), inner, 1)
        for yy in range(inner.y + 2, inner.bottom - 1, 4):
            for xx in range(inner.x + 2 + (yy // 4) % 2 * 2, inner.right - 1, 4):
                s.set_at((xx, yy), (230, 90, 110))
        self.cache[k] = s
        return s

    def slot(self, size='m'):
        k = ('slot', size)
        if k in self.cache:
            return self.cache[k]
        w, h = self.SIZES[size]
        s = pygame.Surface((w + 2, h + 2), pygame.SRCALPHA)
        for x in range(1, w + 1, 3):
            s.set_at((x, 1), (110, 120, 120))
            s.set_at((x, h), (110, 120, 120))
        for y in range(1, h + 1, 3):
            s.set_at((1, y), (110, 120, 120))
            s.set_at((w, y), (110, 120, 120))
        self.cache[k] = s
        return s


# ----------------------------------------------------------------- buttons
SHORT_WEAPON = {'S': 'SLASH', 'H': 'SHOT', 'D': 'WAVE', 'C': 'DASH'}
SPARK_COLS = [C.SUIT_COL[s] for s in 'SHDC']


class Button:
    """One shared set of animated states: idle (shine sweep), hover (lift,
    white-gold border, wiggling label), press (sink), release (pop past
    rest, flash, four-suit sparks), disabled (grey, flat)."""

    def __init__(self, rect, label, col=(200, 50, 70), sub=None, scale=1, enabled=True, key=None,
                 hold=0.0, shine=False, data=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.col = col
        self.sub = sub
        self.scale = scale
        self.enabled = enabled
        self.key = key
        self.hold = hold            # seconds to hold (fold)
        self.hold_t = 0.0
        self.lift = A.Spring(0.0, k=600, d=22)
        self.flash = 0.0
        self.pressed = False
        self.hover = False
        self.t = random.random() * 3
        self.shine = shine
        self.data = data
        self.wiggle = 0.0

    def update(self, dt, inp, ui_particles=None, focused=False, synth=None):
        """Returns True when activated."""
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        mx, my = inp.mouse
        was = self.hover
        self.hover = self.enabled and (self.rect.collidepoint(mx, my) and inp.last_device == 'kb' or focused)
        if self.hover and not was:
            self.wiggle = 0.25
            if synth:
                synth.play('hover', 0.25)
        self.wiggle = max(0.0, self.wiggle - dt)
        target = 0.0
        if not self.enabled:
            target = 0.0
        elif self.pressed:
            target = -3.0
        elif self.hover:
            target = 2.0
        self.lift.target = target
        self.lift.update(dt)
        fired = False
        if not self.enabled:
            self.pressed = False
            self.hold_t = 0.0
            return False
        mouse_down = pygame.mouse.get_pressed()[0] and self.rect.collidepoint(mx, my)
        key_down = (self.key and inp.held(self.key)) or (focused and inp.held('confirm'))
        if self.hold > 0:
            if mouse_down or key_down:
                self.pressed = True
                self.hold_t += dt
                if self.hold_t >= self.hold:
                    self.hold_t = 0.0
                    self.pressed = False
                    fired = True
            else:
                self.hold_t = 0.0
                self.pressed = False
        else:
            clicked = inp.mouse_clicked and self.rect.collidepoint(mx, my)
            if clicked or (self.key and inp.pressed(self.key)) or (focused and inp.pressed('confirm')):
                fired = True
            self.pressed = mouse_down or bool(key_down)
        if fired:
            self.lift.value = 3.0
            self.lift.vel = 120.0
            self.flash = 0.12
            if ui_particles is not None:
                cx, cy = self.rect.center
                for i in range(16):
                    a = i / 16 * math.pi * 2
                    sp = random.uniform(60, 140)
                    ui_particles.add(A.Particle(cx + math.cos(a) * self.rect.w / 2.4, cy + math.sin(a) * self.rect.h / 2.4,
                                                math.cos(a) * sp, math.sin(a) * sp * 0.6, random.uniform(0.2, 0.4),
                                                SPARK_COLS[i % 4], 2, 200, 2.0, None))
            if synth:
                synth.play('button', 0.5)
        return fired

    def draw(self, surf, font):
        r = self.rect.copy()
        lift = int(round(self.lift.value))
        if not self.enabled:
            surf.fill((50, 50, 56), r)
            pygame.draw.rect(surf, (30, 30, 36), r, 1)
            font.draw(surf, self.label, r.centerx, r.centery - 3 * self.scale - (3 if self.sub else 0),
                      (110, 110, 120), shadow=None, scale=self.scale, align='center')
            if self.sub:
                font.draw(surf, self.sub, r.centerx, r.bottom - 10, (100, 100, 110), shadow=None, align='center')
            return
        surf.fill((8, 8, 12), r.move(0, 3))
        r.y -= lift
        face = self.col
        if self.pressed:
            face = tuple(int(c * 0.75) for c in face)
        if self.flash > 0:
            face = tuple(min(255, c + 80) for c in face)
        surf.fill(face, r)
        hi = tuple(min(255, c + 40) for c in face)
        surf.fill(hi, (r.x + 1, r.y + 1, r.w - 2, 2))
        # shine sweep
        if self.shine:
            k = (self.t % 2.4) / 0.6
            if k < 1:
                x = r.x + int(k * (r.w + 20)) - 10
                for i in range(6):
                    xx = x + i
                    if r.x + 1 < xx < r.right - 1:
                        c = tuple(min(255, v + 60) for v in face)
                        pygame.draw.line(surf, c, (xx, r.y + 2), (xx - 6, r.bottom - 2))
        edge = (255, 236, 170) if self.hover else (217, 180, 74)
        pygame.draw.rect(surf, (8, 8, 12), r, 1)
        pygame.draw.rect(surf, edge, r.inflate(-2, -2), 2 if self.hover else 1)
        wig = math.sin(self.t * 40) * 1.5 if self.wiggle > 0 else 0
        ly = r.centery - (7 * self.scale) // 2 - (4 if self.sub else 0)
        font.draw(surf, self.label, r.centerx + wig, ly, WHITE, scale=self.scale, align='center')
        if self.sub:
            font.draw(surf, self.sub, r.centerx, r.bottom - 11, (243, 235, 216), align='center')
        if self.hold > 0 and self.hold_t > 0:
            # red outline fills around the button while held
            frac = self.hold_t / self.hold
            per = (r.w + r.h) * 2
            n = int(per * frac)
            pts = []
            for i in range(n):
                if i < r.w:
                    pts.append((r.x + i, r.y - 2))
                elif i < r.w + r.h:
                    pts.append((r.right + 1, r.y + i - r.w))
                elif i < 2 * r.w + r.h:
                    pts.append((r.right - (i - r.w - r.h), r.bottom + 1))
                else:
                    pts.append((r.x - 2, r.bottom - (i - 2 * r.w - r.h)))
            for p in pts:
                surf.fill((240, 60, 80), (p[0], p[1], 2, 2))


class Menu:
    """A list of buttons with keyboard / pad focus."""

    def __init__(self, buttons, columns=1, default=None):
        self.buttons = buttons
        self.focus = -1
        self.columns = columns
        self.default = default

    def update(self, dt, inp, parts=None, synth=None):
        if self.focus == -1 and self.default is not None and inp.pressed('confirm'):
            self.focus = self.default
            inp.last_device = 'nav'
        live = [i for i, b in enumerate(self.buttons) if b.enabled]
        if live:
            if inp.pressed('menu_down') or inp.pressed('menu_right'):
                self.focus = live[(live.index(self.focus) + 1) % len(live)] if self.focus in live else live[0]
                inp.last_device = 'pad' if inp.last_device == 'pad' else 'nav'
            elif inp.pressed('menu_up') or inp.pressed('menu_left'):
                self.focus = live[(live.index(self.focus) - 1) % len(live)] if self.focus in live else live[-1]
                inp.last_device = 'pad' if inp.last_device == 'pad' else 'nav'
        if inp.mouse_moved > 1.4:
            self.focus = -1
        hit = None
        for i, b in enumerate(self.buttons):
            if b.update(dt, inp, parts, focused=(i == self.focus and inp.last_device != 'kb'), synth=synth):
                hit = b
        return hit

    def draw(self, surf, font):
        for b in self.buttons:
            b.draw(surf, font)


# ------------------------------------------------------------------- felt
class Felt:
    """A living felt background: a slow liquid ripple in a few shades,
    with a faint diamond lattice and drifting chips."""

    def __init__(self, base=(14, 42, 34), hi=(26, 70, 54), accent=(40, 96, 72), dark=(8, 26, 20)):
        self.cols = [dark, base, hi, accent]
        self.t = 0.0
        self.small = pygame.Surface((60, 34))
        self.big = None
        self.frame = 0
        self.chips = [[random.uniform(0, E.W), random.uniform(0, E.H), random.uniform(4, 12), random.random() * 6]
                      for _ in range(10)]
        self.lattice = None
        self._render()

    _luts = {}       # colours -> 256-step ramp, shared by every felt
    _rads = {}       # size -> radial distance table

    def _tables(self):
        """Tables built once and shared: a 256-step colour ramp and the radial
        distances for every half-pixel offset, so _render only does lookups +
        one sin per pixel."""
        w, h = self.small.get_size()
        self._rw, self._rh = 4 * w + 1, 4 * h + 1
        key = tuple(self.cols)
        if key in Felt._luts and (w, h) in Felt._rads:
            self._lut, self._rad = Felt._luts[key], Felt._rads[(w, h)]
            return
        cols = self.cols
        lut = []
        for j in range(256):
            k = j / 255 * 3
            a = int(k)
            f = k - a
            c0 = cols[min(3, a)]
            c1 = cols[min(3, a + 1)]
            lut.append(bytes((int(c0[0] + (c1[0] - c0[0]) * f), int(c0[1] + (c1[1] - c0[1]) * f),
                              int(c0[2] + (c1[2] - c0[2]) * f))))
        self._lut = Felt._luts[key] = lut
        # rad[dy2][dx2]: distance * 0.35 for offsets in half pixels
        if (w, h) not in Felt._rads:
            Felt._rads[(w, h)] = [[math.hypot((dx2 - 2 * w) / 2, (dy2 - 2 * h) / 2) * 0.35
                                   for dx2 in range(self._rw)] for dy2 in range(self._rh)]
        self._rad = Felt._rads[(w, h)]

    def _render(self):
        if not hasattr(self, '_lut'):
            self._tables()
        t = self.t
        w, h = self.small.get_size()
        sin = math.sin
        lut = self._lut
        sx = [sin(x * 0.18 + t * 0.7) for x in range(w)]
        sd = [sin(d * 0.11 + t * 0.4) for d in range(w + h)]
        cx, cy = w / 2 + sin(t * 0.3) * 10, h / 2 + math.cos(t * 0.23) * 6
        hx, hy = int(round(cx * 2)), int(round(cy * 2))
        rad = self._rad
        tr = t * 0.9
        parts = []
        app = parts.append
        for y in range(h):
            syv = sin(y * 0.27 - t * 0.5) + 4.0
            row = rad[2 * y - hy + 2 * h]
            ox = 2 * w - hx
            for x in range(w):
                v = sx[x] + syv + sd[x + y] + sin(row[2 * x + ox] - tr)
                j = int(v * 31.875)
                app(lut[0 if j < 0 else 255 if j > 255 else j])
        small = pygame.image.frombuffer(b''.join(parts), (w, h), 'RGB').convert()
        self.big = pygame.transform.smoothscale(small, (E.W, E.H))

    def update(self, dt, motion=True):
        if not motion:
            return
        self.t += dt
        self.frame += 1
        if self.frame % 3 == 0:
            self._render()
        for c in self.chips:
            c[1] -= c[2] * dt
            c[0] += math.sin(self.t + c[3]) * 3 * dt
            if c[1] < -10:
                c[1] = E.H + 10
                c[0] = random.uniform(0, E.W)

    def draw(self, surf):
        surf.blit(self.big, (0, 0))
        if self.lattice is None:
            self.lattice = pygame.Surface((E.W, E.H), pygame.SRCALPHA)
            col = (255, 255, 255, 10)
            for i in range(-E.H * 2, E.W + E.H * 2, 24):
                pygame.draw.line(self.lattice, col, (i, 0), (i + E.H * 2, E.H))
                pygame.draw.line(self.lattice, col, (i, 0), (i - E.H * 2, E.H))
        surf.blit(self.lattice, (0, 0))
        for x, y, s, ph in self.chips:
            r = pygame.Rect(0, 0, 8, 4)
            r.center = (int(x), int(y))
            pygame.draw.ellipse(surf, tuple(min(255, c + 22) for c in self.cols[2]), r)
            pygame.draw.ellipse(surf, tuple(min(255, c + 40) for c in self.cols[3]), r, 1)


# ------------------------------------------------------------------ cursor
class Paw:
    """The mouse cursor: a chubby black kitty paw (Lucky's fur) with three
    pink toe beans. It squashes on click; in cute mode (the lobby) it also
    kneads its toes now and then."""

    SIZE = 19
    HOT = (9, 2)            # hotspot: top of the middle toe
    INK = (10, 8, 14)
    FUR = (40, 38, 52)
    FUR_SH = (25, 23, 33)
    FUR_HI = (72, 70, 92)
    HALO = (255, 240, 220, 70)
    BEAN = (236, 120, 150)
    BEAN_HI = (255, 190, 208)
    BEAN_PRESS = (255, 150, 178)
    # toe centres (x, y, radius), drawn left to right, then the palm pad
    TOES = ((4.4, 7.6, 2.3), (9.5, 4.8, 2.5), (14.6, 7.6, 2.3))
    PALM = (9.5, 13.1, 5.3, 4.1)

    def __init__(self):
        self.squash = A.Spring(0.0, k=500, d=20)
        self.cache = {}
        self.t = 0.0

    # ---- sprite baking
    def _sprite(self, lift, pressed):
        key = (lift, pressed)
        spr = self.cache.get(key)
        if spr is not None:
            return spr
        n = self.SIZE
        spr = pygame.Surface((n, n), pygame.SRCALPHA)
        shapes = []
        for i, (cx, cy, r) in enumerate(self.TOES):
            shapes.append(('c', cx, cy - lift[i], r, r))
        px, py, rx, ry = self.PALM
        shapes.append(('e', px, py, rx, ry))

        def inside(x, y, cx, cy, rx, ry, grow=0.0):
            dx = (x - cx) / (rx + grow)
            dy = (y - cy) / (ry + grow)
            return dx * dx + dy * dy <= 1.0

        bean = self.BEAN_PRESS if pressed else self.BEAN
        for y in range(n):
            for x in range(n):
                fx, fy = x + 0.5, y + 0.5
                col = None
                for kind, cx, cy, rx, ry in shapes:
                    if inside(fx, fy, cx, cy, rx, ry, 1.0):
                        col = self.INK
                    if inside(fx, fy, cx, cy, rx, ry):
                        # rim light top-left, shadow bottom-right, like Lucky
                        lean = (fx - cx) / rx * 0.5 + (fy - cy) / ry
                        col = self.FUR_SH if lean > 0.75 else self.FUR_HI if lean < -0.9 else self.FUR
                        if kind == 'c':
                            if inside(fx, fy, cx + 0.1, cy + 0.3, rx * 0.6, ry * 0.62):
                                col = bean
                        elif inside(fx, fy, cx, cy - 0.3, 2.3, 1.6) or \
                                inside(fx, fy, cx - 1.8, cy + 1.0, 1.4, 1.4) or \
                                inside(fx, fy, cx + 1.8, cy + 1.0, 1.4, 1.4) or \
                                inside(fx, fy, cx, cy + 1.3, 1.2, 1.2):
                            col = bean      # chubby three-lobed palm bean
                if col is not None:
                    spr.set_at((x, y), col)
        # a tiny shine on each bean
        for i, (cx, cy, r) in enumerate(self.TOES):
            spr.set_at((int(cx - 0.4), int(cy - lift[i])), self.BEAN_HI)
        spr.set_at((int(px - 1.0), int(py - 1.0)), self.BEAN_HI)
        spr.set_at((int(px), int(py - 1.0)), self.BEAN_HI)
        # faint warm halo so the black paw still reads on dark panels
        solid = [[spr.get_at((x, y)).a > 0 for x in range(n)] for y in range(n)]
        for y in range(n):
            for x in range(n):
                if solid[y][x]:
                    continue
                if any(0 <= x + dx < n and 0 <= y + dy < n and solid[y + dy][x + dx]
                       for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    spr.set_at((x, y), self.HALO)
        self.cache[key] = spr
        return spr

    # ---- update / draw
    def update(self, dt, inp):
        self.t += dt
        if inp.mouse_clicked:
            self.squash.value = 1.0
        self.squash.update(dt)

    def draw(self, surf, inp, cute=False):
        if inp.last_device != 'kb':
            return
        x, y = inp.mouse
        pressed = pygame.mouse.get_pressed()[0]
        lift = [0] * len(self.TOES)
        if cute and not pressed:
            # every few seconds the toes knead in a little wave
            k = (self.t % 3.2) - 2.6
            if k > 0:
                step = int(k / 0.1)
                if step < 2 * len(lift):
                    lift[step % len(lift)] = 1
        spr = self._sprite(tuple(lift), pressed)
        sq = max(0.0, min(1.0, self.squash.value))
        if pressed:
            sq = max(sq, 0.35)
        hx, hy = self.HOT
        if sq > 0.02:
            w = int(round(self.SIZE * (1 + 0.18 * sq)))
            h = max(8, int(round(self.SIZE * (1 - 0.22 * sq))))
            spr = pygame.transform.scale(spr, (w, h))
            hx = int(round(hx * w / self.SIZE))
            hy = int(round(hy * h / self.SIZE))
        surf.blit(spr, (x - hx, y - hy))


# --------------------------------------------------------------------- HUD
class HUD:
    """Everything on screen during a round. Owns the slot-machine tallies
    for chips and the pot, and the card animations."""

    def __init__(self, game, rs):
        self.g = game
        self.rs = rs
        font = game.engine.font
        self.font = font
        self.art = game.cards
        syn = game.engine.synth

        def tick(prog, direction):
            n = int(prog * 20)
            syn.play(f'tick{min(23, n)}' if direction > 0 else 'tickdown', 0.25)
        self.chips = A.Tally(int(rs.run.chips), 0.6, tick)
        self.pot = A.Tally(rs.stake, 0.5)
        self.mult_pop = A.Spring(0.0, k=500, d=14)
        self.combo_pop = A.Spring(0.0, k=500, d=14)
        self.chain_pop = A.Spring(0.0, k=500, d=14)
        self.pips_shake = 0.0
        self.armor_shake = 0.0
        self.armor_full = 0.0
        self.armor_pop = A.Spring(0.0, k=500, d=14)
        self.board_anims = []
        self.hole_anims = [A.CardAnim(E.W - 30, E.H + 40), A.CardAnim(E.W - 64, E.H + 40)]
        self.house_anims = [A.CardAnim(E.W // 2 + 6, -30, face_up=not rs.cold_deck),
                            A.CardAnim(E.W // 2 + 26, -30, face_up=False)]
        self.strip_open = 0.0
        self.t = 0.0
        self.meter_shown = 0.0
        self.sr_shown = 0.0
        self.chip_flash = 0.0
        self.warnings = []

    def update(self, dt):
        self.t += dt
        rs = self.rs
        self.chips.set(int(rs.run.chips))
        self.chips.update(dt)
        self.pot.set(rs.stake)
        self.pot.update(dt)
        self.mult_pop.update(dt)
        self.combo_pop.update(dt)
        self.chain_pop.update(dt)
        self.pips_shake = max(0.0, self.pips_shake - dt)
        self.armor_shake = max(0.0, self.armor_shake - dt)
        self.armor_full = max(0.0, self.armor_full - dt)
        self.armor_pop.update(dt)
        self.chip_flash = max(0.0, self.chip_flash - dt)
        inp = self.g.engine.input
        # hole cards: card 1 on the left (Z), card 2 on the right (C)
        p = rs.world.player if rs.world else None
        active = p.slot if p else 0
        for i, ca in enumerate(self.hole_anims):
            x = E.W - 62 if i == 0 else E.W - 24
            ca.move(x, E.H - 36)
            ca.power = 0.6 if (rs.hole[i] and rs.hole[i].power >= 12) else 0.0
            ca.update(dt, inp.mouse, False, lifted=10 if i == active else 0)
            ca.dim = 0.0 if i == active else 1.0
        for i, ca in enumerate(self.house_anims):
            ca.move(E.W // 2 + 2 + i * 20, 22)
            ca.update(dt)
        for i, ca in enumerate(self.board_anims):
            ca.move(316 + i * 31, 39)
            ca.update(dt)
        tgt = rs.meter_frac()
        self.meter_shown = E.damp(self.meter_shown, tgt, 10, dt)
        self.sr_shown = E.damp(self.sr_shown, rs.slowroll / rs.slowroll_max(), 10, dt)
        self.warnings = [w for w in self.warnings if w[2] > 0]
        for w in self.warnings:
            w[2] -= dt

    def deal_board(self, n_before, n_after):
        for i in range(n_before, n_after):
            ca = A.CardAnim(E.W // 2 + 30, 22, face_up=False)
            ca.flip(True, on_flip=lambda: self.g.engine.synth.play('flip', 0.6))
            ca.bump(0.4)
            self.board_anims.append(ca)

    def deal_hole(self, slot):
        ca = A.CardAnim(E.W - 62 + slot * 38, E.H + 40, face_up=False)
        ca.flip(True, on_flip=lambda: self.g.engine.synth.play('flip', 0.6))
        self.hole_anims[slot] = ca

    def warn(self, sx, sy):
        self.warnings.append([sx, sy, 0.8])

    def draw_armor(self, surf, rs, run, font, t):
        """Blue plates under the hearts. Empty plates fill with a dim sweep
        while the quiet timer runs, then click back in one by one."""
        n = max(1, run.max_armor)
        ax, ay, aw, ah = 9, 18, 44, 5
        gap = 2
        seg = (aw - gap * (n - 1)) / n
        sh = int(math.sin(t * 60) * 2) if self.armor_shake > 0 else 0
        lift = int(max(0.0, self.armor_pop.value) * 0.15)
        prog = min(1.0, rs.armor_quiet / C.ARMOR_REGEN_DELAY)
        for i in range(n):
            x = ax + int(i * (seg + gap)) + sh
            w = int(seg)
            y = ay - (lift if i == rs.armor - 1 else 0)
            pygame.draw.rect(surf, (10, 8, 14), (x - 1, y - 1, w + 2, ah + 2))
            if i < rs.armor:
                pygame.draw.rect(surf, (80, 160, 250), (x, y, w, ah))
                pygame.draw.line(surf, (200, 235, 255), (x, y), (x + w - 1, y))
            else:
                pygame.draw.rect(surf, (28, 34, 52), (x, y, w, ah))
                fw = int(w * prog)
                if fw > 0:
                    pygame.draw.rect(surf, (48, 78, 120), (x, y + 1, fw, ah - 1))
        if self.armor_full > 0 and int(self.armor_full * 20) % 2 == 0:
            pygame.draw.rect(surf, WHITE, (ax - 1, ay - 1, aw + 2, ah + 2), 1)
        col = (120, 200, 255) if rs.armor else ((150, 70, 80) if int(t * 4) % 2 else (90, 60, 70))
        font.draw(surf, 'ARMOR', ax + aw + 4, ay - 1, col)

    def draw(self, surf, slowroll=None):
        rs = self.rs
        run = rs.run
        font = self.font
        t = self.t
        # ---- top left: pips, multiplier, chips, pot, heat
        panel(surf, (4, 4, 124, 38))
        hx = 9
        sh = int(math.sin(t * 60) * 2) if self.pips_shake > 0 else 0
        for i in range(run.max_pips):
            heart(surf, font, hx + i * 9 + sh, 9, on=i < run.pips)
        for i in range(run.lives):
            heart(surf, font, hx + (run.max_pips + i) * 9 + 2, 9, gold=True)
        self.draw_armor(surf, rs, run, font, t)
        ms = 1 + max(-0.2, self.mult_pop.value * 0.05)
        img = font.render(f'X{run.streak:.1f}', C.GOLD_HI)
        if ms != 1:
            img = pygame.transform.scale(img, (int(img.get_width() * ms), int(img.get_height() * ms)))
        surf.blit(img, (122 - img.get_width(), 9 - (img.get_height() - 8) // 2))
        jx, jy = self.chips.jitter()
        cs = self.chips.scale
        img = font.render(f'~o{A.fmt(self.chips.value)}', C.GOLD_HI if self.chips.rolling else C.IVORY)
        if cs != 1:
            img = pygame.transform.scale(img, (int(img.get_width() * cs), int(img.get_height() * cs)))
        surf.blit(img, (9 + jx, 26 - (img.get_height() - 8) // 2 + jy))
        font.draw(surf, f'POT {A.fmt(self.pot.value)}', 122, 26, C.IVORY, align='right')
        # heat flames
        for i in range(C.HEAT_MAX):
            on = i < rs.heat
            fx = 130 + i * 7
            fy = 8
            col = (255, 140, 40) if on else (50, 40, 40)
            flick = int(math.sin(t * 20 + i) * 1) if on else 0
            pygame.draw.polygon(surf, (10, 8, 14), [(fx + 3, fy - 1 + flick), (fx + 7, fy + 7), (fx - 1, fy + 7)])
            pygame.draw.polygon(surf, col, [(fx + 3, fy + flick), (fx + 6, fy + 6), (fx, fy + 6)])
            if on:
                surf.fill((255, 230, 120), (fx + 2, fy + 3, 2, 3))
        if rs.heat:
            font.draw(surf, 'HEAT', 131, 18, (255, 160, 60))
        # ---- top centre: the House
        hx0 = E.W // 2 - 44
        panel(surf, (hx0, 4, 92, 36))
        font.draw(surf, 'HOUSE', hx0 + 6, 17, (229, 86, 109))
        for i, ca in enumerate(self.house_anims):
            c = rs.house[i] if i < len(rs.house) else None
            if c is None:
                continue
            show = i == 0 and not rs.cold_deck or rs.house_revealed or rs.reveal_t > 0
            ca.flip(show)
            pos = ca.draw(surf, self.art.face(c, 's'), self.art.back('s'))
            if i == 1 and not show and rs.skin == 'card_counter' and pos:
                # CARD COUNTER: the face-down card's colour shows through
                red = c.suit in 'HD'
                x, y = int(pos[0]), int(pos[1])
                pygame.draw.rect(surf, (10, 8, 14), (x - 4, y - 4, 8, 8))
                pygame.draw.rect(surf, (229, 60, 80) if red else (60, 60, 80), (x - 3, y - 3, 6, 6))
                pygame.draw.rect(surf, WHITE, (x - 3, y - 3, 6, 6), 1)
        if rs.reveal_t > 0:
            font.draw(surf, 'PEEK', hx0 + 46, 33, (255, 220, 120), align='center')
        elif rs.skin == 'card_counter' and not (rs.house_revealed or len(rs.house) < 2):
            red = rs.house[1].suit in 'HD'
            font.draw(surf, 'RED' if red else 'BLACK', hx0 + 66, 33, (240, 120, 130) if red else (190, 190, 205),
                      align='center')
        # ---- top right: the board + deal meter
        bx = 298
        panel(surf, (bx, 4, 178, 78))
        # TURN and RIVER nudged apart: centred on their cards they almost touch
        labels = [('FLOP', 316 + 31), ('TURN', 316 + 3 * 31 - 2), ('RIVER', 316 + 4 * 31 + 3)]
        for i, (name, x) in enumerate(labels):
            lit = rs.street > i
            font.draw(surf, name, x, 9, C.GOLD_HI if lit else (110, 120, 120), align='center')
        for i in range(5):
            x = 316 + i * 31
            if i < len(rs.board):
                ca = self.board_anims[i] if i < len(self.board_anims) else None
                spent = rs.board[i] in rs.spent
                glow = slowroll is not None and rs.board[i] not in rs.spent
                face = self.art.face(rs.board[i], 'm', spent=spent, glow=glow)
                if ca:
                    ca.draw(surf, face, self.art.back('m'))
                else:
                    surf.blit(face, (x - 12, 24))
            else:
                img = self.art.slot('m')
                surf.blit(img, (x - img.get_width() // 2, 39 - img.get_height() // 2))
        bar(surf, (bx + 8, 59, 162, 6), self.meter_shown, (95, 211, 141))
        nxt = rs.next_street_name()
        if nxt:
            left = max(0, int(math.ceil(rs.meter_left())))
            font.draw(surf, 'DEAL', bx + 8, 69, (180, 190, 190))
            font.draw(surf, f'{nxt} IN {left}', bx + 170, 69, C.IVORY, align='right')
        elif rs.phase == 'surge':
            font.draw(surf, 'FINAL SURGE', bx + 8, 69, (255, 140, 60))
            font.draw(surf, f'{max(0, rs.surge_t):.0f}S', bx + 170, 69, C.IVORY, align='right')
        elif rs.boss_round:
            font.draw(surf, 'BEAT THE BOSS', bx + 8, 69, (255, 140, 60))
        # ---- bottom right: hole cards
        p = rs.world.player
        active = p.slot
        order = [1, 0] if active == 0 else [0, 1]   # picked card drawn last (on top)
        for i in order:
            c = rs.hole[i]
            if c is None:
                continue
            ca = self.hole_anims[i]
            spent = c in rs.spent
            face = self.art.face(c, 'l', dim=(i != active and slowroll is None), spent=spent,
                                 glow=(slowroll is not None and not spent) or i == active)
            x, y = ca.draw(surf, face, self.art.back('l'))
            if rs.played(c) is not c:
                # NEON: this card is a wild in your poker hand
                tag = font.render('WILD', C.GOLD_HI)
                surf.fill((10, 8, 14), (int(x - tag.get_width() / 2 - 1), int(y + 12), tag.get_width() + 2, 9))
                surf.blit(tag, (int(x - tag.get_width() / 2), int(y + 13)))
            # cooldown sweep
            cd = p.cool[i]
            if cd > 0:
                full = C.card_cooldown(c.power)
                h = int(44 * cd / full)
                ov = pygame.Surface((34, h), pygame.SRCALPHA)
                ov.fill((0, 0, 0, 110))
                surf.blit(ov, (int(x - 17), int(y - 22 + 44 - h)))
            if i == active:
                pygame.draw.rect(surf, C.GOLD_HI, (int(x - 18), int(y - 23), 36, 47), 1)
        keycap(surf, font, E.W - 66, E.H - 11, 'Z', lit=active == 0)
        keycap(surf, font, E.W - 28, E.H - 11, 'C', lit=active == 1)
        for i in range(2):
            c = rs.hole[i]
            if c:
                m = rs.weapon_mods(i)
                tag = SHORT_WEAPON[c.weapon_suit]
                lvl = m['suit'] + (2 if m['rank'] else 0)
                x = E.W - 62 if i == 0 else E.W - 24
                # above the card even when it is picked and lifted
                font.draw(surf, tag, x, HAND_LABEL_Y, C.SUIT_COL[c.weapon_suit], align='center')
                if lvl:
                    font.draw(surf, '+' * min(4, lvl), x, HAND_LABEL_Y - 9, C.GOLD_HI, align='center')
        # live readout of what the board is doing for the picked card
        c = rs.hole[active]
        if c:
            m = rs.weapon_mods(active)
            tags = C.upgrade_tags(c.weapon_suit, m['suit'], m['rank'])
            if tags:
                for j, tg in enumerate(reversed(tags)):
                    font.draw(surf, tg, E.W - 6, HAND_LABEL_Y - 22 - j * 10,
                              C.GOLD_HI if j == 0 and m['rank'] else WHITE, align='right')
            elif rs.board and slowroll is None:
                font.draw(surf, 'NO BOARD MATCH', E.W - 6, HAND_LABEL_Y - 22, (150, 150, 160), align='right')
        # combo + chain
        if p.combo >= 2:
            k = 1 + max(-0.2, self.combo_pop.value * 0.05)
            col = (255, 220, 120) if p.combo < 5 else (255, 120 + int(math.sin(t * 20) * 60), 60)
            img = font.render(f'COMBO X{p.combo}', col)
            img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
            surf.blit(img, (E.W - 92 - img.get_width(), E.H - 14))
        if rs.chain >= 5:
            k = 1 + max(-0.2, self.chain_pop.value * 0.06)
            col = (255, 255, 255) if rs.chain < 25 else (255, 200, 80)
            img = font.render(f'{rs.chain} CHAIN', col, scale=2 if rs.chain >= 25 else 1)
            img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
            surf.blit(img, (E.W - 92 - img.get_width(), E.H - 28 - img.get_height() // 2))
        # hole-card redraw hint
        if rs.can_burn() and not (rs.world.boss and rs.world.boss.alive):
            keycap(surf, font, 142, E.H - 14, 'R')
            cost = rs.hole_redraw_cost()
            font.draw(surf, f'REDRAW CARDS ~o{cost}' if cost else 'REDRAW CARDS FREE', 154, E.H - 12,
                      (180, 180, 190) if cost else (95, 211, 141))
        # GHOST: the clock and the kills you still need
        if rs.ghost_t > 0:
            col = (170, 230, 255) if int(t * 6) % 2 or rs.ghost_t > 3 else (240, 120, 130)
            font.draw(surf, f'GHOST {rs.ghost_t:.1f}S  KILLS {rs.ghost_kills}/{C.GHOST_KILLS}', E.W / 2, 70, col,
                      scale=1, align='center')
        # ---- bottom left: best hand + slow roll strip
        if slowroll is None:
            panel(surf, (4, E.H - 32, 132, 28))
            best = rs.best_hand_name()
            font.draw(surf, best, 10, E.H - 26, C.GOLD_HI)
            ready = rs.slowroll >= rs.slowroll_max() and rs.street >= 1
            keycap(surf, font, 120, E.H - 28, 'Q', lit=ready, pulse=(math.sin(t * 8) * 0.5 + 0.5) if ready else 0)
            bar(surf, (10, E.H - 14, 120, 5), self.sr_shown, (95, 211, 141) if ready else (60, 140, 100))
        # gimmick readouts
        if rs.gimmick == 'blackjack':
            panel(surf, (E.W // 2 - 28, 44, 56, 14))
            col = C.GOLD_HI if rs.bj_total < 17 else (255, 140, 60)
            font.draw(surf, f'21: {rs.bj_total}', E.W // 2, 48, col, align='center')
        if rs.reels:
            rx = E.W // 2 - 30
            panel(surf, (rx, 44, 60, 22))
            for i, k in enumerate(rs.reels['show']):
                img = self.g.sprites.enemy[k][0]
                s = pygame.transform.scale(img, (max(1, img.get_width() * 14 // max(img.get_height(), 1)), 14))
                surf.blit(s, (rx + 10 + i * 18 - s.get_width() // 2 + 2, 47))
        # incoming group arrows
        for sx, sy, left in self.warnings:
            if int(left * 10) % 2 == 0:
                continue
            cx = min(E.W - 10, max(10, sx))
            cy = min(E.H - 10, max(10, sy))
            ang = math.atan2(sy - E.H / 2, sx - E.W / 2)
            pts = [(cx + math.cos(ang) * 7, cy + math.sin(ang) * 7),
                   (cx + math.cos(ang + 2.4) * 6, cy + math.sin(ang + 2.4) * 6),
                   (cx + math.cos(ang - 2.4) * 6, cy + math.sin(ang - 2.4) * 6)]
            pygame.draw.polygon(surf, (10, 8, 14), [(x + 1, y + 1) for x, y in pts])
            pygame.draw.polygon(surf, (240, 70, 90), pts)
        # boss bar
        b = rs.world.boss
        if b and b.alive:
            w = 196
            x0 = 152
            y0 = E.H - 16
            panel(surf, (x0 - 6, y0 - 12, w + 12, 26))
            name = b.royal['name'] if hasattr(b, 'royal') and (b.phase > 1 or b.is_house) else b.name
            if b.is_house and b.stage >= 4:
                name = 'THE HOUSE - ALL IN'
            font.draw(surf, name, x0, y0 - 8, C.SUIT_COL[b.suit])
            segs = 4
            frac = b.hp / b.max_hp
            for i in range(segs):
                sx0 = x0 + i * (w // segs)
                part = max(0.0, min(1.0, (frac - i / segs) * segs))
                bar(surf, (sx0 + 1, y0 + 2, w // segs - 2, 7), part, C.SUIT_COL[b.suit])
            font.draw(surf, f'WEAK ~{b.weak.lower()}', x0 + w, y0 - 8, C.IVORY, align='right')
            if b.open_t > 0 and int(t * 8) % 2 == 0:
                font.draw(surf, 'OPEN! FULL DAMAGE', E.W // 2, y0 - 24, C.GOLD_HI, align='center')
