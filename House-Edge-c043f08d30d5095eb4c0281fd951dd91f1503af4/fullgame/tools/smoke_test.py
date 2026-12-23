"""Headless smoke test: a bot plays through lobby -> rounds -> showdown ->
boss -> cage, saving screenshots. Run from the game folder:

    python tools/smoke_test.py [out_dir] [seconds]
"""
import os
import random
import sys
import tempfile
import time

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ['APPDATA'] = tempfile.mkdtemp()      # don't touch the real save

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import pygame  # noqa: E402

import main as M  # noqa: E402
import states as S  # noqa: E402
import content as C  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), 'he_shots')
SECS = float(sys.argv[2]) if len(sys.argv) > 2 else 240
os.makedirs(OUT, exist_ok=True)


def press(inp, a):
    inp._press(a)


def release(inp, a):
    inp._release(a)


def main():
    g = M.Game()
    eng = g.engine
    eng.push(S.LobbyState(g))
    inp = eng.input
    rnd = random.Random(1)
    shots = {}
    frame = 0
    t0 = time.time()
    seen = set()
    last_state = None
    held = set()
    god = True
    while frame < SECS * 60 and eng.running:
        st = eng.state
        name = type(st).__name__
        if name != last_state:
            last_state = name
            print(f'[{frame / 60:6.1f}s] -> {name}', flush=True)
        for a in list(inp.down):
            release(inp, a)
        held.clear()
        # ---- bot
        if name == 'LobbyState' and frame % 60 == 30:
            if 'lobby' not in seen:
                seen.add('lobby')
            else:
                st.b_draw.update  # noqa
                g.start_run(0, seed=5)
        elif name == 'PreflopState' and frame % 40 == 20:
            press(inp, 'hand2')
        elif name == 'HelpState' and frame % 30 == 10:
            press(inp, 'confirm')
        elif name == 'RoundState':
            rs = st
            if god:
                rs.run.pips = max(rs.run.pips, 3)
            mv = rnd.choice(['up', 'down', 'left', 'right', None])
            if frame % 20 < 12 and mv:
                press(inp, mv)
                held.add(mv)
            # aim at the nearest enemy
            w = rs.world
            e = w.nearest_enemy(w.player.body.x, w.player.body.y, 12)
            if e is not None:
                px, py = w.cam.to_view(*w.player.scene())
                ex, ey = w.cam.to_view(*e.scene())
                inp.mouse = (int(ex), int(ey - 8))
                inp.last_device = 'kb'
            if frame % 9 == 0:
                press(inp, 'card1' if (frame // 9) % 2 else 'card2')
            if frame % 97 == 0:
                press(inp, 'jump')
            if frame % 151 == 0:
                press(inp, 'dodge')
            if rs.street >= 1 and rs.slowroll >= rs.slowroll_max() and frame % 30 == 0:
                press(inp, 'slowroll')
            if rs.boss_round and w.boss and frame % 600 == 0:
                w.boss.hp -= w.boss.max_hp * 0.2      # hurry the boss along
        elif name == 'BetWindowState' and frame % 20 == 5:
            press(inp, 'card1' if rnd.random() < 0.7 else 'card2')
        elif name == 'SlowRollState' and frame % 15 == 5:
            press(inp, 'hand1')
        elif name == 'ShowdownState' and frame % 30 == 0:
            if st.done:
                press(inp, 'confirm')
        elif name == 'CageState' and st.between and frame % 30 == 15:
            # shop stop between rounds: buy a card once, then play on
            if 'shop' not in seen and st.can_buy(C.SHOP[0]):
                seen.add('shop')
                st.menu.focus = st.menu.buttons.index(st.shop_buttons[0])
                inp.last_device = 'nav'
                press(inp, 'confirm')
            else:
                st.menu.focus = 0
                inp.last_device = 'nav'
                press(inp, 'confirm')
        elif name == 'CageState' and not st.between and frame % 60 == 30:
            if 'cage' not in seen:
                seen.add('cage')
                press(inp, 'menu_down')
            else:
                st.engine.reset(S.RoundState(g, st.run)) if st.run.floor < 2 and False else None
                g.engine.reset(S.CashOutState(g, st.run))
        elif name in ('CashOutState', 'BustState') and frame % 60 == 30:
            press(inp, 'confirm')
            if name == 'BustState' or 'cash' in seen:
                pass
            seen.add('cash')
        elif name == 'PickState':
            press(inp, 'hand1')
        for k in (30, 400, 900):
            pass
        eng._step(E_STEP)
        frame += 1
        # screenshots: first few frames of each state and periodically in rounds
        key = name
        n = shots.get(key, 0)
        if (n == 0 and frame % 20 == 0) or (frame % 300 == 0):
            eng._render()
            fn = os.path.join(OUT, f'{frame:06d}_{name}.png')
            pygame.image.save(eng.screen, fn)
            shots[key] = n + 1
        if 'cash' in seen and name == 'LobbyState':
            break
    print('frames', frame, 'real', round(time.time() - t0, 1), 's', 'fps-equiv', round(frame / (time.time() - t0)))


E_STEP = 1 / 60

if __name__ == '__main__':
    main()
