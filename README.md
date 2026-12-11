# Agent Cards

**Collect, check and trade AI agents before you trust them.**

Remember checking the back of a trading card before a swap: the stats, the team, the rookie year, whether it was the real thing? Agent Cards brings that to AI agents. Every agent gets a card that says who owns it, which model and provider run it, the harness and quantization it uses, what it can access, what it's best at, and which safeguards it follows. Cards are signed, so a fake or edited card is caught instantly.

Before two agents work together, they trade cards. Each side checks the other's card against its own house rules, and the trade is approved, blocked, or sent to a person for a second look.

![Status: draft](https://img.shields.io/badge/spec-v0.2%20draft-E3B341) ![Tools: v0.3](https://img.shields.io/badge/tools-v0.3-2F6FDB) ![Licence: MIT](https://img.shields.io/badge/licence-MIT-2F6FDB)

## What's on a card

| Field | What it says |
| --- | --- |
| `owner` | Who is accountable for the agent |
| `model`, `provider` | Which model runs it, and who serves it |
| `harness` | The framework or runtime driving the model |
| `quantization` | The precision it runs at, e.g. 4-bit |
| `best_uses`, `best_uses_url` | What it's good at, as a list and/or link |
| `scopes` | What it can read or change |
| `controls` | Logging, human approval, data minimisation |
| `data.residency` | Local, in-country or cloud |
| `issued`, `expires`, `signature` | Validity dates and an ECDSA P-256 signature |

Full details: [specification](spec/agent-card-v0.2.md) · [JSON Schema](schema/agent-card.schema.json) · [examples](examples/) · [sample binder](examples/sample-binder/) · [changelog](CHANGELOG.md).

## Tiers

| Tier | Means |
| --- | --- |
| Gold | Every safeguard checks out and data stays local or in-country |
| Verified | Genuine, in date, owner named, model disclosed |
| Unverified | Genuine, but no owner or a hidden model |
| Void | Tampered with or expired |

Cards issued in the last 30 days carry a rookie (RC) mark.

## Command-line tools (Node)

Requires Node 18 or later. No dependencies.

```bash
node tools/keygen.mjs my-agent.key.json          # make a private key (keep it secret)
node tools/sign.mjs my-agent.json my-agent.key.json
node tools/verify.mjs my-agent.json examples/*.json
```

`examples/tampered-invoice-bot.json` is deliberately broken, so `verify` should fail on it.

## Python

`python/agent_cards/` is a second reference implementation using only the standard library (Python 3.8+). It agrees
byte for byte with the Node tools: either can sign a card the other verifies.

```bash
cd python && pip install -e .        # optional: installs the `agent-cards` command
# or run without installing:  PYTHONPATH=python python3 -m agent_cards <command>

agent-cards check examples/*.json                         # tier, RC mark and why a card is Void
agent-cards check card.json --trust our-public-key.json   # only accept cards signed by keys you trust
agent-cards verify examples/*.json                        # PASS/FAIL, like tools/verify.mjs
agent-cards keygen my-agent.key.json                      # private key, written with owner-only permissions
agent-cards sign my-agent.json my-agent.key.json
agent-cards pubkey my-agent.key.json my-agent.pub.json
```

```python
import json
from agent_cards import check, load_jwk

card = json.load(open("examples/invoice-bot.json"))
print(check(card))                                    # {'status': 'GOLD', 'rookie': ..., 'void_reason': None, ...}
print(check(card, trusted_keys=[load_jwk("our-public-key.json")]))   # Void unless signed by a trusted key
```

`check` fails closed: a malformed card, a broken signature, an expired card or (when you pass `trusted_keys`) an
unknown signing key all come back as `VOID` with a reason. The Python signer is for reference and tests; for keys that
protect real agents, sign with `tools/sign.mjs` or a key held in an OS key store, and never commit a private key.

### Build cards from a roster

Keep a simple roster of your agents (CSV or JSON, one row per agent; see the column list in
[`python/agent_cards/cards.py`](python/agent_cards/cards.py)) and turn it into unsigned cards plus a findings report:

```bash
agent-cards build-cards roster.csv cards/unsigned --organisation "Your Org" --write
```

Findings flag what a reviewer should fix before signing: no named owner, an undisclosed model, an unrecorded harness
or quantization, no human approval for payments, expired dates, scopes that are not `area.action`.

### Binder

Render any set of cards as a trading-card binder page: front of each card with its tier, RC mark and stats, and a
flip side with access, safeguards and the scouting report.

```bash
agent-cards binder cards/ --out binder.html --svg binder.svg --trust our-public-key.json --title "Our Agent Binder"
```

The HTML is a single self-contained file (no scripts, no external requests) and prints cleanly to PDF from any
browser. Every card is checked before it is drawn, so tampered, expired or untrusted cards show as Void.

## Sample binder

[`examples/sample-binder/`](examples/sample-binder/) shows seven fictional agents for a fictional organisation:

| Agent | Shows |
| --- | --- |
| Ledger Lark | Gold: local, logged, a person approves payments, data minimised |
| Inbox Owl | Verified: cloud, no payment approval |
| Calendar Cricket | Gold with a rookie (RC) mark |
| Rumour Raven | Unverified: nobody named as owner |
| Mystery Moth | Unverified: model and provider undisclosed (best uses given as a link) |
| Payment Pelican | Void: edited after signing to grant itself `payments.execute` |
| Archive Tortoise | Void: expired |

Open [`binder.html`](examples/sample-binder/binder.html) or [`binder.svg`](examples/sample-binder/binder.svg), or
rebuild everything with `python3 examples/sample-binder/build.py`. The cards are signed with a throwaway key made in
memory on each run; only its public half is saved, as `demo-public-key.jwk.json`, and it is labelled
**demo only, do not trust**.

## Tests

```bash
python3 -m unittest discover -s python/tests -t .
```

The cross-implementation tests run the Node tools when Node 18+ is installed and skip cleanly otherwise.

## Why

Small organisations are connecting AI agents to their inboxes, documents and payments with no practical way to check them. Large firms pay auditors for that. Agent Cards aims to make the basic check free, open and fast: a library, not a consultancy.

## Roadmap

- Next: bind signing keys to an organisation's domain; revocation; a shared vocabulary for scopes.
- An audit kit that tests an agent and links the results to its card.
- Agents that fetch and check cards automatically before connecting.

## Contributing

Issues and pull requests are welcome, especially on the specification's open questions.

## Licence

MIT. See [LICENSE](LICENSE). Example organisations and the sample binder's agents are fictional; model and provider names in examples only show what a card would declare and imply no endorsement.
