"""engine.py - the generic game engine under House Edge.

Nothing in here knows about poker, cats or casinos. It owns:

  * the window, the 480x270 logical canvas and whole-number scaling
  * a fixed 60 Hz update loop with a global time scale and hit-stop
  * a stack-based state machine
  * the input action map (keyboard, mouse, gamepad) with hold timers
  * physics on an isometric heightmap: bodies, gravity, jumping, ledges,
    stairs, axis-by-axis collision, knockback and crowd separation
  * the isometric projection and a soft-follow camera
  * a spatial hash for fast neighbour queries
  * assets (images, sheets, flipped / white-flash variants)
  * a chunky 5x7 pixel font with a hard drop shadow
  * a tiny synthesizer that makes every sound effect at start-up
  * settings and the save file
  * the CRT finish (scanlines + vignette)
"""
import array
import asyncio
import base64
import glob
import hashlib
import json
import marshal
import math
import os
import random
import sys

import pygame

import animations as anim

# ---------------------------------------------------------------- constants
W, H = 480, 270          # logical resolution
FPS = 60
WEB_SCALE = 2           # the browser canvas is 960x540; the page scales it to fit
STEP = 1.0 / FPS
TILE_HW, TILE_HH, BLOCK_PX = 16, 8, 16   # half tile width / height, block height in px
GRAVITY = 49.4           # blocks per second^2 -> a 0.45 s jump peaking at 1.25 blocks
JUMP_V = 11.1            # blocks per second

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET_DIR = os.path.join(HERE, 'assets')


# ------------------------------------------------------------------- maths
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def approach(v, target, step):
    if v < target:
        return min(v + step, target)
    return max(v - step, target)


def damp(a, b, rate, dt):
    """Frame-rate independent exponential follow."""
    return b + (a - b) * math.exp(-rate * dt)


def length(x, y):
    return math.hypot(x, y)


def normalize(x, y):
    d = math.hypot(x, y)
    if d < 1e-9:
        return 0.0, 0.0
    return x / d, y / d


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def angle_diff(a, b):
    d = (b - a + math.pi) % (2 * math.pi) - math.pi
    return d


# ---------------------------------------------------------------- isometric
def iso(x, y, z=0.0, ox=0.0, oy=0.0):
    """World (tiles, blocks) -> scene pixels. z is the height in blocks."""
    return ox + (x - y) * TILE_HW, oy + (x + y) * TILE_HH - z * BLOCK_PX


def screen_dir_to_world(sdx, sdy):
    """A direction on the screen -> the world vector that moves that way."""
    a = sdx / TILE_HW
    b = sdy / TILE_HH
    return (a + b) / 2.0, (b - a) / 2.0


def world_dir_to_screen(wx, wy):
    return (wx - wy) * TILE_HW, (wx + wy) * TILE_HH


def screen_to_world(sx, sy, z=0.0, ox=0.0, oy=0.0):
    a = (sx - ox) / TILE_HW
    b = (sy - oy + z * BLOCK_PX) / TILE_HH
    return (a + b) / 2.0, (b - a) / 2.0


def tile_of(v):
    return int(math.floor(v + 0.5))


# ------------------------------------------------------------- persistence
# ------------------------------------------------------------------ the browser build
# Under pygbag the game runs in a web page (sys.platform is 'emscripten'). Files
# written there live only until the page closes, so the few that matter are
# mirrored into the browser's localStorage and put back on the next visit.
WEB = sys.platform == 'emscripten'
WEB_FILES = ('save.json', 'settings.json', 'run_save.pkl')
WEB_KEY = 'houseedge/'
_restored = []


def _web_storage():
    try:
        import platform                     # pygbag's platform module reaches the page
        return platform.window.localStorage
    except Exception:                       # noqa: BLE001 - any failure: just don't persist
        return None


def web_restore(d):
    """Put the saved files back from localStorage (once per visit)."""
    if not WEB or _restored:
        return
    _restored.append(True)
    store = _web_storage()
    if store is None:
        return
    for name in WEB_FILES:
        try:
            v = store.getItem(WEB_KEY + name)
            if v:
                with open(os.path.join(d, name), 'wb') as fh:
                    fh.write(base64.b64decode(str(v)))
        except Exception:                   # noqa: BLE001
            pass


def web_persist(path):
    """After a save file changes (or is deleted), copy it into localStorage."""
    if not WEB or os.path.basename(path) not in WEB_FILES:
        return
    store = _web_storage()
    if store is None:
        return
    key = WEB_KEY + os.path.basename(path)
    try:
        if os.path.exists(path):
            with open(path, 'rb') as fh:
                store.setItem(key, base64.b64encode(fh.read()).decode('ascii'))
        else:
            store.removeItem(key)
    except Exception:                       # noqa: BLE001
        pass


def data_dir():
    base = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    d = os.path.join(base, 'HouseEdge')
    os.makedirs(d, exist_ok=True)
    web_restore(d)
    return d


class SaveFile:
    """A JSON dict in the user's data folder, merged over defaults."""

    def __init__(self, name, defaults):
        self.path = os.path.join(data_dir(), name)
        self.data = json.loads(json.dumps(defaults))
        try:
            with open(self.path) as fh:
                loaded = json.load(fh)
            self._merge(self.data, loaded)
        except (OSError, ValueError):
            pass

    def _merge(self, base, new):
        for k, v in new.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                self._merge(base[k], v)
            else:
                base[k] = v

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v

    def get(self, k, default=None):
        return self.data.get(k, default)

    def save(self):
        tmp = self.path + '.tmp'
        with open(tmp, 'w') as fh:
            json.dump(self.data, fh, indent=1)
        os.replace(tmp, self.path)
        web_persist(self.path)


DEFAULT_SETTINGS = {
    'shake': 1.0,          # 0..1 screen-shake strength
    'hitstop': True,
    'crt': True,
    'bg_motion': True,
    'high_contrast': False,
    'volume': 0.7,         # sound effects
    'music': 0.75,         # music, on its own (0 is off)
    'fullscreen': False,
    'scaling': 'fill',     # 'fill': fill the window (sharp bilinear); 'sharp': whole-number scale, letterboxed
    'window': None,        # last windowed size [w, h], restored next launch
}

# window limits: never smaller than one game pixel per screen pixel, never wider
# than ultrawide or narrower than 5:4 (the picture is letterboxed inside either way)
MIN_ASPECT, MAX_ASPECT = 1.25, 2.4

# GPU window: with vsync the display paces frames; VSYNC_CAP only guards a driver
# that ignores vsync, and a frame within VSYNC_SNAP seconds of a game step counts as one
VSYNC_CAP = 240
VSYNC_SNAP = 0.0015
WINDOW_EVENTS = {pygame.QUIT, pygame.WINDOWCLOSE, pygame.WINDOWMAXIMIZED, pygame.WINDOWRESTORED,
                 pygame.WINDOWSIZECHANGED, pygame.VIDEORESIZE, pygame.WINDOWFOCUSLOST}
# a scene change (Engine.reset) dissolves the old screen into the new one through a dip to dark
TRANSITION_TIME = 0.3
TRANSITION_DIP = 150             # how dark the dip gets at its middle (0-255)


def clamp_window(w, h, desktop=None):
    """A window size inside the limits, as close to (w, h) as it can be."""
    w, h = max(W, int(w)), max(H, int(h))
    if desktop:
        w, h = min(w, max(W, desktop[0])), min(h, max(H, desktop[1]))
    if w / h > MAX_ASPECT:
        w = max(W, int(h * MAX_ASPECT))
    elif w / h < MIN_ASPECT:
        h = max(H, int(w / MIN_ASPECT))
    return w, h


# ------------------------------------------------------------------ input
class Input:
    """Named actions bound to keys, mouse buttons and gamepad buttons/axes.

    pressed(a) is true for the first fixed step after the press,
    released(a) likewise, held(a) while down and hold_time(a) counts
    how long it has been down (real seconds).
    """
    DEADZONE = 0.3

    def __init__(self):
        self.bind = {}
        self.down = set()
        self._pressed = set()
        self._released = set()
        self.hold = {}
        self.mouse = (W // 2, H // 2)
        self.mouse_moved = 0.0
        self.mouse_clicked = False
        self.pad = None
        self.last_device = 'kb'
        self.typed = []
        pygame.joystick.init()
        self._refresh_pads()

    def _refresh_pads(self):
        if pygame.joystick.get_count() > 0:
            try:
                self.pad = pygame.joystick.Joystick(0)
                self.pad.init()
            except pygame.error:
                self.pad = None
        else:
            self.pad = None

    def map(self, action, *bindings):
        self.bind[action] = list(bindings)

    def _actions_for(self, kind, code):
        for a, bl in self.bind.items():
            for b in bl:
                if b[0] == kind and b[1] == code:
                    yield a

    def _press(self, a):
        if a not in self.down:
            self.down.add(a)
            self._pressed.add(a)
            self.hold[a] = 0.0

    def _release(self, a):
        if a in self.down:
            self.down.discard(a)
            self._released.add(a)

    def handle(self, e, to_logical):
        if e.type == pygame.KEYDOWN:
            self.last_device = 'kb'
            for a in self._actions_for('key', e.key):
                self._press(a)
            if e.unicode:
                self.typed.append(e.unicode)
        elif e.type == pygame.KEYUP:
            for a in self._actions_for('key', e.key):
                self._release(a)
        elif e.type == pygame.MOUSEMOTION:
            self.mouse = to_logical(e.pos)
            self.mouse_moved = 1.5
            self.last_device = 'kb'
        elif e.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = to_logical(e.pos)
            self.last_device = 'kb'
            if e.button == 1:
                self.mouse_clicked = True
            for a in self._actions_for('mouse', e.button):
                self._press(a)
        elif e.type == pygame.MOUSEBUTTONUP:
            for a in self._actions_for('mouse', e.button):
                self._release(a)
        elif e.type == pygame.JOYBUTTONDOWN:
            self.last_device = 'pad'
            for a in self._actions_for('pad', e.button):
                self._press(a)
        elif e.type == pygame.JOYBUTTONUP:
            for a in self._actions_for('pad', e.button):
                self._release(a)
        elif e.type == pygame.JOYHATMOTION:
            self.last_device = 'pad'
            hx, hy = e.value
            for name, on in (('hat_left', hx < 0), ('hat_right', hx > 0),
                             ('hat_up', hy > 0), ('hat_down', hy < 0)):
                for a in self._actions_for('hat', name):
                    (self._press if on else self._release)(a)
        elif e.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
            self._refresh_pads()

    def poll_axes(self):
        if not self.pad:
            return
        try:
            n = self.pad.get_numaxes()
        except pygame.error:
            return
        for a, bl in self.bind.items():
            for b in bl:
                if b[0] == 'axis' and b[1] < n:
                    v = self.pad.get_axis(b[1]) * b[2]
                    if v > 0.5:
                        self._press(a)
                        self.last_device = 'pad'
                    elif a in self.down and v < 0.3 and not self._other_binding_down(a, b):
                        self._release(a)

    def _other_binding_down(self, action, skip):
        keys = pygame.key.get_pressed()
        mouse = pygame.mouse.get_pressed(5)
        for b in self.bind[action]:
            if b is skip:
                continue
            if b[0] == 'key' and keys[b[1]]:
                return True
            if b[0] == 'mouse' and 1 <= b[1] <= 5 and mouse[b[1] - 1]:
                return True
        return False

    def tick(self, rdt):
        for a in self.down:
            self.hold[a] = self.hold.get(a, 0.0) + rdt
        self.mouse_moved = max(0.0, self.mouse_moved - rdt)

    def end_step(self):
        self._pressed.clear()
        self._released.clear()
        self.mouse_clicked = False
        self.typed.clear()

    def pressed(self, a):
        return a in self._pressed

    def released(self, a):
        return a in self._released

    def held(self, a):
        return a in self.down

    def hold_time(self, a):
        return self.hold.get(a, 0.0) if a in self.down else 0.0

    def consume(self, a):
        self._pressed.discard(a)

    def stick(self, ax, ay):
        if not self.pad:
            return 0.0, 0.0
        try:
            x, y = self.pad.get_axis(ax), self.pad.get_axis(ay)
        except pygame.error:
            return 0.0, 0.0
        if math.hypot(x, y) < self.DEADZONE:
            return 0.0, 0.0
        return x, y

    def move_vector(self):
        """Screen-space move direction, length 0..1."""
        x = (1 if self.held('right') else 0) - (1 if self.held('left') else 0)
        y = (1 if self.held('down') else 0) - (1 if self.held('up') else 0)
        if x or y:
            return normalize(x, y)
        sx, sy = self.stick(0, 1)
        if sx or sy:
            self.last_device = 'pad'
            m = min(1.0, math.hypot(sx, sy))
            nx, ny = normalize(sx, sy)
            return nx * m, ny * m
        return 0.0, 0.0

    def aim_vector(self, from_xy):
        """Screen-space aim direction from a point on the logical screen.
        Right stick > arrow keys > mouse. None if there's no aim input."""
        sx, sy = self.stick(2, 3)
        if sx or sy:
            return normalize(sx, sy)
        x = (1 if self.held('aim_right') else 0) - (1 if self.held('aim_left') else 0)
        y = (1 if self.held('aim_down') else 0) - (1 if self.held('aim_up') else 0)
        if x or y:
            return normalize(x, y)
        if self.last_device == 'kb':
            dx, dy = self.mouse[0] - from_xy[0], self.mouse[1] - from_xy[1]
            if math.hypot(dx, dy) > 2:
                return normalize(dx, dy)
        return None


def default_bindings(inp):
    K = pygame
    inp.map('up', ('key', K.K_w))
    inp.map('down', ('key', K.K_s))
    inp.map('left', ('key', K.K_a))
    inp.map('right', ('key', K.K_d))
    inp.map('aim_up', ('key', K.K_UP))
    inp.map('aim_down', ('key', K.K_DOWN))
    inp.map('aim_left', ('key', K.K_LEFT))
    inp.map('aim_right', ('key', K.K_RIGHT))
    inp.map('jump', ('key', K.K_SPACE), ('pad', 0))
    inp.map('dodge', ('key', K.K_LSHIFT), ('key', K.K_RSHIFT), ('pad', 5))
    # Z / C pick which hole card is in your paw; it stays picked until you
    # switch. The picked card fires while X / left click is held.
    inp.map('card1', ('key', K.K_z), ('pad', 2))
    inp.map('card2', ('key', K.K_c), ('pad', 3))
    inp.map('swap', ('mouse', 3))
    inp.map('attack', ('key', K.K_x), ('mouse', 1), ('axis', 5, 1.0))
    inp.map('slowroll', ('key', K.K_q), ('mouse', 2), ('pad', 1))
    inp.map('fold', ('key', K.K_g), ('pad', 4))
    inp.map('burn', ('key', K.K_r), ('axis', 4, 1.0))
    inp.map('hand1', ('key', K.K_1))
    inp.map('hand2', ('key', K.K_2))
    inp.map('hand3', ('key', K.K_3))
    inp.map('hand4', ('key', K.K_4))
    inp.map('confirm', ('key', K.K_RETURN), ('key', K.K_KP_ENTER), ('pad', 0))
    inp.map('back', ('key', K.K_ESCAPE), ('pad', 1))
    inp.map('pause', ('key', K.K_ESCAPE), ('pad', 7))
    inp.map('menu_up', ('key', K.K_UP), ('key', K.K_w), ('hat', 'hat_up'))
    inp.map('menu_down', ('key', K.K_DOWN), ('key', K.K_s), ('hat', 'hat_down'))
    inp.map('menu_left', ('key', K.K_LEFT), ('key', K.K_a), ('hat', 'hat_left'))
    inp.map('menu_right', ('key', K.K_RIGHT), ('key', K.K_d), ('hat', 'hat_right'))
    inp.map('fullscreen', ('key', K.K_F11))
    inp.map('crt', ('key', K.K_F10))


# ------------------------------------------------------------------ assets
class Assets:
    """Loads and caches images, cut sheets and derived variants."""

    def __init__(self, root=ASSET_DIR):
        self.root = root
        self._img = {}
        self._derived = {}

    def path(self, *p):
        return os.path.join(self.root, *p)

    def image(self, *p):
        key = os.path.join(*p)
        if key not in self._img:
            surf = pygame.image.load(self.path(*p))
            self._img[key] = surf.convert_alpha() if surf.get_alpha() is not None or \
                surf.get_bitsize() == 32 else surf.convert()
        return self._img[key]

    def json(self, *p):
        with open(self.path(*p)) as fh:
            return json.load(fh)

    def text(self, *p):
        with open(self.path(*p)) as fh:
            return fh.read()

    def sheet(self, p, fw, fh):
        """Cut a sheet into rows of frames: sheet[row][col]."""
        img = self.image(p)
        rows = []
        for y in range(img.get_height() // fh):
            row = []
            for x in range(img.get_width() // fw):
                row.append(img.subsurface((x * fw, y * fh, fw, fh)).copy())
            rows.append(row)
        return rows

    def flipped(self, surf):
        k = ('flip', id(surf))
        if k not in self._derived:
            self._derived[k] = (pygame.transform.flip(surf, True, False), surf)
        return self._derived[k][0]

    def white(self, surf, color=(255, 252, 244)):
        """Solid silhouette of a sprite, for hit flashes."""
        k = ('white', id(surf), color)
        if k not in self._derived:
            s = surf.copy()
            s.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            s.fill(color + (0,), special_flags=pygame.BLEND_RGBA_ADD)
            self._derived[k] = (s, surf)
        return self._derived[k][0]

    def tinted(self, surf, color, amount):
        k = ('tint', id(surf), color, round(amount, 2))
        if k not in self._derived:
            s = surf.copy()
            ov = self.white(surf, color).copy()
            ov.set_alpha(int(255 * amount))
            s.blit(ov, (0, 0))
            self._derived[k] = (s, surf)
        return self._derived[k][0]

    def outlined(self, surf, color, thick=1):
        k = ('outline', id(surf), color, thick)
        if k not in self._derived:
            w, h = surf.get_size()
            out = pygame.Surface((w + thick * 2, h + thick * 2), pygame.SRCALPHA)
            sil = self.white(surf, color)
            for dx in range(-thick, thick + 1):
                for dy in range(-thick, thick + 1):
                    if dx or dy:
                        out.blit(sil, (thick + dx, thick + dy))
            out.blit(surf, (thick, thick))
            self._derived[k] = (out, surf)
        return self._derived[k][0]

    def scaled(self, surf, sx, sy=None):
        sy = sx if sy is None else sy
        k = ('scale', id(surf), sx, sy)
        if k not in self._derived:
            w, h = surf.get_size()
            self._derived[k] = (pygame.transform.scale(surf, (max(1, int(w * sx)), max(1, int(h * sy)))), surf)
        return self._derived[k][0]


# ------------------------------------------------------------- pixel font
GLYPHS = {
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'B': ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    'C': ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    'D': ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'G': ["01111", "10000", "10000", "10011", "10001", "10001", "01111"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    'J': ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    'K': ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'M': ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'P': ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    'Q': ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'U': ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    'V': ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    'W': ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    'X': ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    'Y': ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    'Z': ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    '0': ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    '1': ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    '2': ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    '3': ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    '4': ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    '5': ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    '6': ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    '7': ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    '8': ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    '9': ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    ' ': ["00000"] * 7,
    ':': ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    '.': ["00000", "00000", "00000", "00000", "00000", "00100", "00100"],
    ',': ["00000", "00000", "00000", "00000", "00100", "00100", "01000"],
    '-': ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    '+': ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    '/': ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    '!': ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '?': ["01110", "10001", "00001", "00110", "00100", "00000", "00100"],
    '%': ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    '>': ["01000", "00100", "00010", "00001", "00010", "00100", "01000"],
    '<': ["00010", "00100", "01000", "10000", "01000", "00100", "00010"],
    '(': ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ')': ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    '=': ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    '*': ["00000", "10101", "01110", "11111", "01110", "10101", "00000"],
    "'": ["00100", "00100", "01000", "00000", "00000", "00000", "00000"],
    '"': ["01010", "01010", "10100", "00000", "00000", "00000", "00000"],
    '&': ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    '#': ["01010", "11111", "01010", "01010", "01010", "11111", "01010"],
    '_': ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
}
# suit pips use lowercase letters so they can sit inside strings: "A{s}" etc.
PIPS = {
    's': ["0001000", "0011100", "0111110", "1111111", "1111111", "0010100", "0111110"],
    'h': ["0110110", "1111111", "1111111", "1111111", "0111110", "0011100", "0001000"],
    'd': ["0001000", "0011100", "0111110", "1111111", "0111110", "0011100", "0001000"],
    'c': ["0011100", "0011100", "1101011", "1111111", "1101011", "0001000", "0011100"],
    'o': ["0011100", "0111110", "1101011", "1110111", "1101011", "0111110", "0011100"],  # chip
    'v': ["0110110", "1111111", "1111111", "1111111", "0111110", "0011100", "0001000"],  # heart icon
}
SMALL_PIPS = {
    'S': ["00100", "01110", "11111", "11111", "00100"],
    'H': ["01010", "11111", "11111", "01110", "00100"],
    'D': ["00100", "01110", "11111", "01110", "00100"],
    'C': ["01110", "01110", "11111", "11111", "00100"],
}

INK = (10, 8, 14)


class PixelFont:
    """5x7 glyphs on a 6 px grid, hard 1 px drop shadow, cached surfaces.

    Inside strings, '~s' '~h' '~d' '~c' draw a suit pip in its suit colour,
    '~o' a gold chip and '~v' a heart.
    """
    PIP_COL = {'s': (111, 168, 220), 'h': (229, 86, 109), 'd': (244, 185, 66),
               'c': (95, 211, 141), 'o': (217, 180, 74), 'v': (229, 86, 109)}

    def __init__(self):
        self.cache = {}
        self.glyph_cache = {}

    def _glyph(self, ch, color):
        k = (ch, color)
        if k in self.glyph_cache:
            return self.glyph_cache[k]
        rows = GLYPHS.get(ch, GLYPHS[' '])
        g = pygame.Surface((len(rows[0]), 7), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, bit in enumerate(row):
                if bit == '1':
                    g.set_at((x, y), color)
        self.glyph_cache[k] = g
        return g

    def _pip(self, ch, color):
        k = ('pip', ch, color)
        if k in self.glyph_cache:
            return self.glyph_cache[k]
        rows = PIPS[ch]
        g = pygame.Surface((7, 7), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, bit in enumerate(row):
                if bit == '1':
                    g.set_at((x, y), color)
        self.glyph_cache[k] = g
        return g

    def _tokens(self, s):
        s = str(s)
        i = 0
        while i < len(s):
            if s[i] == '~' and i + 1 < len(s) and s[i + 1] in PIPS:
                yield ('pip', s[i + 1])
                i += 2
            else:
                yield ('ch', s[i].upper())
                i += 1

    def width(self, s, scale=1):
        w = 0
        for kind, c in self._tokens(s):
            w += 8 if kind == 'pip' else 6
        return max(0, w - 1) * scale

    def height(self, scale=1):
        return 7 * scale

    def render(self, s, color=(243, 235, 216), shadow=INK, scale=1, spacing=0):
        key = (str(s), color, shadow, scale, spacing)
        if key in self.cache:
            return self.cache[key]
        toks = list(self._tokens(s))
        w = sum(8 if k == 'pip' else 6 + spacing for k, _ in toks)
        base = pygame.Surface((max(1, w + 1), 8), pygame.SRCALPHA)
        for pass_col, off in ((shadow, 1), (color, 0)):
            if pass_col is None:
                continue
            x = 0
            for kind, c in toks:
                if kind == 'pip':
                    col = pass_col if pass_col == shadow else self.PIP_COL[c]
                    base.blit(self._pip(c, col), (x + off, off))
                    x += 8
                else:
                    base.blit(self._glyph(c, pass_col), (x + off, off))
                    x += 6 + spacing
        if scale != 1:
            base = pygame.transform.scale(base, (base.get_width() * scale, base.get_height() * scale))
        if len(self.cache) > 3000:
            self.cache.clear()
        self.cache[key] = base
        return base

    def draw(self, surf, s, x, y, color=(243, 235, 216), shadow=INK, scale=1, align='left', spacing=0):
        img = self.render(s, color, shadow, scale, spacing)
        if align == 'center':
            x -= img.get_width() // 2
        elif align == 'right':
            x -= img.get_width()
        surf.blit(img, (int(x), int(y)))
        return img.get_width()

    def small_pip(self, surf, x, y, suit, color):
        for j, row in enumerate(SMALL_PIPS[suit]):
            for i, bit in enumerate(row):
                if bit == '1':
                    surf.set_at((int(x) + i, int(y) + j), color)

    def big_pip(self, surf, x, y, suit, color, scale=1):
        g = self._pip(suit.lower(), color)
        if scale != 1:
            g = pygame.transform.scale(g, (7 * scale, 7 * scale))
        surf.blit(g, (int(x), int(y)))


# ------------------------------------------------------------------- audio
SR = 22050
MUSIC_LEVEL = 0.35       # music sits under the effects


class Synth:
    """Generates every sound effect at start-up from simple waves, so the
    only audio file is the optional music track. All sounds are mono 16-bit."""

    @classmethod
    def silent(cls):
        """A synth that plays nothing (no audio device, or the browser build)."""
        s = cls.__new__(cls)
        s.ok = False
        s.sounds = {}
        s.volume = s.music_vol = 0.0
        s.music = None
        return s

    def __init__(self, volume=0.7, music=0.75):
        self.music_vol = music
        init = pygame.mixer.get_init()
        self.ok = init is not None
        # SDL may hand us a different rate or stereo: synthesize for what we got
        self.sr = init[0] if init else SR
        self.channels = init[2] if init else 1
        self.sounds = {}
        self.volume = volume
        self.rng = random.Random(7)
        self._raw = None              # while building a cache: name -> PCM bytes
        self.music = None             # a Sound, 'stream' (mixer.music) or None
        self._track = None
        self._music_mult = 1.0
        if self.ok:
            pygame.mixer.set_num_channels(32)

    # -- building blocks -------------------------------------------------
    def _pcm(self, samples, vol=1.0):
        a = array.array('h', (int(clamp(s * vol, -1.0, 1.0) * 32000) for s in samples))
        if self.channels > 1:
            st = array.array('h', bytes(len(a) * 2 * self.channels))
            for c in range(self.channels):
                st[c::self.channels] = a
            a = st
        return a.tobytes()

    def _buf(self, samples, vol=1.0):
        return pygame.mixer.Sound(buffer=self._pcm(samples, vol))

    def _env(self, i, n, attack, release):
        t = i / self.sr
        dur = n / self.sr
        e = 1.0
        if attack > 0 and t < attack:
            e = t / attack
        if release > 0:
            e *= max(0.0, 1.0 - max(0.0, t - (dur - release)) / release) if t > dur - release else 1.0
        return e

    def tone(self, freq, dur, wave='sine', vol=0.5, attack=0.003, decay=None, slide=0.0, vib=0.0):
        n = int(self.sr * dur)
        out = []
        ph = 0.0
        decay = dur if decay is None else decay
        for i in range(n):
            t = i / self.sr
            f = freq * (1.0 + slide * t / dur) + (math.sin(t * 30) * vib * freq if vib else 0)
            ph += f / self.sr
            p = ph % 1.0
            if wave == 'sine':
                s = math.sin(ph * 2 * math.pi)
            elif wave == 'square':
                s = 1.0 if p < 0.5 else -1.0
            elif wave == 'tri':
                s = 4 * abs(p - 0.5) - 1
            else:  # saw
                s = 2 * p - 1
            env = min(1.0, t / attack) if attack else 1.0
            env *= math.exp(-t * 4.0 / decay)
            out.append(s * env * vol)
        return out

    def noise(self, dur, vol=0.5, attack=0.002, decay=None, lp=0.0):
        n = int(self.sr * dur)
        decay = dur if decay is None else decay
        out = []
        last = 0.0
        r = self.rng
        for i in range(n):
            t = i / self.sr
            s = r.uniform(-1, 1)
            if lp:
                last = last + (s - last) * (1 - lp)
                s = last * (1 + lp * 2)
            env = min(1.0, t / attack) if attack else 1.0
            env *= math.exp(-t * 4.0 / decay)
            out.append(s * env * vol)
        return out

    def pluck(self, freq, dur, vol=0.5):
        """Karplus-Strong plucked string."""
        n = int(self.sr * dur)
        period = max(2, int(self.sr / freq))
        buf = [self.rng.uniform(-1, 1) for _ in range(period)]
        out = []
        for i in range(n):
            s = buf[i % period]
            nxt = buf[(i + 1) % period]
            buf[i % period] = (s + nxt) * 0.497
            out.append(s * vol)
        return out

    def mix(self, *parts, offsets=None):
        offsets = offsets or [0] * len(parts)
        n = max(len(p) + int(o * self.sr) for p, o in zip(parts, offsets))
        out = [0.0] * n
        for p, o in zip(parts, offsets):
            o = int(o * self.sr)
            for i, s in enumerate(p):
                out[i + o] += s
        return out

    def add(self, name, samples, vol=1.0):
        if self.ok:
            data = self._pcm(samples, vol)
            if self._raw is not None:
                self._raw[name] = data
            self.sounds[name] = pygame.mixer.Sound(buffer=data)

    # -- the sound cache -------------------------------------------------
    def build_cached(self, builder, *code, extra=''):
        """Run builder(self) once and keep every sound it adds on disk; later
        launches load the bytes instead of synthesizing (seconds -> milliseconds).
        The key covers the builder code passed in, this synth's code and the mixer
        format, so changing any sound rebuilds the cache by itself. extra: anything
        else the builder depends on (it goes into the key too)."""
        if not self.ok:
            return
        mine = [f.__code__ for f in (Synth.tone, Synth.noise, Synth.pluck, Synth.mix, Synth._pcm)]
        blob = b''.join(marshal.dumps(c) for c in list(code) + mine)
        key = hashlib.sha1(blob + repr((self.sr, self.channels, extra)).encode()).hexdigest()[:16]
        path = os.path.join(data_dir(), f'sfx-{key}.bin')
        if self._load_cache(path):
            return
        self._raw = {}
        try:
            builder(self)
            raw = self._raw
        finally:
            self._raw = None
        self._save_cache(path, raw)

    def _load_cache(self, path):
        try:
            with open(path, 'rb') as fh:
                raw = marshal.load(fh)
            if not isinstance(raw, dict):
                return False
            sounds = {n: pygame.mixer.Sound(buffer=b) for n, b in raw.items()
                      if isinstance(n, str) and isinstance(b, bytes)}
        except (OSError, ValueError, EOFError, TypeError, pygame.error):
            return False
        self.sounds.update(sounds)
        return True

    @staticmethod
    def _save_cache(path, raw):
        try:
            for old in glob.glob(os.path.join(os.path.dirname(path), 'sfx-*.bin')):
                if old != path:
                    os.remove(old)              # a stale cache from older sound code
            tmp = path + '.tmp'
            with open(tmp, 'wb') as fh:
                marshal.dump(raw, fh)
            os.replace(tmp, path)
        except OSError:
            pass                                # no cache this time; nothing breaks

    # -- playback --------------------------------------------------------
    def play(self, name, vol=1.0):
        if not self.ok:
            return
        s = self.sounds.get(name)
        if s is None or self.volume <= 0:
            return
        ch = pygame.mixer.find_channel(True)
        if ch:
            ch.set_volume(clamp(vol * self.volume, 0, 1))
            ch.play(s)

    def set_volume(self, v):
        self.volume = v
        self._music_level(getattr(self, '_music_mult', 1.0))

    @staticmethod
    def music_file(name):
        """Path of a recorded track in assets/music, or None if it isn't there."""
        path = os.path.join(ASSET_DIR, 'music', name + '.ogg')
        return path if os.path.isfile(path) else None

    def _music_level(self, mult):
        self._music_mult = mult
        if not self.ok:
            return
        v = self.music_vol * MUSIC_LEVEL * mult
        music = getattr(self, 'music', None)
        if music == 'stream':
            pygame.mixer.music.set_volume(v)
        elif music:
            music.set_volume(v)

    def play_music(self, name):
        """Loop a track: streams assets/music/<name>.ogg when it exists,
        otherwise falls back to the synthesized sound of that name."""
        if not self.ok:
            return
        path = self.music_file(name)
        if path:
            if self.music == 'stream' and self._track == path and pygame.mixer.music.get_busy():
                return                  # already playing: don't restart it
            if self.music and self.music != 'stream':
                self.music.stop()
            try:
                pygame.mixer.music.load(path)
                pygame.mixer.music.play(loops=-1, fade_ms=600)
            except pygame.error:
                path = None
            else:
                self.music, self._track = 'stream', path
                self._music_level(1.0)
                return
        if name not in self.sounds:
            return
        if self.music == 'stream':
            pygame.mixer.music.stop()
        elif self.music:
            self.music.stop()
        self.music = self.sounds[name]
        self._music_level(1.0)
        self.music.play(loops=-1)

    def set_music(self, v):
        """The MUSIC setting: 0 silences the music and leaves sound effects alone."""
        self.music_vol = v
        self._music_level(getattr(self, '_music_mult', 1.0))

    def music_volume(self, v):
        self._music_level(v)


# ----------------------------------------------------------------- physics
class HeightMap:
    """A grid of stacked blocks. heights[y][x] = blocks in the stack
    (0 = void), so a plain floor tile has 1 block and its top is z = 0.
    solid tiles (furniture) block movement and shots."""

    def __init__(self, heights, solid=None, stairs=()):
        self.h = heights
        self.n = len(heights)
        self.solid = solid or [[0] * self.n for _ in range(self.n)]
        self.stairs = set(map(tuple, stairs))
        self.overrides = {}   # (tx, ty) -> extra blocks (pillars, lifts)

    def inside(self, tx, ty):
        return 0 <= tx < self.n and 0 <= ty < self.n

    def wall(self, tx, ty):
        if not self.inside(tx, ty):
            return True
        return self.h[ty][tx] <= 0 or self.solid[ty][tx] == 1

    def top(self, tx, ty):
        """Height of the walking surface in blocks (floor = 0)."""
        if not self.inside(tx, ty):
            return 99.0
        h = self.h[ty][tx]
        if h <= 0 or self.solid[ty][tx]:
            return 99.0
        return h - 1 + self.overrides.get((tx, ty), 0)

    def top_at(self, x, y):
        return self.top(tile_of(x), tile_of(y))

    def is_stair(self, tx, ty):
        return (tx, ty) in self.stairs

    def line_clear(self, x0, y0, z0, x1, y1, z1, step=0.25):
        """True if a straight 3D line doesn't hit a wall or a raised lip."""
        d = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(d / step))
        for i in range(1, n):
            t = i / n
            x, y, z = lerp(x0, x1, t), lerp(y0, y1, t), lerp(z0, z1, t)
            tx, ty = tile_of(x), tile_of(y)
            if self.wall(tx, ty) or self.top(tx, ty) > z + 0.05:
                return False
        return True


class Body:
    """Something that moves on the heightmap: a circle on the ground plane
    with a height. Positions are in tiles, z in blocks."""

    def __init__(self, x, y, r=0.25, z=None):
        self.x, self.y = float(x), float(y)
        self.z = 0.0 if z is None else z
        self.vx = self.vy = 0.0
        self.vz = 0.0
        self.r = r
        self.grounded = True
        self.ground = 0.0
        self.flying = False
        self.hover = 0.0           # flying height above ground (blocks)
        self.air_time = 0.0        # seconds since leaving the ground
        self.ledge = None          # last ledge tile that blocked a move
        self.wall_hit = False


class Physics:
    """Ground-plane movement with heights.

    Rules:
      * a tile that is a wall (void, furniture, outside) is never entered
      * a tile whose top is above the body's feet is a ledge: only bodies
        in the air above it may enter, except stairs, which step up 1
      * walking off a higher tile starts a fall (with gravity); stepping
        down onto stairs snaps instead
      * bodies resolve x then y, and clamp against the blocking edge
    """

    STEP_EPS = 0.15

    def __init__(self, heightmap):
        self.map = heightmap

    def _tiles(self, x, y, r):
        xs = {tile_of(x - r), tile_of(x + r)}
        ys = {tile_of(y - r), tile_of(y + r)}
        for tx in xs:
            for ty in ys:
                yield tx, ty

    def can_enter(self, body, tx, ty):
        # the hottest call in the game: map.wall() / map.top() written out inline
        m = self.map
        n = m.n
        if not (0 <= tx < n and 0 <= ty < n):
            return False
        h = m.h[ty][tx]
        if body.flying:
            return h > 0
        s = m.solid[ty][tx]
        if h <= 0 or s == 1:
            return False
        t = 99.0 if s else h - 1 + m.overrides.get((tx, ty), 0)
        if t <= body.z + self.STEP_EPS:
            return True
        if body.grounded and t - body.z <= 1.01 and (tx, ty) in m.stairs:
            return True
        body.ledge = (tx, ty)
        return False

    def fits(self, body, x, y):
        # same tiles, same order as _tiles(), without the generator
        r = body.r
        fl = math.floor
        xs = {int(fl(x - r + 0.5)), int(fl(x + r + 0.5))}
        ys = {int(fl(y - r + 0.5)), int(fl(y + r + 0.5))}
        ce = self.can_enter
        for tx in xs:
            for ty in ys:
                if not ce(body, tx, ty):
                    return False
        return True

    def move(self, body, dx, dy):
        """Move by (dx, dy) tiles, sliding along walls. Returns True if
        any axis was blocked."""
        blocked = False
        body.ledge = None
        # sub-step long moves so dashes don't tunnel
        n = max(1, int(max(abs(dx), abs(dy)) / 0.2) + 1)
        sx, sy = dx / n, dy / n
        for _ in range(n):
            if sx:
                if self.fits(body, body.x + sx, body.y):
                    body.x += sx
                else:
                    blocked = True
                    sx = 0.0
            if sy:
                if self.fits(body, body.x, body.y + sy):
                    body.y += sy
                else:
                    blocked = True
                    sy = 0.0
            self._step_up(body)
        body.wall_hit = blocked
        return blocked

    def _step_up(self, body):
        if body.flying or not body.grounded:
            return
        g = self.support(body)
        if g > body.z + 0.01 and g - body.z <= 1.01:
            body.z = g        # stairs
            body.ground = g

    def support(self, body):
        """Highest surface under the body's footprint that it can stand on."""
        best = -1.0
        m = self.map
        n, hs, solid, over, stairs = m.n, m.h, m.solid, m.overrides, m.stairs
        x, y, r = body.x, body.y, body.r * 0.7
        fl = math.floor
        lim = body.z + self.STEP_EPS
        # map.wall() / map.top() written out inline: this runs for every body, every frame
        for tx in {int(fl(x - r + 0.5)), int(fl(x + r + 0.5))}:
            if not 0 <= tx < n:
                continue
            for ty in {int(fl(y - r + 0.5)), int(fl(y + r + 0.5))}:
                if not 0 <= ty < n:
                    continue
                h = hs[ty][tx]
                s = solid[ty][tx]
                if h <= 0 or s == 1:
                    continue
                t = 99.0 if s else h - 1 + over.get((tx, ty), 0)
                if t <= lim + (1.01 if (tx, ty) in stairs else 0) and t > best:
                    best = t
        if best < 0:
            best = m.top_at(body.x, body.y)
            if best > 50:
                best = body.z
        return best

    def near_stair(self, body):
        for tx, ty in self._tiles(body.x, body.y, body.r + 0.45):
            if self.map.is_stair(tx, ty):
                return True
        return False

    def jump(self, body, v=JUMP_V):
        body.vz = v
        body.grounded = False

    def update_z(self, body, dt):
        if body.flying:
            g = self.map.top_at(body.x, body.y)
            if g > 50:
                g = body.ground
            body.ground = g
            body.z = damp(body.z, g + body.hover, 10, dt)
            return False
        g = self.support(body)
        landed = False
        if body.grounded:
            if g < body.z - 0.01:
                if body.z - g <= 1.01 and self.near_stair(body):
                    body.z = g
                else:
                    body.grounded = False
                    body.vz = 0.0
                    body.air_time = 0.0
            else:
                body.z = g
            body.ground = g
        if not body.grounded:
            body.air_time += dt
            body.vz -= GRAVITY * dt
            body.z += body.vz * dt
            if body.z <= g and body.vz <= 0:
                body.z = g
                body.vz = 0.0
                body.grounded = True
                body.ground = g
                landed = True
        return landed

    def separate(self, bodies, hashgrid, strength=6.0, dt=STEP, of_body=False):
        """Soft push-apart so a swarm spreads into a crowd, not a stack.
        Each body sums every push it gets and makes one wall-checked move,
        instead of one move per overlapping neighbour (the old cost in a crowd).
        hashgrid: a SpatialHash of bodies, or (of_body=True) of things whose .body
        is the body. Its cells are read directly: this runs every frame."""
        k = strength * dt
        hyp = math.hypot
        fl = math.floor
        grid, cell = hashgrid.grid, hashgrid.cell
        moves = []
        for b in bodies:
            bx, by, br = b.x, b.y, b.r
            q = br * 2 + 0.2
            x0, x1 = int(fl((bx - q) / cell)), int(fl((bx + q) / cell))
            y0, y1 = int(fl((by - q) / cell)), int(fl((by + q) / cell))
            px = py = 0.0
            for cx in range(x0, x1 + 1):
                for cy in range(y0, y1 + 1):
                    for o in grid.get((cx, cy), ()):
                        if of_body:
                            o = o.body
                        if o is b:
                            continue
                        dx, dy = bx - o.x, by - o.y
                        rr = br + o.r
                        if dx * dx + dy * dy >= rr * rr:
                            continue
                        d = hyp(dx, dy)
                        if d > 0:
                            f = (rr - d) / rr * k / d
                            px += dx * f
                            py += dy * f
                        else:
                            px += random.uniform(-0.05, 0.05)
                            py += random.uniform(-0.05, 0.05)
            if px or py:
                moves.append((b, px, py))
        for b, px, py in moves:
            self.move(b, px, py)


class SpatialHash:
    def __init__(self, cell=2.0):
        self.cell = cell
        self.grid = {}

    def clear(self):
        self.grid.clear()

    def key(self, x, y):
        return int(math.floor(x / self.cell)), int(math.floor(y / self.cell))

    def insert(self, obj, x=None, y=None):
        x = obj.x if x is None else x
        y = obj.y if y is None else y
        self.grid.setdefault(self.key(x, y), []).append(obj)

    def rebuild(self, objs):
        self.grid.clear()
        for o in objs:
            self.insert(o)

    def query(self, x, y, r):
        c = self.cell
        x0, y0 = int(math.floor((x - r) / c)), int(math.floor((y - r) / c))
        x1, y1 = int(math.floor((x + r) / c)), int(math.floor((y + r) / c))
        g = self.grid
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                lst = g.get((cx, cy))
                if lst:
                    yield from lst


# ------------------------------------------------------------------ camera
class Camera:
    """Follows a scene-pixel point with a soft lag, clamped to bounds."""

    def __init__(self, bounds=None):
        self.x = self.y = 0.0
        self.bounds = bounds        # (w, h) of the scene
        self.lag = 8.0
        self.lead_x = self.lead_y = 0.0

    def snap(self, x, y):
        self.x, self.y = x, y
        self._clamp()

    def follow(self, x, y, dt):
        self.x = damp(self.x, x + self.lead_x, self.lag, dt)
        self.y = damp(self.y, y + self.lead_y, self.lag, dt)
        self._clamp()

    def _clamp(self):
        if self.bounds:
            bw, bh = self.bounds
            self.x = clamp(self.x, W / 2, max(W / 2, bw - W / 2))
            self.y = clamp(self.y, H / 2, max(H / 2, bh - H / 2))

    @property
    def ox(self):
        return int(round(self.x - W / 2))

    @property
    def oy(self):
        return int(round(self.y - H / 2))

    def to_view(self, sx, sy):
        return sx - self.ox, sy - self.oy


# -------------------------------------------------------------- the states
class State:
    """One screen. The engine keeps a stack; only the top gets input.
    overlay states let the one below keep drawing (and optionally updating)."""
    overlay = False         # draw the state below first
    update_below = False    # keep the state below updating

    def __init__(self, engine):
        self.engine = engine

    def enter(self):
        pass

    def exit(self):
        pass

    def resume(self):
        pass

    def on_focus_lost(self):
        """The window lost focus (alt-tab): a state can pause itself here."""

    def update(self, dt, rdt):
        pass

    def draw(self, surf):
        pass


# ------------------------------------------------------------------ engine
class Engine:
    def __init__(self, title='Game', settings=None):
        if WEB:
            # the browser build is silent: browser audio loads slowly and stutters
            pygame.init()
            pygame.mixer.quit()
        else:
            pygame.mixer.pre_init(SR, -16, 1, 512)
            pygame.init()
        pygame.display.set_caption(title)
        self.settings = settings or SaveFile('settings.json', DEFAULT_SETTINGS)
        info = pygame.display.Info()
        self.desktop = (info.current_w, info.current_h)
        scale = max(1, min((self.desktop[0] - 80) // W, (self.desktop[1] - 120) // H, 3))
        self.window_size = (W * scale, H * scale)
        saved = self.settings['window']
        if saved:
            self.window_size = clamp_window(saved[0], saved[1], self.desktop)
        if WEB:
            # in a browser: a fixed canvas the page scales; no fullscreen or GPU window
            self.window_size = (W * WEB_SCALE, H * WEB_SCALE)
            self.desktop = self.window_size
            self.settings['fullscreen'] = False
        self.window = None              # software path: the display surface
        self.title = title
        self.gpu = None                 # (Window, Renderer) when the graphics card draws
        self.vsync = False
        self._maximized = False
        self._tex = self._mid = None    # GPU path: the game picture, and its whole-number blow-up
        self._make_window()
        self.screen = pygame.Surface((W, H)).convert()
        self.clock = pygame.time.Clock()
        self.input = Input()
        default_bindings(self.input)
        self.assets = Assets()
        self.font = PixelFont()
        try:
            self.synth = Synth.silent() if WEB else Synth(self.settings['volume'], self.settings['music'])
        except pygame.error:
            self.synth = Synth.silent()
        self.stack = []
        self.overlays = []              # things drawn over every state, like the tutorial coach
        self.time_scale = 1.0
        self._hitstop = 0.0
        self.shake = anim.Shake()
        self.flash = anim.ScreenFlash()
        self.running = True
        self.time = 0.0
        self.frame = 0
        self._crt = None
        self._crt_size = None
        self._scaled = None             # reused upscale target (no new surface each frame)
        self._clean_border = 0          # frames the window border still needs clearing
        self._trans = None              # [old screen, seconds] while a scene change dissolves
        self._dip = None
        self.fps = 60.0

    # -- window & scaling ------------------------------------------------
    def _make_window(self):
        if WEB:
            self.gpu = False
            self.window = pygame.display.set_mode(self.window_size)
            return
        if self.gpu is None:
            self.gpu = self._open_gpu() or False
        if self.gpu:
            self._apply_gpu_mode()
            return
        flags = pygame.RESIZABLE
        if self.settings['fullscreen']:
            self.window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.window = pygame.display.set_mode(self.window_size, flags)
            win = self._sdl_window()
            if win is not None:
                win.minimum_size = (W, H)
                win.maximum_size = (max(W, self.desktop[0]), max(H, self.desktop[1]))

    def _open_gpu(self):
        """A window the graphics card draws: each frame the 480x270 picture goes
        up as one small texture and the GPU scales it (cheap at any window size)
        with vsync for even frame pacing. None if that can't start, and the old
        software window is used instead."""
        try:
            from pygame._sdl2.video import Renderer
            from pygame._sdl2.sdl2 import error as sdl_error
            pygame.display.set_mode((1, 1), pygame.HIDDEN)    # gives .convert() its pixel format
            win = pygame.Window(self.title, self.window_size, resizable=True)
        except (ImportError, AttributeError, pygame.error):
            return None
        # hardware only: SDL's software renderer would do the scaling on the CPU,
        # slower than the old software path, so in that case we use that instead
        for vsync in (True, False):
            try:
                ren = Renderer(win, accelerated=1, vsync=vsync, target_texture=True)
            except (pygame.error, sdl_error):
                continue
            self.vsync = vsync
            return win, ren
        win.destroy()
        return None

    def _apply_gpu_mode(self):
        win = self.gpu[0]
        win.minimum_size = (W, H)
        win.maximum_size = (max(W, self.desktop[0]), max(H, self.desktop[1]))
        if self.settings['fullscreen']:
            win.set_fullscreen(desktop=True)
        else:
            win.set_windowed()
            win.size = self.window_size
        self._crt = None

    def _gpu_texture(self, size, smooth=False, **kw):
        """A texture drawn with nearest-neighbour (crisp) or linear (smooth) filtering.
        SDL reads the filter from this hint when the texture is made."""
        from pygame._sdl2.video import Texture
        os.environ['SDL_RENDER_SCALE_QUALITY'] = 'linear' if smooth else 'nearest'
        return Texture(self.gpu[1], size, **kw)

    def window_px(self):
        """The window's size in pixels, whichever way it is drawn."""
        return self.gpu[0].size if self.gpu else self.window.get_size()

    @staticmethod
    def _sdl_window():
        try:
            return pygame.Window.from_display_module()
        except (AttributeError, pygame.error):
            return None

    def on_scaling_changed(self):
        self._crt = None
        self._scaled = None
        self._clean_border = 2

    def on_window_event(self, e):
        """Window events from SDL: resize, maximize, close."""
        if e.type == pygame.QUIT or e.type == pygame.WINDOWCLOSE:
            self.running = False
        elif e.type == pygame.WINDOWMAXIMIZED:
            self._maximized = True
        elif e.type == pygame.WINDOWRESTORED:
            self._maximized = False
        elif e.type == pygame.WINDOWFOCUSLOST:
            if self.state:
                self.state.on_focus_lost()
        elif self.settings['fullscreen']:
            return
        elif self.gpu and e.type == pygame.WINDOWSIZECHANGED:
            self.on_resize(*self.gpu[0].size)
        elif not self.gpu and e.type == pygame.VIDEORESIZE:
            self.on_resize(e.w, e.h)

    def on_resize(self, w, h):
        """The player dragged the window: keep it inside the limits and remember it.
        A maximized window is left alone (the OS owns its size)."""
        if self.settings['fullscreen']:
            return
        size = (w, h) if self._maximized else clamp_window(w, h, self.desktop)
        if size != (w, h):
            win = self.gpu[0] if self.gpu else self._sdl_window()
            if win is not None:
                win.size = size
        if not self.gpu:
            self.window = pygame.display.get_surface()
        self.window_size = size
        if not self._maximized:
            self.settings['window'] = list(size)
        self._crt = None
        self._clean_border = 2

    def toggle_fullscreen(self):
        if WEB:
            return                          # the page has its own fullscreen
        self.settings['fullscreen'] = not self.settings['fullscreen']
        self._make_window()
        self._crt = None
        self.settings.save()

    def scale_rect(self):
        """(scale, x, y) of the game picture in the window. 'sharp' keeps whole-number
        pixels and letterboxes; 'fill' scales to the largest 16:9 that fits."""
        ww, wh = self.window_px()
        if self.settings['scaling'] == 'fill':
            s = max(1.0, min(ww / W, wh / H))
        else:
            s = max(1, min(ww // W, wh // H))
        return s, (ww - int(W * s)) // 2, (wh - int(H * s)) // 2

    def to_logical(self, pos):
        s, ox, oy = self.scale_rect()
        return (int((pos[0] - ox) // s), int((pos[1] - oy) // s))

    # -- state stack -----------------------------------------------------
    @property
    def state(self):
        return self.stack[-1] if self.stack else None

    def push(self, st):
        self.stack.append(st)
        st.enter()

    def pop(self):
        if self.stack:
            st = self.stack.pop()
            st.exit()
            if self.stack:
                self.stack[-1].resume()
            return st

    def replace(self, st):
        if self.stack:
            self.stack.pop().exit()
        self.push(st)

    def reset(self, st):
        if self.frame:
            # the last frame drawn, to dissolve away over the new scene
            self._trans = [self.screen.copy(), 0.0]
        while self.stack:
            self.stack.pop().exit()
        self.time_scale = 1.0
        self.push(st)

    # -- feel ------------------------------------------------------------
    def hitstop(self, frames):
        if self.settings['hitstop']:
            self._hitstop = max(self._hitstop, frames * 0.047)

    @property
    def frozen(self):
        return self._hitstop > 0

    def add_shake(self, px):
        self.shake.add(px * self.settings['shake'])

    # -- CRT -------------------------------------------------------------
    def _build_crt(self, size, s):
        w, h = size
        ov = pygame.Surface((w, h), pygame.SRCALPHA)
        if s >= 2:
            line = pygame.Surface((w, 1), pygame.SRCALPHA)
            line.fill((0, 0, 0, 70 if s >= 3 else 45))
            for y in range(0, h, s):
                ov.blit(line, (0, y + s - 1))
        # vignette: a few concentric dark rounded rects
        steps = 18
        for i in range(steps):
            t = i / steps
            a = int(110 * (1 - t) ** 2.2)
            inset_x = int(w * 0.5 * t * 0.35)
            inset_y = int(h * 0.5 * t * 0.35)
            pygame.draw.rect(ov, (0, 0, 0, max(0, a // 6)),
                             (inset_x, inset_y, w - inset_x * 2, h - inset_y * 2),
                             width=max(1, int(w * 0.02)), border_radius=int(w * 0.06))
        return ov

    # -- loop ------------------------------------------------------------
    def run(self):
        asyncio.run(self.run_async())

    async def run_async(self):
        """The main loop. It yields to the event loop once a frame, which a browser
        build needs (the page has to get control back to draw); on the desktop the
        yield costs nothing."""
        acc = 0.0
        while self.running and self.stack:
            await asyncio.sleep(0)
            rdt = self._frame_time()
            self.fps = self.clock.get_fps() or 60.0
            for e in pygame.event.get():
                if e.type in WINDOW_EVENTS:
                    self.on_window_event(e)
                self.input.handle(e, self.to_logical)
            self.input.poll_axes()
            if self.input.pressed('fullscreen'):
                self.toggle_fullscreen()
            if self.input.pressed('crt'):
                self.settings['crt'] = not self.settings['crt']
                self.settings.save()
            acc += rdt
            steps = 0
            while acc >= STEP and steps < 4:
                acc -= STEP
                steps += 1
                self._step(STEP)
            if steps == 4 and acc >= STEP:
                # we fell behind: drop the backlog instead of running 4 updates
                # every frame from now on (which only makes the lag worse)
                acc = 0.0
            self._render()
        self.settings.save()
        pygame.quit()

    def _frame_time(self):
        """Seconds since the last frame. With vsync the display paces us (the
        240 cap only guards a driver that ignores vsync), and a frame within a
        hair of one or two game steps counts as exactly that, so the fixed-step
        loop never stutters between 0 and 2 updates on a 60 or 120 Hz screen."""
        if not self.vsync:
            return min(0.1, self.clock.tick(FPS) / 1000.0)
        rdt = min(0.1, self.clock.tick(VSYNC_CAP) / 1000.0)
        for n in (1, 2):
            if abs(rdt - STEP / n) < VSYNC_SNAP:
                return STEP / n
        return rdt

    def _step(self, rdt):
        self.time += rdt
        if self._trans:
            self._trans[1] += rdt
        self.frame += 1
        self.input.tick(rdt)
        if self._hitstop > 0:
            self._hitstop -= rdt
            dt = 0.0
        else:
            dt = rdt * self.time_scale
        self.shake.update(rdt)
        self.flash.update(rdt)
        top = self.state
        # states below that asked to keep running
        for i, st in enumerate(self.stack[:-1]):
            above = self.stack[i + 1]
            if above.update_below:
                st.update(dt, rdt)
        if top:
            top.update(dt, rdt)
        for ov in list(self.overlays):
            ov.update(rdt)
        self.input.end_step()

    def _draw_stack(self, surf):
        # find the lowest state that must be drawn
        start = len(self.stack) - 1
        while start > 0 and self.stack[start].overlay:
            start -= 1
        for st in self.stack[start:]:
            st.draw(surf)

    def _render(self):
        self.screen.fill((14, 42, 34))
        self._draw_stack(self.screen)
        for ov in self.overlays:
            ov.draw(self.screen)
        self.flash.draw(self.screen)
        self._draw_transition()
        if self.gpu:
            self._present_gpu()
        else:
            self._present_software()

    def _draw_transition(self):
        if not self._trans:
            return
        old, t = self._trans
        k = t / TRANSITION_TIME
        if k >= 1:
            self._trans = None
            return
        if self._dip is None:
            self._dip = pygame.Surface((W, H)).convert()
        self._dip.set_alpha(int(TRANSITION_DIP * math.sin(math.pi * k)))
        self.screen.blit(self._dip, (0, 0))
        old.set_alpha(int(255 * (1 - k) ** 2))
        self.screen.blit(old, (0, 0))

    def _present_gpu(self):
        """Upload the picture and let the GPU scale it. FILL at a fractional size
        is 'sharp bilinear': a crisp whole-number blow-up, then one smooth step
        down to the window, so pixels stay square without shimmering."""
        ren = self.gpu[1]
        s, ox, oy = self.scale_rect()
        if self._tex is None:
            self._tex = self._gpu_texture((W, H), streaming=True)
        self._tex.update(self.screen)
        pic = self._tex
        k = math.ceil(s - 1e-6)
        if k != s:
            if self._mid is None or self._mid.width != W * k:
                self._mid = self._gpu_texture((W * k, H * k), smooth=True, target=True)
            ren.target = self._mid
            self._tex.draw()
            ren.target = None
            pic = self._mid
        ren.draw_color = (0, 0, 0, 255)
        ren.clear()
        sx, sy = self.shake.offset(self.time)
        size = (int(W * s), int(H * s))
        pic.draw(dstrect=(ox + int(sx * s), oy + int(sy * s), *size))
        if self.settings['crt']:
            if self._crt is None or self._crt_size != (size, s):
                from pygame._sdl2.video import Texture
                self._crt = Texture.from_surface(ren, self._build_crt(size, max(1, int(round(s)))))
                self._crt_size = (size, s)
            self._crt.draw(dstrect=(ox, oy, *size))
        ren.present()

    def _present_software(self):
        s, ox, oy = self.scale_rect()
        sx, sy = self.shake.offset(self.time)
        size = (int(W * s), int(H * s))
        if self._scaled is None or self._scaled.get_size() != size:
            self._scaled = pygame.Surface(size).convert()
            self._clean_border = 2
        if getattr(self, '_last_off', None) != (ox, oy, self.window.get_size()):
            self._last_off = (ox, oy, self.window.get_size())
            self._clean_border = 2
        pygame.transform.scale(self.screen, size, self._scaled)
        # the black border only needs repainting while shaking (or after a resize)
        if sx or sy or self._clean_border:
            if sx or sy:
                self._clean_border = 2
            self.window.fill((0, 0, 0))
            self._clean_border = max(0, self._clean_border - 1)
        self.window.blit(self._scaled, (ox + int(sx * s), oy + int(sy * s)))
        if self.settings['crt']:
            size = (int(W * s), int(H * s))
            if self._crt is None or self._crt_size != (size, s):
                self._crt = self._build_crt(size, max(1, int(round(s))))
                self._crt_size = (size, s)
            self.window.blit(self._crt, (ox, oy))
        pygame.display.flip()

    def quit(self):
        self.running = False
