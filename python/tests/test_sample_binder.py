"""The committed fictional sample binder: every tier present, every card complete, no private key anywhere."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "examples" / "sample-binder"
sys.path.insert(0, str(ROOT / "python"))
from agent_cards import check, load_jwk, validate  # noqa: E402

BUILD_DATE = "2026-12-11"
EXPECTED = {"ledger-lark": ("GOLD", False), "inbox-owl": ("VERIFIED", False), "calendar-cricket": ("GOLD", True),
            "rumour-raven": ("UNVERIFIED", False), "mystery-moth": ("UNVERIFIED", False),
            "payment-pelican": ("VOID", False), "archive-tortoise": ("VOID", False)}


class SampleBinder(unittest.TestCase):
    def setUp(self):
        self.key = load_jwk(SAMPLE / "demo-public-key.jwk.json")
        self.cards = {p.stem: json.loads(p.read_text()) for p in (SAMPLE / "cards").glob("*.json")}

    def test_tiers_as_designed(self):
        self.assertEqual(set(EXPECTED), set(self.cards))
        for cid, (status, rookie) in EXPECTED.items():
            r = check(self.cards[cid], [self.key], BUILD_DATE)
            with self.subTest(card=cid):
                self.assertEqual((status, rookie), (r["status"], r["rookie"]))
        self.assertIn("tampered", check(self.cards["payment-pelican"], [self.key], BUILD_DATE)["void_reason"])
        self.assertIn("expired", check(self.cards["archive-tortoise"], [self.key], BUILD_DATE)["void_reason"])

    def test_every_card_declares_what_runs_it(self):
        for cid, c in self.cards.items():
            with self.subTest(card=cid):
                validate(c)
                for k in ("provider", "harness", "quantization"):
                    self.assertTrue(c[k])
                self.assertTrue(c["model"]["name"])
                self.assertTrue(c["best_uses"] or c["best_uses_url"])
                self.assertIn("fictional", c["organisation"])

    def test_demo_key_is_labelled_and_public_only(self):
        raw = json.loads((SAMPLE / "demo-public-key.jwk.json").read_text())
        self.assertNotIn("d", raw)
        self.assertIn("DO NOT TRUST", raw["_comment"])

    def test_binder_outputs_present(self):
        page = (SAMPLE / "binder.html").read_text()
        self.assertIn("VOID · TAMPERED", page)
        self.assertIn("VOID · EXPIRED", page)
        self.assertIn(">RC<", page)
        self.assertTrue((SAMPLE / "binder.svg").read_text().startswith("<svg"))

    def test_rebuild_in_a_temp_dir(self):
        import tempfile
        sys.path.insert(0, str(SAMPLE))
        import build  # noqa: E402
        with tempfile.TemporaryDirectory() as t:
            res = build.build(BUILD_DATE, t)
            self.assertEqual({k: v[0] for k, v in EXPECTED.items()}, {k: v["status"] for k, v in res.items()})
            self.assertFalse(any('"d"' in p.read_text() for p in Path(t).rglob("*.json")))


class RepoHygiene(unittest.TestCase):
    """No private key material is ever committed."""

    def test_no_private_keys_in_repo(self):
        try:
            files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True,
                                   check=True).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            files = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
        for f in files:
            p = ROOT / f
            if not p.is_file() or p.suffix not in (".json", ".md", ".py", ".mjs", ".csv", ".html", ".svg", ".txt", ".toml"):
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            with self.subTest(file=f):
                self.assertNotIn("BEGIN " + "PRIVATE KEY", text)
                if p.suffix == ".json":
                    self.assertIsNone(re.search(r'"d"\s*:', text))


if __name__ == "__main__":
    unittest.main()
