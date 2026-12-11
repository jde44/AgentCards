"""Key generation and signing for Agent Cards, in pure Python.

Reference and test use only. This code is not constant-time and has not been audited; for keys that protect real
agents, sign with tools/sign.mjs (Node Web Crypto) or a hardware/OS key store, and never commit a private key.
Nonces are deterministic (RFC 6979, HMAC-SHA256), so signing never depends on a weak random source."""
import base64
import copy
import hashlib
import hmac
import json
import os
import secrets

from .core import G, N, CardError, b64url_decode, b64url_int, point_mul, public_jwk, public_point, unsigned_body, signing_input


def generate_keypair():
    """-> (private JWK with d, public JWK). Keep the private JWK out of version control."""
    d = secrets.randbelow(N - 1) + 1
    x, y = point_mul(d, G)
    pub = {"kty": "EC", "crv": "P-256", "x": b64url_int(x), "y": b64url_int(y)}
    return {**pub, "d": b64url_int(d)}, pub


def _private_scalar(jwk):
    if not isinstance(jwk, dict) or "d" not in jwk:
        raise CardError("a private JWK with 'd' is needed to sign")
    d = int.from_bytes(b64url_decode(jwk["d"]), "big")
    if not 1 <= d < N:
        raise CardError("private key out of range")
    if point_mul(d, G) != public_point(public_jwk(jwk)):
        raise CardError("private key does not match its x/y")
    return d


def _rfc6979_k(d, h1):
    x, h = d.to_bytes(32, "big"), (int.from_bytes(h1, "big") % N).to_bytes(32, "big")
    v, k = b"\x01" * 32, b"\x00" * 32
    k = hmac.new(k, v + b"\x00" + x + h, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    k = hmac.new(k, v + b"\x01" + x + h, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    while True:
        v = hmac.new(k, v, hashlib.sha256).digest()
        cand = int.from_bytes(v, "big")
        if 1 <= cand < N:
            return cand
        k = hmac.new(k, v + b"\x00", hashlib.sha256).digest()
        v = hmac.new(k, v, hashlib.sha256).digest()


def sign_card(card, private_jwk):
    """Return a signed copy of `card` (any existing public_key/signature replaced), like tools/sign.mjs."""
    d = _private_scalar(private_jwk)
    body = unsigned_body(copy.deepcopy(card))
    h1 = hashlib.sha256(signing_input(body)).digest()
    e = int.from_bytes(h1, "big")
    k = _rfc6979_k(d, h1)
    r = point_mul(k, G)[0] % N
    s = pow(k, -1, N) * (e + r * d) % N
    if not r or not s:
        raise CardError("signing failed; try again")
    sig = base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode()
    return {**body, "public_key": public_jwk(private_jwk), "signature": sig}


def write_private_key(path, private_jwk):
    """Write a private JWK with owner-only permissions, refusing to overwrite."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(private_jwk, indent=2) + "\n")
