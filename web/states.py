"""states.py - every screen of House Edge: the lobby, shop and settings,
the round (the director that ties the poker rules to the fight), the
betting windows, the Slow Roll, the Showdown tally, the Cage, bust and
cash-out."""
import math
import random

import pygame

import animations as A
import content as C
import engine as E
import poker as P
import runsave
import story as STORY
import ui as U
from world import World, Arena

WHITE = (255, 252, 244)
# one colour per poker hand, HIGH CARD to ROYAL FLUSH
HAND_COLS = [WHITE, (111, 168, 220), (111, 168, 220), (95, 211, 141), (244, 185, 66), (229, 86, 109),
             (255, 200, 90), (255, 140, 60), (255, 120, 200), (255, 236, 140)]
HOUSE_RED = (240, 52, 72)     # showdown: the House's scoring cards
YOU_BLUE = (80, 160, 250)     # showdown: your scoring cards


# =================================================================== run
class Run:
    """Everything that lasts for one run (until bust or cash-out)."""

    def __init__(self, game, mult_idx, seed=None):
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.rng = random.Random(self.seed)
        self.mult_idx = mult_idx
        self.mult = C.multiplier(mult_idx)
        self.floor = 1
        self.round = 0              # 0..2 regular, 3 = boss
        self.chips = 100.0          # a starting stack to ante with
        self.streak = 1.0
        self.deck = P.Deck.starter(self.rng)
        self.rules = []
        self.max_pips = C.PLAYER_PIPS
        self.pips = C.PLAYER_PIPS
        self.max_armor = C.ARMOR_MAX
        self.lives = 0
        self.removals = 0
        self.insurance_used = False
        self.kills = {s: 0 for s in 'SHDC'}
        self.last_kill = 'S'
        self.stakes = []
        self.stats = dict(kills=0, hands_won=0, best_hand=-1, biggest_win=0, rounds=0, folds=0, peak_chips=100)
        self.mode = 'endless'       # 'story' for story mode (see story.py)
        self.story = None
        # the skin Lucky wears this run, and what it changes from the start
        sk = game.save.get('skin')
        self.skin = sk if sk in C.SKINS else None
        self.ghost_used = False
        if self.skin == 'bouncer':
            self.max_pips = self.pips = 5
        elif self.skin == 'ghost':
            self.max_pips = self.pips = 3
        elif self.skin == 'maneki_neko':
            self.lives = 1
        elif self.skin == 'golden_lucky':
            self.streak = 1.5

    def has_rule(self, k):
        return k in self.rules

    def chips_mult(self):
        m = self.mult['chips']
        if self.has_rule('side_bet'):
            m *= 1.2
        if C.floor_info(self.floor)['gimmick'] == 'vault':
            m *= 2
        if self.skin == 'golden_lucky':
            m *= 1.5
        return m

    def rate(self):
        return self.streak * self.chips_mult()

    def ante_for(self, floor):
        """The ante on a floor (HIGH ROLLER pays double)."""
        return C.ante(floor) * (2 if self.skin == 'high_roller' else 1)

    def add_streak(self, d):
        self.streak = max(1.0, round(self.streak + d, 2))

    def boss_suit(self):
        best = max(self.kills.values())
        tied = [s for s in 'SHDC' if self.kills[s] == best]
        return self.last_kill if self.last_kill in tied else tied[0]

    def house_order(self):
        return sorted('SHDC', key=lambda s: (self.kills[s], s))

    def stake_count(self, k):
        return self.stakes.count(k)


# ============================================================ base screen
class Screen(E.State):
    """A state with UI particles, stamps and the paw cursor."""

    def __init__(self, game):
        super().__init__(game.engine)
        self.g = game
        self.parts = A.Particles(200)
        self.stamps = A.Stamps()
        self.tw = A.Tweener()
        self.t = 0.0
        self.menu = None

    @property
    def inp(self):
        return self.engine.input

    @property
    def font(self):
        return self.engine.font

    def sound(self, n, v=1.0):
        self.engine.synth.play(n, v)

    def update_ui(self, rdt):
        self.t += rdt
        self.parts.update(rdt)
        self.stamps.update(rdt)
        self.tw.update(rdt)
        self.g.paw.update(rdt, self.inp)

    def draw_ui(self, surf):
        self.parts.draw(surf)
        self.stamps.draw(surf, self.font)

    def draw_cursor(self, surf):
        self.g.paw.draw(surf, self.inp)


def blit_lucky(surf, img, cx, feet, k):
    """Draw a Lucky frame scaled k times with its feet at (cx, feet), so
    16x24 plain frames and 20x28 skinned ones line up."""
    w, h = img.get_size()
    big = pygame.transform.scale(img, (w * k, h * k))
    surf.blit(big, (cx - w * k // 2, feet - h * k))
    return big


def dim(surf, alpha=150, col=(6, 10, 10)):
    s = pygame.Surface((E.W, E.H), pygame.SRCALPHA)
    s.fill(col + (alpha,))
    surf.blit(s, (0, 0))


# ================================================================= lobby
class LobbyState(Screen):
    def __init__(self, game):
        super().__init__(game)
        save = game.save
        self.mult_idx = min(save['mult_sel'], save['unlocked'])
        self.vault = A.Tally(save['vault'], 0.8, self._tick)
        self.mult_roll = A.Spring(0.0, k=400, d=18)
        self.dance_i = 0
        self.dance_t = 0.0
        self.aces = [A.CardAnim(196, 184), A.CardAnim(212, 180)]
        self.skin_pop = 0.0
        self.code = ''              # letters typed in the lobby, for the secret code
        self._build()

    def _tick(self, prog, d):
        self.sound(f'tick{min(23, int(prog * 20))}' if d > 0 else 'tickdown', 0.2)

    def draw_cursor(self, surf):
        self.g.paw.draw(surf, self.inp, cute=True)

    def _build(self):
        self.saved = runsave.load() if runsave.exists() else None
        if self.saved is not None:
            self.b_draw = U.Button((300, 110, 172, 40), 'DRAW', (200, 46, 66), sub='NEW RUN', scale=2)
            self.b_cont = U.Button((300, 154, 172, 26), 'CONTINUE', (40, 140, 90), sub=runsave.describe(self.saved),
                                   shine=True)
        else:
            self.b_draw = U.Button((300, 110, 172, 64), 'DRAW', (200, 46, 66),
                                   sub='PLAY A ROUND' if C.DEMO else 'START A RUN', scale=3, shine=True)
            self.b_cont = None
        self.b_shop = U.Button((300, 184, 55, 22), 'SHOP', (40, 140, 90))
        self.b_set = U.Button((358, 184, 56, 22), 'SETTINGS', (70, 70, 96))
        self.b_quit = U.Button((417, 184, 55, 22), 'QUIT', (90, 50, 60))
        new = not self.g.save['tutorial_done']
        self.b_tut = U.Button((300, 212, 84, 18), 'TUTORIAL', (190, 140, 40) if new else (50, 90, 120), shine=new)
        self.b_help = U.Button((388, 212, 84, 18), 'HOW TO PLAY', (50, 90, 120))
        self.b_story = U.Button((300, 236, 172, 26), 'STORY MODE', (120, 60, 160), sub='TAKE DOWN THE HOUSE', shine=True)
        self.b_left = U.Button((316, 68, 14, 14), '<', (60, 60, 80))
        self.b_right = U.Button((442, 68, 14, 14), '>', (60, 60, 80))
        # pick which owned skin Lucky wears into the run
        self.b_skin_l = U.Button((44, 210, 12, 12), '<', (60, 60, 80))
        self.b_skin_r = U.Button((194, 210, 12, 12), '>', (60, 60, 80))
        buttons = [self.b_draw, self.b_shop, self.b_set, self.b_quit, self.b_tut, self.b_help, self.b_story]
        # the demo has no skin shop, and a web page can't be quit: the row shares out what's left
        row = [b for b in (self.b_shop, self.b_set, self.b_quit)
               if not (b is self.b_shop and C.DEMO) and not (b is self.b_quit and E.WEB)]
        for b in (self.b_shop, self.b_quit):
            if b not in row:
                buttons.remove(b)
        w = (172 - 3 * (len(row) - 1)) // len(row)
        for i, b in enumerate(row):
            b.rect.x, b.rect.width = 300 + i * (w + 3), w
        if self.b_cont is not None:
            buttons.insert(0, self.b_cont)
        self.menu = U.Menu(buttons, default=0)

    def enter(self):
        self.engine.time_scale = 1.0
        self.engine.synth.play_music('music')

    def resume(self):
        self.vault.set(self.g.save['vault'])
        self.mult_idx = min(self.mult_idx, self.g.save['unlocked'])

    def update(self, dt, rdt):
        self.update_ui(rdt)
        g = self.g
        g.felt_red.update(rdt, g.settings['bg_motion'])
        self.vault.update(rdt)
        self.mult_roll.update(rdt)
        self.skin_pop = max(0.0, self.skin_pop - rdt * 4)
        # dance
        self.dance_t += rdt
        tm = g.sprites.dance_timing
        if tm and self.dance_t >= tm[self.dance_i][1]:
            self.dance_t = 0.0
            self.dance_i = (self.dance_i + 1) % len(tm)
        for i, a in enumerate(self.aces):
            a.update(rdt, self.inp.mouse, pygame.Rect(184, 170, 44, 50).collidepoint(*self.inp.mouse))
        inp = self.inp
        unlocked = g.save['unlocked']
        if self.b_left.update(rdt, inp, self.parts, synth=self.engine.synth) and self.mult_idx > 0:
            self.mult_idx -= 1
            self.mult_roll.kick(-120)
        if self.b_right.update(rdt, inp, self.parts, synth=self.engine.synth) and self.mult_idx < unlocked:
            self.mult_idx += 1
            self.mult_roll.kick(120)
        owned = [None] + [k for k in C.SKINS if k in g.save['skins']]
        if len(owned) > 1:
            cur = owned.index(g.save['skin']) if g.save['skin'] in owned else 0
            step = 0
            if self.b_skin_l.update(rdt, inp, self.parts, synth=self.engine.synth):
                step = -1
            if self.b_skin_r.update(rdt, inp, self.parts, synth=self.engine.synth):
                step = 1
            if step:
                g.save['skin'] = owned[(cur + step) % len(owned)]
                g.save.save()
                self.sound('flip', 0.7)
                self.skin_pop = 1.0
        if C.ADMIN_CODE and not C.DEMO and inp.typed:
            self.code = (self.code + ''.join(inp.typed).upper())[-len(C.ADMIN_CODE):]
            if self.code == C.ADMIN_CODE:
                self.code = ''
                self.sound('upgrade', 1.0)
                self.engine.flash.trigger((180, 120, 255), 140, 0.3)
                self.engine.reset(CutsceneGalleryState(g))
                return
        found = len(g.save['story']['endings'])
        self.b_story.sub = f'ENDINGS FOUND {found}/{len(STORY.ENDINGS)}' if found else 'TAKE DOWN THE HOUSE'
        if C.DEMO:
            self.b_story.sub = 'IN THE FULL GAME'
        hit = self.menu.update(rdt, inp, self.parts, self.engine.synth)
        if hit is not None and hit is self.b_cont:
            self.sound('elevator', 0.8)
            self.engine.reset(CageState(g, self.saved))
        elif hit is self.b_draw:
            runsave.clear()
            g.save['mult_sel'] = self.mult_idx
            g.save.save()
            self.sound('deal', 0.9)
            g.start_run(self.mult_idx)
        elif hit is self.b_shop:
            self.engine.push(ShopState(g))
        elif hit is self.b_set:
            self.engine.push(SettingsState(g))
        elif hit is self.b_help:
            self.engine.push(HelpState(g))
        elif hit is self.b_tut:
            import tutorial
            runsave.clear()
            self.sound('deal', 0.9)
            tutorial.start(g)
        elif hit is self.b_quit:
            self.engine.quit()
        elif hit is self.b_story and C.DEMO:
            self.sound('nope', 0.6)
            self.engine.push(DemoLockState(g))
        elif hit is self.b_story:
            runsave.clear()
            self.sound('deal', 0.9)
            g.start_story()

    def draw(self, surf):
        g = self.g
        font = self.font
        g.felt_red.draw(surf)
        # title
        A.wave_text(surf, font, 'HOUSE EDGE', 14, 12, (255, 226, 140), self.t, amp=1.5, scale=4, align='left')
        font.draw(surf, 'A CASINO YOU FIGHT' + ('  -  DEMO' if C.DEMO else ''), 16, 46, (255, 226, 140))
        # spotlight + stage
        spot = pygame.Surface((E.W, E.H), pygame.SRCALPHA)
        pygame.draw.polygon(spot, (255, 240, 200, 26), [(110, 0), (140, 0), (205, 200), (45, 200)])
        surf.blit(spot, (0, 0))
        cx, cy = 125, 186
        for k in range(3, -1, -1):
            col = (120 - k * 12, 24, 36)
            pygame.draw.polygon(surf, col, [(cx, cy - 26 + k * 4), (cx + 70, cy + k * 4), (cx, cy + 26 + k * 4),
                                            (cx - 70, cy + k * 4)])
        pygame.draw.polygon(surf, (150, 34, 50), [(cx, cy - 26), (cx + 70, cy), (cx, cy + 26), (cx - 70, cy)])
        for i in range(-2, 3):
            for j in range(-2, 3):
                if abs(i) + abs(j) <= 2:
                    surf.fill((220, 170, 70), (cx + (i - j) * 14 - 1, cy + (i + j) * 7 - 1, 3, 2))
        light = pygame.Surface((140, 52), pygame.SRCALPHA)
        pygame.draw.ellipse(light, (255, 230, 180, 40), light.get_rect())
        surf.blit(light, (cx - 70, cy - 26))
        # Lucky dancing at 4x
        skin = g.save['skin'] if g.save['skin'] in C.SKINS else None
        dance = g.sprites.look(skin)[1]
        frame = dance[self.dance_i % len(dance)]
        hop = g.sprites.dance_timing[self.dance_i][0] if g.sprites.dance_timing else 0
        frame = g.sprites.dressed(frame, g.save['worn'])
        ring = pygame.transform.scale(g.sprites.ring, (60, 30))
        surf.blit(ring, (cx - 30, cy - 15))
        blit_lucky(surf, frame, cx, cy + 4 - hop * 4, 4)
        # the skin, its passive and (blinking with it) its catch
        k = 1 + 0.3 * self.skin_pop
        name = C.skin_name(skin)
        img = font.render(name, C.skin_col(skin) if skin else WHITE)
        if k != 1:
            img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
        surf.blit(img, (cx - img.get_width() // 2, cy + 27 - (img.get_height() - 7) // 2))
        if skin:
            good, bad = C.SKINS[skin][2], C.SKINS[skin][3]
            if bad and int(self.t / 2) % 2:
                font.draw(surf, 'CATCH: ' + bad, cx, cy + 37, (236, 110, 120), align='center')
            else:
                font.draw(surf, good, cx, cy + 37, (150, 230, 170), align='center')
        elif g.save['skins']:
            font.draw(surf, 'NO SKIN, NO PASSIVE', cx, cy + 37, (150, 150, 160), align='center')
        else:
            font.draw(surf, 'SKINS IN THE FULL GAME' if C.DEMO else 'BUY SKINS IN THE SHOP', cx, cy + 37,
                      (150, 150, 160), align='center')
        if len(g.save['skins']):
            self.b_skin_l.draw(surf, font)
            self.b_skin_r.draw(surf, font)
        # pocket aces
        for a, s in zip(self.aces, 'SH'):
            a.tilt.target = -8 if s == 'S' else 6
            a.draw(surf, g.cards.face(P.Card(14, s), 'l'), g.cards.back('l'))
        # vault
        U.panel(surf, (300, 8, 172, 32))
        jx, jy = self.vault.jitter()
        font.draw(surf, '~o', 308, 14, C.GOLD)
        font.draw(surf, f'CHIPS {A.fmt(self.vault.value)}', 320 + jx, 14 + jy, C.GOLD_HI)
        font.draw(surf, 'IN THE VAULT', 320, 26, (180, 180, 190))
        # multiplier
        U.panel(surf, (300, 46, 172, 40))
        font.draw(surf, 'CHIPS MULTIPLIER', 306, 52, (200, 200, 210))
        m = C.multiplier(self.mult_idx)
        oy = int(self.mult_roll.value * 0.05)
        font.draw(surf, m['label'], 386, 70 + oy, WHITE, scale=2, align='center')
        nxt = self.mult_idx + 1
        if nxt > g.save['unlocked']:
            hint = 'HIGHER STAKES IN THE FULL GAME' if C.DEMO else f'BEAT FLOOR 5 TO UNLOCK {C.multiplier(nxt)["label"]}'
            font.draw(surf, hint, 386, 90, (150, 150, 160), align='center')
        else:
            font.draw(surf, m['text'], 386, 90, (240, 140, 120), align='center')
        self.b_left.draw(surf, font)
        self.b_right.draw(surf, font)
        self.menu.draw(surf, font)
        # high score
        best = g.save['best']
        U.panel(surf, (10, 232, 190, 32), edge=(111, 168, 220))
        font.draw(surf, 'HIGH SCORE', 16, 237, (111, 168, 220))
        font.draw(surf, f'FLOOR {best["floor"]}', 194, 237, WHITE, align='right')
        font.draw(surf, f'~o{A.fmt(best["chips"])}', 16, 250, C.GOLD_HI, scale=1)
        font.draw(surf, f'AT {best["mult"]}', 194, 250, (180, 180, 190), align='right')

        self.draw_ui(surf)
        self.draw_cursor(surf)


# ================================================================== shop
def short_price(p):
    if p < 1000:
        return str(p)
    return f'{p // 1000}K' if p % 1000 == 0 else f'{p / 1000:.1f}K'


class CutsceneGalleryState(Screen):
    """The secret cutscene viewer (type C.ADMIN_CODE in the lobby): every story
    scene and ending, played on a throwaway run. Nothing is saved."""
    COLS, ROWS = 3, 10
    BW, BH = 150, 18

    def __init__(self, game, sel=0):
        super().__init__(game)
        self.entries = STORY.gallery_entries()
        found = set(game.save['story']['endings'])
        self.buttons = []
        x0 = (E.W - self.COLS * (self.BW + 4)) // 2
        for i, (label, sid) in enumerate(self.entries):
            col, row = i // self.ROWS, i % self.ROWS
            if sid.startswith('ending_'):
                c = (150, 110, 30) if sid[7:] in found else (110, 80, 40)
            elif sid == 'cards':
                c = (40, 110, 130)
            else:
                c = (100, 50, 140)
            self.buttons.append(U.Button((x0 + col * (self.BW + 4), 46 + row * (self.BH + 3), self.BW, self.BH),
                                         label, c, data=sid))
        self.b_back = U.Button((14, 12, 48, 18), 'BACK', (70, 70, 96), key='back')
        self.b_all = U.Button((E.W - 136, 12, 60, 18), 'PLAY ALL', (40, 140, 90), shine=True)
        self.b_fast = U.Button((E.W - 72, 12, 58, 18), 'FAST ALL', (40, 110, 130))
        self.menu = U.Menu(self.buttons + [self.b_all, self.b_fast, self.b_back],
                           default=min(sel, len(self.buttons) - 1))

    def enter(self):
        self.engine.time_scale = 1.0
        self.engine.synth.play_music('music')

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.g.felt_red.update(rdt, self.g.settings['bg_motion'])
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        back = lambda i: self.engine.reset(CutsceneGalleryState(self.g, i))       # noqa: E731
        if hit is self.b_back:
            self.engine.reset(LobbyState(self.g))
        elif hit is self.b_all or hit is self.b_fast:
            self.sound('deal', 0.8)
            STORY.gallery_play_all(self.g, back, fast=hit is self.b_fast)
        elif hit is not None:
            i = self.buttons.index(hit)
            self.sound('deal', 0.8)
            STORY.gallery_play(self.g, hit.data, lambda: back(i))

    def draw(self, surf):
        font = self.font
        self.g.felt_red.draw(surf)
        font.draw(surf, 'CUTSCENES', E.W // 2, 12, C.GOLD_HI, scale=2, align='center')
        font.draw(surf, 'NOTHING IS SAVED.  IN A SCENE: TAB NEXT SCENE, F FAST, HOLD ESC SKIP', E.W // 2, 33,
                  (200, 190, 220), align='center')
        self.menu.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


class ShopState(Screen):
    """The lobby Shop, paid from the vault. Two tabs: SKINS change Lucky's
    look and give a passive for the run (one worn at a time); ACCESSORIES
    are cosmetic and stack on top of any skin."""
    GX, GY = 178, 40              # the skin grid: 6 x 4 tiles
    TW, TH = 46, 52

    def __init__(self, game, tab='skins'):
        super().__init__(game)
        save = game.save
        meta = game.sprites.accessory_meta
        self.acc_keys = sorted(meta, key=lambda k: meta[k]['price'])
        self.skin_keys = list(C.SKINS)
        self.pick = save['skin'] or self.skin_keys[0]
        self.try_on = save['worn']
        self.vault = A.Tally(save['vault'], 0.8,
                             lambda p, d: self.sound('tickdown' if d < 0 else f'tick{int(p * 20)}', 0.2))
        self.b_skins = U.Button((180, 12, 56, 18), 'SKINS', (60, 40, 30))
        self.b_acc = U.Button((240, 12, 86, 18), 'ACCESSORIES', (34, 24, 30))
        self.b_back = U.Button((122, 12, 48, 18), 'BACK', (70, 70, 96), key='back')
        self.b_act = U.Button((14, 238, 148, 22), '', (46, 140, 88), shine=True)
        self.tiles = []
        for i, k in enumerate(self.skin_keys):
            x = self.GX + (i % 6) * 49
            y = self.GY + (i // 6) * 55
            self.tiles.append(U.Button((x, y, self.TW, self.TH), '', (24, 18, 30), data=k))
        self.acc_buttons = []
        for i, k in enumerate(self.acc_keys):
            x = self.GX + (i % 2) * 148
            y = 44 + (i // 2) * 58
            self.acc_buttons.append(U.Button((x, y, 142, 50), '', (40, 52, 60), data=k))
        self._tiles = {}
        self.tab = tab
        self._set_tab(tab)

    def _set_tab(self, tab):
        self.tab = tab
        if tab == 'skins':
            self.menu = U.Menu(self.tiles + [self.b_act, self.b_skins, self.b_acc, self.b_back])
        else:
            self.menu = U.Menu(self.acc_buttons + [self.b_skins, self.b_acc, self.b_back])

    # -- skins
    def locked(self, k):
        return self.g.save['deepest'] < C.SKIN_LOCK.get(k, 0)

    def skin_state(self, k):
        save = self.g.save
        if save['skin'] == k:
            return 'worn'
        if k in save['skins']:
            return 'owned'
        if self.locked(k):
            return 'locked'
        return 'buy' if save['vault'] >= C.skin_price(k) else 'poor'

    def _skin_action(self, k):
        save = self.g.save
        st = self.skin_state(k)
        if st == 'worn':
            save['skin'] = None
            self.sound('card', 0.7)
            self.stamps.add('PLAIN LUCKY', 88, 132, WHITE, scale=1, hold=0.5)
        elif st == 'owned':
            save['skin'] = k
            self.sound('card', 0.8)
            self.stamps.add('WEARING ' + C.skin_name(k), 88, 132, C.skin_col(k), scale=1, hold=0.6)
        elif st == 'buy':
            price = C.skin_price(k)
            save['vault'] -= price
            save['skins'].append(k)
            save['skin'] = k
            self.vault.set(save['vault'])
            self.sound('cash', 0.9)
            col = C.skin_col(k)
            self.stamps.add('NEW SKIN!', 88, 60, col, scale=2, hold=0.7, sub=C.skin_name(k))
            self.parts.confetti(88, 100, 40)
            if C.SKINS[k][1] == 'LEGENDARY':
                self.engine.flash.trigger(col, 120, 0.3)
                self.sound('upgrade', 1.0)
        else:
            self.sound('nope', 0.6)
            self.b_act.lift.kick(-80)
            return
        save.save()

    def update(self, dt, rdt):
        self.update_ui(rdt)
        g = self.g
        g.felt_red.update(rdt, g.settings['bg_motion'])
        self.vault.update(rdt)
        save = g.save
        if self.tab == 'skins':
            st = self.skin_state(self.pick)
            label = {'worn': 'TAKE OFF', 'owned': 'WEAR', 'buy': f'BUY {A.fmt(C.skin_price(self.pick))}',
                     'poor': f'NEED {A.fmt(C.skin_price(self.pick))}',
                     'locked': f'REACH FLOOR {C.SKIN_LOCK.get(self.pick, 0)}'}[st]
            self.b_act.label = label
            self.b_act.enabled = st not in ('poor', 'locked')
            self.b_act.col = (46, 140, 88) if st in ('buy', 'owned') else (90, 70, 90)
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        if hit is self.b_back:
            self.engine.pop()
            return
        if hit is self.b_skins and self.tab != 'skins':
            self._set_tab('skins')
            self.sound('card', 0.6)
        elif hit is self.b_acc and self.tab != 'acc':
            self._set_tab('acc')
            self.sound('card', 0.6)
        if self.tab == 'skins':
            if hit in self.tiles:
                if hit.data == self.pick:
                    self._skin_action(hit.data)      # a second click buys / wears it
                else:
                    self.pick = hit.data
                    self.sound('flip', 0.5)
            elif hit is self.b_act:
                self._skin_action(self.pick)
            return
        for b in self.acc_buttons:
            if b.hover:
                self.try_on = b.data
        if hit in self.acc_buttons:
            k = hit.data
            price = g.sprites.accessory_meta[k]['price']
            if k in save['owned']:
                save['worn'] = None if save['worn'] == k else k
                self.sound('card', 0.7)
                save.save()
            elif save['vault'] >= price:
                save['vault'] -= price
                save['owned'].append(k)
                save['worn'] = k
                save.save()
                self.vault.set(save['vault'])
                self.sound('cash', 0.9)
                self.stamps.add('BOUGHT!', 88, 132, C.GOLD_HI, scale=2, hold=0.5)
                cx, cy = hit.rect.center
                for i in range(14):
                    self.parts.add(A.Particle(cx, cy, random.uniform(-40, 40) + (400 - cx) * 1.6,
                                              random.uniform(-120, -40), 0.6, C.GOLD, 2, 300, 0.0, None))
            else:
                self.sound('nope', 0.6)
                hit.lift.kick(-80)
                self.stamps.add('NOT ENOUGH CHIPS', 88, 132, (240, 90, 100), scale=1, hold=0.4)

    # -- drawing
    def _preview(self):
        """What the big Lucky on the stage wears: the skin under the mouse
        (or picked), plus the accessory being tried on."""
        save = self.g.save
        if self.tab == 'skins':
            skin = self.pick
            for b in self.tiles:
                if b.hover or b.rect.collidepoint(*self.inp.mouse):
                    skin = b.data
            return skin, save['worn']
        return save['skin'], self.try_on

    def _tab(self, surf, font, b, on):
        r = b.rect.move(0, 0 if on else 2)
        pygame.draw.rect(surf, (60, 40, 30) if on else (34, 24, 30), r)
        pygame.draw.rect(surf, C.GOLD_HI if on else (110, 96, 70), r, 1)
        font.draw(surf, b.label, r.centerx, r.y + 6, C.GOLD_HI if on else (160, 154, 170), align='center')

    def draw(self, surf):
        g = self.g
        font = self.font
        save = g.save
        g.felt_red.draw(surf)
        font.draw(surf, 'THE SHOP', 10, 12, C.GOLD_HI, scale=2)
        self.b_back.draw(surf, font)
        self._tab(surf, font, self.b_skins, self.tab == 'skins')
        self._tab(surf, font, self.b_acc, self.tab == 'acc')
        U.panel(surf, (334, 8, 138, 28))
        font.draw(surf, '~o', 340, 13, C.GOLD)
        font.draw(surf, f'CHIPS {A.fmt(self.vault.value)}', 352, 13, C.GOLD_HI)
        font.draw(surf, 'IN THE VAULT', 352, 24, (180, 180, 190))
        # the stage and Lucky trying it on
        skin, acc = self._preview()
        spot = pygame.Surface((180, 150), pygame.SRCALPHA)
        pygame.draw.polygon(spot, (255, 240, 200, 22), [(76, 0), (100, 0), (150, 128), (26, 128)])
        surf.blit(spot, (0, 0))
        cx, cy = 88, 128
        pygame.draw.polygon(surf, (110, 26, 40), [(cx, cy - 14), (cx + 58, cy + 4), (cx, cy + 22), (cx - 58, cy + 4)])
        pygame.draw.polygon(surf, (150, 34, 50), [(cx, cy - 18), (cx + 58, cy), (cx, cy + 18), (cx - 58, cy)])
        sh = pygame.Surface((44, 12), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (0, 0, 0, 90), sh.get_rect())
        surf.blit(sh, (cx - 22, cy - 4))
        pose = 1 if self.t % 3.0 > 2.85 else 0
        img = g.sprites.dressed(g.sprites.portrait(skin, pose), acc)
        blit_lucky(surf, img, cx, cy + 2, 3)
        if self.tab == 'skins':
            self._draw_skins(surf, font, save)
        else:
            self._draw_acc(surf, font, save, skin, acc)
        self.draw_ui(surf)
        self.draw_cursor(surf)

    def _draw_skins(self, surf, font, save):
        k = self.pick          # the details and the button follow the picked tile; hover only tries it on
        name, rar, good, bad, passive, catch = C.SKINS[k]
        col = C.SKIN_RARITY[rar][0]
        # details panel
        U.panel(surf, (6, 156, 164, 108), edge=col)
        font.draw(surf, name, 12, 161, C.IVORY)
        font.draw(surf, rar, 166, 161, col, align='right')
        y = 172
        for ln in U.wrap(passive, 25):
            font.draw(surf, ln, 12, y, (150, 230, 170))
            y += 8
        if catch:
            for ln in U.wrap('CATCH: ' + catch, 25):
                font.draw(surf, ln, 12, y, (236, 110, 120))
                y += 8
        self.b_act.draw(surf, font)
        # the grid
        for b in self.tiles:
            sk = b.data
            st = self.skin_state(sk)
            c = C.skin_col(sk)
            sel = sk == self.pick
            r = b.rect.move(0, -int(round(b.lift.value)) - (1 if sel and int(self.t * 3) % 2 else 0))
            surf.fill((24, 18, 30), r)
            pygame.draw.rect(surf, (10, 8, 14), r, 1)
            pygame.draw.rect(surf, (255, 246, 226) if sel else c, r.inflate(-2, -2), 2 if sel or b.hover else 1)
            surf.blit(self._tile_img(sk, st == 'locked'), (r.x + 3, r.y + 1))
            surf.fill((14, 10, 18), (r.x + 2, r.bottom - 11, r.w - 4, 9))
            if st == 'worn':
                tag, tc = 'WORN', (95, 211, 141)
            elif st == 'owned':
                tag, tc = 'OWNED', (111, 168, 220)
            elif st == 'locked':
                tag, tc = f'FL {C.SKIN_LOCK[sk]}', (150, 144, 160)
            else:
                tag = short_price(C.skin_price(sk))
                tc = C.GOLD_HI if st == 'buy' else (150, 110, 110)
            font.draw(surf, tag, r.centerx, r.bottom - 10, tc, align='center')

    def _tile_img(self, sk, locked):
        """A skin's head and shoulders at 2x for its tile (a dark
        silhouette while locked), made once."""
        cache = self._tiles
        if (sk, locked) not in cache:
            por = self.g.sprites.portrait(sk).subsurface((0, 0, 20, 22))
            big = pygame.transform.scale(por, (40, 44))
            if locked:
                big.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
                big.fill((8, 6, 12, 0), special_flags=pygame.BLEND_RGBA_ADD)
            cache[(sk, locked)] = big
        return cache[(sk, locked)]

    def _draw_acc(self, surf, font, save, skin, acc):
        U.panel(surf, (6, 156, 164, 108))
        if acc:
            font.draw(surf, self.g.sprites.accessory_meta[acc]['name'], 88, 164, WHITE, align='center')
        else:
            font.draw(surf, 'NO ACCESSORY', 88, 164, (180, 180, 190), align='center')
        for i, ln in enumerate(U.wrap('ACCESSORIES ARE JUST FOR LOOKS. THEY STACK ON TOP OF ANY SKIN. '
                                      'CLICK ONE TO BUY IT, CLICK AGAIN TO TAKE IT OFF.', 26)):
            font.draw(surf, ln, 12, 182 + i * 9, (200, 190, 190))
        for b in self.acc_buttons:
            k = b.data
            b.draw(surf, font)
            r = b.rect.move(0, -int(round(b.lift.value)))
            por = self.g.sprites.dressed(self.g.sprites.portrait(save['skin']), k)
            surf.blit(pygame.transform.scale(por, (30, 42)), (r.x + 5, r.y + 4))
            meta = self.g.sprites.accessory_meta[k]
            font.draw(surf, meta['name'], r.x + 42, r.y + 10, WHITE)
            if save['worn'] == k:
                font.draw(surf, 'WORN', r.x + 42, r.y + 26, (95, 211, 141))
            elif k in save['owned']:
                font.draw(surf, 'OWNED', r.x + 42, r.y + 26, (111, 168, 220))
            else:
                ok = save['vault'] >= meta['price']
                font.draw(surf, f'~o{A.fmt(meta["price"])}', r.x + 42, r.y + 26, C.GOLD_HI if ok else (150, 110, 110))


# ============================================================== settings
def next_volume(v):
    """The next step up from v, wrapping from 100% to OFF."""
    steps = C.VOLUME_STEPS
    for step in steps:
        if step > v + 0.01:
            return step
    return steps[0]


class SettingsState(Screen):
    overlay = True

    def __init__(self, game):
        super().__init__(game)
        self.rows = ['volume', 'music', 'shake', 'hitstop', 'crt', 'bg_motion', 'fullscreen', 'scaling']
        if E.WEB:
            # the page handles fullscreen and scaling, and the browser build has no sound
            self.rows = [r for r in self.rows if r not in ('fullscreen', 'scaling', 'volume', 'music')]
        self.labels = {'shake': 'SCREEN SHAKE', 'hitstop': 'HIT-STOP',
                       'crt': 'CRT EFFECT (F10)', 'bg_motion': 'BACKGROUND MOTION', 'volume': 'SOUND EFFECTS',
                       'music': 'MUSIC', 'fullscreen': 'FULLSCREEN (F11)', 'scaling': 'SCALING'}
        self.buttons = [U.Button((150, 48 + i * 21, 180, 18), '', (50, 60, 70), data=k) for i, k in enumerate(self.rows)]
        self.b_back = U.Button((190, 220, 100, 20), 'BACK', (70, 70, 96), key='back')
        self.menu = U.Menu(self.buttons + [self.b_back])

    def value(self, k):
        s = self.g.settings
        v = s[k]
        if k == 'shake':
            return 'ON' if v >= 1 else 'REDUCED' if v > 0 else 'OFF'
        if k in ('volume', 'music'):
            return 'OFF' if v <= 0 else f'{int(round(v * 100))}%'
        if k == 'scaling':
            return 'FILL WINDOW' if v == 'fill' else 'SHARP PIXELS'
        return 'ON' if v else 'OFF'

    def update(self, dt, rdt):
        self.update_ui(rdt)
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        s = self.g.settings
        if hit is self.b_back:
            s.save()
            self.engine.pop()
        elif hit:
            k = hit.data
            if k == 'shake':
                s[k] = {1.0: 0.4, 0.4: 0.0}.get(s[k], 1.0)
            elif k == 'volume':
                s[k] = next_volume(s[k])
                self.engine.synth.set_volume(s[k])
                if s[k] > 0:
                    self.sound('chip', 0.8)              # a sample at the new level
            elif k == 'music':
                s[k] = next_volume(s[k])
                self.engine.synth.set_music(s[k])
            elif k == 'fullscreen':
                self.engine.toggle_fullscreen()
            elif k == 'scaling':
                s[k] = 'sharp' if s[k] == 'fill' else 'fill'
                self.engine.on_scaling_changed()
            else:
                s[k] = not s[k]
            s.save()

    def draw(self, surf):
        dim(surf, 190)
        font = self.font
        U.panel(surf, (130, 20, 220, 228))
        font.draw(surf, 'SETTINGS', 240, 28, C.GOLD_HI, scale=2, align='center')
        for b in self.buttons:
            b.label = f'{self.labels[b.data]}: {self.value(b.data)}'
            b.draw(surf, font)
        self.b_back.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


HELP = [
    ('WASD', 'MOVE (FOLLOWS THE SCREEN)'),
    ('MOUSE / ARROWS', 'AIM'),
    ('Z / C', 'PICK HOLE CARD 1 / 2 (STAYS PICKED)'),
    ('X / LEFT CLICK', 'HOLD TO FIRE THE PICKED CARD'),
    ('RIGHT CLICK', 'SWITCH CARDS'),
    ('SPACE', 'JUMP (CLEARS 1 BLOCK, DODGES SHOCKWAVES)'),
    ('SHIFT', 'DODGE ROLL'),
    ('Q', 'SLOW ROLL: CHAIN POKER HANDS (1-4 TO PICK)'),
    ('R', 'REDRAW BOTH HOLE CARDS (FEE CLIMBS) / BOARD AT RIVER'),
    ('BETTING', 'Z CHECK, C RAISE, HOLD G TO FOLD'),
    ('ESC', 'PAUSE'),
]
RULES = [
    'EVERY ROUND IS A HAND OF HOLD\'EM VS THE HOUSE.',
    'SUIT SETS THE MOVE, RANK SETS THE POWER.',
    '~s SLASH  ~h SHOT  ~d SHOCKWAVE  ~c DASH-STRIKE',
    'KILLS DEAL THE BOARD. NOTHING AT THE RIVER? R REDRAWS IT.',
    'BOARD CARDS MATCHING YOUR SUIT OR RANK UPGRADE YOU.',
    'BLUE ARMOR SOAKS HITS. 7S WITHOUT A HIT RELOADS IT.',
    'SWITCH CARDS BETWEEN HITS FOR COMBOS. CHAIN KILLS!',
    'WINS RAISE THE STREAK. EVERY CHIP IS MULTIPLIED BY IT.',
]


class HelpState(Screen):
    """How to play, then three pages explaining every upgrade: board-card
    weapon upgrades, the shop, and the House Rules. Left / right flips."""
    overlay = True
    def __init__(self, game, page=0):
        super().__init__(game)
        self.page = page
        self.b_back = U.Button((190, 240, 100, 20), 'GOT IT', (40, 140, 90), key='back')
        self.b_prev = U.Button((24, 240, 70, 20), '< PREV', (70, 70, 96), key='menu_left')
        self.b_next = U.Button((386, 240, 70, 20), 'NEXT >', (70, 70, 96), key='menu_right')
        self.pages = [None, self._poker(), self._weapons(), self._shop()]
        self.TITLES = ['HOW TO PLAY', 'POKER AND THE PAYOUT', 'WEAPON UPGRADES', 'THE SHOP']
        rule_pages = [] if C.DEMO else self._rules()          # no house rules in the demo
        for i, pg in enumerate(rule_pages):
            self.pages.append(pg)
            self.TITLES.append(f'HOUSE RULES {i + 1}/{len(rule_pages)}')
        skin_pages = [] if C.DEMO else self._skins()          # no skin shop in the demo
        for i, pg in enumerate(skin_pages):
            self.pages.append(pg)
            self.TITLES.append(f"LUCKY'S SKINS {i + 1}/{len(skin_pages)}")

    def _poker(self):
        rows, y = [], 34
        for head, text in C.POKER_INFO:
            rows.append((24, y, head, C.GOLD_HI))
            for j, ln in enumerate(U.wrap(text, 57)):
                rows.append((108, y + j * 10, ln, (220, 225, 225)))
            y += max(1, len(U.wrap(text, 57))) * 10 + 5
        if C.DEMO:
            return rows                                  # no enhancements in the demo
        rows.append((24, y, 'CARD ENHANCEMENTS (SHOP)', C.GOLD_HI))
        y += 12
        for k, (name, desc, col) in C.ENHANCEMENTS.items():
            rows.append((24, y, name, col))
            rows.append((108, y, desc, (220, 225, 225)))
            y += 10
        return rows

    # each page is a list of (x, y, text, colour) rows
    def _weapons(self):
        rows, y = [], 34
        for ln in U.wrap("WHILE A BOARD CARD IS OUT, IT POWERS UP EVERY HOLE CARD IT MATCHES. "
                         "SAME SUIT: A BIGGER VERSION OF THE MOVE (STACKS). SAME RANK: A NEW TRICK. "
                         "THE + MARKS OVER YOUR CARDS COUNT THEM, THE TEXT ABOVE SAYS WHAT THEY DO.", 72):
            rows.append((24, y, ln, WHITE))
            y += 10
        y += 4
        for su in 'SHDC':
            wi = C.WEAPON_INFO[su]
            rows.append((24, y, f'~{su.lower()} {C.WEAPON_NAME[su]}', C.SUIT_COL[su]))
            rows.append((112, y, wi['base'], WHITE))
            rows.append((112, y + 10, wi['suit'], (200, 220, 210)))
            rows.append((112, y + 20, wi['rank'], C.GOLD_HI))
            y += 32
        y += 2
        for ln in U.wrap(C.RANK_INFO, 72):
            rows.append((24, y, ln, (200, 220, 210)))
            y += 10
        return rows

    def _shop(self):
        rows, y = [], 34
        rows.append((24, y, 'SPEND CHIPS AFTER EVERY ROUND. PRICES RISE 25% PER FLOOR.', WHITE))
        y += 16
        for item in C.shop_items():
            lines = U.wrap(C.SHOP_INFO[item['key']], 55)
            rows.append((24, y, item['name'], C.GOLD_HI))
            rows.append((24, y + 9, f'~o{item["cost"]}+', (200, 180, 120)))
            for j, ln in enumerate(lines):
                rows.append((120, y + j * 9, ln, (220, 225, 225)))
            y += max(2, len(lines)) * 9 + 4
        return rows

    def _skins(self, per=8):
        """Every skin with its passive (green) and catch (red), 8 a page."""
        pages = []
        keys = list(C.SKINS)
        for p0 in range(0, len(keys), per):
            rows, y = [], 34
            rows.append((24, y, 'BUY SKINS IN THE LOBBY SHOP WITH VAULT CHIPS. WEAR ONE PER RUN.', WHITE))
            rows.append((24, y + 9, 'SWITCH WITH THE ARROWS UNDER LUCKY. ACCESSORIES ARE JUST LOOKS.', WHITE))
            y += 24
            for k in keys[p0:p0 + per]:
                name, rar, good, bad = C.SKINS[k][:4]
                rows.append((24, y, name, C.SKIN_RARITY[rar][0]))
                rows.append((24, y + 9, f'~o{A.fmt(C.skin_price(k))}', (200, 180, 120)))
                rows.append((120, y, good, (150, 230, 170)))
                if bad:
                    rows.append((120, y + 9, 'CATCH: ' + bad, (236, 110, 120)))
                y += 21
            pages.append(rows)
        return pages

    def _rules(self):
        """Every House Rule, rarity-coloured, split across as many pages as needed."""
        pages, rows, y = [], [], 32
        for k, (name, _) in C.HOUSE_RULES.items():
            lines = U.wrap(C.HOUSE_RULE_INFO[k], 57)
            h = len(lines) * 9 + 2
            if y + h > 232:
                pages.append(rows)
                rows, y = [], 32
            rar = C.rule_rarity(k)
            rows.append((24, y, name, C.GOLD_HI if rar == 'common' else C.RARITY_COL[rar]))
            if rar != 'common':
                rows.append((24, y + 9, rar.upper(), C.RARITY_COL[rar]))
            for j, ln in enumerate(lines):
                rows.append((108, y + j * 9, ln, (220, 225, 225)))
            y += max(h, 20 if rar != 'common' else 0)
        if rows:
            pages.append(rows)
        return pages

    def update(self, dt, rdt):
        self.update_ui(rdt)
        syn = self.engine.synth
        n = len(self.pages)
        if self.b_prev.update(rdt, self.inp, self.parts, synth=syn):
            self.page = (self.page - 1) % n
        elif self.b_next.update(rdt, self.inp, self.parts, synth=syn):
            self.page = (self.page + 1) % n
        if self.b_back.update(rdt, self.inp, self.parts, synth=syn) or self.inp.pressed('confirm'):
            self.engine.pop()

    def draw(self, surf):
        dim(surf, 210)
        font = self.font
        U.panel(surf, (14, 8, 452, 256))
        font.draw(surf, self.TITLES[self.page], 240, 14, C.GOLD_HI, scale=2, align='center')
        font.draw(surf, f'{self.page + 1}/{len(self.pages)}', 456, 14, (150, 160, 170), align='right')
        if self.page == 0:
            for i, (k, v) in enumerate(HELP):
                font.draw(surf, k, 24, 34 + i * 10, C.GOLD_HI)
                font.draw(surf, v, 120, 34 + i * 10, WHITE)
            for i, line in enumerate(RULES):
                font.draw(surf, line, 24, 152 + i * 11, (200, 220, 210))
        else:
            for x, y, text, col in self.pages[self.page]:
                font.draw(surf, text, x, y, col)
        self.b_prev.draw(surf, font)
        self.b_next.draw(surf, font)
        self.b_back.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


# ================================================================= round
class RoundState(Screen):
    """One hand of Hold'em, fought. Also the `director` the World calls."""

    def __init__(self, game, run):
        super().__init__(game)
        self.run = run
        self.rng = run.rng
        self.boss_round = run.round == 3
        fl = C.floor_info(run.floor)
        self.floor_info = fl
        self.gimmick = fl['gimmick']
        self.skin = run.skin
        self.ante = run.ante_for(run.floor)
        self.stake = 0
        self.heat = min(C.HEAT_MAX, run.mult['heat'])
        self.raises = 0
        run.deck.between_rounds()
        self.hole = [run.deck.draw(), run.deck.draw()]
        self.shoe = P.Shoe(self.rng)
        self.house = [self.shoe.draw(), self.shoe.draw()]
        self.board = []
        self.street = 0
        self.meter = 0.0
        self.spent = set()
        self.slowroll = 0.0
        self.phase = 'preflop'
        self.house_revealed = False
        self.reveal_t = 0.0
        self.cold_deck = self.no_upcard()
        self.player_invuln = 0.0
        self.hits_taken = 0
        # armor: soaks hits first, reloads to full after a quiet spell
        self.armor = run.max_armor
        self.armor_quiet = 0.0      # seconds since the cat was last hit
        self.armor_step = 0.0
        self.chain = 0
        self.chain_t = 0.0
        self.chip_combo = 0
        self.chip_t = 0.0
        self.hole_redraws = 0       # hole-card redraws this round (fee climbs 1x, 2x, 3x ante)
        self.redraws = 0            # board redraws this round (cost climbs 1x, 2x, 3x ante)
        self.preflop = 'CHECK'      # CHECK / BET / SHOVE, for ALL IN
        self.best_chain = 0         # longest kill chain this round, for CHAIN REACTION
        self.quick_draw = False     # COWBOY: the next attack after a street hits x3
        self.ghost_t = 0.0          # GHOST: seconds left as a ghost
        self.ghost_kills = 0
        self._neon = {}             # NEON: hole card uid -> its wild stand-in
        self._orig = {}             # stand-in card -> the real card
        self.pending = []
        self.group_t = 1.0
        self.groups = {}
        self.group_id = 0
        self.spawned = 0
        self.elites_left = 0
        self.elite_t = 0.0
        self.surge_t = 0.0
        self.surge_left = 0
        self.surge_spawn_t = 0.0
        self.bj_total = 0
        self.reels = None
        self.reel_t = 12.0
        self.gim_t = 6.0
        self.show_values = self.gimmick == 'blackjack'
        self.end_t = 0.0
        self.slowroll_on = False
        self.fight_t = 0.0
        self._best_cache = (None, '')
        self.boss_killed = False
        self.result = None
        self.arena = Arena(game.engine.assets, fl['room'])
        self.world = World(self.engine, game.sprites, self.arena, self, self.rng)
        self.world.player.accessory = game.save['worn']
        self.world.player.set_skin(self.skin)
        self.hud = U.HUD(game, self)
        self.ui_pops = A.Pops()
        self.round_kills = 0
        self.deal_queue = []
        self.multi = 0              # kills inside one MULTI_KILL_WINDOW
        self.multi_t = 0.0
        self._combo_maxed = False
        self._multi_pop = None
        self.made_cat = self._made_cat()   # best made hand so far, for the HAND UP callout

    # ------------------------------------------------------------- flow
    def enter(self):
        self.engine.time_scale = 1.0
        if self.run.floor == 1 and self.run.round == 0 and not self.g.save['seen_help'] \
                and self.run.mode != 'tutorial':
            self.g.save['seen_help'] = True
            self.g.save.save()
            self.engine.push(PreflopState(self.g, self))
            self.engine.push(HelpState(self.g))
        else:
            self.engine.push(PreflopState(self.g, self))

    def has_rule(self, k):
        return self.run.has_rule(k)

    def no_upcard(self):
        """COLD DECK stake, or the NEON skin: the House shows no upcard."""
        return self.run.stake_count('cold_deck') > 0 or self.skin == 'neon' or STORY.rigged_upcard(self.run)

    def dodge_cooldown(self):
        return {'tuxedo': 0.6, 'bouncer': 1.0}.get(self.skin, C.DODGE_COOLDOWN)

    def played(self, c):
        """The card as it counts for your poker hand. With NEON your second
        hole card is a wild for hand building (it still fights as itself)."""
        if self.skin == 'neon' and c is not None and len(self.hole) > 1 and c is self.hole[1] and not c.wild:
            w = self._neon.get(c.uid)
            if w is None:
                w = P.Card(0, c.suit, wild=True)
                w.weapon_suit = c.weapon_suit
                self._neon[c.uid] = w
                self._orig[w] = c
            return w
        return c

    def original(self, c):
        """Undo played() / showdown_house(): the real card behind a stand-in."""
        return self._orig.get(c, c)

    def showdown_house(self):
        """The House's hole cards as they count at Showdown. BAD LUCK knocks
        each one a rank lower (a 2 stays a 2)."""
        if self.skin != 'bad_luck':
            return list(self.house)
        out = []
        for c in self.house:
            if c.wild or c.rank <= 2:
                out.append(c)
                continue
            low = P.Card(c.rank - 1, c.suit)
            self._orig[low] = c
            out.append(low)
        return out

    def begin_fight(self, choice):
        name, mult, heat = choice
        self.preflop = name
        cost = self.ante * mult
        run = self.run
        if run.chips < cost:
            cost = max(0, int(run.chips))
        run.chips -= cost
        self.stake = cost
        self.heat = min(C.HEAT_MAX, self.heat + heat)
        self.phase = 'fight'
        hm = 1 + 0.25 * self.heat
        r = min(2, run.round)
        cm = C.enemy_count_mult(run.floor)
        self.fodder_total = int(C.ROUND_FODDER[r] * hm * cm)
        self.max_alive = min(C.SCREEN_CAP, int(C.ROUND_MAX_ON_SCREEN[r] * hm * min(1.6, cm)))
        self.elites_left = C.ROUND_ELITES[r] + (1 if self.heat >= 3 else 0) + (run.floor - 1) // 3
        self.elite_t = self.rng.uniform(15, 25)
        if self.skin == 'pit_boss':
            # 30% more elites, arriving 30% sooner (at least one a round)
            self.elites_left = max(1, math.ceil(self.elites_left * 1.3))
            self.elite_t /= 1.3
        if self.boss_round:
            self.max_alive = 14
            self.elites_left = 0
            hp = C.boss_hp(run.floor) * run.mult['hp'] * STORY.boss_hp_mult(run)
            self.world.spawn_boss(run.floor, hp, run.house_order(), run.boss_suit())
            if STORY.is_story(run):
                STORY.on_boss_fight(self)
            b = self.world.boss
            self.stamps.add(b.name, E.W / 2, 110, C.SUIT_COL[b.suit] if b.is_house else C.GOLD_HI, scale=2, hold=1.4,
                            sub=f'WEAK TO ~{b.weak.lower()}  -  ARMORED UNTIL OPEN')
            self.sound('boss', 0.9)
        self.world.drop_props(self.rng.randint(8, 12), self._prop_kinds())
        self.engine.add_shake(2)
        self.sound('bet', 0.8)

    def _prop_kinds(self):
        g = self.gimmick
        if g == 'reels':
            return ['chip_stack', 'chip_stack', 'chip_stack_b', 'die']
        if g == 'dice':
            return ['die', 'die', 'chip_stack']
        if g == 'blackjack':
            return ['deck_box', 'deck_box', 'chip_stack']
        if g == 'vault':
            return ['chip_stack_g', 'chip_stack_g', 'chip_stack_b']
        return ['chip_stack', 'chip_stack_g', 'deck_box']

    def on_focus_lost(self):
        """Alt-tab mid-fight pauses the game instead of letting the swarm win."""
        if self.phase in ('fight', 'surge') and self.engine.state is self:
            self.engine.push(PauseState(self.g, self))

    # ------------------------------------------------------ director API
    def enemies_may_attack(self):
        return self.phase in ('fight', 'surge')

    def enemy_speed_mult(self):
        return (1 + 0.05 * self.heat) * (1.1 ** self.run.stake_count('quick_hands'))

    def enemy_hp_mult(self):
        m = C.enemy_hp_mult(self.run.floor) * self.run.mult['hp']
        if self.gimmick == 'vault':
            m *= 1.25
        m *= {'pit_boss': 1.1, 'golden_lucky': 1.25}.get(self.skin, 1.0)
        return m

    def enemy_attack_mult(self):
        """How fast enemies attack: endless chips multipliers past X3 raise it."""
        return self.run.mult.get('atk', 1.0)

    def tell_cut(self):
        return 0.05 * self.run.stake_count('tight_tells')

    def weapon_mods(self, slot):
        c = self.hole[slot]
        if c is None:
            return {'suit': 0, 'rank': False}
        n = sum(1 for b in self.board if not b.wild and b.suit == c.weapon_suit)
        rank = (not c.wild) and any((not b.wild) and b.rank == c.rank for b in self.board)
        return {'suit': n, 'rank': rank}

    def slowroll_max(self):
        return C.SLOWROLL_CHARGE / (1.2 if self.has_rule('loaded_dice') else 1.0)

    def on_card_used(self, slot):
        pass

    def on_combo(self, n):
        self.hud.combo_pop.kick(14 + n * 3)
        if n == C.COMBO_MAX:
            self.sound('combo', 0.6)
            if not self._combo_maxed:
                # first time hitting the cap since it last dropped: celebrate
                self._combo_maxed = True
                w = self.world
                sx, sy = w.player.scene()
                self.sound('shine', 0.6)
                w.pops.add(sx, sy - 36, 'MAX COMBO!', (255, 160, 60), scale=1.4, life=0.9, vy=-30)
                w.fx.add(A.RingFX(sx, sy - 6, 6, 36, 0.3, (255, 160, 60), 3))
                w.particles.stars(sx, sy - 16, (255, 160, 60), 10, speed=(40, 120))
        elif n <= 2:
            self._combo_maxed = False

    def on_player_hit(self):
        """Returns 'armor' if a plate soaked the hit, else 'heart'."""
        run = self.run
        self.armor_quiet = 0.0
        self.hits_taken += 1
        if self.armor > 0:
            self.armor -= 1
            self.hud.armor_shake = 0.4
            if self.armor == 0:
                self.sound('freeze', 0.7)
            return 'armor'
        if run.mode == 'tutorial':
            return 'heart'                      # the tutorial never costs a heart
        run.pips -= 2 if self.skin == 'bad_luck' else 1
        self.chain = 0
        self.hud.pips_shake = 0.4
        if run.pips <= 0:
            run.pips = 0
            if run.lives > 0:
                run.lives -= 1
                run.pips = 2
                self.player_invuln = 2.0
                self.stamps.add('EXTRA LIFE!', E.W / 2, 100, (255, 200, 90), scale=3, hold=0.8)
                self.sound('life', 1.0)
                self.engine.flash.trigger((255, 220, 120), 160, 0.3)
            elif self.has_rule('insurance') and not run.insurance_used:
                run.insurance_used = True
                run.pips = 1
                self.player_invuln = 2.0
                self.stamps.add('INSURANCE PAID OUT', E.W / 2, 100, C.GOLD_HI, scale=2, hold=0.8)
                self.sound('cash', 1.0)
            elif self.skin == 'ghost' and not run.ghost_used:
                self.become_ghost()
            else:
                self.bust()
        return 'heart'

    def become_ghost(self):
        """GHOST skin, once a run: instead of busting, float on for a few
        seconds. Untouchable, still fighting; enough kills bring you back."""
        self.run.ghost_used = True
        self.ghost_t = C.GHOST_TIME
        self.ghost_kills = 0
        self.player_invuln = C.GHOST_TIME
        self.stamps.add('GHOST MODE!', E.W / 2, 100, (170, 230, 255), scale=3, hold=0.9,
                        sub=f'{C.GHOST_KILLS} KILLS IN {C.GHOST_TIME:.0f}S TO COME BACK')
        self.sound('freeze', 1.0)
        self.engine.flash.trigger((170, 230, 255), 150, 0.35)

    def _ghost_update(self, dt):
        if self.ghost_t <= 0:
            return
        self.ghost_t -= dt
        if self.ghost_t <= 0:
            self.ghost_t = 0.0
            self.player_invuln = 0.0
            self.bust()

    def _revive(self):
        self.ghost_t = 0.0
        self.run.pips = 1
        self.player_invuln = 1.5
        self.stamps.add('BACK FROM THE DEAD!', E.W / 2, 100, (170, 230, 255), scale=3, hold=0.9, sub='1 HEART')
        self.sound('life', 1.0)
        self.engine.flash.trigger(WHITE, 160, 0.3)
        self.world.particles.confetti(*self.world.player.scene(), 30)

    def _armor_update(self, dt):
        """After ARMOR_REGEN_DELAY quiet seconds the plates click back in, one
        at a time with a rising tick, then flash full."""
        mx = self.run.max_armor
        self.armor_quiet += dt
        if self.armor >= mx or self.armor_quiet < C.ARMOR_REGEN_DELAY:
            self.armor_step = 0.0
            return
        self.armor_step -= dt
        if self.armor_step > 0:
            return
        self.armor_step = C.ARMOR_RELOAD_STEP
        self.armor += 1
        self.hud.armor_pop.kick(10)
        self.sound(f'tick{min(23, 8 + self.armor * 3)}', 0.6)
        if self.armor >= mx:
            self.hud.armor_full = 0.6
            self.sound('upgrade', 0.5)
            w = self.world
            sx, sy = w.player.scene()
            w.pops.add(sx, sy - 30, 'ARMOR UP!', (120, 200, 255), scale=1.2)
            w.particles.sparks(sx, sy - 12, (120, 200, 255), 10)

    def bust(self):
        if self.phase == 'bust':
            return
        self.phase = 'bust'
        self.world.player.alive = False
        self.engine.time_scale = 0.4
        self.sound('bust', 1.0)
        self.stamps.add('BUST', E.W / 2, 110, (240, 60, 80), scale=5, hold=1.5)
        if STORY.finale(self.run) and self.boss_round:
            # story finale: busting here is The House Always Wins, then a retry
            self.tw.after(1.6, lambda: STORY.ending(self.g, self.run, 'house_always_wins',
                                                    after=lambda: self.engine.reset(BustState(self.g, self.run))))
            return
        self.tw.after(1.6, lambda: self.engine.reset(BustState(self.g, self.run)))

    def on_enemy_gone(self, e):
        pass

    def on_kill(self, e):
        run = self.run
        run.kills[e.suit] += 1
        run.last_kill = e.suit
        run.stats['kills'] += 1
        self.round_kills += 1
        pts = 5 if e.elite else 1
        p = self.world.player
        fill = pts * (1 + 0.1 * max(0, p.combo - 1)) * (1.2 if self.skin == 'croupier' else 1.0)
        if self.phase in ('fight',) and self.street < 3:
            self.meter += fill
            if self.meter >= C.STREETS[self.street][1]:
                self.meter -= C.STREETS[self.street][1]
                self.deal_queue.append(e.elite)
        if True:
            gain = pts * (1.2 if self.has_rule('loaded_dice') else 1) * (1.25 if self.skin == 'wizard' else 1)
            self.slowroll = min(self.slowroll_max(), self.slowroll + gain)
        if self.ghost_t > 0:
            self.ghost_kills += 1
            sx, sy = p.scene()
            self.world.pops.add(sx, sy - 34, f'{self.ghost_kills}/{C.GHOST_KILLS}', (170, 230, 255), scale=1.2)
            if self.ghost_kills >= C.GHOST_KILLS:
                self._revive()
        if e.elite and self.skin == 'pirate' and self.stake > 0 and self.phase in ('fight', 'surge'):
            add = max(1, int(round(self.stake * 0.1)))
            self.stake += add
            self.stamps.add(f'PLUNDER! +{add} POT', E.W / 2, 128, C.GOLD_HI, scale=2, hold=0.5)
            self.sound('coins', 0.8)
        # kill chain
        self.chain += 1
        self.best_chain = max(self.best_chain, self.chain)
        self.chain_t = 1.5
        self.hud.chain_pop.kick(10)
        if self.chain % 10 == 0:
            base = self.chain // 10 * 5
            amt = base * run.rate()
            run.chips += amt
            self.stamps.add(f'{self.chain} CHAIN!', E.W / 2, 92, (255, 220, 120), scale=2, hold=0.45,
                            sub=f'+{amt:.0f} CHIPS')
            self.sound('chain', 0.8)
            self.engine.add_shake(2)
        self._dopamine_kill(e)
        # blackjack parlour
        if self.gimmick == 'blackjack' and not e.elite:
            self.bj_total += e.value
            if self.bj_total == 21:
                amt = 50 * run.rate()
                run.chips += amt
                self.bj_total = 0
                self.stamps.add('BLACKJACK!', E.W / 2, 92, C.GOLD_HI, scale=3, hold=0.6, sub=f'+{amt:.0f} CHIPS')
                self.sound('win', 0.8)
                self.world.particles.confetti(*self.world.player.scene(), 30)
                if self.street < 3 and self.phase == 'fight':
                    self.meter = 0.0
                    self.deal_queue.append(False)
            elif self.bj_total > 21:
                self.stamps.add(f'BUST AT {self.bj_total}', E.W / 2, 92, (240, 90, 100), scale=1, hold=0.4)
                self.bj_total = 0
        # bonus reel groups
        if e.group is not None and e.group in self.groups:
            grp = self.groups[e.group]
            grp['left'] -= 1
            if grp['left'] <= 0:
                del self.groups[e.group]
                amt = 10 * run.rate()
                run.chips += amt
                self.stamps.add('BONUS CLEARED', E.W / 2, 92, C.GOLD_HI, scale=2, hold=0.5, sub=f'+{amt:.0f} CHIPS')
                self.sound('cash', 0.7)

    def on_chip(self, value, sx, sy, rake=False):
        run = self.run
        amt = value * run.rate() * (1.2 if self.skin == 'bellhop' and not rake else 1.0)
        run.chips += amt
        run.stats['peak_chips'] = max(run.stats['peak_chips'], run.chips)
        txt = f'+{amt:.1f}'.rstrip('0').rstrip('.') if amt < 10 else f'+{amt:.0f}'
        self.world.pops.add(sx, sy - 24, txt, C.GOLD_HI, scale=1.0 if amt < 5 else 1.4, life=0.6, vy=-34)
        self.chip_combo = min(23, self.chip_combo + 1)
        self.chip_t = 0.5
        self.sound(f'tick{self.chip_combo}', 0.3)
        self.hud.chip_flash = 0.1
        if self.chip_combo % 4 == 0:
            self.world.particles.stars(sx, sy - 14, C.GOLD_HI, 2, speed=(20, 50))
        if self.chip_combo == 23:
            # the tick ladder topped out: a jackpot ring
            self.chip_combo = 16
            self.sound('coins', 0.6)
            self.world.pops.add(sx, sy - 36, 'CHA-CHING!', C.GOLD_HI, scale=1.3, life=0.7, vy=-30)
            self.world.particles.stars(sx, sy - 14, C.GOLD_HI, 8, speed=(40, 110))

    # ------------------------------------------------------ dopamine
    def _dopamine_kill(self, e):
        """Multi-kill callouts and chain milestones, on top of the chain chips."""
        w = self.world
        sx, sy = w.player.scene()
        self.multi = self.multi + 1 if self.multi_t > 0 else 1
        self.multi_t = C.MULTI_KILL_WINDOW
        word = C.MULTI_KILL_TIERS.get(self.multi)
        if word:
            tier = sorted(C.MULTI_KILL_TIERS).index(self.multi)
            cols = [(255, 255, 255), (150, 220, 255), (95, 211, 141), (255, 220, 120), (255, 140, 60),
                    (255, 100, 200), (255, 236, 140)]
            col = cols[min(tier, len(cols) - 1)]
            # each tier replaces the last, so the callout escalates in place
            if self._multi_pop is not None:
                w.pops.remove(self._multi_pop)
            self._multi_pop = w.pops.add(sx, sy - 40, word, col, scale=1.2 + tier * 0.15,
                                         life=0.8 + tier * 0.05, vy=-36)
            self.sound(f'multi{min(6, tier + 2)}', 0.55 + tier * 0.06)
            w.particles.stars(sx, sy - 20, col, 3 + tier * 2, speed=(40, 100 + tier * 15))
            if tier >= 3:
                w.fx.add(A.RingFX(sx, sy - 6, 6, 30 + tier * 8, 0.3, col, 3))
                self.engine.add_shake(1 + tier)
            if tier >= 4:
                self.engine.hitstop(2)
                self.engine.flash.trigger(col, 50 + tier * 10, 0.15)
        word = C.CHAIN_MILESTONES.get(self.chain)
        if word:
            self.stamps.add(word, E.W / 2, 118, (255, 140, 60), scale=3, hold=0.7, sub=f'{self.chain} KILLS, NO HITS')
            self.sound('fanfare', 0.9)
            self.engine.flash.trigger((255, 180, 80), 90, 0.2)
            self.engine.add_shake(4)
            w.fx.add(A.RingFX(sx, sy - 6, 8, 80, 0.45, (255, 180, 80), 4))
            w.particles.confetti(sx, sy - 20, 30)

    def on_close_call(self):
        self.slowroll = min(self.slowroll_max(), self.slowroll + C.CLOSE_CALL_CHARGE)
        self.hud.chain_pop.kick(8)

    def _made_cat(self):
        cards = [c for c in self.hole + self.board if c]
        return P.best_hand(cards)[0][0] if cards else P.HIGH

    def _hand_check(self):
        """When the board makes your hand better, say so: its name, its chord
        and a burst. Getting worse (a redraw) just lowers the bar quietly."""
        cat = self._made_cat()
        old = self.made_cat
        self.made_cat = cat
        if cat <= old or self.phase not in ('fight', 'surge', 'ending'):
            return
        w = self.world
        sx, sy = w.player.scene()
        col = HAND_COLS[cat]
        self.tw.after(0.25, lambda: self.sound(f'chord{cat}', 0.8))
        w.pops.add(sx, sy - 64, P.HAND_NAMES[cat] + '!', col, scale=1.4 + min(cat, 6) * 0.1, life=1.2, vy=-24)
        w.particles.stars(sx, sy - 24, col, 6 + cat * 2, speed=(40, 110))
        w.fx.add(A.RingFX(sx, sy - 6, 6, 30 + cat * 6, 0.35, col, 3))
        self.hud.chain_pop.kick(12)
        if cat >= P.STRAIGHT:
            self.tw.after(0.25, lambda: self.sound('shine', 0.8))
            self.engine.flash.trigger(col, 70 + cat * 8, 0.2)
            w.particles.confetti(sx, sy - 20, 20 + cat * 4)
            self.engine.add_shake(2 + cat // 3)

    def on_boss_damage(self, amount, boss):
        if self.street < 3:
            self.meter += amount / boss.max_hp / 0.02 * (1.2 if self.skin == 'croupier' else 1.0)
            if self.meter >= C.STREETS[self.street][1]:
                self.meter -= C.STREETS[self.street][1]
                self.deal_queue.append(False)

    def on_boss_open(self):
        self.stamps.add('OPEN!', E.W / 2, 92, C.GOLD_HI, scale=2, hold=0.4, sub='FULL DAMAGE FOR 3S')

    def on_boss_phase(self, name, suit):
        col = C.SUIT_COL[suit] if suit else (240, 60, 80)
        weak = self.world.boss.weak if self.world.boss else 'S'
        self.stamps.add(name, E.W / 2, 110, col, scale=3, hold=1.2, sub=f'WEAK TO ~{weak.lower()}')
        self.sound('boss', 1.0)
        self.engine.flash.trigger(col, 120, 0.3)

    def on_boss_killed(self, boss):
        run = self.run
        self.boss_killed = True
        self.stamps.add('BOSS DOWN!', E.W / 2, 100, C.GOLD_HI, scale=4, hold=1.2)
        self.sound('win', 1.0)
        self.engine.flash.trigger(WHITE, 200, 0.4)
        # remaining streets land at once
        while self.street < 3:
            self._deal_cards(False, quiet=True)
        self.tw.after(1.6, self.start_showdown)
        self.phase = 'ending'

    def boss_spawn(self, suit):
        for k in range(2):
            kinds = [self.rng.choice(C.FODDER_BY_SUIT[suit]) for _ in range(3)]
            self.schedule_group(kinds)

    def stamp_small(self, text, col):
        self.stamps.add(text, E.W / 2, 92, col, scale=2, hold=0.4)

    def reveal_house(self, t):
        self.reveal_t = max(self.reveal_t, t)
        self.stamps.add('PEEK AT THE HOUSE', E.W / 2, 92, (255, 220, 120), scale=1, hold=0.5)

    # ------------------------------------------------------------ cards
    def available_cards(self):
        return [self.played(c) for c in self.hole + self.board if c and c not in self.spent]

    def best_hand_name(self):
        cards = self.available_cards()
        key = tuple(c.uid for c in cards)
        if self._best_cache[0] != key:
            sc, _ = P.best_hand(cards)
            self._best_cache = (key, P.HAND_NAMES[sc[0]])
        return self._best_cache[1]

    def meter_frac(self):
        if self.street >= 3:
            return 1.0
        return self.meter / C.STREETS[self.street][1]

    def meter_left(self):
        if self.street >= 3:
            return 0
        return C.STREETS[self.street][1] - self.meter

    def next_street_name(self):
        if self.street >= 3 or self.phase not in ('fight', 'ending'):
            return None
        return C.STREETS[self.street][0]

    def hole_redraw_cost(self):
        if STORY.free_redraw(self.run):      # story finale: Deuce rolls you a free redraw
            return 0
        n = self.hole_redraws
        if self.skin == 'magician':          # the first one each round is free
            if n == 0:
                return 0
            n -= 1
        if self.has_rule('redraw_rebate'):
            return self.ante
        return self.ante * (n + 1)

    def can_burn(self):
        return self.phase == 'fight' and self.run.chips >= self.hole_redraw_cost()

    def _deal_cards(self, elite, quiet=False):
        name, pts, n = C.STREETS[self.street]
        before = len(self.board)
        cards = [self.shoe.draw() for _ in range(n)]
        options = None
        if elite and not quiet:
            options = [cards[-1], self.shoe.draw()]
            if self.skin == 'pit_boss':
                options.append(self.shoe.draw())
            cards = cards[:-1]
        self.board += cards
        self.street += 1
        if not quiet and self.skin == 'cowboy':
            self.quick_draw = True
        if self.street >= 2 and self.skin == 'sphynx' and not self.house_revealed:
            self.house_revealed = True
            self.stamps.add('THE HOUSE FLIPS ITS CARD', E.W / 2, 128, (240, 160, 170), scale=1, hold=0.8)
        self.hud.deal_board(before, len(self.board))
        self.sound('deal', 0.8)
        self._announce_upgrades(cards)
        return name, options

    def _announce_upgrades(self, cards):
        self._hand_check()
        for slot in range(2):
            h = self.hole[slot]
            if not h:
                continue
            for c in cards:
                if c.wild:
                    continue
                w = C.WEAPON_NAME[h.weapon_suit]
                if c.suit == h.weapon_suit:
                    up = {'S': 'WIDER ARC', 'H': '+1 BOLT', 'D': 'BIGGER RING', 'C': 'LONGER DASH'}[h.weapon_suit]
                    self.stamps.add(f'{w}: {up}', E.W / 2, 140 + slot * 12, C.SUIT_COL[h.weapon_suit], scale=1, hold=0.9)
                    self.sound('upgrade', 0.6)
                if not h.wild and c.rank == h.rank:
                    up = {'S': '360 SPIN!', 'H': 'SPLITTING BOLTS!', 'D': 'BURNING RING!', 'C': 'AFTERIMAGE!'}[h.weapon_suit]
                    self.stamps.add(f'{w}: {up}', E.W / 2, 160 + slot * 12, C.GOLD_HI, scale=2, hold=1.0)
                    self.sound('upgrade', 0.9)

    def deal_street(self, elite):
        if self.street >= 3 or self.phase != 'fight':
            return
        name, options = self._deal_cards(elite)
        self.stamps.add(name, E.W / 2, 74, WHITE, scale=4, hold=0.5)
        self.engine.add_shake(3)
        if self.street >= 2:
            self.world.drop_props(self.rng.randint(1, 2), self._prop_kinds())
        if self.street == 3 and self.has_rule('card_counter'):
            self.reveal_t = 2.0
        self.engine.push(BetWindowState(self.g, self, name, options))

    def after_window(self):
        if self.street >= 3 and self.phase == 'fight' and not self.boss_round:
            self.phase = 'surge'
            self.surge_t = C.SURGE_TIME + 5 * self.run.stake_count('late_arrivals')
            self.surge_left = C.SURGE_FODDER
            self.stamps.add('FINAL SURGE', E.W / 2, 100, (255, 140, 60), scale=3, hold=0.8,
                            sub=f'SURVIVE {self.surge_t:.0f} SECONDS')
            self.sound('warn', 1.0)

    def burn(self):
        """Redraw both hole cards from your deck. Any number of times, but
        the fee climbs 1x, 2x, 3x... ante per round and goes to the House."""
        cost = self.hole_redraw_cost()
        self.run.chips -= cost
        self.hole_redraws += 1
        old = list(self.hole)
        new = [self.run.deck.draw() for _ in old]   # draw first so the old pair can't come straight back
        self.run.deck.discard_cards([c for c in old if c])
        for slot, (o, n) in enumerate(zip(old, new)):
            if n.wild and o:
                n.weapon_suit = o.weapon_suit
            self.hole[slot] = n
            self.spent.discard(o)
            self.hud.deal_hole(slot)
        self.engine.add_shake(2)
        self.stamps.add(f'REDRAW -> {P.card_text(new[0])} {P.card_text(new[1])}', E.W / 2, 92, (255, 160, 80),
                        scale=2, hold=0.5, sub=f'-{cost} CHIPS')
        self.sound('burn', 0.8)
        self._best_cache = (None, '')
        self._hand_check()

    # ------------------------------------------------- river board redraw
    def has_nothing(self):
        """True when the best hand you can make right now is just HIGH CARD."""
        sc, _ = P.best_hand(self.available_cards())
        return sc[0] == 0

    def redraw_cost(self):
        if self.has_rule('redraw_rebate'):
            return self.ante
        return self.ante * (self.redraws + 1)

    def can_redraw(self):
        return (self.street >= 3 and self.phase == 'fight' and self.has_nothing()
                and self.run.chips >= self.redraw_cost() and len(self.shoe.cards) >= len(self.board))

    def redraw_board(self):
        """Burn every board card and deal the same number fresh. The fee goes
        to the House, not the pot, and doubles, triples... each time."""
        cost = self.redraw_cost()
        self.run.chips -= cost
        self.redraws += 1
        old = list(self.board)
        self.spent -= set(old)
        self.board = [self.shoe.draw() for _ in old]
        self.hud.board_anims = []
        self.hud.deal_board(0, len(self.board))
        self._best_cache = (None, '')
        self.sound('burn', 0.9)
        self.engine.add_shake(3)
        self.engine.flash.trigger((170, 90, 255), 110, 0.2)
        self.stamps.add('BOARD BURNED', E.W / 2, 74, (200, 140, 255), scale=3, hold=0.4, sub=f'-{cost} CHIPS')
        self._announce_upgrades(self.board)
        if self.has_nothing():
            self.stamps.add('STILL NOTHING', E.W / 2, 110, (240, 90, 100), scale=2, hold=0.6)
            self.sound('thud', 0.6)
        else:
            self.stamps.add(self.best_hand_name() + '!', E.W / 2, 110, C.GOLD_HI, scale=3, hold=0.9)
            self.sound('win', 0.8)
            self.world.particles.confetti(*self.world.player.scene(), 30)

    # ------------------------------------------------------- bluffing
    def house_fold_chance(self):
        """How likely the House is to fold to a raise right now. It only folds
        hands its own hole cards don't help, or a lone pair, and never in a
        boss round (the boss has to die)."""
        if self.boss_round or self.street < 1 or self.phase != 'fight':
            return 0.0
        hc = P.best_hand(self.house + self.board)[0][0]
        bc = P.best_hand(self.board)[0][0]
        i = min(self.street, 3) - 1
        if hc <= bc:
            p = C.HOUSE_FOLD_NOTHING[i]
        elif hc == P.PAIR:
            p = C.HOUSE_FOLD_PAIR[i]
        else:
            return 0.0
        p *= 1 + C.HOUSE_FOLD_PER_RAISE * max(0, self.raises - 1)
        p *= max(0.5, 1 - C.HOUSE_FOLD_FLOOR * (self.run.floor - 1))
        if self.has_rule('poker_face'):
            p *= 2
        return min(0.85, p)

    def try_house_fold(self):
        """After you raise: does the House fold? (False: it calls.)"""
        if self.rng.random() < self.house_fold_chance():
            return True
        if not self.boss_round:
            self.stamps.add('THE HOUSE CALLS', E.W / 2, 128, (240, 120, 130), scale=1, hold=0.6)
        return False

    def house_folds(self):
        """The bluff (or value raise) worked: win the pot with no showdown."""
        run = self.run
        run.stats['bluffs'] = run.stats.get('bluffs', 0) + 1
        self.result = 'house_fold'
        self.phase = 'done'
        self.world.sweep_all()
        self.engine.flash.trigger(C.GOLD_HI, 150, 0.3)
        self.engine.add_shake(5)
        self.sound('win', 0.9)
        self.engine.push(ShowdownState(self.g, self, house_fold=True))

    # ------------------------------------------------------- the payout
    def score_breakdown(self, cat, used, boss_mult=1, bluff=False):
        """What a win pays: CHIPS x MULT. Returns (chips, plus, times): lists
        of (label, value). CHIPS = sum(chips). MULT = sum(plus), then times
        each factor in times, in order. With no rules or enhancements this
        pays exactly stake x (hand payout - 1) x streak x table rate."""
        run = self.run
        has = self.has_rule
        chips = [('STAKE', self.stake)]
        plus = []
        times = []
        if bluff:
            plus.append(('HOUSE FOLDED', 1))
        else:
            tier = P.payout_mult(cat)
            if self.skin == 'high_roller':
                tier = C.HIGH_ROLLER_TIER.get(tier, tier)
            plus.append((P.SHORT_NAMES[cat] + (' (BOSS)' if boss_mult > 1 else ''), tier * boss_mult - 1))
        hole = [c for c in self.hole if c]
        plain = [c for c in hole if not c.wild]
        used_ids = {id(c) for c in used}
        faces = [c for c in used if not c.wild and 11 <= c.rank <= 13]
        if has('pocket_pair') and len(plain) == 2 and plain[0].rank == plain[1].rank:
            plus.append(('POCKET PAIR', 3))
        if has('suited_up') and len(plain) == 2 and plain[0].suit == plain[1].suit:
            plus.append(('SUITED UP', 2))
        if has('face_value') and faces:
            chips.append((f'FACE VALUE X{len(faces)}', 15 * len(faces)))
        if has('bounty_hunter') and self.round_kills:
            chips.append((f'BOUNTY: {self.round_kills} KILLS', 2 * self.round_kills))
        if has('flush_fund') and not bluff and cat in (P.STRAIGHT, P.FLUSH, P.STRAIGHT_FLUSH, P.ROYAL_FLUSH):
            plus.append(('FLUSH FUND', 4))
        if has('high_stakes') and self.raises:
            plus.append((f'HIGH STAKES: {self.raises} RAISES', self.raises))
        if has('chain_reaction') and self.best_chain >= 10:
            plus.append((f'CHAIN REACTION: {self.best_chain}', self.best_chain // 10))
        # enhanced cards (only your own deck's cards carry them)
        for c in hole:
            if c.enh == 'steel':
                plus.append((f'STEEL {P.card_text(c)}', 1))
        for c in hole:
            if id(c) not in used_ids:
                continue
            if c.enh == 'gold':
                chips.append((f'GOLD {P.card_text(c)}', C.GOLD_CHIPS * (3 if has('gold_rush') else 1)))
            elif c.enh == 'lucky' and self.rng.random() < 1 / 3:
                plus.append((f'LUCKY {P.card_text(c)}!', 5))
        for c in hole:
            if id(c) in used_ids and c.enh == 'glass':
                times.append((f'GLASS {P.card_text(c)}', 2))
        if has('royal_court') and faces:
            times.append((f'ROYAL COURT X{len(faces)}', round(1.5 ** len(faces), 2)))
        if has('all_in') and self.preflop == 'SHOVE':
            times.append(('ALL IN', 3))
        if run.streak != 1:
            times.append(('STREAK', run.streak))
        rate = run.chips_mult()
        if rate != 1:
            times.append(('TABLE', rate))
        return chips, plus, times

    def raise_bet(self):
        if self.raises >= C.MAX_RAISES or self.run.chips < self.ante:
            return False
        self.run.chips -= self.ante
        self.stake += self.ante
        self.raises += 1
        self.heat = min(C.HEAT_MAX, self.heat + 1)
        self.stamps.add('RAISE!', E.W / 2, 92, (255, 140, 60), scale=3, hold=0.4, sub='+1 HEAT')
        self.sound('bet', 0.9)
        self.engine.add_shake(3)
        return True

    def fold(self):
        """Give up the hand: half the stake back (none with SPHYNX). The
        streak drop is played out on the Showdown screen."""
        run = self.run
        back = 0 if self.skin == 'sphynx' else self.stake // 2
        run.chips += back
        run.stats['folds'] += 1
        self.result = 'fold'
        self.phase = 'done'
        self.world.sweep_all()
        self.engine.flash.trigger(WHITE, 150, 0.3)
        self.engine.push(ShowdownState(self.g, self, fold_back=back))

    def start_showdown(self):
        if self.phase in ('showdown', 'done', 'bust'):
            return
        while self.engine.state is not self and self.engine.stack:
            self.engine.pop()
        self.phase = 'showdown'
        self.world.sweep_all()
        self.engine.time_scale = 1.0
        self.engine.push(ShowdownState(self.g, self))

    def finish(self):
        """After the Showdown: the Cage after a boss, otherwise a quick stop
        at the Cage's shop before the next round."""
        run = self.run
        run.deck.discard_cards([c for c in self.hole if c])
        run.stats['rounds'] += 1
        if self.ghost_t > 0 or run.pips <= 0:
            # a GHOST that outlasted the hand walks into the next one on 1 heart
            self.ghost_t = 0.0
            run.pips = max(1, run.pips)
        g = self.g
        if self.boss_round and STORY.is_story(run):
            run.round = 0
            STORY.after_boss(g, run)
        elif C.DEMO and run.mode == 'endless' and run.stats['rounds'] >= C.DEMO_ROUNDS:
            self.engine.reset(DemoEndState(g, run))      # the demo stops here
        elif self.boss_round:
            run.round = 0
            self.engine.reset(CageState(g, run))
        else:
            run.round += 1
            self.engine.reset(CageState(g, run, between=True))

    # ----------------------------------------------------------- spawning
    def side_dirs(self):
        if self.heat >= 4:
            return 4
        if self.heat >= 2:
            return 2
        return 1

    SIDES = [((-1, -1), 13.0), ((1, 1), 12.0), ((-1, 1), 13.5), ((1, -1), 13.5)]

    def schedule_group(self, kinds, side=None, bonus=False):
        w = self.world
        p = w.player
        sides = [side] if side is not None else self.rng.sample(range(4), self.side_dirs())
        gid = None
        if bonus:
            self.group_id += 1
            gid = self.group_id
            self.groups[gid] = {'left': len(kinds)}
        per = max(1, math.ceil(len(kinds) / len(sides)))
        for i, s in enumerate(sides):
            part = kinds[i * per:(i + 1) * per]
            if not part:
                continue
            (dx, dy), d = self.SIDES[s]
            n = 1 / math.sqrt(2)
            spot = None
            for dd in (d, d - 2, d - 4, d + 3, 7):
                spot = w.arena.find_open(p.body.x + dx * n * dd, p.body.y + dy * n * dd, 4)
                if spot and E.dist(spot, (p.body.x, p.body.y)) > 6:
                    break
                spot = None
            if not spot:
                continue
            sx, sy = w.cam.to_view(*w.arena.proj(spot[0], spot[1], 0))
            self.hud.warn(sx, sy)
            self.pending.append([0.8, spot, part, gid])

    def _random_kinds(self, n):
        main = self.floor_info['suit']
        suit = main if (main and self.rng.random() < 0.5) else self.rng.choice('SHDC')
        kind = self.rng.choice(C.FODDER_BY_SUIT[suit])
        if kind == 'sprout':
            return ['sprout'] * 4
        return [kind] * n if self.rng.random() < 0.6 else \
            [self.rng.choice(C.FODDER_BY_SUIT[suit]) for _ in range(n)]

    def _spawn_update(self, dt):
        w = self.world
        for pg in list(self.pending):
            pg[0] -= dt
            if pg[0] <= 0:
                self.pending.remove(pg)
                x, y = pg[1]
                for k in pg[2]:
                    a = self.rng.uniform(0, math.pi * 2)
                    r = self.rng.uniform(0, 1.6)
                    e = w.spawn_enemy(k, x + math.cos(a) * r, y + math.sin(a) * r, entry=0.5, group=pg[3])
                    if e:
                        self.spawned += 1
                    elif pg[3] in self.groups:
                        self.groups[pg[3]]['left'] -= 1
        alive = len(w.enemies)
        if self.phase == 'fight':
            self.group_t -= dt
            if self.group_t <= 0:
                if self.boss_round:
                    self.group_t = self.rng.uniform(5, 7)
                else:
                    self.group_t = self.rng.uniform(2.4, 3.6) / (1 + 0.12 * self.heat)
                if alive < self.max_alive:
                    self.schedule_group(self._random_kinds(self.rng.randint(3, 6)))
            if self.elites_left > 0:
                self.elite_t -= dt
                if self.elite_t <= 0:
                    self.elites_left -= 1
                    self.elite_t = self.rng.uniform(18, 26) / (1.3 if self.skin == 'pit_boss' else 1.0)
                    main = self.floor_info['suit'] or self.rng.choice('SHDC')
                    suit = main if self.rng.random() < 0.5 else self.rng.choice('SHDC')
                    self.schedule_group([C.ELITE_BY_SUIT[suit]])
                    self.stamps.add('ELITE INCOMING', E.W / 2, 92, C.SUIT_COL[suit], scale=1, hold=0.5)
        elif self.phase == 'surge':
            self.surge_spawn_t -= dt
            if self.surge_left > 0 and self.surge_spawn_t <= 0:
                self.surge_spawn_t = 0.9
                n = min(self.surge_left, 3)
                self.surge_left -= n
                self.schedule_group(self._random_kinds(n), side=self.rng.randrange(4))

    def _gimmick_update(self, dt):
        w = self.world
        p = w.player
        g = self.gimmick
        if g == 'reels' and not self.boss_round:
            self.reel_t -= dt
            if self.reels is None and self.reel_t <= 0:
                main = self.floor_info['suit'] or 'D'
                pool = C.FODDER_BY_SUIT[main] + C.FODDER_BY_SUIT[self.rng.choice('SHC')]
                res = [self.rng.choice(pool) for _ in range(3)]
                if self.rng.random() < 0.45:
                    res[1] = res[0]
                self.reels = {'t': 1.4, 'res': res, 'show': list(res), 'pool': pool}
                self.sound('reel', 0.7)
            if self.reels:
                r = self.reels
                r['t'] -= dt
                for i in range(3):
                    if r['t'] > 0.4 + i * 0.4 - 0.4:
                        r['show'][i] = self.rng.choice(r['pool'])
                    else:
                        r['show'][i] = r['res'][i]
                if r['t'] <= -0.8:
                    res = r['res']
                    match = max(set(res), key=res.count)
                    if res.count(match) >= 2:
                        n = 4 if res.count(match) == 2 else 7
                        self.schedule_group([match] * n, bonus=True)
                        self.stamps.add('JACKPOT GROUP!' if n == 7 else 'BONUS GROUP', E.W / 2, 92, C.GOLD_HI,
                                        scale=2, hold=0.6, sub='CLEAR THEM ALL FOR +10')
                        self.sound('cash', 0.6)
                    self.reels = None
                    self.reel_t = 20.0
        elif g == 'roulette':
            self.gim_t -= dt
            if self.gim_t <= 0:
                self.gim_t = 7.0
                red = self.rng.random() < 0.5
                col = (220, 40, 50) if red else (36, 34, 44)
                for _ in range(6):
                    a = self.rng.uniform(0, math.pi * 2)
                    d = self.rng.uniform(1, 6)
                    w.zone_hazard(p.body.x + math.cos(a) * d, p.body.y + math.sin(a) * d, 0.9, 1.5, 2.5, col, 'fire')
                self.stamp_small('RED!' if red else 'BLACK!', (240, 90, 100) if red else (200, 200, 210))
        elif g == 'dice' and not self.boss_round:
            self.gim_t -= dt
            if self.gim_t <= 0:
                self.gim_t = 25.0
                a = self.rng.uniform(0, math.pi * 2)
                d = self.rng.uniform(3, 6)
                spot = w.arena.find_open(p.body.x + math.cos(a) * d, p.body.y + math.sin(a) * d, 3)
                if spot:
                    face = self.rng.randint(1, 6)

                    def land(spot=spot, face=face):
                        self.stamp_small(f'ROLLED {face}', WHITE)
                        for k in range(face):
                            kinds = self._random_kinds(1)
                            w.spawn_enemy(kinds[0], spot[0] + self.rng.uniform(-1, 1), spot[1] + self.rng.uniform(-1, 1), 0.3)
                    w.zone_hazard(spot[0], spot[1], 1.0, 1.0, 0.15, WHITE, 'crush', on_fire=land)

    # ------------------------------------------------------------- update
    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.hud.update(rdt)
        self.ui_pops.update(rdt)
        top = self.engine.state is self
        self.player_invuln = max(0.0, self.player_invuln - dt)
        self.reveal_t = max(0.0, self.reveal_t - dt)
        self.chain_t -= dt
        if self.chain_t <= 0:
            self.chain = 0
        self.multi_t -= dt
        self.chip_t -= rdt
        if self.chip_t <= 0:
            self.chip_combo = 0
        inp = self.inp
        if self.phase in ('fight', 'surge'):
            self.fight_t += dt
            if top:
                if inp.pressed('pause'):
                    self.engine.push(PauseState(self.g, self))
                    return
                if inp.pressed('slowroll') and self.street >= 1 and self.slowroll >= self.slowroll_max() - 1e-6:
                    self.engine.push(SlowRollState(self.g, self))
                    return
                if inp.pressed('burn') and self.can_burn():
                    self.burn()
                if self.deal_queue and self.phase == 'fight':
                    self.deal_street(self.deal_queue.pop(0))
                    if self.street >= 3:
                        self.deal_queue.clear()
                    return
            self._spawn_update(dt)
            self._gimmick_update(dt)
            self._armor_update(dt)
            self._ghost_update(dt)
            self.world.update(dt, inp, control=True, allow_attack=top)
            if self.phase == 'surge':
                self.surge_t -= dt
                if self.surge_t <= 0:
                    self.start_showdown()
        elif self.phase in ('ending', 'bust'):
            self.world.update(dt, inp, control=self.phase == 'ending', allow_attack=False)

    def draw(self, surf):
        bright = self.phase in ('preflop', 'showdown', 'done')
        self.world.draw(surf, bright=bright, show_aim=self.phase in ('fight', 'surge'))
        if self.slowroll_on:
            # reuse one grey buffer instead of making a new surface every frame
            g = getattr(self, '_grey', None)
            if g is None or g.get_size() != surf.get_size():
                g = self._grey = pygame.Surface(surf.get_size()).convert()
                g.set_alpha(200)
            pygame.transform.grayscale(surf, g)
            surf.blit(g, (0, 0))
        self.hud.draw(surf, slowroll=True if self.slowroll_on else None)
        self.ui_pops.draw(surf, self.font)
        self.stamps.draw(surf, self.font)
        if self.engine.state is self:
            self.draw_cursor(surf)


# =============================================================== preflop
class PreflopState(Screen):
    overlay = True

    def __init__(self, game, rs):
        super().__init__(game)
        self.rs = rs
        run = rs.run
        self.cards = [A.CardAnim(200, 300, face_up=False), A.CardAnim(280, 300, face_up=False)]
        for i, c in enumerate(self.cards):
            self.tw.after(0.25 + i * 0.18, lambda c=c: (c.flip(True, on_flip=lambda: self.sound('flip', 0.7)),
                                                         self.sound('deal', 0.6)))
        self.buttons = []
        for i, (name, mult, heat) in enumerate(C.PREFLOP):
            cost = rs.ante * mult
            label = name
            sub = f'~o{cost} +{heat} HEAT' if heat else f'~o{cost} SAFE'
            ok = run.chips >= cost
            if i == 0 and not ok:
                label, sub, ok = 'ALL IN', f'~o{int(run.chips)}', True
            col = [(40, 120, 90), (200, 120, 40), (200, 46, 66)][i]
            b = U.Button((92 + i * 102, 212, 96, 30), label, col, sub=sub, enabled=ok, key=f'hand{i + 1}',
                         data=(name, mult, heat), shine=(i == 2))
            self.buttons.append(b)
        self.menu = U.Menu(self.buttons)
        self.wild_pick = [i for i, c in enumerate(rs.hole) if c.wild]
        self.suit_buttons = []
        if self.wild_pick:
            for j, s in enumerate('SHDC'):
                self.suit_buttons.append(U.Button((150 + j * 46, 216, 40, 20), f'~{s.lower()}', (50, 50, 66), data=s))
        self.new_stake = None
        if run.floor >= run.mult['stakes_from'] and run.round == 0 and getattr(run, '_stake_floor', 0) != run.floor:
            run._stake_floor = run.floor
            k = run.rng.choice(list(C.STAKES))
            run.stakes.append(k)
            self.new_stake = k
            rs.cold_deck = rs.no_upcard()

    def enter(self):
        rs = self.rs
        run = rs.run
        fl = rs.floor_info
        if run.round == 0:
            self.stamps.add(f'FLOOR {run.floor}: {fl["name"]}', E.W / 2, 50, C.GOLD_HI, scale=2, hold=1.4)
            self.sound('stamp', 0.8)
        if self.new_stake:
            n, d = C.STAKES[self.new_stake]
            self.stamps.add(f'NEW STAKE: {n}', E.W / 2, 150, (240, 90, 100), scale=2, hold=2.2, sub=d)

    def update(self, dt, rdt):
        self.update_ui(rdt)
        rs = self.rs
        rs.hud.update(rdt)
        for i, c in enumerate(self.cards):
            c.move(214 + i * 52, 150)
            hov = pygame.Rect(c.x.value - 22, c.y.value - 30, 44, 60).collidepoint(*self.inp.mouse)
            c.update(rdt, self.inp.mouse, hov)
        if self.wild_pick:
            for b in self.suit_buttons:
                if b.update(rdt, self.inp, self.parts, synth=self.engine.synth):
                    for i in self.wild_pick:
                        rs.hole[i].weapon_suit = b.data
                    self.wild_pick = []
                    self.sound('card', 0.8)
            return
        if self.inp.pressed('pause'):
            self.engine.push(PauseState(self.g, rs))
            return
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        if hit:
            self.engine.pop()
            rs.begin_fight(hit.data)
            name = hit.data[0]
            col = {'CHECK': (95, 211, 141), 'BET': (255, 160, 60), 'SHOVE': (240, 60, 80)}[name]
            rs.stamps.add(name + '!' if name != 'CHECK' else 'CHECK', E.W / 2, 110, col, scale=4, hold=0.5,
                          sub='THE SWARM IS COMING')
            if name == 'SHOVE':
                self.engine.add_shake(6)
                self.engine.flash.trigger((240, 60, 80), 100, 0.25)

    def draw(self, surf):
        rs = self.rs
        run = rs.run
        font = self.font
        dim(surf, 120)
        U.panel(surf, (70, 60, 340, 194))
        title = f'ROUND {run.round + 1} OF 3' if not rs.boss_round else 'BOSS ROUND'
        font.draw(surf, f'FLOOR {run.floor} - {rs.floor_info["name"]}', E.W / 2, 66, (200, 200, 210), align='center')
        font.draw(surf, title, E.W / 2, 78, C.GOLD_HI, scale=2, align='center')
        if rs.boss_round:
            b = C.boss_for_floor(run.floor)
            font.draw(surf, b['name'], E.W / 2, 96, (240, 90, 100), align='center')
        else:
            font.draw(surf, f'ANTE {rs.ante}  -  STREAK X{run.streak:.1f}', E.W / 2, 96, C.IVORY, align='center')
        font.draw(surf, 'YOUR HOLE CARDS', 84, 140, (180, 190, 190))
        for i, c in enumerate(self.cards):
            card = rs.hole[i]
            c.draw(surf, self.g.cards.face(card, 'xl'), self.g.cards.back('xl'))
            x, y = c.pos()
            w = C.WEAPON_NAME[card.weapon_suit]
            font.draw(surf, w, x, y + 33, C.SUIT_COL[card.weapon_suit], align='center')
            font.draw(surf, f'{C.card_damage(card.power)} DMG', x, y + 42, (200, 200, 210), align='center')
            if rs.played(card) is not card:
                font.draw(surf, 'WILD IN HANDS', x, y - 40, C.GOLD_HI, align='center')
        up = rs.house[0]
        if not rs.cold_deck:
            txt = f'HOUSE SHOWS {P.card_text(up)}'
        else:
            txt = 'NEON: NO UPCARD' if rs.skin == 'neon' else 'COLD DECK: NO UPCARD'
        if rs.skin == 'card_counter':
            txt += '  HIDDEN: ' + ('RED' if rs.house[1].suit in 'HD' else 'BLACK')
        font.draw(surf, txt, 84, 128, (229, 86, 109))
        sc, _ = P.best_hand([rs.played(c) for c in rs.hole])
        font.draw(surf, P.HAND_NAMES[sc[0]] if sc[0] > 0 else 'HIGH CARD', 396, 128, C.GOLD_HI, align='right')
        if self.wild_pick:
            font.draw(surf, 'WILD! PICK ITS WEAPON SUIT', E.W / 2, 204, C.GOLD_HI, align='center')
            for b in self.suit_buttons:
                b.draw(surf, font)
        else:
            font.draw(surf, f'CHIPS ~o{A.fmt(int(run.chips))}', 396, 140, C.GOLD_HI, align='right')
            self.menu.draw(surf, font)
            for i, b in enumerate(self.buttons):
                U.keycap(surf, font, b.rect.x - 1, b.rect.y - 12, str(i + 1))
        self.draw_ui(surf)
        self.draw_cursor(surf)


# ========================================================= betting window
class BetWindowState(Screen):
    overlay = True
    update_below = True

    def __init__(self, game, rs, street, options=None):
        super().__init__(game)
        self.rs = rs
        self.street = street
        self.options = options
        self.left = C.BET_WINDOW + (1.0 if options else 0.0)
        # river only: if you have nothing, burn the whole board for a fresh one
        self.river = rs.street >= 3
        self.b_redraw = None
        if self.river:
            self.b_redraw = U.Button((180, 166, 120, 22), f'REDRAW {rs.redraw_cost()}', (120, 60, 200),
                                     key='burn', sub='R', shine=True)
            if options or rs.has_nothing():
                self.left += C.REDRAW_EXTRA_TIME
        self.total = self.left
        can_raise = rs.raises < C.MAX_RAISES and rs.run.chips >= rs.ante
        self.b_check = U.Button((128, 228, 70, 26), 'CHECK', (40, 120, 90), key='card1', sub='Z')
        self.b_raise = U.Button((204, 228, 70, 26), f'RAISE {rs.ante}', (200, 120, 40), key='card2', sub='C',
                                enabled=can_raise)
        self.b_fold = U.Button((280, 228, 70, 26), 'FOLD', (170, 40, 56), key='fold', hold=C.FOLD_HOLD,
                               sub='HOLD G')
        self.menu = U.Menu([self.b_check, self.b_raise, self.b_fold] + ([self.b_redraw] if self.b_redraw else []))
        n = len(options) if options else 0
        self.opt_anims = [A.CardAnim(E.W / 2 + (i - (n - 1) / 2) * 60, 148) for i in range(n)]
        self.picked = None
        self.oc = None               # OutsCounter for the flop / turn
        self.oc_key = None

    def _outs(self):
        """Keep the outs count for the current hole + board, counted a slice
        per frame (hands with wilds are slow to evaluate)."""
        rs = self.rs
        if self.river:
            return None
        hole = [rs.played(c) for c in rs.hole if c and c not in rs.spent]
        board = [c for c in rs.board if c not in rs.spent]
        key = (tuple(c.uid for c in hole), tuple(c.uid for c in board))
        if key != self.oc_key:
            self.oc_key = key
            seen = [rs.house[0]] if not rs.cold_deck else []
            if rs.house_revealed:
                seen = list(rs.house)
            self.oc = P.OutsCounter(hole, board, seen, to_come=3 - rs.street)
        return self.oc.step(0.002)

    def enter(self):
        self.engine.time_scale = C.BET_SCALE
        self.sound('slowmo', 0.5)

    def exit(self):
        self.engine.time_scale = 1.0

    def _close(self):
        if self.options and self.picked is None:
            self._pick(0)
        self.engine.pop()
        self.rs.after_window()

    def _pick(self, i):
        rs = self.rs
        c = self.options[i]
        self.picked = i
        before = len(rs.board)
        rs.board.append(c)
        rs.hud.deal_board(before, len(rs.board))
        rs._announce_upgrades([c])
        rs._best_cache = (None, '')
        self.sound('card', 0.8)

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.left -= rdt
        rs = self.rs
        if self.options and self.picked is None:
            for i, ca in enumerate(self.opt_anims):
                hov = pygame.Rect(ca.x.value - 18, ca.y.value - 24, 36, 48).collidepoint(*self.inp.mouse)
                ca.update(rdt, self.inp.mouse, hov)
                if self.inp.pressed(f'hand{i + 1}') or (hov and self.inp.mouse_clicked):
                    self._pick(i)
                    self.inp.mouse_clicked = False
            if self.picked is None:
                if self.left <= 0:
                    self._pick(0)
                return
        self._outs()
        if self.b_redraw:
            self.b_redraw.label = f'REDRAW {rs.redraw_cost()}'
            self.b_redraw.enabled = rs.can_redraw()
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        if hit is not None and hit is self.b_redraw:
            rs.redraw_board()
            self.left = self.total
            self.b_redraw.enabled = rs.can_redraw()
        elif hit is self.b_raise:
            if rs.raise_bet() and rs.try_house_fold():
                self.engine.pop()
                rs.house_folds()
                return
            self._close()
        elif hit is self.b_check:
            self._close()
        elif hit is self.b_fold:
            self.engine.pop()
            rs.fold()
        elif self.left <= 0:
            self._close()

    def draw(self, surf):
        font = self.font
        rs = self.rs
        U.panel(surf, (118, 202, 244, 60), edge=(255, 236, 170), alpha=225)
        font.draw(surf, f'{self.street} - CHECK, RAISE OR FOLD?', E.W / 2, 207, C.GOLD_HI, align='center')
        U.bar(surf, (124, 217, 232, 4), max(0, self.left) / self.total, (255, 220, 120))
        if self.options and self.picked is None:
            pw = 100 + 60 * (len(self.options) - 1)
            U.panel(surf, (E.W // 2 - pw // 2, 104, pw, 84), edge=(255, 236, 170))
            font.draw(surf, 'ELITE KILL! PICK THE CARD', E.W / 2, 110, C.GOLD_HI, align='center')
            for i, ca in enumerate(self.opt_anims):
                ca.draw(surf, self.g.cards.face(self.options[i], 'l'), self.g.cards.back('l'))
                U.keycap(surf, font, ca.x.value - 4, 174, str(i + 1))
        self.b_check.draw(surf, font)
        self.b_raise.draw(surf, font)
        self.b_fold.draw(surf, font)
        if self.b_redraw and (self.options is None or self.picked is not None) and rs.has_nothing():
            if int(self.engine.time * 4) % 2 == 0 or not self.b_redraw.enabled:
                font.draw(surf, 'NOTHING? BURN THE BOARD!', E.W / 2, 156, (200, 140, 255), align='center')
            self.b_redraw.draw(surf, font)
        if not self.river and (self.options is None or self.picked is not None):
            self._draw_outs(surf, font)
        font.draw(surf, f'POT {rs.stake}  HEAT {rs.heat}', E.W / 2, 194, WHITE, align='center')
        self.draw_ui(surf)
        self.draw_cursor(surf)


    def _draw_outs(self, surf, font):
        """Your hand, the House's up card, and your draw odds."""
        rs = self.rs
        U.panel(surf, (118, 164, 244, 27), alpha=215)
        res = self.oc.result if self.oc else None
        cat = self.oc.cur if self.oc else 0
        font.draw(surf, f'YOU: {P.HAND_NAMES[cat]}', 124, 168, YOU_BLUE)
        up = 'HOUSE SHOWS ??' if rs.cold_deck else f'HOUSE SHOWS {P.card_text(rs.house[0])}'
        if rs.house_revealed:
            up = f'HOUSE HAS {P.card_text(rs.house[0])} {P.card_text(rs.house[1])}'
        font.draw(surf, up, 356, 168, (240, 120, 130), align='right')
        if res is None:
            font.draw(surf, 'COUNTING OUTS...', 124, 179, (160, 160, 170))
        elif res['outs'] == 0:
            font.draw(surf, 'NO OUTS. CHECK, OR RAISE TO BLUFF', 124, 179, (200, 200, 210))
        else:
            pct = int(round(res['pct'] * 100))
            col = (95, 211, 141) if pct >= 33 else (255, 220, 120) if pct >= 18 else (240, 120, 130)
            font.draw(surf, f'{res["outs"]} OUTS  {pct}%', 124, 179, col)
            top = sorted(res['by_cat'].items(), key=lambda kv: (-kv[0], -kv[1]))[:2]
            txt = '  '.join(f'{P.SHORT_NAMES[k]} {n}' for k, n in top)
            font.draw(surf, txt, 356, 179, (220, 220, 230), align='right')


# ============================================================= slow roll
class SlowRollState(Screen):
    overlay = True
    update_below = True

    def __init__(self, game, rs):
        super().__init__(game)
        self.rs = rs
        base = 6.0 if rs.skin == 'robo_lucky' else C.SLOWROLL_TIME
        self.dur = max(2.0, base - 0.5 * rs.run.stake_count('short_fuse'))
        self.left = self.dur
        self.open = 0.0
        self.locked = 0
        self.items = []
        self.rows = []
        self._refresh()

    def enter(self):
        self.engine.time_scale = C.SLOWROLL_SCALE
        self.rs.slowroll_on = True
        self.sound('slowmo', 0.9)
        self.engine.synth.music_volume(0.3)
        self.tw.to(self, 'open', 1.0, 0.3, 'out_back')
        self.stamps.add('SLOW ROLL', E.W / 2, 40, (95, 211, 141), scale=3, hold=0.6)

    def exit(self):
        self.engine.time_scale = 1.0
        self.rs.slowroll_on = False
        self.rs.slowroll = 0.0
        self.engine.synth.music_volume(1.0)

    def _refresh(self):
        rs = self.rs
        self.hands = P.find_hands(rs.available_cards())
        self.items = sorted(self.hands, reverse=True)

    def _lock(self, cat):
        rs = self.rs
        cards = self.hands[cat]
        for c in cards:
            rs.spent.add(rs.original(c))
        rs._best_cache = (None, '')
        bonus = 1 + C.CHAIN_BONUS * self.locked
        self.locked += 1
        w = rs.world
        p = w.player
        run = rs.run
        name = P.HAND_NAMES[cat]
        col = [WHITE, (111, 168, 220), (111, 168, 220), (95, 211, 141), (244, 185, 66), (229, 86, 109),
               (255, 200, 90), (255, 140, 60), (255, 120, 200), (255, 236, 140)][cat]
        sub = C.HAND_EFFECT_TEXT[cat] + (f'  +{int((bonus - 1) * 100)}%' if bonus > 1 else '')
        if cat == P.FLUSH and rs.skin == 'robo_lucky':
            sub = 'NO HEAL: ROBO LUCKY'
        self.stamps.add(name, E.W / 2, 96, col, scale=3, hold=0.6, sub=sub)
        self.sound(f'chord{cat}', 0.9)
        self.engine.add_shake(3 + cat // 2)
        if cat == P.HIGH:
            w.nova(3 * bonus, 0, knock=3.0, col=WHITE)
        elif cat == P.PAIR:
            w.nova(4, 80 * bonus, knock=0.6, col=(111, 168, 220))
        elif cat == P.TWO_PAIR:
            p.dmg_mult_t = 5 * bonus
        elif cat == P.TRIPS:
            w.nova(6, 0, freeze=2 * bonus, col=(150, 210, 255))
            self.sound('freeze', 0.8)
        elif cat == P.STRAIGHT:
            w.chain_lightning(10, 120 * bonus)
        elif cat == P.FLUSH:
            if rs.skin != 'robo_lucky':
                run.pips = min(run.max_pips, run.pips + 2)
                self.sound('heal', 0.9)
            if rs.has_rule('fire_sale'):
                rs.player_invuln = max(rs.player_invuln, 2.0)
        elif cat == P.FULL_HOUSE:
            run.lives = min(C.MAX_EXTRA_LIVES, run.lives + 1)
            self.sound('life', 0.9)
        elif cat == P.QUADS:
            w.screen_clear()
        elif cat == P.STRAIGHT_FLUSH:
            rs.player_invuln = max(rs.player_invuln, 5 * bonus)
            w.screen_clear()
        elif cat == P.ROYAL_FLUSH:
            w.screen_clear()
            run.chips *= 2
            self.stamps.add('CHIPS DOUBLED!', E.W / 2, 140, C.GOLD_HI, scale=3, hold=1.0)
            w.particles.confetti(*w.player.scene(), 60)
        self._refresh()

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.left -= rdt
        inp = self.inp
        if inp.pressed('slowroll') or self.left <= 0 or self.rs.phase not in ('fight', 'surge'):
            self.engine.pop()
            return
        for i in range(4):
            if inp.pressed(f'hand{i + 1}') and i < len(self.items):
                self._lock(self.items[i])
                return
        if inp.mouse_clicked:
            for cat, rect in self.rows:
                if rect.collidepoint(*inp.mouse) and cat in self.hands:
                    self._lock(cat)
                    return

    def draw(self, surf):
        font = self.font
        # green border
        pygame.draw.rect(surf, (95, 211, 141), (0, 0, E.W, E.H), 3)
        k = self.open
        w = int(40 + 150 * k)
        h = int(28 + 150 * k)
        r = pygame.Rect(4, E.H - 4 - h, w, h)
        U.panel(surf, r, edge=(95, 211, 141))
        self.rows = []
        if k > 0.6:
            font.draw(surf, 'PICK A HAND', r.x + 6, r.y + 5, (95, 211, 141))
            U.bar(surf, (r.x + 6, r.y + 14, w - 12, 4), max(0, self.left) / self.dur, (95, 211, 141))
            y = r.y + 22
            num = {cat: i + 1 for i, cat in enumerate(self.items[:4])}
            for cat in range(9, -1, -1):
                lit = cat in self.hands
                row = pygame.Rect(r.x + 4, y - 1, w - 8, 12)
                hov = row.collidepoint(*self.inp.mouse) and lit
                if hov:
                    surf.fill((30, 70, 50), row)
                slide = int((1 - min(1, (k - 0.6) / 0.4)) * 40)
                if cat in num:
                    U.keycap(surf, font, r.x + 6 + slide, y, str(num[cat]), lit=True)
                font.draw(surf, P.HAND_NAMES[cat], r.x + 20 + slide, y + 1, C.GOLD_HI if lit else (80, 90, 90))
                if lit:
                    font.draw(surf, str(P.HAND_SIZE[cat]), r.right - 8, y + 1, (180, 190, 190), align='right')
                self.rows.append((cat, row))
                y += 13
            if self.locked:
                font.draw(surf, f'CHAIN +{int(C.CHAIN_BONUS * self.locked * 100)}%', r.right - 6, r.y + 5,
                          (255, 220, 120), align='right')
        self.draw_ui(surf)
        self.draw_cursor(surf)


# ============================================================== showdown
class ShowdownState(Screen):
    """The reveal and the slot-machine tally. This is where the numbers
    go up: a win pays CHIPS x MULT, and every chip and mult bonus lands in
    its box one at a time before the two slam together."""
    overlay = True
    CHIPS_COL = (80, 160, 250)
    MULT_COL = (240, 70, 90)

    def __init__(self, game, rs, fold_back=None, house_fold=False):
        super().__init__(game)
        self.rs = rs
        run = rs.run
        self.fold_back = fold_back
        self.house_fold = house_fold
        self.lines = []          # [label, Tally, colour, scale, extra]
        self.done = False
        self.b_next = U.Button((360, 234, 108, 26), 'CONTINUE', (40, 140, 90), key='confirm', shine=True)
        self.menu = U.Menu([self.b_next])
        self.house_card = A.CardAnim(0, 0, face_up=False)
        self.house_up = A.CardAnim(0, 0, face_up=not rs.cold_deck)
        self.highlight = False
        self.res_text = None
        self.streak_from = run.streak
        self.streak_pop = A.Spring(0, k=500, d=14)
        self.total_t = None
        self.dimmer = 0.0
        # CHIPS x MULT boxes
        self.boxes = False
        self.chips_tl = A.Tally(0, 0.3, self._tick)
        self.mult_tl = A.Tally(0, 0.3, self._tick)      # in tenths
        self.chips_pop = A.Spring(0, k=600, d=16)
        self.mult_pop = A.Spring(0, k=600, d=16)
        self.feed = []           # recent bonuses: [text, colour, age]
        self.slammed = False
        if fold_back is None:
            pc = rs.available_cards()
            self.pscore, pused = P.best_hand(pc)
            self.hscore, hused = P.best_hand(rs.showdown_house() + rs.board)
            # back from NEON / BAD LUCK stand-ins to the cards on the table
            self.pused = [rs.original(c) for c in pused]
            self.hused = [rs.original(c) for c in hused]
            self.cmp = 1 if house_fold else P.compare(self.pscore, self.hscore)
        else:
            self.cmp = None
        self._script()

    def _tick(self, prog, d):
        self.sound(f'tick{min(23, int(prog * 23))}', 0.35)

    def add_line(self, label, value, col=WHITE, scale=1, prefix='', delay=0.0, sound='tick0', after=None):
        def go():
            tl = A.Tally(0, 0.55 if scale == 1 else 0.9, self._tick)
            tl.set(value)
            self.lines.append([label, tl, col, scale, prefix])
            self.sound('card', 0.5)
            if after:
                after()
        self.tw.after(delay, go)

    def _script(self):
        T = 0.3
        tw = self.tw
        if self.fold_back is not None:
            tw.after(T, lambda: self.stamps.add('FOLDED', 370, 44, (240, 90, 100), scale=4, hold=99))
            sphynx = self.rs.skin == 'sphynx'
            self.add_line('SPHYNX: NOTHING BACK' if sphynx else 'HALF YOUR STAKE BACK', self.fold_back,
                          (240, 120, 130) if sphynx else C.GOLD_HI, delay=T + 0.6)
            if self.rs.skin == 'maneki_neko':
                tw.after(T + 1.4, lambda: self.stamps.add('STREAK KEPT', 370, 200, (255, 200, 90), scale=1, hold=1.0,
                                                          sub='MANEKI-NEKO'))
            else:
                tw.after(T + 1.4, lambda: self._streak(C.STREAK_FOLD))
            tw.after(T + 2.0, self._finish)
            return
        title = 'THE HOUSE FOLDS!' if self.house_fold else 'SHOWDOWN'
        tw.after(T, lambda: self.stamps.add(title, 135, 32, C.GOLD_HI if self.house_fold else WHITE,
                                            scale=2, hold=99))
        if not self.house_fold:
            tw.after(T + 0.3, lambda: self.sound('drumroll', 0.6))
        tw.after(T + 1.1, self._flip_house)
        tw.after(T + 1.7, self._show_hands)
        tw.after(T + 2.5, self._result)

    def _flip_house(self):
        self.house_card.power = 0.0
        self.house_card.flip(True, on_flip=lambda: self.sound('flip', 1.0))
        self.house_up.flip(True)
        self.house_card.bump(0.5)
        self.engine.add_shake(3)

    def _show_hands(self):
        self.highlight = True
        self.sound(f'chord{self.pscore[0]}', 0.8)

    def _streak(self, d):
        run = self.rs.run
        before = run.streak
        run.add_streak(d)
        if run.streak != before:
            self.streak_pop.kick(40 if d > 0 else -20)
            self.rs.hud.mult_pop.kick(40)
            self.sound('slam' if d > 0 else 'lose', 1.0)
            self.engine.add_shake(5 if d > 0 else 3)
            if d > 0:
                self.engine.flash.trigger((255, 226, 140), 90, 0.2)

    # -- the CHIPS x MULT build-up
    def _push_feed(self, text, col):
        self.feed.insert(0, [text, col, 0.0])
        del self.feed[4:]

    def _add_chips(self, label, v, total, i):
        self.chips_tl.set(total)
        self.chips_pop.kick(30)
        self._push_feed(f'+{A.fmt(v)} {label}', self.CHIPS_COL)
        self.sound(f'tick{min(23, 4 + i * 3)}', 0.6)

    def _add_mult(self, label, text, total, i, big=False):
        self.mult_tl.set(round(total * 10))
        self.mult_pop.kick(45 if big else 30)
        self._push_feed(f'{text} {label}', self.MULT_COL if not big else C.GOLD_HI)
        self.sound('slam' if big else f'tick{min(23, 8 + i * 3)}', 0.5 if big else 0.6)
        if big:
            self.engine.add_shake(3)

    def _result(self):
        rs = self.rs
        run = rs.run
        boss = 2 if (rs.boss_round and rs.boss_killed) else 1
        T = 0.0
        cat = self.pscore[0]
        if not self.house_fold:
            run.stats['best_hand'] = max(run.stats['best_hand'], cat)
        total = 0
        if self.cmp > 0:
            run.stats['hands_won'] += 1
            word = 'BLUFFED!' if self.house_fold and cat == P.HIGH else 'YOU WIN!'
            self.res_text = (word, C.GOLD_HI)
            self.stamps.add(word, 370, 40, C.GOLD_HI, scale=3, hold=99)
            self.sound('win', 1.0)
            self.rs.world.particles.confetti(370 + self.rs.world.cam.ox, 50 + self.rs.world.cam.oy, 50)
            if self.house_fold:
                chips, plus, times = rs.score_breakdown(None, [], bluff=True)
            else:
                chips, plus, times = rs.score_breakdown(cat, self.pused, boss)
            self.boxes = True
            T = 0.4
            c_tot = 0
            for i, (label, v) in enumerate(chips):
                c_tot += v
                self.tw.after(T, lambda label=label, v=v, c=c_tot, i=i: self._add_chips(label, v, c, i))
                T += 0.3
            m_tot = 0.0
            for i, (label, v) in enumerate(plus):
                m_tot += v
                self.tw.after(T, lambda label=label, v=v, m=m_tot, i=i: self._add_mult(label, f'+{v:g}', m, i))
                T += 0.3
            for i, (label, f) in enumerate(times):
                m_tot *= f
                self.tw.after(T, lambda label=label, f=f, m=m_tot, i=i: self._add_mult(label, f'X{f:g}', m, i, big=True))
                T += 0.4
            win = int(round(c_tot * m_tot))
            total = rs.stake + win
            self.win = win

            def slam():
                self.slammed = True
                self.sound('slam', 1.0)
                self.engine.add_shake(min(9, 4 + win / 150))
                self.engine.flash.trigger((255, 226, 140), 110, 0.25)
                self.parts.confetti(370, 80, 30)
                best = self.g.save.get('best_payout', 0)
                if win > best and win > 0:
                    self.g.save['best_payout'] = win
                    self.g.save.save()
                    if best > 0:
                        self.tw.after(0.5, lambda: (self.stamps.add('NEW BEST HAND!', 135, 110, (255, 120, 220),
                                                                    scale=2, hold=1.4, sub=f'BEAT {A.fmt(best)}'),
                                                    self.sound('upgrade', 1.0)))
            self.tw.after(T + 0.1, slam)
            T += 0.3
            self.add_line('STAKE BACK', rs.stake, WHITE, delay=T)
            self.add_line('CHIPS X MULT', win, C.GOLD_HI, prefix='+', delay=T + 0.3)
            T += 0.8
        elif self.cmp == 0:
            self.res_text = ('PUSH', WHITE)
            self.stamps.add('PUSH', 370, 40, WHITE, scale=3, hold=99)
            total = rs.stake
            self.add_line('STAKE RETURNED', rs.stake, WHITE, delay=0.5)
            T = 1.0
        else:
            self.res_text = ('HOUSE WINS', (240, 90, 100))
            self.stamps.add('HOUSE WINS', 370, 40, (240, 90, 100), scale=3, hold=99)
            self.sound('lose', 0.9)
            self.add_line('STAKE LOST', rs.stake, (240, 90, 100), prefix='-', delay=0.5)
            T = 1.0
        bonus = 0
        if rs.hits_taken == 0:
            nb = C.NO_HIT_BONUS * run.rate()
            bonus += nb
            self.add_line('NO HITS', int(nb), (95, 211, 141), prefix='+', delay=T)
            T += 0.5
        if rs.boss_round and rs.boss_killed:
            bb = C.boss_chips(run.floor) * run.rate()
            bonus += bb
            self.add_line('BOSS BOUNTY', int(bb), (255, 140, 60), prefix='+', delay=T)
            T += 0.5
        grand = total + bonus
        win_amt = grand - (rs.stake if self.cmp >= 0 else 0)
        run.stats['biggest_win'] = max(run.stats['biggest_win'], int(win_amt))

        def pay_out():
            run.chips += grand
            run.stats['peak_chips'] = max(run.stats['peak_chips'], run.chips)
            if grand >= 250:
                self.stamps.add('JACKPOT!', 135, 160, (255, 220, 120), scale=3, hold=1.0)
                self.parts.confetti(135, 160, 70)
                self.engine.flash.trigger((255, 226, 140), 120, 0.3)
                self.sound('win', 1.0)
            if grand > 0:
                self.sound('cash', 1.0)
                self.engine.add_shake(min(8, 3 + grand / 100))
                cx, cy = 300, 180
                for i in range(min(40, 8 + int(grand / 10))):
                    self.parts.add(A.Particle(cx + random.uniform(-30, 30), cy + random.uniform(-6, 6),
                                              (40 - cx) * random.uniform(1.4, 2.0), random.uniform(-220, -120),
                                              0.7, C.GOLD, 2, 300, 0.0, None))
            if self.cmp > 0:
                self._shatter_glass()
        self.add_line('TOTAL', int(grand), C.GOLD_HI, scale=2, prefix='+' if grand else '', delay=T + 0.2,
                      after=lambda: self.tw.after(0.9, pay_out))
        T += 1.4
        if self.cmp > 0:
            d = C.STREAK_WIN
            if rs.has_rule('hot_streak') and rs.hits_taken == 0:
                d += 0.05
            self.tw.after(T, lambda: self._streak(d))
            T += 0.6
        if rs.boss_round and rs.boss_killed:
            self.tw.after(T, lambda: self._streak(C.STREAK_BOSS))
            T += 0.6
        self.tw.after(T + 0.2, self._finish)

    def _shatter_glass(self):
        """Glass cards that scored may break: gone from the deck for good."""
        rs = self.rs
        used = {id(c) for c in self.pused} if not self.house_fold else set()
        for c in rs.hole:
            if c and c.enh == 'glass' and id(c) in used and rs.rng.random() < C.GLASS_SHATTER:
                rs.run.deck.remove(c)
                self.stamps.add(f'GLASS {P.card_text(c)} SHATTERED', 135, 236, (150, 220, 255), scale=1, hold=1.2)
                self.sound('burn', 0.9)
                self.parts.burst(135, 210, 20, [(150, 220, 255), WHITE], speed=(40, 120), grav=200, up=40)

    def _finish(self):
        self.done = True

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.rs.hud.update(rdt)
        self.dimmer = min(1.0, self.dimmer + rdt * 3)
        self.house_card.update(rdt)
        self.house_up.update(rdt)
        self.streak_pop.update(rdt)
        self.chips_tl.update(rdt)
        self.mult_tl.update(rdt)
        self.chips_pop.update(rdt)
        self.mult_pop.update(rdt)
        for f in self.feed:
            f[2] += rdt
        for ln in self.lines:
            ln[1].update(rdt)
        if self.done:
            if self.menu.update(rdt, self.inp, self.parts, self.engine.synth) or self.inp.pressed('card1'):
                self.rs.finish()
        elif self.inp.pressed('confirm') or self.inp.mouse_clicked:
            # hurry the tally along
            for ln in self.lines:
                ln[1].roll_time = 0.15

    def _frame(self, surf, x, y, col, pad=0):
        """A thick (3 px) pulsing frame around a large card centred at x, y,
        with a dark rim so it reads on any felt."""
        t = 3
        pulse = 0.75 + 0.25 * math.sin(self.t * 8)
        c = tuple(min(255, int(v * pulse + 255 * (1 - pulse) * 0.35)) for v in col)
        r = pygame.Rect(int(x) - 17 - t - pad, int(y) - 23 - t - pad, 34 + 2 * (t + pad), 46 + 2 * (t + pad))
        pygame.draw.rect(surf, (10, 8, 14), r.inflate(2, 2), 1, border_radius=3)
        pygame.draw.rect(surf, c, r, t, border_radius=3)

    def _box(self, surf, font, rect, title, text, col, pop):
        """One of the two score boxes: a coloured slab with a big number."""
        r = pygame.Rect(rect)
        k = 1 + max(-0.2, pop.value * 0.012)
        r = r.inflate(int(r.w * (k - 1)), int(r.h * (k - 1)))
        surf.fill((10, 8, 14), r.move(0, 3))
        surf.fill(col, r)
        surf.fill(tuple(min(255, c + 40) for c in col), (r.x + 1, r.y + 1, r.w - 2, 2))
        pygame.draw.rect(surf, (10, 8, 14), r, 1)
        font.draw(surf, title, r.centerx, r.y + 3, (255, 255, 255), align='center')
        sc = 2 if font.width(text) * 2 <= r.w - 6 else 1
        img = font.render(text, WHITE, scale=sc)
        if k != 1:
            img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
        surf.blit(img, (r.centerx - img.get_width() // 2, r.y + 13 + (16 - img.get_height()) // 2))

    def draw(self, surf):
        rs = self.rs
        font = self.font
        art = self.g.cards
        dim(surf, int(160 * self.dimmer))
        if self.fold_back is None:
            # cards: house, board, you
            U.panel(surf, (10, 50, 250, 200), alpha=220)
            font.draw(surf, 'HOUSE', 20, 58, (229, 86, 109))
            hu = set(id(c) for c in self.hused) if self.highlight else set()
            pu = set(id(c) for c in self.pused) if self.highlight and not self.house_fold else set()
            for i, c in enumerate(rs.house):
                ca = self.house_up if i == 0 else self.house_card
                ca.move(108 + i * 42, 80, instant=ca.x.value == 0)
                ca.update(0)
                x, y = ca.draw(surf, art.face(c, 'l'), art.back('l'))
                if id(c) in hu:
                    self._frame(surf, x, y, HOUSE_RED)
            for i, c in enumerate(rs.board):
                x = 40 + i * 44
                y = 140 - (4 if (id(c) in pu or id(c) in hu) else 0)
                surf.blit(art.face(c, 'l', spent=c in rs.spent), (x - 17, y - 23))
                # a board card in both hands wears both: House red outside, yours inside
                if id(c) in hu:
                    self._frame(surf, x, y, HOUSE_RED, pad=3 if id(c) in pu else 0)
                if id(c) in pu:
                    self._frame(surf, x, y, YOU_BLUE)
            font.draw(surf, 'YOU', 20, 176, C.GOLD_HI)
            for i, c in enumerate(rs.hole):
                x = 108 + i * 42
                y = 204 - (4 if id(c) in pu else 0)
                surf.blit(art.face(c, 'l', spent=c in rs.spent), (x - 17, y - 23))
                if id(c) in pu:
                    self._frame(surf, x, y, YOU_BLUE)
            if self.highlight:
                hname = P.HAND_NAMES[self.hscore[0]]
                if self.house_fold:
                    hname = 'HAD ' + P.SHORT_NAMES[self.hscore[0]]
                font.draw(surf, hname, 250, 64, HOUSE_RED, align='right')
                if rs.skin == 'bad_luck':
                    font.draw(surf, 'BAD LUCK: -1 RANK', 129, 106, (190, 130, 255), align='center')
                font.draw(surf, P.HAND_NAMES[self.pscore[0]], 250, 182, YOU_BLUE, align='right')
        # CHIPS x MULT
        if self.boxes:
            self._box(surf, font, (272, 60, 86, 36), 'CHIPS', A.fmt(self.chips_tl.value), self.CHIPS_COL,
                      self.chips_pop)
            mv = self.mult_tl.value / 10
            mtxt = f'{mv:.1f}'.rstrip('0').rstrip('.') if mv < 100 else A.fmt(mv)
            self._box(surf, font, (384, 60, 84, 36), 'MULT', mtxt, self.MULT_COL, self.mult_pop)
            font.draw(surf, 'X', 371, 72, WHITE, scale=2, align='center')
            for j, (text, col, age) in enumerate(self.feed[:2]):
                if self.slammed and j == 0:
                    break
                a = 1.0 if j == 0 else 0.5
                c = tuple(int(v * a + 40 * (1 - a)) for v in col)
                font.draw(surf, text, 370, 100 + j * 9, c, align='center')
            if self.slammed:
                font.draw(surf, f'= {A.fmt(self.win)}', 370, 100, C.GOLD_HI, align='center')
        # tally
        U.panel(surf, (268, 118, 204, 112), alpha=230)
        y = 126
        for label, tl, col, scale, prefix in self.lines:
            jx, jy = tl.jitter()
            font.draw(surf, label, 276, y + (4 if scale > 1 else 0), (200, 200, 210))
            img = font.render(f'{prefix}{A.fmt(tl.value)}', col, scale=scale)
            k = tl.scale
            if k != 1:
                img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
            surf.blit(img, (464 - img.get_width() + jx, y + jy - (img.get_height() - 7 * scale) // 2))
            y += 12 + 8 * (scale - 1)
        # streak
        k = 1 + max(-0.3, self.streak_pop.value * 0.03)
        img = font.render(f'STREAK X{rs.run.streak:.1f}', (255, 226, 140), scale=2)
        img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
        surf.blit(img, (370 - img.get_width() // 2, 214 - img.get_height() // 2))
        if self.done:
            self.menu.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


# ================================================================= pause
class PauseState(Screen):
    overlay = True

    def __init__(self, game, rs):
        super().__init__(game)
        self.rs = rs
        self.b_resume = U.Button((180, 90, 120, 22), 'RESUME', (40, 140, 90), key='pause')
        self.b_help = U.Button((180, 118, 120, 20), 'HOW TO PLAY', (50, 90, 120))
        self.b_set = U.Button((180, 144, 120, 20), 'SETTINGS', (70, 70, 96))
        self.b_quit = U.Button((180, 176, 120, 20), 'ABANDON RUN', (150, 40, 56), hold=1.0, sub=None)
        self.menu = U.Menu([self.b_resume, self.b_help, self.b_set, self.b_quit])

    def enter(self):
        self._ts = self.engine.time_scale

    def update(self, dt, rdt):
        self.update_ui(rdt)
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        if hit is self.b_resume:
            self.engine.pop()
        elif hit is self.b_help:
            self.engine.push(HelpState(self.g))
        elif hit is self.b_set:
            self.engine.push(SettingsState(self.g))
        elif hit is self.b_quit:
            self.engine.reset(BustState(self.g, self.rs.run, abandoned=True))

    def draw(self, surf):
        dim(surf, 170)
        U.panel(surf, (160, 50, 160, 160))
        self.font.draw(surf, 'PAUSED', 240, 60, C.GOLD_HI, scale=2, align='center')
        self.menu.draw(surf, self.font)
        self.font.draw(surf, 'HOLD TO ABANDON', 240, 200, (180, 140, 150), align='center')
        run = self.rs.run
        if run.rules:
            self.font.draw(surf, 'HOUSE RULES: ' + ', '.join(C.HOUSE_RULES[r][0] for r in run.rules), 240, 222,
                           (200, 210, 200), align='center')
        if run.stakes:
            self.font.draw(surf, 'STAKES: ' + ', '.join(C.STAKES[s][0] for s in run.stakes), 240, 234,
                           (240, 120, 130), align='center')
        self.draw_ui(surf)
        self.draw_cursor(surf)


# ================================================================== cage
class CageState(Screen):
    """After a boss: cash out or go deeper. With between=True it is the
    shop stop after an ordinary round: buy upgrades, then play on."""

    def __init__(self, game, run, between=False):
        super().__init__(game)
        self.run = run
        self.between = between
        self.chips = A.Tally(int(run.chips), 0.6,
                             lambda p, d: self.sound(f'tick{int(p * 20)}' if d > 0 else 'tickdown', 0.25))
        self.line = run.rng.choice(C.BREAK_LINES if between else C.CASHIER_LINES)
        tint = C.floor_info(run.floor)['tint']
        self.felt = U.Felt(base=tint, hi=tuple(min(255, c + 16) for c in tint),
                           accent=tuple(min(255, c + 30) for c in tint), dark=tuple(c // 2 for c in tint))
        self.b_cash = U.Button((14, 182, 140, 36), 'CASH OUT', (200, 46, 66), sub='', shine=True)
        self.b_next = U.Button((14, 224, 140, 36), 'GO DEEPER', (40, 140, 90), sub='')
        self.shop_buttons = []
        for i, item in enumerate(C.shop_items()):
            self.shop_buttons.append(U.Button((176, 40 + i * 34, 150, 30), '', (40, 52, 60), data=item))
        if between:
            boss_next = run.round >= 3
            self.b_next = U.Button((14, 196, 140, 44), 'BOSS ROUND' if boss_next else 'NEXT ROUND',
                                   (200, 46, 66) if boss_next else (40, 140, 90), sub='', shine=True)
            self.menu = U.Menu([self.b_next] + self.shop_buttons)
            return
        run.kills = {s: 0 for s in 'SHDC'}
        self.menu = U.Menu([self.b_cash, self.b_next] + self.shop_buttons)
        # floor 5 beaten on this setting unlocks the next chips multiplier
        save = game.save
        if run.floor >= 5 and run.mult_idx >= save['unlocked']:
            save['unlocked'] = run.mult_idx + 1
            save.save()
            self.stamps.add(f'UNLOCKED {C.multiplier(save["unlocked"])["label"]} CHIPS', E.W / 2, 120,
                            C.GOLD_HI, scale=2, hold=1.5)
        save['deepest'] = max(save['deepest'], run.floor)
        save.save()
        runsave.save(run)               # the save point: CONTINUE resumes at this Cage
        self.stamps.add('RUN SAVED', E.W - 50, 254, (150, 230, 170), scale=1, hold=1.6)

    def enter(self):
        self.engine.time_scale = 1.0
        if self.between:
            self.stamps.add(f'ROUND {self.run.round} DONE', E.W / 2, 100, C.GOLD_HI, scale=3, hold=0.8,
                            sub='SPEND YOUR CHIPS', band=True)
        else:
            self.stamps.add(f'FLOOR {self.run.floor} CLEARED', E.W / 2, 100, C.GOLD_HI, scale=3, hold=1.0,
                            band=True)
        self.sound('cash', 0.6)
        if STORY.is_story(self.run):
            STORY.on_cage(self)

    def price(self, item):
        p = C.shop_price(item['cost'], self.run.floor, self.run.removals, item['key'])
        if self.run.skin == 'pirate':          # the catch: the Cage marks you up 25%
            p = int(round(p * 1.25))
        return int(round(p * STORY.shop_mult(self.run)))

    def can_buy(self, item):
        run = self.run
        k = item['key']
        if run.chips < self.price(item):
            return False
        if k == 'heal':
            return run.pips < run.max_pips and C.floor_info(run.floor)['gimmick'] != 'vault'
        if k == 'rule':
            return len(run.rules) < C.MAX_RULES and len(run.rules) < len(C.HOUSE_RULES)
        if k == 'remove':
            return len(run.deck) > 6
        if k == 'wild':
            return len(run.deck) > (5 if run.has_rule('cut_down') else 6)
        if k == 'enhance':
            return len(run.deck) > 0
        return True

    def why_not(self, item):
        """Why a shop item is greyed out, in a few words (None if buyable)."""
        run = self.run
        k = item['key']
        if run.chips < self.price(item):
            return 'NOT ENOUGH CHIPS'
        if k == 'heal':
            if C.floor_info(run.floor)['gimmick'] == 'vault':
                return 'NO HEALS IN THE VAULT'
            if run.pips >= run.max_pips:
                return 'HEARTS ALREADY FULL'
        if k == 'rule' and not (len(run.rules) < C.MAX_RULES and len(run.rules) < len(C.HOUSE_RULES)):
            return f'RULES FULL ({C.MAX_RULES} MAX)'
        if k in ('remove', 'wild') and not self.can_buy(item):
            return 'DECK TOO SMALL'
        return None

    def info_item(self):
        """The shop item under the mouse or the keyboard / pad focus."""
        for i, b in enumerate(self.shop_buttons):
            idx = self.menu.buttons.index(b)
            if (self.menu.focus == idx and self.inp.last_device != 'kb') or b.rect.collidepoint(*self.inp.mouse):
                return b.data
        return None

    def pay(self, item):
        p = self.price(item)
        self.run.chips -= p
        self.sound('buy', 0.8)
        if item['key'] == 'remove':
            self.run.removals += 1

    def choices(self):
        return 2 if self.run.stake_count('thin_shop') else 3

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.felt.update(rdt, self.g.settings['bg_motion'])
        run = self.run
        self.chips.set(int(run.chips))
        self.chips.update(rdt)
        for b in self.shop_buttons:
            b.enabled = self.can_buy(b.data)
        self.b_cash.sub = f'BANK ~o{A.fmt(int(run.chips))}'
        if self.between:
            self.b_next.sub = 'FIGHT THE BOSS' if run.round >= 3 else f'ROUND {run.round + 1} OF 3'
        else:
            self.b_next.sub = f'FLOOR {run.floor + 1}: {C.floor_info(run.floor + 1)["name"]}'
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        g = self.g
        story = STORY.is_story(run)
        if self.between and hit is self.b_next:
            self.sound('deal', 0.8)
            STORY.to_round(g, run) if story else self.engine.reset(RoundState(g, run))
            return
        if hit is self.b_cash:
            STORY.cash_out(g, run) if story else self.engine.reset(CashOutState(g, run))
        elif hit is self.b_next:
            run.floor += 1
            run.round = 0
            self.sound('elevator', 0.8)
            STORY.to_round(g, run) if story else self.engine.reset(RoundState(g, run))
        elif hit and hit.data:
            item = hit.data
            k = item['key']
            rng = run.rng
            if k == 'add':
                opts = [P.Card(rng.randint(2, 14), rng.choice(P.SUITS)) for _ in range(self.choices())]
                if rng.random() < 0.1:
                    opts[-1] = P.Card(0, 'S', wild=True)

                def chose(c, item=item):
                    self.pay(item)
                    run.deck.add(c)
                    self.stamps.add(f'ADDED {P.card_text(c)}', E.W / 2, 120, WHITE, scale=2, hold=0.6)
                self.engine.push(PickState(g, 'ADD A CARD TO YOUR DECK', cards=opts, on_pick=chose))
            elif k == 'remove':
                def chose(cs, item=item):
                    self.pay(item)
                    for c in cs:
                        run.deck.remove(c)
                    self.stamps.add('CARD REMOVED', E.W / 2, 120, WHITE, scale=2, hold=0.6)
                self.engine.push(DeckPickState(g, run, 1, 'REMOVE A CARD', chose))
            elif k == 'wild':
                n = 1 if run.has_rule('cut_down') else 2

                def chose(cs, item=item):
                    self.pay(item)
                    for c in cs:
                        run.deck.remove(c)
                    run.deck.add(P.Card(0, 'S', wild=True))
                    self.stamps.add('WILD CARD MADE!', E.W / 2, 120, C.GOLD_HI, scale=2, hold=0.6)
                self.engine.push(DeckPickState(g, run, n, f'BURN {n} INTO A WILD', chose))
            elif k == 'rule':
                # rarity-weighted draw without repeats: legendaries are rare finds
                pool = [r for r in C.HOUSE_RULES if r not in run.rules]
                opts = []
                for _ in range(min(self.choices(), len(pool))):
                    r = rng.choices(pool, [C.RARITY_WEIGHT[C.rule_rarity(x)] for x in pool])[0]
                    opts.append(r)
                    pool.remove(r)

                def chose(r, item=item):
                    self.pay(item)
                    run.rules.append(r)
                    if r == 'side_bet':
                        run.max_pips = 3
                        run.pips = min(run.pips, 3)
                    self.stamps.add(C.HOUSE_RULES[r][0], E.W / 2, 120, C.GOLD_HI, scale=2, hold=0.8)
                self.engine.push(PickState(g, 'PICK A HOUSE RULE', rules=opts, on_pick=chose))
            elif k == 'heal':
                self.pay(item)
                run.pips += 1
                self.sound('heal', 0.9)
            elif k == 'enhance':
                opts = rng.sample(list(C.ENHANCEMENTS), min(self.choices(), len(C.ENHANCEMENTS)))

                def chose_enh(e, item=item):
                    name = C.ENHANCEMENTS[e][0]

                    def chose_card(cs, item=item, e=e, name=name):
                        self.pay(item)
                        cs[0].enh = e
                        run.deck.bring_up(cs[0])
                        self.stamps.add(f'{P.card_text(cs[0])} IS NOW {name}', E.W / 2, 120,
                                        C.ENHANCEMENTS[e][2], scale=2, hold=0.8)
                        self.sound('upgrade', 1.0)
                    self.engine.push(DeckPickState(g, run, 1, f'MAKE A CARD {name}', chose_card))
                self.engine.push(PickState(g, 'PICK AN ENHANCEMENT', enh=opts, on_pick=chose_enh))

    def draw(self, surf):
        run = self.run
        font = self.font
        self.felt.draw(surf)
        font.draw(surf, 'THE CASHIER' if self.between else 'THE CAGE', 12, 8, C.GOLD_HI, scale=3)
        if self.between:
            font.draw(surf, f'{C.floor_info(run.floor)["name"]}  -  ROUND {run.round} OF 3 DONE', E.W - 10, 12,
                      (200, 200, 210), align='right')
        # cashier
        U.panel(surf, (10, 34, 150, 140))
        lucky = self.g.sprites.look(self.run.skin)[0]['S']['idle'][int(self.t * 1.6) % 2]
        blit_lucky(surf, self.g.sprites.dressed(lucky, self.g.save['worn']), 44, 116, 3)
        font.draw(surf, 'CHIPS ON HAND', 76, 50, (200, 200, 210))
        jx, jy = self.chips.jitter()
        font.draw(surf, f'~o{A.fmt(self.chips.value)}', 76 + jx, 62 + jy, C.GOLD_HI, scale=1)
        font.draw(surf, f'STREAK X{run.streak:.1f}', 76, 76, (255, 226, 140))
        for i in range(run.max_pips):
            U.heart(surf, font, 76 + i * 9, 90, on=i < run.pips)
        for i in range(run.lives):
            U.heart(surf, font, 76 + (run.max_pips + i) * 9 + 2, 90, gold=True)
        font.draw(surf, f'DECK {len(run.deck)} CARDS', 76, 104, WHITE)
        # cashier line, wrapped
        words = ('"' + self.line + '"').split()
        lines, cur = [], ''
        for wd in words:
            if len(cur) + len(wd) + 1 > 23:
                lines.append(cur)
                cur = wd
            else:
                cur = (cur + ' ' + wd).strip()
        lines.append(cur)
        for i, ln in enumerate(lines[:4]):
            font.draw(surf, ln, 16, 122 + i * 10, (220, 210, 190))
        if not self.between:
            self.b_cash.draw(surf, font)
        self.b_next.draw(surf, font)
        # shop
        font.draw(surf, 'SHOP', 176, 31, C.GOLD_HI)
        for b in self.shop_buttons:
            b.draw(surf, font)
            r = b.rect.move(0, -int(round(b.lift.value))) if b.enabled else b.rect
            item = b.data
            col = WHITE if b.enabled else (130, 130, 140)
            font.draw(surf, item['name'], r.x + 6, r.y + 6, col)
            font.draw(surf, item['desc'], r.x + 6, r.y + 17, (170, 180, 180))
            font.draw(surf, f'~o{self.price(item)}', r.right - 5, r.y + 6, C.GOLD_HI if b.enabled else (130, 110, 110),
                      align='right')
        # rules + stakes, or the full story of the hovered shop item
        U.panel(surf, (334, 40, 138, 196))
        info = self.info_item()
        if info:
            font.draw(surf, info['name'], 340, 46, C.GOLD_HI)
            y = 60
            for ln in U.wrap(C.SHOP_INFO[info['key']], 21):
                font.draw(surf, ln, 340, y, WHITE)
                y += 10
            y += 6
            font.draw(surf, f'COST ~o{self.price(info)}', 340, y, C.GOLD_HI)
            why = self.why_not(info)
            if why:
                font.draw(surf, why, 340, y + 12, (240, 110, 120))
            font.draw(surf, f'NEXT ANTE {run.ante_for(run.floor if self.between else run.floor + 1)}', 340, 222,
                      (200, 200, 210))
            self.draw_ui(surf)
            self.draw_cursor(surf)
            return
        if C.DEMO:
            # no house rules or stakes in the demo: point at the shop instead
            for i, line in enumerate(U.wrap('PICK SOMETHING IN THE SHOP TO SEE WHAT IT DOES. HOUSE RULES, '
                                            'ENHANCEMENTS AND WILD CARDS ARE IN THE FULL GAME.', 21)):
                font.draw(surf, line, 340, 46 + i * 10, (200, 200, 210))
            font.draw(surf, f'NEXT ANTE {run.ante_for(run.floor if self.between else run.floor + 1)}', 340, 222,
                      (200, 200, 210))
            self.draw_ui(surf)
            self.draw_cursor(surf)
            return
        font.draw(surf, 'HOUSE RULES', 340, 46, C.GOLD_HI)
        y = 58
        for r in run.rules:
            font.draw(surf, C.HOUSE_RULES[r][0], 340, y, WHITE)
            y += 10
        if not run.rules:
            font.draw(surf, 'NONE YET', 340, y, (130, 130, 140))
            y += 10
        y += 6
        font.draw(surf, 'STAKES', 340, y, (240, 90, 100))
        y += 12
        for s in run.stakes:
            font.draw(surf, C.STAKES[s][0], 340, y, (240, 160, 170))
            y += 10
        if not run.stakes:
            font.draw(surf, 'NONE YET', 340, y, (130, 130, 140))
        font.draw(surf, f'NEXT ANTE {run.ante_for(run.floor if self.between else run.floor + 1)}', 340, 222,
                  (200, 200, 210))
        self.draw_ui(surf)
        self.draw_cursor(surf)


class PickState(Screen):
    """Pick one of a few cards, House Rules or card enhancements."""
    overlay = True
    RARITY_BG = {'common': (40, 52, 60), 'rare': (30, 52, 86), 'legendary': (86, 58, 22)}

    def __init__(self, game, title, cards=None, rules=None, on_pick=None, enh=None):
        super().__init__(game)
        self.title = title
        self.cards = cards
        self.rules = rules
        self.enh = enh
        self.on_pick = on_pick
        n = len(cards or rules or enh)
        self.buttons = []
        if cards:
            self.anims = [A.CardAnim(E.W / 2 + (i - (n - 1) / 2) * 70, 130) for i in range(n)]
        else:
            for i, r in enumerate(rules or enh):
                bg = self.RARITY_BG[C.rule_rarity(r)] if rules else (40, 52, 60)
                legendary = bool(rules) and C.rule_rarity(r) == 'legendary'
                self.buttons.append(U.Button((90, 70 + i * 46, 300, 40), '', bg, data=r, key=f'hand{i + 1}',
                                             shine=legendary))
            if rules and any(C.rule_rarity(r) == 'legendary' for r in rules):
                self.sound('upgrade', 1.0)      # a legendary on offer: make it an event
        self.b_back = U.Button((190, 236, 100, 20), 'CANCEL', (90, 50, 60), key='back')
        self.menu = U.Menu(self.buttons + [self.b_back])

    def update(self, dt, rdt):
        self.update_ui(rdt)
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        if hit is self.b_back:
            self.engine.pop()
            return
        if hit and (self.rules or self.enh):
            self.engine.pop()
            self.on_pick(hit.data)
            return
        if self.cards:
            for i, ca in enumerate(self.anims):
                hov = pygame.Rect(ca.x.value - 24, ca.y.value - 32, 48, 64).collidepoint(*self.inp.mouse)
                ca.update(rdt, self.inp.mouse, hov, lifted=6 if hov else 0)
                if self.inp.pressed(f'hand{i + 1}') or (hov and self.inp.mouse_clicked):
                    self.engine.pop()
                    self.on_pick(self.cards[i])
                    return

    def draw(self, surf):
        dim(surf, C.PICK_DIM)
        font = self.font
        font.draw(surf, self.title, E.W / 2, 36, C.GOLD_HI, scale=2, align='center')
        if self.cards:
            for i, (ca, c) in enumerate(zip(self.anims, self.cards)):
                ca.draw(surf, self.g.cards.face(c, 'xl'), self.g.cards.back('xl'))
                U.keycap(surf, font, ca.x.value - 4, 172, str(i + 1))
                font.draw(surf, C.WEAPON_NAME[c.suit] if not c.wild else 'ANY', ca.x.value, 188,
                          C.SUIT_COL[c.suit] if not c.wild else C.GOLD_HI, align='center')
                font.draw(surf, f'HITS {C.card_damage(c.power)}', ca.x.value, 198, WHITE, align='center')
            # what the hovered card's weapon does (or the middle one)
            hov = [i for i, ca in enumerate(self.anims)
                   if pygame.Rect(ca.x.value - 24, ca.y.value - 32, 48, 64).collidepoint(*self.inp.mouse)]
            c = self.cards[hov[0] if hov else len(self.cards) // 2]
            if c.wild:
                lines = ['WILD: COUNTS AS ANY CARD IN A POKER HAND, FIGHTS AS AN 8.']
            else:
                wi = C.WEAPON_INFO[c.suit]
                lines = [f'{C.WEAPON_NAME[c.suit]}: {wi["base"]}', wi['suit'], wi['rank']]
            for j, ln in enumerate(lines):
                font.draw(surf, ln, E.W / 2, 60 + j * 10, (220, 220, 230) if j else WHITE, align='center')
        for i, b in enumerate(self.buttons):
            b.draw(surf, font)
            r = b.rect.move(0, -int(round(b.lift.value)))
            U.keycap(surf, font, r.x + 6, r.y + 6, str(i + 1))
            if self.rules:
                n, d = C.HOUSE_RULES[b.data]
                rar = C.rule_rarity(b.data)
                font.draw(surf, n, r.x + 22, r.y + 8, C.GOLD_HI if rar == 'common' else C.RARITY_COL[rar])
                if rar != 'common':
                    font.draw(surf, rar.upper(), r.right - 6, r.y + 8, C.RARITY_COL[rar], align='right')
                font.draw(surf, d, r.x + 22, r.y + 22, WHITE)
            else:
                n, d, col = C.ENHANCEMENTS[b.data]
                pygame.draw.rect(surf, col, (r.right - 26, r.y + 6, 18, 26), 2, border_radius=2)
                font.draw(surf, n, r.x + 22, r.y + 8, col)
                for j, ln in enumerate(U.wrap(d, 40)[:2]):
                    font.draw(surf, ln, r.x + 22, r.y + 19 + j * 9, WHITE)
        if self.buttons and self.rules:
            # full explanation of the hovered / focused rule (or the first)
            pick = self.buttons[0]
            for i, b in enumerate(self.buttons):
                if b.rect.collidepoint(*self.inp.mouse) or (self.menu.focus == i and self.inp.last_device != 'kb'):
                    pick = b
            y0 = self.buttons[-1].rect.bottom + 6
            for j, ln in enumerate(U.wrap(C.HOUSE_RULE_INFO[pick.data], 66)[:2]):
                font.draw(surf, ln, E.W / 2, y0 + j * 10, (220, 220, 230), align='center')
        self.b_back.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


class DeckPickState(Screen):
    """Pick n cards from the deck."""
    overlay = True

    def __init__(self, game, run, n, title, on_pick):
        super().__init__(game)
        self.run = run
        self.n = n
        self.title = title
        self.on_pick = on_pick
        self.sel = []
        self.cards = sorted(run.deck.cards, key=lambda c: ('SHDC'.index(c.suit), c.rank, c.wild))
        self.b_ok = U.Button((300, 240, 90, 20), 'CONFIRM', (40, 140, 90), enabled=False)
        self.b_back = U.Button((396, 240, 76, 20), 'CANCEL', (90, 50, 60), key='back')
        self.menu = U.Menu([self.b_ok, self.b_back])

    def rect(self, i):
        cols = 13
        return pygame.Rect(16 + (i % cols) * 35, 40 + (i // cols) * 46, 26, 34)

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.b_ok.enabled = len(self.sel) == self.n
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth)
        if hit is self.b_back:
            self.engine.pop()
            return
        if hit is self.b_ok:
            self.engine.pop()
            self.on_pick(list(self.sel))
            return
        if self.inp.mouse_clicked:
            for i, c in enumerate(self.cards):
                if self.rect(i).collidepoint(*self.inp.mouse):
                    if c in self.sel:
                        self.sel.remove(c)
                    else:
                        self.sel.append(c)
                        if len(self.sel) > self.n:
                            self.sel.pop(0)
                    self.sound('card', 0.6)

    def draw(self, surf):
        dim(surf, C.PICK_DIM)
        font = self.font
        font.draw(surf, f'{self.title} ({len(self.sel)}/{self.n})', E.W / 2, 18, C.GOLD_HI, scale=2, align='center')
        for i, c in enumerate(self.cards):
            r = self.rect(i)
            lift = 4 if c in self.sel else 0
            surf.blit(self.g.cards.face(c, 'm', glow=c in self.sel), (r.x, r.y - lift))
        self.menu.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


# ============================================================ endings
class BustState(Screen):
    def __init__(self, game, run, abandoned=False):
        super().__init__(game)
        self.run = run
        self.lost = int(run.chips)
        if not STORY.is_story(run):
            runsave.clear()             # story runs keep the save: RETRY CHAPTER or CONTINUE
        save = game.save
        save['runs'] += 1
        save['deepest'] = max(save['deepest'], run.floor)
        save.save()
        self.b_ok = U.Button((180, 230, 120, 24), 'BACK TO LOBBY', (70, 70, 96), key='confirm')
        self.b_retry = None
        if STORY.is_story(run):
            self.b_retry = U.Button((114, 230, 124, 24), 'RETRY CHAPTER', (200, 46, 66), shine=True)
            self.b_ok.rect.x = 244
            self.menu = U.Menu([self.b_retry, self.b_ok], default=0)
        else:
            self.menu = U.Menu([self.b_ok])
        self.fade = 0.0
        self.abandoned = abandoned

    def enter(self):
        self.engine.time_scale = 1.0
        self.stamps.add('BUST', E.W / 2, 50, (240, 60, 80), scale=6, hold=99)
        if not self.abandoned:
            self.sound('bust', 1.0)

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.fade = min(1.0, self.fade + rdt * 0.8)
        hit = self.menu.update(rdt, self.inp, self.parts, self.engine.synth) if self.fade > 0.6 else None
        if hit is not None and hit is self.b_retry:
            STORY.retry(self.g, self.run)
        elif hit is not None:
            self.engine.reset(LobbyState(self.g))

    def draw(self, surf):
        surf.fill((10, 6, 10))
        font = self.font
        run = self.run
        # Lucky slumps, visor drops
        k = min(1.0, self.t / 1.2)
        frame = self.g.sprites.look(self.run.skin)[0]['S']['hurt'][3 if k < 1 else 2]
        fw, fh = frame.get_size()
        img = pygame.transform.scale(frame, (fw * 3, int(fh * 3 * (1 - 0.25 * k))))
        img.set_alpha(int(255 * (1 - 0.5 * k)))
        surf.blit(img, (E.W // 2 - img.get_width() // 2, 160 - img.get_height()))
        font.draw(surf, f'THE HOUSE TAKES ~o{A.fmt(self.lost)}', E.W / 2, 96, (240, 120, 130), align='center')
        st = run.stats
        rows = [('FLOOR REACHED', run.floor), ('ENEMIES BEATEN', st['kills']), ('HANDS WON', st['hands_won']),
                ('BEST HAND', P.HAND_NAMES[st['best_hand']] if st['best_hand'] >= 0 else '-'),
                ('PEAK CHIPS', A.fmt(int(st['peak_chips']))), ('STREAK', f'X{run.streak:.1f}')]
        for i, (a, b) in enumerate(rows):
            font.draw(surf, a, 140, 168 + i * 10, (180, 180, 190))
            font.draw(surf, str(b), 340, 168 + i * 10, WHITE, align='right')
        if self.fade > 0.6:
            self.menu.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


class CashOutState(Screen):
    BEST_Y = 200            # where NEW HIGH SCORE! lands

    def __init__(self, game, run):
        super().__init__(game)
        self.run = run
        save = game.save
        self.banked = int(run.chips)
        runsave.clear()
        self.old = save['vault']
        self.vault = A.Tally(self.old, 2.2, lambda p, d: self.sound(f'tick{min(23, int(p * 23))}', 0.35))
        save['vault'] = self.old + self.banked
        save['runs'] += 1
        best = save['best']
        self.new_best = self.banked > best['chips']
        if self.new_best:
            save['best'] = {'chips': self.banked, 'floor': run.floor, 'mult': run.mult['label']}
        save.save()
        self.b_ok = U.Button((180, 234, 120, 24), 'BACK TO LOBBY', (40, 140, 90), key='confirm', shine=True)
        self.menu = U.Menu([self.b_ok])
        self.ready = False

    def enter(self):
        self.stamps.add('CASHED OUT', E.W / 2, 44, C.GOLD_HI, scale=4, hold=99)
        self.sound('cash', 1.0)
        self.tw.after(0.8, self._roll)

    def _roll(self):
        self.vault.set(self.old + self.banked)
        for i in range(40):
            self.parts.add(A.Particle(random.uniform(150, 330), 290, random.uniform(-30, 30),
                                      random.uniform(-360, -220), 1.0, C.GOLD, 2, 300, 0.0, None))

        def done():
            self.ready = True
            if self.new_best:
                self.stamps.add('NEW HIGH SCORE!', E.W / 2, self.BEST_Y, (255, 220, 120), scale=2, hold=99)
                self.parts.confetti(E.W / 2, 150, 80)
            self.sound('win', 1.0)
            self.engine.add_shake(4)
        self.tw.after(2.4, done)

    def update(self, dt, rdt):
        self.update_ui(rdt)
        self.g.felt_red.update(rdt, self.g.settings['bg_motion'])
        self.vault.update(rdt)
        if self.ready and self.menu.update(rdt, self.inp, self.parts, self.engine.synth):
            self.engine.reset(LobbyState(self.g))
        elif not self.ready and (self.inp.mouse_clicked or self.inp.pressed('confirm')):
            self.vault.roll_time = 0.3

    def draw(self, surf):
        self.g.felt_red.draw(surf)
        font = self.font
        run = self.run
        font.draw(surf, f'BANKED ~o{A.fmt(self.banked)} FROM FLOOR {run.floor}', E.W / 2, 80, WHITE, align='center')
        U.panel(surf, (110, 100, 260, 70))
        font.draw(surf, 'THE VAULT', E.W / 2, 108, (200, 200, 210), align='center')
        jx, jy = self.vault.jitter()
        img = font.render(f'~o{A.fmt(self.vault.value)}', C.GOLD_HI, scale=4)
        k = self.vault.scale
        if k != 1:
            img = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k)))
        surf.blit(img, (E.W // 2 - img.get_width() // 2 + jx, 140 - img.get_height() // 2 + jy))
        lucky = self.g.sprites.look(run.skin)[0]['S']['idle'][int(self.t * 3) % 2]
        blit_lucky(surf, self.g.sprites.dressed(lucky, self.g.save['worn']), 56, 228, 2)
        font.draw(surf, f'X{run.streak:.1f} STREAK  -  {run.stats["kills"]} KILLS  -  '
                        f'{run.stats["hands_won"]} HANDS WON', E.W / 2, 178, (220, 220, 230), align='center')
        if self.ready:
            self.menu.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


FULL_GAME = [
    f'ENDLESS RUNS: {len(C.FLOORS)} FLOORS AND {len(C.BOSSES)} BOSSES',
    'STORY MODE: TAKE DOWN THE HOUSE, 11 ENDINGS',
    f'{len(C.HOUSE_RULES)} HOUSE RULES, CARD ENHANCEMENTS, {len(C.SKINS)} SKINS',
]


class DemoEndState(CashOutState):
    """The end of the demo: its round is played, so the run cashes out
    (chips go to the Vault as usual) and the screen says what the full game adds."""
    BEST_Y = 66

    def enter(self):
        self.stamps.add('DEMO COMPLETE', E.W / 2, 40, C.GOLD_HI, scale=3, hold=99)
        self.sound('cash', 1.0)
        self.tw.after(0.8, self._roll)

    def draw(self, surf):
        super().draw(surf)
        font = self.font
        font.draw(surf, 'THANKS FOR PLAYING! THE FULL GAME HAS:', E.W / 2, 192, C.GOLD_HI, align='center')
        for i, line in enumerate(FULL_GAME):
            font.draw(surf, line, E.W / 2, 203 + i * 9, (220, 220, 230), align='center')


class DemoLockState(Screen):
    """STORY MODE in the demo: what it is, and that it comes with the full game."""
    overlay = True

    def __init__(self, game):
        super().__init__(game)
        self.b_back = U.Button((190, 214, 100, 20), 'BACK', (70, 70, 96), key='back')
        self.menu = U.Menu([self.b_back], default=0)

    def update(self, dt, rdt):
        self.update_ui(rdt)
        if self.menu.update(rdt, self.inp, self.parts, self.engine.synth) or self.inp.pressed('confirm'):
            self.engine.pop()

    def draw(self, surf):
        dim(surf, 200)
        font = self.font
        U.panel(surf, (90, 40, 300, 202))
        font.draw(surf, 'STORY MODE', E.W / 2, 52, (190, 140, 255), scale=2, align='center')
        font.draw(surf, 'IN THE FULL GAME', E.W / 2, 70, C.GOLD_HI, align='center')
        text = ("POPS, THE DINER OWNER WHO TOOK LUCKY IN, BET HIS DINER AGAINST THE HOUSE AND LOST. "
                "NOW HE IS A CARD IN ITS DECK. FIGHT DOWN FIVE FLOORS, FREE THE REGULARS OR SELL THEM "
                "OUT, AND FIND OUT WHO REALLY RUNS THE CASINO. YOUR CHOICES PICK ONE OF 11 ENDINGS.")
        for i, line in enumerate(U.wrap(text, 44)):
            font.draw(surf, line, 104, 90 + i * 11, (225, 225, 230))
        font.draw(surf, 'THIS DEMO: THE TUTORIAL AND ONE ROUND', E.W / 2, 178, (150, 230, 170), align='center')
        font.draw(surf, 'AGAINST THE HOUSE', E.W / 2, 189, (150, 230, 170), align='center')
        self.b_back.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)
