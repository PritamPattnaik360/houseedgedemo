"""Bake Lucky's 24 shop skins (mocdocs/House_Edge_Skins) into game assets.

The skins are defined on Lucky's front-facing pixel map: a palette (fur,
eyes, visor), markings and clothes painted over the fur, and overlays such
as hats. The game animates Lucky with five facings and a few hundred
frames, so this tool rebuilds every frame of every sheet for each skin:

  1. recolour the frame with the skin's palette (every facing),
  2. paint the skin's markings / clothes onto the fur, following the head,
  3. add the hat on every facing, and the full outfit (bow ties, capes,
     shades...) on the camera-facing frames,
  4. rebuild the hurt flashes from the skinned idle frame.

Frames grow from 16x24 to 20x28 (2 px each side, 4 px on top) so hats and
antennae fit; the feet stay at the bottom centre.

    python tools/export_skins.py          (run from the game folder)

Writes assets/skins/<slug>/*.png and assets/skins/skins.json.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.dirname(HERE)
ROOT = os.path.dirname(GAME)
MOC = os.path.join(ROOT, 'mocdocs')
ART = next(os.path.join(MOC, d, 'code') for d in ('House_Edge_Final', 'House_Edge_outline')
           if os.path.isdir(os.path.join(MOC, d, 'code')))
SKINS_CODE = os.path.join(MOC, 'House_Edge_Skins', 'code')
LUCKY = os.path.join(GAME, 'assets', 'lucky')
OUT = os.path.join(GAME, 'assets', 'skins')

sys.path.insert(0, SKINS_CODE)
sys.path.insert(0, ART)

from PIL import Image  # noqa: E402

import lucky  # noqa: E402
import skins as SK  # noqa: E402

FACINGS = ['S', 'SE', 'E', 'NE', 'N']
FW, FH = 16, 24          # Lucky's frame
SW, SH = 20, 28          # skinned frame
PX, PY = 2, 4            # where Lucky's frame sits inside it
VISOR = {lucky.PAL[c] for c in 'lgG'}
OUTLINE = lucky.PAL['o']
HURT_RED = (238, 46, 66, 255)


def slug(name):
    return name.lower().replace(' ', '_').replace('-', '_')


def visor_box(img):
    """Bounding box (x0, x1, y0) of the visor's pixels, or None."""
    px = img.load()
    pts = [(x, y) for y in range(img.height) for x in range(img.width) if px[x, y] in VISOR]
    if not pts:
        return None
    xs = [p[0] for p in pts]
    return min(xs), max(xs), min(p[1] for p in pts)


REF = visor_box(lucky.to_image(lucky.DIRS['S']))


def head_offset(frame):
    """How far this frame's head sits from the front-facing idle frame's."""
    b = visor_box(frame)
    if b is None:
        return None
    cx = (b[0] + b[1]) / 2 - (REF[0] + REF[1]) / 2
    return int(math.floor(cx + 0.5)), b[2] - REF[2]


class Look:
    """One skin, boiled down to what every frame needs."""

    def __init__(self, skin):
        self.skin = skin
        self.name = skin[0]
        pal = SK.palette(skin)
        self.pal = pal
        m = SK.skin_map(skin, 'idle')
        # (MANEKI-NEKO's map is built waving, so against the plain pose his
        # raised paw lands in the overlay and stays up on every front frame)
        plain = SK.pad(lucky.DIRS['S'])
        bare = not any(ch in 'lgG' for row in m[8:10] for ch in row)
        # 1. palette swap, source colour -> skin colour
        self.remap = {}
        for ch, rgba in lucky.PAL.items():
            if ch != '.' and pal.get(ch, rgba) != rgba:
                self.remap[rgba] = pal[ch]
        if bare:                                # no visor: it turns into fur
            for ch, to in (('l', 'h'), ('g', 'w'), ('G', 'w')):
                self.remap[lucky.PAL[ch]] = pal[to]
        self.fur = {pal[c] for c in 'whs'}
        self.out = pal['o']
        # 2./3. what the skin adds on top of the plain cat
        self.paint, self.over, self.hat = [], [], []
        for y in range(SH):
            for x in range(SW):
                a, b = plain[y][x], m[y][x]
                if a == b:
                    continue
                col = (0, 0, 0, 0) if b == '.' else pal.get(b, SK.BASE.get(b))
                if a in SK.FUR_W and b != '.':
                    self.paint.append((x, y, b, col))
                else:
                    self.over.append((x, y, b, col))
                    visor_gone = a in 'lgG' and b in 'ohws'
                    if y <= 9 and b != '.' and not visor_gone:
                        self.hat.append((x, y, b, col))
        self.ghost = skin[2] == 'ghost'

    def recolor(self, frame):
        out = frame.copy()
        px = out.load()
        for y in range(out.height):
            for x in range(out.width):
                c = px[x, y]
                if c in self.remap:
                    px[x, y] = self.remap[c]
        return out

    def frame(self, src, facing):
        """One 16x24 frame of plain Lucky -> a 20x28 frame in this skin."""
        out = Image.new('RGBA', (SW, SH), (0, 0, 0, 0))
        out.paste(self.recolor(src), (PX, PY))
        off = head_offset(src)
        dx, dy = off or (0, 0)
        px = out.load()
        back = facing in ('N', 'NE')
        for x, y, ch, col in self.paint:
            if back and (y < 16 or ch in 'mn'):     # no face mask on the back of the head
                continue
            tx, ty = x + dx, y + dy
            if 0 <= tx < SW and 0 <= ty < SH and px[tx, ty] in self.fur:
                px[tx, ty] = col
        layer = self.over if facing == 'S' else (self.hat if off is not None else [])
        for x, y, ch, col in layer:
            tx, ty = x + dx, y + dy
            if 0 <= tx < SW and 0 <= ty < SH:
                px[tx, ty] = col
        if self.ghost:
            for y in range(SH):
                for x in range(SW):
                    r, g, b, a = px[x, y]
                    if a:
                        px[x, y] = (r, g, b, 200)
        return out

    def hurt(self, idle, k):
        """The four hit flashes, rebuilt from the skinned idle frame:
        white, red, dark red, then a red rim."""
        out = idle.copy()
        px = out.load()
        src = idle.load()
        mid = sum(self.pal['w'][:3]) / 3

        def solid(x, y):
            return 0 <= x < SW and 0 <= y < SH and src[x, y][3] > 0
        for y in range(SH):
            for x in range(SW):
                c = src[x, y]
                if not c[3]:
                    continue
                edge = not (solid(x - 1, y) and solid(x + 1, y) and solid(x, y - 1) and solid(x, y + 1))
                dark = c[:3] in (OUTLINE[:3], self.out[:3])
                if k == 3:
                    if edge:
                        px[x, y] = HURT_RED
                    continue
                if dark:
                    continue
                lum = sum(c[:3]) / 3
                tone = 0 if lum > mid + 30 else (2 if lum < mid - 10 else 1)
                if k == 0:
                    px[x, y] = (255, 250, 246, 255)
                elif k == 1:
                    px[x, y] = [(255, 150, 146, 255), HURT_RED, (150, 14, 34, 255)][tone]
                else:
                    px[x, y] = [(163, 56, 77, 255), (148, 42, 59, 255), (93, 18, 33, 255)][tone]
        return out


def cut(img, fw, fh):
    return [[img.crop((x * fw, y * fh, (x + 1) * fw, (y + 1) * fh)) for x in range(img.width // fw)]
            for y in range(img.height // fh)]


def paste(rows):
    sheet = Image.new('RGBA', (len(rows[0]) * SW, len(rows) * SH), (0, 0, 0, 0))
    for j, row in enumerate(rows):
        for i, fr in enumerate(row):
            sheet.paste(fr, (i * SW, j * SH))
    return sheet


def bake(skin, src):
    look = Look(skin)
    d = os.path.join(OUT, slug(skin[0]))
    os.makedirs(d, exist_ok=True)
    # lucky_sheet: rows of poses, one column per facing
    main = [[look.frame(fr, FACINGS[i]) for i, fr in enumerate(row)] for row in src['main']]
    paste(main).save(os.path.join(d, 'lucky_sheet.png'))
    # jump / attack: one row per facing
    for key in ('jump', 'attack'):
        rows = [[look.frame(fr, FACINGS[j]) for fr in row] for j, row in enumerate(src[key])]
        paste(rows).save(os.path.join(d, f'lucky_{key}_sheet.png'))
    # hurt: four flashes per facing, rebuilt from the skinned idle frame
    hit = [[look.hurt(main[0][i], k) for i in range(len(FACINGS))] for k in range(4)]
    paste(hit).save(os.path.join(d, 'lucky_hit_sheet.png'))
    # the lobby dance faces the camera
    paste([[look.frame(fr, 'S') for fr in src['dance'][0]]]).save(os.path.join(d, 'lucky_dance_sheet.png'))
    # the shop portrait, straight from the skin art: idle, blink, wave
    por = Image.new('RGBA', (SW * 3, SH), (0, 0, 0, 0))
    for i, pose in enumerate(('idle', 'blink', 'wave')):
        por.paste(SK.to_image(skin, pose), (i * SW, 0))
    por.save(os.path.join(d, 'portrait.png'))
    # sanity: the baked front idle frame should match the skin art
    ref = SK.to_image(skin, 'idle').load()
    got = main[0][0].load()
    miss = sum(1 for y in range(SH) for x in range(SW) if ref[x, y] != got[x, y])
    return miss


def main():
    def load(n):
        return Image.open(os.path.join(LUCKY, n)).convert('RGBA')
    src = {
        'main': cut(load('lucky_sheet.png'), FW, FH),
        'jump': cut(load('lucky_jump_sheet.png'), FW, FH),
        'attack': cut(load('lucky_attack_sheet.png'), FW, FH),
        'dance': cut(load('lucky_dance_sheet.png'), FW, FH),
    }
    os.makedirs(OUT, exist_ok=True)
    meta = []
    for skin in SK.SKINS:
        miss = bake(skin, src)
        meta.append({'key': slug(skin[0]), 'name': skin[0], 'rarity': skin[1]})
        print(f'{skin[0]:14s} front frame vs skin art: {miss} px differ')
    with open(os.path.join(OUT, 'skins.json'), 'w') as fh:
        json.dump(meta, fh, indent=1)
    print('skins written to', OUT)


if __name__ == '__main__':
    main()
