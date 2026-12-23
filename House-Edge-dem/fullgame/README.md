# House Edge (pygame-ce build)

Every round is a hand of Texas Hold'em played against the House while a swarm attacks you. Your two hole cards are your weapons, your kills deal the board, and on every street you bet that you can survive the swarm and beat the House's hand. The full design is in `../mocdocs/House Edge — Game Design Document.md`.

## Run it

```
pip install -r requirements.txt
python main.py
```

F11 toggles fullscreen and F10 toggles the CRT effect. Saves and settings live in `%APPDATA%/HouseEdge`.

## Controls

| Action | Keyboard and mouse | Gamepad |
| --- | --- | --- |
| Move | W A S D | Left stick |
| Aim | Mouse or arrow keys | Right stick |
| Pick card 1 / card 2 (stays picked until you switch) | Z / C | X / Y |
| Switch to the other card | Right click | X / Y |
| Fire the picked card | Automatic when a foe is near, or hold X / left click (auto-fire can be turned off in Settings) | RT |
| Jump | Space | A |
| Dodge | Shift | RB |
| Slow Roll | Q (then 1 to 4, or click a hand) | B |
| Redraw both hole cards (as often as you like; the fee climbs 1x, 2x, 3x the ante each round) | R | LT |
| Redraw the whole board (river window, only when you have nothing) | R | LT |
| Betting window | Z check, C raise, hold G to fold | X, Y, hold LB |
| Pause | Esc | Start |

## Last chance at the river

If your best hand is still just HIGH CARD when the river lands, the river betting window offers a purple REDRAW button (R). It burns all five board cards, never your hole cards, and deals five fresh ones from the House shoe, and the window's timer resets. You can keep redrawing while you still have nothing, but the fee climbs every time: 1x, then 2x, then 3x the ante, and it goes to the House, not the pot. The House plays the same board at Showdown, so a redraw can help it too. `REDRAW_EXTRA_TIME` in `content.py` sets how much extra time the window gives you to decide.

## Poker skill

- **Bluffing.** Raise in a betting window and the House may fold instead of calling. You win the pot on the spot, no showdown, and the Showdown screen shows what it had. It only folds hands its own hole cards don't help (or a lone pair), folds more on later streets and after more raises, folds less on deeper floors, and never folds in a boss round. Tune `HOUSE_FOLD_*` in `content.py`.
- **Outs and odds.** On the flop and turn, the betting window shows your hand, the House's face-up card, how many unseen cards would improve you, the chance of hitting one by the river, and which hands they make. A card that just pairs the board (and plays for everyone) doesn't count. The House shoe is a fresh 52-card deck, so your own hole cards can still turn up in it.

## The payout: CHIPS x MULT

A win pays **CHIPS x MULT** on top of your stake back. CHIPS starts at your stake; MULT starts at your hand (pair 1, trips/straight/flush 2, full house and up 4, more in a boss round). Every bonus lands in its box one at a time, then your streak and table multiply the MULT, and the two boxes slam together. With no rules or enhancements this pays exactly what the old tally did. Your biggest single payout is saved, and beating it stamps NEW BEST HAND!

## Builds

- **House Rules** now come in three rarities: common, rare (blue) and legendary (orange, shiny, with a sound sting). Twelve of them feed the payout and each other: Pocket Pair, Suited Up, Face Value, Bounty Hunter, Flush Fund, Poker Face, High Stakes, Chain Reaction, Redraw Rebate, Royal Court, All In and Gold Rush.
- **ENHANCE A CARD** (shop) puts an enhancement on one deck card: Gold (+25 chips when it scores), Glass (x2 mult and x2 damage, 1 in 4 to shatter), Steel (+1 mult whenever it's dealt to you) or Lucky (1 in 3 for +5 mult). Enhanced cards wear a coloured rim.
- HOW TO PLAY has pages for poker and the payout, weapons, the shop, and every House Rule.

## Skins and accessories

The lobby **Shop** has two tabs, paid from the vault:

- **SKINS** (24 of them, from `mocdocs/House_Edge_Skins`) change how Lucky looks and give him a passive for the run. Some come with a catch. Rarities and prices: Common 800, Rare 2,500, Epic 6,000, Legendary 15,000. BAD LUCK and NEON unlock once you've reached floor 10.
  - Click a tile to read it, then click it again (or the button) to buy, wear or take it off.
  - Hovering a tile tries it on the big Lucky.
  - Lucky wears one skin per run. Switch between the ones you own with the arrows under him in the lobby.
- **ACCESSORIES** (bow tie, shades, crown...) are cosmetic only and stack on top of any skin. They're fitted to every animation frame. Each frame's head offset is found by matching its silhouette against that facing's idle frame, so the accessory rides every bob, crouch, jump, swing and dance step and flashes with Lucky on a hit. They also turn with Lucky: shades and monocles show a side lens in profile and hide from behind, a chain or bandana shows only its strap from behind, and a crown rests on top of a skin's hat. `ACCESSORY_ZONE` and `ACCESSORY_FACING` in `content.py` set where each one sits per facing.

The passives:

| | Skins |
| --- | --- |
| Suit damage | Snowshoe, Calico, Orange Tabby and Russian Blue each give one suit's weapon +15% damage. |
| Movement and fighting | **Tuxedo:** dodge cooldown 0.6 s.<br>**Bouncer:** 5 hearts, but dodge 1.0 s.<br>**Ninja:** the dash leaves a half-damage afterimage, and dash cooldown drops 20%.<br>**Samurai:** slashes are 30% wider and reach two levels up or down.<br>**Cowboy:** the first attack after each street hits x3. |
| Meters | **Croupier:** the deal meter fills 20% faster.<br>**Wizard:** the Slow Roll charges 25% faster.<br>**Robo Lucky:** the Slow Roll lasts 6 s, but a flush no longer heals. |
| Cards and poker | **Card Counter:** you see the colour of the House's hidden card.<br>**Magician:** your first hole-card redraw each round is free.<br>**Sphynx:** the House's hidden card flips on the turn, but folding returns nothing.<br>**Bad Luck:** the House's cards count one rank lower at Showdown, but every hit costs 2 hearts.<br>**Neon:** your second hole card is wild for hands (it still fights as itself), but the House shows no upcard. |
| Chips and payouts | **Bellhop:** chips fly home twice as fast, and kills pay 20% more.<br>**High Roller:** payouts step up a tier (2x to 3x, 3x to 5x, 5x to 8x), but the ante doubles.<br>**Pirate:** elite kills add 10% to the pot, but the Cage costs 25% more.<br>**Golden Lucky:** every chip payout is x1.5 and the streak starts at x1.5, but enemies have +25% HP. |
| Survival | **Pit Boss:** 30% more elites, and elite picks offer 3 cards, but enemies have +10% HP.<br>**Ghost:** 3 hearts, but once a run busting makes you a ghost for 8 s, and 5 kills bring you back on 1 heart.<br>**Maneki-Neko:** start with an extra life, and folding never lowers the streak. |

The skin data lives in `SKINS` in `content.py`; the passives are wired through `RoundState` in `states.py` and `World.fire` in `world.py`. HOW TO PLAY has three pages that list every skin.

## Staying alive

Three blue armor plates under your hearts soak hits before your hearts do. A hit on armor flashes blue and costs you nothing else: your combo and kill chain survive. Go 7 seconds without being hit and the plates click back in one by one until the armor is full again. Tune `ARMOR_MAX`, `ARMOR_REGEN_DELAY` and `ARMOR_RELOAD_STEP` in `content.py`.

## Files

| File | What it does |
| --- | --- |
| `engine.py` | The generic engine. Handles the window, integer scaling, the fixed 60 Hz loop, time scale and hit-stop, the state stack and the input action map (keyboard, mouse, gamepad). Also covers heightmap physics (gravity, jumping, ledges, stairs, collision, crowd separation), the iso projection and camera, the spatial hash, assets, the pixel font, the synth, saves and the CRT pass. |
| `animations.py` | All the juice: easing, tweens, springs, sprite frames, squash and stretch, shake, flashes, particles, pop-up numbers, slot-machine tallies, stamps, juicy cards and attack effects. |
| `poker.py` | Cards, decks, the hand evaluator (with wilds) and the Slow Roll hand finder. Run `python poker.py` to self-test. |
| `content.py` | Every tunable number and data table from the design doc. |
| `world.py` | The fight: Lucky, the 12 enemies, bosses and Royals, the four suit weapons, projectiles, hazards, chips, props and flow-field pathing. |
| `ui.py` | Card art, animated buttons, the living felt, the paw cursor and the HUD. |
| `states.py` | Every screen: lobby, shop, settings, the round director, preflop, betting windows, Slow Roll, Showdown tally, Cage, bust and cash-out. |
| `main.py` | Entry point, the sound bank and the music loop. |
| `tools/export_assets.py` | Re-bakes `assets/` from the art pipeline in `mocdocs` (needs Pillow, numpy and scipy; the game itself doesn't). It also writes each room's occluder masks, so raised blocks and furniture draw in front of anything behind them. `--rooms` re-bakes only the rooms. |
| `tools/export_skins.py` | Bakes Lucky's 24 skins into `assets/skins/<skin>/`. It recolours every frame of every Lucky sheet, paints the markings and clothes on the fur, puts hats on every facing and the full outfit on the camera-facing frames, then rebuilds the hurt flashes. It needs Pillow and `mocdocs/House_Edge_Skins`. Skinned frames are 20x28 so hats fit. |
| `tools/smoke_test.py` | A headless bot that plays a run and saves screenshots. |

## Where the numbers go up

- Every chip pickup is multiplied by your streak and pops gold, and the chip counter rolls up with a click that climbs a scale.
- Kill chains pay bonus chips every 10 kills, and switching between your two cards builds a combo of up to x5 that deals the board faster.
- The Showdown tally rolls stake, then hand multiplier, then streak, then bonuses, into a TOTAL that slams into your stack. The streak multiplier then ticks up.
- Board cards that match your weapons upgrade them on the spot: wider slashes, more bolts, 360 spins, splitting shots. A live readout over your hole cards (e.g. `ARC 170 +2`, `360 SPIN`) shows what the board is doing for the card you've picked.
- Every upgrade is explained in game. Hover a shop item to read what it does and why it's greyed out. Hover a House Rule or a card when picking one. HOW TO PLAY has pages for weapon upgrades, the shop and every House Rule (left and right to flip). The text lives in `SHOP_INFO`, `HOUSE_RULE_INFO`, `WEAPON_INFO` and `RANK_INFO` in `content.py`.
- After every ordinary round you stop at the Cashier to spend chips in the shop (add or remove cards, make wilds, House Rules, heals), then play the next round.
- Every kill rings a bell that climbs a pentatonic ladder as your kill chain grows, so a long no-hit streak literally sounds higher. Kills on the same frame share one bell so area attacks don't clip.
- Kills in quick succession call out DOUBLE!, TRIPLE!, QUAD!, MULTI KILL!, MASSACRE!, ANNIHILATION! and HOUSE CLEANING!, each tier replacing the last with a rising arpeggio, sparkles and, at the top tiers, a ring, shake and flash.
- Chain milestones (25 ON FIRE!, 50 UNSTOPPABLE!, 100 LEGENDARY!, 200 GODLIKE!) play a fanfare with confetti.
- When a new board card improves your made hand, its name pops over Lucky with that hand's chord sting. A straight or better adds a shimmer, flash and confetti.
- Boosted hits (180+ damage) crunch with gold sparks. Elite kills boom with an ELITE DOWN! callout. Hitting COMBO X5 bursts MAX COMBO!.
- Rolling clean through an attack during a dodge's i-frames freezes for a beat, calls CLOSE CALL! and adds Slow Roll charge.
- Kills, chips and big moments throw twinkling star sparkles. Topping out the chip tick ladder rings CHA-CHING!. Tune it all in the dopamine block at the end of `content.py`.
- After each boss, the Cage asks the real question: bank the chips into the Vault, or go one floor deeper.
