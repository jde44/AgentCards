"""Verify Agent Cards (spec agent-card/0.2) in pure Python, with no third-party dependencies.

A card is short signed JSON describing an AI agent: owner, model, provider, harness, quantization, best uses,
scopes, safeguards, data residency and validity dates. The signature is ECDSA P-256 / SHA-256 over the canonical
JSON of the card without `public_key` and `signature` (object keys sorted at every level, no whitespace), stored as
base64 of the raw 64-byte r||s (IEEE P1363). The public key is a JWK.

A valid signature proves the card has not changed since it was signed, not who signed it (spec v0.2, section 2).
Verifiers that care who signed should pass `trusted_keys`: a card signed by any other key is then Void.

Checks fail closed: a card is VOID when it is malformed, its signature does not verify, it is signed by a key outside
a supplied trust list, or it is past `expires`.
"""
import base64
import datetime as dt
import hashlib
import json
import re

SPEC = "agent-card/0.2"
REQUIRED = ("spec", "id", "name", "organisation", "owner", "model", "provider", "harness", "quantization", "best_uses",
            "scopes", "controls", "data", "audit", "issued", "expires", "public_key", "signature")
OPTIONAL = ("role", "best_uses_url")
RESIDENCY = ("local", "in-country", "cloud")
TIERS = ("GOLD", "VERIFIED", "UNVERIFIED", "VOID")
ROOKIE_DAYS = 30
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SCOPE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_.]+$")
_URL = re.compile(r"^(https://.+)?$")

# NIST P-256 (secp256r1)
P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
A = P - 3
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
     0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


class CardError(ValueError):
    """A card is malformed or a key is unusable."""


def _js_key(k):
    # JavaScript's Array.prototype.sort() compares UTF-16 code units; match it so both implementations agree.
    return k.encode("utf-16-be")


def canonical(value):
    """Canonical JSON matching tools/lib.mjs canonical(): JSON.stringify with object keys sorted at every level."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + canonical(value[k])
                              for k in sorted(value, key=_js_key)) + "}"
    if isinstance(value, int):
        return str(value)
    raise CardError("cards may contain only strings, booleans, integers, null, lists and objects")


def unsigned_body(card):
    """The signed part of a card: everything except public_key and signature."""
    return {k: v for k, v in card.items() if k not in ("public_key", "signature")}


def signing_input(card):
    """UTF-8 bytes that are signed (spec section 2)."""
    return canonical(unsigned_body(card)).encode("utf-8")


def b64url_decode(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def b64url_int(i):
    return base64.urlsafe_b64encode(i.to_bytes(32, "big")).rstrip(b"=").decode()


def on_curve(pt):
    x, y = pt
    return 0 <= x < P and 0 <= y < P and (y * y - (x * x * x + A * x + B)) % P == 0


def point_add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    (x1, y1), (x2, y2) = p1, p2
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if p1 == p2:
        lam = (3 * x1 * x1 + A) * pow(2 * y1, -1, P) % P
    else:
        lam = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (lam * lam - x1 - x2) % P
    return x3, (lam * (x1 - x3) - y1) % P


def point_mul(k, pt):
    out = None
    while k:
        if k & 1:
            out = point_add(out, pt)
        pt = point_add(pt, pt)
        k >>= 1
    return out


def public_jwk(jwk):
    """Only the public members (kty, crv, x, y) of a JWK."""
    return {k: jwk[k] for k in ("kty", "crv", "x", "y")}


def public_point(jwk):
    """JWK -> curve point, refusing anything that is not a P-256 public key on the curve."""
    if not isinstance(jwk, dict) or jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise CardError("public_key must be an EC P-256 JWK")
    if "d" in jwk:
        raise CardError("public_key contains a private key member 'd'; never publish it")
    try:
        x, y = b64url_decode(jwk["x"]), b64url_decode(jwk["y"])
    except (KeyError, TypeError, ValueError):
        raise CardError("public_key x/y are not base64url") from None
    if len(x) != 32 or len(y) != 32:
        raise CardError("public_key x/y must be 32 bytes")
    pt = (int.from_bytes(x, "big"), int.from_bytes(y, "big"))
    if not on_curve(pt):
        raise CardError("public_key is not on P-256")
    return pt


def key_fingerprint(jwk):
    """SHA-256 of the canonical public JWK (kty, crv, x, y), first 16 hex characters."""
    return hashlib.sha256(canonical(public_jwk(jwk)).encode()).hexdigest()[:16]


def verify_signature(card):
    """True only when the card's signature verifies under the card's own public_key."""
    try:
        q = public_point(card["public_key"])
        sig = base64.b64decode(card["signature"], validate=True)
        if len(sig) != 64:
            return False
        r, s = int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")
        if not (1 <= r < N and 1 <= s < N):
            return False
        e = int.from_bytes(hashlib.sha256(signing_input(card)).digest(), "big")
        w = pow(s, -1, N)
        pt = point_add(point_mul(e * w % N, G), point_mul(r * w % N, q))
        return pt is not None and pt[0] % N == r
    except (KeyError, TypeError, ValueError, CardError):
        return False


def _text(card, k, lo=0, hi=None):
    v = card[k]
    if not isinstance(v, str) or len(v) < lo or (hi is not None and len(v) > hi):
        raise CardError(f"{k} must be text" + (f" of {lo}-{hi} characters" if hi else ""))


def validate(card, signed=True):
    """Structural checks from schema/agent-card.schema.json. Raises CardError naming the first problem.
    With signed=False, public_key and signature are not required (an unsigned draft)."""
    if not isinstance(card, dict):
        raise CardError("a card is a JSON object")
    required = REQUIRED if signed else REQUIRED[:-2]
    missing = [k for k in required if k not in card]
    if missing:
        raise CardError("card is missing " + ", ".join(missing))
    extra = [k for k in card if k not in REQUIRED + OPTIONAL]
    if extra:
        raise CardError("card has fields the spec does not define: " + ", ".join(extra))
    if card["spec"] != SPEC:
        raise CardError(f"spec must be {SPEC}")
    if not isinstance(card["id"], str) or not _ID.match(card["id"]):
        raise CardError("id must be 2-64 lowercase letters, digits and hyphens")
    _text(card, "name", 1, 64)
    _text(card, "organisation", 1, 128)
    _text(card, "owner", 0, 128)
    if "role" in card:
        _text(card, "role", 0, 64)
    for k in ("provider", "harness", "quantization"):
        _text(card, k, 1)
    m = card["model"]
    if not isinstance(m, dict) or not isinstance(m.get("name"), str) or not m["name"]:
        raise CardError("model.name is required")
    if set(m) - {"name", "version"} or ("version" in m and not isinstance(m["version"], str)):
        raise CardError("model may hold only name and version (text)")
    bu = card["best_uses"]
    if not isinstance(bu, list) or len(bu) > 12 or not all(isinstance(v, str) and 1 <= len(v) <= 120 for v in bu):
        raise CardError("best_uses must be a list of up to 12 short texts")
    if "best_uses_url" in card and (not isinstance(card["best_uses_url"], str) or not _URL.match(card["best_uses_url"])):
        raise CardError("best_uses_url must be empty or an https link")
    sc = card["scopes"]
    if not isinstance(sc, list) or not all(isinstance(s, str) and _SCOPE.match(s) for s in sc):
        raise CardError("scopes are area.action strings, for example email.read")
    if len(set(sc)) != len(sc):
        raise CardError("scopes must not repeat")
    c = card["controls"]
    if not isinstance(c, dict) or not isinstance(c.get("logging"), bool) or not isinstance(c.get("human_approval_for"), list):
        raise CardError("controls.logging and controls.human_approval_for are required")
    if "pii_minimised" in c and not isinstance(c["pii_minimised"], bool):
        raise CardError("controls.pii_minimised must be true or false")
    if not isinstance(card["data"], dict) or card["data"].get("residency") not in RESIDENCY:
        raise CardError("data.residency must be local, in-country or cloud")
    if not isinstance(card["audit"], dict) or not isinstance(card["audit"].get("log"), str) or not card["audit"]["log"]:
        raise CardError("audit.log is required")
    for k in ("issued", "expires"):
        if not isinstance(card[k], str) or not _DATE.match(card[k]):
            raise CardError(f"{k} must be YYYY-MM-DD")
        dt.date.fromisoformat(card[k])
    if card["issued"] > card["expires"]:
        raise CardError("issued is after expires")
    if signed:
        public_point(card["public_key"])
        if not isinstance(card["signature"], str):
            raise CardError("signature must be base64 text")
    canonical(card)
    return card


def tier(card):
    """Display tier for a genuine, in-date card (spec section 4): GOLD, VERIFIED or UNVERIFIED."""
    named = bool(card["owner"].strip())
    disclosed = card["model"]["name"] != "Undisclosed" and card["provider"] != "Undisclosed"
    if not (named and disclosed):
        return "UNVERIFIED"
    c = card["controls"]
    gold = (c["logging"] is True and "payment" in c["human_approval_for"] and c.get("pii_minimised") is True
            and card["data"]["residency"] in ("local", "in-country"))
    return "GOLD" if gold else "VERIFIED"


def is_rookie(card, today):
    """A card issued within the last 30 days carries a rookie (RC) mark (spec section 4)."""
    try:
        age = (dt.date.fromisoformat(today) - dt.date.fromisoformat(card["issued"])).days
    except (KeyError, TypeError, ValueError):
        return False
    return 0 <= age <= ROOKIE_DAYS


def check(card, trusted_keys=None, today=None):
    """Check one card. Returns a dict:
      status            GOLD | VERIFIED | UNVERIFIED | VOID
      tier              the tier when not Void, else None
      rookie            True when issued in the last 30 days
      signature_status  VALID | INVALID
      trusted           True/False against trusted_keys, or None when no trust list was given
      void_reason       why the card is Void, else None
      fingerprint       short fingerprint of the signing key
    trusted_keys: None (v0.2 behaviour: any key) or a list of public JWKs; an empty list trusts nothing."""
    today = today or dt.date.today().isoformat()
    out = {"status": "VOID", "tier": None, "rookie": False, "signature_status": "INVALID", "trusted": None,
           "void_reason": None, "fingerprint": None}
    try:
        validate(card)
    except (CardError, ValueError) as exc:
        out["void_reason"] = f"card is malformed ({exc})"
        return out
    out["fingerprint"] = key_fingerprint(card["public_key"])
    out["rookie"] = is_rookie(card, today)
    sig_ok = verify_signature(card)
    out["signature_status"] = "VALID" if sig_ok else "INVALID"
    if trusted_keys is not None:
        out["trusted"] = out["fingerprint"] in {key_fingerprint(k) for k in trusted_keys}
    if not sig_ok:
        out["void_reason"] = "signature does not verify (tampered or corrupt)"
    elif out["trusted"] is False:
        out["void_reason"] = "signed by a key that is not on the trust list"
    elif card["expires"] < today:
        out["void_reason"] = f"card expired on {card['expires']}"
    else:
        out["tier"] = out["status"] = tier(card)
    return out


def load_jwk(path):
    """Read a public JWK file (extra members such as a comment are ignored)."""
    with open(path, encoding="utf-8") as f:
        jwk = json.load(f)
    public_point(jwk)
    return public_jwk(jwk)
