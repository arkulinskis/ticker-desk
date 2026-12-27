"""The command trainer (DRILL): ten commands typed on the real command line, two minutes on the clock.

The Shell shows one task at a time, asks answer() about every command typed and runs tick() four times a second. The clock stands still while a page loads.
Hints fade with every time a command was typed without help: first the whole command, then its first letter, then only on request.
Progress is a small count per command in this browser ("drill"); nothing is sent anywhere."""
import random

from . import state

SECONDS = 120
KNOWN = 2  # typed this often without help = known


def _compare(cmd):
    page, args = cmd
    return page == "chart" and len(args) == 3 and {args[0]} | set(args[2].split(",")) == {"AAPL", "MSFT"}


TASKS = [
    {"id": "chart", "cmd": "NVDA", "say": "Open NVIDIA's chart. Its ticker is NVDA.", "ok": lambda c: c == ("chart", ["NVDA"])},
    {"id": "vs", "cmd": "AAPL VS MSFT", "say": "Put Apple (AAPL) and Microsoft (MSFT) on one scale.", "ok": _compare},
    {"id": "news", "cmd": "NVDA N", "say": "Read the headlines about NVIDIA.", "ok": lambda c: c == ("news", ["NVDA"])},
    {"id": "bt", "cmd": "SPY BT", "say": "Test a trading rule on SPY, the S&P 500 fund.", "ok": lambda c: c == ("backtest", ["SPY"])},
    {"id": "map", "cmd": "MAP", "say": "See today's market as a 3D map.", "ok": lambda c: c == ("markets", ["map"])},
    {"id": "wei", "cmd": "WEI", "say": "Go to the world markets board.", "ok": lambda c: c == ("markets", [])},
    {"id": "fx", "cmd": "FX", "say": "Jump to the currencies.", "ok": lambda c: c == ("markets", ["fx"])},
    {"id": "port", "cmd": "PORT", "say": "Measure the risk of a portfolio.", "ok": lambda c: c == ("risk", [])},
    {"id": "find", "cmd": "FIND costco", "say": "You don't know Costco's ticker. Look it up by name.",
     "ok": lambda c: c[0] == "find" and "costco" in " ".join(c[1]).lower()},
    {"id": "hold", "cmd": "HOLD", "say": "See what holdings really made.", "ok": lambda c: c == ("holdings", [])},
]
BY_ID = {t["id"]: t for t in TASKS}
_d: dict = {"on": False, "order": [], "i": 0, "left": SECONDS, "results": {}, "helped": False, "wrong": 0, "last": None}


def kept():
    k = state.load_json("drill", {})
    k = k if isinstance(k, dict) else {}
    raw = k.get("hits")
    hits: dict = raw if isinstance(raw, dict) else {}
    return {"hits": {i: int(n) for i, n in hits.items() if i in BY_ID and isinstance(n, (int, float))},
            "best": k.get("best") if isinstance(k.get("best"), (int, float)) else None, "runs": int(k.get("runs") or 0)}


def forget():
    state.save_json("drill", {})
    _d["last"] = None


def active():
    return _d["on"]


def start():
    order = [t["id"] for t in TASKS]
    if kept()["runs"]:
        random.shuffle(order)  # the first run goes from easy to harder, later ones are mixed
    _d.update(on=True, order=order, i=0, left=SECONDS, results={}, helped=False, wrong=0, last=None)


def stop():
    _d["on"] = False


def task():
    return BY_ID[_d["order"][_d["i"]]]


def strength():
    """How much of the command is shown: 2 all of it, 1 its first letter, 0 nothing until asked."""
    if _d["helped"]:
        return 2
    return max(0, 2 - kept()["hits"].get(task()["id"], 0))


def help_me():
    _d["helped"] = True


def view():
    t, s = task(), strength()
    first = t["cmd"][0]
    return {"step": "%d of %d" % (_d["i"] + 1, len(TASKS)), "say": t["say"], "left": clock(_d["left"]), "low": _d["left"] < 20,
            "hint": "Type %s" % t["cmd"] if s == 2 else "Starts with %s" % first if s == 1 else "", "can_help": s < 2,
            "wrong": "" if not _d["wrong"] else "Not that one. Try again."}


def clock(s):
    s = max(0, int(s + 0.999))
    return "%d:%02d" % (s // 60, s % 60)


def answer(cmd):
    """A command was typed during the drill: "right", "wrong" or "done" (right, and it was the last one)."""
    t = task()
    if cmd is None or not t["ok"](cmd):
        _d["wrong"] += 1
        if _d["wrong"] >= 2:
            _d["helped"] = True  # stuck: show it, it just doesn't count as known this time
        return "wrong"
    _d["results"][t["id"]] = "help" if _d["helped"] and kept()["hits"].get(t["id"], 0) else "own"
    _d.update(i=_d["i"] + 1, helped=False, wrong=0)
    if _d["i"] >= len(_d["order"]):
        _finish()
        return "done"
    return "right"


def tick(seconds):
    """Time passes. True when it just ran out."""
    if not _d["on"]:
        return False
    _d["left"] -= seconds
    if _d["left"] > 0:
        return False
    _finish()
    return True


def _finish():
    k = kept()
    hits = k["hits"]
    for i in _d["order"]:
        r = _d["results"].get(i)
        hits[i] = min(4, hits.get(i, 0) + 1) if r == "own" else max(0, hits.get(i, 0) - 1)
    full = len(_d["results"]) == len(TASKS)
    used = SECONDS - max(0, _d["left"])
    best = k["best"]
    if full and (best is None or used < best):
        best = round(used, 1)
    state.save_json("drill", {"hits": hits, "best": best, "runs": k["runs"] + 1})
    _d.update(on=False, last={"right": len(_d["results"]), "used": clock(used), "full": full})


def last():
    """The run that just ended, or None."""
    return _d["last"]


def table():
    hits = kept()["hits"]
    out = []
    for t in TASKS:
        n = hits.get(t["id"], 0)
        out.append({"cmd": t["cmd"], "say": t["say"], "state": "Known" if n >= KNOWN else "Learning" if n else "New", "known": n >= KNOWN})
    return out
