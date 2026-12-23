"""poker.py - cards, decks and the hand evaluator. Pure data, no pygame,
so it can be tested on its own (python poker.py runs the self-test)."""
import itertools
import time
from collections import Counter

SUITS = 'SHDC'
SUIT_NAME = {'S': 'SPADES', 'H': 'HEARTS', 'D': 'DIAMONDS', 'C': 'CLUBS'}
OPPOSITE = {'S': 'D', 'D': 'S', 'H': 'C', 'C': 'H'}
RANK_STR = {11: 'J', 12: 'Q', 13: 'K', 14: 'A'}

HIGH, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL_HOUSE, QUADS, STRAIGHT_FLUSH, ROYAL_FLUSH = range(10)
HAND_NAMES = ['HIGH CARD', 'PAIR', 'TWO PAIR', 'THREE OF A KIND', 'STRAIGHT', 'FLUSH',
              'FULL HOUSE', 'FOUR OF A KIND', 'STRAIGHT FLUSH', 'ROYAL FLUSH']
SHORT_NAMES = ['HIGH CARD', 'PAIR', 'TWO PAIR', 'TRIPS', 'STRAIGHT', 'FLUSH',
               'FULL HOUSE', 'QUADS', 'STR FLUSH', 'ROYAL']
# cards a hand uses in the Slow Roll
HAND_SIZE = [1, 2, 4, 3, 5, 5, 5, 4, 5, 5]

_uid = itertools.count(1)


class Card:
    __slots__ = ('rank', 'suit', 'wild', 'uid', 'weapon_suit', 'enh')

    def __init__(self, rank, suit, wild=False):
        self.rank = rank
        self.suit = suit
        self.wild = wild
        self.uid = next(_uid)
        self.weapon_suit = suit
        self.enh = None             # card enhancement: None, 'gold', 'glass', 'steel', 'lucky'

    @property
    def label(self):
        if self.wild:
            return 'W'
        return RANK_STR.get(self.rank, str(self.rank))

    @property
    def power(self):
        """Rank used as a weapon: wilds fight as an 8."""
        return 8 if self.wild else self.rank

    def __repr__(self):
        return f'{self.label}{self.suit.lower() if not self.wild else "*"}'

    def key(self):
        return (self.rank, self.suit)

    def clone(self):
        c = Card(self.rank, self.suit, self.wild)
        c.weapon_suit = self.weapon_suit
        c.enh = self.enh
        return c


def card_text(c):
    if c.wild:
        return 'WILD'
    return f'{c.label}~{c.suit.lower()}'


# ---------------------------------------------------------------- the deck
class Deck:
    """The player's deck: a draw pile and a discard pile. Discards
    reshuffle into the draw pile between rounds (or when it runs dry)."""

    def __init__(self, cards, rng):
        self.cards = list(cards)        # every card the player owns
        self.draw_pile = []
        self.discard = []
        self.next_up = []               # cards bought or changed in the shop: dealt first, in order
        self.rng = rng
        self.reshuffle(full=True)

    @classmethod
    def starter(cls, rng):
        return cls([Card(r, s) for s in SUITS for r in range(2, 7)], rng)

    def reshuffle(self, full=False):
        if full:
            self.draw_pile = list(self.cards)
            self.discard = []
        else:
            self.draw_pile += self.discard
            self.discard = []
        self.rng.shuffle(self.draw_pile)

    def draw(self):
        if self.next_up:
            return self.next_up.pop(0)
        if not self.draw_pile:
            self.reshuffle()
        if not self.draw_pile:
            # every card is in hand: make a spare 2 so the game never stalls
            return Card(2, self.rng.choice(SUITS))
        return self.draw_pile.pop()

    def discard_cards(self, cs):
        for c in cs:
            if c in self.cards and c not in self.discard:
                self.discard.append(c)

    def add(self, c):
        """A new card joins the deck and is dealt in the very next round."""
        self.cards.append(c)
        self.next_up.append(c)

    def bring_up(self, c):
        """Move a card already in the deck to the front, so it is dealt next."""
        if c not in self.cards or c in self.next_up:
            return
        for pile in (self.draw_pile, self.discard):
            if c in pile:
                pile.remove(c)
        self.next_up.append(c)

    def remove(self, c):
        if c in self.cards:
            self.cards.remove(c)
        for pile in (self.draw_pile, self.discard, self.next_up):
            if c in pile:
                pile.remove(c)

    def between_rounds(self):
        if not self.draw_pile or len(self.draw_pile) < 2:
            self.reshuffle()

    def __len__(self):
        return len(self.cards)


class Shoe:
    """The House shoe: a fresh 52-card deck every round."""

    def __init__(self, rng):
        self.cards = [Card(r, s) for s in SUITS for r in range(2, 15)]
        rng.shuffle(self.cards)

    def draw(self):
        return self.cards.pop()


# ---------------------------------------------------------------- evaluate
def eval_cards(cs):
    """Score up to 5 concrete cards given as (rank, suit) tuples.
    Returns (category, tiebreak...) - bigger is better."""
    ranks = sorted((r for r, _ in cs), reverse=True)
    counts = Counter(ranks)
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    five = len(cs) == 5
    flush = five and len({s for _, s in cs}) == 1
    uniq = sorted(set(ranks), reverse=True)
    straight_high = 0
    if five and len(uniq) == 5:
        if uniq[0] - uniq[4] == 4:
            straight_high = uniq[0]
        elif uniq == [14, 5, 4, 3, 2]:
            straight_high = 5
    tb = tuple(r for r, c in groups for _ in range(c))
    if straight_high and flush:
        return (ROYAL_FLUSH if straight_high == 14 else STRAIGHT_FLUSH, straight_high)
    if groups[0][1] == 4:
        return (QUADS,) + tb
    if groups[0][1] == 3 and len(groups) > 1 and groups[1][1] >= 2:
        return (FULL_HOUSE,) + tb
    if flush:
        return (FLUSH,) + tuple(ranks)
    if straight_high:
        return (STRAIGHT, straight_high)
    if groups[0][1] == 3:
        return (TRIPS,) + tb
    if groups[0][1] == 2 and len(groups) > 1 and groups[1][1] == 2:
        return (TWO_PAIR,) + tb
    if groups[0][1] == 2:
        return (PAIR,) + tb
    return (HIGH,) + tb


ALL_CARDS = [(r, s) for s in SUITS for r in range(2, 15)]


def _best_concrete(keys):
    if len(keys) <= 5:
        return eval_cards(keys), keys
    best = None
    best_combo = None
    for combo in itertools.combinations(keys, 5):
        sc = eval_cards(combo)
        if best is None or sc > best:
            best, best_combo = sc, combo
    return best, list(best_combo)


_cache = {}


def best_hand(cards):
    """Best hand from up to 7 Card objects (wilds count as whatever
    completes the best hand). Returns (score, used_cards)."""
    if not cards:
        return (HIGH, 0), []
    key = tuple(sorted((c.rank, c.suit, c.wild) for c in cards))
    if key in _cache:
        sc, keys = _cache[key]
        return sc, _match(cards, keys)
    wilds = [c for c in cards if c.wild]
    plain = [c.key() for c in cards if not c.wild]
    if not wilds:
        sc, used = _best_concrete(plain)
        result = (sc, [('k',) + k for k in used])
    else:
        # one wild: try every card. More: resolve one at a time (greedy).
        fixed = list(plain)
        subs = []
        for _ in wilds:
            best = None
            best_k = None
            for k in ALL_CARDS:
                sc, _u = _best_concrete(fixed + [k])
                if best is None or sc > best:
                    best, best_k = sc, k
            fixed.append(best_k)
            subs.append(best_k)
        sc, used = _best_concrete(fixed)
        used_tags = []
        sub_left = list(subs)
        for k in used:
            if k in sub_left and k not in plain:
                sub_left.remove(k)
                used_tags.append(('w',))
            else:
                used_tags.append(('k',) + k)
        result = (sc, used_tags)
    if len(_cache) > 5000:
        _cache.clear()
    _cache[key] = result
    return result[0], _match(cards, result[1])


def _match(cards, tags):
    pool = list(cards)
    out = []
    for t in tags:
        for c in pool:
            if (t[0] == 'w' and c.wild) or (t[0] == 'k' and not c.wild and (c.rank, c.suit) == t[1:]):
                out.append(c)
                pool.remove(c)
                break
    return out


def hand_name(score):
    return HAND_NAMES[score[0]]


class OutsCounter:
    """Draw odds for the player: which unseen cards would improve the hand.

    hole: your hole cards; board: the board so far; seen: other visible
    cards (the House's face-up card). A card only counts if your new hand
    beats what the board alone would make with it, so a card that just
    pairs the board (and plays for everyone) isn't an out. The House shoe is
    a fresh 52-card deck, so your own deck's cards don't leave it.

    Hands with wilds are slow to evaluate, so the count runs in slices:
    call step(seconds) each frame until it returns the result dict
    (cat, outs, by_cat {category: count}, unseen, pct, to_come)."""

    def __init__(self, hole, board, seen=(), to_come=1):
        self.hole = [c for c in hole if c]
        self.board = list(board)
        self.mine = self.hole + self.board
        self.cur = best_hand(self.mine)[0][0]
        gone = {c.key() for c in self.board + list(seen) if not c.wild}
        self.unseen = [k for k in ALL_CARDS if k not in gone]
        self.to_come = to_come
        self.i = 0
        self.by_cat = {}
        self.n_out = 0
        self.result = None

    def step(self, budget=None):
        """Work for up to `budget` seconds (None: finish). Returns the result when done."""
        if self.result is not None:
            return self.result
        t_end = None if budget is None else time.perf_counter() + budget
        while self.i < len(self.unseen):
            r, s = self.unseen[self.i]
            self.i += 1
            extra = Card(r, s)
            sc = best_hand(self.mine + [extra])[0]
            if sc[0] > self.cur and sc[0] > best_hand(self.board + [extra])[0][0]:
                self.n_out += 1
                self.by_cat[sc[0]] = self.by_cat.get(sc[0], 0) + 1
            if t_end is not None and time.perf_counter() >= t_end:
                return None
        n = len(self.unseen)
        miss = 1.0
        for i in range(max(0, self.to_come)):
            if n - i <= 0:
                break
            miss *= max(0, n - self.n_out - i) / (n - i)
        self.result = dict(cat=self.cur, outs=self.n_out, by_cat=self.by_cat, unseen=n,
                           pct=1.0 - miss if self.to_come > 0 else 0.0, to_come=self.to_come)
        return self.result


def outs(hole, board, seen=(), to_come=1):
    """OutsCounter, run to the end in one go."""
    return OutsCounter(hole, board, seen, to_come).step()


def compare(a, b):
    return (a > b) - (a < b)


# ------------------------------------------------------- slow roll hands
def find_hands(cards):
    """Every hand category the given cards can make right now, using only
    the cards that hand needs. Returns {category: [cards used]}, picking
    the strongest cards for each. Wilds fill gaps."""
    out = {}
    if not cards:
        return out
    wild = [c for c in cards if c.wild]
    plain = sorted([c for c in cards if not c.wild], key=lambda c: c.rank, reverse=True)
    w = len(wild)
    by_rank = {}
    for c in plain:
        by_rank.setdefault(c.rank, []).append(c)
    ranks_desc = sorted(by_rank, reverse=True)

    # high card
    out[HIGH] = [plain[0]] if plain else [wild[0]]

    def group(n, exclude=()):
        """Best n-of-a-kind using wilds; returns cards or None."""
        best = None
        for r in ranks_desc:
            if r in exclude:
                continue
            have = by_rank[r][:n]
            need = n - len(have)
            if need <= w_left[0]:
                best = (have, need)
                break
        if best is None and n <= w_left[0] and not exclude:
            return None
        if best is None:
            return None
        have, need = best
        return have + wild[len(wild) - w_left[0]:len(wild) - w_left[0] + need], need

    w_left = [w]
    g = group(2)
    if g:
        out[PAIR] = g[0]
    g3 = group(3)
    if g3:
        out[TRIPS] = g3[0]
    g4 = group(4)
    if g4:
        out[QUADS] = g4[0]
    # two pair / full house: two different groups sharing the wild budget
    for a, b, cat in ((2, 2, TWO_PAIR), (3, 2, FULL_HOUSE)):
        w_left = [w]
        first = group(a)
        if not first:
            continue
        cards_a, used = first
        ra = next((c.rank for c in cards_a if not c.wild), None)
        w_left = [w - used]
        # the wilds already used are the first `used` from the end slice; take from the rest
        rest_wild = wild[:w - used] if used else wild
        second = None
        for r in ranks_desc:
            if r == ra:
                continue
            have = by_rank[r][:b]
            need = b - len(have)
            if need <= len(rest_wild):
                second = have + rest_wild[:need]
                break
        if second:
            out[cat] = cards_a + second
    w_left = [w]

    # flush / straight / straight flush / royal
    def straight_in(pool):
        """pool: cards (no wilds). returns best 5-card straight using wilds."""
        rs = {}
        for c in pool:
            rs.setdefault(c.rank, c)
            if c.rank == 14:
                rs.setdefault(1, c)
        for top in range(14, 4, -1):
            need_cards = []
            missing = 0
            for r in range(top, top - 5, -1):
                if r in rs:
                    need_cards.append(rs[r])
                else:
                    missing += 1
            if missing <= w:
                return need_cards + wild[:missing], top
        return None

    st = straight_in(plain)
    if st:
        out[STRAIGHT] = st[0]
    best_flush = None
    best_sf = None
    for s in SUITS:
        suited = [c for c in plain if c.suit == s]
        if len(suited) + w >= 5:
            fl = suited[:5]
            fl = fl + wild[:5 - len(fl)]
            if best_flush is None or [c.rank for c in fl] > [c.rank for c in best_flush]:
                best_flush = fl
            sf = straight_in(suited)
            if sf and (best_sf is None or sf[1] > best_sf[1]):
                best_sf = sf
    if best_flush:
        out[FLUSH] = best_flush
    if best_sf:
        out[ROYAL_FLUSH if best_sf[1] == 14 else STRAIGHT_FLUSH] = best_sf[0]
        if best_sf[1] == 14:
            out[STRAIGHT_FLUSH] = best_sf[0]
    return out


def payout_mult(category):
    if category >= FULL_HOUSE:
        return 5
    if category >= TRIPS:
        return 3
    return 2


# ------------------------------------------------------------------- test
def _self_test():
    def C(s):
        r = {'A': 14, 'K': 13, 'Q': 12, 'J': 11, 'T': 10}.get(s[0], None) or int(s[0])
        return Card(r, s[1].upper())

    def best(*cs):
        return best_hand([C(c) for c in cs])[0][0]

    assert best('As', 'Ks', 'Qs', 'Js', 'Ts', '2h', '3d') == ROYAL_FLUSH
    assert best('9s', 'Ks', 'Qs', 'Js', 'Ts', '2h', '3d') == STRAIGHT_FLUSH
    assert best('9s', '9h', '9d', '9c', 'Ts', '2h', '3d') == QUADS
    assert best('9s', '9h', '9d', '2c', '2s', '2h', '3d') == FULL_HOUSE
    assert best('9s', '4s', '7s', '2s', 'Ks', '2h', '3d') == FLUSH
    assert best('As', '2h', '3d', '4c', '5s', 'Kh', 'Kd') == STRAIGHT
    assert best('9s', '9h', '9d', '2c', '4s', '6h', 'Kd') == TRIPS
    assert best('9s', '9h', '2d', '2c', '4s', '6h', 'Kd') == TWO_PAIR
    assert best('9s', '9h', '3d', '2c', '4s', '7h', 'Kd') == PAIR
    assert best('9s', 'Jh', '3d', '2c', '4s', '7h', 'Kd') == HIGH
    # tie-breaks
    a = best_hand([C('As'), C('Ah'), C('Kd'), C('2c'), C('3s')])[0]
    b = best_hand([C('As'), C('Ah'), C('Qd'), C('2c'), C('3s')])[0]
    assert a > b
    # wilds
    w = Card(0, 'S', wild=True)
    sc, used = best_hand([w, C('9h'), C('9d'), C('9c'), C('2s')])
    assert sc[0] == QUADS, sc
    hs = find_hands([C('9h'), C('4d'), C('9d'), C('9c'), C('Kd'), C('2d'), C('Jd')])
    assert FLUSH in hs and TRIPS in hs and PAIR in hs and HIGH in hs
    assert len(hs[FLUSH]) == 5 and len(hs[TRIPS]) == 3
    hs = find_hands([C('9h'), C('9d'), C('Kd'), C('Kc'), C('Ks')])
    assert FULL_HOUSE in hs and TWO_PAIR in hs
    hs = find_hands([C('3h'), C('4d'), C('5d'), C('6c'), w])
    assert STRAIGHT in hs, hs
    # outs: hole cards come from your own deck, so the House shoe still holds
    # all 13 spades minus the 2 on the board -> 11 flush outs of 49 unseen
    o = outs([C('As'), C('Ks')], [C('2s'), C('7s'), C('9h')], to_come=2)
    assert o['by_cat'].get(FLUSH) == 11 and o['unseen'] == 49, o
    # a card that only pairs the board is not an out for you
    o = outs([C('Ah'), C('Kd')], [C('2s'), C('7c'), C('9h')], to_come=1)
    assert o['outs'] == 8, o                          # four aces, four kings in the shoe
    assert Card(5, 'S').clone().enh is None
    print('poker self-test ok')


if __name__ == '__main__':
    _self_test()
