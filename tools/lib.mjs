// Shared helpers for signing and verifying Agent Cards (spec v0.2).
// Uses only Node's built-in Web Crypto (Node 18+).
import { webcrypto as crypto } from "node:crypto";

const enc = new TextEncoder();

/** Deterministic JSON: object keys sorted, no whitespace. Matches the browser demo. */
export function canonical(value) {
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (value && typeof value === "object") {
    return "{" + Object.keys(value).sort()
      .map((k) => JSON.stringify(k) + ":" + canonical(value[k])).join(",") + "}";
  }
  return JSON.stringify(value);
}

/** The signed part of a card is everything except public_key and signature. */
export function unsignedBody(card) {
  const { public_key, signature, ...body } = card;
  return body;
}

export async function generateKeyPair() {
  const pair = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
  return {
    privateJwk: await crypto.subtle.exportKey("jwk", pair.privateKey),
    publicJwk: await crypto.subtle.exportKey("jwk", pair.publicKey),
  };
}

export async function signCard(card, privateJwk) {
  const body = unsignedBody(card);
  const key = await crypto.subtle.importKey("jwk", privateJwk, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, enc.encode(canonical(body)));
  const { kty, crv, x, y } = privateJwk;
  return { ...body, public_key: { kty, crv, x, y }, signature: Buffer.from(sig).toString("base64") };
}

export async function verifyCard(card) {
  try {
    const key = await crypto.subtle.importKey("jwk", { ...card.public_key, ext: true },
      { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
    return await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key,
      Buffer.from(card.signature, "base64"), enc.encode(canonical(unsignedBody(card))));
  } catch {
    return false;
  }
}
