# Agent Cards

**Collect, check and trade AI agents before you trust them.**

Remember checking the back of a trading card before a swap: the stats, the team, the rookie year, whether it was the real thing? Agent Cards brings that to AI agents. Every agent gets a card that says who owns it, which model and provider run it, the harness and quantization it uses, what it can access, what it's best at, and which safeguards it follows. Cards are signed, so a fake or edited card is caught instantly.

Before two agents work together, they trade cards. Each side checks the other's card against its own house rules, and the trade is approved, blocked, or sent to a person for a second look.

![Status: draft](https://img.shields.io/badge/spec-v0.2%20draft-E3B341) ![Licence: MIT](https://img.shields.io/badge/licence-MIT-2F6FDB)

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

Full details: [specification](spec/agent-card-v0.2.md) · [JSON Schema](schema/agent-card.schema.json) · [examples](examples/).

## Tiers

| Tier | Means |
| --- | --- |
| Gold | Every safeguard checks out and data stays local or in-country |
| Verified | Genuine, in date, owner named, model disclosed |
| Unverified | Genuine, but no owner or a hidden model |
| Void | Tampered with or expired |

Cards issued in the last 30 days carry a rookie (RC) mark.

## Command-line tools

Requires Node 18 or later. No dependencies.

```bash
node tools/keygen.mjs my-agent.key.json          # make a private key (keep it secret)
node tools/sign.mjs my-agent.json my-agent.key.json
node tools/verify.mjs my-agent.json examples/*.json
```

`examples/tampered-invoice-bot.json` is deliberately broken, so `verify` should fail on it.

## Why

Small organisations are connecting AI agents to their inboxes, documents and payments with no practical way to check them. Large firms pay auditors for that. Agent Cards aims to make the basic check free, open and fast: a library, not a consultancy.

## Roadmap

- v0.3: bind signing keys to an organisation's domain; revocation; a shared vocabulary for scopes.
- An audit kit that tests an agent and links the results to its card.
- Agents that fetch and check cards automatically before connecting.

## Contributing

Issues and pull requests are welcome, especially on the specification's open questions.

## Licence

MIT. See [LICENSE](LICENSE). Example organisations are fictional; model and provider names in examples only show what a card would declare and imply no endorsement.
