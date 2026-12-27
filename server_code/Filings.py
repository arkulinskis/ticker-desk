"""Quotes from official filings: the member opens the filing at its official home, copies a sentence and pins it with its section or page.
The desk keeps the short quote, its place and the link, never the document. It doesn't open the filing itself (the SEC refuses
automated readers from here, and that is respected): it checks that the link points to an official filing site, and
says so. A quote belongs to one member, or to a club room (club set), where every member reads it."""
from urllib.parse import quote as enc, urlsplit

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Club, Feed

MAX_QUOTES, MAX_LEN = 300, 600
# host -> who runs it. The link's host must be one of these, or end in "." + one of these.
OFFICIAL = {"sec.gov": "SEC EDGAR, United States", "sedarplus.ca": "SEDAR+, Canada", "data.fca.org.uk": "FCA National Storage Mechanism, United Kingdom",
            "hkexnews.hk": "HKEXnews, Hong Kong", "disclosure2.edinet-fsa.go.jp": "EDINET, Japan", "announcements.asx.com.au": "ASX announcements, Australia",
            "info-financiere.gouv.fr": "Info-financière, France", "unternehmensregister.de": "Unternehmensregister, Germany", "dart.fss.or.kr": "DART, South Korea"}


def official(url):
    """(clean link, site name) for a link to an official filing site, or (None, sentence)."""
    u = str(url or "").strip()
    if len(u) > 900 or any(c.isspace() or ord(c) < 33 for c in u):
        return None, "That link doesn't look right. Copy it again from the address bar of the filing."
    try:
        p = urlsplit(u)
        port = p.port
    except ValueError:
        return None, "That link doesn't look right. Copy it again from the address bar of the filing."
    host = (p.hostname or "").lower().rstrip(".")
    if p.scheme != "https" or not host or p.username or p.password or port not in (None, 443) or "\\" in u:
        return None, "Paste the filing's own link. It starts with https://"
    for h, name in OFFICIAL.items():
        if host == h or host.endswith("." + h):
            if len(p.path) < 2 and not p.query and not p.fragment:
                return None, "That is only the front page of the site. Open the filing itself and copy that link."
            return u, name
    return None, "That isn't an official filing site. Links to %s and the other official registers are accepted." % "sec.gov"


def open_link(url, text):
    """The filing's link that also asks the browser to jump to the quote (a text fragment). Browsers without that open the page's top."""
    p = urlsplit(url)
    base = url
    if (p.hostname or "").endswith("sec.gov") and p.path == "/ix" and p.query.startswith("doc=/Archives/"):
        base = "https://www.sec.gov" + p.query[4:].split("&")[0]  # the interactive viewer loads late: open the document itself
        if p.fragment:
            base += "#" + p.fragment
    if p.path.lower().endswith(".pdf") or ":~:" in base:
        return base
    words = text.split()
    if len(words) < 3:
        return base

    def part(ws):
        return enc(" ".join(ws), safe="").replace("-", "%2D")
    frag = part(words) if len(words) <= 10 else "%s,%s" % (part(words[:5]), part(words[-5:]))
    return base + ("" if "#" in base else "#") + ":~:text=" + frag


def _out(r, mine_test):
    return {"id": r.get_id(), "symbol": r["symbol"], "quote": r["quote"], "place": r["place"], "title": r["title"] or "", "url": r["url"], "open": open_link(r["url"], r["quote"]),
            "site": official(r["url"])[1], "by": r["by_name"] or ("a former member" if r["club"] is not None else "you"), "created": C.iso(r["created"]), "mine": mine_test(r)}


def for_club(club, mine):
    return [_out(r, lambda x: x["by"] == mine or mine["role"] == "lead")
            for r in app_tables.filing_quotes.search(tables.order_by("created", ascending=False), club=club)]


@anvil.server.callable(require_user=True)
def filing_quotes(symbol):
    """The member's own quotes on a symbol and those of their club rooms, newest first."""
    me = C.require_user()
    s = Feed.clean_symbol(symbol)
    if not s:
        return []
    out = [dict(_out(r, lambda x: True), room="") for r in app_tables.filing_quotes.search(owner=me, symbol=s) if r["club"] is None]
    for m in app_tables.club_members.search(user=me):
        if m["left"] is None and m["club"] is not None:
            out += [dict(_out(r, lambda x, m=m: x["by"] == m or m["role"] == "lead"), room=m["club"]["name"])
                    for r in app_tables.filing_quotes.search(club=m["club"], symbol=s)]
    return sorted(out, key=lambda x: x["created"], reverse=True)[:60]


@anvil.server.callable(require_user=True)
def filing_pin(symbol, url, quote, place, title="", club_id=None):
    def go():
        me = C.require_user()
        s = Feed.clean_symbol(symbol)
        if not s:
            raise Club.Refused("Which ticker is this about? Type its symbol.")
        link, site = official(url)
        if link is None:
            raise Club.Refused(site)
        q, where = C.text(str(quote or "").strip("\u201c\u201d\" \n"), 5000), C.text(place, 80)
        if len(q) < 10:
            raise Club.Refused("Paste the sentence you want to keep.")
        if len(q) > MAX_LEN:
            raise Club.Refused("Keep the quote under %d characters: the sentence that matters. This one has %d." % (MAX_LEN, len(q)))
        if len(where) < 2:
            raise Club.Refused("Where is it? Type the section or page, like Item 1A, page 14.")
        club = mine = None
        if club_id:
            _me, club, mine = Club.enter(club_id, write=True)
        if C.rate_limited("filing_pin", 40, 3600):
            raise Club.Refused("That's a lot of quotes in one hour. Please try again later.")
        have = app_tables.filing_quotes.search(club=club) if club else [r for r in app_tables.filing_quotes.search(owner=me) if r["club"] is None]
        if len(have) >= MAX_QUOTES:
            raise Club.Refused("Up to %d quotes are kept. Delete one first." % MAX_QUOTES)
        r = app_tables.filing_quotes.add_row(owner=None if club else me, club=club, by=mine, by_name=mine["name"] if mine else "", symbol=s, quote=q, place=where,
                                             title=C.text(title, 80), url=link, created=C.now())
        return C.ok(site=site, id=r.get_id())
    return Club._answer(go)


@anvil.server.callable(require_user=True)
def filing_unpin(quote_id):
    def go():
        me = C.require_user()
        r = C.row_by_id(app_tables.filing_quotes, quote_id)
        if r is None:
            return C.ok()
        if r["club"] is not None:
            _me, _club, mine = Club.enter(r["club"].get_id(), write=True)
            if r["by"] != mine and mine["role"] != "lead":
                raise Club.Refused("Only the person who pinned it or a lead can delete it.")
        elif r["owner"] != me:
            raise Club.Refused("You can only delete your own quotes.")
        r.delete()
        return C.ok()
    return Club._answer(go)
