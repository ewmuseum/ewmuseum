/**
 * frontier-served-check.mjs -- the served-text gate of add-frontier-rows.py (lane FRONTFSI1, 2026-12-04).
 *
 * WHY IT IS NODE AND NOT PYTHON: registry-validate.mjs tests the two SERVED frontier fields
 * (rows[].first_seen_in and rows[].community_presence[].hub) with PROCESS_TEXT_RE, a
 * NameAwareRegExp built in scripts/text-markers.mjs -- a JS class with four name skips
 * (NAME_WORD_RE, HYPHEN-SURNAME c624, RING-NAME LANE c739, ALLCAPS-NAME) that no Python port
 * reproduces and that would drift the moment a hook tightens the module. So this gate imports
 * THE MUSEUM'S OWN MODULE and asks it, once per run, over every candidate value.
 *
 * Usage:  node <abs path to this file> <payload.json> <museum root>
 *   payload.json : [ {"src": "<basename>", "idx": <row index in its source file>,
 *                     "field": "first_seen_in" | "community_presence[N].hub", "value": "..."} , ... ]
 *   stdout       : one JSON object, nothing else --
 *                  { "ok": true, "n": <values tested>, "hits": [ {"i": <payload index>,
 *                    "word": "<the matched marker>"} ], "caps": [ {"i": .., "len": .., "cap": ..} ] }
 *   On any internal failure: { "ok": false, "error": "<reason>" } and exit 1.
 *
 * PRINTS NO VALUE. Only the matched MARKER word (a workshop word, never content), the value's
 * LENGTH and the payload index leave this script, so a caller can name a hit without naming a
 * row's name, url or host (PRINT-GUARD revision C).
 *
 * `caps` is advisory only: registry-validate.mjs reports both frontier length caps through
 * soft(), which goes to `warnings`, not through warn()/errors -- so a long field is not a hard
 * error and never trips the law ratchet. The caller reports the measurement and does not refuse
 * on it.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

function out(o, rc) {
  process.stdout.write(JSON.stringify(o) + "\n");
  process.exit(rc);
}

try {
  const payloadPath = process.argv[2];
  const museum = process.argv[3];
  if (!payloadPath || !museum) out({ ok: false, error: "usage: node frontier-served-check.mjs <payload.json> <museum root>" }, 1);
  const mod = await import(resolve(museum, "scripts/text-markers.mjs"));
  const { PROCESS_TEXT_RE, FIELD_CAPS } = mod;
  if (!PROCESS_TEXT_RE || !FIELD_CAPS) out({ ok: false, error: "text-markers.mjs did not export PROCESS_TEXT_RE/FIELD_CAPS" }, 1);
  // registry-validate.mjs's own two numbers for these fields, read from the shared module:
  //   community_presence[].hub : FIELD_CAPS["frontier.community_presence[].hub"]
  //   first_seen_in            : that cap * 4 ("no dedicated cap proposed", validate line ~3806)
  const hubCap = FIELD_CAPS["frontier.community_presence[].hub"];
  const capFor = (field) => (field === "first_seen_in" ? hubCap * 4 : hubCap);
  const items = JSON.parse(readFileSync(payloadPath, "utf8"));
  if (!Array.isArray(items)) out({ ok: false, error: "payload is not an array" }, 1);
  const hits = [];
  const caps = [];
  for (const [i, it] of items.entries()) {
    const v = it && it.value;
    if (typeof v !== "string" || !v) continue;
    // .exec() routes through NameAwareRegExp.exec -- the name skips apply exactly as they do
    // inside registry-validate.mjs, so a capitalised surname ("Shawn Lane") is not a hit.
    const m = PROCESS_TEXT_RE.exec(v);
    if (m !== null) hits.push({ i, word: m[0] });
    const cap = capFor(it.field);
    if (cap && v.length > cap) caps.push({ i, len: v.length, cap });
  }
  out({ ok: true, n: items.length, hits, caps }, 0);
} catch (e) {
  out({ ok: false, error: String(e && e.message ? e.message : e) }, 1);
}
