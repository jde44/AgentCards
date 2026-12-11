# Agent Card specification, v0.2 (draft)

An Agent Card is a short, signed JSON document that an AI agent's owner publishes next to the agent. It answers the questions anyone should ask before letting an agent near their email, documents or money: who is accountable, what actually runs it, what it can touch, which safeguards it follows, and what it is good at.

Status: draft for public comment. Breaking changes are possible before v1.0.

## 1. Fields

| Field | Required | Meaning |
| --- | --- | --- |
| `spec` | yes | Always `agent-card/0.2` for this version. |
| `id` | yes | Stable identifier, lowercase letters, digits and hyphens. |
| `name` | yes | Display name of the agent. |
| `organisation` | yes | Organisation that operates the agent. |
| `owner` | yes | Person or team accountable for it. An empty string means nobody is named, and checkers should treat that as a failure. |
| `role` | no | What the agent does, in a few words. |
| `model.name` | yes | The model that runs the agent, or `Undisclosed`. |
| `model.version` | no | Exact version, snapshot or release date. |
| `provider` | yes | Who serves the model: a vendor, a router or `Self-hosted`. |
| `harness` | yes | The framework or runtime that drives the model (agent SDK, LangGraph, a custom loop). Tools, memory and guardrails usually live here. |
| `quantization` | yes | Precision the model runs at: `None (full precision)`, `FP8`, `Q4_K_M (4-bit GGUF)`, or `Unknown`. Lower precision can change quality and behaviour, so it is declared. |
| `best_uses` | yes | Short list of tasks the agent is good at. May be empty. |
| `best_uses_url` | no | `https` link to a fuller description. |
| `scopes` | yes | What the agent can read or change, as `area.action` strings, for example `email.read`, `payments.request`, `payments.execute`. |
| `controls.logging` | yes | Whether actions are recorded for review. |
| `controls.human_approval_for` | yes | Actions that need a person to approve, for example `send`, `payment`. |
| `controls.pii_minimised` | no | Whether personal data is kept to the minimum needed. |
| `data.residency` | yes | Where data is processed: `local`, `in-country` or `cloud`. |
| `audit.log` | yes | Where actions and checks are recorded. |
| `issued`, `expires` | yes | Dates in `YYYY-MM-DD`. A card past `expires` must not be trusted. |
| `public_key` | yes | The signer's ECDSA P-256 public key, as a JWK (`kty`, `crv`, `x`, `y`). |
| `signature` | yes | Signature over every other field (section 2). |

The machine-readable version is [`schema/agent-card.schema.json`](../schema/agent-card.schema.json).

## 2. Signing

1. Take the card without `public_key` and `signature`.
2. Serialise it as canonical JSON: object keys sorted by code point at every level, no insignificant whitespace, standard JSON string escaping.
3. Sign the UTF-8 bytes with ECDSA on P-256 using SHA-256.
4. Store the signature as base64 of the raw 64-byte (IEEE P1363) form, and the public key as a JWK.

Changing any field after signing breaks the signature. `tools/sign.mjs` and `tools/verify.mjs` implement this, and the browser demo uses the same rules.

v0.2 proves a card has not changed since it was signed. It does not yet prove who the signer is. Binding keys to organisations (for example through a key published on the organisation's own domain at `/.well-known/agent-cards.json`) is planned for v0.3.

## 3. Checking a card before a trade

Before an agent works with another, it checks the other agent's card against its own house rules. The reference checks are:

| Check | Fails when |
| --- | --- |
| Genuine card | The signature does not verify. |
| In date | Today is after `expires`. |
| Named owner | `owner` is empty and the house rules require one. |
| Model and provider declared | `model.name` or `provider` is `Undisclosed` and the house rules require disclosure (otherwise a warning). |
| Has the access the job needs | A scope the job needs is not on the card. |
| Nothing the rules forbid | The card holds a scope the house rules forbid. |
| Logging on | `controls.logging` is false and the house rules require logging. |
| Data stays where allowed | `data.residency` is outside the allowed list. |
| A person approves money | The job moves money and `payment` is not in `human_approval_for`. |
| Right player for the job | The job is not reflected in `best_uses` (a warning, not a failure). |

Outcome: any failure blocks the trade; warnings only send it to a person for a second look.

## 4. Tiers (display only)

| Tier | Meaning |
| --- | --- |
| Gold | Genuine, in date, owner named, model disclosed, logging on, approval before payments, data minimised, processed locally or in-country. |
| Verified | Genuine, in date, owner named, model disclosed. |
| Unverified | Genuine and in date, but no owner or an undisclosed model. |
| Void | Signature broken or card expired. |

A card issued within the last 30 days also shows a rookie (RC) mark.

## 5. Publishing

Publish the card where people and agents can find it, for example at `https://<your-site>/.well-known/agent-card.json` or alongside the agent's documentation. Keep the private key secret and rotate it if it leaks.

## 6. Open questions for v0.3

- Binding signing keys to an organisation's domain.
- A standard vocabulary for `scopes`.
- Revocation before `expires`.
- Linking a card to evidence, such as test results from an audit kit.
