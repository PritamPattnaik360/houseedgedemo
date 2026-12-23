# House Edge (demo)

**A casino you fight.** Every round is a hand of Texas Hold'em against the House, played while a swarm attacks you. Lucky, an angry black cat in a green dealer's visor, fights with his two hole cards. Your kills deal the flop, turn and river, and on every street you bet that you can survive the swarm and beat the House's hand.

## ▶ [Play the demo in your browser](https://pritampattnaik360.github.io/houseedgedemo/)

Nothing to download or install. It runs in Chrome, Edge, Firefox or Safari on a computer with a keyboard (a gamepad works too). Click the page once to start; the first load takes a few seconds. Your progress is saved in your browser.

![The lobby](screenshots/lobby.png)

## What's in the demo

- **The tutorial:** one coached round that teaches everything.
- **Endless mode up to the floor 1 boss:** beat the One-Armed Bandit to finish the demo and bank your chips.
- The Cashier between rounds: new cards, house rules and card enhancements.

The full game goes down five floors past five bosses to the Vault, adds a shop of 24 skins for Lucky, and has **Story Mode**: take down the House, with 11 endings that depend on what Lucky does.

![Story Mode is in the full game](screenshots/story-locked.png)

## Controls

| Key | What it does |
|---|---|
| W A S D | Move (follows the screen) |
| Mouse / arrows | Aim |
| Z / C | Pick hole card 1 / 2 (stays picked) |
| X / left click | Hold to fire the picked card |
| Right click | Switch cards |
| Space | Jump (clears 1 block, dodges shockwaves) |
| Shift | Dodge roll |
| Q | Slow Roll: chain poker hands (1-4 to pick) |
| R | Redraw both hole cards (the fee climbs), or the board at the river |
| Betting | Z check, C raise, hold G to fold |
| Esc | Pause |

## How it plays

- **Suit sets the move, rank sets the power.** ♠ slash, ♥ shot, ♦ shockwave, ♣ dash-strike.
- **Kills deal the board.** Fill the deal meter to bring out the flop, the turn and the river.
- **Bet every street.** Check, raise or fold while time slows down. Raise and the House may fold a weak hand.
- **Board cards that match your hole cards by suit or rank upgrade your weapons.**
- **Slow Roll:** when the meter is full, time crawls and you chain poker hands for big damage.
- **Showdown:** a win pays CHIPS x MULT, and your win streak multiplies every chip.
- **The Cashier:** between rounds, spend chips on new cards, house rules and enhancements. Every fourth round is a boss.

![A fight on the Slots Floor](screenshots/fight.png)

![Slow Roll](screenshots/slow-roll.png)

![Showdown](screenshots/showdown.png)

![The Cashier](screenshots/cashier.png)

## About

House Edge is in development by a solo developer, built in Python with pygame-ce. This demo runs in the browser through [pygbag](https://github.com/pygame-web/pygbag): the `web/` folder holds the demo build of the game, and a GitHub workflow turns it into the page above every time it changes.

Found a bug or have feedback? [Open an issue](https://github.com/PritamPattnaik360/houseedgedemo/issues).
