"""story.py - story mode: the Ledger, the cutscene player and the flow.

The script lives in story/scenes.json (built from story/script.md by
tools/story_script.py). This module decides when each scene plays, what each
choice does to the run, and which ending the player earned.

Flow of a story run (floors are chapters):
    prologue -> floor 1 ... floor 5 -> Vincent's fate -> the deed -> an ending
Each floor: a title card at the start, the chapter's scene before the boss
(or at the start, for arrival scenes), the chapter's scene after the boss,
then Dot's scene in the Cage. Busting retries the chapter from where it
began; busting in the finale is The House Always Wins.
"""
import copy
import json
import os

import pygame

import animations as A
import content as C
import engine as E
import ui as U

HERE = os.path.dirname(os.path.abspath(__file__))
_DATA = None

FRIENDS = ('lefty', 'rouge', 'deuce', 'dot')     # one Ledger choice per chapter, in order
ARRIVAL_FLOORS = (1, 3)        # these chapters' "pre" scene plays when the floor starts
NIGHT = ('diner_rain', 'casino_street', 'service_alley')
ENDING_TITLES = {
    'walk_away': 'WALK AWAY', 'house_always_wins': 'THE HOUSE ALWAYS WINS', 'vigs_cat': "THE VIG'S CAT",
    'last_laugh': 'LAST LAUGH', 'fair_game': 'FAIR GAME', 'kingpin': 'KINGPIN', 'empty_house': 'EMPTY HOUSE',
    'ashes': 'ASHES', 'clean_sweep': 'CLEAN SWEEP', 'fair_and_square': 'FAIR AND SQUARE',
    'double_or_nothing': 'DOUBLE OR NOTHING',
}
ENDINGS = list(ENDING_TITLES)


def data():
    global _DATA
    if _DATA is None:
        with open(os.path.join(HERE, 'story', 'scenes.json')) as fh:
            _DATA = json.load(fh)
    return _DATA


def scene(sid):
    return data()['scenes'].get(sid, [])


# ================================================================ the Ledger
def new_story():
    return {'flags': {}, 'played': [], 'checkpoint': None, 'pending_rule': False}


def is_story(run):
    return getattr(run, 'mode', 'endless') == 'story'


def markers(story):
    return sum(1 for f in FRIENDS if story['flags'].get(f) == 'marker')


def chips_taken(story):
    return sum(1 for f in FRIENDS if story['flags'].get(f) == 'chip')


def check(cond, run):
    """Conditions used by scenes.json: 'chapter<4', 'markers>=3', 'ally:dot', 'fate=spare'."""
    st = run.story
    if cond.startswith('ally:'):
        return st['flags'].get(cond[5:]) == 'marker'
    for op in ('>=', '<=', '<', '>', '='):
        if op in cond:
            k, v = cond.split(op, 1)
            break
    else:
        return bool(st['flags'].get(cond))
    if k in ('chapter', 'markers', 'chips'):
        have = {'chapter': run.floor, 'markers': markers(st), 'chips': chips_taken(st)}[k]
        v = int(v)
        return {'>=': have >= v, '<=': have <= v, '<': have < v, '>': have > v, '=': have == v}[op]
    return st['flags'].get(k) == v


def pick_ending(deed, n_markers):
    """The deed choice plus the Ledger picks the ending (pure; tested in tests/)."""
    backed = n_markers >= 3
    return {
        'give': 'fair_game' if backed else 'last_laugh',
        'keep': 'empty_house' if backed else 'kingpin',
        'burn': 'clean_sweep' if backed else 'ashes',
        'bet': 'double_or_nothing' if backed else 'fair_and_square',
    }[deed]


def apply_choice(g, run, key, value):
    """What a choice does to the run, beyond writing it in the Ledger."""
    run.story['flags'][key] = value
    if key == 'lefty' and value == 'chip':
        run.chips += 500
    elif key == 'deuce' and value == 'chip':
        run.story['pending_rule'] = True          # picked at the next Cage
    g.engine.synth.play('chip' if value == 'chip' else 'shine', 0.6) if g.engine.synth.ok else None


# ---------------------------------------------------------------- hooks the game calls
def boss_hp_mult(run):
    if not is_story(run):
        return 1.0
    f = run.story['flags']
    if run.floor == 2 and f.get('rouge') == 'chip':
        return 0.75                                # Rouge rigged her own wheel
    if run.floor == 5 and f.get('lefty') == 'marker':
        return 0.8                                 # Lefty jams the House's reels
    return 1.0


def finale(run):
    return is_story(run) and run.floor == 5


def rigged_upcard(run):
    """In the finale Vincent hides the House's upcard, unless Dot is helping."""
    return finale(run) and run.story['flags'].get('dot') != 'marker'


def free_redraw(run):
    return finale(run) and run.story['flags'].get('deuce') == 'marker'


def on_boss_fight(rs):
    """Called when a story boss round's fight starts."""
    run = rs.run
    if not finale(run):
        return
    f = run.story['flags']
    if f.get('rouge') == 'marker':
        rs.slowroll = rs.slowroll_max()
        rs.stamp_small("ROUGE'S MAP: SLOW ROLL READY", (240, 120, 150))
    if f.get('dot') == 'marker':
        rs.reveal_house(9999)


def shop_mult(run):
    return 0.5 if is_story(run) and run.story['flags'].get('dot') == 'chip' else 1.0


# ================================================================ flow
def start(g, seed=None):
    from states import Run
    run = Run(g, 0, seed)
    run.mode = 'story'
    run.story = new_story()
    play(g, run, scene('prologue'), lambda: to_round(g, run))


def play(g, run, beats, then, key=None):
    if key:
        run.story['played'].append(key)
    g.engine.reset(CutsceneState(g, run, beats, then))


def _strip_title(beats):
    return [b for b in beats if 'title' not in b]


def to_round(g, run):
    """Go to the next round, playing whatever scene is due first."""
    from states import RoundState
    st = run.story
    fl = run.floor
    go = lambda: g.engine.reset(RoundState(g, run))       # noqa: E731
    if run.round == 0 and f'start{fl}' not in st['played']:
        checkpoint(run)
        beats = [{'title': f'title_chapter_{fl}'}]
        if fl in ARRIVAL_FLOORS:
            beats = scene(f'ch{fl}_pre')
        play(g, run, beats, go, key=f'start{fl}')
        return
    if run.round >= 3 and f'boss{fl}' not in st['played']:
        if fl == 5:
            beats = _strip_title(scene('ch5'))
            if chips_taken(st) == 4:
                beats += scene('offer')
            beats += scene('finale')
        elif fl not in ARRIVAL_FLOORS:
            beats = _strip_title(scene(f'ch{fl}_pre'))
        else:
            beats = []
        if beats:
            play(g, run, beats, go, key=f'boss{fl}')
            return
    go()


def after_boss(g, run):
    """From RoundState.finish() after a story boss: the chapter's closing scene."""
    from states import CageState
    if run.floor >= 5:
        play(g, run, scene('fate') + scene('deed'), lambda: None)
        return
    play(g, run, scene(f'ch{run.floor}_post'), lambda: g.engine.reset(CageState(g, run)))


def on_cage(cage):
    """CageState.enter(): Dot's scene, then any reward picked in the Cage."""
    g, run = cage.g, cage.run
    if cage.between:
        return
    key = f'cage{run.floor}'
    if key not in run.story['played'] and scene(f'cage_{run.floor}'):
        run.story['played'].append(key)
        g.engine.push(CutsceneState(g, run, scene(f'cage_{run.floor}'), lambda: g.engine.pop(), overlay=True))
    if run.story['pending_rule']:
        run.story['pending_rule'] = False
        legend = [r for r in C.HOUSE_RULES if C.rule_rarity(r) == 'legendary' and r not in run.rules]
        if legend:
            from states import PickState
            opts = run.rng.sample(legend, min(3, len(legend)))

            def chose(r):
                run.rules.append(r)
            g.engine.push(PickState(g, "DEUCE'S BOUNTY: A LEGENDARY RULE", rules=opts, on_pick=chose))


def cash_out(g, run):
    from states import CashOutState
    ending(g, run, 'walk_away', after=lambda: g.engine.reset(CashOutState(g, run)))


def checkpoint(run):
    run.story['checkpoint'] = {
        'deck': copy.deepcopy(run.deck), 'chips': run.chips, 'rules': list(run.rules), 'pips': run.pips,
        'max_pips': run.max_pips, 'streak': run.streak, 'lives': run.lives, 'kills': dict(run.kills),
        'flags': dict(run.story['flags']), 'played': list(run.story['played']),
    }


def retry(g, run):
    cp = run.story['checkpoint']
    if cp:
        run.deck = copy.deepcopy(cp['deck'])
        run.chips, run.rules, run.pips = cp['chips'], list(cp['rules']), max(1, cp['pips'])
        run.max_pips, run.streak, run.lives, run.kills = cp['max_pips'], cp['streak'], cp['lives'], dict(cp['kills'])
        run.story['flags'] = dict(cp['flags'])
        run.story['played'] = list(cp['played']) + [f'start{run.floor}']
    run.round = 0
    to_round(g, run)


def ending(g, run, key, after=None):
    """Play an ending, its epilogue cards and title, then record it."""
    from states import LobbyState
    if key.startswith('deed:'):
        key = pick_ending(key[5:], markers(run.story))
    beats = list(scene(f'ending_{key}'))
    if key != 'house_always_wins':
        for i, who in enumerate(FRIENDS):
            v = run.story['flags'].get(who)
            if v:
                beats.append({'card': f'epilogue_{who}_{"saved" if v == "marker" else "sold"}'})
        beats.append({'card': 'epilogue_final'})
    beats.append({'title': f'title_ending_{key}'})

    def done():
        save = g.save
        old = save['story']
        save['story'] = {'endings': list(old['endings']) + ([key] if key not in old['endings'] else []),
                         'furthest': max(old['furthest'], run.floor)}
        if key not in ('walk_away', 'house_always_wins'):
            save['vault'] += int(run.chips)                # finishing the story banks the run
        save.save()
        if key != 'house_always_wins':                     # a finale bust can still RETRY CHAPTER
            import runsave
            runsave.clear()
        if after:
            after()
        else:
            g.engine.reset(LobbyState(g))
    play(g, run, beats, done, key='ending')


# ================================================================ cutscene viewer
def gallery_entries():
    """(label, scene id) for every scene in story order, then the epilogue cards."""
    out = []
    for sid in data()['scenes']:
        if sid == 'prologue':
            label = 'PROLOGUE'
        elif sid.startswith('ending_'):
            label = ENDING_TITLES.get(sid[7:], sid[7:].upper())
        elif sid.startswith('ch') and '_' in sid:
            n, part = sid[2:].split('_', 1)
            label = f'CHAPTER {n} ' + {'pre': 'START', 'post': 'END'}.get(part, part.upper())
        elif sid.startswith('cage_'):
            label = f'CHAPTER {sid[5:]} CAGE'
        elif sid.startswith('ch'):
            label = f'CHAPTER {sid[2:]}'
        else:
            label = {'offer': 'THE OFFER', 'deed': 'THE DEED'}.get(sid, sid.upper())
        out.append((label, sid))
    out.append(('EPILOGUE CARDS', 'cards'))
    return out


def gallery_floor(sid):
    """The chapter a scene belongs to, so its 'chapter<4' style checks read right."""
    for part in sid.replace('_', ' ').replace('ch', ' ').split():
        if part.isdigit():
            return int(part)
    return 1 if sid == 'prologue' else 5


def gallery_play_all(g, back, start=0, fast=False):
    """Play every viewer entry from `start` to the end, one after another."""
    entries = gallery_entries()

    def step(i):
        if i >= len(entries):
            back(len(entries) - 1)
            return
        gallery_play(g, entries[i][1], lambda: step(i + 1), fast=fast, label=f'{i + 1}/{len(entries)} {entries[i][0]}')
    step(start)


def gallery_play(g, sid, back, fast=False, label=None):
    """Play one scene on a throwaway story run, then call back(). Saves nothing."""
    from states import Run
    run = Run(g, 0, 1)
    run.mode = 'story'
    run.story = new_story()
    names = {s: l for l, s in gallery_entries()}
    run.story['gallery'] = label or names.get(sid, sid.upper())     # also the test bar's title
    run.story['fast'] = fast
    run.floor = gallery_floor(sid)
    if sid == 'cards':
        beats = [{'card': f'epilogue_{who}_{v}'} for who in FRIENDS for v in ('saved', 'sold')]
        beats.append({'card': 'epilogue_final'})
    else:
        beats = list(scene(sid))
        if sid.startswith('ending_'):
            key = sid[7:]
            if key != 'house_always_wins':
                beats.append({'card': 'epilogue_final'})
            beats.append({'title': f'title_ending_{key}'})
    g.engine.reset(CutsceneState(g, run, beats, back))


# ================================================================ staging
# Who stands on which tile in each background. Slots are floor tiles, in the
# order people walk on; the first is Lucky's. 'cast' is who is there when the
# background comes up; people who speak walk on into the next free slot.
STAGE = {
    'diner_rain': dict(slots=[(6, 6), (8, 6), (4, 7), (10, 7)], cast=['lucky']),
    'diner_sunrise': dict(slots=[(6, 6), (8, 6), (4, 7), (10, 7)], cast=['lucky']),
    'diner_inside': dict(slots=[(7, 6), (9, 6), (6, 8), (10, 5), (8, 8)], cast=['lucky', 'pops']),
    'casino_street': dict(slots=[(8, 5), (6, 5), (10, 5), (12, 6)], cast=['lucky']),
    'vig_and_cat': dict(slots=[(9, 5), (8, 5), (6, 5), (12, 6)], cast=['vig', 'lucky']),
    'high_stakes_table': dict(slots=[(7, 10), (9, 9), (5, 10), (10, 8), (6, 11)], cast=['lucky']),
    'house_awake': dict(slots=[(7, 10), (9, 9), (5, 10), (10, 8)], cast=['lucky', 'pops', 'vig']),
    'casino_collapse': dict(slots=[(7, 10), (9, 9), (5, 10), (10, 8), (6, 11)], cast=['lucky']),
    'casino_burning': dict(slots=[(7, 10), (9, 9), (5, 10), (10, 8), (6, 11)], cast=['lucky']),
    'service_alley': dict(slots=[(5, 9), (4, 8), (6, 10)], cast=['lucky']),
    'cage_window': dict(slots=[(7, 4), (5, 5), (9, 5)], cast=['lucky'], hide=['dot']),
    'vig_office': dict(slots=[(7, 4), (6, 7), (8, 6), (5, 7)], cast=['vig']),
    'vault_deed': dict(slots=[(7, 8), (9, 6), (5, 7), (10, 9), (4, 9)], cast=['lucky']),
    'flashback_casino': dict(slots=[(6, 9), (9, 9)], cast=['young_pops', 'young_vincent'], hide=['vig', 'lucky']),
    'throne_room': dict(slots=[(7, 8), (5, 9), (9, 9), (11, 8)], cast=['lucky']),
    'empty_casino': dict(slots=[(7, 8), (5, 9), (9, 9), (11, 8)], cast=['lucky']),
    'fair_casino': dict(slots=[(8, 6), (7, 9), (5, 8), (10, 6), (9, 8)], cast=['lucky', 'pops']),
}
STAGED = ('lucky', 'pops', 'vig', 'dot', 'lefty', 'rouge', 'ace', 'deuce', 'mr21', 'young_pops', 'young_vincent',
          'gambler_a')
ACTOR = {'pops': 'pops', 'vig': 'vincent', 'dot': 'dot', 'young_pops': 'young_pops', 'young_vincent': 'young_vincent',
         'gambler_a': 'gambler_a'}
BOSS_PROP = {'lefty': 'block_slot', 'rouge': 'block_spindle', 'ace': 'die', 'deuce': 'die', 'mr21': 'deck_box'}
# narration that sends someone off stage or brings them on
# the turning: a person flashes white and leaves a chip or a card on the floor (story/script.md explains it)
TURN_CUES = [('a flash, a whoosh', 'pops', 'card:card_small_joker'), ('lights flare white', 'gambler_a', 'prop:chip_stack'),
             ('a flash. vincent is gone', 'vig', 'card:card_small_two_clubs')]
TURN_TIME = 0.7
TYPE_SPEED = 70          # typewriter characters per second
LEDGER_GOLD = (255, 226, 140)
FAST_HOLD = 0.45         # viewer fast mode: seconds each line stays up
# cutscene camera: the dialogue box covers the bottom of the screen, so the cast is
# framed in the strip above it (see CutsceneState._frame)
VIEW_TOP, VIEW_BOTTOM = 12, 184
CAST_HEIGHT = 44         # a person (36 px) plus the speaker's arrow
CAM_PAN = 6.0            # how fast the zoomed camera pans to a new cast (per second)
BOX_TOP_PAD = 80         # most a 1x scene slides up (the box hides the gap it leaves)
LEDGER_HOLD = 1.6        # seconds 'THE LEDGER REMEMBERS' stays up after a choice
EXIT_CUES = [('cage window is empty', 'dot'),
             ('rolls away', 'lefty'), ('walks out without a word', 'dot'), ('tumbles off', 'deuce'),
             ("gauntlet closes over deuce", 'deuce'), ('takes off his apron', None)]
ENTER_CUES = [('vincent walks out', 'vig'), ('pops is a man again', 'pops'), ('a white limo', 'vig'),
              ('a man in a rumpled suit', 'gambler_a')]


def room_slots(meta, n=6):
    """Walkable tiles near the middle of a real arena, for room: backgrounds.
    Returns (x, y, z) with z the level the feet stand on (floor 0, plateau 1)."""
    hts = meta['heights']
    c = meta.get('n', 72) // 2
    cand = []
    for dy in range(-5, 6):
        for dx in range(-5, 6):
            x, y = c + dx, c + dy
            h = hts[y][x]
            # walkable: a floor or plateau with the same height on all four sides (no furniture edge)
            if h in (1, 2) and all(hts[y + a][x + b] == h for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0))):
                cand.append((abs(dx - 1) + abs(dy - 2), x, y, h - 1))
    out = []
    for _, x, y, z in sorted(cand):
        if all(abs(x - a) + abs(y - b) > 2 for a, b, _ in out):
            out.append((x, y, z))
        if len(out) >= n:
            break
    return out


# ================================================================ cutscene player
BOX = (8, 186)
TEXT_X, TEXT_Y, TEXT_W = 84, 196, 364
LINE_H = 10
PAGE_LINES = 5


def wrap(font, text, width):
    words = text.split()
    lines, cur = [], ''
    for w in words:
        nxt = (cur + ' ' + w).strip()
        if font.width(nxt) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


class CutsceneState(E.State):
    """Plays a list of beats from scenes.json: backgrounds, title and epilogue
    cards, narration, dialogue with portraits, and choices."""

    def __init__(self, g, run, beats, on_done, overlay=False):
        super().__init__(g.engine)
        self.g, self.run = g, run
        self.on_done = on_done
        self.overlay = overlay
        self.stack = [[beats, 0]]
        self.bg = None
        self.bg_name = None
        self.beat = None
        self.pages = []
        self.page = 0
        self.shown = 0.0          # characters revealed on this page
        self.t = 0.0
        self.card_t = 0.0
        self.menu = None
        self.options = []
        self.finished = False
        self.skip_lock = False
        self.cast = []            # who is on stage, in slot order
        self.slots = []
        self.origin = None
        self.hide = ()
        self.speaker = None
        self.turned = {}          # slot -> (what it became, when)
        self.stamps = A.Stamps()  # 'THE LEDGER REMEMBERS'
        self.fast = bool(run.story and run.story.get('fast'))   # viewer: auto-advance
        self.fast_t = 0.0
        self.line_no = 0
        self._advance()

    # -- assets ----------------------------------------------------------
    @property
    def font(self):
        return self.engine.font

    def img(self, *p):
        try:
            return self.engine.assets.image(*p)
        except (pygame.error, FileNotFoundError):
            return None

    def _feet(self):
        """Screen feet of everyone on stage now."""
        if self.origin is None:
            return []
        ox, oy = self.origin
        out = []
        for i, who in enumerate(self.cast):
            if who and i < len(self.slots):
                x, y = self.slots[i][0], self.slots[i][1]
                z = self.slots[i][2] if len(self.slots[i]) > 2 else 0
                out.append((ox + (x - y) * 16, oy + (x + y) * 8 - z * 16))
        return out

    def _fit(self):
        """The view that shows the cast above the dialogue box: 2x around them when
        they fit, otherwise 1x slid up until they clear the box."""
        feet = self._feet()
        if not feet:
            return 1, 0
        left = min(f[0] for f in feet) - 14
        right = max(f[0] for f in feet) + 14
        top = min(f[1] for f in feet) - CAST_HEIGHT
        bottom = max(f[1] for f in feet) + 4
        vw, vh = E.W // 2, (VIEW_BOTTOM - VIEW_TOP) // 2
        if right - left <= vw - 8 and bottom - top <= vh:
            x0 = (left + right) // 2 - vw // 2
            y0 = top - VIEW_TOP // 2 - (vh - (bottom - top)) // 2
            return 2, (max(0, min(E.W - vw, x0)), max(0, min(E.H - E.H // 2, y0)))
        return 1, max(0, min(BOX_TOP_PAD, bottom - VIEW_BOTTOM))

    def _frame(self, snap=False, dt=0.0):
        """Point the cutscene camera at the cast. It pans smoothly while it stays
        zoomed, and cuts when it has to zoom in or out."""
        zoom, where = self._fit()
        cur = getattr(self, 'view', (1, 0))
        if zoom == 2 and cur[0] == 2 and not snap:
            k = min(1.0, dt * CAM_PAN)
            x = cur[1][0] + (where[0] - cur[1][0]) * k
            y = cur[1][1] + (where[1] - cur[1][1]) * k
            self.view = (2, (x, y))
        else:
            self.view = (zoom, where)

    def set_bg(self, name):
        self.bg_name = name
        self.view = (1, 0)
        if name.startswith('room:'):
            room = self.img('rooms', name[5:] + '.png')
            if room is None:
                self.bg = None
                return
            meta = self.engine.assets.json('rooms', name[5:] + '.json')
            n = meta.get('n', 72)
            cx, cy = meta['ox'], meta['oy'] + n * 8
            self.bg = room.subsurface(pygame.Rect(cx - E.W // 2, cy - E.H // 2, E.W, E.H)).copy()
            self.origin = (meta['ox'] - (cx - E.W // 2), meta['oy'] - (cy - E.H // 2))
            self.slots = room_slots(meta)
            self.hide = ()
            self.cast = ['lucky']
            self._frame(snap=True)
        else:
            self.bg = self.img('story', 'backgrounds', name + '.png')
            st = STAGE.get(name)
            if st is None:
                self.origin, self.slots, self.cast, self.hide = None, [], [], ()
                return
            man = self._manifest()['backgrounds'].get(name, {})
            self.origin = tuple(man['origin']) if 'origin' in man else None
            self.slots = list(st['slots'])
            self.cast = [w for w in st['cast']]
            self.hide = tuple(st.get('hide', ()))
            self._frame(snap=True)

    def _layer(self):
        if getattr(self, '_scene', None) is None:
            self._scene = pygame.Surface((E.W, E.H)).convert() if pygame.display.get_surface() else pygame.Surface((E.W, E.H))
        return self._scene

    def _manifest(self):
        if not hasattr(CutsceneState, '_man'):
            CutsceneState._man = self.engine.assets.json('story', 'manifest.json')
        return CutsceneState._man

    def _walk_on(self, who):
        if who in STAGED and who not in self.cast and who not in self.hide and self.origin is not None \
                and len(self.cast) < len(self.slots):
            self.cast.append(who)

    def _cues(self, text):
        low = text.lower()
        for words, who in ENTER_CUES:
            if words in low:
                self._walk_on(who)
        for words, who, into in TURN_CUES:
            if words in low and who in self.cast:
                i = self.cast.index(who)
                # the flash lands when the typewriter reaches the words
                self.turned[i] = [who, into, self.t + low.index(words) / TYPE_SPEED, False]
                self.cast[i] = into
        for words, who in EXIT_CUES:
            if words in low and who in self.cast:
                self.cast[self.cast.index(who)] = None        # their slot stays empty

    # -- beats -----------------------------------------------------------
    def _next(self):
        while self.stack:
            lst, i = self.stack[-1]
            if i >= len(lst):
                self.stack.pop()
                continue
            self.stack[-1][1] += 1
            b = lst[i]
            if 'if' in b:
                if check(b['if'], self.run):
                    self.stack.append([b['then'], 0])
                continue
            if 'bg' in b:
                self.set_bg(b['bg'])
                continue
            return b
        return None

    def _advance(self):
        self.menu = None
        b = self._next()
        self.beat = b
        self.page = 0
        self.shown = 0.0
        self.card_t = 0.0
        if b is None:
            self._finish()
            return
        if 'ending' in b:
            if self.run.story.get('gallery'):
                self._finish()                     # the cutscene viewer never records an ending
                return
            self.finished = True
            if b['ending'] == 'vigs_cat' or b['ending'].startswith('deed:'):
                ending(self.g, self.run, b['ending'])
            return
        self.speaker = b.get('who') if 'say' in b else None
        self.fast_t = 0.0
        if 'say' in b or 'narrate' in b or 'title' in b or 'card' in b:
            self.line_no += 1
        if 'say' in b:
            self._walk_on(b['who'])
        elif 'narrate' in b:
            self._cues(b['narrate'])
        if 'say' in b or 'narrate' in b:
            text = b.get('text', b.get('narrate', ''))
            width = TEXT_W if 'say' in b else E.W - 44
            lines = wrap(self.font, text, width)
            self.pages = [lines[i:i + PAGE_LINES] for i in range(0, len(lines), PAGE_LINES)] or [['']]
        elif 'choice' in b:
            self._make_choice(b)

    def _finish(self):
        if self.finished:
            return
        self.finished = True
        self.on_done()

    def _make_choice(self, b):
        opts = [o for o in b['options'] if all(check(r, self.run) for r in o.get('requires', []))]
        self.options = opts
        buttons = []
        top = 120 - len(opts) * 16
        for i, o in enumerate(opts):
            kind = o.get('kind')
            col = (200, 46, 66) if kind == 'chip' else (40, 140, 90) if kind == 'marker' else (70, 70, 110)
            sub = {'chip': 'CHIP: TAKE IT NOW', 'marker': 'MARKER: SOMEONE OWES YOU'}.get(kind, '')
            buttons.append(U.Button((130, top + i * 34, 220, 28), o['label'], col, sub=sub or None, data=o))
        self.menu = U.Menu(buttons, default=0)
        self.choice_t = 0.0

    def _choose(self, o):
        key = self.beat['choice']
        apply_choice(self.g, self.run, key, o['value'])
        self._ledger_stamp(o.get('kind'))
        self.menu = None
        self.stack.append([o['then'], 0])
        self._advance()

    def _ledger_stamp(self, kind):
        """Every choice is written in the Ledger, and the Ledger picks the ending: say so."""
        st = self.run.story
        sub, col = None, LEDGER_GOLD
        if kind == 'chip':
            sub, col = f'CHIPS TAKEN {chips_taken(st)} OF {len(FRIENDS)}', (240, 96, 110)
        elif kind == 'marker':
            sub, col = f'MARKERS OWED {markers(st)} OF {len(FRIENDS)}', (110, 220, 150)
        self.stamps.add('THE LEDGER REMEMBERS', E.W // 2, 40, LEDGER_GOLD, scale=2, hold=LEDGER_HOLD,
                        sub=sub, sub_col=col, big=3.0)
        if self.engine.synth.ok:
            self.engine.synth.play('slam', 0.35)

    # -- update ----------------------------------------------------------
    def _skip(self):
        """Fast-forward to the next choice or the end (choices are never skipped)."""
        guard = 0
        while self.beat is not None and 'choice' not in self.beat and not self.finished and guard < 2000:
            guard += 1
            self._advance()

    def update(self, dt, rdt):
        self.stamps.update(rdt)
        self._frame(dt=rdt)
        for turn in self.turned.values():
            if not turn[3] and self.t >= turn[2]:
                turn[3] = True
                if self.engine.synth.ok:
                    self.engine.synth.play('slam', 0.5)
        inp = self.engine.input
        self.t += rdt
        self.g.paw.update(rdt, inp)
        if self.finished or self.beat is None:
            return
        if self.run.story and self.run.story.get('gallery'):
            # viewer test keys: TAB ends the scene, F toggles fast mode
            for ch in inp.typed:
                if ch == '\t':
                    self._finish()
                    return
                if ch in 'fF':
                    self.fast = not self.fast
                    self.run.story['fast'] = self.fast
                    self.fast_t = 0.0
        if inp.hold_time('back') == 0:
            self.skip_lock = False
        if not self.skip_lock and inp.hold_time('back') > 0.8 and 'choice' not in self.beat:
            self.skip_lock = True
            self._skip()
            return
        if self.menu is not None:
            # a choice ignores input for a moment, so mashing through dialogue never picks for you
            self.choice_t += rdt
            if self.choice_t < 0.5:
                for a in ('confirm', 'attack', 'jump', 'menu_up', 'menu_down', 'menu_left', 'menu_right'):
                    inp.consume(a)
                inp.mouse_clicked = False
                return
            hit = self.menu.update(rdt, inp, None, self.engine.synth)
            if hit is not None:
                self._choose(hit.data)
            return
        go = inp.pressed('confirm') or inp.pressed('attack') or inp.pressed('jump') or inp.mouse_clicked
        if self.fast:
            self.fast_t += rdt
            if self.fast_t >= FAST_HOLD:
                go = True
                self.card_t = max(self.card_t, 0.5)
        if 'title' in self.beat or 'card' in self.beat:
            self.card_t += rdt
            if go and self.card_t > 0.4 or ('title' in self.beat and self.card_t > 2.6):
                self._advance()
            return
        page = self.pages[self.page]
        total = sum(len(s) for s in page)
        before = int(self.shown)
        self.shown = min(total, self.shown + rdt * TYPE_SPEED)
        if int(self.shown) // 3 != before // 3 and int(self.shown) < total and self.engine.synth.ok:
            who = self.beat.get('who', 'narr')
            self.engine.synth.play(f'tick{(hash(who) % 8) + 6}', 0.05)
        if self.fast:
            self.shown = total
        if go:
            self.fast_t = 0.0
            for turn in self.turned.values():        # finishing the line early brings the flash forward
                turn[2] = min(turn[2], self.t)
            if self.shown < total:
                self.shown = total
            elif self.page + 1 < len(self.pages):
                self.page += 1
                self.shown = 0.0
            else:
                self._advance()

    # -- draw ------------------------------------------------------------
    def draw(self, surf):
        b = self.beat
        if b is not None and ('title' in b or 'card' in b):
            im = self.img('story', 'titles' if 'title' in b else 'epilogue', (b.get('title') or b.get('card')) + '.png')
            if im is not None:
                surf.blit(im, (0, 0))
                if self.card_t < 0.3:
                    veil = pygame.Surface((E.W, E.H), pygame.SRCALPHA)
                    veil.fill((0, 0, 0, int(255 * (1 - self.card_t / 0.3))))
                    surf.blit(veil, (0, 0))
            self._draw_skip(surf)
            return
        layer = self._layer()
        if self.bg is not None:
            layer.blit(self.bg, (0, 0))
        else:
            layer.fill((10, 8, 14))
        self._draw_cast(layer)
        zoom, where = getattr(self, 'view', (1, 0))
        if zoom == 2:
            crop = pygame.Rect(int(round(where[0])), int(round(where[1])), E.W // 2, E.H // 2)
            pygame.transform.scale(layer.subsurface(crop), (E.W, E.H), surf)
        else:
            surf.fill((10, 8, 14))
            surf.blit(layer, (0, -where))
        if self.bg_name in NIGHT:
            rain = self.img('story', 'overlays', f'rain_{int(self.t * 10) % 3}.png')
            if rain is not None:
                surf.blit(rain, (0, 0))
        surf.fill((0, 0, 0), (0, 0, E.W, 10))
        if b is None:
            return
        if 'choice' in b and self.menu is not None:
            self._draw_choice(surf)
            self.g.paw.draw(surf, self.engine.input)
        elif 'say' in b or 'narrate' in b:
            self._draw_line(surf, b)
        for st in self.stamps.items:
            # a dark band behind the stamp so it reads on any floor
            k = min(1.0, st.t / 0.12) * max(0.0, min(1.0, (st.life - st.t) / 0.25))
            band = pygame.Surface((E.W, 34), pygame.SRCALPHA)
            band.fill((10, 8, 14, int(190 * k)))
            surf.blit(band, (0, 24))
            if k > 0.3:
                surf.fill(LEDGER_GOLD, (0, 24, E.W, 1))
                surf.fill(LEDGER_GOLD, (0, 57, E.W, 1))
        self.stamps.draw(surf, self.font)
        self._draw_skip(surf)

    def _sprite(self, who):
        f = int(self.t * 2) % 2
        if who.startswith('prop:'):
            return self.g.sprites.props.get(who[5:])
        if who.startswith('card:'):
            return self.img('story', 'cards', who[5:] + '.png')
        if who == 'lucky':
            g = self.g
            frame = g.sprites.look(self.run.skin)[0]['S']['idle'][f]
            return g.sprites.dressed(frame, g.save['worn'])
        if who in ACTOR:
            if who == self.speaker and int(self.t * 6) % 2:
                return self.img('story', 'actors', f'{ACTOR[who]}_talk.png')
            return self.img('story', 'actors', f'{ACTOR[who]}_idle_{f}.png')
        if who in BOSS_PROP:
            # bosses are their arena props, at the same size the fight draws them
            key = BOSS_PROP[who]
            cache = CutsceneState.__dict__.get('_boss_cache') or {}
            if key not in cache:
                img = self.g.sprites.props.get(key)
                k = next((b['scale'] for b in C.BOSSES if b['sprite'] == key), 1.0)
                cache[key] = pygame.transform.scale(img, (int(img.get_width() * k), int(img.get_height() * k))) if img else None
                CutsceneState._boss_cache = cache
            return cache[key]
        return None

    def _draw_cast(self, surf):
        if self.origin is None or not self.cast:
            return
        ox, oy = self.origin
        people = [(i, who, self.slots[i]) for i, who in enumerate(self.cast) if who and i < len(self.slots)]
        for i, who, slot in sorted(people, key=lambda p: p[2][0] + p[2][1]):
            turn = self.turned.get(i)
            age = self.t - turn[2] if turn else 99
            if age < TURN_TIME * 0.5:
                # before and during the first half of the turning: still the person
                who = turn[0]
            img = self._sprite(who)
            if img is None:
                continue
            x, y = slot[0], slot[1]
            z = slot[2] if len(slot) > 2 else 0
            fx, fy = ox + (x - y) * 16, oy + (x + y) * 8 - z * 16
            if who in BOSS_PROP:
                # props stand on the tile like they do in the arena
                body = img.get_bounding_rect()
                fy += 2
                top = fy - body.bottom
            else:
                top = fy - img.get_height() + 2
            if who.startswith(('prop:', 'card:')):
                top = fy - img.get_height() + (6 if who.startswith('prop:') else 2)
            talking = who == self.speaker
            bob = -1 if talking and int(self.t * 6) % 2 else 0
            sh = self.g.sprites.shadow
            surf.blit(sh, (fx - sh.get_width() // 2, fy - sh.get_height() // 2))
            if 0 <= age < TURN_TIME * 0.5:
                glow = pygame.mask.from_surface(img).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
                glow.set_alpha(int(255 * min(1.0, age / (TURN_TIME * 0.25))))
                surf.blit(img, (fx - img.get_width() // 2, top))
                surf.blit(glow, (fx - img.get_width() // 2, top))
            else:
                surf.blit(img, (fx - img.get_width() // 2, top + bob))
            if 0 <= age < TURN_TIME:
                # sparks fly out as the House takes them
                k = age / TURN_TIME
                for n in range(10):
                    a = n * 0.628
                    r = 4 + k * 22
                    px = fx + int(r * pygame.math.Vector2(1, 0).rotate_rad(a).x)
                    py = fy - 14 + int(r * 0.6 * pygame.math.Vector2(1, 0).rotate_rad(a).y)
                    surf.fill((255, 236, 170) if n % 2 else (255, 255, 255), (px, py, 2, 2))
            if talking:
                ay = top - 6 + int(abs((self.t * 4) % 2 - 1) * 2)
                pygame.draw.polygon(surf, (10, 8, 14), [(fx - 4, ay - 1), (fx + 4, ay - 1), (fx, ay + 4)])
                pygame.draw.polygon(surf, (255, 236, 170), [(fx - 3, ay), (fx + 3, ay), (fx, ay + 3)])

    def _draw_line(self, surf, b):
        font = self.font
        box = self.img('story', 'ui', 'dialogue_box.png')
        x0, y0 = BOX
        if box is not None:
            surf.blit(box, BOX)
        speaking = 'say' in b
        if speaking:
            face = self.img('story', 'portraits', b['face'] + '.png') if b.get('face') else None
            if face is not None:
                surf.blit(face, (x0 + 6, y0 + 6))
            elif b.get('who') == 'house':
                pygame.draw.rect(surf, (20, 6, 24), (x0 + 6, y0 + 6, 64, 64))
                for ex in (x0 + 22, x0 + 54):
                    pygame.draw.ellipse(surf, (90, 230, 255), (ex - 10, y0 + 26, 20, 12), 2)
                    pygame.draw.ellipse(surf, (90, 230, 255), (ex - 3, y0 + 27, 6, 10))
            plate = self.img('story', 'ui', 'name_plate.png')
            name = b['say'].upper()
            pw = max(96, font.width(name) + 12)
            if plate is not None:
                surf.blit(pygame.transform.scale(plate, (pw, 14)), (TEXT_X, y0 - 7))
            font.draw(surf, name, TEXT_X + 6, y0 - 4, (255, 236, 170))
            if b.get('acts'):
                acts = ' '.join('(' + a + ')' for a in b['acts'])
                for i, ln in enumerate(wrap(font, acts, E.W - 24)[:2]):
                    w = font.width(ln)
                    bg = pygame.Surface((w + 6, 10), pygame.SRCALPHA)
                    bg.fill((0, 0, 0, 150))
                    surf.blit(bg, (10, 160 + i * 10))
                    font.draw(surf, ln, 13, 161 + i * 10, (190, 190, 205))
            tx, col = TEXT_X, (243, 235, 216)
            if b.get('who') == 'house':
                col = (255, 110, 120)
        else:
            pygame.draw.rect(surf, (16, 24, 22), (x0 + 5, y0 + 5, 66, 66))
            tx, col = 22, (196, 206, 226)
        left = int(self.shown)
        for i, ln in enumerate(self.pages[self.page]):
            part = ln[:max(0, left)]
            left -= len(ln)
            font.draw(surf, part, tx, TEXT_Y + i * LINE_H, col)
        total = sum(len(s) for s in self.pages[self.page])
        if self.shown >= total and int(self.t * 3) % 2:
            font.draw(surf, '>', x0 + 446, y0 + 56, (255, 220, 120))

    def _draw_choice(self, surf):
        font = self.font
        veil = pygame.Surface((E.W, E.H), pygame.SRCALPHA)
        veil.fill((6, 4, 10, 150))
        surf.blit(veil, (0, 0))
        font.draw(surf, 'CHOOSE', E.W // 2, 120 - len(self.options) * 16 - 18, (255, 226, 140), scale=2, align='center')
        self.menu.draw(surf, font)
        for btn in self.menu.buttons:
            kind = btn.data.get('kind')
            icon = self.img('story', 'ui', f'icon_{kind}.png') if kind else None
            if icon is not None:
                surf.blit(pygame.transform.scale(icon, (24, 24)), (btn.rect.x - 30, btn.rect.y + 2))
        st = self.run.story
        font.draw(surf, f'LEDGER: {chips_taken(st)} CHIPS  {markers(st)} MARKERS', E.W // 2, 250, (200, 200, 210),
                  align='center')

    def _draw_test_bar(self, surf):
        """In the cutscene viewer: what's playing and the test keys, in the top bar."""
        label = self.run.story.get('gallery') if self.run.story else None
        if not label:
            return
        surf.fill((0, 0, 0), (0, 0, E.W, 10))
        fast = 'F FAST: ON' if self.fast else 'F FAST'
        self.font.draw(surf, f'{label}  LINE {self.line_no}', 4, 2, (255, 226, 140))
        self.font.draw(surf, f'TAB NEXT  {fast}  HOLD ESC SKIP', E.W - 4, 2,
                       (140, 255, 170) if self.fast else (200, 190, 220), align='right')

    def _draw_skip(self, surf):
        self._draw_test_bar(surf)
        ht = self.engine.input.hold_time('back')
        if ht > 0.05 and self.beat is not None and 'choice' not in self.beat:
            i = min(7, int(ht / 0.8 * 8))
            ring = self.img('story', 'ui', f'skip_ring_{i}.png')
            if ring is not None:
                surf.blit(ring, (E.W - 22, 14))
            self.font.draw(surf, 'SKIP', E.W - 26, 18, (220, 220, 230), align='right')
