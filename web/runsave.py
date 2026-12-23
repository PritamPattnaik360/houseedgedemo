"""runsave.py - the save point for unfinished runs.

After every boss, when the Cage opens, the whole run (deck, chips, House
Rules, hearts, streak, stakes, the story Ledger, the seeded RNG) is written
to run_save.pkl next to save.json. CONTINUE in the lobby picks it up at that
Cage. The save is deleted when the run ends (bust, cash-out or a story
ending) or a new run starts, so it never outlives its run.

The run is pickled: it holds only plain data, a Deck and a random.Random.
A save from an older build that no longer loads is just dropped.
"""
import os
import pickle

import engine as E

VERSION = 1


def path():
    return os.path.join(E.data_dir(), 'run_save.pkl')


def save(run):
    tmp = path() + '.tmp'
    with open(tmp, 'wb') as fh:
        pickle.dump({'version': VERSION, 'run': run}, fh)
    os.replace(tmp, path())          # never leave a half-written save behind
    E.web_persist(path())


def load():
    try:
        with open(path(), 'rb') as fh:
            data = pickle.load(fh)
        if data.get('version') != VERSION:
            return None
        return data['run']
    except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ImportError, KeyError, TypeError):
        return None


def clear():
    try:
        os.remove(path())
    except OSError:
        pass
    E.web_persist(path())


def exists():
    return os.path.exists(path())


def describe(run):
    """One line for the CONTINUE button."""
    import content as C
    if getattr(run, 'mode', 'endless') == 'story':
        return f'STORY CHAPTER {run.floor} DONE'
    return f'FLOOR {run.floor} {C.multiplier(run.mult_idx)["label"]}'
