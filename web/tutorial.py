"""The tutorial: one real round, coached step by step, then the Cashier.

A Coach rides along on the engine (engine.overlays). Each step can wait for a
moment in the round, show tip pages that pause the game (TipState), and then ask
the player to do something, ticking it off when they have. Lucky can't lose
hearts in the tutorial (RoundState.on_player_hit checks run.mode), and the run
ends at the first Cashier (CageState), so nothing is banked.
"""
import math

import pygame

import content as C
import engine as E
import ui as U
from states import Screen

INK = (10, 8, 14)
TEXT = (235, 230, 220)
GOLD = (255, 226, 140)
GREEN = (140, 255, 170)
SEED = 2718                     # the tutorial deals the same hand every time
MOVE_GOAL = 4.0                 # tiles to walk
KILL_GOAL = 3                   # kills with the first card
BOX_CHARS = 34                  # the coach box wraps at this many characters
BOX_BOTTOM = E.H - 36           # and sits this high, above the bottom HUD
TIP_TOP = 86                    # tip pages start below the top HUD


def _state(g, name):
    for st in reversed(g.engine.stack):
        if type(st).__name__ == name:
            return st
    return None


def _top(g):
    return type(g.engine.state).__name__ if g.engine.state else ''


# ------------------------------------------------------------------ steps
# Each step: 'when' (wait until true), 'tip' (pages shown, game paused),
# 'do' (what to do now) and 'done' (true when they've done it), 'enter' (setup).
def steps():
    return [
        dict(when=lambda c: _top(c.g) == 'PreflopState',
             tip=[('WELCOME TO THE HOUSE',
                   "EVERY ROUND IS A HAND OF TEXAS HOLD'EM AGAINST THE HOUSE, PLAYED WHILE A SWARM "
                   "ATTACKS YOU. THIS TUTORIAL PLAYS ONE ROUND WITH YOU. YOU CAN'T LOSE HEARTS HERE."),
                  ('YOUR HOLE CARDS',
                   'THE TWO CARDS AT THE BOTTOM ARE YOUR HOLE CARDS. THEY ARE YOUR HAND, AND THEY ARE '
                   'ALSO YOUR WEAPONS.'),
                  ('THE ANTE',
                   'FIRST YOU PAY TO PLAY THE HAND. CHECK IS THE SAFE ANTE. BET AND SHOVE COST MORE AND '
                   'HEAT UP THE SWARM, BUT THE POT GROWS WITH THEM.')],
             do='PICK CHECK TO START THE ROUND', show=('PreflopState',),
             point=lambda st: [st.buttons[0].rect] if not getattr(st, 'wild_pick', None) else
             [b.rect for b in st.suit_buttons],
             done=lambda c: _top(c.g) == 'RoundState' and c.rs and c.rs.phase == 'fight'),
        dict(enter=lambda c: c.mark_pos(),
             do='MOVE WITH W A S D',
             done=lambda c: c.walked() >= MOVE_GOAL, progress=lambda c: c.walked() / MOVE_GOAL),
        dict(enter=lambda c: c.mark_kills(),
             do='AIM WITH THE MOUSE. HOLD LEFT CLICK (OR X) TO FIRE',
             done=lambda c: c.kills() >= KILL_GOAL, progress=lambda c: c.kills() / KILL_GOAL),
        dict(tip=[('SUIT AND RANK',
                   'SUIT SETS THE MOVE, RANK SETS THE POWER.  ~s SLASH  ~h SHOT  ~d SHOCKWAVE  '
                   '~c DASH-STRIKE.  A HIGH CARD HITS HARDER THAN A LOW ONE.')],
             enter=lambda c: c.mark_slot(),
             do='PRESS Z OR C TO SWITCH TO YOUR OTHER CARD (RIGHT CLICK WORKS TOO)',
             done=lambda c: c.slot_changed()),
        dict(tip=[('KILLS DEAL THE BOARD',
                   'EVERY KILL FILLS THE DEAL METER. WHEN IT FILLS, THE NEXT BOARD CARDS LAND: THE FLOP '
                   '(3 CARDS), THEN THE TURN, THEN THE RIVER. SWITCHING CARDS BETWEEN HITS BUILDS COMBOS.')],
             do='KEEP FIGHTING TO DEAL THE FLOP',
             done=lambda c: c.rs and (c.rs.street >= 1 or _top(c.g) == 'BetWindowState'),
             progress=lambda c: c.rs.meter_frac() if c.rs and hasattr(c.rs, 'meter_frac') else None),
        dict(when=lambda c: _top(c.g) == 'BetWindowState',
             tip=[('THE BETTING WINDOW',
                   'AFTER EACH STREET, TIME SLOWS AND YOU BET.  Z CHECKS (FREE).  C RAISES: MORE CHIPS IN, '
                   'A BIGGER PAYOUT, AND THE HOUSE MAY FOLD A WEAK HAND.  HOLD G TO FOLD AND LOSE ONLY '
                   'WHAT YOU PUT IN.'),
                  ('READING THE WINDOW',
                   'THE WINDOW SHOWS YOUR HAND AND YOUR OUTS: CARDS STILL TO COME THAT WOULD IMPROVE IT. '
                   'CHASE GOOD ODDS, FOLD BAD ONES.')],
             do='CHECK (Z) OR RAISE (C)', show=('BetWindowState',),
             point=lambda st: [st.b_check.rect, st.b_raise.rect],
             done=lambda c: _state(c.g, 'BetWindowState') is None),
        dict(tip=[('BOARD UPGRADES',
                   'BOARD CARDS THAT MATCH YOUR HOLE CARDS BY SUIT OR RANK UPGRADE YOUR WEAPONS.'),
                  ('ARMOR',
                   'THE BLUE PLATES ARE ARMOR. THEY SOAK HITS BEFORE YOUR HEARTS, AND RELOAD AFTER 7 '
                   'SECONDS WITHOUT GETTING HIT.')],
             enter=lambda c: c.clear_keys(),
             do='PRESS SPACE TO JUMP (CLEARS A BLOCK, DODGES SHOCKWAVES)',
             done=lambda c: c.keys.get('jump')),
        dict(do='PRESS SHIFT TO DODGE ROLL',
             done=lambda c: c.keys.get('dodge')),
        dict(enter=lambda c: c.fill_slowroll(),
             do='YOUR SLOW ROLL IS CHARGED. PRESS Q',
             done=lambda c: _state(c.g, 'SlowRollState') is not None),
        dict(tip=[('SLOW ROLL',
                   'TIME CRAWLS. PRESS 1 TO 4 TO PICK CARDS AND CHAIN POKER HANDS FOR BIG DAMAGE. KILLS '
                   'CHARGE THE NEXT ONE.')],
             do='CHAIN A HAND WITH 1-4, OR PRESS Q TO END IT', show=('SlowRollState',), point=lambda st: [],
             done=lambda c: _state(c.g, 'SlowRollState') is None),
        dict(do='KEEP FIGHTING TO DEAL THE TURN AND THE RIVER',
             done=lambda c: c.rs and c.rs.street >= 3,
             progress=lambda c: c.rs.meter_frac() if c.rs and hasattr(c.rs, 'meter_frac') else None),
        dict(when=lambda c: _top(c.g) == 'RoundState',
             tip=[('THE RIVER',
                   'ALL FIVE BOARD CARDS ARE OUT. IF YOU EVER HOLD NOTHING AT THE RIVER, PRESS R IN ITS '
                   'BETTING WINDOW TO REDRAW THE BOARD. EARLIER IN A ROUND, R REDRAWS YOUR HOLE CARDS. '
                   'BOTH COST CHIPS.'),
                  ('THE FINAL SURGE',
                   'NOW SURVIVE THE LAST WAVE. WHEN IT ENDS, IT IS SHOWDOWN.')],
             do='SURVIVE THE FINAL SURGE',
             done=lambda c: _state(c.g, 'ShowdownState') is not None or _top(c.g) == 'CageState'),
        dict(when=lambda c: _state(c.g, 'ShowdownState') is not None,
             tip=[('SHOWDOWN',
                   "YOUR BEST FIVE CARDS AGAINST THE HOUSE'S. WIN, AND THE HAND PAYS CHIPS X MULT: CHIPS "
                   'FROM YOUR STAKE, MULT FROM YOUR HAND (PAIR 1, TRIPS TO FLUSH 2, FULL HOUSE AND UP 4).'),
                  ('THE STREAK',
                   'EVERY WIN RAISES YOUR STREAK, AND THE STREAK MULTIPLIES EVERY CHIP YOU WIN. LOSE A '
                   'HAND AND IT RESETS.')],
             done=lambda c: _top(c.g) == 'CageState'),
        dict(when=lambda c: _top(c.g) == 'CageState',
             tip=[('THE CASHIER',
                   'BETWEEN ROUNDS YOU STOP AT THE CASHIER. SPEND CHIPS IN ITS SHOP ON ' +
                   ('NEW CARDS FOR YOUR DECK, OR A HEART BACK.' if C.DEMO else
                    'NEW CARDS AND HOUSE RULES THAT CHANGE HOW YOU PLAY.')),
                  ('GOING DEEPER',
                   ('IN THE FULL GAME THE ROUNDS KEEP COMING. ' if C.DEMO else '') +
                   'EVERY FOURTH ROUND IS A BOSS. BEAT IT TO GO DOWN A FLOOR, WHERE THE SWARM IS TOUGHER '
                   'AND THE PAYOUTS BIGGER.'),
                  ('CASH OUT OR BUST',
                   'CASH OUT ANY TIME TO BANK YOUR CHIPS IN THE VAULT. ' +
                   ('' if C.DEMO else 'THE VAULT BUYS SKINS IN THE SHOP. ') +
                   'RUN OUT OF HEARTS AND YOU BUST: THE RUN AND ITS CHIPS ARE GONE.')],
             finish=True),
    ]


# ------------------------------------------------------------------ coach
class Coach:
    def __init__(self, g):
        self.g = g
        self.steps = steps()
        self.i = 0
        self.phase = 'wait'          # wait -> tip -> do -> next step
        self.t = 0.0
        self.done_t = 0.0
        self.keys = {}
        self.base_kills = 0
        self.pos = None
        self.dist = 0.0
        self.slot = None
        self.rs = None

    # -- helpers the steps use
    def mark_pos(self):
        self.dist = 0.0
        self.pos = None

    def walked(self):
        return self.dist

    def mark_kills(self):
        self.base_kills = self.rs.run.stats['kills'] if self.rs else 0

    def kills(self):
        return (self.rs.run.stats['kills'] - self.base_kills) if self.rs else 0

    def mark_slot(self):
        self.slot = self.rs.world.player.slot if self.rs else None

    def slot_changed(self):
        return self.rs is not None and self.rs.world.player.slot != self.slot

    def clear_keys(self):
        self.keys = {}

    def fill_slowroll(self):
        if self.rs:
            self.rs.slowroll = self.rs.slowroll_max()

    # -- loop
    @property
    def step(self):
        return self.steps[self.i] if self.i < len(self.steps) else None

    def update(self, rdt):
        g = self.g
        if not g.engine.stack or _state(g, 'LobbyState') or _state(g, 'BustState'):
            self.stop()
            return
        self.t += rdt
        self.rs = _state(g, 'RoundState')
        if self.rs is not None:
            self._track()
        if _top(g) in ('TipState', 'PauseState') or self.step is None:
            return
        self._catch_up()
        st = self.step
        if self.phase == 'wait':
            if st.get('when', lambda c: True)(self):
                if 'enter' in st:
                    st['enter'](self)
                if st.get('tip'):
                    self.phase = 'tip'
                    g.engine.push(TipState(g, st['tip'], self.i, len(self.steps), finish=st.get('finish')))
                else:
                    self.phase = 'do'
        elif self.phase == 'tip':
            self.phase = 'do'
            if 'enter' in st and st.get('tip'):
                st['enter'](self)        # set up again after the pause (positions, kills)
        elif self.phase == 'do':
            if 'done' not in st or st['done'](self):
                self.done_t += rdt
                if self.done_t >= 0.5:   # a beat to see the tick before the next step
                    self.done_t = 0.0
                    self.i += 1
                    self.phase = 'wait'
                    if g.engine.synth.ok:
                        g.engine.synth.play('shine', 0.5)

    def _catch_up(self):
        """If the round has already reached the showdown or the Cage, skip the
        lessons it raced past and pick up at the matching step."""
        if self.phase == 'tip':
            return
        g = self.g
        for want, name in (('CageState', 'THE CASHIER'), ('ShowdownState', 'SHOWDOWN')):
            if _state(g, want) is None:
                continue
            j = next(k for k, s in enumerate(self.steps) if s.get('tip') and s['tip'][0][0] == name)
            if self.i < j:
                self.i, self.phase, self.done_t = j, 'wait', 0.0
            return

    def _track(self):
        inp = self.g.engine.input
        if _top(self.g) == 'RoundState':
            for k in ('jump', 'dodge'):
                if inp.pressed(k):
                    self.keys[k] = True
        p = self.rs.world.player.body
        if self.pos is not None:
            self.dist += math.hypot(p.x - self.pos[0], p.y - self.pos[1])
        self.pos = (p.x, p.y)

    def stop(self):
        if self in self.g.engine.overlays:
            self.g.engine.overlays.remove(self)

    def draw(self, surf):
        st = self.step
        if st is None or self.phase != 'do' or not st.get('do'):
            return
        if _top(self.g) not in st.get('show', ('RoundState',)):
            return
        if 'point' in st:
            # over another screen's own buttons: outline what to press, no box on top of it
            for r in st['point'](self.g.engine.state):
                k = int(abs(math.sin(self.t * 5)) * 2)
                pygame.draw.rect(surf, GOLD, r.inflate(4 + k * 2, 4 + k * 2), 1)
            return
        font = self.g.engine.font
        done = 'done' in st and st['done'](self)
        lines = U.wrap(('OK! ' if done else '') + st['do'], BOX_CHARS)
        w = max(150, max(font.width(ln) for ln in lines) + 20)
        h = 14 + len(lines) * 10 + 4
        r = pygame.Rect(0, 0, w, h)
        r.midbottom = (E.W // 2, BOX_BOTTOM)     # above the hand readout, clear of the top HUD
        U.panel(surf, r, alpha=225)
        font.draw(surf, f'TUTORIAL {self.i + 1}/{len(self.steps)}', r.centerx, r.y + 4, (170, 160, 190),
                  align='center')
        col = GREEN if done else TEXT
        bob = 0 if done else int(math.sin(self.t * 6) * 1)
        for j, ln in enumerate(lines):
            font.draw(surf, ln, r.centerx, r.y + 14 + j * 10 + bob, col, align='center')
        prog = st.get('progress')
        if prog and not done:
            k = prog(self)
            if k is not None:
                k = max(0.0, min(1.0, k))
                surf.fill(INK, (r.x + 6, r.bottom - 4, r.w - 12, 2))
                surf.fill(GREEN, (r.x + 6, r.bottom - 4, int((r.w - 12) * k), 2))


# ------------------------------------------------------------------ tips
class TipState(Screen):
    """Tip pages over the paused game. ENTER, SPACE or a click turns the page.
    The last tutorial step ends on a page with two choices."""
    overlay = True

    def __init__(self, g, pages, step, steps_total, finish=False):
        super().__init__(g)
        self.pages = pages
        self.page = 0
        self.page_t = 0.0
        self.step = step
        self.total = steps_total
        self.finish = finish
        by = TIP_TOP + 156 - 30
        self.b_next = U.Button((E.W // 2 - 50, by, 100, 20), 'NEXT', (40, 140, 90), key='confirm', shine=True)
        self.b_real = U.Button((E.W // 2 - 154, by, 150, 22), 'START A REAL RUN', (200, 46, 66), shine=True)
        self.b_lobby = U.Button((E.W // 2 + 4, by, 150, 22), 'BACK TO THE LOBBY', (70, 70, 96))
        self.menu = U.Menu([self.b_next], default=0)

    def last(self):
        return self.page == len(self.pages) - 1

    def update(self, dt, rdt):
        self.update_ui(rdt)
        inp = self.engine.input
        if self.finish and self.last():
            if self.menu.buttons[0] is self.b_next:
                self.menu = U.Menu([self.b_real, self.b_lobby], default=0)
            hit = self.menu.update(rdt, inp, None, self.engine.synth)
            if hit is self.b_real:
                self._complete()
                self.g.start_run(0)
            elif hit is self.b_lobby:
                self._complete()
                from states import LobbyState
                self.engine.reset(LobbyState(self.g))
            return
        self.b_next.label = 'GOT IT' if self.last() else 'NEXT'
        hit = self.menu.update(rdt, inp, None, self.engine.synth)
        if hit is self.b_next or inp.pressed('jump') and self.t > self.page_t + 0.3:
            self.page_t = self.t
            if self.last():
                self.engine.pop()
            else:
                self.page += 1
                if self.engine.synth.ok:
                    self.engine.synth.play('flip', 0.6)

    def _complete(self):
        save = self.g.save
        save['tutorial_done'] = True
        save.save()
        self.engine.overlays[:] = [o for o in self.engine.overlays if not isinstance(o, Coach)]

    def draw(self, surf):
        dim = pygame.Surface((E.W, E.H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 200))
        surf.blit(dim, (0, 0))
        font = self.engine.font
        head, body = self.pages[self.page]
        r = pygame.Rect(60, TIP_TOP, E.W - 120, 156)     # below the top HUD (it ends at y 80)
        U.panel(surf, r)
        font.draw(surf, f'TUTORIAL {self.step + 1}/{self.total}', r.x + 8, r.y + 6, (170, 160, 190))
        if len(self.pages) > 1:
            font.draw(surf, f'{self.page + 1}/{len(self.pages)}', r.right - 8, r.y + 6, (170, 160, 190),
                      align='right')
        font.draw(surf, head, r.centerx, r.y + 20, GOLD, scale=2, align='center')
        for j, line in enumerate(U.wrap(body, 54)):
            font.draw(surf, line, r.x + 14, r.y + 46 + j * 11, TEXT)
        if self.finish and self.last():
            font.draw(surf, 'THAT IS EVERYTHING. GOOD LUCK, LUCKY.', r.centerx, r.bottom - 44, GREEN,
                      align='center')
            self.b_real.draw(surf, font)
            self.b_lobby.draw(surf, font)
        else:
            self.b_next.draw(surf, font)
        self.draw_ui(surf)
        self.draw_cursor(surf)


def start(g):
    """Begin the tutorial: a fixed hand at the easiest stakes, with the coach on."""
    from states import Run, RoundState
    run = Run(g, 0, SEED)
    run.mode = 'tutorial'
    g.engine.overlays[:] = [o for o in g.engine.overlays if not isinstance(o, Coach)]
    g.engine.overlays.append(Coach(g))
    g.engine.reset(RoundState(g, run))
