"""Bake the House Edge art from mocdocs into game/assets.

The game itself only needs pygame-ce. This one-off tool uses the art
pipeline in mocdocs/House_Edge_Final/code (Pillow, numpy, scipy) to render
the rooms, enemies, Royals and props, and copies Lucky's sheets.

    python tools/export_assets.py            (run from the game folder)
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.dirname(HERE)
ROOT = os.path.dirname(GAME)
SRC = next((os.path.join(ROOT, 'mocdocs', d) for d in ('House_Edge_Final', 'House_Edge_outline')
            if os.path.isdir(os.path.join(ROOT, 'mocdocs', d))), os.path.join(ROOT, 'mocdocs', 'House_Edge_Final'))
CODE = os.path.join(SRC, 'code')
OUT = os.path.join(GAME, 'assets')

sys.path.insert(0, CODE)
os.chdir(CODE)

from PIL import Image  # noqa: E402

import lucky  # noqa: E402
import accessories  # noqa: E402
import enemies  # noqa: E402
import bosses  # noqa: E402
import themes  # noqa: E402
import terrain  # noqa: E402
import render  # noqa: E402


def out(*p):
    path = os.path.join(OUT, *p)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def slug(s):
    return s.lower().replace(' ', '_').replace('-', '_')


def copy_lucky():
    art = os.path.join(SRC, 'art', 'lucky')
    files = {
        'lucky_sheet.png': os.path.join(art, 'lucky_sheet.png'),
        'lucky_jump_sheet.png': os.path.join(art, 'animations', 'lucky_jump_sheet.png'),
        'lucky_attack_sheet.png': os.path.join(art, 'animations', 'lucky_attack_sheet.png'),
        'lucky_dance_sheet.png': os.path.join(art, 'animations', 'lucky_dance_sheet.png'),
        'lucky_dance_timing.txt': os.path.join(art, 'animations', 'lucky_dance_timing.txt'),
        'lucky_hit_sheet.png': os.path.join(art, 'hit', 'lucky_hit_sheet.png'),
        'hit_spark_sheet.png': os.path.join(art, 'hit', 'hit_spark_sheet.png'),
        'player_ring.png': os.path.join(art, 'player_ring.png'),
        'shadow.png': os.path.join(SRC, 'art', 'tiles', 'shadow.png'),
    }
    for name, src in files.items():
        shutil.copy(src, out('lucky', name))
    print('copied Lucky sheets')


def export_accessories():
    plain = lucky.to_image(lucky.DIRS['S'])
    meta = {}
    for key, acc in accessories.ACCESSORIES.items():
        worn = lucky.to_image(accessories.wear(lucky.DIRS['S'], key))
        ov = Image.new('RGBA', worn.size, (0, 0, 0, 0))
        a, b = plain.load(), worn.load()
        for y in range(worn.height):
            for x in range(worn.width):
                if a[x, y] != b[x, y]:
                    ov.putpixel((x, y), b[x, y])
        ov.save(out('accessories', f'{key}.png'))
        meta[key] = {'name': acc['name'], 'price': acc['price']}
    with open(out('accessories', 'accessories.json'), 'w') as fh:
        json.dump(meta, fh, indent=1)
    print('exported accessories')


def export_enemies():
    meta = {}
    for name, suit, role, _mk, kind in enemies.ROSTER:
        frames = enemies.cycle(name, 4, dressed=True)
        for k, im in enumerate(frames):
            im.save(out('enemies', f'{slug(name)}_{k}.png'))
        meta[slug(name)] = {'name': name, 'suit': suit, 'role': role, 'attack': kind,
                            'w': frames[0].width, 'h': frames[0].height}
    with open(out('enemies', 'enemies.json'), 'w') as fh:
        json.dump(meta, fh, indent=1)
    print('exported enemies')


def export_bosses():
    for name, suit, _mk, weak in bosses.ROYALS:
        bosses.sprite(name).save(out('bosses', f'{slug(name)}.png'))
    print('exported Royals')


def export_props():
    for k, im in themes.props().items():
        im.save(out('props', f'{k}.png'))
    mats = themes.materials()
    for k in ('slot', 'spindle', 'goldbars', 'deposit'):
        try:
            im = mats[k]()
            if im is not None:
                im.save(out('props', f'block_{k}.png'))
        except Exception as e:  # some materials only exist in some themes
            print('skip', k, e)
    print('exported props')


SKIP_MATS = ('slot_top', 'goldbars_top', 'pallets_top')


def occluders(arena, name):
    """Masks of the raised blocks, furniture and props, one per tile.

    The room is baked into a single picture, so on its own nothing in it can
    ever cover an actor. For every tile that rises above the walking surface
    behind it, record exactly which pixels its own blocks and prop painted.
    The game cuts those pixels out of the room picture and depth-sorts them
    with the actors, so a cat behind a slot machine is hidden by it.

    Writes rooms/<name>_occ.png (a packed atlas of white alpha masks) and
    returns entries [tile_x, tile_y, top_z, room_x, room_y, w, h, atlas_x, atlas_y]."""
    N = terrain.N
    mats = themes.materials()
    P = themes.props()
    cache = {}

    def block_img(m, x, y):
        if m == 'floor':
            return render.floor_cube(arena, x, y)
        if m not in cache:
            cache[m] = mats[m]()
        return cache[m]

    pieces = []
    for y in range(N):
        for x in range(N):
            h = arena.h[y][x]
            if h <= 0:
                continue
            behind = [arena.h[y][x - 1] if x > 0 else 0,
                      arena.h[y - 1][x] if y > 0 else 0,
                      arena.h[y - 1][x - 1] if x > 0 and y > 0 else 0]
            behind = [b for b in behind if b > 0]
            # actor z of the lowest walking surface just behind this tile
            z_lo = (min(behind) - 1) if behind else h - 1
            layers = []
            for k, m in enumerate(arena.mat[y][x]):
                if m in SKIP_MATS:
                    continue
                tall = m in terrain.TALL
                top = k + (1 if tall else 0)
                if top <= z_lo:
                    continue
                sx, sy = render.proj(x, y, k)
                layers.append((block_img(m, x, y), sx - 16, sy - (24 if tall else 8)))
            if (x, y) in arena.props:
                sx, sy = render.proj(x, y, h)
                layers.append((P[arena.props[(x, y)]], sx - 16, sy - 8))
            if not layers:
                continue
            x0 = min(px for _, px, _ in layers)
            y0 = min(py for _, _, py in layers)
            x1 = max(px + im.width for im, px, _ in layers)
            y1 = max(py + im.height for im, _, py in layers)
            mask = Image.new('L', (x1 - x0, y1 - y0), 0)
            for im, px, py in layers:
                a = im.getchannel('A').point(lambda v: 255 if v > 0 else 0)
                mask.paste(255, (px - x0, py - y0), a)
            bbox = mask.getbbox()
            if not bbox:
                continue
            mask = mask.crop(bbox)
            pieces.append([x, y, h - 1, x0 + bbox[0], y0 + bbox[1], mask])

    # shelf-pack the masks into one atlas
    W = 1024
    cx = cy = shelf = 0
    for p in pieces:
        m = p[5]
        if cx + m.width > W:
            cx, cy, shelf = 0, cy + shelf + 1, 0
        p.append((cx, cy))
        cx += m.width + 1
        shelf = max(shelf, m.height)
    atlas = Image.new('RGBA', (W, max(1, cy + shelf)), (255, 255, 255, 0))
    entries = []
    for x, y, top, rx, ry, m, (ax, ay) in pieces:
        atlas.paste(Image.new('RGBA', m.size, (255, 255, 255, 255)), (ax, ay), m)
        entries.append([x, y, top, rx, ry, m.width, m.height, ax, ay])
    atlas.save(out('rooms', f'{name}_occ.png'))
    return entries


def export_rooms():
    for make in terrain.ARENAS:
        arena = make()
        name = slug(arena.name)
        img = render.render(arena, no_lucky=True)
        img.convert('RGB').save(out('rooms', f'{name}.png'))
        occ = occluders(arena, name)
        N = terrain.N
        solid = [[1 if (arena.h[y][x] > 0 and arena.mat[y][x][-1] in terrain.FURN) else 0
                  for x in range(N)] for y in range(N)]
        stairs = sorted([list(p) for p in getattr(arena, 'stairs', set())])
        meta = {
            'name': arena.name, 'n': N, 'ox': render.OX, 'oy': render.OY,
            'w': img.width, 'h': img.height,
            'heights': arena.h, 'solid': solid, 'stairs': stairs,
            'start': list(arena.lucky),
            'props': [[x, y, k] for (x, y), k in arena.props.items()],
            'occluders': occ,
        }
        with open(out('rooms', f'{name}.json'), 'w') as fh:
            json.dump(meta, fh)
        print('rendered', arena.name)


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    if '--rooms' not in sys.argv:          # --rooms re-bakes only the arenas
        copy_lucky()
        export_accessories()
        export_enemies()
        export_bosses()
        export_props()
    export_rooms()
    print('assets written to', OUT)
