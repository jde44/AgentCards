#!/usr/bin/env node
// Usage: node tools/sign.mjs <card.json> <private-key.json> [out.json]
// Signs a card. Any existing public_key and signature are replaced.
import { readFileSync, writeFileSync } from "node:fs";
import { signCard } from "./lib.mjs";

const [cardPath, keyPath, outPath] = process.argv.slice(2);
if (!cardPath || !keyPath) { console.error("Usage: node tools/sign.mjs <card.json> <private-key.json> [out.json]"); process.exit(1); }
const card = JSON.parse(readFileSync(cardPath, "utf8"));
const key = JSON.parse(readFileSync(keyPath, "utf8"));
const signed = await signCard(card, key);
writeFileSync(outPath || cardPath, JSON.stringify(signed, null, 2) + "\n");
console.log(`Signed ${signed.name} -> ${outPath || cardPath}`);
