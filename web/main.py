"""House Edge - every round is a hand of Hold'em, fought.

    pip install pygame-ce
    python main.py
"""
import asyncio
import gc
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pygame  # noqa: E402

import engine as E  # noqa: E402
import ui as U  # noqa: E402
from world import Sprites  # noqa: E402

SAVE_DEFAULTS = {
    'vault': 0,
    'unlocked': 0,
    'mult_sel': 0,
    'owned': [],               # accessories bought (cosmetic)
    'worn': None,              # the accessory Lucky wears
    'skins': [],               # skins bought (each has a passive)
    'skin': None,              # the skin Lucky wears into the next run
    'best': {'chips': 0, 'floor': 0, 'mult': 'X1'},
    'deepest': 0,
    'runs': 0,
    'seen_help': False,
    'tutorial_done': False,    # finished the tutorial (the lobby button stops shining)
    'best_payout': 0,
    'story': {'endings': [], 'furthest': 0},    # story mode: endings found, furthest chapter
    'version': 2,          # biggest single CHIPS x MULT win ever
}


# ------------------------------------------------------------------ sounds
def note(n):
    """Semitones from A4 -> Hz."""
    return 440.0 * 2 ** (n / 12.0)


def build_sounds(s):
    """Every sound effect, synthesized. Each suit has its own weapon voice,
    chip ticks climb a scale so tallies sound like a jackpot."""
    if not s.ok:
        return
    mix = s.mix
    # rising chip ticks: a major scale over two octaves
    scale = [0, 2, 4, 5, 7, 9, 11]
    for i in range(24):
        semi = scale[i % 7] + 12 * (i // 7)
        f = note(semi + 3)
        s.add(f'tick{i}', mix(s.tone(f, 0.05, 'square', 0.18, decay=0.03), s.tone(f * 2, 0.04, 'sine', 0.12)))
    s.add('tickdown', s.tone(note(-5), 0.04, 'square', 0.14, decay=0.02))
    s.add('chip', mix(s.tone(note(15), 0.05, 'square', 0.2), s.tone(note(22), 0.06, 'sine', 0.2), offsets=[0, 0.03]))
    s.add('hover', s.tone(note(10), 0.03, 'sine', 0.15))
    s.add('button', mix(s.tone(note(5), 0.05, 'square', 0.18), s.tone(note(12), 0.07, 'square', 0.15), offsets=[0, 0.03]))
    s.add('nope', mix(s.tone(note(-10), 0.08, 'square', 0.2), s.tone(note(-14), 0.12, 'square', 0.2), offsets=[0, 0.07]))
    s.add('cash', mix(s.noise(0.06, 0.3, decay=0.04), s.tone(note(19), 0.3, 'sine', 0.3, decay=0.25),
                      s.tone(note(24), 0.35, 'sine', 0.3, decay=0.3), offsets=[0, 0.04, 0.1]))
    s.add('buy', mix(s.tone(note(12), 0.06, 'square', 0.15), s.tone(note(7), 0.08, 'square', 0.15), offsets=[0, 0.05]))
    # cards
    s.add('flip', mix(s.noise(0.025, 0.4, decay=0.02, lp=0.3), s.noise(0.03, 0.3, decay=0.02, lp=0.5), offsets=[0, 0.04]))
    s.add('card', s.noise(0.04, 0.35, decay=0.03, lp=0.4))
    s.add('deal', mix(*[s.noise(0.05, 0.3, decay=0.04, lp=0.2) for _ in range(3)], offsets=[0, 0.06, 0.12]))
    s.add('bet', mix(*[s.tone(note(20 + k * 3), 0.04, 'square', 0.12, decay=0.03) for k in range(5)],
                     offsets=[k * 0.035 for k in range(5)]))
    s.add('burn', mix(s.noise(0.25, 0.3, decay=0.2, lp=0.6), s.tone(note(-12), 0.2, 'saw', 0.15, slide=-0.4)))
    s.add('upgrade', mix(s.tone(note(7), 0.08, 'square', 0.15), s.tone(note(12), 0.08, 'square', 0.15),
                         s.tone(note(19), 0.15, 'square', 0.15), offsets=[0, 0.06, 0.12]))
    # weapons: spades swish, hearts pluck, diamonds thud, clubs whoosh-crack
    s.add('slash', s.noise(0.14, 0.5, attack=0.02, decay=0.08, lp=0.1))
    # hearts blaster: a bright falling "pew" over a soft click and a little body
    # thump, in three pitches so rapid fire doesn't drone
    for i, f in enumerate((note(15), note(17), note(13))):
        s.add(f'shot{i}', mix(s.noise(0.015, 0.35, decay=0.01),
                              s.tone(f, 0.09, 'square', 0.13, slide=-0.65, decay=0.07),
                              s.tone(f * 0.5, 0.1, 'sine', 0.3, slide=-0.5, decay=0.08),
                              s.tone(150, 0.06, 'sine', 0.35, slide=-0.4, decay=0.05)))
    s.add('thud', mix(s.tone(90, 0.3, 'sine', 0.8, slide=-0.5, decay=0.25), s.noise(0.08, 0.3, decay=0.05, lp=0.85)))
    s.add('whoosh', mix(s.noise(0.2, 0.4, attack=0.08, decay=0.15, lp=0.7), s.noise(0.03, 0.5, decay=0.02),
                        offsets=[0, 0.17]))
    s.add('hit', mix(s.tone(160, 0.06, 'square', 0.25, slide=-0.5), s.noise(0.05, 0.3, decay=0.03)))
    s.add('pop', mix(s.tone(300, 0.08, 'sine', 0.35, slide=2.0), s.noise(0.06, 0.25, decay=0.04)))
    s.add('explode', s.noise(0.35, 0.6, decay=0.3, lp=0.8))
    s.add('zap', mix(*[s.noise(0.04, 0.4, decay=0.03) for _ in range(5)], s.tone(note(24), 0.3, 'saw', 0.1, slide=-0.6),
                     offsets=[0, 0.05, 0.1, 0.16, 0.22, 0]))
    s.add('hurt', mix(s.tone(400, 0.25, 'saw', 0.35, slide=-0.7), s.noise(0.08, 0.3, decay=0.05)))
    s.add('jump', s.tone(300, 0.1, 'square', 0.12, slide=1.0, decay=0.08))
    s.add('land', s.noise(0.05, 0.25, decay=0.03, lp=0.8))
    s.add('dodge', s.noise(0.15, 0.3, attack=0.04, decay=0.1, lp=0.5))
    s.add('shot_e', s.tone(note(-3), 0.15, 'tri', 0.25, slide=-0.3))
    s.add('swish_e', s.noise(0.18, 0.35, attack=0.04, decay=0.12, lp=0.6))
    s.add('coins', mix(*[s.tone(note(17 + (k % 3) * 4), 0.05, 'square', 0.12) for k in range(6)],
                       offsets=[k * 0.04 for k in range(6)]))
    # flow and drama
    s.add('warn', mix(s.tone(note(7), 0.08, 'square', 0.2), s.tone(note(7), 0.08, 'square', 0.2), offsets=[0, 0.12]))
    s.add('slowmo', s.tone(note(5), 0.45, 'saw', 0.18, slide=-0.6, decay=0.4))
    s.add('stamp', mix(s.tone(70, 0.25, 'sine', 0.7, decay=0.2), s.noise(0.08, 0.4, decay=0.05, lp=0.6)))
    s.add('slam', mix(s.tone(60, 0.35, 'sine', 0.8, decay=0.3), s.noise(0.1, 0.4, decay=0.06, lp=0.5),
                      s.tone(note(12), 0.4, 'square', 0.12, decay=0.35), s.tone(note(16), 0.4, 'square', 0.12, decay=0.35),
                      s.tone(note(19), 0.4, 'square', 0.12, decay=0.35)))
    s.add('drumroll', mix(*[s.noise(0.04, 0.2 + k * 0.02, decay=0.03, lp=0.7) for k in range(14)],
                          offsets=[k * 0.055 for k in range(14)]))
    s.add('win', mix(*[s.tone(note(n), 0.25, 'square', 0.14, decay=0.22) for n in (3, 7, 10, 15, 19, 22)],
                     offsets=[k * 0.07 for k in range(6)]))
    s.add('lose', mix(*[s.tone(note(n), 0.3, 'tri', 0.25, decay=0.28) for n in (3, -2, -6, -9)],
                      offsets=[k * 0.12 for k in range(4)]))
    s.add('bust', mix(s.tone(note(-12), 0.9, 'saw', 0.25, slide=-0.5, decay=0.8),
                      s.tone(note(-17), 0.9, 'saw', 0.2, slide=-0.5, decay=0.8)))
    s.add('boss', mix(s.tone(55, 0.8, 'saw', 0.3, decay=0.7), s.tone(82, 0.8, 'saw', 0.2, decay=0.7),
                      s.noise(0.3, 0.3, decay=0.25, lp=0.8)))
    s.add('chain', mix(*[s.tone(note(n), 0.12, 'square', 0.13) for n in (12, 16, 19, 24)],
                       offsets=[k * 0.04 for k in range(4)]))
    s.add('combo', mix(s.tone(note(19), 0.1, 'square', 0.12), s.tone(note(24), 0.15, 'square', 0.12), offsets=[0, 0.06]))
    s.add('freeze', mix(*[s.tone(note(24 + k), 0.2, 'sine', 0.15) for k in (0, 5, 9)], offsets=[0, 0.05, 0.1]))
    s.add('heal', mix(*[s.tone(note(n), 0.2, 'sine', 0.25) for n in (7, 12, 16, 19)], offsets=[k * 0.06 for k in range(4)]))
    s.add('life', mix(*[s.tone(note(n), 0.35, 'square', 0.13) for n in (12, 16, 19, 24, 28)],
                      offsets=[k * 0.06 for k in range(5)]))
    s.add('elevator', mix(s.tone(note(16), 0.4, 'sine', 0.3), s.tone(note(12), 0.6, 'sine', 0.3), offsets=[0, 0.35]))
    s.add('reel', mix(*[s.noise(0.02, 0.3, decay=0.015, lp=0.3) for _ in range(16)], offsets=[k * 0.06 for k in range(16)]))
    # a chord sting per poker hand, rising with the hand's rank
    for cat in range(10):
        root = cat * 2 - 2
        parts = [s.tone(note(root + n), 0.45, 'square' if cat < 6 else 'saw', 0.1, decay=0.4) for n in (0, 4, 7, 12)]
        s.add(f'chord{cat}', mix(*parts, offsets=[0, 0.02, 0.04, 0.06]))
    build_dopamine(s)
    if not s.music_file('music'):     # recorded track wins; synth loop is the fallback
        s.add('music', lounge_loop(s))


def build_dopamine(s):
    """The reward layer: kills ring up a pentatonic ladder as your chain
    grows, multi-kills fire rising arpeggios, big hits crunch."""
    mix = s.mix
    # kill bells: a punchy pop plus a bell note that climbs with the chain
    penta = [0, 2, 4, 7, 9]
    for i in range(16):
        f = note(penta[i % 5] + 12 * (i // 5) + 3)
        s.add(f'kill{i}', mix(s.tone(220, 0.07, 'sine', 0.35, slide=1.6, decay=0.05),
                              s.noise(0.04, 0.22, decay=0.03),
                              s.tone(f, 0.18, 'sine', 0.24, decay=0.14),
                              s.tone(f * 2, 0.1, 'sine', 0.06, decay=0.06),
                              offsets=[0, 0, 0.012, 0.012]))
    # three pitches of the hit thwack so a swarm doesn't drone
    for i, f in enumerate((140, 168, 196)):
        s.add(f'hit{i}', mix(s.tone(f, 0.06, 'square', 0.22, slide=-0.5), s.noise(0.05, 0.3, decay=0.03),
                             s.tone(f * 6, 0.03, 'sine', 0.07)))
    s.add('crit', mix(s.tone(110, 0.18, 'sine', 0.75, slide=-0.6, decay=0.14), s.noise(0.09, 0.45, decay=0.06, lp=0.3),
                      s.tone(note(15), 0.12, 'square', 0.1, decay=0.08), s.tone(note(22), 0.14, 'square', 0.08, decay=0.1),
                      offsets=[0, 0, 0.02, 0.05]))
    s.add('ekill', mix(s.tone(80, 0.4, 'sine', 0.8, slide=-0.6, decay=0.3), s.noise(0.25, 0.45, decay=0.18, lp=0.7),
                       *[s.tone(note(n), 0.25, 'square', 0.09, decay=0.2) for n in (15, 19, 22, 27)],
                       offsets=[0, 0, 0.05, 0.09, 0.13, 0.17]))
    # multi-kill stingers: one more note, a step higher, per tier
    for k in range(2, 7):
        notes = [7 + (k - 2) * 2 + n for n in (0, 4, 7, 12, 16, 19, 24)[:k + 1]]
        s.add(f'multi{k}', mix(*[s.tone(note(n), 0.14, 'square', 0.11, decay=0.12) for n in notes],
                               s.noise(0.05, 0.25, decay=0.03),
                               offsets=[j * 0.035 for j in range(len(notes))] + [0]))
    s.add('shine', mix(*[s.tone(note(24 + n), 0.14, 'sine', 0.12, decay=0.1) for n in (0, 4, 7, 12, 16, 19)],
                       offsets=[k * 0.03 for k in range(6)]))
    s.add('fanfare', mix(*[s.tone(note(n), 0.18, 'square', 0.12, decay=0.15) for n in (3, 7, 10)],
                         s.tone(note(15), 0.6, 'square', 0.13, decay=0.5, vib=0.004),
                         s.tone(note(19), 0.6, 'square', 0.1, decay=0.5, vib=0.004),
                         s.noise(0.35, 0.18, decay=0.3, lp=0.2),
                         offsets=[0, 0.09, 0.18, 0.27, 0.27, 0.27]))
    s.add('closecall', mix(s.noise(0.18, 0.3, attack=0.05, decay=0.12, lp=0.4),
                           s.tone(note(12), 0.3, 'sine', 0.2, slide=0.5, decay=0.25),
                           s.tone(note(19), 0.3, 'sine', 0.14, slide=0.5, decay=0.25), offsets=[0, 0.04, 0.08]))


def lounge_loop(s):
    """An 8-bar lounge loop: walking bass, brushed hats, soft chord pads."""
    bpm = 92
    beat = 60.0 / bpm
    bars = 4
    total = int(s.sr * beat * 4 * bars)
    out = [0.0] * total
    # ii-V-I-vi in D minor-ish
    chords = [(-7, [0, 3, 7, 10]), (-2, [0, 4, 7, 10]), (-9, [0, 3, 7, 10]), (-4, [0, 4, 7, 10])]
    walk = [0, 3, 5, 7]

    def put(samples, at):
        i0 = int(at * s.sr)
        for i, v in enumerate(samples):
            j = i0 + i
            if j < total:
                out[j] += v
    for b, (root, quality) in enumerate(chords):
        t0 = b * 4 * beat
        for n in quality:
            put(s.tone(note(root + n + 3), beat * 3.6, 'sine', 0.045, attack=0.08, decay=beat * 5, vib=0.003), t0)
        for k in range(4):
            put(s.tone(note(root - 21 + walk[k]), beat * 0.9, 'tri', 0.22, decay=beat * 1.2), t0 + k * beat)
            put(s.noise(0.05, 0.05 if k % 2 == 0 else 0.08, decay=0.04, lp=0.2), t0 + k * beat + beat * 0.5)
            if k % 2 == 1:
                put(s.noise(0.09, 0.06, decay=0.08, lp=0.5), t0 + k * beat)
    return out


# the code that makes the sounds: the sound cache rebuilds when any of it changes
SOUND_CODE = [f.__code__ for f in (note, build_sounds, build_dopamine, lounge_loop)]


# -------------------------------------------------------------------- game
class Game:
    """Shared context: engine, sprites, card art, save data, backgrounds."""

    def __init__(self):
        self.engine = E.Engine('House Edge')
        self.settings = self.engine.settings
        self.save = E.SaveFile('save.json', SAVE_DEFAULTS)
        self._splash('LOADING THE CASINO...')
        synth = self.engine.synth
        synth.build_cached(build_sounds, *SOUND_CODE, extra=bool(synth.ok and synth.music_file('music')))
        self.sprites = Sprites(self.engine.assets)
        self.cards = U.CardArt(self.engine.font)
        self.felt_red = U.Felt(base=(52, 12, 22), hi=(74, 20, 32), accent=(96, 30, 44), dark=(30, 6, 14))
        self.felt_green = U.Felt()
        self.paw = U.Paw()
        pygame.mouse.set_visible(False)

    def _splash(self, text):
        eng = self.engine
        eng.screen.fill((14, 42, 34))
        eng.font.draw(eng.screen, 'HOUSE EDGE', E.W // 2, 110, (255, 226, 140), scale=4, align='center')
        eng.font.draw(eng.screen, text, E.W // 2, 150, (200, 210, 200), align='center')
        eng._render()
        pygame.event.pump()

    def start_story(self, seed=None):
        import story
        story.start(self, seed)

    def start_run(self, mult_idx, seed=None):
        from states import Run, RoundState
        run = Run(self, mult_idx, seed)
        self.engine.reset(RoundState(self, run))


async def main():
    game = Game()
    from states import LobbyState, CutsceneGalleryState
    args = sys.argv[1:]
    if '--cutscenes' in args or '--scene' in args:
        # testing: open the cutscene viewer, or play one scene and land in the viewer
        game.engine.push(CutsceneGalleryState(game))
        if '--scene' in args and args.index('--scene') + 1 < len(args):
            import story
            sid = args[args.index('--scene') + 1]
            ids = [s for _, s in story.gallery_entries()]
            if sid not in ids:
                print(f'no scene {sid!r}. Scenes: ' + ' '.join(ids))
            else:
                story.gallery_play(game, sid, lambda: game.engine.reset(CutsceneGalleryState(game)))
    else:
        game.engine.push(LobbyState(game))
    # everything loaded so far (sprites, sounds, fonts, tables) lives for the
    # whole session: park it so the garbage collector stops rescanning it,
    # which otherwise causes the odd multi-millisecond hitch mid-fight
    gc.collect()
    gc.freeze()
    await game.engine.run_async()


if __name__ == '__main__':
    asyncio.run(main())      # async so the same file runs in a browser (pygbag)
