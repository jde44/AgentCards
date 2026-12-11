#!/usr/bin/env python3
"""Build the SAMPLE binder: seven FICTIONAL agents for a fictional organisation, one per tier and edge case.

  Ledger Lark (Gold) · Inbox Owl (Verified) · Calendar Cricket (Gold, rookie RC) · Rumour Raven (Unverified: no owner)
  Mystery Moth (Unverified: undisclosed model) · Payment Pelican (Void: tampered after signing)
  Archive Tortoise (Void: expired)

Signing uses a THROWAWAY DEMO KEY generated in memory on every run. The private key is never written to disk; only the
public half is saved, as demo-public-key.jwk.json, labelled "demo only - do not trust". Re-running the script makes a new
key, so every signature changes. Nothing here is a real organisation, person or agent.

Usage:  python3 examples/sample-binder/build.py [--today YYYY-MM-DD]"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "python"))
from agent_cards import binder, cards, core, signing  # noqa: E402

ORG = "Harbour & Hive Co. (fictional)"
BUILD_DATE = "2026-12-11"
DEMO_LABEL = "DEMO ONLY - DO NOT TRUST. Throwaway key for the fictional sample binder; its private half was discarded."


def build(today=BUILD_DATE, out=HERE):
    out = Path(out)
    results = cards.build_all(cards.read_roster(HERE / "roster.csv"), dt.date.fromisoformat(today), ORG)
    priv, pub = signing.generate_keypair()          # in memory only
    signed = []
    for card, _ in results:
        s = signing.sign_card(card, priv)
        if s["id"] == "payment-pelican":            # tamper AFTER signing: quietly grant itself payment execution
            s["scopes"].append("payments.execute")
            s["controls"]["human_approval_for"].remove("payment")
        signed.append(s)
    del priv
    (out / "cards").mkdir(exist_ok=True)
    for s in signed:
        (out / "cards" / f"{s['id']}.json").write_text(json.dumps(s, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "demo-public-key.jwk.json").write_text(json.dumps({"_comment": DEMO_LABEL, **pub}, indent=2) + "\n", encoding="utf-8")
    findings = {c["id"]: f for c, f in results}
    (out / "findings.json").write_text(json.dumps(findings, indent=2) + "\n", encoding="utf-8")
    title = "Sample Agent Binder"
    foot = "Fictional sample · signed with a throwaway demo key (do not trust) · Agent Cards spec agent-card/0.2 · MIT"
    (out / "binder.html").write_text(binder.render_html(signed, today, [pub], title, findings=findings, footer=foot), encoding="utf-8")
    (out / "binder.svg").write_text(binder.render_svg(signed, today, [pub], title), encoding="utf-8")
    return {s["id"]: core.check(s, [pub], today) for s in signed}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the fictional sample binder.")
    ap.add_argument("--today", default=BUILD_DATE)
    a = ap.parse_args(argv)
    for cid, r in build(a.today).items():
        print(f"{r['status']:<10}{' RC' if r['rookie'] else '   '} {cid}{'  (' + r['void_reason'] + ')' if r['void_reason'] else ''}")
    print(f"Wrote cards/, demo-public-key.jwk.json, findings.json, binder.html and binder.svg in {HERE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
