"""agent-cards command line.

  agent-cards keygen KEY.json                     make a private key (keep it secret; never commit it)
  agent-cards pubkey KEY.json [OUT.json]          print or write the public half of a key
  agent-cards sign CARD.json KEY.json [OUT.json]  sign a card (like tools/sign.mjs)
  agent-cards verify CARD.json ...                signature + expiry, PASS/FAIL (like tools/verify.mjs)
  agent-cards check CARD.json ... [--trust PUB.json]  full check: tier, rookie mark, void reason (JSON with --json)
  agent-cards build-cards ROSTER.csv OUT_DIR --organisation NAME [--write]   unsigned cards + findings
  agent-cards binder CARDS_DIR_OR_FILES ... [--out binder.html] [--svg binder.svg] [--trust PUB.json] [--title T]
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import binder, cards, core, signing


def _today(a):
    return a.today or dt.date.today().isoformat()


def _trust(paths):
    return None if paths is None else [core.load_jwk(p) for p in paths]


def cmd_keygen(a):
    priv, pub = signing.generate_keypair()
    try:
        signing.write_private_key(a.key, priv)
    except FileExistsError:
        print(f"{a.key} already exists; refusing to overwrite.", file=sys.stderr)
        return 1
    print(f"Private key written to {a.key} (fingerprint {core.key_fingerprint(pub)}). Keep it out of version control.")
    return 0


def cmd_pubkey(a):
    jwk = core.public_jwk(json.loads(Path(a.key).read_text(encoding="utf-8")))
    text = json.dumps(jwk, indent=2) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"Public key written to {a.out}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_sign(a):
    card = json.loads(Path(a.card).read_text(encoding="utf-8"))
    key = json.loads(Path(a.key).read_text(encoding="utf-8"))
    signed = signing.sign_card(card, key)
    core.validate(signed)
    out = a.out or a.card
    Path(out).write_text(json.dumps(signed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Signed {signed['name']} -> {out}")
    return 0


def cmd_verify(a):
    today, failed = _today(a), 0
    for f in a.cards:
        card = json.loads(Path(f).read_text(encoding="utf-8"))
        sig_ok = core.verify_signature(card)
        in_date = str(card.get("expires", "")) >= today
        ok = sig_ok and in_date
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {f}  signature:{'ok' if sig_ok else 'BROKEN'}  expires:{card.get('expires')}"
              f"{'' if in_date else ' (EXPIRED)'}")
    return 1 if failed else 0


def cmd_check(a):
    today, trusted, results, void = _today(a), _trust(a.trust), [], 0
    for f in a.cards:
        res = core.check(json.loads(Path(f).read_text(encoding="utf-8")), trusted, today)
        res["file"] = str(f)
        results.append(res)
        void += res["status"] == "VOID"
        if not a.json:
            mark = " RC" if res["rookie"] else ""
            why = f"  ({res['void_reason']})" if res["void_reason"] else ""
            print(f"{res['status']:<10}{mark:<3} {f}  key {res['fingerprint'] or '-'}{why}")
    if a.json:
        print(json.dumps(results, indent=2))
    return 1 if void else 0


def cmd_build_cards(a):
    today = dt.date.fromisoformat(_today(a))
    rows = cards.read_roster(a.roster)
    approvals = [x.strip() for x in a.approvals.split(",")] if a.approvals else None
    results = cards.build_all(rows, today, a.organisation or "", approvals, a.valid_days)
    for card, f in results:
        print(f"{card['id']:<24} {card['name'][:30]:<30} owner={card['owner'][:16]:<16} model={card['model']['name'][:24]:<24} "
              f"res={card['data']['residency']:<10} expires={card['expires']} scopes={len(card['scopes'])}")
        for x in f:
            print(f"    - {x}")
    if a.write:
        cards.write_cards(results, a.out, today, Path(a.roster).name)
        print(f"\nWrote {len(results)} unsigned cards and FINDINGS.md to {a.out}")
    else:
        print(f"\nDry run: {len(results)} agents. Nothing written (use --write).")
    return 0


def cmd_binder(a):
    today = _today(a)
    src = a.cards[0] if len(a.cards) == 1 else a.cards
    loaded = binder.load_cards(src)
    items = [c for c, _ in loaded]
    findings = {}
    if len(a.cards) == 1 and Path(a.cards[0]).is_dir():
        fp = Path(a.cards[0]) / "unsigned" / "findings.json"
        if fp.exists():
            findings = json.loads(fp.read_text(encoding="utf-8"))
    trusted = _trust(a.trust)
    out = Path(a.out)
    out.write_text(binder.render_html(items, today, trusted, a.title, findings=findings, footer=a.footer), encoding="utf-8")
    print(f"Wrote {out} ({len(items)} cards)")
    if a.svg:
        Path(a.svg).write_text(binder.render_svg(items, today, trusted, a.title, a.columns), encoding="utf-8")
        print(f"Wrote {a.svg}")
    return 0


def parser():
    ap = argparse.ArgumentParser(prog="agent-cards", description="Agent Cards (spec agent-card/0.2) reference tools.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("keygen", help="make a private key")
    p.add_argument("key")
    p.set_defaults(fn=cmd_keygen)
    p = sub.add_parser("pubkey", help="public half of a key")
    p.add_argument("key")
    p.add_argument("out", nargs="?")
    p.set_defaults(fn=cmd_pubkey)
    p = sub.add_parser("sign", help="sign a card")
    p.add_argument("card")
    p.add_argument("key")
    p.add_argument("out", nargs="?")
    p.set_defaults(fn=cmd_sign)
    for name, fn, hlp in (("verify", cmd_verify, "signature and expiry"), ("check", cmd_check, "tier, rookie mark, void reason")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("cards", nargs="+")
        p.add_argument("--today", help="YYYY-MM-DD (default: today)")
        if name == "check":
            p.add_argument("--trust", action="append", help="trusted public JWK file; repeatable")
            p.add_argument("--json", action="store_true")
        p.set_defaults(fn=fn)
    p = sub.add_parser("build-cards", help="unsigned cards from a CSV/JSON roster")
    p.add_argument("roster")
    p.add_argument("out")
    p.add_argument("--organisation")
    p.add_argument("--approvals", help="comma list (default send,payment,delete)")
    p.add_argument("--valid-days", type=int, default=cards.DEFAULT_VALID_DAYS)
    p.add_argument("--today")
    p.add_argument("--write", action="store_true")
    p.set_defaults(fn=cmd_build_cards)
    p = sub.add_parser("binder", help="render cards as a binder page")
    p.add_argument("cards", nargs="+", help="a folder of cards or card files")
    p.add_argument("--out", default="binder.html")
    p.add_argument("--svg")
    p.add_argument("--columns", type=int, default=4)
    p.add_argument("--trust", action="append")
    p.add_argument("--title", default="Agent Binder")
    p.add_argument("--footer")
    p.add_argument("--today")
    p.set_defaults(fn=cmd_binder)
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        return a.fn(a)
    except (core.CardError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
