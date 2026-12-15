"""One-time purchases on the page side (server: ItemShop.py; same file in every app).

    items.gate_on()                       True once a Stripe key is set (show prices / buy buttons only then)
    items.owns("book_pdf", book_id)       has this person bought it (True for unlock products while the gate is off)
    items.gate("book_pdf", book_id)       True if owned; otherwise shows the offer for it and returns False
    items.offer("boost", job_id, back="#job/12")   shows the offer (boosts, supporter buttons)
    items.handle_return()                 call once at start-up, before router.start(): finishes #item/<session>
The server must check too (ItemShop.owns(...)); the page check gives a friendly offer, not security.
"""
import time

import anvil.server
from anvil.js import window

from . import state

_s: dict = {"base": None, "who": None, "retry_at": 0}
RETRY_SECONDS = 15   # a failed status call is not kept: it is asked again after this many seconds
_owned: dict = {}   # (code, ref) -> bool, for per-thing products


def _who():
    try:
        m = state.me()
        return ((m or {}).get("id") or (m or {}).get("email")) if m else None
    except Exception:
        return None


def status(refresh=False):
    who = _who()
    stale = _s["retry_at"] and time.time() >= _s["retry_at"]
    if refresh or stale or _s["base"] is None or who != _s["who"]:
        _s["who"] = who
        _owned.clear()
        try:
            _s["base"] = anvil.server.call("items_status")
            _s["retry_at"] = 0
        except Exception as e:
            print("items_status failed: %r" % (e,))
            _s["base"] = {"gate": False, "products": {}, "error": True}
            _s["retry_at"] = time.time() + RETRY_SECONDS   # a passing hiccup must not stick for the whole visit
    return _s["base"]


def reset():
    _s["base"] = None


def gate_on():
    return bool(status().get("gate"))


class CheckFailed(Exception):
    """We couldn't ask the server whether this person owns it (not the same as "doesn't own it")."""


def _owns(code, ref=None):
    base = status()
    p = (base.get("products") or {}).get(code) or {}
    if not base.get("gate"):
        return p.get("kind", "unlock") == "unlock"
    if not p.get("per_ref"):
        return bool(p.get("owned"))
    key = (code, str(ref))
    if key not in _owned:
        try:
            _owned[key] = bool(anvil.server.call("items_status", code, ref)["products"][code]["owned"])
        except Exception as e:   # not cached: a buyer must never be shown "not yours" because of a hiccup
            print("items_status(%s) failed: %r" % (code, e))
            raise CheckFailed(code)
    return _owned[key]


def owns(code, ref=None):
    try:
        return _owns(code, ref)
    except CheckFailed:
        return False


def offer(code, ref=None, back=None):
    from anvil import alert
    from .Dialogs.ItemOffer import ItemOffer
    alert(ItemOffer(code=code, ref=ref, back=back), buttons=[], role="app-dialog")


def gate(code, ref=None, back=None):
    try:
        if _owns(code, ref):
            return True
    except CheckFailed:   # don't offer to sell what they may already have bought
        state.toast("We couldn't check your purchases just now. Please try again in a moment.", "error")
        return False
    offer(code, ref, back)
    return False


def handle_return():
    h = str(window.location.hash or "")
    if not h.startswith("#item/"):
        return
    r = anvil.server.call("items_confirm", h[len("#item/"):].split("?")[0])
    back = "#"
    if r.get("ok"):
        back = r.get("back") or "#"
        if r.get("kind") == "support":
            state.toast("Thank you so much for your support!", "ok")
        elif r.get("status") == "paid":
            state.toast("Thank you! %s is yours." % (r.get("name") or "It"), "ok")
        else:
            state.toast("Thank you! %s is yours while we check the payment (usually within a day)." % (r.get("name") or "It"), "ok")
    else:
        state.toast(r.get("error") or "We couldn't check the payment yet.", "error")
    window.history.replaceState(None, "", back)
    status(refresh=True)
