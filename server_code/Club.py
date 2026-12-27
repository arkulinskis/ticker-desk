"""Club rooms (CLUB): a private room for an investment club, so what it knows outlives each graduation.

A room holds a shared watchlist, notes per ticker, a pitch log (date, price of that moment, the reason, what happened since against
the index), results dates and filing quotes. People come in with the room's code or link and choose the name others see: it is
never made from an email address, and no email is ever sent back.

Roles: lead (runs the room), member (reads and writes), alumni (reads and exports). A room always keeps a lead: the last one can't leave without
handing over, and when no lead has opened the room for LEAD_AWAY days (or their accounts are closed) any member can take over.

Two people at once: everything new is its own row, so nothing overwrites anything. An edit names the version it started from (`rev`);
when somebody saved in between, both texts are kept. Changes to people and roles lock the room's own row, which always exists.
Every callable goes through _enter(): outsiders and removed people get the same answer as for a room that doesn't exist."""
import csv
import datetime as dt
import io
import re
import secrets
import zipfile

import anvil
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Clock, Feed, Markets, Since

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L
CODE_LEN = 10
ROLES = {"lead": "Lead", "member": "Member", "alumni": "Alumni"}
SIDES = {"buy": "Buy", "avoid": "Avoid or sell"}
LEAD_AWAY = 120
MAX_ROOMS, MAX_MEMBERS, MAX_WATCH, MAX_NOTES, MAX_PITCHES, MAX_OPEN = 12, 200, 60, 2000, 600, 40
PRIVATE = "This room is private, or it no longer exists. Ask a member for its code."


class Refused(Exception):
    """An expected no, with a sentence for the person."""


def _answer(f, *args):
    try:
        return f(*args)
    except Refused as e:
        return C.fail(str(e))


# ------------------------------------------------------------------------------------------------ who may come in
def _membership(club, user):
    """The person's current place in the room, or None. (Two rows can't both count: the oldest wins.)"""
    rows = [m for m in app_tables.club_members.search(tables.order_by("joined"), club=club, user=user) if m["left"] is None]
    return rows[0] if rows else None


def enter(club_id, write=False, lead=False):
    """(user, club, member) or Refused. The only door into a room."""
    me = C.require_user()
    club = C.row_by_id(app_tables.clubs, club_id)
    m = _membership(club, me) if club is not None else None
    if club is None or m is None:
        raise Refused(PRIVATE)
    if lead and m["role"] != "lead":
        raise Refused("Only a lead of the room can do that.")
    if write and m["role"] == "alumni":
        raise Refused("Alumni can read and export the room. Ask a lead to make you a member again.")
    return me, club, m


def _name(value, user):
    """The name others in the room see. Typed, and never an email address."""
    n = C.text(value, 40)
    if len(n) < 2:
        raise Refused("Type the name the others will see (at least 2 characters).")
    if "@" in n:
        raise Refused("Use a name, not an email address: everyone in the room can read it.")
    return n


def _typed_name(user):
    """What to put in the name box: only a name this person typed before, never one that is just their email's first half."""
    n = user["display_name"] or ""
    return "" if n.replace(" ", "").lower() == (user["email"] or "").split("@")[0].lower() else n


def _log(club, text):
    app_tables.club_events.add_row(club=club, text=text, created=C.now())


def _code():
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def _clean_code(value):
    s = "".join(c for c in str(value or "").upper() if c.isalnum())
    return s[:40]


def _show_code(code):
    return "%s-%s" % (code[:5], code[5:]) if code else ""


def _members(club):
    return [m for m in app_tables.club_members.search(tables.order_by("joined"), club=club) if m["left"] is None]


def _active(m):
    """Has this person an open account, and opened the room lately?"""
    u = m["user"]
    if u is None or u["enabled"] is False:
        return False
    seen = m["seen"] or m["joined"]
    return seen is not None and (C.now() - seen).days < LEAD_AWAY


def _lead_missing(members):
    return not any(m["role"] == "lead" and _active(m) for m in members)


# ------------------------------------------------------------------------------------------------ rooms
@anvil.server.callable(require_user=True)
def club_list():
    me = C.require_user()
    rooms = []
    for m in app_tables.club_members.search(tables.order_by("joined"), user=me):
        if m["left"] is None and m["club"] is not None:
            rooms.append({"id": m["club"].get_id(), "name": m["club"]["name"], "role": ROLES.get(m["role"], ""), "write": m["role"] != "alumni",
                          "people": len(_members(m["club"]))})
    return C.ok(rooms=rooms, my_name=_typed_name(me))


@anvil.server.callable(require_user=True)
def club_create(name, my_name):
    return _answer(_create, name, my_name)


def _create(name, my_name):
    me = C.require_user()
    n = C.text(name, 60)
    if len(n) < 3:
        raise Refused("Give the room a name of at least 3 characters.")
    who = _name(my_name, me)
    if C.rate_limited("club_create", 5, 3600):
        raise Refused("That's a lot of new rooms in one hour. Please try again later.")
    if len([m for m in app_tables.club_members.search(user=me) if m["left"] is None]) >= MAX_ROOMS:
        raise Refused("You can be in up to %d rooms." % MAX_ROOMS)
    club = app_tables.clubs.add_row(name=n, code=_code(), created=C.now(), touched=C.now())
    app_tables.club_members.add_row(club=club, user=me, name=who, role="lead", title="", joined=C.now(), seen=C.now())
    _log(club, "%s opened the room." % who)
    return C.ok(id=club.get_id())


@anvil.server.callable(require_user=True)
def club_peek(code):
    """Someone with a code sees which room it opens before joining: its name and how many people, nothing more."""
    me = C.require_user()
    if C.rate_limited("club_code", 12, 600):
        return C.fail("Too many codes in a short time. Please wait ten minutes.")
    club = _by_code(code)
    if club is None:
        return C.fail("No room has that code. Codes change when a lead makes a new one: ask for the latest.")
    m = _membership(club, me)
    return C.ok(name=club["name"], people=len(_members(club)), my_name=_typed_name(me), inside=club.get_id() if m else None)


def _by_code(code):
    c = _clean_code(code)
    rows = list(app_tables.clubs.search(code=c)) if len(c) == CODE_LEN else []
    return rows[0] if rows else None


@anvil.server.callable(require_user=True)
def club_join(code, my_name):
    return _answer(_join, code, my_name)


def _join(code, my_name):
    me = C.require_user()
    if C.rate_limited("club_code", 12, 600):
        raise Refused("Too many codes in a short time. Please wait ten minutes.")
    who = _name(my_name, me)
    return _join_tx(_clean_code(code), who, me)


@tables.in_transaction
def _join_tx(code, who, me):
    club = _by_code(code)
    if club is None:
        raise Refused("No room has that code. Codes change when a lead makes a new one: ask for the latest.")
    club["touched"] = C.now()  # the lock: two clicks at once make one membership
    if _membership(club, me) is not None:
        return C.ok(id=club.get_id(), already=True)
    people = _members(club)
    if len(people) >= MAX_MEMBERS:
        raise Refused("This room is full (%d people)." % MAX_MEMBERS)
    if any(m["name"].lower() == who.lower() for m in people):
        raise Refused("Somebody in the room already uses that name. Add an initial, so people can tell you apart.")
    app_tables.club_members.add_row(club=club, user=me, name=who, role="member" if people else "lead", title="", joined=C.now(), seen=C.now())
    _log(club, "%s joined." % who)
    return C.ok(id=club.get_id())


# ------------------------------------------------------------------------------------------------ everything in the room
def _member_out(m, mine):
    seen = m["seen"]
    return {"id": m.get_id(), "name": m["name"], "role": m["role"], "role_s": ROLES.get(m["role"], ""), "title": m["title"] or "",
            "joined": C.iso(m["joined"]), "me": m == mine, "away": seen is not None and (C.now() - seen).days >= LEAD_AWAY}


def _by(m_row, name):
    return name or "a former member"


def _note_out(r, mine):
    return {"id": r.get_id(), "symbol": r["symbol"], "text": r["text"], "by": _by(r["by"], r["by_name"]), "created": C.iso(r["created"]),
            "edited": C.iso(r["edited"]), "edited_by": r["edited_by"] or "", "rev": int(r["rev"] or 1), "mine": r["by"] is not None and r["by"] == mine,
            "price_s": "" if r["price"] is None else "%s %s" % (Markets.fmt_num(r["price"], Markets.places_for(r["price"])), r["ccy"] or ""),
            "src_s": r["price_src"] or ""}


def pitch_result(r, live):
    """(numbers since the pitch, "until" text). A closed pitch keeps the numbers of the day it was closed."""
    if r["closed"] is not None and r["result"]:
        return Since.shown(r["result"])
    return Since.shown(Since.since(r["symbol"], r["price"], r["price_day"], r["bench_price"], r["bench_day"], None, live))


def _pitch_out(r, live, mine):
    res = pitch_result(r, live)
    out = {"id": r.get_id(), "symbol": r["symbol"], "side": r["side"], "side_s": SIDES.get(r["side"], ""), "reason": r["reason"],
           "by": _by(r["by"], r["by_name"]), "day": r["price_day"], "price_s": "%s %s" % (Markets.fmt_num(r["price"], Markets.places_for(r["price"])), r["ccy"] or ""),
           "src_s": r["price_src"] or "", "late": bool(r["late"]), "logged": C.iso(r["created"]), "closed": C.iso(r["closed"]), "closed_by": r["closed_by"] or "",
           "lesson": r["lesson"] or "", "rev": int(r["rev"] or 1), "mine": r["by"] is not None and r["by"] == mine,
           "fresh": (C.now() - r["created"]).total_seconds() < 3600}
    now = (live.get(r["symbol"]) or {})
    out["now_s"] = "" if out["closed"] or not now else "now %s %s (%s)" % (now["price_s"], now["ccy"], now["src"])
    out.update(res)
    return out


@anvil.server.callable(require_user=True)
def club_room(club_id):
    """The whole room for one of its people."""
    return _answer(_room, club_id)


def _room(club_id):
    from . import Dates, Filings
    me, club, mine = enter(club_id)
    if mine["seen"] is None or (C.now() - mine["seen"]).total_seconds() > 3600:
        mine["seen"] = C.now()
    people = _members(club)
    watch = list(app_tables.club_watch.search(tables.order_by("added"), club=club))
    syms = list(dict.fromkeys(w["symbol"] for w in watch))  # two people adding one symbol at the same second: shown once
    pitches = list(app_tables.club_pitches.search(tables.order_by("created", ascending=False), club=club))
    opened = [p for p in pitches if p["closed"] is None]
    data, fetched, stale, failed = Feed.spark(syms) if syms else ({}, None, False, 0)
    live = Since.quotes([p["symbol"] for p in opened] + [Since.BENCH]) if opened else {}
    notes = [_note_out(n, mine) for n in app_tables.club_notes.search(tables.order_by("created", ascending=False), club=club)]
    counts: dict = {}
    for n in notes:
        counts[n["symbol"]] = counts.get(n["symbol"], 0) + 1
    who = {w["symbol"]: w["by_name"] for w in reversed(watch)}
    rows = []
    for s in syms:
        q = Markets.quote_row(s, data[s]["meta"], data[s]["c"]) if s in data else {
            "symbol": s, "name": "No quote right now", "last": None, "last_s": "–", "chg_s": "–", "pct": None, "pct_s": "–", "tone": "flat", "spark": [],
            "ccy": "", "at": None, "age_s": "", "old": False, "src_s": "", "src_long": ""}
        q.update(removable=mine["role"] != "alumni", notes=counts.get(s, 0), by=who.get(s) or "")
        rows.append(q)
    out = [_pitch_out(p, live, mine) for p in pitches]
    done = [p for p in out if p["diff"] is not None and abs(p["diff"]) > 1e-6]  # a pitch of today has nothing to show yet
    ahead = len([p for p in done if (p["diff"] > 0) == (p["side"] == "buy")])
    events = list(app_tables.club_events.search(tables.order_by("created", ascending=False), club=club))[:40]
    return C.ok(id=club.get_id(), name=club["name"], code=_show_code(club["code"]) if mine["role"] == "lead" else "", role=mine["role"], my_name=mine["name"],
                write=mine["role"] != "alumni", lead=mine["role"] == "lead", alone=len(people) == 1,
                can_claim=mine["role"] != "lead" and _lead_missing(people) and (mine["role"] == "member" or not any(m["role"] == "member" for m in people)),
                watch=rows, notes=notes[:300], pitches=out, people=[_member_out(m, mine) for m in people],
                score="" if not done else "%d of %d pitches went the way they were pitched, measured against the index so far. A few pitches say little about skill." % (ahead, len(done)),
                dates=Dates.for_club(club, mine), quotes=Filings.for_club(club, mine), events=[{"text": e["text"], "created": C.iso(e["created"])} for e in events],
                stale=stale or failed > 0, ages=Markets.ages(rows), index=Since.BENCH_NAME)


# ------------------------------------------------------------------------------------------------ shared watchlist
@anvil.server.callable(require_user=True)
def club_watch_add(club_id, symbols):
    return _answer(_watch_add, club_id, symbols)


def _watch_add(club_id, symbols):
    _me, club, mine = enter(club_id, write=True)
    if isinstance(symbols, str):
        symbols = symbols.replace(",", " ").split()
    if not isinstance(symbols, list) or not symbols:
        raise Refused("Type a symbol to add.")
    if C.rate_limited("club_watch", 60, 600):
        raise Refused(Markets.LIMIT)
    clean = [Feed.clean_symbol(x) for x in symbols[:20]]
    if None in clean:
        raise Refused("One of these isn't a symbol. Type them like AAPL MSFT.")
    have = {w["symbol"] for w in app_tables.club_watch.search(club=club)}
    new = [s for s in dict.fromkeys(clean) if s not in have]
    if len(have) + len(new) > MAX_WATCH:
        raise Refused("The room's list holds up to %d symbols." % MAX_WATCH)
    if new:
        known = Since.quotes(new)
        gone = [s for s in new if s not in known]
        if gone and len(gone) == len(new):
            raise Refused(Markets.feed_down() if Feed.paused() else "No price for %s. Check the symbol, or type FIND and a name." % ", ".join(gone))
        for s in known:
            app_tables.club_watch.add_row(club=club, symbol=s, by_name=mine["name"], added=C.now())
        return C.ok(added=list(known), missing=gone)
    return C.ok(added=[], missing=[])


@anvil.server.callable(require_user=True)
def club_watch_remove(club_id, symbol):
    def go():
        _me, club, _mine = enter(club_id, write=True)
        for w in app_tables.club_watch.search(club=club, symbol=Feed.clean_symbol(symbol) or ""):
            w.delete()
        return C.ok()
    return _answer(go)


# ------------------------------------------------------------------------------------------------ notes
@anvil.server.callable(require_user=True)
def club_note_save(club_id, symbol, text, note_id=None, rev=None):
    """A new note, or a new version of one. rev = the version the person was looking at."""
    return _answer(_note_save, club_id, symbol, text, note_id, rev)


def _note_save(club_id, symbol, text, note_id, rev):
    _me, club, mine = enter(club_id, write=True)
    s, t = Feed.clean_symbol(symbol), C.text(text, 2000, multiline=True)
    if not s:
        raise Refused("Which ticker is this about? Type its symbol.")
    if len(t) < 2:
        raise Refused("Write a note first.")
    if C.rate_limited("club_note", 90, 3600):
        raise Refused("That's a lot of notes in one hour. Please try again later.")
    if note_id:
        return _note_edit(club.get_id(), note_id, t, rev, mine)
    if len(app_tables.club_notes.search(club=club)) >= MAX_NOTES:
        raise Refused("The room holds up to %d notes. Export it and delete some first." % MAX_NOTES)
    q = Since.quotes([s]).get(s)  # no price right now: the note is kept without one
    r = app_tables.club_notes.add_row(club=club, symbol=s, text=t, by=mine, by_name=mine["name"], rev=1, created=C.now(),
                                      price=q["price"] if q else None, ccy=q["ccy"] if q else "", price_src=q["src"] if q else None)
    return C.ok(note=_note_out(r, mine), kept_both=False)


@tables.in_transaction
def _note_edit(club_id, note_id, text, rev, mine):
    club = app_tables.clubs.get_by_id(club_id)
    r = C.row_by_id(app_tables.club_notes, note_id)
    if r is None or r["club"] != club:
        raise Refused("That note was deleted meanwhile. Your text is still in the box: save it as a new note.")
    now = int(r["rev"] or 1)
    if r["text"] == text:
        return C.ok(note=_note_out(r, mine), kept_both=False)
    if rev != now:  # somebody saved in between: their version stays, this one goes next to it
        n = app_tables.club_notes.add_row(club=club, symbol=r["symbol"], text=text, by=mine, by_name=mine["name"], rev=1, created=C.now(), ccy="")
        return C.ok(note=_note_out(n, mine), kept_both=True)
    r.update(text=text, rev=now + 1, edited=C.now(), edited_by=mine["name"])
    return C.ok(note=_note_out(r, mine), kept_both=False)


@anvil.server.callable(require_user=True)
def club_note_delete(club_id, note_id):
    def go():
        _me, club, mine = enter(club_id, write=True)
        r = C.row_by_id(app_tables.club_notes, note_id)
        if r is None or r["club"] != club:
            return C.ok()
        if r["by"] != mine and mine["role"] != "lead":
            raise Refused("Only its writer or a lead can delete a note.")
        if r["by"] != mine:
            _log(club, "%s deleted a note on %s by %s." % (mine["name"], r["symbol"], _by(r["by"], r["by_name"])))
        r.delete()
        return C.ok()
    return _answer(go)


# ------------------------------------------------------------------------------------------------ the pitch log
@anvil.server.callable(require_user=True)
def club_pitch_add(club_id, symbol, side, reason, day=None):
    """Log a pitch at the latest price, or (an old one) at the close of its day. day = ISO date or None."""
    return _answer(_pitch_add, club_id, symbol, side, reason, day)


def _pitch_add(club_id, symbol, side, reason, day):
    _me, club, mine = enter(club_id, write=True)
    s, why = Feed.clean_symbol(symbol), C.text(reason, 2000, multiline=True)
    if not s:
        raise Refused("Which ticker is pitched? Type its symbol.")
    if side not in SIDES:
        raise Refused("Is it a pitch to buy, or to avoid?")
    if len(why) < 15:
        raise Refused("Write the reason in a sentence or two. It is what the club will want to read in three years.")
    if C.rate_limited("club_pitch", 30, 3600):
        raise Refused("That's a lot of pitches in one hour. Please try again later.")
    mine_all = app_tables.club_pitches.search(club=club)
    if len(mine_all) >= MAX_PITCHES:
        raise Refused("The room holds up to %d pitches." % MAX_PITCHES)
    if len([p for p in mine_all if p["closed"] is None]) >= MAX_OPEN:
        raise Refused("Up to %d pitches can be open at once. Close one with what you learned first." % MAX_OPEN)
    today = Clock.today().isoformat()
    late = False
    if day:
        try:
            day = dt.date.fromisoformat(str(day)[:10]).isoformat()
        except ValueError:
            raise Refused("The date must look like 2026-10-31.")
        if day > today:
            raise Refused("That day is in the future.")
        late = day < today
    try:
        q = Since.close_on(s, day) if late else Since.quotes([s]).get(s)
        b = Since.close_on(Since.BENCH, day) if late else Since.quotes([Since.BENCH]).get(Since.BENCH)
    except Feed.NotFound:
        raise Refused("No market has a symbol %s. Type FIND and a name to look it up." % s)
    except Feed.FeedDown:
        raise Refused(Markets.feed_down())
    if q is None:
        raise Refused("There is no price for %s %s, so the pitch can't be logged fairly." % (s, "that far back" if late else "right now"))
    if not late and (q["stale"] or q["old"]):
        raise Refused("The newest price of %s is an old copy (%s). Try again when the feed answers." % (s, q["src"]))
    r = app_tables.club_pitches.add_row(club=club, symbol=s, side=side, reason=why, by=mine, by_name=mine["name"], price=float(q["price"]), ccy=q["ccy"],
                                        price_day=q["day"], price_src=q["src"], bench_price=float(b["price"]) if b else None, bench_day=b["day"] if b else None,
                                        late=late, rev=1, created=C.now())
    return C.ok(pitch=_pitch_out(r, {}, mine))


@anvil.server.callable(require_user=True)
def club_pitch_close(club_id, pitch_id, lesson, rev=None):
    """Stop the clock on a pitch: its numbers stay as they are today, with what the club learned."""
    return _answer(_pitch_close, club_id, pitch_id, lesson, rev)


def _pitch_close(club_id, pitch_id, lesson, rev):
    _me, club, mine = enter(club_id, write=True)
    text = C.text(lesson, 1500, multiline=True)
    if len(text) < 5:
        raise Refused("Write what the club learned, in a sentence.")
    r = C.row_by_id(app_tables.club_pitches, pitch_id)
    if r is None or r["club"] != club:
        raise Refused("That pitch was deleted meanwhile.")
    live = Since.quotes([r["symbol"], Since.BENCH])
    res = Since.since(r["symbol"], r["price"], r["price_day"], r["bench_price"], r["bench_day"], None, live)
    if res is None:
        raise Refused(Markets.feed_down())
    return _pitch_close_tx(pitch_id, text, res, mine)


@tables.in_transaction
def _pitch_close_tx(pitch_id, text, res, mine):
    r = app_tables.club_pitches.get_by_id(pitch_id)
    if r is None:
        raise Refused("That pitch was deleted meanwhile.")
    if r["closed"] is not None:  # two people closed it at once: both lessons stay
        joined = "%s\n\n%s: %s" % (r["lesson"] or "", mine["name"], text)
        r.update(lesson=joined[:4000], rev=int(r["rev"] or 1) + 1)
        return C.ok(kept_both=True)
    r.update(closed=C.now(), closed_by=mine["name"], lesson=text, result=res, rev=int(r["rev"] or 1) + 1)
    return C.ok(kept_both=False)


@anvil.server.callable(require_user=True)
def club_pitch_delete(club_id, pitch_id):
    """The writer within an hour (a typing mistake), a lead at any time. The room's history says it happened."""
    def go():
        _me, club, mine = enter(club_id, write=True)
        r = C.row_by_id(app_tables.club_pitches, pitch_id)
        if r is None or r["club"] != club:
            return C.ok()
        own = r["by"] == mine and (C.now() - r["created"]).total_seconds() < 3600
        if not own and mine["role"] != "lead":
            raise Refused("A pitch can be deleted by its writer in the first hour, later only by a lead. That keeps the log honest.")
        _log(club, "%s deleted the pitch on %s of %s by %s." % (mine["name"], r["symbol"], r["price_day"], _by(r["by"], r["by_name"])))
        r.delete()
        return C.ok()
    return _answer(go)


# ------------------------------------------------------------------------------------------------ people
def _lock(club_id):
    club = app_tables.clubs.get_by_id(club_id)
    if club is None:
        raise Refused("That room is gone.")
    club["touched"] = C.now()
    return club


@anvil.server.callable(require_user=True)
def club_member_set(club_id, member_id, role, title):
    """A lead gives somebody a role and a title ("Treasurer 2027")."""
    def go():
        enter(club_id, lead=True)
        if role not in ROLES:
            raise Refused("Pick a role from the list.")
        return _member_set_tx(club_id, member_id, role, C.text(title, 40))
    return _answer(go)


@tables.in_transaction
def _member_set_tx(club_id, member_id, role, title):
    club = _lock(club_id)
    _me, _club, mine = enter(club_id, lead=True)  # again, now that nobody else can change roles
    m = C.row_by_id(app_tables.club_members, member_id)
    if m is None or m["club"] != club or m["left"] is not None:
        raise Refused("That person is no longer in the room.")
    if m["role"] == "lead" and role != "lead" and len([x for x in _members(club) if x["role"] == "lead"]) < 2:
        raise Refused("A room always has a lead. Make somebody else a lead first.")
    if m["role"] != role:
        _log(club, "%s made %s %s." % (mine["name"], "themselves" if m == mine else m["name"], {"lead": "a lead", "member": "a member", "alumni": "alumni"}[role]))
    m.update(role=role, title=title)
    return C.ok()


@anvil.server.callable(require_user=True)
def club_member_remove(club_id, member_id):
    """A lead takes somebody out. The code changes with it, so the old link stops working."""
    def go():
        enter(club_id, lead=True)
        return _remove_tx(club_id, member_id)
    return _answer(go)


@tables.in_transaction
def _remove_tx(club_id, member_id):
    club = _lock(club_id)
    _me, _club, mine = enter(club_id, lead=True)
    m = C.row_by_id(app_tables.club_members, member_id)
    if m is None or m["club"] != club or m["left"] is not None:
        return C.ok()
    if m == mine:
        raise Refused("To go yourself, use Leave the room.")
    m["left"] = C.now()
    club["code"] = _code()
    _log(club, "%s took %s out of the room. The code changed." % (mine["name"], m["name"]))
    return C.ok()


@anvil.server.callable(require_user=True)
def club_leave(club_id, forget=False):
    """Go. forget=True takes the person's name off what they wrote; the notes and pitches stay with the club."""
    def go():
        enter(club_id)
        return _leave_tx(club_id, bool(forget))
    return _answer(go)


@tables.in_transaction
def _leave_tx(club_id, forget):
    club = _lock(club_id)
    _me, _club, mine = enter(club_id)
    people = _members(club)
    if len(people) == 1:
        raise Refused("You are the last one here. Export the room and delete it, or invite somebody and hand it over.")
    if mine["role"] == "lead" and len([x for x in people if x["role"] == "lead"]) < 2:
        raise Refused("You are the only lead. Make somebody else a lead first, so the room carries on.")
    old = mine["name"]
    if forget:
        for t in (app_tables.club_notes, app_tables.club_pitches, app_tables.filing_quotes, app_tables.earnings_dates):
            for r in t.search(club=club, by=mine):
                r["by_name"] = ""
        for r in app_tables.club_notes.search(club=club, edited_by=old):
            r["edited_by"] = ""
        for r in app_tables.club_pitches.search(club=club, closed_by=old):
            r["closed_by"] = ""
        for r in app_tables.earnings_dates.search(club=club):
            if (r["confirmed_by"] or "").startswith(old + " on "):
                r["confirmed_by"] = "a former member" + r["confirmed_by"][len(old):]
        for r in app_tables.club_pitches.search(club=club):
            if "\n\n%s: " % old in (r["lesson"] or ""):  # a second lesson written at the same moment carries its writer's name
                r["lesson"] = r["lesson"].replace("\n\n%s: " % old, "\n\nA former member: ")
        for r in app_tables.club_watch.search(club=club, by_name=old):
            r["by_name"] = ""
        for r in app_tables.club_events.search(club=club):
            new = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(old), "a former member", r["text"])
            if new != r["text"]:
                r["text"] = new[:1].upper() + new[1:]
        mine["name"] = "A former member"
    mine["left"] = C.now()
    _log(club, "%s left." % ("A former member" if forget else old))
    return C.ok()


@anvil.server.callable(require_user=True)
def club_claim(club_id):
    """No lead has been here for LEAD_AWAY days: a member takes over, so the room never dies with one account."""
    def go():
        enter(club_id)
        return _claim_tx(club_id)
    return _answer(go)


@tables.in_transaction
def _claim_tx(club_id):
    club = _lock(club_id)
    _me, _club, mine = enter(club_id)
    people = _members(club)
    if not _lead_missing(people):
        raise Refused("The room has a lead who was here in the last %d days. Ask them." % LEAD_AWAY)
    if mine["role"] == "alumni" and any(m["role"] == "member" for m in people):
        raise Refused("A current member can take over the room.")
    mine["role"] = "lead"
    _log(club, "%s took over as lead: no lead had opened the room for %d days." % (mine["name"], LEAD_AWAY))
    return C.ok()


@anvil.server.callable(require_user=True)
def club_code_new(club_id):
    def go():
        _me, club, mine = enter(club_id, lead=True)
        club["code"] = _code()
        _log(club, "%s made a new code. The old one stopped working." % mine["name"])
        return C.ok(code=_show_code(club["code"]))
    return _answer(go)


@anvil.server.callable(require_user=True)
def club_delete(club_id, typed):
    """Only the last person in a room can delete it, by typing its name: one lead can't wipe a club's memory."""
    def go():
        _me, club, mine = enter(club_id, lead=True)
        if C.text(typed, 60).lower() != club["name"].lower():
            raise Refused("Type the room's name exactly to delete it.")
        return _delete_tx(club_id)
    return _answer(go)


@tables.in_transaction
def _delete_tx(club_id):
    club = _lock(club_id)
    if len(_members(club)) != 1:
        raise Refused("A room can only be deleted by the last person in it. To go yourself, leave the room.")
    for t in (app_tables.club_notes, app_tables.club_pitches, app_tables.club_watch, app_tables.club_events, app_tables.filing_quotes,
              app_tables.earnings_dates, app_tables.club_members):
        for r in t.search(club=club):
            r.delete()
    club.delete()
    return C.ok()


# ------------------------------------------------------------------------------------------------ taking everything along
README = """Export of the club room "%s", made %s UTC with Ticker Desk.

people.csv     who is in the room now, with roles
watchlist.csv  the shared list with the price at the moment of this export, its time, source and delay
notes.csv      every note, with the price of its moment
pitches.csv    every pitch: date, price that day, the reason, what happened since against the index, and the lesson
dates.csv      results dates typed by members
filings.csv    quotes from official filings, with their place and link
history.csv    what happened to the room itself

Returns include dividends. The index is %s. Prices come from Yahoo Finance and can be delayed; the source and delay stand beside each price.
This is the club's own record, not investment advice. Emails are not in it.
"""


@anvil.server.callable(require_user=True)
def club_export(club_id):
    """A zip of CSV files with everything in the room, for any of its people, alumni too."""
    return _answer(_export, club_id)


def _csv(head, rows):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(head)
    for r in rows:
        w.writerow([Since.cell(v) for v in r])
    return "\ufeff" + out.getvalue()


def _export(club_id):
    from . import Dates, Filings
    if C.rate_limited("club_export", 10, 600):
        raise Refused("That's a lot of exports in a short time. Please wait ten minutes.")
    _me, club, mine = enter(club_id)
    pitches = list(app_tables.club_pitches.search(tables.order_by("created"), club=club))
    watch = list(app_tables.club_watch.search(tables.order_by("added"), club=club))
    live = Since.quotes([p["symbol"] for p in pitches if p["closed"] is None] + [w["symbol"] for w in watch] + [Since.BENCH])
    prow = []
    for p in pitches:
        x = _pitch_out(p, live, mine)
        prow.append([p["price_day"], p["symbol"], x["side_s"], x["by"], p["price"], p["ccy"], p["price_src"], "yes" if p["late"] else "", p["reason"],
                     x["ret_s"], x["bench_s"], x["diff_s"], "closed " + x["closed"][:10] if x["closed"] else "open, until now", x["lesson"], x["closed_by"], x["logged"]])
    files = {
        "README.txt": README % (club["name"], C.now().strftime("%Y-%m-%d %H:%M"), Since.BENCH_NAME),
        "people.csv": _csv(["name", "role", "title", "joined"], [[m["name"], ROLES.get(m["role"]), m["title"], C.iso(m["joined"])[:10]] for m in _members(club)]),
        "watchlist.csv": _csv(["symbol", "added by", "added", "price", "currency", "price time, source, delay"], [
            [w["symbol"], w["by_name"], C.iso(w["added"])[:10]] + ([live[w["symbol"]]["price"], live[w["symbol"]]["ccy"], live[w["symbol"]]["src"]]
                                                                 if w["symbol"] in live else ["", "", "no price at the export"]) for w in watch]),
        "notes.csv": _csv(["written", "symbol", "by", "note", "price then", "currency", "price time, source, delay", "edited", "edited by"], [
            [C.iso(n["created"]), n["symbol"], _by(n["by"], n["by_name"]), n["text"], n["price"], n["ccy"], n["price_src"], C.iso(n["edited"]), n["edited_by"]]
            for n in app_tables.club_notes.search(tables.order_by("created"), club=club)]),
        "pitches.csv": _csv(["date", "symbol", "pitch", "by", "price that day", "currency", "price time, source, delay", "entered later", "reason", "since (dividends included)",
                             "index since", "difference", "measured", "lesson", "closed by", "logged"], prow),
        "dates.csv": _csv(["symbol", "date", "when", "entered by", "confirmed by", "source link"], [
            [d["symbol"], d["date"], d["when_s"], d["by"], d["confirmed_by"], d["url"]] for d in Dates.for_club(club, mine, everything=True)]),
        "filings.csv": _csv(["symbol", "quote", "where in the filing", "filing", "link", "by", "pinned"], [
            [f["symbol"], f["quote"], f["place"], f["title"], f["url"], f["by"], f["created"][:10]] for f in Filings.for_club(club, mine)]),
        "history.csv": _csv(["when", "what"], [[C.iso(e["created"]), e["text"]] for e in app_tables.club_events.search(tables.order_by("created"), club=club)]),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text.encode("utf-8"))
    safe = "".join(c if c.isalnum() else "-" for c in club["name"].lower()).strip("-")[:40] or "club"
    return anvil.BlobMedia("application/zip", buf.getvalue(), name="club-room-%s.zip" % safe)


# ------------------------------------------------------------------------------------------------ the example a visitor sees
EXAMPLE = [("COST", "buy", 760, "Treasurer (example)", "Members renew at about nine in ten. The fee income is steady even when shoppers spend less."),
           ("INTC", "avoid", 590, "Analyst (example)", "Building factories costs more cash than the business brings in. Look again when that turns."),
           ("KO", "buy", 420, "Head of research (example)", "Dull on purpose: sells in every country, raises prices a little every year, pays us while we wait.")]


@anvil.server.callable
def club_example():
    """Three made-up pitches at the real prices of their days, so a visitor sees what a room remembers. Clearly an example."""
    if C.rate_limited("club_example", 20, 600):
        return C.fail(Markets.LIMIT)
    live = Since.quotes([e[0] for e in EXAMPLE] + [Since.BENCH])
    out = []
    for sym, side, ago, by, why in EXAMPLE:
        day = Clock.trading_day(Clock.today() - dt.timedelta(days=ago)).isoformat()
        try:
            q, b = Since.close_on(sym, day), Since.close_on(Since.BENCH, day)
        except (Feed.FeedDown, Feed.NotFound):
            continue
        if not q or not b:
            continue
        p = {"id": "", "symbol": sym, "side": side, "side_s": SIDES[side], "reason": why, "by": by, "day": q["day"], "price_s": "%s %s" % (q["price_s"], q["ccy"]),
             "src_s": q["src"], "late": False, "logged": "", "closed": None, "closed_by": "", "lesson": "", "rev": 1, "mine": False, "fresh": False, "example": True,
             "now_s": "now %s %s (%s)" % (live[sym]["price_s"], live[sym]["ccy"], live[sym]["src"]) if sym in live else ""}
        p.update(Since.shown(Since.since(sym, q["price"], q["day"], b["price"], b["day"], None, live)))
        out.append(p)
    return C.ok(pitches=out, index=Since.BENCH_NAME) if out else C.fail(Markets.feed_down())
