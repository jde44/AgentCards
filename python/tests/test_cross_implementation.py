"""Python and the Node reference tools (tools/*.mjs) must agree. Skips cleanly when Node 18+ is not installed."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
from agent_cards import canonical, check, generate_keypair, sign_card, verify_signature  # noqa: E402

NODE = shutil.which("node")


def node_ok():
    if not NODE:
        return False
    try:
        v = subprocess.run([NODE, "--version"], capture_output=True, text=True, timeout=20).stdout.strip().lstrip("v")
        return int(v.split(".")[0]) >= 18
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


HAVE_NODE = node_ok()
CARD = {"spec": "agent-card/0.2", "id": "cross-agent", "name": "Cross Agent ✓", "organisation": "Example Org (fictional) — café",
        "owner": "Ops Lead", "role": "Interop", "model": {"name": "Example 7B", "version": "2026-10"}, "provider": "Self-hosted",
        "harness": "Custom loop", "quantization": "FP8", "best_uses": ["Quotes \"and\" escapes\n", "Ünïcödé"], "best_uses_url": "",
        "scopes": ["docs.read"], "controls": {"logging": True, "human_approval_for": ["payment"], "pii_minimised": True},
        "data": {"residency": "local"}, "audit": {"log": "log"}, "issued": "2026-12-01", "expires": "2099-01-01"}


def node(*args, cwd=ROOT):
    return subprocess.run([NODE, *args], cwd=cwd, capture_output=True, text=True, timeout=60)


@unittest.skipUnless(HAVE_NODE, "Node 18+ not available")
class CrossImplementation(unittest.TestCase):
    def test_canonical_matches(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "c.json"
            p.write_text(json.dumps(CARD, ensure_ascii=False), encoding="utf-8")
            js = ("import {canonical} from './tools/lib.mjs'; import {readFileSync} from 'node:fs';"
                  f"process.stdout.write(canonical(JSON.parse(readFileSync({json.dumps(str(p))},'utf8'))));")
            r = node("--input-type=module", "-e", js)
            self.assertEqual(0, r.returncode, r.stderr)
            self.assertEqual(canonical(CARD), r.stdout)

    def test_node_signs_python_verifies(self):
        with tempfile.TemporaryDirectory() as t:
            key, card = Path(t) / "k.key.json", Path(t) / "c.json"
            card.write_text(json.dumps(CARD, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(0, node("tools/keygen.mjs", str(key)).returncode)
            r = node("tools/sign.mjs", str(card), str(key))
            self.assertEqual(0, r.returncode, r.stderr)
            signed = json.loads(card.read_text(encoding="utf-8"))
            self.assertTrue(verify_signature(signed))
            self.assertEqual("GOLD", check(signed, today="2026-12-11")["status"])

    def test_python_signs_node_verifies(self):
        priv, _ = generate_keypair()
        with tempfile.TemporaryDirectory() as t:
            good, bad = Path(t) / "good.json", Path(t) / "bad.json"
            s = sign_card(CARD, priv)
            good.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
            s["owner"] = ""
            bad.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
            r = node("tools/verify.mjs", str(good))
            self.assertEqual(0, r.returncode, r.stdout + r.stderr)
            self.assertIn("signature:ok", r.stdout)
            r = node("tools/verify.mjs", str(bad))
            self.assertEqual(1, r.returncode)
            self.assertIn("signature:BROKEN", r.stdout)

    def test_node_verifies_sample_binder_signatures(self):
        sample = ROOT / "examples" / "sample-binder" / "cards"
        r = node("tools/verify.mjs", *[str(p) for p in sorted(sample.glob("*.json"))])
        out = r.stdout
        for name in ("ledger-lark", "inbox-owl", "calendar-cricket", "rumour-raven", "mystery-moth", "archive-tortoise"):
            self.assertRegex(out, rf"{name}\.json\s+signature:ok")
        self.assertRegex(out, r"payment-pelican\.json\s+signature:BROKEN")


class PythonVerifiesNodeExamples(unittest.TestCase):
    """Runs without Node: the v0.2 examples were signed by tools/sign.mjs."""

    def test_examples(self):
        for p in sorted((ROOT / "examples").glob("*.json")):
            card = json.loads(p.read_text())
            with self.subTest(file=p.name):
                self.assertEqual(not p.name.startswith("tampered"), verify_signature(card))


if __name__ == "__main__":
    unittest.main()
