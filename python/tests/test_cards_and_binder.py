"""Card builder (read-only on the roster) and binder renderer. Synthetic rosters and throwaway keys only."""
import contextlib
import csv
import io
import datetime as dt
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
from agent_cards import binder, cards, check, core, generate_keypair, sign_card  # noqa: E402
from agent_cards import cli as _cli  # noqa: E402


class cli:  # run the CLI quietly
    @staticmethod
    def main(argv):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return _cli.main(argv)

TODAY = dt.date(2026, 12, 11)
COLS = ["id", "name", "owner", "role", "model", "provider", "harness", "quantization", "best_uses", "best_uses_url", "scopes",
        "logging", "human_approval_for", "pii_minimised", "residency", "audit_log", "issued", "expires", "status"]
ROWS = [
    ["Alpha-Agent", "Alpha Agent", "Ops Lead", "Drafting", "Example 7B", "Self-hosted", "Custom loop", "FP8", "Drafting;Summaries", "",
     "docs.read;docs.write;docs.read", "true", "send;payment", "true", "local", "https://example.org/a", "2026-11-20", "", ""],
    ["beta-agent", "Beta Agent", "", "Research", "Undisclosed", "Undisclosed", "", "", "", "", "web.read;BadScope", "", "", "", "moon",
     "", "2026-08-01", "2027-08-01", "active"],
    ["gamma-agent", "Gamma Agent", "Team", "Archive", "Example 7B", "Example Cloud", "SDK", "Unknown", "Filing", "http://x.example",
     "drive.read", "false", "send", "", "cloud", "log", "2026-01-01", "2026-03-01", ""],
    ["delta-agent", "Delta Agent", "Team", "Retired", "Example 7B", "Self-hosted", "SDK", "FP8", "x", "", "a.b", "", "", "", "local",
     "log", "2026-01-01", "", "retired"],
]


def write_roster(path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        w.writerows(ROWS)


class Builder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.roster = Path(self.tmp.name) / "roster.csv"
        write_roster(self.roster)
        self.res = {c["id"]: (c, f) for c, f in cards.build_all(cards.read_roster(self.roster), TODAY, "Example Org (fictional)")}

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_active_rows_and_roster_untouched(self):
        before = hashlib.sha256(self.roster.read_bytes()).hexdigest()
        out = Path(self.tmp.name) / "out"
        rc = cli.main(["build-cards", str(self.roster), str(out), "--organisation", "Example Org (fictional)", "--today", "2026-12-11", "--write"])
        self.assertEqual(0, rc)
        self.assertEqual(before, hashlib.sha256(self.roster.read_bytes()).hexdigest())
        self.assertEqual({"alpha-agent", "beta-agent", "gamma-agent"}, set(self.res))
        self.assertEqual(3, len([p for p in out.glob("*-agent.json")]))
        self.assertIn("UNSIGNED", (out / "FINDINGS.md").read_text())
        self.assertEqual(set(self.res), set(json.loads((out / "findings.json").read_text())))

    def test_cards_validate_once_signed(self):
        priv, _ = generate_keypair()
        for cid, (card, _) in self.res.items():
            with self.subTest(card=cid):
                self.assertNotIn("public_key", card)
                core.validate(sign_card(card, priv))

    def test_mapping_and_defaults(self):
        c, f = self.res["alpha-agent"]
        self.assertEqual(["docs.read", "docs.write"], c["scopes"])                # de-duplicated
        self.assertEqual(("2026-11-20", "2027-02-18"), (c["issued"], c["expires"]))  # issued + 90 days
        self.assertEqual(["Drafting", "Summaries"], c["best_uses"])
        b, fb = self.res["beta-agent"]
        self.assertEqual(cards.DEFAULT_APPROVALS, b["controls"]["human_approval_for"])
        self.assertEqual(("cloud", "Unknown", "Unknown", ["web.read"]), (b["data"]["residency"], b["harness"], b["quantization"], b["scopes"]))
        joined = " ".join(fb)
        for needle in ("no accountable owner", "undisclosed", "'BadScope' is not", "residency 'moon'", "harness not recorded",
                       "no best_uses and no best_uses_url"):
            self.assertIn(needle, joined)

    def test_expired_insecure_url_and_no_logging_are_findings(self):
        c, f = self.res["gamma-agent"]
        self.assertEqual("", c["best_uses_url"])
        joined = " ".join(f)
        for needle in ("not https", "expired on 2026-03-01", "logging is off", "cannot be Gold"):
            self.assertIn(needle, joined)

    def test_tiers_after_signing(self):
        priv, pub = generate_keypair()
        tiers = {cid: check(sign_card(c, priv), [pub], "2026-12-11")["status"] for cid, (c, _) in self.res.items()}
        self.assertEqual({"alpha-agent": "GOLD", "beta-agent": "UNVERIFIED", "gamma-agent": "VOID"}, tiers)

    def test_json_roster(self):
        p = Path(self.tmp.name) / "r.json"
        p.write_text(json.dumps({"agents": [{"id": "j-agent", "name": "J", "best_uses": ["a", "b"], "scopes": ["x.y"]}]}))
        (c, _), = cards.build_all(cards.read_roster(p), TODAY, "Org")
        self.assertEqual((["a", "b"], ["x.y"]), (c["best_uses"], c["scopes"]))


def demo_card(**over):
    card = {"spec": "agent-card/0.2", "id": "demo-agent", "name": "Demo Agent", "organisation": "Example Org (fictional)",
            "owner": "Ops Lead", "role": "Demo", "model": {"name": "Example 7B"}, "provider": "Self-hosted", "harness": "Custom loop",
            "quantization": "FP8", "best_uses": ["Demos"], "best_uses_url": "", "scopes": ["docs.read"],
            "controls": {"logging": True, "human_approval_for": ["send", "payment"], "pii_minimised": True},
            "data": {"residency": "local"}, "audit": {"log": "log"}, "issued": "2026-12-01", "expires": "2099-01-01"}
    card.update(over)
    return card


class Binder(unittest.TestCase):
    def setUp(self):
        self.priv, self.pub = generate_keypair()
        good = sign_card(demo_card(id="good-agent", name="Good <Agent>"), self.priv)
        bad = sign_card(demo_card(id="bad-agent", name="Tampered Agent"), self.priv)
        bad["scopes"].append("payments.execute")
        other = sign_card(demo_card(id="foreign-agent", name="Foreign Agent", issued="2026-01-01"), generate_keypair()[0])
        old = sign_card(demo_card(id="old-agent", issued="2026-01-01", expires="2026-02-01"), self.priv)
        self.cards = [good, bad, other, old]

    def test_html_checks_cards_and_is_self_contained(self):
        page = binder.render_html(self.cards, "2026-12-11", [self.pub])
        for needle in ("GOLD · VERIFIED", "VOID · TAMPERED", "VOID · UNTRUSTED", "VOID · EXPIRED", "not on the trust list",
                       "signature checks out", ">RC<", "Good &lt;Agent&gt;"):
            self.assertIn(needle, page)
        self.assertNotIn("<Agent>", page)
        self.assertNotIn("<script", page.lower())
        self.assertNotRegex(page, r"(?i)(src|href)\s*=\s*['\"]https?:")
        self.assertNotRegex(page, r"(?i)@import|fonts\.googleapis")

    def test_no_trust_list_means_spec_behaviour_and_empty_list_fails_closed(self):
        self.assertNotIn("VOID · UNTRUSTED", binder.render_html(self.cards, "2026-12-11", None))
        self.assertEqual(4, binder.render_html(self.cards, "2026-12-11", []).count("VOID · "))

    def test_unsigned_preview_is_marked_and_never_called_genuine(self):
        page = binder.render_html([demo_card()], "2026-12-11")
        self.assertIn("UNSIGNED · PREVIEW", page)
        self.assertNotIn("signature checks out", page)

    def test_svg(self):
        svg = binder.render_svg(self.cards, "2026-12-11", [self.pub], columns=2)
        self.assertTrue(svg.startswith("<svg xmlns='http://www.w3.org/2000/svg'"))
        self.assertIn("VOID · TAMPERED", svg)
        self.assertNotIn("<script", svg.lower())
        import xml.dom.minidom
        xml.dom.minidom.parseString(svg)                                       # well-formed XML

    def test_cli_binder_from_folder(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "signed"
            d.mkdir()
            for c in self.cards:
                (d / f"{c['id']}.json").write_text(json.dumps(c))
            key = Path(t) / "pub.json"
            key.write_text(json.dumps({"_comment": "test", **self.pub}))
            rc = cli.main(["binder", t, "--out", str(Path(t) / "b.html"), "--svg", str(Path(t) / "b.svg"), "--trust", str(key),
                           "--today", "2026-12-11"])
            self.assertEqual(0, rc)
            self.assertIn("4 agent cards", (Path(t) / "b.html").read_text())


class Cli(unittest.TestCase):
    def test_keygen_sign_verify_check(self):
        with tempfile.TemporaryDirectory() as t:
            key, card = Path(t) / "k.key.json", Path(t) / "c.json"
            self.assertEqual(0, cli.main(["keygen", str(key)]))
            self.assertEqual(0o600, key.stat().st_mode & 0o777)
            self.assertEqual(1, cli.main(["keygen", str(key)]))               # refuses to overwrite
            card.write_text(json.dumps(demo_card()))
            self.assertEqual(0, cli.main(["sign", str(card), str(key)]))
            self.assertNotIn('"d"', card.read_text())
            self.assertEqual(0, cli.main(["verify", str(card), "--today", "2026-12-11"]))
            pub = Path(t) / "pub.json"
            self.assertEqual(0, cli.main(["pubkey", str(key), str(pub)]))
            self.assertEqual(0, cli.main(["check", str(card), "--trust", str(pub), "--today", "2026-12-11"]))
            c = json.loads(card.read_text())
            c["owner"] = "Someone else"
            card.write_text(json.dumps(c))
            self.assertEqual(1, cli.main(["verify", str(card), "--today", "2026-12-11"]))
            self.assertEqual(1, cli.main(["check", str(card), "--today", "2026-12-11"]))


if __name__ == "__main__":
    unittest.main()
