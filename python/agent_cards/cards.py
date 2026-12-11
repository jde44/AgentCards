"""Build UNSIGNED Agent Cards from a simple roster (CSV or JSON), with a findings report.

The roster is read-only. Each row describes one agent; list-valued columns are separated by semicolons.

  Column               Card field                       Default
  id                   id (lowercased)                  required
  name                 name                             required
  organisation         organisation                     --organisation option
  owner                owner (role or team title)       "" (fails the Named owner check)
  role                 role (cut to 64 characters)      ""
  model, model_version model.name, model.version        "Undisclosed"
  provider             provider                         "Undisclosed"
  harness              harness                          "Unknown"
  quantization         quantization                     "Unknown"
  best_uses            best_uses (; separated)          []
  best_uses_url        best_uses_url (https only)       ""
  scopes               scopes (; separated)             []
  logging              controls.logging                 true
  human_approval_for   controls.human_approval_for      --approvals option
  pii_minimised        controls.pii_minimised           false
  residency            data.residency                   "cloud"
  audit_log            audit.log                        "Not recorded"
  issued               issued (YYYY-MM-DD)              today
  expires              expires                          issued + --valid-days
  status               rows whose status is set and not "active" are skipped

Findings are things a reviewer should look at before the cards are signed; they never change the register.
Signing is a separate step done by whoever holds the key (tools/sign.mjs or `agent-cards sign`)."""
import csv
import datetime as dt
import json
import re
from pathlib import Path

from .core import RESIDENCY, SPEC, _SCOPE, _URL, CardError, validate

DEFAULT_APPROVALS = ["send", "payment", "delete"]
DEFAULT_VALID_DAYS = 90
_TRUE = {"true", "yes", "y", "1", "on"}


def _list(v):
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v or "").split(";") if x.strip()]


def _bool(v, default):
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in _TRUE


def read_roster(path):
    """-> list of row dicts from a .csv or .json roster."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(rows, dict):
            rows = rows.get("agents", [])
        return [dict(r) for r in rows]
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def build_card(row, today, organisation="", approvals=None, valid_days=DEFAULT_VALID_DAYS):
    """-> (unsigned card, findings list). Raises CardError when a row cannot become a card at all."""
    findings = []
    g = lambda k, d="": (row.get(k) if row.get(k) not in (None, "") else d)  # noqa: E731
    cid = str(g("id")).strip().lower()
    name = str(g("name")).strip()
    if not cid or not name:
        raise CardError("every roster row needs an id and a name")
    model = {"name": str(g("model", "Undisclosed"))}
    if g("model_version"):
        model["version"] = str(g("model_version"))
    card = {"spec": SPEC, "id": cid, "name": name, "organisation": str(g("organisation", organisation)),
            "owner": str(g("owner")).strip()}
    role = str(g("role")).strip()
    if role:
        card["role"] = role[:64]
        if len(role) > 64:
            findings.append("role cut to 64 characters")
    card.update({"model": model, "provider": str(g("provider", "Undisclosed")), "harness": str(g("harness", "Unknown")),
                 "quantization": str(g("quantization", "Unknown"))})
    best = [b[:120] for b in _list(g("best_uses"))][:12]
    card["best_uses"] = best
    url = str(g("best_uses_url")).strip()
    if url and not _URL.match(url):
        findings.append(f"best_uses_url '{url}' is not https; left out")
        url = ""
    card["best_uses_url"] = url
    scopes = []
    for s in _list(g("scopes")):
        if not _SCOPE.match(s):
            findings.append(f"'{s}' is not an area.action scope; left out")
        elif s not in scopes:
            scopes.append(s)
    card["scopes"] = scopes
    approve = _list(g("human_approval_for")) if g("human_approval_for") else list(approvals or DEFAULT_APPROVALS)
    card["controls"] = {"logging": _bool(g("logging", None), True), "human_approval_for": approve,
                        "pii_minimised": _bool(g("pii_minimised", None), False)}
    res = str(g("residency", "cloud")).strip()
    if res not in RESIDENCY:
        findings.append(f"residency '{res}' is not local, in-country or cloud; recorded as cloud")
        res = "cloud"
    card["data"] = {"residency": res}
    card["audit"] = {"log": str(g("audit_log", "Not recorded"))}
    issued = dt.date.fromisoformat(str(g("issued", today.isoformat()))[:10])
    expires = dt.date.fromisoformat(str(g("expires"))[:10]) if g("expires") else issued + dt.timedelta(days=valid_days)
    card["issued"], card["expires"] = issued.isoformat(), expires.isoformat()

    if not card["organisation"]:
        raise CardError(f"{cid}: no organisation (set the column or --organisation)")
    if not card["owner"]:
        findings.append("no accountable owner: the card fails the Named owner check and cannot rise above Unverified")
    if model["name"] == "Undisclosed" or card["provider"] == "Undisclosed":
        findings.append("model or provider undisclosed: the card cannot rise above Unverified")
    for k in ("harness", "quantization"):
        if card[k] == "Unknown":
            findings.append(f"{k} not recorded")
    if not best and not url:
        findings.append("no best_uses and no best_uses_url")
    if not card["controls"]["logging"]:
        findings.append("logging is off")
    if "payment" not in approve:
        findings.append("no human approval for payments: the card cannot be Gold")
    if expires < today:
        findings.append(f"expired on {expires.isoformat()}: a signed card will be Void")
    validate(card, signed=False)
    return card, findings


def build_all(rows, today, organisation="", approvals=None, valid_days=DEFAULT_VALID_DAYS):
    out = []
    for r in rows:
        status = str(r.get("status") or "active").strip().lower()
        if status != "active":
            continue
        out.append(build_card(r, today, organisation, approvals, valid_days))
    return out


def write_cards(results, out_dir, today, source_name="roster"):
    """Write <id>.json per card plus FINDINGS.md and findings.json into out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for card, _ in results:
        (out_dir / f"{card['id']}.json").write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = [f"# Unsigned Agent Cards: findings ({today.isoformat()})", "",
             f"Built read-only from `{source_name}`. {len(results)} agents. Cards are UNSIGNED until the key holder signs them.",
             "", "| Agent | Card | Scopes | Findings |", "|---|---|---|---|"]
    for card, f in results:
        lines.append(f"| {card['id']} {card['name']} | {card['model']['name']} · {card['provider']} · "
                     f"{card['data']['residency']} · expires {card['expires']} | {', '.join(card['scopes']) or 'none'} | "
                     f"{'<br>'.join(f) or 'none'} |")
    (out_dir / "FINDINGS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "findings.json").write_text(json.dumps({c["id"]: f for c, f in results}, indent=2, ensure_ascii=False) + "\n",
                                           encoding="utf-8")
