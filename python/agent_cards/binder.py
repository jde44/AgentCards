"""Render a set of Agent Cards as a trading-card binder page: self-contained HTML (front + flip-side details) or SVG.

Every card is checked with core.check (optionally against a trust list) before it is drawn, so a tampered, expired or
untrusted card always shows as VOID. A card with no signature is drawn as an UNSIGNED preview and never as genuine.
The HTML has no scripts and makes no external requests (system fonts only), and prints cleanly to PDF from any
browser. The SVG shows card fronts only and is handy for images, slides and README previews."""
import datetime as dt
import html
import json
from pathlib import Path

from . import core

CSS = """:root{--felt:#101820;--line:#2A3B47;--paper:#F4EFE4;--ink:#1B1B1B;--muted:#A9B6BD;--gold:#E3B341;--blue:#2F6FDB;
--silver:#BFC7CC;--red:#C8402F}*{box-sizing:border-box}body{margin:0;background:var(--felt);color:var(--paper);
font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,Helvetica,Arial,sans-serif}
header{padding:24px 20px 8px;max-width:1240px;margin:0 auto}h1{font:700 30px/1.1 Impact,"Arial Narrow",sans-serif;
letter-spacing:.04em;margin:0 0 6px;text-transform:uppercase}.sub{color:var(--muted);margin:0 0 4px}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;padding:16px 20px 40px;max-width:1240px;margin:0 auto}
.card{border:2px solid var(--line);border-radius:18px;padding:14px;background:#16222C;display:flex;flex-direction:column;gap:10px;min-width:0;break-inside:avoid}
.card.t-GOLD{border-color:var(--gold)}.card.t-VERIFIED{border-color:var(--blue)}.card.t-UNVERIFIED{border-color:var(--silver)}
.card.t-VOID{border-color:var(--red);background:repeating-linear-gradient(135deg,#1d1416 0 10px,#24171a 10px 20px)}
.top{display:flex;justify-content:space-between;align-items:center;gap:8px}.badges{display:flex;gap:4px}
.pill{border-radius:999px;padding:2px 10px;font-weight:700;font-size:12px;letter-spacing:.06em}
.p-GOLD{background:var(--gold);color:#1B1300}.p-VERIFIED{background:var(--blue);color:#fff}.p-UNVERIFIED{background:var(--silver);color:#111}
.p-VOID{background:var(--red);color:#fff}.p-UNSIGNED{background:#3A4650;color:#fff}.p-RC{background:var(--paper);color:var(--ink)}
.name{font:700 22px/1.1 Impact,"Arial Narrow",sans-serif;text-transform:uppercase;letter-spacing:.03em;margin:0;overflow-wrap:anywhere}
.role{color:var(--muted);margin:0;font-size:13px}.stats{display:grid;grid-template-columns:1fr 1fr;gap:6px}
.stat{background:#0C131A;border:1px solid var(--line);border-radius:10px;padding:6px 8px;min-width:0}
.stat b{display:block;color:var(--gold);font-size:11px;letter-spacing:.08em;text-transform:uppercase}
.stat span{overflow-wrap:anywhere;font-size:13px}.void-note{color:#FFB4A8;font-weight:700;margin:0}
details{background:var(--paper);color:var(--ink);border-radius:12px}summary{cursor:pointer;padding:8px 12px;font-weight:700;color:var(--ink)}
summary:focus-visible{outline:3px solid var(--gold);outline-offset:2px}.back{display:flex;flex-direction:column;max-height:340px}
.back dl{margin:0;padding:0 12px;overflow:auto;flex:1}.back dt{font-weight:700;font-size:12px;color:#4A3B12;margin-top:6px}
.back dd{margin:0;overflow-wrap:anywhere;font-size:13px}.back a{color:#1D4FA8}
.chips{display:flex;flex-wrap:wrap;gap:4px}.chip{border:1px solid #8A7A55;border-radius:999px;padding:0 8px;font-size:12px}
.foot{border-top:1px solid #C9BFA8;padding:8px 12px;font-size:12px;background:#EDE5D3;color:var(--ink);border-radius:0 0 12px 12px}
.finding{font-size:12px;color:#6B2A24;margin:2px 0}footer{color:var(--muted);text-align:center;padding:0 20px 30px;font-size:12px}
@media print{body{background:#fff;color:#000}details{display:block}details>summary{display:none}.back{max-height:none}}"""

UNSIGNED = {"status": "UNSIGNED", "tier": None, "rookie": False, "void_reason": None, "fingerprint": None,
            "signature_status": "UNSIGNED", "trusted": None}


def load_cards(path):
    """Cards from a folder (uses signed/ when present, else unsigned/, else the folder itself) or a list of files.
    Skips findings.json. -> list of (card, Path)."""
    if isinstance(path, (list, tuple)):
        files = [Path(p) for p in path]
    else:
        path = Path(path)
        if path.is_file():
            files = [path]
        else:
            folder = path
            for sub in ("signed", "unsigned"):
                if (path / sub).is_dir() and any((path / sub).glob("*.json")):
                    folder = path / sub
                    break
            files = sorted(folder.glob("*.json"))
    return [(json.loads(p.read_text(encoding="utf-8")), p) for p in files if p.name != "findings.json"]


def assess(card, trusted_keys, today):
    if "signature" not in card and "public_key" not in card:
        return dict(UNSIGNED, rookie=core.is_rookie(card, today))
    return core.check(card, trusted_keys, today)


def label_for(res):
    t = res["status"]
    if t == "GOLD":
        return "GOLD · VERIFIED"
    if t == "UNSIGNED":
        return "UNSIGNED · PREVIEW"
    if t == "VOID":
        reason = res["void_reason"] or ""
        if "expired" in reason:
            return "VOID · EXPIRED"
        if res["signature_status"] == "INVALID":
            return "VOID · TAMPERED"
        if "trust list" in reason:
            return "VOID · UNTRUSTED"
        return "VOID"
    return t


def sig_text(res):
    if res["status"] == "UNSIGNED":
        return "not signed yet"
    if res["status"] == "VOID":
        return f"VOID: {res['void_reason']}"
    return "signature checks out" + (" · trusted key" if res["trusted"] else "")


def _g(card, *keys, default=""):
    v = card
    for k in keys:
        if not isinstance(v, dict) or k not in v:
            return default
        v = v[k]
    return v


def card_html(card, res, findings=()):
    e = html.escape
    t = res["status"]
    rc = "<span class='pill p-RC' title='Issued in the last 30 days'>RC</span>" if res.get("rookie") else ""
    stats = "".join(f"<div class='stat'><b>{k}</b><span>{e(str(v))}</span></div>" for k, v in
                    (("Model", _g(card, "model", "name")), ("Provider", _g(card, "provider")),
                     ("Harness", _g(card, "harness")), ("Quant", _g(card, "quantization"))))
    c = _g(card, "controls", default={}) or {}
    best = "<br>".join(f"• {e(b)}" for b in _g(card, "best_uses", default=[]) or []) or "—"
    url = _g(card, "best_uses_url")
    if url:
        best += f"<br><a href='{e(url)}' rel='noopener noreferrer'>More: {e(url)}</a>"
    model = _g(card, "model", "name") + (f" ({_g(card, 'model', 'version')})" if _g(card, "model", "version") else "")
    rows = [("Owner", e(_g(card, "owner") or "Nobody named")), ("Model", e(model)), ("Provider", e(_g(card, "provider"))),
            ("Harness", e(_g(card, "harness"))), ("Quantization", e(_g(card, "quantization"))),
            ("Access", "<span class='chips'>" + ("".join(f"<span class='chip'>{e(s)}</span>" for s in _g(card, "scopes", default=[]) or [])
                                                 or "none") + "</span>"),
            ("Safeguards", e("Logging " + ("on" if c.get("logging") else "off") + " · a person approves "
                             + (", ".join(c.get("human_approval_for") or []) or "nothing")
                             + (" · personal data minimised" if c.get("pii_minimised") else ""))),
            ("Data residency", e(_g(card, "data", "residency"))), ("Audit log", e(_g(card, "audit", "log"))),
            ("Scouting report · best uses", best)]
    if findings:
        rows.append(("Findings", "".join(f"<p class='finding'>{e(f)}</p>" for f in findings)))
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    sig = sig_text(res)
    foot = f"Valid {e(_g(card, 'issued'))} → {e(_g(card, 'expires'))} · key {e(res['fingerprint'] or '—')} · {e(sig)}"
    void = f"<p class='void-note'>{e(res['void_reason'])}</p>" if t == "VOID" else ""
    sub = " · ".join(x for x in (_g(card, "organisation"), _g(card, "role")) if x)
    return (f"<article class='card t-{t}' aria-label='{e(_g(card, 'name'))} agent card'><div class='top'><span class='mono'>"
            f"AGENT CARD · {e(str(_g(card, 'id')).upper())}</span><span class='badges'>{rc}<span class='pill p-{t}'>{e(label_for(res))}"
            f"</span></span></div><h2 class='name'>{e(_g(card, 'name'))}</h2><p class='role'>{e(sub)}</p>{void}"
            f"<div class='stats'>{stats}</div><details><summary>Flip: stats and scouting report</summary><div class='back'>"
            f"<dl>{dl}</dl><div class='foot mono'>{foot}</div></div></details>"
            f"<div class='foot mono' aria-label='signature status'>{e(sig)}</div></article>")


def render_html(cards, today=None, trusted_keys=None, title="Agent Binder", subtitle=None, footer=None, findings=None):
    """cards: list of card dicts. Returns one self-contained HTML page."""
    today = today or dt.date.today().isoformat()
    findings = findings or {}
    e = html.escape
    items, counts = [], {}
    for card in cards:
        res = assess(card, trusted_keys, today)
        counts[res["status"]] = counts.get(res["status"], 0) + 1
        items.append(card_html(card, res, findings.get(_g(card, "id"), [])))
    tally = " · ".join(f"{counts[k]} {k.lower()}" for k in ("GOLD", "VERIFIED", "UNVERIFIED", "VOID", "UNSIGNED") if counts.get(k))
    if trusted_keys is None:
        trust = "Signatures checked against each card's own key (spec v0.2: proves the card is unchanged, not who signed it)."
    elif trusted_keys:
        trust = "Checked against trusted key(s) " + ", ".join(core.key_fingerprint(k) for k in trusted_keys) + "; any other key is Void."
    else:
        trust = "No trusted key supplied: every signed card shows Void (fail closed)."
    sub = subtitle if subtitle is not None else f"{len(items)} agent cards · {tally} · checked {today}"
    foot = footer if footer is not None else "Agent Cards · spec agent-card/0.2 · MIT licence"
    return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{e(title)}</title><style>{CSS}</style></head><body><header><h1>{e(title)}</h1><p class='sub'>{e(sub)}</p>"
            f"<p class='sub'>{e(trust)}</p></header><main class='grid'>{''.join(items)}</main><footer>{e(foot)}</footer></body></html>")


# ---- SVG (card fronts) ----
SVG_COLORS = {"GOLD": "#E3B341", "VERIFIED": "#2F6FDB", "UNVERIFIED": "#BFC7CC", "VOID": "#C8402F", "UNSIGNED": "#3A4650"}
SVG_INK = {"GOLD": "#1B1300", "VERIFIED": "#FFFFFF", "UNVERIFIED": "#111111", "VOID": "#FFFFFF", "UNSIGNED": "#FFFFFF"}


def _clip(s, n):
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"


def card_svg(card, res, x, y, w=300, h=430):
    e = lambda s: html.escape(str(s), quote=True)  # noqa: E731
    t = res["status"]
    col = SVG_COLORS[t]
    out = [f"<g transform='translate({x},{y})'><g clip-path='url(#cardclip)'>",
           f"<rect width='{w}' height='{h}' fill='{'url(#voidstripe)' if t == 'VOID' else '#16222C'}'/>",
           f"<text x='14' y='26' class='mono'>AGENT CARD · {e(_clip(str(_g(card, 'id')).upper(), 22))}</text>"]
    lab = label_for(res)
    lw = 8 * len(lab) + 16
    out.append(f"<rect x='{w - 14 - lw}' y='38' width='{lw}' height='22' rx='11' fill='{col}'/>"
               f"<text x='{w - 14 - lw / 2}' y='53' text-anchor='middle' class='pill' style='fill:{SVG_INK[t]}'>{e(lab)}</text>")
    if res.get("rookie"):
        out.append("<rect x='14' y='38' width='38' height='22' rx='11' fill='#F4EFE4'/>"
                   "<text x='33' y='53' text-anchor='middle' class='pill' style='fill:#1B1B1B'>RC</text>")
    out.append(f"<text x='14' y='92' class='name'>{e(_clip(str(_g(card, 'name')).upper(), 20))}</text>")
    sub = " · ".join(x for x in (_g(card, "organisation"), _g(card, "role")) if x)
    out.append(f"<text x='14' y='112' class='sub'>{e(_clip(sub, 44))}</text>")
    stats = (("MODEL", _g(card, "model", "name")), ("PROVIDER", _g(card, "provider")),
             ("HARNESS", _g(card, "harness")), ("QUANT", _g(card, "quantization")))
    for i, (k, v) in enumerate(stats):
        sx, sy = 14 + (i % 2) * 140, 126 + (i // 2) * 54
        out.append(f"<rect x='{sx}' y='{sy}' width='132' height='46' rx='10' fill='#0C131A' stroke='#2A3B47'/>"
                   f"<text x='{sx + 8}' y='{sy + 17}' class='k'>{k}</text><text x='{sx + 8}' y='{sy + 35}' class='v'>{e(_clip(v, 19))}</text>")
    out.append("<text x='14' y='256' class='k'>SCOUTING REPORT · BEST USES</text>")
    best = list(_g(card, "best_uses", default=[]) or [])[:4] or ([f"See {_g(card, 'best_uses_url')}"] if _g(card, "best_uses_url") else ["—"])
    for i, b in enumerate(best):
        out.append(f"<text x='14' y='{276 + i * 18}' class='v'>• {e(_clip(b, 38))}</text>")
    scopes = _g(card, "scopes", default=[]) or []
    out.append(f"<text x='14' y='358' class='k'>ACCESS</text><text x='70' y='358' class='v'>{e(_clip(', '.join(scopes) or 'none', 30))}</text>")
    short = {"UNSIGNED": "not signed yet", "VOID": "VOID"}.get(t, "signature ok" + (" · trusted" if res.get("trusted") else ""))
    if t == "VOID":
        out.append(f"<text x='14' y='378' class='void'>{e(_clip(res['void_reason'] or 'void', 44))}</text>")
    out.append(f"<rect x='0' y='{h - 40}' width='{w}' height='40' rx='0' fill='#EDE5D3'/>"
               f"<text x='14' y='{h - 23}' class='foot'>{e(_g(card, 'issued'))} → {e(_g(card, 'expires'))}</text>"
               f"<text x='14' y='{h - 9}' class='foot'>key {e(res['fingerprint'] or '—')} · {e(short)}</text>")
    out.append(f"</g><rect x='1.5' y='1.5' width='{w - 3}' height='{h - 3}' rx='17' fill='none' stroke='{col}' stroke-width='3'/></g>")
    return "".join(out)


def render_svg(cards, today=None, trusted_keys=None, title="Agent Binder", columns=4):
    today = today or dt.date.today().isoformat()
    w, h, gap, pad, head = 300, 430, 20, 24, 70
    n = max(len(cards), 1)
    cols = min(columns, n)
    rows = (n + cols - 1) // cols
    W, H = pad * 2 + cols * w + (cols - 1) * gap, head + pad + rows * h + (rows - 1) * gap + pad
    body = [card_svg(c, assess(c, trusted_keys, today), pad + (i % cols) * (w + gap), head + (i // cols) * (h + gap))
            for i, c in enumerate(cards)]
    style = ("text{font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;fill:#F4EFE4}"
             ".mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11px;fill:#A9B6BD}"
             ".pill{font-size:11px;font-weight:700;letter-spacing:.06em}.name{font:700 24px Impact,'Arial Narrow',sans-serif}"
             ".sub{font-size:12px;fill:#A9B6BD}.k{font-size:10px;font-weight:700;letter-spacing:.08em;fill:#E3B341}"
             ".v{font-size:13px}.void{font-size:12px;font-weight:700;fill:#FFB4A8}"
             ".foot{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:10px;fill:#1B1B1B}"
             ".title{font:700 30px Impact,'Arial Narrow',sans-serif;letter-spacing:.04em}")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}' viewBox='0 0 {W} {H}' role='img' "
            f"aria-label='{html.escape(title, quote=True)}'><defs><style>{style}</style>"
            "<pattern id='voidstripe' width='20' height='20' patternUnits='userSpaceOnUse' patternTransform='rotate(45)'>"
            "<rect width='20' height='20' fill='#1d1416'/><rect width='10' height='20' fill='#24171a'/></pattern>"
            "<clipPath id='cardclip'><rect width='300' height='430' rx='18'/></clipPath></defs>"
            f"<rect width='{W}' height='{H}' fill='#101820'/><text x='{pad}' y='48' class='title'>{html.escape(title.upper())}</text>"
            f"<text x='{W - pad}' y='48' text-anchor='end' class='mono'>checked {html.escape(today)} · agent-card/0.2</text>"
            + "".join(body) + "</svg>")
