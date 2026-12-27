"""The Python side of theme/assets/td-engine.js (the SVG charts). Pages use Components/Chart; this module is the one
place that talks to window.TD. Data goes over as a JSON string (fast: the browser's Python never walks the numbers)."""
import json

import anvil.js
from anvil.js import window


def node(component):
    return anvil.js.get_dom_node(component)


def draw(el, kind, data, opts=None, extra=None):
    """el = a DOM node. data = a JSON string from the server, or a dict/list to encode here. extra = a second JSON
    string handed over untouched (the comparison series of a price chart)."""
    text = data if isinstance(data, str) else json.dumps(data)
    window.TD.draw(el, kind, text, json.dumps(opts or {}), extra or "")


def price_options(d, o, marks=None):
    """Drawing options for a price chart from get_chart()'s answer d and the settings o {"style", "sma20", ..., "vol"}."""
    meta = {"places": d["places"], "range": d["range"], "intraday": d["intraday"], "gmtoffset": d["gmtoffset"], "symbol": d["symbol"]}
    return {"style": o.get("style") or "candle", "sma": [p for p, k in ((20, "sma20"), (50, "sma50"), (200, "sma200")) if o.get(k)], "bb": bool(o.get("bb")),
            "rsi": bool(o.get("rsi")), "vol": bool(o.get("vol")), "meta": meta, "marks": list(marks or [])}


def destroy(el):
    window.TD.destroy(el)


def ny_clock():
    """{time: "10:42", open: True/False, label} for New York, from the browser's clock (holidays not known)."""
    return window.TD.nyClock()
