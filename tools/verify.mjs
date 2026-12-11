#!/usr/bin/env node
// Usage: node tools/verify.mjs <card.json> [more.json ...]
// Checks each card's signature and expiry. Exits 1 if any card fails.
import { readFileSync } from "node:fs";
import { verifyCard } from "./lib.mjs";

const files = process.argv.slice(2);
if (!files.length) { console.error("Usage: node tools/verify.mjs <card.json> [...]"); process.exit(1); }
const today = new Date().toISOString().slice(0, 10);
let failed = 0;
for (const f of files) {
  const card = JSON.parse(readFileSync(f, "utf8"));
  const sigOk = await verifyCard(card);
  const inDate = card.expires >= today;
  const status = sigOk && inDate ? "PASS" : "FAIL";
  if (status === "FAIL") failed++;
  console.log(`${status}  ${f}  signature:${sigOk ? "ok" : "BROKEN"}  expires:${card.expires}${inDate ? "" : " (EXPIRED)"}`);
}
process.exit(failed ? 1 : 0);
