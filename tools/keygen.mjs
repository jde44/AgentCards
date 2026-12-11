#!/usr/bin/env node
// Usage: node tools/keygen.mjs my-agent.key.json
// Writes a new ECDSA P-256 private key (JWK). Keep it secret; never commit it.
import { writeFileSync, existsSync } from "node:fs";
import { generateKeyPair } from "./lib.mjs";

const out = process.argv[2];
if (!out) { console.error("Usage: node tools/keygen.mjs <private-key-file.json>"); process.exit(1); }
if (existsSync(out)) { console.error(`${out} already exists; refusing to overwrite.`); process.exit(1); }
const { privateJwk } = await generateKeyPair();
writeFileSync(out, JSON.stringify(privateJwk, null, 2) + "\n", { mode: 0o600 });
console.log(`Private key written to ${out}. Keep it out of version control.`);
