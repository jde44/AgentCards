# Changelog

## v0.3.0 (unreleased)

The card format is unchanged: cards are still `agent-card/0.2`, and every v0.2 card and tool keeps working.

### Added
- **Python reference implementation** in `python/agent_cards/` (standard library only, Python 3.8+):
  canonical JSON identical to `tools/lib.mjs`, ECDSA P-256 signature verification, schema validation,
  tiers (Gold / Verified / Unverified / Void), the rookie (RC) mark, and an optional trust list so a verifier can
  treat cards signed by unknown keys as Void. Signing uses deterministic RFC 6979 nonces and is meant for reference
  and testing.
- **`agent-cards` command line**: `keygen`, `pubkey`, `sign`, `verify`, `check`, `build-cards`, `binder`.
- **Card builder** (`build-cards`): turns a CSV or JSON roster into unsigned cards plus a findings report
  (missing owner, undisclosed model, unrecorded harness or quantization, no payment approval, expired, bad scopes).
- **Binder**: renders a set of cards as a trading-card binder page, as self-contained HTML (no scripts, no external
  requests, prints to PDF) or SVG. Every card is checked before it is drawn; tampered, expired and untrusted cards show
  as Void, and unsigned drafts as previews.
- **Sample binder** in `examples/sample-binder/`: seven fictional agents covering every tier, a rookie, a tampered card
  and an expired card, signed with a throwaway demo key whose private half is never saved.
- **Tests** in `python/tests/` (unittest), including cross-implementation tests: Python verifies Node-signed cards,
  Node verifies Python-signed cards, and both produce the same canonical JSON. Node tests skip cleanly without Node 18+.
- `.gitignore` that keeps private keys and build output out of the repository.

### Unchanged
- `spec/agent-card-v0.2.md`, `schema/agent-card.schema.json` and the Node tools in `tools/`.
