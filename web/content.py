"""content.py - every tunable number and data table from the design doc,
in one place so balance changes need no code changes."""
import os


# ------------------------------------------------------------------ colours
FELT = (14, 42, 34)
PANEL = (21, 61, 49)
IVORY = (243, 235, 216)
INK = (10, 8, 14)
GOLD = (217, 180, 74)
GOLD_HI = (255, 226, 140)
RED = (229, 86, 109)
DARK = (18, 16, 26)
GREY = (120, 116, 130)
SUIT_COL = {'S': (111, 168, 220), 'H': (229, 86, 109), 'D': (244, 185, 66), 'C': (95, 211, 141)}
CARD_SUIT_COL = {'S': (40, 44, 64), 'H': (200, 40, 62), 'D': (214, 120, 30), 'C': (34, 120, 74)}

# full-screen pick screens darken whatever is behind them this much (0-255), so its text doesn't show through
PICK_DIM = 238

# Settings > VOLUME cycles through these (0 is OFF)
VOLUME_STEPS = (0.0, 0.25, 0.5, 0.75, 1.0)

# demo build: a file named DEMO next to this one (tools/make_web_demo.py writes it) or
# HOUSEEDGE_DEMO=1 turns it on. A run is DEMO_ROUNDS rounds long, the Cashier sells only
# DEMO_SHOP, story mode and the skin shop are locked, and the secret code is off.
DEMO = os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'DEMO')) \
    or os.environ.get('HOUSEEDGE_DEMO') == '1'
DEMO_ROUNDS = 1
DEMO_SHOP = ('add', 'heal')

# secret: type this in the lobby to open the cutscene viewer (every story scene and
# ending, nothing saved). Set it to '' to turn the code off.
ADMIN_CODE = 'VIGORISH'

# the turning (Story Mode doc, "The turning"): a beaten enemy is a chip again and
# rolls back to the Cage. Cosmetic only; the chips Lucky collects are separate.
ROLL_CHIP_TIME = 1.2        # seconds from the kill until the chip has rolled away
ROLL_CHIP_SPEED = 3.4       # tiles per second as it leaves
ROLL_CHIP_CAP = 30          # most rolling chips on screen at once
ROLL_CHIP_DIR = (-1.0, -1.0)  # the Cage is always the same way: up the screen

# ------------------------------------------------------------------ player
PLAYER_SPEED = 120.0        # screen pixels per second
PLAYER_ACCEL_TIME = 0.08
PLAYER_PIPS = 4
PLAYER_RADIUS = 0.22
INVULN_TIME = 1.2
ARMOR_MAX = 3               # armor plates soak hits before your hearts do
ARMOR_REGEN_DELAY = 7.0     # seconds without being hit before armor reloads
ARMOR_RELOAD_STEP = 0.18    # seconds per plate while it reloads to full
MAX_EXTRA_LIVES = 2
DODGE_TIME = 0.25
DODGE_DIST = 4.0            # tiles
DODGE_IFRAMES = 0.2
DODGE_COOLDOWN = 0.8
COYOTE = 0.1
JUMP_BUFFER = 0.1
CANCEL_AFTER = 0.1          # attacks can be cancelled into a dodge/jump after this
COMBO_MAX = 5
COMBO_TIMEOUT = 1.5

# ---------------------------------------------------------------- weapons
def card_damage(rank):
    return 10 * rank


def card_cooldown(rank):
    return 0.3 + 0.02 * (rank - 2)


def card_reach_bonus(rank):
    return 1.0 + 0.04 * max(0, rank - 7)


SLASH_REACH = 2.5
SLASH_SPREAD = 110          # degrees
SHOT_RANGE = 12.0
SHOT_SPEED = 20.0           # tiles / s
SHOT_PIERCE = 5
WAVE_RADIUS = 1.5           # 3 tiles across
WAVE_PUSH = 1.6
DASH_DIST = 3.0
DASH_TIME = 0.16
DASH_IFRAMES = 0.2

WEAPON_NAME = {'S': 'SLASH', 'H': 'SHOT', 'D': 'SHOCKWAVE', 'C': 'DASH-STRIKE'}

# ------------------------------------------------------------------ rounds
def ante(floor):
    return 10 + 5 * floor


PREFLOP = [('CHECK', 1, 0), ('BET', 2, 1), ('SHOVE', 5, 3)]   # name, x ante, heat
HEAT_MAX = 5
MAX_RAISES = 3
STREETS = [('FLOP', 12, 3), ('TURN', 20, 1), ('RIVER', 25, 1)]  # name, meter points, cards
BET_WINDOW = 5.0            # real seconds to check / raise / fold
BET_SCALE = 0.06            # the fight crawls while you decide
REDRAW_EXTRA_TIME = 2.0     # extra river-window seconds while a board redraw is on offer
SLOWROLL_TIME = 4.0
SLOWROLL_SCALE = 0.1
SLOWROLL_CHARGE = 18.0      # points to fill (1 per fodder kill, 5 per elite)
SURGE_TIME = 15.0
SURGE_FODDER = 15
FOLD_HOLD = 1.0
NO_HIT_BONUS = 20

ROUND_FODDER = [60, 75, 90]
ROUND_MAX_ON_SCREEN = [20, 25, 30]
ROUND_ELITES = [0, 1, 2]
SCREEN_CAP = 60

# streak
STREAK_WIN = 0.1
STREAK_BOSS = 0.5
STREAK_FOLD = -0.5

# ---------------------------------------------------------------- enemies
# slug: suit, role, hp, speed (tiles/s), attack, chips, flying, radius, tell
ENEMIES = {
    'pawn_blade':    dict(name='PAWN BLADE', suit='S', elite=False, hp=20, speed=2.6, attack='lunge', chips=1, fly=False, r=0.3, tell=0.4),
    'slicer':        dict(name='SLICER', suit='S', elite=False, hp=15, speed=4.4, attack='pass', chips=1, fly=False, r=0.3, tell=0.4),
    'knight':        dict(name='KNIGHT', suit='S', elite=True, hp=120, speed=2.0, attack='charge', chips=5, fly=False, r=0.45, tell=0.6),
    'cherub':        dict(name='CHERUB', suit='H', elite=False, hp=25, speed=2.4, attack='shoot', chips=1, fly=True, r=0.3, tell=0.5),
    'seeker':        dict(name='SEEKER', suit='H', elite=False, hp=10, speed=3.4, attack='seek', chips=1, fly=True, r=0.25, tell=0.4),
    'heartbreaker':  dict(name='HEARTBREAKER', suit='H', elite=True, hp=100, speed=2.0, attack='spread', chips=5, fly=False, r=0.45, tell=0.6),
    'imp':           dict(name='IMP', suit='D', elite=False, hp=20, speed=3.0, attack='hop', chips=1, fly=False, r=0.3, tell=0.4),
    'cutter':        dict(name='CUTTER', suit='D', elite=False, hp=40, speed=2.4, attack='lunge', chips=2, fly=False, r=0.35, tell=0.45),
    'geode_brute':   dict(name='GEODE BRUTE', suit='D', elite=True, hp=160, speed=1.7, attack='slam', chips=5, fly=False, r=0.55, tell=0.6),
    'thug':          dict(name='THUG', suit='C', elite=False, hp=40, speed=1.8, attack='swing', chips=2, fly=False, r=0.4, tell=0.55),
    'sprout':        dict(name='SPROUT', suit='C', elite=False, hp=10, speed=2.6, attack='lunge', chips=1, fly=False, r=0.25, tell=0.4),
    'clover_shaman': dict(name='CLOVER SHAMAN', suit='C', elite=True, hp=90, speed=1.8, attack='summon', chips=5, fly=False, r=0.45, tell=0.5),
}
FODDER_BY_SUIT = {
    'S': ['pawn_blade', 'pawn_blade', 'slicer'],
    'H': ['cherub', 'seeker', 'seeker'],
    'D': ['imp', 'imp', 'cutter'],
    'C': ['thug', 'sprout', 'sprout'],
}
ELITE_BY_SUIT = {'S': 'knight', 'H': 'heartbreaker', 'D': 'geode_brute', 'C': 'clover_shaman'}
CLIMB_TIME = {'fodder': 0.6, 'elite': 0.2}
FREE_CLIMBERS = {'imp', 'slicer'}

# ---------------------------------------------------------------- floors
FLOORS = [
    dict(room='slots_floor', name='SLOTS FLOOR', suit='D', gimmick='reels', tint=(70, 20, 30)),
    dict(room='roulette_hall', name='ROULETTE HALL', suit='H', gimmick='roulette', tint=(60, 30, 20)),
    dict(room='craps_pit', name='CRAPS PIT', suit='C', gimmick='dice', tint=(20, 60, 40)),
    dict(room='blackjack_parlor', name='BLACKJACK PARLOR', suit='S', gimmick='blackjack', tint=(20, 30, 70)),
    dict(room='the_vault', name='THE VAULT', suit=None, gimmick='vault', tint=(50, 50, 60)),
]


def floor_info(floor):
    return FLOORS[(floor - 1) % 5]


def enemy_hp_mult(floor):
    return 1.0 + 0.15 * (floor - 1)


def enemy_count_mult(floor):
    return min(2.5, 1.0 + 0.10 * (floor - 1))


# ----------------------------------------------------------------- bosses
BOSSES = [
    dict(name='THE ONE-ARMED BANDIT', hp=1200, sprite='block_slot', scale=1.6, attacks=['lever', 'coins', 'jackpot']),
    dict(name='THE CROUPIER', hp=2200, sprite='block_spindle', scale=2.0, attacks=['ball', 'roulette', 'coins']),
    dict(name='SNAKE EYES', hp=3400, sprite='die', scale=2.2, attacks=['roll', 'roll', 'jackpot']),
    dict(name='THE DEALER', hp=4800, sprite='deck_box', scale=2.4, attacks=['cards', 'cards', 'lever']),
    dict(name='THE HOUSE', hp=8000, sprite=None, scale=1.0, attacks=[]),
]
ROYALS = {
    'S': dict(name='ACE OF SPADES', sprite='ace_of_spades', weak='D', attacks=['reap', 'execute', 'reap']),
    'H': dict(name='QUEEN OF HEARTS', sprite='queen_of_hearts', weak='C', attacks=['kiss', 'court', 'kiss']),
    'D': dict(name='JACK OF DIAMONDS', sprite='jack_of_diamonds', weak='S', attacks=['gems', 'garden', 'shatter']),
    'C': dict(name='KING OF CLUBS', sprite='king_of_clubs', weak='H', attacks=['uproot', 'swarm', 'uproot']),
}
BOSS_ARMOR = 0.25           # share of damage a boss takes while closed, from floor 5 on
BOSS_OPEN_TIME = 3.0
BOSS_SPAWN_EVERY = 15.0
BOSS_WEAK_BONUS = 1.25

# Early bosses are gentler and ramp up to the full values by floor 5:
#   floor:            1     2     3     4     5+
#   armor (dmg taken) 0.55  0.47  0.39  0.31  0.25
#   attack pace       x1.4  x1.3  x1.2  x1.1  x1.0  (bigger = slower)
#   adds every        24s   21s   18s   15s   15s
def boss_armor(floor):
    return max(BOSS_ARMOR, 0.55 - 0.08 * (floor - 1))


def boss_pace(floor):
    return max(1.0, 1.4 - 0.1 * (floor - 1))


def boss_spawn_every(floor):
    return max(BOSS_SPAWN_EVERY, 24.0 - 3.0 * (floor - 1))


def boss_for_floor(floor):
    return BOSSES[(floor - 1) % 5]


def boss_hp(floor):
    b = boss_for_floor(floor)
    loops = (floor - 1) // 5
    return int(b['hp'] * enemy_hp_mult(floor) * (1 + 0.5 * loops))


def boss_chips(floor):
    return 100 + 50 * floor


# ------------------------------------------------------------- slow roll
HAND_EFFECT_TEXT = [
    'KNOCKBACK BURST',
    'DAMAGE NOVA',
    'DOUBLE DAMAGE 5S',
    'FREEZE 2S',
    'CHAIN LIGHTNING',
    'HEAL 2 PIPS',
    'EXTRA LIFE',
    'SCREEN CLEAR',
    'INVULN + CLEAR',
    'CLEAR + DOUBLE CHIPS',
]
CHAIN_BONUS = 0.25

# ---------------------------------------------------------------- economy
CHIP_FODDER = 1
CHIP_ELITE = 5

# atk: how fast enemies attack (their cooldown between attacks is divided by it;
# wind-up tells are left alone so every attack stays readable)
MULTIPLIERS = [
    dict(label='X1', chips=1.0, hp=1.0, atk=1.0, heat=0, stakes_from=6, text='NORMAL CASINO'),
    dict(label='X1.5', chips=1.5, hp=1.2, atk=1.0, heat=0, stakes_from=6, text='+50% CHIPS, +20% ENEMY HP'),
    dict(label='X2', chips=2.0, hp=1.4, atk=1.0, heat=1, stakes_from=6, text='+100% CHIPS, TOUGHER CASINO'),
    dict(label='X3', chips=3.0, hp=1.75, atk=1.0, heat=2, stakes_from=3, text='+200% CHIPS, BRUTAL CASINO'),
]
# Past X3 the multiplier never ends: each tier is +1 chips multiplier, and enemies
# get this much more HP and attack rate per tier. Beating floor 5 unlocks the next.
MULT_ENDLESS_CHIPS = 1.0
MULT_ENDLESS_HP = 0.4
MULT_ENDLESS_ATK = 0.1


def multiplier(i):
    """The chips multiplier tier i: the table above, then endless tiers built from it."""
    if i < len(MULTIPLIERS):
        return MULTIPLIERS[i]
    top = MULTIPLIERS[-1]
    n = i - len(MULTIPLIERS) + 1
    chips = top['chips'] + MULT_ENDLESS_CHIPS * n
    hp = round(top['hp'] + MULT_ENDLESS_HP * n, 2)
    atk = round(top['atk'] + MULT_ENDLESS_ATK * n, 2)
    return dict(label=f'X{chips:g}', chips=chips, hp=hp, atk=atk, heat=top['heat'],
                stakes_from=top['stakes_from'], text=f'ENEMY HP X{hp:g}, ATK X{atk:g}')

SHOP = [
    dict(key='add', name='ADD A CARD', desc='PICK 1 OF 3', cost=40),
    dict(key='remove', name='REMOVE A CARD', desc='THIN YOUR DECK', cost=30),
    dict(key='wild', name='MAKE A WILD', desc='BURN 2 INTO A WILD', cost=60),
    dict(key='rule', name='HOUSE RULE', desc='PICK 1 OF 3', cost=120),
    dict(key='heal', name='HEAL 1 PIP', desc='', cost=50),
    dict(key='enhance', name='ENHANCE A CARD', desc='GOLD, GLASS, STEEL, LUCKY', cost=70),
]


def shop_items():
    """What the Cashier sells: everything, or the demo's short list."""
    return [i for i in SHOP if i['key'] in DEMO_SHOP] if DEMO else SHOP


def shop_price(base, floor, removals=0, key=''):
    extra = 10 * removals if key == 'remove' else 0
    return int(round((base + extra) * (1 + 0.25 * (floor - 1))))


HOUSE_RULES = {
    'loaded_dice': ('LOADED DICE', 'SLOW ROLL METER FILLS 20% FASTER'),
    'fire_sale': ('FIRE SALE', 'SLOW ROLL FLUSH ALSO GIVES 2S INVULN'),
    'card_counter': ('CARD COUNTER', "SEE THE HOUSE'S HIDDEN CARD AT THE RIVER"),
    'side_bet': ('SIDE BET', '+20% CHIPS, BUT MAX PIPS DROP TO 3'),
    'long_roll': ('LONG ROLL', 'DODGE GOES 2 TILES FARTHER'),
    'marked_deck': ('MARKED DECK', 'HEART SHOTS CURVE TOWARD ENEMIES'),
    'the_rake': ('THE RAKE', 'OVERKILL DAMAGE BECOMES CHIPS (1 PER 20)'),
    'hot_streak': ('HOT STREAK', 'NO-HIT ROUND WINS ADD +0.05 STREAK'),
    'insurance': ('INSURANCE', 'ONCE PER RUN, SURVIVE A LETHAL HIT'),
    'cut_down': ('CUT DOWN', 'WILDS COST 1 CARD TO BURN, NOT 2'),
    # ---- scoring rules: they feed the CHIPS x MULT payout and each other
    'pocket_pair': ('POCKET PAIR', '+3 MULT IF YOUR HOLE CARDS PAIR'),
    'suited_up': ('SUITED UP', '+2 MULT IF YOUR HOLE CARDS SHARE A SUIT'),
    'face_value': ('FACE VALUE', '+15 CHIPS PER J, Q, K THAT SCORES'),
    'bounty_hunter': ('BOUNTY HUNTER', '+2 CHIPS PER KILL THIS ROUND'),
    'flush_fund': ('FLUSH FUND', '+4 MULT ON STRAIGHTS AND FLUSHES'),
    'poker_face': ('POKER FACE', 'THE HOUSE FOLDS TO RAISES 2X AS OFTEN'),
    'high_stakes': ('HIGH STAKES', '+1 MULT PER RAISE THIS HAND'),
    'chain_reaction': ('CHAIN REACTION', '+1 MULT PER 10 IN YOUR BEST CHAIN'),
    'redraw_rebate': ('REDRAW REBATE', 'REDRAWS ALWAYS COST JUST 1X ANTE'),
    'royal_court': ('ROYAL COURT', 'X1.5 MULT FOR EACH J, Q, K THAT SCORES'),
    'all_in': ('ALL IN', 'SHOVE PREFLOP AND WIN: X3 MULT'),
    'gold_rush': ('GOLD RUSH', 'GOLD CARDS PAY 3X CHIPS'),
}
MAX_RULES = 5
# rarity: how often a rule shows up in the shop (the rest are common)
RULE_RARITY = {
    'card_counter': 'rare', 'side_bet': 'rare', 'insurance': 'rare', 'the_rake': 'rare',
    'flush_fund': 'rare', 'poker_face': 'rare', 'high_stakes': 'rare', 'chain_reaction': 'rare',
    'redraw_rebate': 'rare',
    'royal_court': 'legendary', 'all_in': 'legendary', 'gold_rush': 'legendary',
}
RARITY_WEIGHT = {'common': 70, 'rare': 25, 'legendary': 5}
RARITY_COL = {'common': (200, 200, 210), 'rare': (90, 170, 255), 'legendary': (255, 170, 40)}


def rule_rarity(k):
    return RULE_RARITY.get(k, 'common')


# card enhancements, bought in the shop and stuck to one deck card
ENHANCEMENTS = {
    'gold': ('GOLD', '+25 CHIPS WHEN IT SCORES', (255, 200, 60)),
    'glass': ('GLASS', 'X2 MULT WHEN IT SCORES AND X2 DAMAGE. 1 IN 4 TO SHATTER', (150, 220, 255)),
    'steel': ('STEEL', '+1 MULT WHENEVER IT IS DEALT TO YOU', (175, 185, 200)),
    'lucky': ('LUCKY', 'WHEN IT SCORES: 1 IN 3 FOR +5 MULT', (95, 211, 141)),
}
GOLD_CHIPS = 25
GLASS_SHATTER = 0.25

# ---------------------------------------------------------------- bluffing
# When you raise in a betting window, the House may fold instead of calling.
# Chance by street (flop, turn, river) when the House has nothing of its own
# (its hole cards don't improve on the board), and when it holds just a pair.
HOUSE_FOLD_NOTHING = (0.30, 0.40, 0.50)
HOUSE_FOLD_PAIR = (0.12, 0.10, 0.08)
HOUSE_FOLD_PER_RAISE = 0.25       # each earlier raise this hand adds 25% more pressure
HOUSE_FOLD_FLOOR = 0.08           # deeper floors fold 8% less often per floor (down to half)

# ------------------------------------------------------------ explanations
# Plain-English text for the shop info box, the House Rule picker and the
# help pages. Keep these in step with the numbers above and in world.py.
SHOP_INFO = {
    'add': "PICK 1 OF 3 NEW CARDS FOR YOUR DECK. SUIT IS THE WEAPON: ~s SLASH, ~h SHOT, "
           "~d SHOCKWAVE, ~c DASH. RANK IS THE POWER: A 2 HITS FOR 20, AN ACE FOR 140. "
           "NOW AND THEN A WILD SHOWS UP.",
    'remove': "THROW 1 CARD OUT OF YOUR DECK FOR GOOD. A SMALLER DECK DEALS YOU YOUR BEST "
              "CARDS MORE OFTEN. COSTS A LITTLE MORE EACH TIME.",
    'wild': "MELT 2 DECK CARDS INTO 1 WILD. A WILD COUNTS AS WHATEVER CARD MAKES YOUR BEST "
            "POKER HAND, AND FIGHTS AS AN 8. (CUT DOWN: MELTS ONLY 1.)",
    'rule': "PICK 1 OF 3 HOUSE RULES: PERKS THAT LAST THE WHOLE RUN. YOU CAN HOLD UP TO 5. "
            "BLUE ONES ARE RARE, ORANGE ONES LEGENDARY.",
    'heal': "GET 1 HEART BACK. NOT SOLD IN THE VAULT.",
    'enhance': "PICK 1 OF 3 ENHANCEMENTS, THEN THE DECK CARD TO PUT IT ON. GOLD ADDS CHIPS, "
               "GLASS DOUBLES MULT (BUT CAN BREAK), STEEL ADDS MULT, LUCKY MIGHT ADD A LOT.",
}
HOUSE_RULE_INFO = {
    'loaded_dice': "THE SLOW ROLL METER (Q) CHARGES 20% FASTER FROM KILLS, SO YOU CAN CASH POKER "
                   "HANDS MORE OFTEN.",
    'fire_sale': "CASHING A FLUSH IN THE SLOW ROLL ALSO MAKES YOU UNTOUCHABLE FOR 2 SECONDS.",
    'card_counter': "WHEN THE RIVER LANDS YOU SEE THE HOUSE'S FACE-DOWN CARD FOR 2 SECONDS. "
                    "KNOW WHEN TO RAISE AND WHEN TO FOLD.",
    'side_bet': "EVERY CHIP PAYS 20% MORE, BUT YOU CAN ONLY HOLD 3 HEARTS. HIGH RISK, HIGH REWARD.",
    'long_roll': "YOUR DODGE ROLL (SHIFT) GOES 2 TILES FARTHER. GREAT FOR SLIPPING OUT OF CROWDS.",
    'marked_deck': "~h SHOT BOLTS BEND TOWARD THE NEAREST ENEMY, SO SLOPPY AIM STILL HITS.",
    'the_rake': "DAMAGE PAST WHAT IT TAKES TO KILL BECOMES CHIPS: 1 PER 20 EXTRA. "
                "BIG CARDS ON SMALL ENEMIES PAY OUT.",
    'hot_streak': "WIN A ROUND WITHOUT GETTING HIT (ARMOR COUNTS) AND YOUR STREAK GETS AN "
                  "EXTRA +0.05.",
    'insurance': "THE FIRST HIT THAT WOULD BUST YOU THIS RUN LEAVES YOU ON 1 HEART INSTEAD. "
                 "WORKS ONCE.",
    'cut_down': "MAKE A WILD MELTS ONLY 1 CARD INSTEAD OF 2, SO WILDS COST LESS DECK.",
    'pocket_pair': "WIN WITH TWO HOLE CARDS OF THE SAME RANK FOR +3 MULT. THIN YOUR DECK TO "
                   "PAIR UP MORE OFTEN.",
    'suited_up': "WIN WITH BOTH HOLE CARDS IN ONE SUIT FOR +2 MULT. GREAT WITH FLUSH FUND.",
    'face_value': "EVERY JACK, QUEEN OR KING IN YOUR WINNING HAND ADDS +15 CHIPS. STACKS WITH "
                  "ROYAL COURT.",
    'bounty_hunter': "EVERY KILL THIS ROUND ADDS +2 CHIPS TO A WINNING PAYOUT. LONG FIGHTS PAY.",
    'flush_fund': "WINNING WITH A STRAIGHT, FLUSH OR BETTER ADDS +4 MULT.",
    'poker_face': "WHEN YOU RAISE, THE HOUSE IS TWICE AS LIKELY TO FOLD A WEAK HAND. BLUFF BIG.",
    'high_stakes': "EVERY RAISE YOU MADE THIS HAND ADDS +1 MULT IF YOU WIN. RAISE, RAISE, RAISE.",
    'chain_reaction': "YOUR BEST KILL CHAIN THIS ROUND ADDS +1 MULT FOR EVERY 10 KILLS IN IT.",
    'redraw_rebate': "HOLE-CARD AND BOARD REDRAWS NEVER GET PRICIER: ALWAYS 1X ANTE.",
    'royal_court': "EACH JACK, QUEEN OR KING IN YOUR WINNING HAND MULTIPLIES YOUR MULT BY 1.5. "
                   "THREE OF THEM IS X3.4.",
    'all_in': "SHOVE BEFORE THE FIGHT AND WIN THE HAND: YOUR MULT IS TRIPLED.",
    'gold_rush': "GOLD CARDS ADD 75 CHIPS INSTEAD OF 25 WHEN THEY SCORE.",
}
POKER_INFO = [
    ("BLUFFING", "WHEN YOU RAISE AFTER THE FLOP, TURN OR RIVER, THE HOUSE MAY FOLD A WEAK HAND. "
                 "YOU WIN THE POT ON THE SPOT, NO SHOWDOWN, AND IT SHOWS WHAT IT HAD. IT FOLDS "
                 "MORE ON LATER STREETS AND AFTER MORE RAISES, AND NEVER IN BOSS ROUNDS."),
    ("OUTS", "THE BETTING WINDOW COUNTS YOUR OUTS: UNSEEN CARDS THAT WOULD IMPROVE YOUR HAND, "
             "AND THE ODDS OF HITTING ONE BY THE RIVER. CHASE GOOD ODDS, FOLD BAD ONES."),
    ("THE PAYOUT", "WIN A HAND AND IT PAYS CHIPS X MULT. CHIPS START AT YOUR STAKE, MULT AT YOUR "
                   "HAND (PAIR 1, TRIPS TO FLUSH 2, FULL HOUSE+ 4). HOUSE RULES AND ENHANCED "
                   "CARDS ADD TO BOTH, THEN YOUR STREAK MULTIPLIES IT ALL."),
]
# what board cards do to each weapon (see World._slash/_shot/_wave/_dash)
WEAPON_INFO = {
    'S': dict(base='SWIPES A 110 DEG ARC IN FRONT OF YOU.',
              suit='EACH ~s ON THE BOARD: ARC +30 DEG (MAX 220).',
              rank='SAME RANK ON THE BOARD: FULL 360 SPIN.'),
    'H': dict(base='FIRES A BOLT THAT PIERCES 5 ENEMIES.',
              suit='EACH ~h ON THE BOARD: +1 BOLT PER SHOT.',
              rank='SAME RANK ON THE BOARD: BOLTS SPLIT IN 2 ON HIT.'),
    'D': dict(base='A RING AROUND YOU, 3 TILES ACROSS. KNOCKS BACK.',
              suit='EACH ~d ON THE BOARD: RING +1 TILE WIDER.',
              rank='SAME RANK ON THE BOARD: LEAVES FIRE FOR 2S.'),
    'C': dict(base='DASH 3 TILES, HITTING ALL YOU PASS.',
              suit='EACH ~c ON THE BOARD: DASH +2 TILES.',
              rank='SAME RANK ON THE BOARD: AN AFTERIMAGE DASHES AGAIN.'),
}
RANK_INFO = ("RANK IS POWER: 10 DAMAGE PER RANK (J 11, Q 12, K 13, A 14). HIGH CARDS ALSO REACH "
             "A BIT FARTHER BUT REFIRE A BIT SLOWER. WILDS FIGHT AS AN 8 AND NEVER COUNT AS A "
             "RANK MATCH.")


def upgrade_tags(suit, n_suit, rank_match):
    """Short live readouts for one hole card's board upgrades, e.g. ['ARC 170 +2~s', '360 SPIN']."""
    pip = '~' + suit.lower()
    out = []
    if n_suit:
        stat = {'S': f'ARC {min(220, SLASH_SPREAD + 30 * n_suit)}',
                'H': f'{1 + n_suit} BOLTS',
                'D': f'RING {int(WAVE_RADIUS * 2 + n_suit)} TILES',
                'C': f'DASH {int(DASH_DIST + 2 * n_suit)} TILES'}[suit]
        out.append(f'{stat} +{n_suit}{pip}')
    if rank_match:
        out.append({'S': '360 SPIN', 'H': 'SPLIT BOLTS', 'D': 'FIRE RING', 'C': 'AFTERIMAGE'}[suit])
    return out

# ------------------------------------------------------------------ skins
# Lucky's skins (mocdocs/House_Edge_Skins): bought in the lobby Shop with
# vault chips, one worn per run, each with a passive (and maybe a catch).
# Accessories are separate: cosmetic only, and they stack on top.
SKIN_RARITY = {
    'COMMON': ((200, 196, 210), 800),
    'RARE': ((90, 170, 255), 2500),
    'EPIC': ((190, 110, 255), 6000),
    'LEGENDARY': ((255, 200, 60), 15000),
}
SKIN_LOCK = {'bad_luck': 10, 'neon': 10}     # deepest floor reached before you can buy it
# key: (name, rarity, short passive, short catch, passive, catch)
SKINS = {
    'snowshoe': ('SNOWSHOE', 'COMMON', 'SPADES +15% DMG', None,
                 'SPADES (SLASH) DEAL 15% MORE DAMAGE.', None),
    'calico': ('CALICO', 'COMMON', 'HEARTS +15% DMG', None,
               'HEARTS (SHOT) DEAL 15% MORE DAMAGE.', None),
    'orange_tabby': ('ORANGE TABBY', 'COMMON', 'DIAMONDS +15% DMG', None,
                     'DIAMONDS (SHOCKWAVE) DEAL 15% MORE DAMAGE.', None),
    'russian_blue': ('RUSSIAN BLUE', 'COMMON', 'CLUBS +15% DMG', None,
                     'CLUBS (DASH-STRIKE) DEAL 15% MORE DAMAGE.', None),
    'tuxedo': ('TUXEDO', 'COMMON', 'DODGE COOLDOWN 0.6S', None,
               'DODGE COOLDOWN DROPS FROM 0.8 TO 0.6 SECONDS.', None),
    'bellhop': ('BELLHOP', 'COMMON', 'CHIP MAGNET X2, +20% CHIP DROPS', None,
                'CHIPS FLY TO LUCKY TWICE AS FAST, AND KILLS DROP 20% MORE CHIPS.', None),
    'croupier': ('CROUPIER', 'RARE', 'DEAL METER 20% FASTER', None,
                 'THE DEAL METER FILLS 20% FASTER, SO THE FLOP, TURN AND RIVER COME SOONER.', None),
    'card_counter': ('CARD COUNTER', 'RARE', 'SEE THE COLOR OF THE HIDDEN HOUSE CARD', None,
                     "THE HOUSE'S HIDDEN CARD SHOWS ITS COLOR (RED OR BLACK) ALL ROUND.", None),
    'bouncer': ('BOUNCER', 'RARE', '5 HEARTS', 'DODGE 1.0S',
                'LUCKY HAS 5 HEARTS INSTEAD OF 4.', 'DODGE COOLDOWN RISES TO 1.0 SECOND.'),
    'magician': ('MAGICIAN', 'RARE', 'FREE REDRAW EVERY ROUND', None,
                 'YOUR FIRST HOLE-CARD REDRAW (R) EVERY ROUND IS FREE.', None),
    'ninja': ('NINJA', 'RARE', 'DASH AFTERIMAGE HITS, DASH CD -20%', None,
              'THE DASH-STRIKE LEAVES AN AFTERIMAGE THAT HITS FOR HALF DAMAGE, AND DASH COOLDOWN DROPS 20%.',
              None),
    'samurai': ('SAMURAI', 'RARE', 'SLASH 30% WIDER, REACHES 2 LEVELS', None,
                'SLASHES ARE 30% WIDER AND REACH TWO LEVELS UP OR DOWN.', None),
    'cowboy': ('COWBOY', 'RARE', 'QUICK DRAW: FIRST SHOT EACH STREET X3', None,
               'QUICK DRAW: THE FIRST ATTACK AFTER EACH STREET LANDS DEALS TRIPLE DAMAGE.', None),
    'wizard': ('WIZARD', 'RARE', 'SLOW ROLL CHARGES 25% FASTER', None,
               'THE SLOW ROLL (Q) CHARGES 25% FASTER.', None),
    'pit_boss': ('PIT BOSS', 'EPIC', '+30% ELITES, PICK FROM 3', 'ENEMIES +10% HP',
                 'ELITES APPEAR 30% MORE OFTEN, AND ELITE PICKS OFFER 3 CARDS INSTEAD OF 2.',
                 'EVERY ENEMY HAS 10% MORE HEALTH.'),
    'high_roller': ('HIGH ROLLER', 'EPIC', 'SHOWDOWN PAYS ONE TIER UP', 'ANTE X2',
                    'SHOWDOWN PAYOUTS STEP UP A TIER: 2X BECOMES 3X, 3X BECOMES 5X, 5X BECOMES 8X.',
                    'THE ANTE IS DOUBLED.'),
    'pirate': ('PIRATE', 'EPIC', 'ELITE KILLS ADD 10% TO POT', 'CAGE SHOP +25%',
               'EVERY ELITE KILL ADDS 10% TO THE POT.', 'THE CAGE SHOP COSTS 25% MORE.'),
    'robo_lucky': ('ROBO LUCKY', 'EPIC', 'SLOW ROLL LASTS 6S', 'FLUSH NO LONGER HEALS',
                   'THE SLOW ROLL LASTS 6 SECONDS INSTEAD OF 4.', 'A FLUSH NO LONGER HEALS.'),
    'ghost': ('GHOST', 'EPIC', 'BUST ONCE, COME BACK AS A GHOST', '3 HEARTS',
              'ONCE PER RUN, BUSTING TURNS LUCKY INTO A GHOST FOR 8 SECONDS. 5 KILLS AS A GHOST REVIVE HIM '
              'AT 1 HEART.', 'LUCKY HAS 3 HEARTS INSTEAD OF 4.'),
    'sphynx': ('SPHYNX', 'EPIC', 'HOUSE CARD FLIPS ON THE TURN', 'FOLD RETURNS 0',
               "THE HOUSE'S HIDDEN CARD FLIPS WHEN THE TURN LANDS, NOT AT SHOWDOWN.", 'FOLDING RETURNS NOTHING.'),
    'maneki_neko': ('MANEKI-NEKO', 'LEGENDARY', '+1 EXTRA LIFE, FOLDS KEEP STREAK', None,
                    'START EVERY RUN WITH AN EXTRA LIFE, AND FOLDING NEVER LOWERS THE STREAK.', None),
    'golden_lucky': ('GOLDEN LUCKY', 'LEGENDARY', 'PAYOUTS X1.5, STREAK STARTS X1.5', 'ENEMIES +25% HP',
                     'EVERY CHIP PAYOUT IS MULTIPLIED BY 1.5, AND THE STREAK STARTS AT X1.5.',
                     'ENEMIES HAVE 25% MORE HEALTH.'),
    'bad_luck': ('BAD LUCK', 'LEGENDARY', 'HOUSE CARDS 1 RANK LOWER', 'HITS COST 2 HEARTS',
                 "AT SHOWDOWN, THE HOUSE'S CARDS COUNT ONE RANK LOWER.", 'EVERY HIT COSTS 2 HEARTS.'),
    'neon': ('NEON', 'LEGENDARY', '2ND HOLE CARD IS WILD', 'NO HOUSE UPCARD',
             "LUCKY'S SECOND HOLE CARD IS WILD FOR BUILDING HANDS EVERY ROUND.",
             'THE HOUSE NEVER SHOWS AN UPCARD.'),
}
SKIN_SUIT_DMG = {'snowshoe': 'S', 'calico': 'H', 'orange_tabby': 'D', 'russian_blue': 'C'}
SKIN_SUIT_BONUS = 1.15
HIGH_ROLLER_TIER = {2: 3, 3: 5, 5: 8}
GHOST_TIME = 8.0
GHOST_KILLS = 5


def skin_name(k):
    return SKINS[k][0] if k in SKINS else 'LUCKY'


def skin_col(k):
    return SKIN_RARITY[SKINS[k][1]][0] if k in SKINS else (200, 196, 210)


def skin_price(k):
    return SKIN_RARITY[SKINS[k][1]][1]


STAKES = {
    'quick_hands': ('QUICK HANDS', 'ENEMIES MOVE 10% FASTER'),
    'short_fuse': ('SHORT FUSE', 'SLOW ROLL LASTS 0.5S LESS'),
    'tight_tells': ('TIGHT TELLS', 'ENEMY TELLS 0.05S SHORTER'),
    'late_arrivals': ('LATE ARRIVALS', 'FINAL SURGE LASTS 5S LONGER'),
    'thin_shop': ('THIN SHOP', 'THE CAGE OFFERS 2 CHOICES, NOT 3'),
    'cold_deck': ('COLD DECK', 'THE HOUSE SHOWS NO UPCARD'),
}

CASHIER_LINES = [
    "THE HOUSE ALWAYS WINS. USUALLY.",
    "CASH OUT, KITTY. NOBODY WILL THINK LESS OF YOU.",
    "DEEPER FLOORS, BIGGER POTS. BIGGER CLAWS TOO.",
    "THAT STREAK WON'T LAST FOREVER.",
    "ONE MORE FLOOR? THEY ALL SAY THAT.",
    "THE ELEVATOR ONLY GOES DOWN FROM HERE.",
]
# the shop stop between ordinary rounds
BREAK_LINES = [
    "STOCK UP, KITTY. THE NEXT HAND WON'T WAIT.",
    "CHIPS ARE FOR SPENDING. MOSTLY.",
    "A THINNER DECK HITS HARDER. JUST SAYING.",
    "THE HOUSE NOTICED THAT LAST HAND.",
    "BUY SOMETHING SHINY. YOU'VE EARNED IT.",
    "THE DEALER'S SHUFFLING. MAKE IT QUICK.",
]

# ------------------------------------------------------------- dopamine
CRIT_DMG = 180              # a hit this big crunches, flashes gold and kicks the camera
KILL_PITCH_EVERY = 2        # kill chain steps per rung of the kill-bell ladder (16 rungs)
KILL_SOUND_GAP_MS = 35      # kills closer than this share one bell, so AoE doesn't clip
MULTI_KILL_WINDOW = 0.35    # seconds between kills that still count as one multi-kill
MULTI_KILL_TIERS = {2: 'DOUBLE!', 3: 'TRIPLE!', 4: 'QUAD!', 5: 'MULTI KILL!', 8: 'MASSACRE!',
                    12: 'ANNIHILATION!', 20: 'HOUSE CLEANING!'}
CHAIN_MILESTONES = {25: 'ON FIRE!', 50: 'UNSTOPPABLE!', 100: 'LEGENDARY!', 200: 'GODLIKE!'}
CLOSE_CALL_CHARGE = 2       # slow roll charge for dodging through a hit

# ------------------------------------------------------------ accessories
# Which part of Lucky each accessory sits on. The art is cut for the 16x24
# front (S) idle frame; every other frame finds its head by matching pixels
# against its facing's idle frame, so accessories ride every bob, crouch,
# jump, attack and hit.
ACCESSORY_ZONE = {'crown': 'head', 'shades': 'eyes', 'monocle': 'eyes',
                  'bow_tie': 'neck', 'gold_chain': 'neck', 'bandana': 'neck'}
# Seen from behind, these leave only their top row (the strap) showing.
ACCESSORY_BACK_STRAP = {'gold_chain', 'bandana'}
# Per facing and zone: (mode, dx, dy) from the front placement, or None to
# hide it. 'front' draws the art as is, 'side' keeps only its near (right)
# half, 'back' keeps only the strap. West facings are East, mirrored.
ACCESSORY_FACING = {
    'S': {'head': ('front', 0, 0), 'eyes': ('front', 0, 0), 'neck': ('front', 0, 0)},
    'SE': {'head': ('front', 1, 0), 'eyes': ('front', 1, 0), 'neck': ('front', 1, 0)},
    'E': {'head': ('front', 1, 0), 'eyes': ('side', -1, 0), 'neck': ('side', 1, 0)},
    'NE': {'head': ('front', 1, 0), 'eyes': None, 'neck': ('back', 1, 0)},
    'N': {'head': ('front', 0, 0), 'eyes': None, 'neck': ('back', 0, 0)},
}
