"""world.py - the arena and everything that fights in it: Lucky, the
swarm, the bosses, the four suit weapons, projectiles, hazards, chips and
props. The round's rules (cards, betting, the deal meter) live in
states.py; this file only simulates and draws the fight, and reports
kills, hits and chips through the `director` hooks."""
import math
import random
from collections import deque

import pygame

import animations as A
import content as C
import engine as E
from poker import OPPOSITE

FACINGS = ['S', 'SE', 'E', 'NE', 'N']
WHITE = (255, 252, 244)
# 8-way facing from the screen aim angle: index -> (sheet column, mirrored)
OCT = {0: ('E', False), 1: ('SE', False), 2: ('S', False), 3: ('SE', True),
       4: ('E', True), 5: ('NE', True), 6: ('N', False), 7: ('NE', False)}


def facing_from(ax, ay):
    a = math.atan2(ay, ax)
    i = int(round(a / (math.pi / 4))) % 8
    return OCT[i]


def world_dir_from_screen(ax, ay):
    wx, wy = E.screen_dir_to_world(ax, ay)
    return E.normalize(wx, wy)


def param_angle(wx, wy):
    """World direction -> angle on the projected iso ellipse (for drawing)."""
    return math.atan2(wx + wy, wx - wy)


ISO_R = 16 * math.sqrt(2)    # screen px per tile along the ellipse's long axis


# ----------------------------------------------------------------- sprites
class Sprites:
    """Every image the fight uses, loaded once."""

    def __init__(self, assets):
        a = assets
        self.assets = a
        self._looks = {}
        self._frame_info = {}      # id(frame) -> (skin, facing, flash) for accessory fitting
        self._shift = {}           # id(frame) -> (frame, (dx, dy)) head offset from its idle frame
        self._acc_art = {}
        self.lucky, self.dance = self.look(None)
        self.dance_timing = []
        for line in a.text('lucky/lucky_dance_timing.txt').splitlines()[1:]:
            parts = [p.strip() for p in line.split(',')]
            if len(parts) == 3:
                self.dance_timing.append((int(parts[1]), int(parts[2]) / 1000.0))
        self.ring = a.image('lucky/player_ring.png')
        self.shadow = a.image('lucky/shadow.png')
        meta = a.json('enemies/enemies.json')
        self.enemy = {k: [a.image('enemies', f'{k}_{i}.png') for i in range(4)] for k in meta}
        self.royal = {k: a.image('bosses', f'{k}.png') for k in
                      ('ace_of_spades', 'queen_of_hearts', 'jack_of_diamonds', 'king_of_clubs')}
        self.props = {}
        for k in ('chip_stack', 'chip_stack_b', 'chip_stack_g', 'die', 'deck_box', 'block_slot', 'block_spindle'):
            try:
                self.props[k] = a.image('props', f'{k}.png')
            except (FileNotFoundError, pygame.error):
                pass
        acc = a.json('accessories/accessories.json')
        self.accessories = {k: a.image('accessories', f'{k}.png') for k in acc}
        self.accessory_meta = acc
        self._shadows = {}
        self._cracked = {}
        self._dressed = {}
        self._portraits = {}

    # -- Lucky's looks ------------------------------------------------------
    def look(self, skin):
        """(frames, dance) for a skin key, or plain Lucky for None. Frames
        are frames[facing][pose]; skinned frames are 20x28 (room for hats),
        plain ones 16x24, both drawn from the feet. Loaded on first use."""
        if skin not in self._looks:
            a = self.assets
            base, fw, fh = ('lucky', 16, 24) if skin is None else (f'skins/{skin}', 20, 28)
            sheet = a.sheet(f'{base}/lucky_sheet.png', fw, fh)
            js = a.sheet(f'{base}/lucky_jump_sheet.png', fw, fh)
            at = a.sheet(f'{base}/lucky_attack_sheet.png', fw, fh)
            hit = a.sheet(f'{base}/lucky_hit_sheet.png', fw, fh)
            frames = {}
            for i, f in enumerate(FACINGS):
                frames[f] = {
                    'idle': [sheet[0][i], sheet[1][i]],
                    'jump': [sheet[2][i]],
                    'run': [sheet[3 + k][i] for k in range(4)],
                    'air': js[i],
                    'attack': {s: at[i][si * 4:si * 4 + 4] for si, s in enumerate('SHDC')},
                    'hurt': [hit[k][i] for k in range(4)],
                }
            dance = a.sheet(f'{base}/lucky_dance_sheet.png', fw, fh)[0]
            self._looks[skin] = (frames, dance)
            # remember which facing every frame belongs to, so accessories
            # can be fitted to it (the first two hit frames are flat flashes)
            for f in FACINGS:
                S = frames[f]
                imgs = S['idle'] + S['jump'] + S['run'] + list(S['air']) + \
                    [x for v in S['attack'].values() for x in v]
                for img in imgs:
                    self._frame_info.setdefault(id(img), (skin, f, False))
                for k, img in enumerate(S['hurt']):
                    self._frame_info.setdefault(id(img), (skin, f, k < 2))
            for img in dance:
                self._frame_info.setdefault(id(img), (skin, 'S', False))
        return self._looks[skin]

    def portrait(self, skin, pose=0):
        """The shop / lobby portrait of a skin: 20x28, pose 0 idle, 1 blink,
        2 wave. Plain Lucky is padded to the same size."""
        k = (skin, pose)
        if k not in self._portraits:
            if skin is None:
                s = pygame.Surface((20, 28), pygame.SRCALPHA)
                s.blit(self.lucky['S']['idle'][1 if pose == 2 else 0], (2, 4))
            else:
                s = self.assets.image('skins', skin, 'portrait.png').subsurface((pose * 20, 0, 20, 28)).copy()
            self._portraits[k] = s
            self._frame_info[id(s)] = (skin, 'S', False)
        return self._portraits[k]

    # -- accessories ----------------------------------------------------------
    def dressed(self, frame, acc):
        """A frame with an accessory on, fitted to the frame: the art is cut
        for the 16x24 front idle frame (on a 20x28 skin frame it sits 2 px in
        and 4 px down), then follows the head as it bobs, crouches, jumps and
        swings, turns with Lucky's facing, and flashes with a hit. Cached."""
        if not acc or acc not in self.accessories:
            return frame
        k = (id(frame), acc)
        hit = self._dressed.get(k)
        if hit is None or hit[1] is not frame:
            hit = (self._dress(frame, acc), frame)
            self._dressed[k] = hit
        return hit[0]

    def _dress(self, frame, acc):
        skin, facing, flash = self._frame_info.get(id(frame), (None, 'S', False))
        zone = C.ACCESSORY_ZONE.get(acc, 'head')
        rule = C.ACCESSORY_FACING.get(facing, {}).get(zone)
        if rule is None:
            return frame
        mode, fx, fy = rule
        art = self._accessory_art(acc, mode, self._flash_col(frame) if flash else None)
        if art is None:
            return frame
        fw, fh = frame.get_size()
        dx, dy = self._head_shift(frame, skin, facing)
        if zone == 'head':
            fy += self._head_lift(skin, facing, acc, fx)
        x = (fw - 16) // 2 + fx + dx
        y = fh - 24 + fy + dy
        # a crown on a stretched jump frame can poke past the top: grow the
        # canvas upward (everything draws from the feet, so nothing moves)
        top = y + art.get_bounding_rect().top
        pad = max(0, -top)
        img = pygame.Surface((fw, fh + pad), pygame.SRCALPHA)
        img.blit(frame, (0, pad))
        img.blit(art, (x, y + pad))
        return img

    def _accessory_art(self, acc, mode, col=None):
        """The accessory as seen from the front, the side (its near half, plus
        a temple arm if it spans the face) or the back (just its strap),
        optionally flattened to a hit-flash colour."""
        k = (acc, mode, col)
        if k in self._acc_art:
            return self._acc_art[k]
        src = self.accessories[acc]
        w, h = src.get_size()
        art = src.copy()
        box = src.get_bounding_rect()
        if mode == 'side':
            art.fill((0, 0, 0, 0), (0, 0, w // 2, h))
            if box.left < w // 2 and box.right > w // 2:
                arm = src.get_at((box.right - 2, box.top))
                pygame.draw.line(art, arm, (w // 2 - 4, box.top), (w // 2 - 1, box.top))
        elif mode == 'back':
            if acc not in C.ACCESSORY_BACK_STRAP:
                art = None
            else:
                art = pygame.Surface((w, h), pygame.SRCALPHA)
                art.blit(src, (0, box.top), (0, box.top, w, 1))
        if art is not None and col is not None:
            art = pygame.mask.from_surface(art).to_surface(setcolor=col + (255,), unsetcolor=(0, 0, 0, 0))
        self._acc_art[k] = art
        return art

    def _head_lift(self, skin, facing, acc, fx):
        """How far to raise a hat-type accessory so it rests on whatever tops
        the head in this look (0 on plain Lucky; up onto the hat for a cowboy)."""
        k = ('lift', skin, facing, acc, fx)
        if k not in self._acc_art:
            box = self.accessories[acc].get_bounding_rect()

            def head_top(look):
                # topmost row of the head under the accessory, in 16x24-box rows
                ref = self.look(look)[0][facing]['idle'][0]
                rw, rh = ref.get_size()
                bx, by = (rw - 16) // 2 + fx, rh - 24
                m = pygame.mask.from_surface(ref)
                cols = range(max(0, bx + box.left), min(rw, bx + box.right))
                for yy in range(rh):
                    if any(m.get_at((xx, yy)) for xx in cols):
                        return yy - by
                return None
            top, plain = head_top(skin), head_top(None)
            # only ever lift: a hat sticks up, a bald skin keeps the art's spot
            self._acc_art[k] = 0 if top is None or plain is None else min(0, top - plain)
        return self._acc_art[k]

    def _flash_col(self, frame):
        """The commonest colour in a hit-flash frame (white, then red)."""
        counts = {}
        w, h = frame.get_size()
        for yy in range(h):
            for xx in range(w):
                c = frame.get_at((xx, yy))
                if c.a:
                    counts[(c.r, c.g, c.b)] = counts.get((c.r, c.g, c.b), 0) + 1
        return max(counts, key=counts.get) if counts else None

    def _head_shift(self, frame, skin, facing):
        """How far this frame's head has moved from its facing's idle frame,
        found by sliding the idle head's silhouette over the frame and
        keeping the offset where the two differ least."""
        hit = self._shift.get(id(frame))
        if hit is not None and hit[0] is frame:
            return hit[1]
        ref = self.look(skin)[0][facing]['idle'][0]
        best = (0, 0)
        if frame is not ref:
            fw, fh = frame.get_size()
            rw, rh = ref.get_size()
            ox, oy = (fw - rw) // 2, fh - rh           # the idle frame, feet to feet
            y0 = max(0, rh - 24 - 2)                   # head and neck rows (and a hat brim)
            y1 = min(rh, rh - 24 + 14)
            head = pygame.mask.from_surface(ref.subsurface((0, y0, rw, y1 - y0)))
            box = pygame.mask.Mask((rw, y1 - y0), fill=True)
            fm = pygame.mask.from_surface(frame)
            n_head = head.count()
            best_cost = None
            for dy in range(-5, 6):
                for dx in range(-3, 4):
                    off = (ox + dx, oy + y0 + dy)
                    over = fm.overlap_area(head, off)
                    inside = fm.overlap_area(box, off)
                    cost = (n_head + inside - 2 * over) * 4 + abs(dx) + abs(dy)
                    if best_cost is None or cost < best_cost:
                        best_cost, best = cost, (dx, dy)
        self._shift[id(frame)] = (frame, best)
        return best

    def shadow_of(self, w):
        w = max(6, min(40, int(w)))
        if w not in self._shadows:
            s = pygame.Surface((w, max(3, w // 3)), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (0, 0, 0, 105), s.get_rect())
            self._shadows[w] = s
        return self._shadows[w]

    def cracked(self, img, seed):
        k = (id(img), seed % 3)
        if k not in self._cracked:
            s = img.copy()
            r = random.Random(seed)
            w, h = s.get_size()
            for _ in range(3):
                x, y = r.randrange(w // 4, 3 * w // 4), r.randrange(h // 3, h - 3)
                for _s in range(5):
                    if 0 <= x < w and 0 <= y < h and s.get_at((x, y))[3] > 0:
                        s.set_at((x, y), (230, 230, 240, 255) if _s % 2 else (8, 6, 10, 255))
                    x += r.choice((-1, 0, 1))
                    y += r.choice((-1, 1))
            self._cracked[k] = s
        return self._cracked[k]


# ------------------------------------------------------------------- arena
class Arena:
    def __init__(self, assets, room, dim=0.78):
        meta = assets.json('rooms', f'{room}.json')
        self.name = meta['name']
        self.room = room
        self.ox, self.oy = meta['ox'], meta['oy']
        raw = assets.image('rooms', f'{room}.png')
        self.bright = raw
        self.img = raw.copy()
        d = int(255 * dim)
        self.img.fill((d, d, d), special_flags=pygame.BLEND_RGB_MULT)
        self.size = raw.get_size()
        self.map = E.HeightMap(meta['heights'], meta['solid'], meta['stairs'])
        self.n = self.map.n
        self.start = tuple(meta['start'])
        self.occluders = self._cut_occluders(assets, room, meta.get('occluders', []))

    def _cut_occluders(self, assets, room, entries):
        """Cut every raised block / piece of furniture out of the room
        picture so it can be drawn over actors standing behind it."""
        if not entries:
            return []
        atlas = assets.image('rooms', f'{room}_occ.png')
        out = []
        for tx, ty, top, rx, ry, w, h, ax, ay in entries:
            pair = []
            for src in (self.img, self.bright):
                s = pygame.Surface((w, h), pygame.SRCALPHA)
                s.blit(src, (0, 0), (rx, ry, w, h))
                s.blit(atlas, (0, 0), (ax, ay, w, h), special_flags=pygame.BLEND_RGBA_MULT)
                pair.append(s)
            out.append(Occluder(tx, ty, top, rx, ry, pair[0], pair[1]))
        return out

    def proj(self, x, y, z=0.0):
        return E.iso(x, y, z, self.ox, self.oy)

    def walkable(self, tx, ty):
        return not self.map.wall(tx, ty)

    def find_open(self, x, y, max_r=10, level=None):
        tx0, ty0 = E.tile_of(x), E.tile_of(y)
        for r in range(0, max_r + 1):
            best = None
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    if max(abs(dx), abs(dy)) != r:
                        continue
                    tx, ty = tx0 + dx, ty0 + dy
                    if self.walkable(tx, ty) and (level is None or self.map.top(tx, ty) == level):
                        # prefer tiles with open neighbours
                        ok = sum(1 for ax, ay in ((1, 0), (-1, 0), (0, 1), (0, -1)) if self.walkable(tx + ax, ty + ay))
                        if ok >= 3:
                            d = dx * dx + dy * dy
                            if best is None or d < best[0]:
                                best = (d, tx, ty)
            if best:
                return float(best[1]), float(best[2])
        return None

    def draw(self, surf, cam, bright=False):
        surf.blit(self.bright if bright else self.img, (0, 0), (cam.ox, cam.oy, E.W, E.H))


class Occluder:
    """One tile's raised blocks / furniture, cut out of the room picture.
    Depth-sorted with the actors so it covers anything standing behind it."""

    __slots__ = ('tx', 'ty', 'top', 'rx', 'ry', 'dim', 'bright', 'w', 'h')
    show_bright = False

    def __init__(self, tx, ty, top, rx, ry, dim, bright):
        self.tx, self.ty, self.top = tx, ty, top
        self.rx, self.ry = rx, ry
        self.dim, self.bright = dim, bright
        self.w, self.h = dim.get_size()

    def visible(self, ox, oy):
        return self.rx - ox < E.W and self.rx + self.w - ox > 0 and \
            self.ry - oy < E.H and self.ry + self.h - oy > 0

    def draw(self, surf, ox, oy):
        surf.blit(self.bright if Occluder.show_bright else self.dim, (self.rx - ox, self.ry - oy))


# ------------------------------------------------------------- flow field
class FlowField:
    """BFS distance to the player over walkable tiles, respecting heights:
    an enemy can step to a tile at most 1 block higher (it climbs) or
    any amount lower. Computed in a window around the player.

    Built for speed, since it reruns whenever the cat changes tile:
    - a flat, padded copy of the height grid and each tile's open
      neighbours are worked out once per room (walls never change; only
      pillars and lifts in map.overrides do, and those are applied per build);
    - request() starts a new search and work() advances it a slice at a
      time, so a rebuild is spread over a few frames instead of one spike.
      Enemies follow the previous field until the new one is finished."""

    R = 22
    WALL = 99.0
    DIRS = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
            (1, 1, 1.4), (1, -1, 1.4), (-1, 1, 1.4), (-1, -1, 1.4))

    _static = {}                                # room -> (stride, base, adj), built once per room

    def __init__(self, hmap, key=None):
        self.map = hmap
        self.center = None
        self._job = None                        # (center, top, dist, queue) in progress
        cached = self._static.get(key) if key is not None else None
        if cached is None:
            cached = self._tables(hmap)
            if key is not None:
                self._static[key] = cached
        self.stride, self.base, self.adj = cached
        self.dist = [None] * (self.stride * self.stride)

    @classmethod
    def _tables(cls, hmap):
        """The padded height grid and each tile's open neighbours. Walls and
        base heights never change during a fight, so these are per room."""
        n = hmap.n
        N = n + 2                               # one wall tile of padding all round
        WALL = cls.WALL
        base = [WALL] * (N * N)
        for ty in range(n):
            for tx in range(n):
                h = hmap.h[ty][tx]
                if h > 0 and not hmap.solid[ty][tx]:
                    base[(ty + 1) * N + tx + 1] = float(h - 1)
        # open neighbours of every tile: (index offset, dx, dy, cost), in the
        # same order as DIRS, skipping walls and diagonals squeezed by walls
        adj = [()] * (N * N)
        for i in range(N * N):
            if base[i] >= WALL:
                continue
            out = []
            for dx, dy, c in cls.DIRS:
                v = i + dy * N + dx
                if base[v] >= WALL:
                    continue
                if dx and dy and (base[i + dx] >= WALL or base[i + dy * N] >= WALL):
                    continue
                out.append((dy * N + dx, dx, dy, c))
            adj[i] = tuple(out)
        return N, base, adj

    def build(self, tx, ty):
        """Rebuild right away (used when a fight starts)."""
        self.request(tx, ty)
        self.work(None)

    def request(self, tx, ty):
        """Start searching from tile (tx, ty) unless that search is done or running."""
        if self.center == (tx, ty) and self._job is None:
            return
        if self._job is not None and self._job[0] == (tx, ty):
            return
        m = self.map
        N = self.stride
        top = self.base[:]
        for (ox, oy), extra in m.overrides.items():
            if 0 <= ox < m.n and 0 <= oy < m.n:
                i = (oy + 1) * N + ox + 1
                if top[i] < self.WALL:
                    top[i] += extra
        dist = [None] * (N * N)
        q = deque()
        start = (ty + 1) * N + tx + 1
        if 0 <= start < N * N:
            dist[start] = 0
            q.append((start, tx, ty))
        self._job = ((tx, ty), top, dist, q)

    def work(self, budget=400):
        """Advance the running search by up to `budget` tiles (None: finish it)."""
        if self._job is None:
            return
        (tx, ty), top, dist, q = self._job
        adj = self.adj
        R = self.R
        pop, push = q.popleft, q.append
        left = budget if budget is not None else 1 << 30
        while q and left > 0:
            left -= 1
            u, ux, uy = pop()
            du = dist[u]
            tu = top[u]
            for off, dx, dy, cost in adj[u]:
                v = u + off
                if dist[v] is not None:
                    continue
                vx, vy = ux + dx, uy + dy
                if vx - tx > R or tx - vx > R or vy - ty > R or ty - vy > R:
                    continue
                # enemy walks v -> u: may climb at most 1
                if tu - top[v] > 1.01:
                    continue
                dist[v] = du + cost
                push((v, vx, vy))
        if not q:
            self.dist = dist
            self.center = (tx, ty)
            self._job = None

    def step(self, x, y):
        """Direction (world) from (x, y) toward the player along the field."""
        tx, ty = E.tile_of(x), E.tile_of(y)
        N = self.stride
        if not (-1 <= tx <= N - 2 and -1 <= ty <= N - 2):
            return None
        dist = self.dist
        i = (ty + 1) * N + tx + 1
        d0 = dist[i]
        if d0 is None:
            return None
        best = None
        for dx, dy, _ in self.DIRS:
            if not (-1 <= tx + dx <= N - 2 and -1 <= ty + dy <= N - 2):
                continue
            dv = dist[i + dy * N + dx]
            if dv is not None and dv < d0 and (best is None or dv < best[0]):
                best = (dv, tx + dx, ty + dy)
        if not best:
            return None
        return E.normalize(best[1] - x, best[2] - y)

    def get(self, tx, ty):
        """Distance from tile (tx, ty) to the player, or None."""
        N = self.stride
        if not (0 <= tx < N - 2 and 0 <= ty < N - 2):
            return None
        return self.dist[(ty + 1) * N + tx + 1]


# ---------------------------------------------------------------- the cat
class Player:
    def __init__(self, world, x, y):
        self.w = world
        self.body = E.Body(x, y, C.PLAYER_RADIUS)
        self.juice = A.Juice()
        self.face, self.flip = 'S', False
        self.aim = (0.0, 1.0)            # screen space
        self.svx = self.svy = 0.0        # screen-space velocity
        self.t = 0.0
        self.invuln = 0.0
        self.hurt_t = 9.0
        self.cool = [0.0, 0.0]
        self.attack_t = 9.0
        self.attack_suit = 'S'
        self.dodge_t = 0.0
        self.close_called = False   # one CLOSE CALL reward per dodge
        self.dodge_cd = 0.0
        self.dodge_dir = (0.0, 0.0)
        self.dash = None
        self.coyote = 0.0
        self.jump_buf = 0.0
        self.last_slot = None
        self.slot = 0                    # the hole card in your paw (Z / C)
        self.combo = 0
        self.combo_t = 0.0
        self.moving = False
        self.dmg_mult_t = 0.0
        self.alive = True
        self.trail_t = 0.0
        self.was_grounded = True
        self.accessory = None
        self.skin = None
        self.look = world.sprites.lucky

    def set_skin(self, skin):
        self.skin = skin
        self.look = self.w.sprites.look(skin)[0]

    @property
    def x(self):
        return self.body.x

    @property
    def y(self):
        return self.body.y

    @property
    def r(self):
        return self.body.r

    def scene(self):
        return self.w.arena.proj(self.body.x, self.body.y, self.body.z)

    def select(self, slot):
        if slot == self.slot:
            return
        self.slot = slot
        self.juice.squash(0.1)
        self.w.sound('flip', 0.45)
        hook = getattr(self.w.director, 'on_card_selected', None)
        if hook:
            hook(slot)

    def can_be_hit(self):
        return self.invuln <= 0 and self.dodge_t <= C.DODGE_TIME - C.DODGE_IFRAMES and not self.dash \
            and self.w.director.player_invuln <= 0

    # -- input -----------------------------------------------------------
    def control(self, dt, inp, allow_attack=True):
        w = self.w
        b = self.body
        self.t += dt
        px, py = w.cam.to_view(*self.scene())
        aim = inp.aim_vector((px, py - 10))
        mx, my = inp.move_vector()
        if aim:
            self.aim = aim
        elif mx or my:
            self.aim = (mx, my)
        self.face, self.flip = facing_from(*self.aim)

        # timers
        for i in range(2):
            self.cool[i] = max(0.0, self.cool[i] - dt)
        self.invuln = max(0.0, self.invuln - dt)
        self.hurt_t += dt
        self.attack_t += dt
        self.dodge_cd = max(0.0, self.dodge_cd - dt)
        self.dmg_mult_t = max(0.0, self.dmg_mult_t - dt)
        self.combo_t += dt
        if self.combo_t > C.COMBO_TIMEOUT and self.combo:
            self.combo = 0
        self.juice.update(dt)

        attacking = self.attack_t < 0.28
        can_cancel = (not attacking) or self.attack_t >= C.CANCEL_AFTER

        # jump (buffered, with coyote time)
        if inp.pressed('jump'):
            self.jump_buf = C.JUMP_BUFFER
        else:
            self.jump_buf = max(0.0, self.jump_buf - dt)
        if b.grounded:
            self.coyote = C.COYOTE
        else:
            self.coyote = max(0.0, self.coyote - dt)
        if self.jump_buf > 0 and self.coyote > 0 and can_cancel and not self.dash:
            w.physics.jump(b)
            b.grounded = False
            self.jump_buf = 0.0
            self.coyote = 0.0
            self.juice.stretch(0.18)
            w.sound('jump', 0.6)
            w.dust(b.x, b.y, b.z, 4)

        # dodge
        if inp.pressed('dodge') and self.dodge_cd <= 0 and self.dodge_t <= 0 and can_cancel and not self.dash:
            d = (mx, my) if (mx or my) else self.aim
            self.dodge_dir = world_dir_from_screen(*d)
            dist = C.DODGE_DIST + (2.0 if w.director.has_rule('long_roll') else 0.0)
            self.dodge_speed = dist / C.DODGE_TIME
            self.dodge_t = C.DODGE_TIME
            self.close_called = False
            self.dodge_cd = w.director.dodge_cooldown() if hasattr(w.director, 'dodge_cooldown') \
                else C.DODGE_COOLDOWN
            self.juice.squash(0.25)
            w.sound('dodge', 0.6)
            w.dust(b.x, b.y, b.z, 5)
            self.attack_t = 9.0

        # pick a card: it stays in your paw until you switch
        if inp.pressed('card1'):
            self.select(0)
        elif inp.pressed('card2'):
            self.select(1)
        elif inp.pressed('swap'):
            self.select(1 - self.slot)

        # attacks: the picked card fires only while X / left click / RT is held (no auto-fire)
        if allow_attack and not self.dash and self.dodge_t <= 0 and self.cool[self.slot] <= 0:
            if inp.held('attack'):
                w.fire(self.slot)

        # movement
        if self.dash:
            self._dash(dt)
        elif self.dodge_t > 0:
            self.dodge_t -= dt
            dx, dy = self.dodge_dir
            w.physics.move(b, dx * self.dodge_speed * dt, dy * self.dodge_speed * dt)
        else:
            target_x, target_y = mx * C.PLAYER_SPEED, my * C.PLAYER_SPEED
            acc = C.PLAYER_SPEED / C.PLAYER_ACCEL_TIME * dt
            self.svx = E.approach(self.svx, target_x, acc)
            self.svy = E.approach(self.svy, target_y, acc)
            wx, wy = E.screen_dir_to_world(self.svx, self.svy)
            if wx or wy:
                w.physics.move(b, wx * dt, wy * dt)
            self.moving = abs(self.svx) + abs(self.svy) > 10

        landed = w.physics.update_z(b, dt)
        if landed:
            self.juice.squash(0.2)
            w.sound('land', 0.4)
            w.dust(b.x, b.y, b.z, 3)

    # -- weapons that move the cat ---------------------------------------
    def start_dash(self, wdx, wdy, dist, on_step):
        self.dash = dict(dx=wdx, dy=wdy, left=dist, speed=dist / C.DASH_TIME, on_step=on_step,
                         x0=self.body.x, y0=self.body.y, z0=self.body.z)
        self.invuln = max(self.invuln, C.DASH_IFRAMES)
        self.juice.stretch(0.25)

    def _dash(self, dt):
        d = self.dash
        step = min(d['left'], d['speed'] * dt)
        ox, oy = self.body.x, self.body.y
        blocked = self.w.physics.move(self.body, d['dx'] * step, d['dy'] * step)
        d['left'] -= step
        d['on_step'](ox, oy, self.body.x, self.body.y)
        self.trail_t -= dt
        if self.trail_t <= 0:
            self.trail_t = 0.03
            sx, sy = self.scene()
            self.w.fx.add(A.AfterImage(self.w.sprites.assets.white(self.frame(), (120, 240, 170)), sx, sy, 0.22, 140))
        if d['left'] <= 1e-3 or (blocked and abs(self.body.x - ox) + abs(self.body.y - oy) < 1e-4):
            self.dash = None
            self.juice.squash(0.25)
            self.w.dust(self.body.x, self.body.y, self.body.z, 5)

    # -- getting hit -----------------------------------------------------
    def close_call(self):
        """Rolled clean through a hit: a beat of freeze, a whoosh and a reward."""
        w = self.w
        self.close_called = True
        sx, sy = self.scene()
        w.engine.hitstop(4)
        w.sound('closecall', 0.8)
        w.pops.add(sx, sy - 30, 'CLOSE CALL!', (150, 255, 220), scale=1.3, life=0.8, vy=-30)
        w.particles.stars(sx, sy - 12, (150, 255, 220), 8, speed=(50, 120))
        w.fx.add(A.RingFX(sx, sy - 4, 4, 22, 0.25, (150, 255, 220), 2))
        d = w.director
        if hasattr(d, 'on_close_call'):
            d.on_close_call()

    def hurt(self, src_x, src_y):
        w = self.w
        if not self.can_be_hit() or not self.alive:
            if self.alive and self.dodge_t > C.DODGE_TIME - C.DODGE_IFRAMES and not self.close_called:
                self.close_call()
            return False
        soaked = w.director.on_player_hit() == 'armor'
        self.invuln = C.INVULN_TIME
        dx, dy = E.normalize(self.body.x - src_x, self.body.y - src_y)
        w.physics.move(self.body, dx * 0.25, dy * 0.25)
        sdx, sdy = E.world_dir_to_screen(dx, dy)
        sx, sy = self.scene()
        if soaked:
            # armor plate takes it: a clank, a blue flash, and the combo lives on
            self.juice.hit(sdx * 0.12, sdy * 0.12, flash=0.03, wob=6)
            w.engine.add_shake(2)
            w.engine.hitstop(2)
            w.engine.flash.trigger((90, 170, 255), 60, 0.15)
            w.pops.add(sx, sy - 26, 'BLOCK', (120, 200, 255), scale=1.0)
            w.particles.sparks(sx, sy - 12, (150, 210, 255), 10)
            w.sound('thud', 0.8)
            return True
        self.hurt_t = 0.0
        self.combo = 0
        self.juice.hit(sdx * 0.2, sdy * 0.2, flash=0.04, wob=10)
        w.engine.add_shake(4)
        w.engine.hitstop(3)
        w.engine.flash.trigger((229, 40, 60), 90, 0.2)
        w.pops.add(sx, sy - 26, '-1', (240, 70, 80), scale=1.2)
        w.particles.sparks(sx, sy - 12, (240, 60, 80), 12)
        w.sound('hurt', 0.9)
        return True

    # -- drawing ---------------------------------------------------------
    def frame(self):
        S = self.look[self.face]
        if self.hurt_t < 0.31:
            ms = self.hurt_t
            k = 0 if ms < 0.04 else 1 if ms < 0.11 else 2 if ms < 0.2 else 3
            return S['hurt'][k]
        if self.attack_t < 0.28:
            k = min(3, int(self.attack_t / 0.07))
            return S['attack'][self.attack_suit][k]
        b = self.body
        if not b.grounded:
            if b.vz > 4:
                return S['air'][2]
            if b.vz > -2:
                return S['air'][3]
            return S['air'][4]
        if self.dodge_t > 0:
            return S['air'][2]
        if self.moving:
            return S['run'][int(self.t * 10) % 4]
        return S['idle'][int(self.t * 1.6) % 2]

    def draw_ground(self, surf, ox, oy):
        b = self.body
        gx, gy = self.w.arena.proj(b.x, b.y, b.ground)
        ring = self.w.sprites.ring
        surf.blit(ring, (int(gx - ox - ring.get_width() / 2), int(gy - oy - ring.get_height() / 2)))

    def draw(self, surf, ox, oy):
        b = self.body
        sx, sy = self.scene()
        img = self.frame()
        sxs, sys_ = self.juice.scale
        rot = self.juice.rot
        if self.dodge_t > 0:
            rot = (1 - self.dodge_t / C.DODGE_TIME) * 360 * (-1 if self.flip else 1)
            sys_ *= 0.8
        if self.dash:
            sxs, sys_ = 1.25, 0.8
        # the accessory is fitted to every frame and facing (see Sprites.dressed),
        # and goes on first so the flicker outline and hit flash wrap it too
        if self.accessory:
            img = self.w.sprites.dressed(img, self.accessory)
        # invulnerability flicker
        if self.invuln > 0 and self.hurt_t > 0.31 and int(self.invuln * 14) % 2 == 0:
            img = self.w.sprites.assets.outlined(img, (238, 46, 66))
        white = self.w.sprites.assets.white(img) if self.juice.flash > 0 else None
        kx, ky = self.juice.offset
        alpha = 255
        if getattr(self.w.director, 'ghost_t', 0) > 0:
            # a ghost: see-through, bobbing, tinted pale blue
            img = self.w.sprites.assets.tinted(img, (150, 230, 255), 0.5)
            alpha = 110 + int(40 * math.sin(self.t * 6))
            ky -= 3 + 2 * math.sin(self.t * 4)
        A.draw_sprite(surf, img, sx - ox + kx, sy - oy + 2 + ky, sxs, sys_, rot, self.flip, white=white, alpha=alpha)


# ----------------------------------------------------------------- enemies
class Enemy:
    boss = False
    atk_mult = 1.0

    def __init__(self, world, kind, x, y, hp_mult=1.0, speed_mult=1.0, tell_cut=0.0, entry=0.5, atk_mult=1.0):
        d = C.ENEMIES[kind]
        self.w = world
        self.kind = kind
        self.d = d
        self.suit = d['suit']
        self.elite = d['elite']
        self.max_hp = self.hp = d['hp'] * hp_mult
        self.body = E.Body(x, y, d['r'])
        self.body.flying = d['fly']
        self.body.hover = 0.9 if d['fly'] else 0.0
        self.body.z = world.arena.map.top_at(x, y)
        if self.body.z > 50:
            self.body.z = 0.0
        self.body.ground = self.body.z
        self.speed = d['speed'] * speed_mult
        self.tell = max(0.3, d['tell'] - tell_cut)
        self.atk_mult = atk_mult        # >1 = shorter waits between attacks (tells unchanged)
        self.frames = world.sprites.enemy[kind]
        self.juice = A.Juice()
        self.state = 'enter'
        self.t = entry
        self.entry = entry
        self.anim_t = random.random() * 4
        self.cd = random.uniform(0.6, 1.8) / atk_mult
        self.alive = True
        self.dir = (1.0, 0.0)
        self.lock = (1.0, 0.0)
        self.freeze = 0.0
        self.kvx = self.kvy = 0.0
        self.climb = None
        self.hit_player = False
        self.shield = 0.0
        self.value = random.randint(1, 10)
        self.group = None
        self.age = 0.0
        self.seed = random.randint(0, 999)
        self.hit_once = False
        self.flip = False
        self.split = kind == 'cutter'
        self.scale = 1.0
        self.burn_hit = 0.0

    @property
    def x(self):
        return self.body.x

    @property
    def y(self):
        return self.body.y

    @property
    def r(self):
        return self.body.r

    def scene(self):
        return self.w.arena.proj(self.body.x, self.body.y, self.body.z)

    def img(self):
        return self.frames[int(self.anim_t * 7) % 4]

    def height_px(self):
        return self.frames[0].get_height() * self.scale

    # -- AI ----------------------------------------------------------------
    def update(self, dt):
        w = self.w
        b = self.body
        p = w.player
        self.age += dt
        self.juice.update(dt)
        self.shield = max(0.0, self.shield - dt)
        self.burn_hit = max(0.0, self.burn_hit - dt)
        # knockback
        if abs(self.kvx) + abs(self.kvy) > 0.01:
            w.physics.move(b, self.kvx * dt, self.kvy * dt)
            k = math.exp(-dt * 10)
            self.kvx *= k
            self.kvy *= k
        w.physics.update_z(b, dt)
        if self.freeze > 0:
            self.freeze -= dt
            return
        self.anim_t += dt
        dx, dy = p.body.x - b.x, p.body.y - b.y
        dist = math.hypot(dx, dy)
        to_p = (dx / dist, dy / dist) if dist > 1e-6 else (1.0, 0.0)
        sdx, _ = E.world_dir_to_screen(*to_p)
        if self.state not in ('attack',):
            self.flip = sdx < 0
        self.t -= dt
        st = self.state
        atk = self.d['attack']
        if st == 'enter':
            if self.t <= 0:
                self.state = 'move'
            return
        if st == 'climb':
            if self.t <= 0:
                tx, ty = self.climb
                b.z = w.arena.map.top(tx, ty)
                b.ground = b.z
                b.grounded = True
                b.x = E.lerp(b.x, tx, 0.6)
                b.y = E.lerp(b.y, ty, 0.6)
                self.climb = None
                self.state = 'move'
            return
        if st == 'move':
            self.cd -= dt
            self._steer(dt, to_p, dist, atk)
            rng = {'lunge': 1.9, 'pass': 3.6, 'charge': 5.0, 'shoot': 6.5, 'seek': 0.9, 'spread': 7.0,
                   'hop': 1.8, 'slam': 1.9, 'swing': 1.6, 'summon': 9.0}[atk]
            if self.cd <= 0 and dist < rng and abs(p.body.z - b.z) < 1.6 and w.director.enemies_may_attack():
                self.state = 'tell'
                self.t = self.tell
                self.lock = to_p
                self.juice.squash(0.15)
            if atk == 'seek' and self.age > 4.0 and self.state == 'move':
                self.state = 'tell'
                self.t = self.tell
            return
        if st == 'tell':
            if self.t <= 0:
                self._attack(to_p, dist)
            return
        if st == 'attack':
            self._attack_update(dt, to_p, dist)
            return
        if st == 'recover':
            if self.t <= 0:
                self.state = 'move'
                self.cd = (random.uniform(0.8, 1.6) if not self.elite else random.uniform(1.4, 2.4)) / self.atk_mult
            else:
                self._steer(dt * 0.3, to_p, dist, atk)

    def _speed(self):
        w = self.w
        sp = self.speed * w.director.enemy_speed_mult()
        sx, sy = w.cam.to_view(*self.scene())
        if sx < -20 or sx > E.W + 20 or sy < -30 or sy > E.H + 30:
            sp *= 1.8      # hurry in from off screen
        return sp

    def _steer(self, dt, to_p, dist, atk):
        w = self.w
        b = self.body
        sp = self._speed()
        want = to_p
        if atk in ('shoot', 'spread', 'summon'):
            keep = 4.5 if atk != 'summon' else 5.5
            if dist < keep - 1:
                want = (-to_p[0], -to_p[1])
            elif dist < keep + 1:
                want = (-to_p[1], to_p[0]) if (self.seed % 2) else (to_p[1], -to_p[0])
                sp *= 0.5
        elif not b.flying and dist > 2.5:
            f = w.flow.step(b.x, b.y)
            if f:
                want = f
        if atk == 'hop':
            # imps travel in short hops
            if b.grounded and random.random() < dt * 3:
                w.physics.jump(b, 7.0)
            if b.grounded:
                sp *= 0.4
        self.dir = want
        moved_x, moved_y = b.x, b.y
        w.physics.move(b, want[0] * sp * dt, want[1] * sp * dt)
        if b.ledge and b.grounded and self.state == 'move':
            tx, ty = b.ledge
            if w.arena.map.top(tx, ty) - b.z <= 1.01:
                if self.kind in C.FREE_CLIMBERS:
                    w.physics.jump(b, 9.0)
                else:
                    self.state = 'climb'
                    self.climb = (tx, ty)
                    self.t = C.CLIMB_TIME['elite' if self.elite else 'fodder']
        if b.wall_hit and abs(b.x - moved_x) + abs(b.y - moved_y) < 1e-4:
            # slide around obstacles by trying a side step
            side = (-want[1], want[0]) if self.seed % 2 else (want[1], -want[0])
            w.physics.move(b, side[0] * sp * dt, side[1] * sp * dt)

    def _attack(self, to_p, dist):
        w = self.w
        atk = self.d['attack']
        self.state = 'attack'
        self.hit_player = False
        self.juice.stretch(0.2)
        self.lock = to_p
        if atk in ('lunge', 'hop'):
            self.t = 0.2
            self.atk_speed = 2.0 / 0.2
        elif atk == 'pass':
            self.t = 0.45
            self.atk_speed = 12.0
        elif atk == 'charge':
            self.t = 0.6
            self.atk_speed = 10.0
            w.sound('whoosh', 0.5)
        elif atk == 'shoot':
            w.enemy_shot(self, to_p, 4.5, 'heart')
            self.state, self.t = 'recover', 2.0
            w.sound('shot_e', 0.3)
        elif atk == 'spread':
            for a in (-0.3, 0, 0.3):
                c, s = math.cos(a), math.sin(a)
                w.enemy_shot(self, (to_p[0] * c - to_p[1] * s, to_p[0] * s + to_p[1] * c), 7.0, 'arrow')
            w.sound('shot_e', 0.4)
            self.state, self.t = 'recover', 0.3
            self._teleport_after = True
            w.after(0.35, self._teleport)
        elif atk == 'seek':
            w.explode(self.body.x, self.body.y, 1.1, self.suit)
            self.alive = False
            w.director.on_enemy_gone(self)
        elif atk == 'slam':
            w.ring_hazard(self.body.x, self.body.y, 0.3, 2.5, 0.4, C.SUIT_COL['D'])
            w.engine.add_shake(3)
            w.sound('thud', 0.7)
            self.state, self.t = 'recover', 1.0
        elif atk == 'swing':
            ang = param_angle(*to_p)
            sx, sy = self.scene()
            w.fx.add(A.ArcFX(sx, sy - 8, ang, math.radians(140), 1.7 * ISO_R, 0.2, C.SUIT_COL['C'], 0.5))
            p = w.player
            if dist < 1.8 and abs(p.body.z - self.body.z) < 1.2:
                p.hurt(self.body.x, self.body.y)
            w.sound('swish_e', 0.4)
            self.state, self.t = 'recover', 0.7
        elif atk == 'summon':
            for _ in range(2):
                a = random.uniform(0, math.pi * 2)
                w.spawn_enemy('sprout', self.body.x + math.cos(a) * 1.2, self.body.y + math.sin(a) * 1.2, entry=0.4)
            sx, sy = self.scene()
            w.fx.add(A.RingFX(sx, sy, 2, 30, 0.35, C.SUIT_COL['C']))
            self.state, self.t = 'recover', 4.0

    def _teleport(self):
        if not self.alive:
            return
        w = self.w
        p = w.player
        for _ in range(10):
            a = random.uniform(0, math.pi * 2)
            d = random.uniform(5, 7)
            spot = w.arena.find_open(p.body.x + math.cos(a) * d, p.body.y + math.sin(a) * d, 3)
            if spot:
                sx, sy = self.scene()
                w.particles.burst(sx, sy - 12, 14, [C.SUIT_COL['H'], WHITE], speed=(30, 80), grav=0)
                self.body.x, self.body.y = spot
                self.body.z = w.arena.map.top_at(*spot)
                self.juice.pop(0.4)
                break

    def _attack_update(self, dt, to_p, dist):
        w = self.w
        b = self.body
        p = w.player
        atk = self.d['attack']
        if atk in ('lunge', 'hop', 'pass', 'charge'):
            w.physics.move(b, self.lock[0] * self.atk_speed * dt, self.lock[1] * self.atk_speed * dt)
            if not self.hit_player and E.dist((b.x, b.y), (p.body.x, p.body.y)) < b.r + p.r + 0.15 \
                    and abs(p.body.z - b.z) < 0.9:
                if p.hurt(b.x, b.y):
                    self.hit_player = True
            if self.t <= 0:
                self.state = 'recover'
                self.t = 0.6 if atk != 'charge' else 1.0
        elif self.t <= 0:
            self.state = 'recover'
            self.t = 0.5

    # -- drawing ---------------------------------------------------------
    def draw_ground(self, surf, ox, oy):
        b = self.body
        gx, gy = self.w.arena.proj(b.x, b.y, b.ground)
        sh = self.w.sprites.shadow_of(self.frames[0].get_width() * 0.7 * self.scale)
        surf.blit(sh, (int(gx - ox - sh.get_width() / 2), int(gy - oy - sh.get_height() / 2)))
        if self.elite:
            col = C.SUIT_COL[self.suit]
            rw = int(self.frames[0].get_width() * 0.9 * self.scale)
            rect = pygame.Rect(0, 0, rw, rw // 2)
            rect.center = (int(gx - ox), int(gy - oy))
            pygame.draw.ellipse(surf, col, rect, 1)
            t = self.anim_t * 2
            for k in range(6):
                a = t + k * math.pi / 3
                surf.fill(col, (int(gx - ox + math.cos(a) * rw / 2) - 1, int(gy - oy + math.sin(a) * rw / 4) - 1, 2, 2))
        if self.state == 'tell' and self.d['attack'] == 'slam':
            rect = pygame.Rect(0, 0, int(2.5 * 2 * ISO_R), int(2.5 * ISO_R))
            rect.center = (int(gx - ox), int(gy - oy))
            if int(self.t * 20) % 2:
                pygame.draw.ellipse(surf, (255, 220, 140), rect, 1)

    def draw(self, surf, ox, oy):
        b = self.body
        sx, sy = self.scene()
        img = self.img()
        if self.hp < self.max_hp * 0.5 and not self.boss:
            img = self.w.sprites.cracked(img, self.seed)
        sxs, sys_ = self.juice.scale
        lift = 0
        alpha = 255
        if self.state == 'enter':
            k = max(0.0, self.t / self.entry)
            lift = -int(k * 12) if not b.flying else int(k * 30)
            alpha = int(255 * (1 - k))
        if self.state == 'climb':
            lift = int((1 - self.t / C.CLIMB_TIME['elite' if self.elite else 'fodder']) * 12)
        white = None
        if self.juice.flash > 0:
            white = self.w.sprites.assets.white(img)
        elif self.state == 'tell' and int(self.t * 18) % 2 == 0:
            white = self.w.sprites.assets.white(img)
        elif self.freeze > 0:
            img = self.w.sprites.assets.tinted(img, (150, 210, 255), 0.55)
        if self.scale != 1.0:
            sxs *= self.scale
            sys_ *= self.scale
        kx, ky = self.juice.offset
        A.draw_sprite(surf, img, sx - ox + kx, sy - oy + 2 - lift + ky, sxs, sys_, self.juice.rot,
                      self.flip, alpha=alpha, white=white)
        if self.shield > 0:
            rect = pygame.Rect(0, 0, img.get_width() + 6, img.get_height() + 4)
            rect.midbottom = (int(sx - ox), int(sy - oy + 4))
            pygame.draw.ellipse(surf, C.SUIT_COL['C'], rect, 1)
        if self.elite and self.hp < self.max_hp:
            self._bar(surf, sx - ox, sy - oy - self.height_px() - 4, 5)
        if self.w.director.show_values and not self.elite:
            self.w.engine.font.draw(surf, str(self.value), sx - ox, sy - oy - self.height_px() - 8,
                                    (243, 235, 216), align='center')

    def _bar(self, surf, x, y, segs):
        w = segs * 4 + 1
        surf.fill((10, 8, 14), (int(x - w / 2 - 1), int(y), w + 2, 5))
        frac = self.hp / self.max_hp
        for i in range(segs):
            on = (i + 1) / segs <= frac + 1e-6 or (i / segs < frac)
            surf.fill(C.SUIT_COL[self.suit] if on else (60, 52, 70), (int(x - w / 2 + 1 + i * 4), int(y + 1), 3, 3))


# ------------------------------------------------------------------- boss
class Boss(Enemy):
    boss = True

    def __init__(self, world, floor, x, y, hp, suit_order, phase2_suit):
        self.w = world
        self.kind = 'boss'
        info = C.boss_for_floor(floor)
        self.info = info
        self.armor = C.boss_armor(floor)          # damage share taken while closed
        atk = getattr(world.director, 'enemy_attack_mult', lambda: 1.0)()
        self.pace = C.boss_pace(floor) / atk      # >1 = slower attacks
        self.spawn_every = C.boss_spawn_every(floor)
        self.name = info['name']
        self.is_house = info['sprite'] is None
        self.d = dict(attack='boss', tell=0.8)
        self.max_hp = self.hp = float(hp)
        self.body = E.Body(x, y, 0.8)
        self.body.z = world.arena.map.top_at(x, y)
        self.body.ground = self.body.z
        self.juice = A.Juice()
        self.state = 'enter'
        self.t = 1.2
        self.entry = 1.2
        self.anim_t = 0.0
        self.alive = True
        self.freeze = 0.0
        self.kvx = self.kvy = 0.0
        self.shield = 0.0
        self.burn_hit = 0.0
        self.value = 0
        self.group = None
        self.age = 0.0
        self.seed = 1
        self.flip = False
        self.scale = 1.0
        self.elite = True
        self.split = False
        self.open_t = 0.0
        self.atk_i = 0
        self.spawn_t = self.spawn_every
        self.cd = 2.0 * self.pace
        self.current = None
        self.courtiers = []
        self.phase2_suit = phase2_suit
        self.suit_order = suit_order        # for the House: royals in order
        self.phase = 1
        self.stage = 0
        self.speed = 1.5
        if self.is_house:
            self._become_royal(suit_order[0], announce=False)
        else:
            self.suit = phase2_suit
            self.attacks = list(info['attacks'])
            img = world.sprites.props[info['sprite']]
            sc = info['scale']
            self.frames = [world.sprites.assets.scaled(img, sc)] * 4
        self.max_frames_h = self.frames[0].get_height()

    def _become_royal(self, suit, announce=True):
        r = C.ROYALS[suit]
        self.suit = suit
        self.royal = r
        self.attacks = list(r['attacks'])
        img = self.w.sprites.royal[r['sprite']]
        self.frames = [img] * 4
        self.atk_i = 0
        if announce:
            self.w.director.on_boss_phase(r['name'], suit)

    @property
    def weak(self):
        if hasattr(self, 'royal') and (self.phase > 1 or self.is_house):
            return self.royal['weak']
        return OPPOSITE[self.suit]

    def img(self):
        return self.frames[0]

    def height_px(self):
        return self.frames[0].get_height()

    def update(self, dt):
        w = self.w
        b = self.body
        p = w.player
        self.age += dt
        self.anim_t += dt
        self.juice.update(dt)
        self.open_t = max(0.0, self.open_t - dt)
        w.physics.update_z(b, dt)
        if abs(self.kvx) + abs(self.kvy) > 0.01:
            w.physics.move(b, self.kvx * dt, self.kvy * dt)
            self.kvx *= math.exp(-dt * 10)
            self.kvy *= math.exp(-dt * 10)
        if self.freeze > 0:
            self.freeze -= dt
            return
        self.t -= dt
        if self.state == 'enter':
            if self.t <= 0:
                self.state = 'move'
            return
        # phases
        frac = self.hp / self.max_hp
        if self.is_house:
            stage = min(4, int((1 - frac) / 0.2))
            if stage > self.stage:
                self.stage = stage
                if stage < 4:
                    self._become_royal(self.suit_order[stage])
                else:
                    self.attacks = ['reap', 'kiss', 'gems', 'uproot', 'execute', 'swarm']
                    self.atk_i = 0
                    w.director.on_boss_phase('ALL IN', None)
                self._intermission()
                return
        elif self.phase == 1 and frac <= 0.5:
            self.phase = 2
            self._become_royal(self.phase2_suit)
            self._intermission()
            return
        # summon fodder of its suit
        self.spawn_t -= dt
        if self.spawn_t <= 0:
            self.spawn_t = self.spawn_every
            w.director.boss_spawn(self.suit)
        dx, dy = p.body.x - b.x, p.body.y - b.y
        dist = math.hypot(dx, dy) or 1
        to_p = (dx / dist, dy / dist)
        self.flip = E.world_dir_to_screen(*to_p)[0] < 0
        if self.state == 'move':
            # drift to a comfortable distance and circle
            want = to_p if dist > 5 else ((-to_p[0], -to_p[1]) if dist < 3 else (-to_p[1], to_p[0]))
            sp = self.speed * (0.6 if self.open_t > 0 else 1.0)
            w.physics.move(b, want[0] * sp * dt, want[1] * sp * dt)
            self.cd -= dt
            if self.cd <= 0 and self.open_t <= 0:
                self.current = self.attacks[self.atk_i % len(self.attacks)]
                self.atk_i += 1
                self.state = 'tell'
                self.t = 0.8 if self.stage < 4 else 1.0
                self.juice.squash(0.15)
                w.sound('warn', 0.6)
        elif self.state == 'tell':
            if self.t <= 0:
                self.state = 'attack'
                self.t = 0.5
                self._do(self.current, to_p, dist)
        elif self.state == 'attack':
            if getattr(self, 'charging', None):
                cx, cy = self.charging['dir']
                w.physics.move(b, cx * 9 * dt, cy * 9 * dt)
                if E.dist((b.x, b.y), (p.body.x, p.body.y)) < 1.2 and abs(p.body.z - b.z) < 1:
                    p.hurt(b.x, b.y)
                if self.t <= 0:
                    face = random.randint(1, 6)
                    w.ring_hazard(b.x, b.y, 0.3, face * 0.9 + 0.6, 0.45, C.SUIT_COL['D'])
                    w.director.stamp_small(f'ROLLED {face}!', C.IVORY)
                    w.engine.add_shake(4)
                    w.sound('thud', 0.8)
                    self.charging = None
                    self._recover()
            elif self.t <= 0:
                self._recover()
        elif self.state == 'recover':
            if self.t <= 0:
                self.state = 'move'
                self.cd = random.uniform(1.4, 2.4) * (1.3 if self.stage == 4 else 1.0) * self.pace

    def _recover(self):
        self.state = 'recover'
        self.t = 0.4
        self.open_t = C.BOSS_OPEN_TIME
        self.w.director.on_boss_open()

    def _intermission(self):
        b = self.body
        self.state = 'enter'
        self.t = self.entry = 1.2
        self.juice.pop(0.5)
        sx, sy = self.scene()
        self.w.particles.confetti(sx, sy - 30, 30)
        self.w.engine.add_shake(6)
        self.w.engine.hitstop(5)
        self.w.clear_hazards()
        self.open_t = 0
        self.cd = 1.5

    def _do(self, name, to_p, dist):
        w = self.w
        b = self.body
        p = w.player
        col = C.SUIT_COL[self.suit]
        if name == 'lever':
            w.ring_hazard(b.x, b.y, 0.5, 5.0, 0.7, C.GOLD)
            w.engine.add_shake(5)
            w.sound('thud', 0.9)
        elif name == 'coins':
            base = math.atan2(to_p[1], to_p[0])
            for arc in (-0.5, 0, 0.5):
                for k in range(5):
                    a = base + arc + (k - 2) * 0.08
                    w.enemy_shot(self, (math.cos(a), math.sin(a)), 5.0 + k * 0.6, 'coin')
            w.sound('coins', 0.7)
        elif name == 'jackpot':
            for _ in range(8):
                a = random.uniform(0, math.pi * 2)
                d = random.uniform(0, 4)
                w.zone_hazard(p.body.x + math.cos(a) * d, p.body.y + math.sin(a) * d, 0.8, 1.0, 0.15, C.GOLD, 'coin')
            w.zone_hazard(p.body.x, p.body.y, 0.8, 1.0, 0.15, C.GOLD, 'coin')
        elif name == 'ball':
            w.enemy_shot(self, to_p, 7.0, 'ball', life=6.0, r=0.55, bounce=True)
        elif name == 'roulette':
            for _ in range(10):
                a = random.uniform(0, math.pi * 2)
                d = random.uniform(0.5, 5)
                c = (220, 40, 50) if random.random() < 0.5 else (30, 30, 36)
                w.zone_hazard(p.body.x + math.cos(a) * d, p.body.y + math.sin(a) * d, 0.9, 1.5, 2.0, c, 'fire')
        elif name == 'roll':
            self.charging = dict(dir=to_p)
            self.t = min(1.0, dist / 9 + 0.2)
            w.sound('whoosh', 0.7)
        elif name == 'cards':
            # a row of flying cards crossing the room past the player
            perp = (-to_p[1], to_p[0])
            for k in range(-4, 5):
                sx0 = p.body.x - to_p[0] * 8 + perp[0] * k * 0.9
                sy0 = p.body.y - to_p[1] * 8 + perp[1] * k * 0.9
                w.enemy_shot(None, to_p, 5.0, 'card', x=sx0, y=sy0, z=p.body.z + 0.4, life=4.0)
            w.sound('deal', 0.8)
        elif name == 'reap':
            w.ring_hazard(b.x, b.y, 0.5, 10.0, 1.6, col, low=True)
            w.ring_hazard(b.x, b.y, 0.5, 10.0, 1.6, (200, 220, 255), high=True, delay=0.6)
            w.sound('whoosh', 0.9)
        elif name == 'execute':
            tx, ty = p.body.x, p.body.y
            w.zone_hazard(tx, ty, 1.3, 1.0, 0.2, col, 'mark', on_fire=lambda: self._slam_at(tx, ty))
        elif name == 'kiss':
            for k in range(4):
                a = math.atan2(to_p[1], to_p[0]) + (k - 1.5) * 0.6
                w.enemy_shot(self, (math.cos(a), math.sin(a)), 4.2, 'heart', homing=2.2, life=5.0)
            w.sound('shot_e', 0.6)
        elif name == 'court':
            for k in range(3):
                a = k * math.pi * 2 / 3
                e = w.spawn_enemy('cherub', b.x + math.cos(a) * 1.5, b.y + math.sin(a) * 1.5, entry=0.5)
                if e:
                    self.courtiers.append(e)
        elif name == 'gems':
            for _ in range(6):
                a = random.uniform(0, math.pi * 2)
                d = random.uniform(0, 4)
                gx, gy = p.body.x + math.cos(a) * d, p.body.y + math.sin(a) * d
                w.zone_hazard(gx, gy, 0.7, 1.1, 0.15, col, 'gem',
                              on_fire=lambda gx=gx, gy=gy: w.ring_hazard(gx, gy, 0.3, 1.6, 0.35, col))
        elif name == 'garden':
            w.crystal_garden(p.body.x, p.body.y)
        elif name == 'shatter':
            tx, ty = p.body.x, p.body.y
            w.zone_hazard(tx, ty, 1.4, 0.9, 0.2, col, 'mark', on_fire=lambda: self._slam_at(tx, ty))
        elif name == 'uproot':
            w.ring_hazard(b.x, b.y, 0.5, 4.5, 0.6, col)
            w.engine.add_shake(5)
            w.sound('thud', 1.0)
        elif name == 'swarm':
            for k in range(6):
                a = k * math.pi / 3
                w.spawn_enemy('sprout', p.body.x + math.cos(a) * 3, p.body.y + math.sin(a) * 3, entry=0.6)

    def _slam_at(self, x, y):
        w = self.w
        b = self.body
        spot = w.arena.find_open(x, y, 3)
        if spot:
            sx, sy = self.scene()
            w.particles.burst(sx, sy - 20, 16, [C.SUIT_COL[self.suit], WHITE], speed=(30, 90), grav=0)
            b.x, b.y = spot
            b.z = w.arena.map.top_at(*spot)
        w.ring_hazard(b.x, b.y, 0.3, 2.2, 0.35, C.SUIT_COL[self.suit])
        w.engine.add_shake(5)
        w.sound('thud', 0.9)

    def draw_ground(self, surf, ox, oy):
        b = self.body
        gx, gy = self.w.arena.proj(b.x, b.y, b.ground)
        sh = self.w.sprites.shadow_of(40)
        surf.blit(sh, (int(gx - ox - sh.get_width() / 2), int(gy - oy - sh.get_height() / 2)))
        col = C.SUIT_COL[self.suit]
        rw = 60
        rect = pygame.Rect(0, 0, rw, rw // 2)
        rect.center = (int(gx - ox), int(gy - oy))
        pygame.draw.ellipse(surf, col, rect, 1)
        pygame.draw.ellipse(surf, col, rect.inflate(-10, -5), 1)
        t = self.anim_t * 1.5
        for k in range(8):
            a = t + k * math.pi / 4
            self.w.engine.font.small_pip(surf, gx - ox + math.cos(a) * rw / 2 - 2,
                                         gy - oy + math.sin(a) * rw / 4 - 2, self.suit, col)

    def draw(self, surf, ox, oy):
        sx, sy = self.scene()
        img = self.img()
        sxs, sys_ = self.juice.scale
        bob = math.sin(self.anim_t * 2.5) * 2
        white = None
        alpha = 255
        if self.state == 'enter':
            k = max(0.0, self.t / self.entry)
            alpha = int(255 * (1 - k))
            sxs *= 1 - k * 0.8 if k > 0.5 else 1
        if self.juice.flash > 0 or (self.state == 'tell' and int(self.t * 16) % 2 == 0):
            white = self.w.sprites.assets.white(img)
        if self.open_t > 0 and int(self.open_t * 8) % 2 == 0:
            img = self.w.sprites.assets.outlined(img, (255, 236, 140))
        kx, ky = self.juice.offset
        A.draw_sprite(surf, img, sx - ox + kx, sy - oy + 4 + bob + ky, sxs, sys_, self.juice.rot, self.flip,
                      alpha=alpha, white=white)


# ------------------------------------------------------------- projectiles
class Bolt:
    """A player heart bolt: pierces up to 5, optionally splits or curves."""

    def __init__(self, w, x, y, z, dx, dy, dmg, suit, pierce=C.SHOT_PIERCE, rng=C.SHOT_RANGE,
                 split=False, curve=False, small=False):
        self.w = w
        self.x, self.y, self.z = x, y, z
        self.dx, self.dy = dx, dy
        self.dmg = dmg
        self.suit = suit
        self.pierce = pierce
        self.left = rng
        self.split = split
        self.curve = curve
        self.hit = set()
        self.alive = True
        self.small = small
        self.base_z = z - 0.5

    def update(self, dt):
        w = self.w
        sp = C.SHOT_SPEED * dt
        if self.curve:
            t = w.nearest_enemy(self.x, self.y, 5, exclude=self.hit)
            if t:
                want = E.normalize(t.body.x - self.x, t.body.y - self.y)
                self.dx, self.dy = E.normalize(self.dx + want[0] * dt * 6, self.dy + want[1] * dt * 6)
        n = 3
        for _ in range(n):
            self.x += self.dx * sp / n
            self.y += self.dy * sp / n
            tx, ty = E.tile_of(self.x), E.tile_of(self.y)
            m = w.arena.map
            if m.wall(tx, ty) or m.top(tx, ty) - self.base_z >= 1.5:
                self._die(True)
                return
            for e in w.enemies_near(self.x, self.y, 1.2):
                if e in self.hit or not e.alive or e.state == 'enter':
                    continue
                if E.dist((e.body.x, e.body.y), (self.x, self.y)) < e.r + 0.2 and \
                        abs((e.body.z + 0.5) - self.z) < 1.3:
                    self.hit.add(e)
                    w.damage(e, self.dmg, self.suit, self.x - self.dx, self.y - self.dy, knock=0.25, hitstop=2, shake=2)
                    if self.split and not self.small:
                        for a in (-0.7, 0.7):
                            c, s = math.cos(a), math.sin(a)
                            b = Bolt(w, self.x, self.y, self.z, self.dx * c - self.dy * s, self.dx * s + self.dy * c,
                                     self.dmg * 0.5, self.suit, pierce=1, rng=4, small=True)
                            b.hit = set(self.hit)
                            w.bolts.append(b)
                    self.pierce -= 1
                    if self.pierce <= 0:
                        self._die(False)
                        return
            for pr in w.props_near(self.x, self.y, 0.6):
                if pr not in self.hit:
                    self.hit.add(pr)
                    w.hit_prop(pr)
        self.left -= sp
        if self.left <= 0:
            self._die(False)

    def _die(self, wall):
        self.alive = False
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        self.w.particles.sparks(sx, sy, C.SUIT_COL['H'], 4)

    def draw_ground(self, surf, ox, oy):
        gx, gy = self.w.arena.proj(self.x, self.y, self.w.arena.map.top_at(self.x, self.y))
        surf.fill((0, 0, 0), (int(gx - ox - 1), int(gy - oy), 3, 1))

    def draw(self, surf, ox, oy):
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        sdx, sdy = E.normalize(*E.world_dir_to_screen(self.dx, self.dy))
        L = 6 if not self.small else 4
        a = (sx - ox - sdx * L, sy - oy - sdy * L)
        b = (sx - ox, sy - oy)
        pygame.draw.line(surf, C.SUIT_COL['H'], a, b, 3)
        pygame.draw.line(surf, WHITE, a, b, 1)
        self.w.engine.font.small_pip(surf, b[0] - 2, b[1] - 2, 'H', C.SUIT_COL['H'])


class Shot:
    """An enemy projectile. Every one is slow enough to read."""

    def __init__(self, w, x, y, z, dx, dy, speed, kind, life=4.0, r=0.25, homing=0.0, bounce=False):
        self.w = w
        self.x, self.y, self.z = x, y, z
        self.dx, self.dy = dx, dy
        self.speed = speed
        self.kind = kind
        self.life = life
        self.r = r
        self.homing = homing
        self.bounce = bounce
        self.alive = True
        self.t = 0.0
        self.base_z = z - 0.4

    def update(self, dt):
        w = self.w
        self.t += dt
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            return
        p = w.player
        if self.homing:
            want = E.normalize(p.body.x - self.x, p.body.y - self.y)
            self.dx, self.dy = E.normalize(self.dx + want[0] * self.homing * dt, self.dy + want[1] * self.homing * dt)
        nx, ny = self.x + self.dx * self.speed * dt, self.y + self.dy * self.speed * dt
        m = w.arena.map
        tx, ty = E.tile_of(nx), E.tile_of(ny)
        if m.wall(tx, ty) or m.top(tx, ty) - self.base_z >= 1.5:
            if self.bounce:
                if m.wall(E.tile_of(nx), E.tile_of(self.y)):
                    self.dx = -self.dx
                if m.wall(E.tile_of(self.x), E.tile_of(ny)):
                    self.dy = -self.dy
                return
            if self.kind != 'card':
                self.alive = False
                return
        self.x, self.y = nx, ny
        if E.dist((self.x, self.y), (p.body.x, p.body.y)) < self.r + p.r and abs((p.body.z + 0.4) - self.z) < 0.8:
            if p.hurt(self.x - self.dx, self.y - self.dy):
                if not self.bounce:
                    self.alive = False

    def draw_ground(self, surf, ox, oy):
        g = self.w.arena.map.top_at(self.x, self.y)
        if g > 50:
            return
        gx, gy = self.w.arena.proj(self.x, self.y, g)
        sh = self.w.sprites.shadow_of(6 + self.r * 12)
        surf.blit(sh, (int(gx - ox - sh.get_width() / 2), int(gy - oy - sh.get_height() / 2)))
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        for yy in range(int(sy - oy) + 3, int(gy - oy) - 1, 3):
            surf.set_at((int(sx - ox), yy), (40, 36, 50))

    def draw(self, surf, ox, oy):
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        x, y = int(sx - ox), int(sy - oy)
        font = self.w.engine.font
        if self.kind == 'heart':
            pulse = 1 if int(self.t * 10) % 2 else 0
            pygame.draw.circle(surf, (10, 8, 14), (x, y), 5 + pulse)
            font.small_pip(surf, x - 2, y - 2, 'H', (255, 120, 140))
        elif self.kind == 'arrow':
            sdx, sdy = E.normalize(*E.world_dir_to_screen(self.dx, self.dy))
            pygame.draw.line(surf, (10, 8, 14), (x - sdx * 7, y - sdy * 7), (x + sdx * 2, y + sdy * 2), 3)
            pygame.draw.line(surf, (255, 140, 160), (x - sdx * 6, y - sdy * 6), (x + sdx * 2, y + sdy * 2), 1)
        elif self.kind == 'coin':
            pygame.draw.circle(surf, (10, 8, 14), (x, y), 4)
            pygame.draw.circle(surf, C.GOLD, (x, y), 3)
            surf.set_at((x - 1, y - 1), (255, 240, 180))
        elif self.kind == 'ball':
            pygame.draw.circle(surf, (10, 8, 14), (x, y - 2), 9)
            pygame.draw.circle(surf, (240, 236, 226), (x, y - 2), 8)
            pygame.draw.circle(surf, (255, 255, 255), (x - 3, y - 5), 2)
        elif self.kind == 'card':
            r = pygame.Rect(0, 0, 9, 12)
            r.center = (x, y)
            pygame.draw.rect(surf, (10, 8, 14), r.inflate(2, 2))
            pygame.draw.rect(surf, (200, 40, 62), r)
            pygame.draw.rect(surf, (243, 235, 216), r.inflate(-4, -4), 1)


# ----------------------------------------------------------------- hazards
class RingHazard:
    """A ground shockwave: hurts where its front passes. Jump it."""

    def __init__(self, w, x, y, r0, r1, dur, col, low=False, high=False, delay=0.0, owner='enemy'):
        self.w = w
        self.x, self.y = x, y
        self.r0, self.r1, self.dur = r0, r1, dur
        self.col = col
        self.t = -delay
        self.alive = True
        self.low, self.high = low, high
        self.z = w.arena.map.top_at(x, y)
        if self.z > 50:
            self.z = 0
        self.hit = False

    @property
    def r(self):
        return self.r0 + (self.r1 - self.r0) * A.out_quad(max(0.0, min(1.0, self.t / self.dur)))

    def update(self, dt):
        self.t += dt
        if self.t < 0:
            return
        if self.t >= self.dur:
            self.alive = False
            return
        p = self.w.player
        d = E.dist((p.body.x, p.body.y), (self.x, self.y))
        r = self.r
        if not self.hit and abs(d - r) < 0.45:
            h = p.body.z
            in_air = not p.body.grounded and (h - p.body.ground) > 0.25
            if self.high:
                ok = h >= self.z + 0.8
            else:
                ok = not in_air and abs(h - self.z) < 1.1
            if ok and p.hurt(self.x, self.y):
                self.hit = True

    def draw_ground(self, surf, ox, oy):
        if self.t < 0:
            return
        sx, sy = self.w.arena.proj(self.x, self.y, self.z + (1.2 if self.high else 0))
        r = self.r * ISO_R
        rect = pygame.Rect(0, 0, int(r * 2), int(r))
        rect.center = (int(sx - ox), int(sy - oy))
        if rect.w > 3:
            pygame.draw.ellipse(surf, (10, 8, 14), rect.inflate(2, 2), 4)
            pygame.draw.ellipse(surf, self.col, rect, 3)
            pygame.draw.ellipse(surf, WHITE, rect.inflate(-4, -2), 1)

    def draw(self, surf, ox, oy):
        pass


class ZoneHazard:
    """A marked circle: a tell (pulsing outline, at least 0.4 s) then it
    goes off. kind: coin / fire / gem / mark / spore / crush."""

    def __init__(self, w, x, y, r, tell, active, col, kind, on_fire=None, ground_only=True):
        self.w = w
        self.x, self.y, self.r = x, y, r
        self.tell, self.active = max(0.4, tell), active
        self.col = col
        self.kind = kind
        self.t = 0.0
        self.alive = True
        self.on_fire = on_fire
        self.fired = False
        self.z = w.arena.map.top_at(x, y)
        if self.z > 50:
            self.z = 0
        self.hit = False
        self.ground_only = ground_only

    def update(self, dt):
        self.t += dt
        if self.t >= self.tell and not self.fired:
            self.fired = True
            sx, sy = self.w.arena.proj(self.x, self.y, self.z)
            if self.kind == 'coin':
                self.w.particles.burst(sx, sy - 4, 8, [C.GOLD, WHITE], speed=(20, 70), up=60, grav=300)
                self.w.sound('chip', 0.3)
            elif self.kind == 'spore':
                self.w.particles.burst(sx, sy - 4, 10, [C.SUIT_COL['C'], (180, 255, 200)], speed=(10, 40), grav=-20)
            elif self.kind == 'crush':
                self.w.engine.add_shake(4)
                self.w.particles.chunks(sx, sy - 4, (230, 230, 220), 10)
                self.w.sound('thud', 0.8)
            if self.on_fire:
                self.on_fire()
        if self.fired and not self.hit:
            p = self.w.player
            if E.dist((p.body.x, p.body.y), (self.x, self.y)) < self.r + p.r * 0.5:
                in_air = (p.body.z - p.body.ground) > 0.25
                if not (self.ground_only and in_air and self.kind != 'coin' and self.kind != 'crush') \
                        and abs(p.body.z - self.z) < 1.2:
                    if p.hurt(self.x, self.y):
                        self.hit = True
        if self.t >= self.tell + self.active:
            self.alive = False

    def draw_ground(self, surf, ox, oy):
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        r = self.r * ISO_R
        rect = pygame.Rect(0, 0, int(r * 2), int(r))
        rect.center = (int(sx - ox), int(sy - oy))
        if not self.fired:
            k = self.t / self.tell
            inner = rect.inflate(-int(rect.w * (1 - k)), -int(rect.h * (1 - k)))
            blink = int(self.t * (8 + 14 * k)) % 2 == 0
            pygame.draw.ellipse(surf, self.col if blink else WHITE, rect, 1)
            if inner.w > 2 and inner.h > 2:
                pygame.draw.ellipse(surf, self.col, inner, 1)
        else:
            if self.kind == 'fire':
                c = self.col
                flick = int(self.t * 20) % 2
                pygame.draw.ellipse(surf, c, rect)
                pygame.draw.ellipse(surf, (255, 170, 60) if flick else (255, 220, 120), rect.inflate(-6, -3), 2)
            else:
                pygame.draw.ellipse(surf, self.col, rect, 2)

    def draw(self, surf, ox, oy):
        if not self.fired and self.kind in ('coin', 'crush'):
            # the thing falling from above
            k = self.t / self.tell
            sx, sy = self.w.arena.proj(self.x, self.y, self.z + (1 - k) * 8)
            if self.kind == 'coin':
                pygame.draw.circle(surf, (10, 8, 14), (int(sx - ox), int(sy - oy - 3)), 5)
                pygame.draw.circle(surf, C.GOLD, (int(sx - ox), int(sy - oy - 3)), 4)
            else:
                img = self.w.sprites.props.get('die')
                if img:
                    surf.blit(img, (int(sx - ox - 16), int(sy - oy - 24)))


class BurnRing:
    """Player-owned burning ring left by a same-rank shockwave."""

    def __init__(self, w, x, y, z, r, dps):
        self.w = w
        self.x, self.y, self.z, self.r, self.dps = x, y, z, r, dps
        self.t = 0.0
        self.alive = True
        self.tick = 0.0

    def update(self, dt):
        self.t += dt
        self.tick -= dt
        if self.tick <= 0:
            self.tick = 0.25
            for e in self.w.enemies_near(self.x, self.y, self.r + 1):
                if E.dist((e.body.x, e.body.y), (self.x, self.y)) < self.r + e.r and abs(e.body.z - self.z) < 1.2:
                    self.w.damage(e, self.dps * 0.25, 'D', self.x, self.y, knock=0.0, quiet=True)
        if self.t > 2.0:
            self.alive = False

    def draw_ground(self, surf, ox, oy):
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        r = self.r * ISO_R
        rect = pygame.Rect(0, 0, int(r * 2), int(r))
        rect.center = (int(sx - ox), int(sy - oy))
        f = int(self.t * 16) % 2
        pygame.draw.ellipse(surf, (244, 140, 40) if f else C.SUIT_COL['D'], rect, 3)
        pygame.draw.ellipse(surf, (255, 236, 170), rect.inflate(-6, -3), 1)

    def draw(self, surf, ox, oy):
        pass


# -------------------------------------------------------------- pickups
class ChipPickup:
    """A chip pops out of a kill, hops, then flies home to Lucky."""

    def __init__(self, w, x, y, z, value):
        self.w = w
        self.x, self.y, self.z = x, y, z
        self.value = value
        self.t = 0.0
        a = random.uniform(0, math.pi * 2)
        self.vx, self.vy = math.cos(a) * 1.5, math.sin(a) * 1.5
        self.vz = random.uniform(5, 8)
        self.h = 0.0
        self.alive = True
        self.speed = 0.0

    def update(self, dt):
        self.t += dt
        p = self.w.player
        fast = getattr(self.w.director, 'skin', None) == 'bellhop'
        if self.t < (0.18 if fast else 0.35):
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.vz -= 30 * dt
            self.h = max(0.0, self.h + self.vz * dt)
        else:
            self.speed += (120 if fast else 60) * dt
            dx, dy = p.body.x - self.x, p.body.y - self.y
            d = math.hypot(dx, dy)
            self.h = E.damp(self.h, 0.4 + (p.body.z - self.z), 8, dt)
            if d < 0.35:
                self.alive = False
                self.w.director.on_chip(self.value, *p.scene())
                return
            step = min(d, self.speed * dt)
            self.x += dx / d * step
            self.y += dy / d * step

    def draw_ground(self, surf, ox, oy):
        pass

    def draw(self, surf, ox, oy):
        sx, sy = self.w.arena.proj(self.x, self.y, self.z + self.h)
        x, y = int(sx - ox), int(sy - oy)
        spin = abs(math.sin(self.t * 12))
        wv = max(1, int(4 * spin))
        r = pygame.Rect(0, 0, wv * 2, 7)
        r.center = (x, y - 3)
        pygame.draw.ellipse(surf, (10, 8, 14), r.inflate(2, 2))
        pygame.draw.ellipse(surf, C.GOLD if self.value < 5 else (255, 236, 160), r)


class RollingChip:
    """The turning, in every fight: a beaten enemy drops back to a chip that
    hops, lands on its edge and rolls off toward the Cage, then tips over and
    fades. Cosmetic: it never touches the run's seeded rng."""

    def __init__(self, w, x, y, z, suit, big=False):
        self.w = w
        self.x, self.y, self.z = x, y, z
        self.col = C.SUIT_COL[suit]
        self.r = 7 if big else 5
        self.dust = 0.0
        dx, dy = C.ROLL_CHIP_DIR
        a = math.atan2(dy, dx) + random.uniform(-0.5, 0.5)
        self.dx, self.dy = math.cos(a), math.sin(a)
        self.speed = C.ROLL_CHIP_SPEED * random.uniform(0.8, 1.15)
        self.h, self.vz = 0.0, random.uniform(5.0, 7.0)
        self.t = 0.0
        self.roll = 0.0

    def update(self, dt):
        self.t += dt
        if self.t >= C.ROLL_CHIP_TIME:
            return False
        k = self.t / C.ROLL_CHIP_TIME
        if self.h > 0 or self.vz > 0:          # the hop out of the body
            self.vz -= 32 * dt
            self.h = max(0.0, self.h + self.vz * dt)
            if self.h == 0:
                self.vz = 0
        v = self.speed * (1 - k * 0.7) * dt
        nx, ny = self.x + self.dx * v, self.y + self.dy * v
        m = self.w.arena.map
        tx, ty = E.tile_of(nx), E.tile_of(ny)
        top = m.top_at(nx, ny) if m.inside(tx, ty) and not m.wall(tx, ty) else 99
        if top > self.z + 1.01:
            # a wall or tall furniture: glance off it and keep rolling along it
            self.dx, self.dy = -self.dy, self.dx
        elif top > self.z + 0.01:
            # a one-block step: hop up it
            if self.h == 0:
                self.vz = 8.5
            if self.h >= top - self.z:
                self.h -= top - self.z
                self.z = top
                self.x, self.y = nx, ny
        else:
            if top < self.z - 0.01:
                self.h += self.z - top           # roll off the edge and drop
                self.z = top
            self.x, self.y = nx, ny
            self.roll += v * 2.4
        self.dust -= dt
        if self.dust <= 0 and self.h == 0 and k < 0.75:
            self.dust = 0.07                     # a puff of carpet dust behind it
            sx, sy = self.w.arena.proj(self.x, self.y, self.z)
            self.w.particles.burst(sx, sy, 2, [(200, 190, 170), (150, 140, 130)], speed=(5, 20), grav=-10,
                                   life=(0.2, 0.35), size=(1, 1))
        if k >= 0.95 and not getattr(self, 'gone', False):
            self.gone = True                     # home: a glint as the Cage takes it back
            sx, sy = self.w.arena.proj(self.x, self.y, self.z)
            self.w.particles.stars(sx, sy - 4, C.GOLD_HI, 2, speed=(10, 30), up=30, life=(0.3, 0.5))
        return True

    def draw(self, surf, ox, oy):
        k = self.t / C.ROLL_CHIP_TIME
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        x, y = int(sx - ox), int(sy - oy)
        r = self.r
        sh = pygame.Rect(0, 0, r * 2, max(2, r))
        sh.center = (x, y)
        pygame.draw.ellipse(surf, (10, 8, 14), sh)
        lift = int(self.h * 16)
        tip = max(0.0, (k - 0.75) / 0.25)        # 0 rolling, 1 lying flat and gone
        fade = 1 - max(0.0, (tip - 0.6) / 0.4)
        h = max(2, int(r * 2 * (1 - tip * 0.55) * fade))
        w = max(2, int(r * 2 * (0.65 + tip * 0.35) * fade))
        if fade <= 0.1:
            return
        cx, cy = x, y - lift - h // 2
        face = pygame.Rect(0, 0, w, h)
        face.center = (cx, cy)
        dark = tuple(c * 3 // 5 for c in self.col)
        lite = tuple(min(255, c + 60) for c in self.col)
        edge = face.move(1 if tip < 0.5 else 0, 0 if tip < 0.5 else 1)
        pygame.draw.ellipse(surf, (10, 8, 14), edge.union(face).inflate(2, 2))
        pygame.draw.ellipse(surf, dark, edge)              # the chip's thickness, in shadow
        pygame.draw.ellipse(surf, self.col, face)
        if w >= 5 and h >= 5:
            # white rim dashes turn as it rolls; a lighter inlay in the middle
            for i in range(4):
                a = self.roll + i * math.pi / 2
                px = cx + int(round((w / 2 - 1.2) * math.cos(a)))
                py = cy + int(round((h / 2 - 1.2) * math.sin(a)))
                surf.fill((255, 252, 244), (px, py, 1, 2 if h > w else 1))
            inlay = face.inflate(-max(2, w // 2), -max(2, h // 2))
            if inlay.w >= 2 and inlay.h >= 2:
                pygame.draw.ellipse(surf, lite, inlay, 1)
        surf.fill((255, 252, 244), (face.left + 1, face.top + 1, 1, 1))     # top-left glint

# ------------------------------------------------------------------ props
class Prop:
    """A 1-block casino prop that drops in, can be stood on, and breaks."""

    def __init__(self, w, kind, tx, ty):
        self.w = w
        self.kind = kind
        self.tx, self.ty = tx, ty
        self.x, self.y = float(tx), float(ty)
        self.hp = 3
        self.alive = True
        self.drop = 0.5
        self.juice = A.Juice()
        self.z = w.arena.map.top(tx, ty)
        self.solid = False
        self.img = w.sprites.props.get(kind)

    def update(self, dt):
        self.juice.update(dt)
        if self.drop > 0:
            self.drop -= dt
            if self.drop <= 0:
                m = self.w.arena.map
                p = self.w.player
                if E.tile_of(p.body.x) == self.tx and E.tile_of(p.body.y) == self.ty:
                    self.alive = False      # never drop on the cat at the start
                    return
                m.overrides[(self.tx, self.ty)] = 1
                self.solid = True
                self.juice.squash(0.3)
                sx, sy = self.w.arena.proj(self.x, self.y, self.z)
                self.w.particles.burst(sx, sy, 6, [(200, 190, 170)], speed=(20, 50), grav=0, life=(0.2, 0.4))

    def hit(self):
        self.hp -= 1
        self.juice.hit(wob=8)
        if self.hp <= 0:
            self.alive = False
            self.w.arena.map.overrides.pop((self.tx, self.ty), None)
            sx, sy = self.w.arena.proj(self.x, self.y, self.z)
            self.w.particles.chunks(sx, sy - 8, (200, 56, 78) if 'chip' in self.kind else (230, 225, 210), 12)
            self.w.sound('pop', 0.6)
            if 'chip' in self.kind:
                for _ in range(5):
                    self.w.pickups.append(ChipPickup(self.w, self.x, self.y, self.z, 1))
            elif self.kind == 'deck_box':
                self.w.director.reveal_house(3.0)

    def draw_ground(self, surf, ox, oy):
        if self.drop > 0:
            sx, sy = self.w.arena.proj(self.x, self.y, self.z)
            sh = self.w.sprites.shadow_of(int(22 * (1 - self.drop)))
            surf.blit(sh, (int(sx - ox - sh.get_width() / 2), int(sy - oy - sh.get_height() / 2)))

    def draw(self, surf, ox, oy):
        if not self.img:
            return
        lift = max(0.0, self.drop) * 400
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        sxs, sys_ = self.juice.scale
        white = self.w.sprites.assets.white(self.img) if self.juice.flash > 0 else None
        A.draw_sprite(surf, self.img, sx - ox, sy - oy + 8 - lift, sxs, sys_, self.juice.rot, white=white)


class Pillar:
    """A crystal pillar raised by the Jack of Diamonds: 1 block of terrain
    for 8 seconds."""

    def __init__(self, w, tx, ty):
        self.w = w
        self.tx, self.ty = tx, ty
        self.x, self.y = float(tx), float(ty)
        self.t = 0.0
        self.alive = True
        self.z = w.arena.map.top(tx, ty)
        w.arena.map.overrides[(tx, ty)] = w.arena.map.overrides.get((tx, ty), 0) + 1

    def update(self, dt):
        self.t += dt
        if self.t > 8.0:
            self.alive = False
            m = self.w.arena.map.overrides
            m[(self.tx, self.ty)] = m.get((self.tx, self.ty), 1) - 1
            if m[(self.tx, self.ty)] <= 0:
                del m[(self.tx, self.ty)]

    def draw_ground(self, surf, ox, oy):
        pass

    def draw(self, surf, ox, oy):
        k = min(1.0, self.t / 0.25)
        if self.t > 7.6:
            k = max(0.0, (8.0 - self.t) / 0.4)
        sx, sy = self.w.arena.proj(self.x, self.y, self.z)
        x, y = sx - ox, sy - oy
        h = 16 * k
        top = [(x, y - 8 - h), (x + 16, y - h), (x, y + 8 - h), (x - 16, y - h)]
        left = [(x - 16, y - h), (x, y + 8 - h), (x, y + 8), (x - 16, y)]
        right = [(x + 16, y - h), (x, y + 8 - h), (x, y + 8), (x + 16, y)]
        pygame.draw.polygon(surf, (190, 130, 40), left)
        pygame.draw.polygon(surf, (150, 96, 30), right)
        pygame.draw.polygon(surf, C.SUIT_COL['D'], top)
        pygame.draw.polygon(surf, (10, 8, 14), top, 1)
        pygame.draw.line(surf, (255, 236, 170), top[0], top[3])


# ------------------------------------------------------------------ world
class World:
    def __init__(self, engine, sprites, arena, director, rng):
        self.engine = engine
        self.sprites = sprites
        self.arena = arena
        self.director = director
        self.rng = rng
        self.physics = E.Physics(arena.map)
        self.hash = E.SpatialHash(2.0)
        self.flow = FlowField(arena.map, key=arena.room)
        self.flow_t = 0.0
        sx, sy = arena.start
        self.player = Player(self, float(sx), float(sy))
        self.player.body.z = arena.map.top(sx, sy)
        self.player.body.ground = self.player.body.z
        self.enemies = []
        self.boss = None
        self.bolts = []
        self.shots = []
        self.hazards = []
        self.pickups = []
        self.props = []
        self.terrain = []
        self.fx = A.Effects()
        self.particles = A.Particles(140)
        self.pops = A.Pops()
        self.cam = E.Camera(arena.size)
        px, py = self.player.scene()
        self.cam.snap(px, py - 10)
        self.timers = A.Tweener()
        self.ghosts = []
        self.desaturate = False
        self._kill_snd_t = -1000   # ms of the last kill bell, to cap bells per frame

    # -- helpers ---------------------------------------------------------
    def sound(self, name, vol=1.0):
        self.engine.synth.play(name, vol)

    def after(self, t, fn):
        self.timers.after(t, fn)

    def enemies_near(self, x, y, r):
        """Every foe within about r of (x, y), the boss included. The boss
        lives outside the swarm's spatial hash, so it is checked by hand:
        without this, heart bolts and burn rings flew straight through it."""
        yield from self.hash.query(x, y, r)
        b = self.boss
        if b is not None and b.alive and abs(b.body.x - x) < r + b.r and abs(b.body.y - y) < r + b.r:
            yield b

    def props_near(self, x, y, r):
        for pr in self.props:
            if pr.alive and pr.solid and abs(pr.x - x) < r + 0.5 and abs(pr.y - y) < r + 0.5:
                yield pr

    def all_foes(self):
        if self.boss and self.boss.alive:
            return self.enemies + [self.boss]
        return self.enemies

    def nearest_enemy(self, x, y, r, exclude=()):
        best = None
        bd = r
        for e in self.enemies_near(x, y, r):
            if e in exclude or not e.alive:
                continue
            d = E.dist((x, y), (e.body.x, e.body.y))
            if d < bd:
                bd, best = d, e
        return best

    def dust(self, x, y, z, n):
        sx, sy = self.arena.proj(x, y, z)
        self.particles.burst(sx, sy, n, [(200, 190, 170), (150, 140, 130)], speed=(15, 40), grav=-10,
                             life=(0.2, 0.4), size=(1, 2), drag=4)

    def on_screen(self, x, y, z, pad=30):
        sx, sy = self.cam.to_view(*self.arena.proj(x, y, z))
        return -pad < sx < E.W + pad and -pad < sy < E.H + pad

    # -- spawning --------------------------------------------------------
    def spawn_enemy(self, kind, x, y, entry=0.5, group=None):
        spot = self.arena.find_open(x, y, 4)
        if not spot:
            return None
        live = len(self.enemies)
        if live >= C.SCREEN_CAP:
            return None
        d = self.director
        atk = getattr(d, 'enemy_attack_mult', lambda: 1.0)()
        e = Enemy(self, kind, spot[0], spot[1], hp_mult=d.enemy_hp_mult(), speed_mult=1.0,
                  tell_cut=d.tell_cut(), entry=entry, atk_mult=atk)
        e.group = group
        self.enemies.append(e)
        sx, sy = e.scene()
        if self.on_screen(e.body.x, e.body.y, e.body.z):
            self.particles.burst(sx, sy, 6, [(200, 190, 170)], speed=(15, 45), grav=-10, life=(0.2, 0.4))
        return e

    def spawn_boss(self, floor, hp, order, phase2):
        p = self.player
        spot = self.arena.find_open(p.body.x - 4, p.body.y - 4, 6) or (p.body.x, p.body.y - 3)
        self.boss = Boss(self, floor, spot[0], spot[1], hp, order, phase2)
        return self.boss

    def enemy_shot(self, src, d, speed, kind, life=4.0, r=0.25, homing=0.0, bounce=False, x=None, y=None, z=None):
        if src is not None:
            x, y = src.body.x + d[0] * 0.4, src.body.y + d[1] * 0.4
            z = src.body.z + (0.6 if not src.boss else 1.0)
        self.shots.append(Shot(self, x, y, z, d[0], d[1], speed, kind, life, r, homing, bounce))

    def ring_hazard(self, x, y, r0, r1, dur, col, low=False, high=False, delay=0.0):
        self.hazards.append(RingHazard(self, x, y, r0, r1, dur, col, low, high, delay))

    def zone_hazard(self, x, y, r, tell, active, col, kind, on_fire=None):
        self.hazards.append(ZoneHazard(self, x, y, r, tell, active, col, kind, on_fire))

    def explode(self, x, y, r, suit):
        z = self.arena.map.top_at(x, y)
        sx, sy = self.arena.proj(x, y, z)
        self.fx.add(A.RingFX(sx, sy - 4, 2, r * ISO_R, 0.25, C.SUIT_COL[suit]))
        self.particles.burst(sx, sy - 6, 14, [C.SUIT_COL[suit], WHITE], speed=(40, 120), grav=0, drag=5)
        self.sound('explode', 0.6)
        p = self.player
        if E.dist((p.body.x, p.body.y), (x, y)) < r + p.r and abs(p.body.z - z) < 1.3:
            p.hurt(x, y)

    def clear_hazards(self):
        self.hazards = [h for h in self.hazards if isinstance(h, BurnRing)]
        self.shots.clear()

    def crystal_garden(self, px, py):
        m = self.arena.map
        ptx, pty = E.tile_of(px), E.tile_of(py)
        rows = random.choice([(1, 0), (0, 1)])
        for k in (-3, 3):
            for j in range(-4, 5):
                tx = ptx + (k if rows == (1, 0) else j)
                ty = pty + (j if rows == (1, 0) else k)
                if m.wall(tx, ty) or (tx, ty) in m.overrides:
                    continue
                if any(E.tile_of(e.body.x) == tx and E.tile_of(e.body.y) == ty for e in self.enemies):
                    continue
                self.terrain.append(Pillar(self, tx, ty))
        self.sound('thud', 0.7)
        self.engine.add_shake(3)

    def drop_props(self, n, kinds):
        m = self.arena.map
        p = self.player
        tries = 0
        placed = 0
        while placed < n and tries < n * 30:
            tries += 1
            a = self.rng.uniform(0, math.pi * 2)
            d = self.rng.uniform(4, 14)
            tx = E.tile_of(p.body.x + math.cos(a) * d)
            ty = E.tile_of(p.body.y + math.sin(a) * d)
            if m.wall(tx, ty) or (tx, ty) in m.overrides or m.is_stair(tx, ty):
                continue
            if abs(tx - E.tile_of(p.body.x)) <= 2 and abs(ty - E.tile_of(p.body.y)) <= 2:
                continue
            # keep props apart so they make perches, not walls
            if any(abs(pr.tx - tx) <= 1 and abs(pr.ty - ty) <= 1 for pr in self.props if pr.alive):
                continue
            pr = Prop(self, self.rng.choice(kinds), tx, ty)
            pr.drop = 0.3 + self.rng.uniform(0, 0.6)
            self.props.append(pr)
            placed += 1

    # -- combat ----------------------------------------------------------
    def fire(self, slot):
        d = self.director
        card = d.hole[slot]
        if card is None:
            return
        p = self.player
        suit = card.weapon_suit
        rank = card.power
        mods = d.weapon_mods(slot)
        dmg = C.card_damage(rank) * (2.0 if p.dmg_mult_t > 0 else 1.0) * (2.0 if card.enh == 'glass' else 1.0)
        skin = getattr(d, 'skin', None)
        if C.SKIN_SUIT_DMG.get(skin) == suit:
            dmg *= C.SKIN_SUIT_BONUS
        if getattr(d, 'quick_draw', False):
            # COWBOY: the first attack after a street lands hits x3
            d.quick_draw = False
            dmg *= 3
            sx0, sy0 = p.scene()
            self.pops.add(sx0, sy0 - 34, 'QUICK DRAW X3', (255, 200, 90), scale=1.2)
            self.sound('combo', 0.6)
        bonus = C.card_reach_bonus(rank)
        p.cool[slot] = C.card_cooldown(rank) * (0.8 if suit == 'C' and skin == 'ninja' else 1.0)
        p.attack_t = 0.0
        p.attack_suit = suit
        # combo: alternating cards builds it
        if p.last_slot is not None and p.last_slot != slot:
            p.combo = min(C.COMBO_MAX, max(1, p.combo) + 1)
            if p.combo >= 2:
                d.on_combo(p.combo)
        elif p.combo == 0:
            p.combo = 1
        p.last_slot = slot
        d.on_card_used(slot)
        wdx, wdy = world_dir_from_screen(*p.aim)
        b = p.body
        sx, sy = p.scene()
        if suit == 'S':
            self._slash(p, wdx, wdy, dmg, bonus, mods, sx, sy)
        elif suit == 'H':
            self._shot(p, wdx, wdy, dmg, mods, sx, sy)
        elif suit == 'D':
            self._wave(p, dmg, bonus, mods, sx, sy)
        else:
            self._dash(p, wdx, wdy, dmg, mods)

    def _slash(self, p, wdx, wdy, dmg, bonus, mods, sx, sy):
        b = p.body
        reach = C.SLASH_REACH * bonus
        spin = mods['rank']
        samurai = getattr(self.director, 'skin', None) == 'samurai'
        spread = math.radians(min(220, C.SLASH_SPREAD + 30 * mods['suit']) * (1.3 if samurai else 1.0))
        tall = 2.3 if samurai else 1.3          # how many levels up / down the blade reaches
        ang = math.atan2(wdy, wdx)
        hit = 0
        p.juice.squash(0.15)
        p.juice.lean = -8 if not p.flip else 8
        for e in list(self.all_foes()):
            if not e.alive or e.state == 'enter':
                continue
            dx, dy = e.body.x - b.x, e.body.y - b.y
            dd = math.hypot(dx, dy)
            if dd > reach + e.r or abs(e.body.z - b.z) > tall:
                continue
            if not spin and dd > 0.3 and abs(E.angle_diff(ang, math.atan2(dy, dx))) > spread / 2:
                continue
            self.damage(e, dmg, 'S', b.x, b.y, knock=0.5, hitstop=0, shake=0)
            hit += 1
        for pr in self.props_near(b.x, b.y, reach):
            pr.hit()
        pa = param_angle(wdx, wdy)
        self.fx.add(A.ArcFX(sx, sy - 8, pa, spread, reach * ISO_R, 0.18, C.SUIT_COL['S'], 0.5, full=spin))
        self.sound('slash', 0.7)
        if hit:
            self.engine.hitstop(3)
            self.engine.add_shake(3)

    def _shot(self, p, wdx, wdy, dmg, mods, sx, sy):
        b = p.body
        n = 1 + mods['suit']
        base = math.atan2(wdy, wdx)
        curve = self.director.has_rule('marked_deck')
        for i in range(n):
            a = base + (i - (n - 1) / 2) * 0.12
            self.bolts.append(Bolt(self, b.x + math.cos(a) * 0.3, b.y + math.sin(a) * 0.3, b.z + 0.5,
                                   math.cos(a), math.sin(a), dmg, 'H', split=mods['rank'], curve=curve))
        sdx, sdy = E.normalize(*E.world_dir_to_screen(wdx, wdy))
        self.particles.sparks(sx + sdx * 8, sy - 10 + sdy * 8, WHITE, 5, speed=(40, 90))
        p.juice.squash(0.1)
        self.sound(f'shot{random.randrange(3)}', 0.7)

    def _wave(self, p, dmg, bonus, mods, sx, sy):
        b = p.body
        r = (C.WAVE_RADIUS + 0.5 * mods['suit']) * bonus
        hit = 0
        p.juice.stretch(0.2)
        self.after(0.05, lambda: p.juice.squash(0.3))
        for e in list(self.all_foes()):
            if not e.alive or e.state == 'enter':
                continue
            dx, dy = e.body.x - b.x, e.body.y - b.y
            dd = math.hypot(dx, dy)
            # spills over the edge to the level below
            if dd < r + e.r and -1.3 < e.body.z - b.z < 0.7 + (0.6 if e.body.flying else 0):
                nx, ny = (dx / dd, dy / dd) if dd > 1e-6 else (1.0, 0.0)
                self.damage(e, dmg, 'D', b.x, b.y, knock=C.WAVE_PUSH, hitstop=0, shake=0)
                if e.state == 'climb':
                    e.state = 'move'
                    e.climb = None
                hit += 1
        for pr in self.props_near(b.x, b.y, r):
            pr.hit()
        self.fx.add(A.RingFX(sx, sy, 3, r * ISO_R, 0.22, C.SUIT_COL['D'], 4))
        self.particles.burst(sx, sy, 12, [C.SUIT_COL['D'], WHITE], speed=(60, 130), grav=200, up=40, floor_drop=2)
        if mods['rank']:
            self.hazards.append(BurnRing(self, b.x, b.y, b.z, r, 40))
        self.sound('thud', 0.8)
        self.engine.add_shake(5 if hit else 2)
        if hit:
            self.engine.hitstop(4)

    def _dash(self, p, wdx, wdy, dmg, mods, ghost=False):
        dist = C.DASH_DIST + 2.0 * mods['suit']
        hit = set()

        def on_step(x0, y0, x1, y1):
            for e in list(self.all_foes()):
                if e in hit or not e.alive or e.state == 'enter':
                    continue
                # distance from the swept segment
                px_, py_ = e.body.x - x0, e.body.y - y0
                sx_, sy_ = x1 - x0, y1 - y0
                L = sx_ * sx_ + sy_ * sy_
                t = 0.0 if L < 1e-9 else max(0.0, min(1.0, (px_ * sx_ + py_ * sy_) / L))
                cx, cy = x0 + sx_ * t, y0 + sy_ * t
                if math.hypot(e.body.x - cx, e.body.y - cy) < e.r + 0.55 and abs(e.body.z - p.body.z) < 1.3:
                    hit.add(e)
                    self.damage(e, dmg, 'C', cx, cy, knock=0.4, hitstop=1, shake=3)
            for pr in self.props_near(x1, y1, 0.5):
                if pr not in hit:
                    hit.add(pr)
                    pr.hit()

        sx0, sy0 = p.scene()
        p.start_dash(wdx, wdy, dist, on_step)
        self.sound('whoosh', 0.7)
        start = (p.body.x, p.body.y, p.body.z)

        def trail():
            sx1, sy1 = p.scene()
            self.fx.add(A.TrailFX(sx0, sy0 - 8, sx1, sy1 - 8, C.SUIT_COL['C'], 9, 0.3))
        self.after(C.DASH_TIME + 0.01, trail)
        ninja = getattr(self.director, 'skin', None) == 'ninja'
        if mods['rank'] or ninja:
            # an afterimage repeats the dash from the start (a rank match hits
            # for 70%; the NINJA skin's own afterimage for half)
            ghost_mult = 0.7 if mods['rank'] else 0.5
            def ghost_dash():
                gx, gy, gz = start
                ghit = set()
                steps = 10
                for i in range(steps):
                    x0 = gx + wdx * dist * i / steps
                    y0 = gy + wdy * dist * i / steps
                    x1 = gx + wdx * dist * (i + 1) / steps
                    y1 = gy + wdy * dist * (i + 1) / steps
                    for e in list(self.all_foes()):
                        if e in ghit or not e.alive:
                            continue
                        if math.hypot(e.body.x - x1, e.body.y - y1) < e.r + 0.6 and abs(e.body.z - gz) < 1.3:
                            ghit.add(e)
                            self.damage(e, dmg * ghost_mult, 'C', x1, y1, knock=0.3)
                a = self.arena.proj(gx, gy, gz)
                bpt = self.arena.proj(gx + wdx * dist, gy + wdy * dist, gz)
                self.fx.add(A.TrailFX(a[0], a[1] - 8, bpt[0], bpt[1] - 8, (170, 255, 210), 7, 0.3))
                self.sound('whoosh', 0.4)
            self.after(0.3, ghost_dash)

    def damage(self, e, dmg, suit, src_x, src_y, knock=0.3, hitstop=0, shake=0, quiet=False, true_dmg=False):
        if not e.alive:
            return
        d = self.director
        if not true_dmg:
            if e.shield > 0:
                dmg *= 0.5
            if e.kind == 'knight' and e.state != 'tell':
                # the shield faces the cat: hits from the front do half
                fx, fy = e.dir
                ax, ay = E.normalize(src_x - e.body.x, src_y - e.body.y)
                if fx * ax + fy * ay > 0.3:
                    dmg *= 0.5
            if e.boss:
                if suit == e.weak:
                    dmg *= C.BOSS_WEAK_BONUS
                if e.open_t <= 0:
                    dmg *= e.armor
        dmg = max(1, int(round(dmg)))
        before = e.hp
        e.hp -= dmg
        sx, sy = e.scene()
        hy = sy - e.height_px() * 0.55
        dx, dy = E.normalize(e.body.x - src_x, e.body.y - src_y)
        sdx, sdy = E.world_dir_to_screen(dx, dy)
        sdx, sdy = E.normalize(sdx, sdy)
        if not e.boss:
            e.kvx += dx * knock * 6
            e.kvy += dy * knock * 6
        e.juice.hit(sdx * random.uniform(3, 6), sdy * random.uniform(2, 4), wob=12 if not e.boss else 4)
        col = C.SUIT_COL.get(suit, C.IVORY)
        big = dmg >= 100
        crit = dmg >= C.CRIT_DMG
        if not quiet or random.random() < 0.3:
            self.pops.add(sx, hy - 6, str(dmg), C.GOLD_HI if crit else col,
                          scale=2.0 if crit else (1.6 if big else (1.25 if dmg >= 50 else 1.0)),
                          life=0.9 if crit else (0.8 if big else 0.65))
        self.particles.sparks(sx, hy, col, 6 if not quiet else 2)
        if crit and not quiet:
            # a boosted hit: crunch, gold sparks and a little kick
            self.sound('crit', 0.6)
            self.particles.sparks(sx, hy, C.GOLD_HI, 8, speed=(90, 190))
            self.fx.add(A.RingFX(sx, hy, 2, 12, 0.14, C.GOLD_HI, 2))
            shake = max(shake, 2)
        elif not quiet:
            self.sound(f'hit{random.randrange(3)}', 0.45)
        if hitstop:
            self.engine.hitstop(hitstop)
        if shake:
            self.engine.add_shake(shake)
        p = self.player
        p.combo_t = 0.0
        if e.boss:
            d.on_boss_damage(min(before, dmg), e)
        if e.hp <= 0:
            if d.has_rule('the_rake') and not e.boss:
                over = -e.hp
                if over >= 20:
                    d.on_chip(int(over // 20), sx, hy, rake=True)
            self.kill(e)

    def kill(self, e, silent=False):
        if not e.alive:
            return
        e.alive = False
        sx, sy = e.scene()
        hy = sy - e.height_px() * 0.5
        col = C.SUIT_COL[e.suit]
        # one white frame at 1.3x, then a burst
        img = e.img()
        self.fx.add(A.AfterImage(self.sprites.assets.white(self.sprites.assets.scaled(img, 1.3)), sx, sy + 2, 0.06, 255))
        self.fx.add(A.RingFX(sx, hy, 2, 14 if not e.elite else 26, 0.2, col, 2))
        self.particles.chunks(sx, hy, col, 10 if not e.elite else 22)
        if not silent:
            if e.elite or e.boss:
                self.sound('ekill', 0.9)
            else:
                # the bell climbs with the kill chain; a pile-up of kills on
                # one frame rings once instead of clipping the mixer
                now = pygame.time.get_ticks()
                if now - self._kill_snd_t >= C.KILL_SOUND_GAP_MS:
                    self._kill_snd_t = now
                    step = min(15, getattr(self.director, 'chain', 0) // C.KILL_PITCH_EVERY)
                    self.sound(f'kill{step}', 0.5)
            self.particles.stars(sx, hy, col, 2 if not e.elite else 10)
        if e.elite and not e.boss:
            self.engine.add_shake(4)
            self.engine.hitstop(3)
            self.fx.add(A.RingFX(sx, hy, 6, 40, 0.35, C.GOLD_HI, 3))
            self.pops.add(sx, hy - 18, 'ELITE DOWN!', C.GOLD_HI, scale=1.4, life=0.9, vy=-30)
        if e.boss:
            self.director.on_boss_killed(e)
            self.engine.hitstop(8)
            self.engine.add_shake(9)
            self.particles.confetti(sx, sy - 30, 60)
            return
        if sum(1 for f in self.fx.items if isinstance(f, RollingChip)) < C.ROLL_CHIP_CAP:
            self.fx.add(RollingChip(self, e.body.x, e.body.y, e.body.z, e.suit, big=e.elite))
        if not silent:
            value = e.d['chips']
            for _ in range(value if value <= 3 else 1):
                self.pickups.append(ChipPickup(self, e.body.x, e.body.y, e.body.z, 1 if value <= 3 else value))
        if e.kind == 'cutter' and e.split:
            for a in (-1, 1):
                s = self.spawn_enemy('cutter', e.body.x + a * 0.4, e.body.y - a * 0.4, entry=0.15)
                if s:
                    s.split = False
                    s.max_hp = s.hp = 10 * self.director.enemy_hp_mult()
                    s.scale = 0.65
                    s.d = dict(s.d, chips=0)
        if e.kind == 'sprout':
            self.zone_hazard(e.body.x, e.body.y, 0.8, 0.45, 0.25, C.SUIT_COL['C'], 'spore')
        self.director.on_kill(e)

    def hit_prop(self, pr):
        pr.hit()

    # -- slow roll abilities -----------------------------------------------
    def nova(self, r, dmg, knock=0.0, freeze=0.0, col=(255, 252, 244)):
        p = self.player
        b = p.body
        n = 0
        for e in list(self.all_foes()):
            if not e.alive:
                continue
            dd = E.dist((e.body.x, e.body.y), (b.x, b.y))
            if dd < r + e.r:
                if freeze:
                    e.freeze = max(e.freeze, freeze)
                if dmg:
                    self.damage(e, dmg, 'X', b.x, b.y, knock=knock, quiet=n > 6, true_dmg=True)
                elif knock:
                    dx, dy = E.normalize(e.body.x - b.x, e.body.y - b.y)
                    if not e.boss:
                        e.kvx += dx * knock * 6
                        e.kvy += dy * knock * 6
                n += 1
        sx, sy = p.scene()
        self.fx.add(A.RingFX(sx, sy, 4, r * ISO_R, 0.35, col, 5))
        return n

    def chain_lightning(self, n, dmg):
        p = self.player
        x, y = p.body.x, p.body.y
        pts = [self.arena.proj(x, y, p.body.z + 0.6)]
        hit = set()
        for _ in range(n):
            e = self.nearest_enemy(x, y, 8, exclude=hit)
            if e is None and self.boss and self.boss.alive and self.boss not in hit:
                e = self.boss
            if e is None:
                break
            hit.add(e)
            sx, sy = e.scene()
            pts.append((sx, sy - e.height_px() * 0.5))
            self.damage(e, dmg, 'X', x, y, knock=0.2, true_dmg=True)
            x, y = e.body.x, e.body.y
        self.fx.add(A.LightningFX(pts, (180, 220, 255), 0.35))
        self.sound('zap', 0.8)
        return len(hit)

    def screen_clear(self, boss_frac=0.10):
        for e in list(self.enemies):
            if e.alive:
                self.kill(e, silent=False)
        if self.boss and self.boss.alive:
            dmg = self.boss.max_hp * boss_frac
            self.damage(self.boss, dmg, 'X', self.player.body.x, self.player.body.y, true_dmg=True)
        self.shots.clear()
        self.engine.flash.trigger((255, 252, 244), 200, 0.3)
        self.engine.add_shake(8)

    def sweep_all(self):
        """End-of-round: everything left pops without paying out."""
        for e in list(self.enemies):
            if e.alive:
                e.alive = False
                sx, sy = e.scene()
                self.particles.burst(sx, sy - 8, 4, [C.SUIT_COL[e.suit], WHITE], speed=(20, 60), grav=0)
        self.enemies.clear()
        self.shots.clear()
        self.hazards.clear()

    # -- update ----------------------------------------------------------
    def update(self, dt, inp, control=True, allow_attack=True):
        p = self.player
        if dt <= 0:
            return
        self.timers.update(dt)
        if control and p.alive:
            p.control(dt, inp, allow_attack)
        else:
            p.juice.update(dt)
            p.t += dt
            self.physics.update_z(p.body, dt)
        # flow field toward the cat
        self.flow_t -= dt
        if self.flow_t <= 0:
            self.flow_t = 0.25
            self.flow.request(E.tile_of(p.body.x), E.tile_of(p.body.y))
        self.flow.work(400)          # a slice per frame: no single-frame spike
        self.hash.rebuild([e for e in self.enemies if e.alive])
        for e in self.enemies:
            if e.alive:
                e.update(dt)
        # shamans shield their friends
        for e in self.enemies:
            if e.alive and e.kind == 'clover_shaman' and e.state != 'enter':
                for o in self.hash.query(e.body.x, e.body.y, 3):
                    if o is not e:
                        o.shield = 0.3
        if self.boss and self.boss.alive:
            self.boss.update(dt)
            for c in list(self.boss.courtiers):
                if c.alive:
                    self.boss.hp = min(self.boss.max_hp, self.boss.hp + self.boss.max_hp * 0.006 * dt)
                else:
                    self.boss.courtiers.remove(c)
        movers = [e.body for e in self.enemies if e.alive and e.state in ('move', 'recover')]
        self.physics.separate(movers, self.hash, 5.0, dt, of_body=True)
        self.enemies = [e for e in self.enemies if e.alive]
        for lst_name in ('bolts', 'shots', 'hazards', 'pickups', 'props', 'terrain'):
            lst = getattr(self, lst_name)
            for o in lst:
                o.update(dt)
            setattr(self, lst_name, [o for o in lst if o.alive])
        self.fx.update(dt)
        self.particles.update(dt)
        self.pops.update(dt)
        px, py = p.scene()
        ax, ay = p.aim
        self.cam.lead_x = E.damp(self.cam.lead_x, ax * 14, 4, dt)
        self.cam.lead_y = E.damp(self.cam.lead_y, ay * 10, 4, dt)
        self.cam.follow(px, py - 10, dt)

    # -- drawing -----------------------------------------------------------
    def draw(self, surf, bright=False, show_aim=True):
        cam = self.cam
        ox, oy = cam.ox, cam.oy
        self.arena.draw(surf, cam, bright)
        for h in self.hazards:
            h.draw_ground(surf, ox, oy)
        # Painter's order: by the tile diagonal something stands on, then by
        # height, then by its exact depth. Raised blocks cut from the room
        # picture join the sort, so they cover whatever stands behind them
        # but never a cat standing on top of them.
        tile = E.tile_of
        things = []
        p = self.player

        def add(x, y, z, o):
            things.append((tile(x) + tile(y), z, x + y, o))

        foes = self.all_foes()
        for e in foes:
            if self.on_screen(e.body.x, e.body.y, e.body.z, 50):
                e.draw_ground(surf, ox, oy)
                add(e.body.x, e.body.y, e.body.z, e)
        for pr in self.props:
            if self.on_screen(pr.x, pr.y, pr.z, 40):
                pr.draw_ground(surf, ox, oy)
                add(pr.x, pr.y, pr.z - 0.01, pr)
        for t in self.terrain:
            add(t.x, t.y, t.z - 0.01, t)
        p.draw_ground(surf, ox, oy)
        add(p.body.x, p.body.y, p.body.z, p)
        for s in self.shots:
            s.draw_ground(surf, ox, oy)
            add(s.x, s.y, s.z, s)
        for b in self.bolts:
            b.draw_ground(surf, ox, oy)
            add(b.x, b.y, b.z, b)
        for c in self.pickups:
            add(c.x, c.y, c.z + 0.1, c)
        if things:
            Occluder.show_bright = bright
            for oc in self.arena.occluders:
                if oc.visible(ox, oy):
                    things.append((oc.tx + oc.ty, oc.top - 0.05, oc.tx + oc.ty, oc))
        things.sort(key=lambda t: (t[0], t[1], t[2]))
        for _, _, _, o in things:
            o.draw(surf, ox, oy)
        self.fx.draw(surf, ox, oy)
        self.particles.draw(surf, ox, oy)
        if show_aim and p.alive:
            self._draw_aim(surf, ox, oy)
        self.pops.draw(surf, self.engine.font, ox, oy)

    def _draw_aim(self, surf, ox, oy):
        p = self.player
        sx, sy = p.scene()
        ax, ay = p.aim
        wdx, wdy = world_dir_from_screen(ax, ay)
        tx, ty = p.body.x + wdx * 2.2, p.body.y + wdy * 2.2
        gx, gy = self.arena.proj(tx, ty, p.body.z)
        x, y = int(gx - ox), int(gy - oy)
        col = (243, 235, 216)
        pygame.draw.polygon(surf, (10, 8, 14), [(x, y - 4), (x + 6, y), (x, y + 4), (x - 6, y)], 1)
        pygame.draw.polygon(surf, col, [(x, y - 3), (x + 5, y), (x, y + 3), (x - 5, y)], 1)
