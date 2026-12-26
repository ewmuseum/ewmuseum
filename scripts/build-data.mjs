#!/usr/bin/env node
/**
 * THE MUSEUM — shard build step (THE SHARDING MIGRATION).
 *
 * Concatenates data/shards/<promotion-id>/<type>.json (plus the reserved
 * data/shards/_unassigned/<type>.json pseudo-shard, characters.json only
 * today) into the EXISTING monolithic data/<type>.json files — which are,
 * from this point on, GENERATED ARTIFACTS. Every consumer (client JS
 * fetches, cross-reference.mjs, the stampers, both validators) keeps
 * reading data/<type>.json unchanged; shards are a storage-layout change
 * only, never a data-meaning one (docs/SCHEMA.md's own "Sharding" section
 * has the full doctrine — read it before editing this file).
 *
 * Deterministic by construction: every type's rows are gathered from every
 * shard (file-read order doesn't matter) and then stable-sorted — by `id`
 * for every type except `reigns` (which sorts by `title` instead, to
 * preserve each title's own chronological reign order; see
 * scripts/shard-lib.mjs's `comparatorFor` for why) — so the same shard
 * contents always produce the same byte-for-byte monolith regardless of
 * directory-listing order across machines/OSes.
 *
 * Run directly (`node scripts/build-data.mjs` / `npm run build:data`) to
 * write every data/<type>.json. Also imported by scripts/registry-validate.mjs
 * for its rebuild-diff freshness check (build in memory, compare against
 * what's on disk, hard-fail on drift — the same "chrome/stats must be
 * fresh before check" pattern this repo already enforces).
 */

import { readFileSync, writeFileSync, existsSync, readdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { SHARD_TYPES, UNASSIGNED_SHARD, comparatorFor } from "./shard-lib.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const DATA = resolve(ROOT, "data");
const SHARDS = resolve(DATA, "shards");
const HEADERS = resolve(SHARDS, "_headers");

function readJSON(p) {
  return JSON.parse(readFileSync(p, "utf8"));
}

// ---------------------------------------------------------------------------
// THE PRIVACY SET-ASIDE (coordinator hook c747, 2026-11-17; GAVELS 2026-11-17,
// the Janitor: cycles are an absurd length, "preserve privacy but not at this
// absurd cost"). A privacy red that named only GENERATED pages used to cost the
// whole cycle: the canonical gate regenerates those pages itself (build:data ->
// refresh:links -> chrome -> stats) before it runs privacy, so a redaction
// written into one is undone inside the gate, the redactors change nothing, the
// fingerprint repeats, and scripts/ops/red-handler.sh waits or gives up (866
// and 867 gave up after about 12 h; 868 waited 3193 s; 869 waited 481+1084 s).
// So such a red now sets aside only what it names, at the one place every
// generated page's content comes from: scripts/ops/set-aside.py records a line
// per page and this build honours it.
//   hold: the row leaves the build, so cross-reference.mjs emits no page, no
//         index/a-z row, no roster row and no auto-link for it.
//   mask: the row stays served, with the flagged field values replaced by the
//         ALREADY-MASKED text set-aside.py wrote (D693, "when in doubt, mask")
//         -- which is why this file reads no privacy ledger and why the
//         set-aside file itself carries no term.
// Serving LESS is the only direction this can move: a missing, unreadable or
// unparseable line is ignored, and no line can add a row or unmask one.
// The file lives in the workshop, never in the repo. registry-validate.mjs
// imports buildAll() from here, so its freshness check reads the same build.
// ---------------------------------------------------------------------------
const WORKSHOP = process.env.WORKSHOP_ROOT || resolve(ROOT, "..", "archive");
const SET_ASIDE_FILE = process.env.PRIVACY_SET_ASIDE || resolve(WORKSHOP, "desk", "privacy-set-aside.jsonl");

function readSetAside() {
  const byType = new Map();
  if (!existsSync(SET_ASIDE_FILE)) return byType;
  let text;
  try {
    text = readFileSync(SET_ASIDE_FILE, "utf8");
  } catch {
    return byType;
  }
  for (const ln of text.split("\n")) {
    const s = ln.trim();
    if (!s || s.startsWith("#")) continue;
    let r;
    try {
      r = JSON.parse(s);
    } catch {
      continue;
    }
    if (!r || r.released || !r.type || !r.id) continue;
    if (r.mode !== "hold" && r.mode !== "mask") continue;
    if (!byType.has(r.type)) byType.set(r.type, { hold: new Set(), mask: new Map() });
    const e = byType.get(r.type);
    if (r.mode === "hold") e.hold.add(r.id);
    else e.mask.set(r.id, [...(e.mask.get(r.id) || []), ...(Array.isArray(r.mask) ? r.mask : [])]);
  }
  return byType;
}

/** Sets one field path (`a.b[2].c`, as scripts/ops/set-aside.py writes them) on a row. */
function setFieldPath(obj, path, value) {
  const toks = [...String(path).matchAll(/\.?([A-Za-z0-9_-]+)|\[(\d+)\]/g)];
  let cur = obj;
  for (let i = 0; i < toks.length; i++) {
    const [, name, idx] = toks[i];
    const last = i === toks.length - 1;
    if (name !== undefined) {
      if (cur === null || typeof cur !== "object" || Array.isArray(cur) || !(name in cur)) return false;
      if (last) {
        cur[name] = value;
        return true;
      }
      cur = cur[name];
    } else {
      const j = Number(idx);
      if (!Array.isArray(cur) || j >= cur.length) return false;
      if (last) {
        cur[j] = value;
        return true;
      }
      cur = cur[j];
    }
  }
  return false;
}

const SET_ASIDE = readSetAside();

/** Drops held rows and masks masked fields for one type. Never adds a row. */
export function applySetAside(type, rows) {
  const e = SET_ASIDE.get(type);
  if (!e) return rows;
  const out = [];
  for (const row of rows) {
    const id = row && row.id;
    if (id && e.hold.has(id)) continue;
    if (id && e.mask.has(id)) for (const m of e.mask.get(id)) setFieldPath(row, m.path, m.value);
    out.push(row);
  }
  return out;
}

/** Every promotion id shards may exist under, plus the reserved pseudo-shard. */
export function listShardDirs() {
  const promotions = readJSON(resolve(DATA, "promotions.json")).promotions;
  return [...promotions.map((p) => p.id), UNASSIGNED_SHARD];
}

/** Rows for one type, gathered from every shard directory that carries it. */
export function readShardRows(type) {
  const dirs = listShardDirs();
  const rows = [];
  for (const dir of dirs) {
    const p = resolve(SHARDS, dir, `${type}.json`);
    if (!existsSync(p)) continue;
    const arr = readJSON(p);
    if (!Array.isArray(arr)) {
      throw new Error(`build-data: data/shards/${dir}/${type}.json is not a bare array`);
    }
    rows.push(...arr);
  }
  const kept = applySetAside(type, rows);   // the privacy set-aside: held rows leave the build, masked fields are masked
  kept.sort(comparatorFor(type));
  return kept;
}

/** Builds one type's full monolith object + its exact serialized text. */
export function buildMonolith(type) {
  const header = readJSON(resolve(HEADERS, `${type}.json`));
  const rows = readShardRows(type);
  const obj = { ...header, [type]: rows };
  const text = JSON.stringify(obj, null, 2) + "\n";
  return { obj, text };
}

/** Builds every shardable type. Returns a Map<type, {obj, text}>. */
export function buildAll() {
  const out = new Map();
  for (const type of SHARD_TYPES) out.set(type, buildMonolith(type));
  return out;
}

function main() {
  const built = buildAll();
  for (const [type, { text }] of built) {
    writeFileSync(resolve(DATA, `${type}.json`), text);
  }
  console.log(`build:data — wrote ${built.size} monoliths from data/shards/: ${[...built.keys()].join(", ")}`);
}

const isMain = process.argv[1] && resolve(process.argv[1]) === resolve(fileURLToPath(import.meta.url));
if (isMain) main();
