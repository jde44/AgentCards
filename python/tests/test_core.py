"""Core verifier, signer and tier logic (spec agent-card/0.2). Keys are throwaway and made at run time."""
import base64
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
from agent_cards import CardError, canonical, check, core, generate_keypair, is_rookie, sign_card, tier, validate, verify_signature  # noqa: E402

TODAY = "2026-12-11"


def body(**over):
    card = {"spec": "agent-card/0.2", "id": "test-agent", "name": "Test Agent", "organisation": "Example Org (fictional)",
            "owner": "Ops Lead", "role": "Testing", "model": {"name": "Example Model 7B"}, "provider": "Self-hosted",
            "harness": "Custom loop", "quantization": "Q4_K_M (4-bit GGUF)", "best_uses": ["Testing"], "best_uses_url": "",
            "scopes": ["docs.read"], "controls": {"logging": True, "human_approval_for": ["send", "payment"], "pii_minimised": True},
            "data": {"residency": "local"}, "audit": {"log": "https://example.org/audit"}, "issued": "2026-09-01", "expires": "2099-01-01"}
    card.update(over)
    return card


class Canonical(unittest.TestCase):
    def test_sorted_compact(self):
        self.assertEqual('{"a":[1,true,null,"x"],"b":{"c":"d","z":1}}', canonical({"b": {"z": 1, "c": "d"}, "a": [1, True, None, "x"]}))

    def test_unicode_and_escapes_match_json_stringify(self):
        self.assertEqual('"café \\"q\\" \\n \\u0001"', canonical('café "q" \n \x01'))

    def test_floats_rejected(self):
        with self.assertRaises(CardError):
            canonical({"a": 1.5})


class SignVerify(unittest.TestCase):
    def setUp(self):
        self.priv, self.pub = generate_keypair()

    def test_round_trip_and_deterministic(self):
        a, b = sign_card(body(), self.priv), sign_card(body(), self.priv)
        self.assertTrue(verify_signature(a))
        self.assertEqual(a["signature"], b["signature"])           # RFC 6979 nonces
        self.assertNotIn("d", a["public_key"])
        validate(a)

    def test_any_change_breaks_the_signature(self):
        s = sign_card(body(), self.priv)
        for mutate in (lambda c: c["scopes"].append("payments.execute"), lambda c: c.update(owner=""),
                       lambda c: c["controls"].update(logging=False), lambda c: c.update(expires="2100-01-01")):
            c = copy.deepcopy(s)
            mutate(c)
            self.assertFalse(verify_signature(c))
            self.assertEqual("VOID", check(c, today=TODAY)["status"])

    def test_bad_signatures_and_keys_fail_closed(self):
        s = sign_card(body(), self.priv)
        for sig in ("", "not base64!", base64.b64encode(b"\0" * 64).decode(), base64.b64encode(b"x" * 10).decode()):
            self.assertFalse(verify_signature({**s, "signature": sig}))
        self.assertFalse(verify_signature({**s, "public_key": {**s["public_key"], "x": s["public_key"]["y"]}}))
        with self.assertRaises(CardError):
            core.public_point(self.priv)                               # a private JWK is never accepted as a public key

    def test_resign_replaces_key(self):
        other, other_pub = generate_keypair()
        s = sign_card(sign_card(body(), self.priv), other)
        self.assertEqual(other_pub, s["public_key"])
        self.assertTrue(verify_signature(s))


class Validate(unittest.TestCase):
    def test_schema_rules(self):
        priv, _ = generate_keypair()
        bad = [dict(id="Bad ID"), dict(spec="agent-card/0.1"), dict(scopes=["notascope"]), dict(scopes=["a.b", "a.b"]),
               dict(best_uses_url="http://insecure.example"), dict(data={"residency": "moon"}), dict(issued="2027-01-01", expires="2026-01-01"),
               dict(model={"name": "x", "extra": 1}), dict(extra_field=1), dict(best_uses=["x"] * 13), dict(audit={"log": ""})]
        for over in bad:
            with self.subTest(over=over), self.assertRaises((CardError, ValueError)):
                validate(sign_card(body(**over), priv))

    def test_unsigned_draft(self):
        validate(body(), signed=False)
        with self.assertRaises(CardError):
            validate(body())


class Tiers(unittest.TestCase):
    def setUp(self):
        self.priv, self.pub = generate_keypair()

    def st(self, card, trusted=None, today=TODAY):
        return check(sign_card(card, self.priv), trusted, today)

    def test_all_tiers(self):
        self.assertEqual("GOLD", self.st(body())["status"])
        self.assertEqual("GOLD", self.st(body(data={"residency": "in-country"}))["status"])
        self.assertEqual("VERIFIED", self.st(body(data={"residency": "cloud"}))["status"])
        self.assertEqual("VERIFIED", self.st(body(controls={"logging": True, "human_approval_for": ["send"], "pii_minimised": True}))["status"])
        self.assertEqual("VERIFIED", self.st(body(controls={"logging": True, "human_approval_for": ["payment"]}))["status"])
        self.assertEqual("UNVERIFIED", self.st(body(owner=""))["status"])
        self.assertEqual("UNVERIFIED", self.st(body(owner="   "))["status"])
        self.assertEqual("UNVERIFIED", self.st(body(model={"name": "Undisclosed"}))["status"])
        self.assertEqual("UNVERIFIED", self.st(body(provider="Undisclosed"))["status"])
        r = self.st(body(issued="2026-01-01", expires="2026-06-01"))
        self.assertEqual(("VOID", "card expired on 2026-06-01"), (r["status"], r["void_reason"]))
        self.assertEqual("GOLD", tier(body()))

    def test_expiry_day_is_still_valid(self):
        self.assertEqual("GOLD", self.st(body(expires=TODAY))["status"])

    def test_rookie_mark(self):
        self.assertTrue(self.st(body(issued="2026-11-11"))["rookie"])     # 30 days
        self.assertFalse(self.st(body(issued="2026-11-10"))["rookie"])    # 31 days
        self.assertFalse(is_rookie(body(issued="2027-01-01"), TODAY))     # future-dated cards are not rookies

    def test_trust_list(self):
        _, stranger = generate_keypair()
        self.assertEqual("GOLD", self.st(body(), [self.pub])["status"])
        r = self.st(body(), [stranger])
        self.assertEqual(("VOID", False), (r["status"], r["trusted"]))
        self.assertEqual("VOID", self.st(body(), [])["status"])           # empty trust list trusts nothing
        self.assertIsNone(self.st(body())["trusted"])

    def test_malformed_is_void_not_an_exception(self):
        for c in ({}, [], {"spec": "agent-card/0.2"}, "text"):
            self.assertEqual("VOID", check(c, today=TODAY)["status"])


class PublicExamples(unittest.TestCase):
    """The repository's v0.2 examples were signed by the Node tools: Python must agree with them."""

    def test_examples(self):
        ex = ROOT / "examples"
        for name, sig in (("invoice-bot", True), ("inbox-helper", True), ("policy-scout", True), ("tampered-invoice-bot", False)):
            card = json.loads((ex / f"{name}.json").read_text())
            with self.subTest(name=name):
                validate(card)
                self.assertEqual(sig, verify_signature(card))


if __name__ == "__main__":
    unittest.main()
