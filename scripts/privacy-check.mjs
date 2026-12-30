#!/usr/bin/env node
// privacy-check.mjs — structural enforcement of the privacy rule (CURATION
// rule 3 / v74). Three checks, all hard fails:
//
//   1. LEDGER SCAN — every `deny` term in the workshop's redaction ledger
//      (the workshop's redaction-ledger.tsv) is grepped, word-bounded and
//      case-insensitive, across every tracked/untracked-unignored file in
//      the museum tree. A hit anywhere — served doc, museum-voice prose,
//      registry JSON, frontier note — is a red gate. The ledger lives in
//      the workshop and is never committed or served; if it cannot be
//      found this check FAILS CLOSED rather than silently passing.
//      Rows come from TWO sources: the main ledger, plus the pending
//      fragment for the CURRENT branch only (ledger-pending/<branch>.tsv),
//      which is how a lane files rows without reddening every other lane.
//      Failures name the source. Other branches' fragments are never read.
//
//   2. USENET HEADER SCAN — served documents that look like Usenet posts
//      (carry a Newsgroups: or Message-ID: header) must not carry an
//      unredacted email address or a bang-path login tail on their
//      Path:/From:/Reply-To:/Sender:/X-*: header lines. The redaction
//      marker on the line satisfies the check. (The Path-header-login class.)
//
//   3. DISCLOSURE CONSISTENCY — any served page carrying the house
//      redaction marker must disclose its redactions in its provenance
//      line, and the disclosed count must match the marker count.
//      (The nsw rules.html/faqs.html sibling-miss class.)
//
// Born 2026-08-31 after three same-day catches proved vigilance alone
// doesn't hold: a sibling doc missed by a redaction pass, a wing's own
// epitaph naming living people in museum voice, and a frontier note doing
// the same. See the workshop's GAVELS.md and the workshop's privacy/README.md.
//
// Invariant 13 honored: the scan is rooted in git's own file list, which
// never includes .git/, and .claude/ is excluded explicitly.
//
// ---------- PARALLEL, ONE READ PER FILE (hook c342-privacy-parallel, lane PRIVSPEED, 2026-10-14) ----------------------
// WHY. The gate's privacy step was 21 minutes of a ~50-minute cycle (gate-step privacy 1,251-1,298 s, gates 476-478) and
// every landing waits on it. The cost was never IO (43 s of a measured 1,483 s run) and never the ledger (0.1 s): it was
// four single-threaded walks of the same 2.5 GB tree -- the global Aho-Corasick pass (533 s), the scoped pass (580 s),
// the wrapped-term pass (349 s) and the served-doc pass (19 s) -- on a 12-core box, each reading and case-folding the
// whole tree again (2.5 GB read four times, 5.0 GB case-folded).
// WHAT CHANGED, AND ONLY THIS:
//   (1) each file is read ONCE and lowercased ONCE, and all four passes run over that one copy (scanFile below);
//   (2) scanFile runs in worker threads (PRIVACY_WORKERS, default below), and the main thread does all the reporting;
//   (3) allowedHit's one pure sub-expression (which ledger rows match THIS line's text) is memoised per line text.
// EVERY RULE, REGEX, CARVE-OUT, CAP, COUNTER AND MESSAGE IS THE CODE THAT WAS HERE BEFORE: the four pass bodies were
// moved into scanFile() unchanged except that their console lines are buffered, and the main thread replays them in the
// ORIGINAL ORDER -- the global pass's hits in file order, the scoped pass's reports row-major (files in file-list order
// within a row), the wrapped pass's in file order, then the served-doc pass's, then the forename warning, the
// in-character list and the verdict. stdout, stderr, the counters and the exit code are byte-identical (proved against
// the previous revision over the whole live tree as is, with a deny-class fixture page in every class, and with scoped
// allows over those pages).
// FAIL CLOSED: a worker that errors, exits or leaves any file unscanned never shortens a scan -- the whole tree is
// re-scanned in this process, and if that cannot run either the process exits non-zero with no verdict.
// PRIVACY_WORKERS=0 or 1 scans serially in this process, through the same scanFile().

// ---------- THE STATUS VOCABULARY, AND CONTACT CLASSES (hook c346-privacy-status, lane PRIVGAP, 2026-10-14) ------------
// WHY. loadRows() enforced a row only when its status column was the exact string "deny". 164 ledger rows whose status
// MEANS deny ("deny (standing, applied not refiled)", "applied, not filed", "already-denied" -- 69 of them contact or
// login classes) therefore enforced nothing, in silence, and 23 rows carry a status word nobody has ruled on. And the
// in-character carve-out dropped a contact detail's hit on a card/roleplay/rp page to PRIVACY-INFO, although a contact
// detail has no in-fiction reading: D177 (b) had already taken takedown rows out of that carve-out.
// WHAT CHANGED, AND ONLY THIS: a status is read as a base word and classed by a closed vocabulary (deny-like -> deny,
// the filed word "allow" -> the carve-out it always granted, the ruled non-denying words -> inert, anything else -> a
// loud PRIVACY-FAIL naming the row); and a contact-class deny row gets no in-character carve-out, exactly as a takedown
// row does. Nothing else: no matcher, scope rule, allow rule, memorial exemption, cap, counter or message is touched,
// and no allow is ever widened off a status wording. See the two blocks beside loadRows for the vocabulary itself.

// ---------- THE ENTITY-DECODED VIEW, AND QUOTE MARKERS IN A WRAP (hook c386-privacy-matcher-decoded, 2026-10-17) -------
// WHY. Every pass above matches a deny term against the page's RAW BYTES, and two shapes of a withheld name are
// therefore invisible to all of them:
//   (a) A NAME BEHIND AN HTML ENTITY. Lane ENTSWEEP swept all 122,109 served pages at HEAD and found 111 open
//       (page, row) escapes on 38 pages -- 92 of them an apostrophe written &#x27;, 19 a contact detail inside
//       &lt;...&gt; labels -- every one green at the gate. The entity is what the page serves (a served verbatim
//       artifact's own words are never edited), so only the matcher can change.
//   (b) A NAME WRAPPED ACROSS A LINE BREAK PLUS A QUOTE MARKER. The wrapped pass (hook c274) allows a line break in
//       its gap but no "> ", "&gt; ", ": " or "| " after it, so a name hard-wrapped inside a QUOTED post stayed
//       unseen (lane OOCV11, 2026-10-17: about 2 in-scope misses museum-wide, one a board page that would fail).
// WHAT CHANGES, AND ONLY THIS:
//   1. FLEX_WSSEG (the c274 gap) allows up to four quote markers directly after its ONE line break, each followed by
//      up to three spaces. The no-marker case is the old gap, so every match the old gap had is unchanged.
//   2. A FIFTH PASS, over an ENTITY-DECODED VIEW of the same single read: the global, scoped and wrapped passes run
//      again over the decoded lines, and a hit is reported ONLY where the raw text had no hit of that row on that
//      line. The view is built from the entity-bearing lines and seven lines of context either side of them (a
//      wrapped match spans at most seven lines), clusters separated by a sentinel line no gap can cross, so the cost
//      is the entity-bearing part of the tree and not a second whole-tree scan.
//   &lt; and &gt; are NEVER decoded (a decoded "<" would make a tag the page does not serve, and the wrapped pass's
//   inline-tag gap would read it); a code point below 32 decodes to a space, never to a line break; one pass, so a
//   decoded "&" cannot start a second entity. NO CONTEXT IS EVER QUOTED for a decoded hit: redactContext masks the
//   as-written form only, so a decoded snippet would carry the name itself. Every rule the four passes above hold --
//   scope, allow rows, the status vocabulary (c346), the in-character carve-out and its takedown/contact exceptions
//   (D177 (b), c346), the A-Z card anchors (c280), the memorial exemption, the caps -- is the same code here.
//   PRIVACY_DECODED=0 turns the fifth pass off (a kill switch, never a widener).

import { execSync, execFileSync } from "node:child_process";
import { readFileSync, existsSync, statSync, readdirSync } from "node:fs";   // readdirSync: hook c751
import { join, dirname, basename, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { oocLineNumbers, classifyLines, LINE_PATTERNS, MASTHEAD_ROLE_SOURCE, MASTHEAD_ROLE_FLAGS } from "./ooc-structures.mjs";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { availableParallelism } from "node:os";

// SCANNING THREADS. Measured on this box (12 cores, 15 GB, a lane's scratch proof beside the gate): the whole step
// peaks at about 2 GB RSS with six workers, so the default leaves a core and most of the memory to everything else.
// The gate passes no argument; PRIVACY_WORKERS=0 or 1 scans in this process alone.
const WORKERS = (() => {
  const v = process.env.PRIVACY_WORKERS;
  if (v !== undefined && v !== "" && Number.isFinite(Number(v))) return Math.max(0, Math.trunc(Number(v)));
  let cpus = 1; try { cpus = availableParallelism(); } catch { cpus = 1; }
  return Math.max(1, Math.min(6, cpus - 1));
})();
// At most one file this size or larger is scanned at a time (data/ carries sixteen files of 5-62 MB): a memory cap,
// never a correctness rule -- which worker reads which file cannot change what any pass reports.
const BIG_FILE = 4 * 1024 * 1024;
// HOW MANY of those may be scanned at once (PRIVACY_BIG_SLOTS). The nineteen files of 4-62 MB in data/ are 527 s of the
// scan's work and about 1 GB of heap each, so one slot makes them the whole run's critical path (9 min) and three
// would cost 3 GB in big files alone. Two: measured in the lane report. Which worker reads which file cannot change
// what any pass reports, so this is a memory-and-time knob, never a rule.
const BIG_SLOTS = (() => {
  const v = Number(process.env.PRIVACY_BIG_SLOTS);
  return Number.isFinite(v) && v >= 1 ? Math.trunc(v) : 2;
})();
// A SCANNING THREAD'S HEAP BUDGET (MB). Six unbounded V8 heaps grew to 6.6 GB on the whole tree while one process
// peaked at 1.7 GB -- the same transient per-file allocations, collected later rather than sooner. A budget makes each
// worker collect inside it instead; the largest file in the tree (62 MB of JSON) needs about 500 MB on its own, so the
// default leaves generous room. A worker that still exceeds it throws, and the whole tree is re-scanned in one process
// (slow, never short): the verdict can never come from a part of the tree.
const WORKER_HEAP_MB = (() => {
  const v = Number(process.env.PRIVACY_WORKER_HEAP_MB);
  return Number.isFinite(v) && v >= 256 ? Math.trunc(v) : 1600;
})();
// (2026-11-02, gate 763: the coordinator) 900 -> 1600. data/characters.json reached 88 MB and appearances-index 83 MB
// (the "62 MB" above was the largest when 900 was set); a worker on one of them hit 900 MB and V8 aborted the whole
// process (rc 134, "Reached heap limit") instead of the one-process re-scan. Two big slots at 1600 MB fit the box.

let failures = 0;
let infoCount = 0;
// ---- lane JLAND1: a LAND-TIME run's failures, counted by CLASS, so the land-check can report
// every check this file made -- the ledger passes, the contact-shape pass, the publish-shape
// rules -- without printing a term, a name, a handle or one line of a page. The class is read
// from the message's fixed prefix and nothing else. PF_WAVE_ON.on is FALSE on every gate run,
// where this costs one comparison per failure and changes no output.
const PF_WAVE_ON = { on: false };
const PF_WAVE_FAILCLASS = new Map();
const pfWaveClass = (m) => {
  const s = String(m || "");
  let x = /^publish-shape ([A-Z])\b/.exec(s); if (x) return "publish-shape-" + x[1];
  x = /^contact-shape ([A-Z])\b/.exec(s); if (x) return "contact-shape-" + x[1];
  if (/^unredacted header detail/.test(s)) return "usenet-header";
  if (/redaction marker/.test(s) && /provenance/.test(s)) return "disclosure";
  if (/UNRULED/.test(s)) return "ledger-row-form";
  if (/in-character/.test(s)) return "ledger-term-in-character";
  if (/ledger/i.test(s)) return "ledger-term";
  return "other";
};
const fail = (msg) => {
  failures++;
  if (PF_WAVE_ON.on) {
    const k = pfWaveClass(msg);
    PF_WAVE_FAILCLASS.set(k, (PF_WAVE_FAILCLASS.get(k) || 0) + 1);
  }
  console.error("PRIVACY-FAIL: " + msg);
};
const info = (msg) => { infoCount++; console.log("PRIVACY-INFO: " + msg); };
// THE FULL IN-CHARACTER LIST (hook c225-ooc-credit-nearmiss, 2026-10-09): the console caps the global in-character INFO lines
// at 40 ("...and N more"), and a real writer credit hid behind that cap for weeks. Every in-character ledgered-name hit, global
// and scoped, is ALSO collected here, term-free, and written to the workshop's scratch beside the gate log (see the end of this
// file). Nothing here changes a console line, a count or the verdict.
const infoRows = []; // [scope, page, line, ledger source, ledger row, fp, class, length]
const infoFp = (t) => createHash("sha1").update(String(t).trim().toLowerCase()).digest("hex").slice(0, 8); // privacy-lookup.py's fp()

// ---------- CONTEXT-FIRST PRIVACY (PRIVACY-CONTEXT-01, 2026-09-13; the Janitor
// ruling of the same date, LANE-RULES.md rule 6) --------------------------
// A page's own documents.json doc_class decides whether a denied name is
// even ELIGIBLE for the in-character carve-out — only "card", "roleplay"
// and "rp" (plus any page physically served under a promotion's own rp/
// folder, since that folder is fiction by construction even on the rare
// row this lookup can't find) ever get it. Every other class (news/staff/
// board/rules/faq/index/charter/poll/other/roster/...) keeps today's
// unconditional rule: any ledger hit anywhere on the page is a failure,
// full stop — this block changes NOTHING about those pages' own behavior.
const SCRIPT_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const FICTION_CLASSES = new Set(["card", "roleplay", "rp"]);
let docClassMap = new Map();
// ---- JLAND1 (2026-12-03): THE WAVE FILE MAP -- these same rules, run at LAND time ----------------
// WHY: four of five cycles on 2026-12-03 stopped red at the gate on publish-shape rule J, and the
// site published once all day. The gate is the FIRST place these rules run, and it runs AFTER a
// batch of ten waves is applied: one wave's fault is then every wave's delay. The land-check has
// no publish-shape bar of its own and must never grow a COPY of one -- two copies of a rule drift,
// and the drift is a red the drain cannot see. So the land-check runs THIS file, on the pages a
// wave delivers, before the wave is READY.
// HOW: --wave-files <tsv>, one row per page, "{the repo path the page will land at}\t{the file to
// read its bytes from}". The REPO PATH stays the page's identity everywhere -- SERVED_RE, the
// page-scoped PF_EXCLUDE receipts, the allow scopes, the doc_class register, rule J's HEAD arm --
// and only the BYTES come from the wave. The map is EMPTY on every gate run, where pfSrcOf is the
// identity and not one byte of a gate run moves.
const PF_SRC = new Map();        // repo path -> the bytes to read for it (--wave-files only)
const pfSrcOf = (p) => PF_SRC.get(p) || p;
// lane PUBK1 (2026-12-17): --wave-data <the batch's delta/data folder>, parsed INSIDE the --wave-files
// branch and read for ONE purpose only -- to test whether a filed rule-K receipt's name is a record this
// batch mints (see PF_KRCPT below). No rule learns a name from it. Null everywhere else, and on every
// gate run, where nothing reads it.
const PF_WAVE_DATA = { dir: null };
if (isMainThread) {
  try {
    const docs = JSON.parse(readFileSync(join(SCRIPT_ROOT, "data", "documents.json"), "utf8"));
    for (const d of docs.documents || []) if (d.page) docClassMap.set(d.page, d.doc_class);
  } catch {
    // FAILS CLOSED to the pre-existing behavior: with no documents.json to
    // consult, isFictionPage() below falls back to the rp/-folder shape
    // test only, so every page's ledger hits keep failing exactly as they
    // did before this lane — the carve-out only ever WIDENS what serves,
    // never narrows the privacy check's own coverage.
  }
}
// ---------- THE MEMORIAL EXEMPTION, BY CONSTRUCTION (MEMORIAL-EXEMPTION-01,
// 2026-09-24) ---------------------------------------------------------------
// CURATION #privacy / v74, verbatim: "A memorial name — an entry in
// `data/memorials.json` — is **never redacted**, in any document, under either
// exception." The Janitor's standing ruling, GAVELS 2026-09-24 evening, D2: "anyone
// added to the memorial section should remove restrictions on naming them" — a
// person on the memorial register is named freely wherever the record names
// him, the exemption applied BY CONSTRUCTION, not page by page. D5b, on his own
// read of Sean's thReat application: "memorial exemption rules here."
//
// So the REGISTER is read here, and a `deny` row whose term IS a memorial
// subject's own recorded name never enters denyGlobal/denyScoped at all. Three
// things follow, and they are the whole mechanism:
//   - it can never red the gate;
//   - it can never be named in a gate log; and therefore
//   - it can never be picked up by scripts/ops/redact-gate-hits.py or
//     scripts/ops/gate-fail-redact.py, which both resolve their terms FROM that
//     log — so no redaction pass can mark a memorial name again (the Paul
//     Scanlan / ReV 244 class, hand-fixed 2026-09-24).
// The ledger row is NOT rewritten and NOT deleted: its own catch provenance
// (msg_id, page, ruling) stays exactly where it was, and every suppression is
// reported as PRIVACY-INFO on every run, so a name collision stays visible
// forever instead of being erased once by a mechanical rewrite.
//
// ONLY THE SUBJECT'S OWN NAME(S): the register's `name`, any `aka`, and the
// forename+surname short form of a three-or-more-part name ("Sean Williams" for
// "Sean Simon Williams" — the form the register's own served_docs labels use and
// the form land-check's L-MEM has always accepted). A relative, a fiancée, a
// fellow writer or anyone else named NEAR a memorial subject is a different
// term and is untouched: the 2026-09-24 ReV 244 tribute keeps its own four
// redactions, because none of those three terms is a memorial name.
//
// THE ONE ESCAPE HATCH, explicit on purpose: a deny row a curator has RULED to
// be a different person who happens to share the name (CURATION's own "James F"
// coincidence precedent) carries class `real-name-collision` or the literal
// token MEMORIAL-COLLISION in its note, and keeps denying. No row carries it
// today; it exists so a ruled namesake has somewhere to live other than a
// silent hole in the exemption.
//
// FAILS IN THE SAFE DIRECTION: if data/memorials.json cannot be read the
// exemption is EMPTY and every ledger row stands, exactly as before this block.
const memorialNames = new Set(); // lowercased
if (isMainThread) {
  try {
    const mem = JSON.parse(readFileSync(join(SCRIPT_ROOT, "data", "memorials.json"), "utf8"));
    for (const r of (mem.memorials || mem || [])) {
      for (const n of [r?.name, ...(r?.aka || [])]) {
        if (!n) continue;
        memorialNames.add(String(n).toLowerCase());
        const parts = String(n).trim().split(/\s+/);
        if (parts.length > 2) memorialNames.add(`${parts[0]} ${parts[parts.length - 1]}`.toLowerCase());
      }
    }
  } catch { /* empty exemption; every row stands */ }
}
const memorialSuppressed = []; // {row, cls, term, source} — reported after rowTag exists
// ---------- THE STATUS VOCABULARY (hook c346, lane PRIVGAP 2026-10-14) ---------------------------------------------------
// THE DEFECT. loadRows() below kept a row only when its status column was the exact string "deny", and dropped every other
// row in silence. The ledger does not speak only that word: at the cut 16,442 rows read "deny" and 164 more read a status
// that MEANS deny — "deny (standing, applied not refiled)" (157 rows, the house's own annotation of a standing deny),
// "applied, not filed" (4) and "already-denied" (3) — of which 69 are contact or login classes. None of them denied
// anything. Four rows read "ALLOW" (and three more "allow (...)") and granted nothing either, and 23 rows carry a status
// nobody has ruled on ("report", "no-finding", "unrecoverable", "excluded", "ambiguous", "stands (not denied)",
// "mint-from-location", "n/a (collision, not a filing)"), which the scan could not tell from a typo.
// THE RULE. A status is read as a BASE WORD: lowercased, trimmed, cut at the first " (" or "," (so "deny (standing, applied
// not refiled)" is `deny` and "n/a (collision, not a filing)" is `n/a`), and the base decides:
//   DENY_BASES   deny, already-denied, applied      -> the row denies, exactly as an exact-"deny" row does (this is the fix)
//   `allow`      the exact filed status "allow"     -> the carve-out it has always granted, UNCHANGED
//   `allow` base any other allow wording            -> grants NOTHING, as today, and is reported: a carve-out is a RULING,
//                                                      and widening one off a status word nobody filed is not this script's
//                                                      to do (archive memory: never an ALLOW to pass a red gate). Refile it.
//   INERT_BASES  the ruled non-denying words below  -> inert, as today, counted in one line
//   anything else                                   -> PRIVACY-FAIL, by row, class, length and sha1 (never the term): an
//                                                      unruled status word is a row nobody can enforce, and the scan says so
//                                                      instead of enforcing an unruled row across the served tree.
// FAIL-CLOSED, NOT FAIL-WIDE: the change only ever ADDS denies and never silently widens an allow, and an unknown word stops
// the gate with one named row to rule rather than a tree-wide enforcement nobody asked for.
const statusBase = (st) => {
  let s = String(st || "").trim().toLowerCase();
  const cuts = [s.indexOf(" ("), s.indexOf(",")].filter((i) => i > 0);
  if (cuts.length) s = s.slice(0, Math.min(...cuts));
  return s.trim();
};
const DENY_BASES = new Set(["deny", "already-denied", "applied"]);
const INERT_BASES = new Set(["retired", "superseded", "flag", "flag-not-filed", "watch-note", "report", "no-finding",
                             "unrecoverable", "excluded", "ambiguous", "mint-from-location", "n/a", "stands"]);
const allowUnfiled = [];   // {row, source, cls, status} — an allow wording that grants nothing (reported, never honoured)
const unknownStatus = [];  // {row, source, cls, term, base} — an unruled status word (reported as a FAILURE)
let annotatedDeny = 0;     // deny-like rows whose status is not the exact word "deny" (the 164 this hook enforces)
// ---------- CONTACT CLASSES ARE NOT CONTEXT-FIRST (hook c346, lane PRIVGAP 2026-10-14) ----------------------------------
// The in-character carve-out (PRIVACY-CONTEXT-01, 2026-09-13, LANE-RULES.md rule 6) exists because a NAME inside a card or
// a roleplay is read in its fiction: the page's own doc_class decides whether a ledgered name may drop to PRIVACY-INFO
// instead of failing. A contact detail is not a name and has no in-fiction reading: an e-mail address, a phone number, a
// messenger handle or a login in the middle of a roleplay is still the way to reach a living person. D177 (b) already took
// takedown rows out of the carve-out for the same kind of reason; these classes come out with them, and a hit of one on a
// card/roleplay/rp page fails like any other page instead of dropping to INFO.
// ONLY THE CLASSES THE LEDGER USES FOR AN ADDRESS, and only those: `login-slug` is NOT one (a login inside a URL serves
// under the 2026-10-07 URL ruling, "a URL cannot be private"), and `handle` / `real-handle` / `compressed-handle` are NOT
// (a handle is often the in-fiction name itself).
const CONTACT_CLASSES = new Set(["contact-detail", "contact", "contact-address", "email", "e-mail", "phone", "address",
                                 "messaging-handle", "messenger", "login"]);
const normCls = (c) => String(c || "").trim().toLowerCase().replace(/[\s_]+/g, "-");
const isContactClass = (c) => CONTACT_CLASSES.has(normCls(c));
const carveNote = (ds) => (ds.some((d) => d.takedown)
  ? " [takedown row: no in-character carve-out]"
  : " [contact-class row (hook c346): no in-character carve-out]");
const RP_FOLDER_RE = /^promotions\/[^/]+\/rp\//;
function isFictionPage(relPath) {
  const cls = docClassMap.get("/" + relPath);
  if (cls && FICTION_CLASSES.has(cls)) return true;
  return RP_FOLDER_RE.test(relPath);
}
// Per-file OOC-line-number cache (ooc-structures.mjs's own classifyLines()
// walks the whole file once; no reason to repeat that per ledger hit).
const oocLineCache = new Map();
// Per-file classifyLines LABEL cache (lane PUBFIX1): rule (K) below needs the CATEGORY of a line, which
// oocLineNumbers throws away. Same module, same one walk per file, same bound as the cache above: it is only
// ever asked about the file being scanned, and nothing in it feeds a decision about another file.
const pfLabelCache = new Map();
function pfLabelsOf(relPath, text) {
  let labels = pfLabelCache.get(relPath);
  if (!labels) { labels = classifyLines(text); pfLabelCache.set(relPath, labels); }
  return labels;
}
function isOocLine(relPath, text, lineNumber1based) {
  let set = oocLineCache.get(relPath);
  if (!set) { set = oocLineNumbers(text); oocLineCache.set(relPath, set); }
  return set.has(lineNumber1based);
}
// Disclosure consistency is HARD law (the 2026-08-31 legacy sweep cleared
// all 146 debts; every marker-carrying page now discloses a matching count).
let disclosureWarns = 0;
const disclosure = fail;

// ---------- the ledger, the fragment and the rows: THE MAIN THREAD ONLY -------------------------------------------
// A scanning worker is handed the rows (deny global/scoped, scoped allows, the unscoped allow terms) and never reads
// the ledger, the fragment, the memorial register or git: one load, one fail-closed check, one memorial exemption.
let ledgerPath = null, fragmentPath = null, fragmentLoaded = false;
let denyGlobal = [];  // {term, source}
let denyScoped = [];  // {term, scope, source}
let allowTerms = [];  // lowercased; judged-servable handles/logins
let allowScoped = []; // {term, scope, source}: allow overrides deny only under these path prefixes
// hook c424 (lane UNITPATH, 2026-10-20): unit pages moved from characters/<id>.html to units/<id>.html. A ledger scope
// part written against a characters/ path (a row scoped to one unit's old page, or to characters/ as a whole) keeps
// reaching the same pages: every such part also names units/<the same rest>. The characters/a-z/ register parts are
// left alone (units have their own register, units/a-z/, which no characters/a-z/ row ever covered). Deny and allow
// rows alike, so a scoped deny never stops reaching a moved page and a scoped allow keeps covering it.
// hook c426 (lane UNITFOLLOW, 2026-10-21), stated plainly: a WHOLE-DIRECTORY part ("characters/") becomes "units/",
// and a prefix "units/" covers units/a-z/ too. So a characters/-wide allow now also covers the units A-Z register pages
// (it never covered them before c424), and a characters/-wide deny now also reaches them. Kept on purpose: a register
// card carries the same unit and member names the unit's own page does, which that allow already covers. Counted in
// the workshop's desk/between-cycles/staging/c426-PROOF.txt. scripts/ops/land-check.py reads every scope through the SAME
// rule (_c426_scope_alias); change both together.
// hook c430 (lane REFILETOOL, 2026-10-21; desk D721, the Janitor: "fix at the source and re-file the landed ones"): forum
// posts that are a show's card or results move from promotions/<wing>/rp/<file>.html to promotions/<wing>/archive/<file>.html
// (the re-file batch waves, the workshop's refile-batch.py). Exactly as c424 did for units: a ledger
// scope part naming promotions/<wing>/rp/<rest> (an optional leading "/" kept as written) ALSO names
// promotions/<wing>/archive/<rest>, so no allow stops covering a moved page and no scoped deny stops reaching one. One way
// only (an archive/ part never names rp/), as c424's characters/ -> units/. A whole-directory part (".../rp/") therefore also
// names that wing's archive/ (counted in the workshop's desk/between-cycles/staging/c430-PROOF.txt). Read-side only; the ledger is
// not touched. land-check.py's _c426_scope_alias() applies the SAME rule; change both together.
// --- FED PAGE-NAME PATTERN SCOPES (hook c751, lane ALLOWTOOL1) ---
// D987 (a) (the Janitor's desk send 2026-11-17 20:30 PST, "(a) a lane cuts a hook that lets the allow tool take one
// page-name pattern, characters/*-glcw.html"; the narrowest form of D973's own GLCW ruling). ONE scope part may be a
// page-name pattern of the exact form characters/*-<fedslug>.html: a single * standing for one path segment's PREFIX,
// never a slash and never another glob character, in characters/ only (never characters/a-z/, whose file names are
// bucket boundaries -- hook c280's anchors are the instrument there). archive tools/coordinator-2026-09-03/
// ledger-allow.py refuses every other glob, so no other pattern can be filed; a pattern part read here is expanded to
// THE PAGES OF THAT DIRECTORY WHOSE NAME ENDS IN -<fedslug>.html and nothing else, so every prefix test in this file
// (allowedHit, the scoped passes, byPrefix) reads it as the literal pages it names, with no new matcher.
// Hook c424's rule still applies to it: a characters/ part also names the same rest under units/, so the twin pattern
// is expanded too. A pattern that cannot be expanded (the directory will not read) covers NOTHING and says so: an
// allow that covers nothing leaves the gate red, which is the fail-closed side.
const C751_PAT = /^(\/?)(characters|units)\/\*-([a-z0-9][a-z0-9-]*)\.html$/;
const c751Cache = new Map();
const c751Expand = (p) => {
  const m = C751_PAT.exec(p);
  if (!m) return null;                       // not a pattern part: read exactly as before
  const key = `${m[1]}${m[2]}/${m[3]}`;
  const got = c751Cache.get(key);
  if (got !== undefined) return got;
  let out = [];
  const tail = `-${m[3]}.html`;
  try {
    for (const name of readdirSync(m[2])) {
      if (name.length > tail.length && name.endsWith(tail)) out.push(`${m[1]}${m[2]}/${name}`);
    }
    out.sort();
  } catch (e) {
    console.error(`privacy-check: hook c751: the page-name pattern scope ${p} could not be expanded (${(e && e.name) || "error"}); it covers nothing`);
    out = [];
  }
  c751Cache.set(key, out);
  return out;
};
// --- end (hook c751, lane ALLOWTOOL1) ---
const scopeParts = (scope) => {
  const out = [];
  for (const x of String(scope ?? "").split(",")) {
    const p = x.trim();
    if (!p) continue;
    const c751 = c751Expand(p);              // hook c751: one page-name pattern -> the pages it names, nothing else
    if (c751 !== null) {
      out.push(...c751);
      const tw = p.match(/^(\/?)characters\/(\*-[a-z0-9][a-z0-9-]*\.html)$/);   // hook c424: characters/ names units/ too
      if (tw) out.push(...(c751Expand(`${tw[1]}units/${tw[2]}`) || []));
      continue;
    }
    out.push(p);
    const m = p.match(/^(\/?)characters\/(.*)$/);
    if (m && !m[2].startsWith("a-z")) out.push(`${m[1]}units/${m[2]}`);
    const rp = p.match(/^(\/?)promotions\/([a-z0-9][a-z0-9-]*)\/rp\/(.*)$/);   // hook c430: rp/ -> archive/ (D721 re-file)
    if (rp) out.push(`${rp[1]}promotions/${rp[2]}/archive/${rp[3]}`);
  }
  return out;
};
// ---------- locate the ledger (works from main tree AND any worktree) ----
function findLedger() {
  if (process.env.PRIVACY_LEDGER) return process.env.PRIVACY_LEDGER;
  // WORKSHOP_ROOT (ops/config.env) is the general answer: it lets a clone live
  // anywhere instead of only beside an "archive" sibling. Without it we keep the
  // historical convention exactly, so nothing about an existing checkout changes.
  if (process.env.WORKSHOP_ROOT) return join(process.env.WORKSHOP_ROOT, "privacy", "redaction-ledger.tsv");
  // main repo root = parent of the COMMON git dir, even inside a worktree
  const commonDir = execSync("git rev-parse --path-format=absolute --git-common-dir", { encoding: "utf8" }).trim();
  return join(dirname(commonDir), "..", "archive", "privacy", "redaction-ledger.tsv");
}

if (isMainThread) {
  ledgerPath = findLedger();
  if (!existsSync(ledgerPath)) {
    console.error("PRIVACY-FAIL: ledger not found at " + ledgerPath);
    console.error("The privacy check fails CLOSED. Set PRIVACY_LEDGER or restore the workshop ledger.");
    console.error("privacy-check: RED");
    process.exit(2);
  }
}
// ---------- the current branch's pending fragment ------------------------
// A lane never appends to the main ledger: a deny row filed from one
// worktree reddens main and EVERY other worktree on that term until the
// lane's own redaction merges (the cross-lane ledger race, hit seven times
// on 2026-09-02). Lanes file their new rows in
// the ledger's pending fragment <branch>.tsv instead; the coordinator
// folds the fragment into the main ledger at merge time
// (scripts/ledger-fold.mjs). So this check loads the main ledger PLUS the
// fragment for the CURRENT branch only. On main, no fragment is read at
// all. A missing ledger-pending/ directory or fragment is a no-op.
function fragmentName(branch) { return branch.replace(/\//g, "-") + ".tsv"; }
function findFragment(ledger) {
  let branch = "";
  try {
    branch = execSync("git rev-parse --abbrev-ref HEAD", { encoding: "utf8" }).trim();
  } catch { return null; }
  if (!branch || branch === "main" || branch === "HEAD") return null;
  return join(dirname(ledger), "ledger-pending", fragmentName(branch));
}

function loadRows(path, source) {
  const lines = readFileSync(path, "utf8").split("\n");
  for (let li = 0; li < lines.length; li++) {
    const line = lines[li];
    // PRIVACY-SAFE ROW CITATION (2026-09-06, wave-C90-L188): 1-based
    // line number in THIS file (the main ledger, or the branch's own
    // ledger-pending fragment) — counted over every line including
    // comments/blanks, i.e. exactly what a human would see opening the
    // file in an editor and jumping to this line. This is the ONLY
    // thing any report below ever cites for a row from here on;
    // the term's own text is never printed.
    const row = li + 1;
    if (!line.trim() || line.startsWith("#")) continue;
    const cols = line.split("\t");
    const [term, cls, status, scope] = cols;
    if (!term) continue;
    // A HEADER LINE IS NOT A ROW (hook c346): the ledger and some fragments open with term<TAB>class<TAB>status, which
    // privacy-lookup.py's load_rows() has always skipped and this script never had to -- "status" was simply not "deny".
    // With an unruled status word now a failure, the header has to be read for what it is (ledger row 2567 is one).
    if (statusBase(status) === "status"
        || (term.trim().toLowerCase() === "term" && String(cls || "").trim().toLowerCase() === "class")) continue;
    // MEMORIAL-EXEMPTION-01: the register, not a hand-filed allow row, is what
    // exempts a memorial subject's own name. Suppressed BEFORE the deny row can
    // reach denyGlobal/denyScoped, so nothing downstream of this loop — the
    // scan, the gate log, the redaction handlers that read that log — can ever
    // see it. Allow rows are left alone (an unscoped one still feeds the Usenet
    // header check below, and a scoped one still carves out other terms).
    const sbase = statusBase(status);
    const denyLike = DENY_BASES.has(sbase);
    if (denyLike && memorialNames.has(term.trim().toLowerCase())) {
      const note = cols[5] || "";
      const ruledNamesake = (cls || "").trim() === "real-name-collision" || note.includes("MEMORIAL-COLLISION");
      if (!ruledNamesake) {
        memorialSuppressed.push({ term: term.trim(), row, source, cls: (cls || "").trim() });
        continue;
      }
    }
    if (status === "allow") {
      // SCOPED ALLOW (2026-09-04 guardrail): an allow row WITH a scope overrides a deny row for that term
      // only inside those path prefixes (a served in-fiction persona or a v105(a) self-insert carve-out);
      // an allow row without a scope keeps its old meaning (a judged-servable handle/login for header checks).
      if (scope && scope.trim()) allowScoped.push({ term: term.trim(), scope: scope.trim(), source, row, cls: (cls || "").trim() });
      else allowTerms.push(term.trim().toLowerCase());
      continue;
    }
    if (sbase === "allow") {   // hook c346: a known allow WORDING that is not the filed status "allow" grants nothing, as today
      allowUnfiled.push({ term: term.trim(), row, source, cls: (cls || "").trim(), status: String(status || "").trim() });
      continue;
    }
    if (!denyLike) {           // hook c346: inert by ruling, or a status word nobody has ruled on (a failure, reported below)
      if (!INERT_BASES.has(sbase)) unknownStatus.push({ term: term.trim(), row, source, cls: (cls || "").trim(), base: sbase });
      continue;
    }
    if (status !== "deny") annotatedDeny++;   // hook c346: a deny-like row now denies
    // TAKEDOWN ROWS (D177 (b), the Janitor 2026-10-01): a deny row filed for a takedown carries the CURATION anchor
    // "#takedown-policy" in its note column (every takedown row the hooks append does: #1 von Doom, #2, #3, #4). Such a
    // name was taken down at its owner's request, so the in-character carve-out below never applies to it: a hit on a
    // card/roleplay/rp page fails like any other page instead of dropping to PRIVACY-INFO.
    const takedown = (cols[5] || "").includes("#takedown-policy");
    if (scope && scope.trim()) denyScoped.push({ term: term.trim(), scope: scope.trim(), source, row, cls: (cls || "").trim(), takedown });
    else denyGlobal.push({ term: term.trim(), source, row, cls: (cls || "").trim(), takedown });
  }
}
if (isMainThread) {
  loadRows(ledgerPath, "ledger");

  fragmentPath = findFragment(ledgerPath);
  fragmentLoaded = Boolean(fragmentPath && existsSync(fragmentPath));
  if (fragmentLoaded) loadRows(fragmentPath, "fragment " + basename(fragmentPath));
} else {
  ({ denyGlobal, denyScoped, allowTerms, allowScoped } = workerData.rows);
}

// ---- c534 (hook c534, lane D781GATE, 2026-10-29 by date). ONE CONTACT-CLASS ROW ON ONE PAGE: THE ALLOW THE JANITOR RULED.
// Desk D781 (the Janitor, desk send 2026-10-29T22:28Z): "allow it on this page (recommended)" -- "it is clearly used in a
// context the privacy guard doesn't exist for". One five-letter slang word, said in character on one BSWE roleplay page
// (C534_PAGE, BSWE packet 34), shares its letters with a GLOBAL contact-detail deny row (main ledger row 11898: fp
// C534_FP, length C534_LEN; this scan prints it as sha1=6b09cb len=5). Lane D780A filed the exact page-scoped allow in
// ledger-pending and the land-check honoured it; this scan did not, because on main it reads no ledger-pending file but
// the branch's own, so gate 722 went red on the page (hook c346: a contact-class row takes no in-character carve-out) and
// the red-handler redacted the word (hook c534 puts it back).
// THE ALLOW, and only this. On the main thread, once the ledger (and the branch's fragment) are loaded, every
// ledger-pending/*.tsv file is read for an allow row answering EVERY pin: status exactly "allow" (as loadRows reads one);
// a term whose fp (sha1 of the trimmed, lower-cased term, first 8 hex: privacy-lookup.py's fp) is C534_FP and whose
// trimmed length is C534_LEN; a contact class (isContactClass, hook c346); a scope part that IS C534_PAGE (a leading "/"
// ignored; a folder or any other page is not it). It counts only while a GLOBAL, non-takedown, contact-class deny row
// with the same fp and length is loaded. One such row enters allowScoped with its scope cut to C534_PAGE alone, so the
// scan honours it exactly as it honours a page-scoped allow row of the main ledger (allowedHit: that page, and hook c430's
// rp/ -> archive/ re-file of the same page; a line that carries any OTHER deny term still fails). When the ledger or the
// branch's fragment already carries such a row, nothing is added. No term is written here or printed. Every other
// contact-class row, every other page and every other term fails exactly as before. It fails closed: an unreadable
// ledger-pending directory or file grants nothing.
const C534_PAGE = "promotions/black-society-of-wrestling-2016/rp/ba25-a-ring-pelao-edicion-informativa-post-5380-2017-07-06.html";
const C534_FP = "6b09cbfd";
const C534_LEN = 5;
function c534Rows(deny, allow, dir, ls, read) {
  const fp8 = (t) => createHash("sha1").update(String(t).trim().toLowerCase()).digest("hex").slice(0, 8);
  const pinned = (t) => typeof t === "string" && t.trim().length === C534_LEN && fp8(t) === C534_FP;
  const onPage = (scope) => String(scope ?? "").split(",").map((x) => x.trim().replace(/^\/+/, "")).includes(C534_PAGE);
  if (!deny.some((d) => pinned(d.term) && isContactClass(d.cls) && !d.takedown)) return { add: [], had: 0, seen: 0, deny: false };
  const had = allow.filter((a) => pinned(a.term) && isContactClass(a.cls) && onPage(a.scope)).length;
  let names;
  try { names = ls(dir).filter((n) => typeof n === "string" && n.endsWith(".tsv")).sort(); } catch { return { add: [], had, seen: 0, deny: true }; }
  const found = [];
  for (const n of names) {
    let lines;
    try { lines = String(read(join(dir, n))).split("\n"); } catch { continue; }
    for (let i = 0; i < lines.length; i++) {
      if (!lines[i].trim() || lines[i].startsWith("#")) continue;
      const [term, cls, status, scope] = lines[i].split("\t");
      if (status !== "allow" || !pinned(term) || !isContactClass(cls) || !onPage(scope)) continue;
      found.push({ term: term.trim(), scope: C534_PAGE, source: "fragment " + n + " (hook c534)", row: i + 1, cls: String(cls).trim() });
    }
  }
  return { add: had ? [] : found.slice(0, 1), had, seen: found.length, deny: true };
}
// c534: the main thread's one call (a scanning worker is handed allowScoped with the row already in it)
if (isMainThread) {
  try {
    const { readdirSync: c534Ls } = await import("node:fs");
    const r = c534Rows(denyGlobal, allowScoped, join(dirname(ledgerPath), "ledger-pending"), c534Ls, (p) => readFileSync(p, "utf8"));
    for (const a of r.add) allowScoped.push(a);
    if (r.deny) console.log(`privacy-check: hook c534 (desk D781): contact-class row fp ${C534_FP} on its one ruled page: ${r.add.length} allow row(s) added from ledger-pending (${r.seen} found there), ${r.had} already in the ledger`);
  } catch (e) {
    console.error(`privacy-check: hook c534 (warn): the one-page allow could not be read (${(e && e.name) || "error"}); nothing is allowed`);
  }
}
// ---- end c534 (one contact-class row on one ruled page, desk D781)

// Which source(s) put a term in this line — so a red gate says whether it
// came from the shared ledger or from this branch's own pending fragment.
// UNICODE-AWARE WORD BOUNDARY (2026-09-05, wave-C90-L136): plain `\b` in a
// non-Unicode-flagged JS regex only treats ASCII [A-Za-z0-9_] as "word"
// characters, so a term that STARTS or ENDS with an accented Latin letter
// (à è ì ò ù, ñ, ç, ß, ł…) sits at a boundary the old regex could not see
// — two non-word characters (the accented letter, then a space/comma/EOF)
// on either side of the assertion point is not a `\b` transition, so the
// term silently fails to match text a human eye reads as the same word.
// Confirmed by direct reproduction (the workshop's
// wave-C90-L136/boundary-test.mjs): "Andrè " / "Andrè," / "José" at EOL /
// "Łukasz" / "Weiß" all missed under the old `\b…\b`, `i` regex. Lookaround
// assertions against `\p{L}\p{N}_` under the `u` flag treat every Unicode
// letter/number as a word character, matching the old ASCII behavior
// exactly for plain-ASCII terms (no regression there) while fixing the
// accented-edge case. See the workshop's italian-efed-wiki-plan-2026-09-05.md
// §3b for the original reasoned-risk flag this closes out.
// LETTERS ONLY (hook c857, lane PRIVB1, 2026-11-20): a LETTER bounds a ledger term; an underscore or a digit does
// not. Usenet emphasis "_Name_" (the old class held "_" and \p{N}) and "Name2" stood unseen
// by this scan and by every \b / \w helper (wave-ACC-OWED-DCUP-IIEW-P01-1120). Every old match still matches.
const WORD_BEFORE = "(?<!\\p{L})";
const WORD_AFTER = "(?!\\p{L})";
// MSG_ID IS AN OPAQUE TOKEN, NOT TEXT (hook c857 re-cut, lane PRIV857B, 2026-11-22; the coordinator's
// ruling on red 1 of c857's proof). Under the letter bound above, a short ledger term can fall INSIDE a
// Google Groups message id by collision: data/documents.json carried a 3-letter contact-class term (ledger
// row 1642) inside a 12-character "msg_id" value, with a digit beside it. That is a non-name collision and
// not a contact detail, and an allow for the term in that file would hide a real hit elsewhere in it. So the
// TOKEN's own characters are masked out of the text every pass of scanFile reads -- character for character,
// so offsets, line numbers, printed context and every other hit on the same line are unchanged. A hit lying
// wholly inside a msg_id value is not a hit; any other occurrence of the term still is.
// Two shapes carry a msg_id: the JSON field ("msg_id": "<token>") and the served prose the record writes it
// into (msg_id <token>). A token is masked ONLY when it carries a NON-LETTER (a digit, _, ., @, +, % or -),
// so a purely alphabetic word after the label stands exactly as it is: the carve-out can never hide a name.
const MSGID_JSON = /("msg_id"\s*:\s*")((?:[^"\\]|\\.)*)(")/g;
const MSGID_PROSE = /(?<![A-Za-z0-9_])msg_id(\s+)([A-Za-z0-9](?:[A-Za-z0-9_.$+@%-]*[A-Za-z0-9_.$+@%-])?)/g;
const blankToken = (t) => t.replace(/\S/g, ".");
const maskMsgIdTokens = (s) => (s.indexOf("msg_id") < 0 ? s
  : s.replace(MSGID_JSON, (m, a, v, b) => (/[^A-Za-z]/.test(v) ? a + blankToken(v) + b : m))
     .replace(MSGID_PROSE, (m, g, t) => (/[^A-Za-z]/.test(t) ? "msg_id" + g + blankToken(t) : m)));

const wordRe = (t) => new RegExp(WORD_BEFORE + t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + WORD_AFTER, "iu");
// TAKEDOWN JOINED FORMS (hook c50, coordinator lane TAKEDOWN-MACHINERY 2026-10-04): wordRe sees a takedown name only as
// written with a space. On 2026-10-04 lanes found a full name fused into an image URL's album segment, a dot-joined
// speaker label and source-URL usernames on the served tree with every scan green. So a #takedown-policy deny row (and
// ONLY such a row; every real-name row would flood) of two or more letter/digit runs also matches those runs joined by
// nothing, "-", "_", ".", "+" or "%20". Its edges are letters/digits only ("_" and "." may touch it, as in a URL path or
// a file name). A joined hit is reported, tagged and redacted as its own row; a scoped allow covers it only where an
// allow for the same term reaches the page (none exist today); a takedown row never takes the in-character carve-out.
const JOIN_SEP = "(?:|[-_.+]|%20)";
const JOIN_BEFORE = "(?<![\\p{L}\\p{N}])";
const JOIN_AFTER = "(?![\\p{L}\\p{N}])";
const joinRuns = (t) => t.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
const joinedRe = (t) => new RegExp(JOIN_BEFORE + joinRuns(t).map((r) => r.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join(JOIN_SEP) + JOIN_AFTER, "iu");
const joinKey = (t) => joinRuns(t).reduce((a, b) => (b.length > a.length ? b : a), ""); // prefilter: every joined form contains its longest run
// A-Z CARD ANCHORS (hook c280, lane AZ-ALLOW-DURABLE 2026-10-11; board card az-bucket-allow-drift). Gates 376 and 394 went
// red on one allow (ledger row 16589, the Janitor's D485) because its scope named the A-Z roster PAGE that held the card
// (characters/a-z/ppo-ppy.html): the register's file names are chunk boundaries of a sorted list, so new mints re-split
// the bucket, the card moved to ppo-ppu.html and then ppo-pps.html, and the allow no longer reached it. A scope part
// "characters/a-z/#<character id>" therefore names that character's ROSTER CARD wherever it lives: it covers a hit only
// on a line of a characters/a-z/*.html page that the card with that id owns (the line that opens
// <div class="roster-card" id="<id>" at its start, through the line that closes it, when that line ends with the card's
// own </div>). It covers nothing else on the page -- not another card, not the page's header -- and nothing on any other
// path: as a path prefix it matches no file (no file name begins with "#"), so every prefix test below is unchanged. Only
// allow rows read it; a deny row's anchor is ignored as before. scripts/fixers/fix-az-allow-cards.py turns an allow's
// characters/a-z/<file>.html parts into anchors, each bound to the cards it covered on that page.
const AZ_DIR = "characters/a-z/";
const AZ_ANCHOR = AZ_DIR + "#";
function azCardsOf(scope) {
  return new Set(scope.split(",").map((x) => x.trim().replace(/^\/+/, "")).filter((x) => x.startsWith(AZ_ANCHOR) && x.length > AZ_ANCHOR.length).map((x) => x.slice(AZ_ANCHOR.length)));
}
const azSpanCache = new Map(); // a-z page -> per line, the id of the roster card that owns it (or null)
function azCardAt(path, lineNo) {
  if (!path.startsWith(AZ_DIR) || !path.endsWith(".html") || path.indexOf("/", AZ_DIR.length) !== -1) return null;
  let span = azSpanCache.get(path);
  if (span === undefined) {
    span = null;
    let text = null; try { text = readFileSync(path, "utf8"); } catch { text = null; }
    if (text !== null) {
      span = [];
      let cur = null, depth = 0;
      for (const ln of text.split("\n")) {
        const m = cur === null ? /^\s*<div class="roster-card" id="([^"]+)"/.exec(ln) : null;
        if (m) { cur = m[1]; depth = 0; }
        let owner = cur;
        if (cur !== null) {
          depth += (ln.match(/<div[\s>]/g) || []).length - (ln.match(/<\/div>/g) || []).length;
          if (depth <= 0) {
            if (!/<\/div>\s*$/.test(ln)) owner = null; // something after the card on its closing line: not the card's
            cur = null; depth = 0;
          }
        }
        span.push(owner);
      }
    }
    azSpanCache.set(path, span);
  }
  return span && lineNo >= 1 && lineNo <= span.length ? span[lineNo - 1] : null;
}
const azCovers = (cards, path, lineNo) => cards.size > 0 && lineNo !== null && cards.has(azCardAt(path, lineNo));
// ---- RECORD SCOPES (lane ALLOWREC1, 2026-12-01; the coordinator's named fault after builder OWEDBUILD624 was
// stopped FOUR times on one ruled in-fiction label, once per surface, each surface found only at a hand-off: the
// record's own page, its A-Z register card, and then the pager links of its two name-order NEIGHBOURS) ---------
// ALLOWREC1 BLOCK START
// THE FAULT, root-first. A ledger scope is a PATH PREFIX. A record's billed name, however, is rendered by the
// site in two quite different ways: on the record's OWN paths (its generated page, its register card), and as
// THE TEXT OF A LINK TO THAT RECORD on other pages the gate also generates -- a neighbour's pager link
// (cross-reference.mjs pagerNav/pagerNeighbour and stamp-pager.mjs's twin of it: ONE line carrying both the
// href and the label), a roster or index card's heading, a match line, a tenure or title row, a portrayal line.
// Nothing in a path prefix can say "wherever this record is linked", so each such page needed its OWN exact-page
// allow, found one hand-off at a time, and every future mint whose billed name hits a deny term walks the same
// chain. Measured on the live ledger by this lane: 11,052 exact characters/<id>.html allow parts; 42 terms whose
// allow set already names two or more character pages (up to 312 for one term); 31 a-z anchors.
// THE INSTRUMENT. ONE scope part, "record:<kind>#<id>" (kind characters or units), covers a hit when
//   (R1) the path IS one of that record's own generated pages -- <kind>/<id>.html, and hook c424's twin under the
//        other family name (unit pages moved from characters/<id>.html to units/<id>.html, and ids are unique:
//        mint_guard refuses a held id) -- or, through hook c97's mapping, the sitemap entry of such a page;
//   (R2) the path is a characters/a-z/ register page and the roster card that OWNS the hit's line is this record
//        (azCardAt, hook c280: the card's own div id IS the record id -- cross-reference.mjs:5922). CHARACTERS
//        ONLY, exactly as hook c280 and ALLOWANCHOR1 have it: the gate has no card parser for units/a-z/,
//        titles/a-z/ or awards/a-z/, so those registers stay UNCOVERED here (fail-closed, D693);
//   (R3) THE LINK RULE, the new part (REBUILT by lane ALLOWREC2 as CONTAINMENT; see its note below): every match
//        span of the term in the hit's own text lies WHOLLY INSIDE THE INNER TEXT (or the HREF VALUE, which is
//        the record's own address and normally spells its id) of ONE <a> element that holds no nested <a>,
//        whose href names one of (R1)'s paths on our own host, and which the caption/prose auto-linker did not
//        make by name. So the same letters elsewhere on the same line -- unlinked prose, an
//        out-of-character sign-off, a link to a DIFFERENT record of the same letters, half a name outside the
//        link, a name in a title attribute -- keep the whole line denied, and a line that merely sits on a page
//        carrying such a link is never covered. This is the same shape as hook c97 (a sitemap <loc> line is
//        judged under the scope of the page its URL names) read in the other direction, and the same
//        granularity hook c280 already uses.
// WHAT IT IS NOT. It is NOT a path prefix: no file name begins "record:", so every prefix test in this file
// leaves it covering nothing, as hook c280's anchor does. It covers no data/ file: the registry rows keep their
// own data/<kind>.json and data/shards/ scopes, which the ruling already files and which land-check's L-PRIVDATA
// reads. It is read by ALLOW rows only; a deny row's record part is ignored, as a deny row's anchor is.
// It carries NO shard and no wing on purpose: a component that moves makes the allow stale at the next move, which
// is the whole lesson of hook c280's bucket file name (gates 376/394) and of hook c424's own page move.
// COMPANIONS, which must move together: tools/coordinator-2026-09-03/ledger-allow.py (the filable form),
// label_rule.py (_allow_covers, so the mint question answers the same), scripts/ops/land-check.py (L-GENPRIV's
// pager-neighbour pass and its generated-family escape, which ask this question before the gate ever runs).
const REC_PART = /^record:(characters|units)#([A-Za-z0-9._-]+)$/;
const recsOf = (scope) => {
  const out = [];
  for (const x of String(scope ?? "").split(",")) {
    const m = REC_PART.exec(x.trim().replace(/^\/+/, ""));
    if (m) out.push({ kind: m[1], id: m[2] });
  }
  return out;
};
// the paths ONE record renders ITSELF at (hook c424's twin included; a record id is unique across both families)
const recOwnPaths = (r) => [`characters/${r.id}.html`, `units/${r.id}.html`];
// ---- lane ALLOWREC2, 2026-12-01: R3 REBUILT AS CONTAINMENT, after the independent read (RECVERIFY1) held the
// first shape on seven cases. The faults, each fixed here:
//  F1  the wrapped passes judged R3 on the hit's FIRST line only, so a name wrapped across a line break was
//      cleared whenever its first line happened to carry any link to the record. Both wrapped call sites now
//      pass the hit's WHOLE SPAN, first line through last, exactly as hook c280's own azCovers pair does.
//  F1b/F2/F3  "strip the record's anchors and see whether the line still matches" cleared a line whose name
//      was only HALF inside the link, a line whose link was NESTED inside another (the identity is the inner
//      link's, not the outer's), and a line carrying the name only in a link's title ATTRIBUTE. R3 is no longer
//      a residue test: EVERY match span must lie WHOLLY INSIDE THE INNER TEXT of ONE anchor that links this
//      record and that contains no nested <a>. Nothing about the rest of the line can clear it.
//  F4  "\bhref" matched inside data-href, so an anchor whose real href was a mailto read as a record link.
//      The href is read with a (?<![\w-]) bound, so data-href, xlink:href and the like are not hrefs.
//  F5  the host of an absolute href was dropped unread, so any external host that happened to spell the
//      record's path cleared the name. An authority is admitted only when it is the museum's own host, and a
//      non-http scheme (mailto:, javascript:, data:) is never a page. A path that is neither root-relative nor
//      on our host resolves against the hit page's own directory, which is not this record's page: refused.
//  THE AUTO-LINKER (the lead RECVERIFY1 left, measured by this lane: MEASURE-LEAD.out). A link is only as
//      sound as whoever made it. cross-reference.mjs has exactly TWO emitters that link BY NAME out of prose --
//      linkCaptionHtml (:4500) and the curated-prose pass (:5139), both resolving a bare name through
//      nameIndex -- and both are the ONLY emitters that mark their anchors (class="entity-link" plus
//      data-entity="<id>"; the file says so itself at :4856, "a hand-written link without class=entity-link is
//      never touched", and ENTITY_LINK_ANCHOR_RE at :4742 matches that exact markup). Every STRUCTURAL record
//      link -- pagerNav's two anchors (:5399,:5402), entityLink (:7758) and the seven other entityHref
//      templates -- carries NO such marker. So an out-of-character mention the auto-linker guessed at by name
//      is told apart from a link the generator built FROM the record, and R3 refuses the marked ones. Measured
//      on the served tree: of 215,976 record-link anchors sampled, 109,811 (50.8 pct) are auto-linked by name
//      and refused here; 1,600 pager and 104,565 other structural anchors stand. Fail-closed by the brief's own
//      rule: a surface left uncovered costs an allow, a surface wrongly covered serves an OOC name.
const REC_HOSTS = new Set(["ewmuseum.org", "www.ewmuseum.org"]);
// the auto-linker's own markup, tested over the WHOLE open <a ...> tag rather than by parsing its class list:
// either marker anywhere in the tag refuses it. Deliberately coarse, because every direction it errs in is
// fail-closed -- it can only refuse an anchor, never admit one. (Non-global: .test keeps no state.)
const REC_AUTOLINK = /(?<![\w-])data-entity\s*=|(?<![\w-])entity-link/i;
// does this href name one of the record's own pages, on our own site? (F4/F5; percent-decoded, ".." refused,
// hook c465's extensionless generated hrefs admitted -- the same reading hook c97 gives a sitemap <loc>)
const recHrefHits = (recs, href) => {
  let s = String(href).trim();
  if (s === "") return false;
  // ---- lane ALLOWREC3 H2, 2026-12-01 (the SECOND independent read, RECVERIFY2 N158). A browser reads "\" as
  // "/" in an http(s) URL, so "https://other.example\@ewmuseum.org/characters/<id>.html" SENDS THE READER TO
  // other.example while the userinfo strip below reads our own host out of it. No generator writes a backslash
  // or userinfo in an href, so both are simply refused -- strictly narrower, and no real link is lost.
  if (s.includes("\\") || s.includes("@")) return false;
  const auth = /^([a-z][a-z0-9+.-]*:)?\/\/([^/?#]*)/i.exec(s);
  if (auth) {
    if (auth[1] && !/^https?:$/i.test(auth[1])) return false;
    // (the userinfo strip is now unreachable -- an href holding "@" is refused above -- and is left in place
    // so the host reading stays correct on its own terms)
    const host = auth[2].replace(/^[^@]*@/, "").replace(/:[0-9]*$/, "").toLowerCase();
    if (!REC_HOSTS.has(host)) return false;                     // F5: never another host
    s = s.slice(auth[0].length);
    if (s === "" || s[0] !== "/") s = "/" + s;
  } else if (/^[a-z][a-z0-9+.-]*:/i.test(s)) {
    return false;                                               // mailto:, javascript:, data: ... not a page
  } else if (s[0] !== "/") {
    return false;                                               // F5: a directory-relative href is not this page
  }
  let p = s.split(/[?#]/)[0];
  try { p = decodeURIComponent(p); } catch { /* keep it as written */ }
  p = p.replace(/^\/+/, "");
  if (p === "" || p.split("/").includes("..")) return false;
  const cands = p.endsWith(".html") ? [p] : [p, p + ".html"];
  return recs.some((r) => recOwnPaths(r).some((o) => cands.includes(o)));
};
// ---- lane ALLOWREC3 H1, 2026-12-01: THE ANCHOR READER NOW READS THE LINE TAG BY TAG, RESPECTING QUOTED
// ATTRIBUTE VALUES. The old reader took the open tag with /<a(?=[\s>])[^>]*>/ and then looked for href with a
// regex over the raw tag text, which treats quoted attribute values as markup. The second independent read
// (RECVERIFY2) broke it three ways: a '>' inside a quoted value ended the tag early, so the name in a title=
// value fell OUTSIDE the tag and inside the "link text" (N121); an href= written inside ANOTHER attribute's
// value read as the anchor's href while the real href was a mailto (N122); and an <a href=...>NAME</a>
// written inside an img alt= value read as a link that does not exist at all (N123).
// NOW: a tag ends only at a '>' that is OUTSIDE quotes; only a tag NAMED exactly "a" is an anchor (so "<a"
// inside another tag's attribute value is never one); and the href is taken from THAT TAG'S OWN attribute
// list, by exact attribute name -- which also answers F4 without a lookbehind, because "data-href" and
// "xlink:href" are simply different attribute names, not an href preceded by letters.
const REC_TAG = /<\/?[A-Za-z][^\t\n\f\r />]*(?:[^>"']|"[^"]*"|'[^']*')*>/g;
const REC_TAG_NAME = /^<(\/?)([A-Za-z][^\t\n\f\r />]*)/;
// one tag's attributes, quote-aware: name, optional = and a quoted or unquoted value
const REC_ATTR = /([^\t\n\f\r =/>]+)(?:[\t\n\f\r ]*=[\t\n\f\r ]*("[^"]*"|'[^']*'|[^\t\n\f\r >]*))?/g;
// the FIRST attribute named exactly href on this tag, with the absolute offset of its value in the line
const recHrefAttr = (t) => {
  const inside = t.tag.slice(t.nameLen, t.tag.length - 1), base = t.start + t.nameLen;
  REC_ATTR.lastIndex = 0;
  for (let a; (a = REC_ATTR.exec(inside)) !== null; ) {
    if (a[1].toLowerCase() !== "href") continue;
    if (a[2] === undefined) return null;                        // a bare "href" with no value is no address
    const q = /^["']/.test(a[2]) ? 1 : 0;
    return { value: a[2].slice(q, a[2].length - q), start: base + a.index + a[0].length - a[2].length + q };
  }
  return null;
};
// the line's tags, in order, read quote-aware
const recTagsOf = (s) => {
  const tags = [];
  REC_TAG.lastIndex = 0;
  for (let m; (m = REC_TAG.exec(s)) !== null; ) {
    const nm = REC_TAG_NAME.exec(m[0]);
    if (nm === null) continue;
    tags.push({ start: m.index, end: m.index + m[0].length, closing: nm[1] === "/",
                name: nm[2].toLowerCase(), tag: m[0], nameLen: nm[0].length });
  }
  return tags;
};
// =====================================================================================================
// ---- lane ALLOWREC4, 2026-12-01: R3 IS A WHITELIST OF THE LINE SHAPES OUR OWN GENERATORS WRITE.
// WHY. THREE independent reads (RECVERIFY1, RECVERIFY2, RECVERIFY3) each found a NEW class of HTML that a
// general-purpose anchor reader misreads: first the residue test and nested/half-contained names, then
// quoted attribute values, backslash hosts, query/fragment ownership and the matcher pair, then anchors
// inside comments, CDATA, script, style, textarea and attribute values opened on an earlier line, plus
// quote entities that re-write tag structure in the decoded view. Patching a general reader one class at
// a time does not converge, and every miss serves an out-of-character name. R3 exists for ONE purpose:
// the lines OUR OWN GENERATORS write, where a record's billed name prints as a link to that record --
// pagerNav's two neighbour links (cross-reference.mjs:5396, and stamp-pager.mjs's hand-copied twin),
// entityLink (:7756) and the eight other entityHref anchor templates, the roster/register cards
// (:5922), the appearances and archive lists, and the ledger tables. So R3 now ACCEPTS ONLY THOSE
// SHAPES AND DENIES EVERYTHING ELSE.
// MEASURED, from the served tree itself (lane ALLOWREC4: a file list built once, 193,498 .html files,
// 127,905 of them carrying a record link, 484,023 record-link lines; SHAPES.out / VOCAB.out):
//   217,261 of those lines are STRUCTURAL (the other 266,762 carry the by-name auto-linker's own marked
//           anchor, which R3 has refused since lane ALLOWREC2);
//   the structural lines are built from 16 ELEMENT NAMES and 36 ATTRIBUTE NAMES, every one of them
//           class / id / lang / title / rel / href or data-*, every value DOUBLE-quoted;
//   the RECORD ANCHOR itself has exactly TWO attribute lists: href alone (297,109 anchors: entityLink and
//           the other entityHref templates) and class href rel (150,754: pagerNav's prev/next pair);
//   NOT ONE of the 217,261 lines holds a comment, CDATA, a raw-text element or a tag that does not end on
//           the line; not one record href carries a query, a fragment, a scheme or an authority; and
//           markup inside a record link's own text occurs on 227 lines of 217,261 (0.10 pct), all of them
//           the measurement's own 400-char truncation.
// So the whitelist below costs essentially nothing real and refuses every shape the three reads broke.
// THE SIX TESTS, each named where it is used:
//   W0 FILE CONTEXT -- the hit's line must START in ordinary markup in its own file. REPLACED by lane
//      ALLOWREC5 with a fail-closed FILE TEST (recFileTest/recFileClean); see its note below. [K3, K4]
//   W1 LINE SANITY -- no comment, CDATA, processing-instruction or declaration marker anywhere in the
//      text; no raw-text element; every "<" that opens a tag is inside a tag that ENDS in the text. [K3]
//   W2 THE TAG WHITELIST -- every tag is one of the measured elements, carries only the measured
//      attribute names, and every attribute value is DOUBLE-quoted; a closing tag carries none. [K2]
//   W3 THE RECORD ANCHOR -- closed, un-nested, not auto-link marked, its href naming this record's own
//      page (recHrefHits, unchanged: our own host, no backslash, no at-sign, path only) with NO query and
//      NO fragment, and its attribute list EXACTLY href, or class/href/rel with class pager-prev + rel
//      prev or class pager-next + rel next. [K2]
//   W4 THE LINK TEXT -- no "<" and no ">" in it, and every "&" opens a character reference.
//   W5 CONTAINMENT -- unchanged from lane ALLOWREC2/ALLOWREC3: every span the caller's OWN matchers find
//      lies wholly inside one qualifying anchor's inner text or its href PATH range (lane ALLOWREC3 H3).
//   W6 RAW AND DECODED -- W1..W5 must hold for the text AS SERVED and for its decoded twin. [K1, K2]
// =====================================================================================================
// the 16 element names the measurement found on a structural record-link line, and nothing else
const REC_OK_EL = new Set(["a", "caption", "div", "h2", "h3", "li", "p", "span", "strong",
                           "table", "tbody", "td", "th", "thead", "tr", "ul"]);
// the attribute names it found: class, id, lang, title, rel, href and the data-* family
const REC_OK_ATTR = /^(?:class|id|lang|title|rel|href|data-[a-z][a-z0-9-]*)$/;
// elements whose content is not markup, and the markers that open a region that is not markup either
// (lane ALLOWREC5: template, noembed, noframes, object, svg and math added -- RECVERIFY4's W511-W513 named
// three of them, and W1 refusing a line that carries any of these tags is free and strictly narrower)
const REC_RAWTEXT = new Set(["script", "style", "textarea", "title", "xmp", "iframe", "noscript", "plaintext",
                             "template", "noembed", "noframes", "object", "svg", "math"]);
const REC_MARKERS = ["<!--", "-->", "<![CDATA[", "]]>", "<!", "<?"];
const REC_TAGSTART = /^<[A-Za-z/]/;
// the record anchor's own two attribute lists, exactly as pagerNav and the entityHref templates write them
const REC_A_LISTS = [["href"], ["class", "href", "rel"]];
const REC_A_PAGER = new Map([["pager-prev", "prev"], ["pager-next", "next"]]);
// a character reference, the only thing an "&" may open inside a record link's text
const REC_TEXT_ENT = /^&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});/;
// W2: one tag, read by the quote-aware reader, reduced to its element name and its attribute list
const recTagOk = (t) => {
  if (!REC_OK_EL.has(t.name)) return null;
  const inside = t.tag.slice(t.nameLen, t.tag.length - 1);
  const names = [];
  REC_ATTR.lastIndex = 0;
  for (let a; (a = REC_ATTR.exec(inside)) !== null; ) {
    const nm = a[1].toLowerCase();
    if (nm === "/" || nm === "") continue;
    if (!REC_OK_ATTR.test(nm)) return null;                     // an attribute no generator writes here
    if (a[2] === undefined) return null;                        // a valueless attribute: none is written
    if (a[2][0] !== '"' || a[2][a[2].length - 1] !== '"') return null;   // every generated value is "..."
    names.push(nm);
  }
  if (t.closing && names.length) return null;                   // </a class="x"> is nobody's output
  return names;
};
// W1
const recLineOk = (s, tags) => {
  for (const mk of REC_MARKERS) if (s.includes(mk)) return false;
  for (const t of tags) if (REC_RAWTEXT.has(t.name)) return false;
  for (let i = s.indexOf("<"); i >= 0; i = s.indexOf("<", i + 1)) {
    if (!REC_TAGSTART.test(s.slice(i, i + 2))) continue;        // a bare "<" in text is not a tag start
    if (!tags.some((t) => t.start <= i && i < t.end)) return false;      // a tag that does not end here
  }
  return true;
};
// =====================================================================================================
// ---- lane ALLOWREC5, 2026-12-01: W0 IS A FAIL-CLOSED FILE TEST, NOT A SCANNER.
// WHY. ALLOWREC4's W0 was recCtxScan, a state machine that tracked comments, quoted attribute values and
// raw-text elements across a whole file -- a general HTML parser again, and the FOURTH independent read
// (RECVERIFY4, cases W508-W513) fooled it six ways: an end-tag LOOKALIKE ("</scripts>" closed a script),
// a stray apostrophe outside attribute-value position desynced its quote state so a comment's ">" closed
// the "tag" and the next line read as clean, and <plaintext>, <template>, <noembed> and <noframes> were
// not in its raw-text set at all (a browser never leaves plaintext: everything after it is TEXT).
// Patching the scanner is the loop three reads already lost. So W0 is now a TEST that fails closed, with
// no state to desync: a file either IS one of the pages our own chrome writes, or it gets no R3 at all.
// MEASURED FIRST, on the served tree (lane ALLOWREC5, MEASURE1.out / MEASURE2-FULL.out; 193,516 .html
// files outside data/, 127,909 of them carrying a record link, 484,528 record-link lines):
//   A BLANKET test -- no R3 in any file holding "<!--", "<![", "<?" or any not-ordinary-markup element
//   opener -- costs EVERYTHING: 100 pct of files and 100 pct of record-link lines. Our own chrome writes
//   such openers on every page. Their EXACT literals, with the generator that writes each:
//     "<!doctype html>" x1 and "<!-- ... -->" x6.6 per page (the chrome head/footer markers, e.g.
//        "<!-- chrome:head:start -->": stamp-chrome.mjs, which splices the head from the file's own
//        "<!doctype html>" and is checked for exactly these markers by validate.mjs:871)
//     "<title>" x1 (stamp-chrome.mjs, :692)
//     "<script src=\"/js/<name>.js?v=<n>\"></script>" x1.44 per page (cross-reference.mjs:5408 and its
//        hand-copied twin stamp-pager.mjs:76; :7690, :7691, :11876, :11877) and a bare "<script>" (2,414)
//     two "<svg class=... viewBox=... aria-hidden=... focusable=...>" icon openers per page (the stamped
//        chrome's icon pair; its emitter is not in museum/scripts -- a lead, not a blocker)
//     "<noscript>" (9: cross-reference.mjs:7688) and "<style>" (1)
// SO THE FORM CHOSEN -- the narrowest fail-closed test that keeps our own pages. THREE LAYERS, no state:
//   T1 GLOBAL AND POSITION-FREE: the file must hold NO "<?", NO "<![", and NO opener of any
//      not-ordinary-markup element outside the five our chrome writes -- no textarea, template, noembed,
//      noframes, plaintext, xmp, iframe, object or math ANYWHERE, wherever it stands. Every "<!" must be
//      either a comment or the one exact "<!doctype html>" literal. This layer alone answers W510-W513,
//      and it answers them whether the opener is inside another region or not, so nothing can hide one.
//   T2 THE REGION WALK, by EXACT LITERALS only: left to right, take the leftmost of the six openers our
//      chrome writes; a script/style/svg opener's whole open tag must match the generator's shape (name,
//      then only double-quoted attribute values, REC_OPEN_TAG); jump to its EXACT closer literal
//      ("-->", "</title>", "</script>", "</style>", "</svg>", "</noscript>"), and if that literal is not
//      there, the file gets no R3. An end-tag lookalike cannot close anything, because "</scripts>" is
//      not the literal "</script>" (W508); there is no quote state to desync (W509).
//   T3 ACCOUNTING: every occurrence of every one of those opener and closer literals in the whole file
//      must be one the walk consumed. If any stands INSIDE a region the walk skipped -- a "-->" in a
//      script, a "<!--" in an attribute value -- the file gets no R3. So the walk cannot be steered past
//      a real region by text that only looks like an opener.
//   A line whose START offset lies inside one of the walked regions gets no R3 (it is script, style, svg,
//   title or comment text, not markup). Everything else on a passing file is ordinary markup.
// WHAT IT COSTS, measured on the whole served tree: 193,501 of 193,516 files pass (15 refused: 11 on T1,
// 4 on T3) and 484,523 of 484,528 record-link lines keep R3 -- 5 lines on ONE file. 3.53 pct of all lines
// start inside a walked region and none of them is a record-link line.
// =====================================================================================================
// T1: an element whose content is not ordinary markup and that our chrome never writes, or a CDATA
// section or a processing instruction, ANYWHERE in the file
const REC_BAD_OPEN = /<\?|<!\[|<(?:textarea|template|noembed|noframes|plaintext|xmp|iframe|object|math)(?![A-Za-z0-9-])/i;
const REC_DOCTYPE = "<!doctype html>";                          // the one exact declaration our pages carry
const REC_BANG = /<!(?!--)/g;
// T2: opener literal -> its EXACT closer ("" = the opener is its own whole region)
const REC_REGIONS = [[REC_DOCTYPE, ""], ["<!--", "-->"], ["<title>", "</title>"],
                     ["<script", "</script>"], ["<style", "</style>"], ["<svg", "</svg>"],
                     ["<noscript>", "</noscript>"]];
const REC_TAGGY = new Set(["<script", "<style", "<svg"]);       // the three whose opener carries attributes
// the generator's own open-tag shape for those three: the name, then only double-quoted attribute values
const REC_OPEN_TAG = /^<(?:script|style|svg)(?:\s+[A-Za-z][A-Za-z0-9:_-]*="[^"<>]*")*\s*>$/i;
// T3 counts an opener that may be followed by attributes by its element-name boundary, not as a substring
const REC_LIT_RE = new Map([["<script", /<script(?![A-Za-z0-9-])/gi], ["<style", /<style(?![A-Za-z0-9-])/gi],
                            ["<svg", /<svg(?![A-Za-z0-9-])/gi], ["<title>", /<title(?![A-Za-z0-9-])/gi],
                            ["<noscript>", /<noscript(?![A-Za-z0-9-])/gi]]);
const recLitCount = (text, lit) => {
  const re = REC_LIT_RE.get(lit);
  let n = 0;
  if (re) { const g = new RegExp(re.source, "gi"); while (g.exec(text) !== null) n++; return n; }
  for (let i = text.indexOf(lit); i >= 0; i = text.indexOf(lit, i + lit.length)) n++;
  return n;
};
// THE TEST. null = this file is not one of our own stamped pages, so it gets NO R3 at all. Otherwise the
// [start, end) offsets of the regions that are not ordinary markup.
const recFileTest = (text) => {
  if (REC_BAD_OPEN.test(text)) return null;                                     // T1
  const dt = text.indexOf(REC_DOCTYPE);
  if (dt < 0 || text.indexOf(REC_DOCTYPE, dt + 1) >= 0) return null;
  REC_BANG.lastIndex = 0;
  for (let m; (m = REC_BANG.exec(text)) !== null; ) if (m.index !== dt) return null;
  const regions = [], eaten = new Map();
  let i = 0;
  for (;;) {                                                                    // T2
    let at = -1, op = null, cl = null;
    for (const [o, c] of REC_REGIONS) {
      const j = text.indexOf(o, i);
      if (j >= 0 && (at < 0 || j < at)) { at = j; op = o; cl = c; }
    }
    if (at < 0) break;
    let after = at + op.length;
    if (REC_TAGGY.has(op)) {
      const e = text.indexOf(">", at);
      if (e < 0 || e > at + 512) return null;                                   // an open tag that does not end
      if (!REC_OPEN_TAG.test(text.slice(at, e + 1))) return null;               // not the generator's shape
      after = e + 1;
    }
    eaten.set(op, (eaten.get(op) || 0) + 1);
    if (cl === "") { regions.push([at, after]); i = after; continue; }
    const k = text.indexOf(cl, after);
    if (k < 0) return null;                                                     // no EXACT closer: no R3
    eaten.set(cl, (eaten.get(cl) || 0) + 1);
    regions.push([at, k + cl.length]);
    i = k + cl.length;
  }
  for (const [o, c] of REC_REGIONS) {                                           // T3
    if (recLitCount(text, o) !== (eaten.get(o) || 0)) return null;
    if (c !== "" && recLitCount(text, c) !== (eaten.get(c) || 0)) return null;
  }
  // T4: EVERY LINE OUTSIDE THOSE REGIONS CLOSES EVERY TAG IT OPENS. T1-T3 carry no tag and no quote state
  // at all -- that is the point of them -- so on their own they would no longer see a tag or an attribute
  // value OPENED ON AN EARLIER LINE (RECVERIFY3's K4; RECVERIFY4's W504, W505, W516). This layer is still
  // a per-LINE test, read by the gate's own quote-aware line reader, with nothing carried between lines:
  // if ANY line of the file leaves a tag open, the whole file gets no R3. A marker ("<!", "<?") is not a
  // tag start, so the comment and declaration lines every page carries do not trip it. It denies from the
  // FIRST unclosed line to the end of the file rather than the whole file, because nothing an unclosed tag
  // opens can reach a line ABOVE it -- strictly narrower at the same safety. Measured on the whole served
  // tree (MEASURE4-FULL.out): 27 files of 193,516 carry such a line, and the cut costs 218 record-link
  // lines of 484,528 (0.045 pct); denying the whole file would have cost 1,615.
  let off = 0, cut = text.length + 1;
  for (const ln of text.split("\n")) {
    const start = off;
    off += ln.length + 1;
    if (regions.some(([a, b]) => a <= start && start < b)) continue;            // not markup: not tested
    if (ln.indexOf("<") < 0) continue;
    const tags = recTagsOf(ln);
    let open = false;
    for (let i = ln.indexOf("<"); i >= 0 && !open; i = ln.indexOf("<", i + 1)) {
      if (!REC_TAGSTART.test(ln.slice(i, i + 2))) continue;
      if (!tags.some((t) => t.start <= i && i < t.end)) open = true;
    }
    if (!open) for (const t of tags) if (!/^(?:[\t\n\f\r ]+[^\t\n\f\r "'<>=\/]+(?:[\t\n\f\r ]*=[\t\n\f\r ]*(?:"[^"]*"|'[^']*'|[^\t\n\f\r "'=<>`]+))?)*[\t\n\f\r ]*\/?$/.test(t.tag.slice(t.nameLen, t.tag.length - 1))) { open = true; break; }   // F-B
    if (open) { cut = start; break; }
  }
  return { regions, cut };
};
// path -> this file's line starts, its not-markup regions and its lines AS SERVED (or null: no R3).
// BOUNDED like oocLineCache and azSpanCache: cleared per file in scanFile (RECVERIFY4's lead; PRIVSPEED's
// 6.6 GB lesson), because every call passes the file being scanned.
const recFileCache = new Map();
function recFileRead(path) {
  let v = recFileCache.get(path);
  if (v === undefined) {
    let text = null; try { text = readFileSync(pfSrcOf(path), "utf8"); } catch { text = null; }
    if (text === null) v = null;                                                // unreadable: no R3
    else {
      const t4 = recFileTest(text);
      if (t4 === null) v = null;
      else {
        const starts = [0];
        for (let z = 0; z < text.length; z++) if (text.charCodeAt(z) === 10) starts.push(z + 1);
        v = { starts, regions: t4.regions, cut: t4.cut, lines: text.split("\n") };
      }
    }
    recFileCache.set(path, v);
  }
  return v;
}
function recFileClean(path, lineNo) {
  const v = recFileRead(path);
  if (v === null) return false;
  if (!(lineNo >= 1 && lineNo <= v.starts.length)) return false;
  const s = v.starts[lineNo - 1];
  if (s >= v.cut) return false;                                                 // T4: at or past the cut
  return !v.regions.some(([a, b]) => a <= s && s < b);
}
// THE HIT'S OWN TEXT AS SERVED. The decoded passes (hook c386) hand recCovers a DECODED line, but W1-W4 are
// tests on the line OUR GENERATOR WROTE, so they must read the page's own bytes (RECVERIFY4 item 5: the
// decoded twin of a line with an "&quot;" in a title value fails the tag tests, and a name billed with
// "&amp;" fails W4 -- about 6,000 served lines of real coverage lost). nLines is how many lines the
// caller's text covers (one for the per-line passes, the hit's whole span for the wrapped ones).
const recRawSpan = (path, lineNo, nLines) => {
  const v = recFileRead(path);
  if (v === null || lineNo < 1 || lineNo > v.lines.length) return null;
  return v.lines.slice(lineNo - 1, lineNo - 1 + Math.max(1, nLines)).join("\n");
};
// decodeLine WITH AN OFFSET MAP: rawOf[i] is the raw offset decoded position i came from. Every position of
// an expanded character reference maps to the reference's own START and the position just past it to its
// END, so a decoded span maps back to a raw range that is a SUPERSET of the bytes that made it -- which is
// fail-closed for a containment test. (ENT_RE/entSub are defined below this block and only ever read at
// scan time, exactly as decodeLine is already read here.)
const recDecodeMap = (s) => {
  const g = new RegExp(ENT_RE.source, "g");
  let out = "", i = 0;
  const rawOf = [];
  for (let m; (m = g.exec(s)) !== null; ) {
    for (let k = i; k < m.index; k++) { rawOf.push(k); out += s[k]; }
    const sub = entSub(m[0]);
    for (let k = 0; k < sub.length; k++) rawOf.push(m.index);
    out += sub;
    i = m.index + m[0].length;
  }
  for (let k = i; k < s.length; k++) { rawOf.push(k); out += s[k]; }
  rawOf.push(s.length);
  return { text: out, rawOf };
};
// THE RANGES OF THIS TEXT THAT ONE OF THESE RECORDS' OWN LINKS OWNS -- or null when the text itself is
// not one of the shapes our generators write. For every anchor that (a) is closed, (b) links one of these
// records on our own host with no query and no fragment, (c) holds no nested <a>, (d) is not the
// auto-linker's by-name anchor, (e) carries exactly one of the generator's two attribute lists and
// (f) holds no markup and no stray "&" in its text, two ranges are returned: its INNER TEXT, and the
// PATH part of its HREF VALUE. The href has to be in here because a record id is normally derived from
// the billed name, so the term matches INSIDE the address of the record's own link on very nearly every
// line that carries one -- and that address is the record's own, by construction. NOTHING ELSE of the
// anchor is: a title=, aria-label= or data-href= value spelling the name is not the record's address and
// not its rendered text, so it keeps the line denied (F3, F4) -- and under W3 such an attribute on the
// record's own anchor now denies the whole line.
// raw = this text is the page's own bytes; on the DECODED twin (W6) the character references are already
// resolved, so W4's "every & opens a character reference" is a RAW-side shape test only -- a generated
// "&amp;" in a billed name decodes to a bare "&", which is not a fault in the shape.
const recLinkTexts = (recs, text, raw = true) => {
  const out = [];
  if (!recs.length) return null;
  const s = String(text);
  const tags = recTagsOf(s);
  if (!recLineOk(s, tags)) return null;                         // W1
  for (const t of tags) if (recTagOk(t) === null) return null;   // W2
  for (let i = 0; i < tags.length; i++) {
    const t = tags[i];
    if (t.closing || t.name !== "a") continue;
    let close = -1, nested = false;                             // the first </a> after it, and whether an <a> opens first
    for (let j = i + 1; j < tags.length; j++) {
      if (tags[j].name !== "a") continue;
      if (tags[j].closing) { close = tags[j].start; break; }
      nested = true;
    }
    if (close < 0) continue;                                    // unclosed: the text it holds is unbounded
    if (nested) continue;                                       // F2: nested -- the inner link owns the identity
    const h = recHrefAttr(t);                                   // F4/H1: this tag's own href attribute, by name
    if (h === null) continue;
    if (!recHrefHits(recs, h.value)) continue;
    if (REC_AUTOLINK.test(t.tag)) continue;                     // an auto-link by name is not proof of identity
    // ---- W3: this anchor must be one of the generator's own two shapes
    if (/[?#]/.test(h.value)) continue;                         // no generated record href carries either
    const names = recTagOk(t);
    const list = REC_A_LISTS.find((L) => L.length === names.length && L.every((n, k) => n === names[k]));
    if (!list) continue;
    if (list.length === 3) {                                    // pagerNav: class and rel must be its pair
      const cls = recAttrValue(t, "class"), rel = recAttrValue(t, "rel");
      if (REC_A_PAGER.get(cls) !== rel) continue;
    }
    // ---- W4: the link's own text holds no markup and no stray "&"
    const inner = s.slice(t.end, close);
    if (inner.includes("<") || inner.includes(">")) continue;
    if (raw) {
      let amp = true;
      for (let k = inner.indexOf("&"); k >= 0; k = inner.indexOf("&", k + 1)) {
        if (!REC_TEXT_ENT.test(inner.slice(k))) { amp = false; break; }
      }
      if (!amp) continue;
    }
    out.push([t.end, close]);                                   // the link's rendered text
    // H3 (lane ALLOWREC3, RECVERIFY2 N184/N185): only the PATH part of the href value is the record's own
    // ADDRESS. The query and the fragment are not: "...<id>.html?by=<NAME>" and "...<id>.html#<NAME>" were
    // clearing a name that the page does not render as the record at all. (W3 now refuses both outright;
    // the path cut is kept so the owned range stays the address even if W3 is ever widened.)
    const cut = h.value.search(/[?#]/);
    out.push([h.start, h.start + (cut < 0 ? h.value.length : cut)]);
  }
  return out;
};
// one named attribute's value off a tag the reader has already read (W3's class and rel)
const recAttrValue = (t, name) => {
  const inside = t.tag.slice(t.nameLen, t.tag.length - 1);
  REC_ATTR.lastIndex = 0;
  for (let a; (a = REC_ATTR.exec(inside)) !== null; ) {
    if (a[1].toLowerCase() !== name || a[2] === undefined) continue;
    const q = /^["']/.test(a[2]) ? 1 : 0;
    return a[2].slice(q, a[2].length - q);
  }
  return null;
};
// every span a GLOBAL clone of the caller's OWN matchers finds in this text, so a wrapped or entity-encoded
// hit is judged by the matcher that found it and never by a looser one
// K5 (lane ALLOWREC4, 2026-12-01, the THIRD independent read RECVERIFY3's case R414): a global regex finds
// NON-OVERLAPPING matches only, so for a term whose words repeat ("W W") the wrapped pass's OWN hit --
// which straddles the link's end -- was never among the spans judged, and the line cleared. The scan now
// restarts ONE CHARACTER past each match's start, so every occurrence the matcher can find is judged,
// overlapping ones included. (It is a containment test, so finding a SUPERSET of hits is fail-closed.)
const recSpansWith = (res, text) => {
  const out = [];
  for (const re of res || []) {
    if (!re) continue;
    const g = new RegExp(re.source, re.flags.includes("g") ? re.flags : re.flags + "g");
    g.lastIndex = 0;
    for (let m; (m = g.exec(text)) !== null; ) {
      out.push([m.index, m.index + m[0].length]);
      g.lastIndex = m.index + 1;   // K5: overlapping matches too (a zero-length match is also advanced past)
    }
  }
  return out;
};
const recCoversPath = (recs, path, page) =>
  recs.length > 0 && recs.some((r) => recOwnPaths(r).some((o) => path === o || (page != null && page === o)));
// res is the caller's OWN array of matchers for this hit (nulls are skipped)
const recCovers = (recs, path, lineNo, lineText, res) => {
  if (!recs.length) return false;
  if (recCoversPath(recs, path, null)) return true;                                          // (R1)
  if (lineNo !== null && path.startsWith(AZ_DIR)) {                                          // (R2)
    const card = azCardAt(path, lineNo);
    if (card !== null && recs.some((r) => r.kind === "characters" && r.id === card)) return true;
  }
  if (lineText == null || !res || !res.length) return false;
  // H5 (lane ALLOWREC3, RECVERIFY2 N205): R3 IS FOR THE SERVED HTML PAGES ONLY, exactly as ALLOWREC1's design
  // and this block's own comment say ("It covers no data/ file"). A link written inside a data/ JSON value was
  // clearing the name there, where land-check's L-PRIVDATA stays stricter -- a gate/law asymmetry as well as a
  // broken design claim. The registry rows keep their own data/<kind>.json and data/shards/ scopes. Non-.html
  // surfaces (the shard, the search index, a sitemap, the accessions feed) are not pages whose line renders
  // the record either, and R1/R2 above already answer the record's own pages and its register card.
  if (!/\.html$/i.test(path) || /^data\//i.test(path)) return false;
  // W0 (lane ALLOWREC4, RECVERIFY3 K3/K4; REBUILT by lane ALLOWREC5 as a fail-closed FILE TEST): a file
  // that is not one of our own stamped pages gets no R3 at all, and a line that begins inside the page's
  // comment, title, script, style or svg text gets none either.
  if (lineNo === null || !recFileClean(path, lineNo)) return false;
  // ---- lane ALLOWREC5 (RECVERIFY4 item 5): THE SHAPE TESTS READ THE RAW LINE, THE DECODED TWIN IS READ
  // FOR CONTAINMENT ONLY. W1-W4 ask "is this a line our generator wrote", which is a question about the
  // page's own bytes: running them on a decoded line turned an "&quot;" inside a title value into a real
  // quote (the tag tests then failed) and a name billed with "&amp;" into a bare "&" (W4 failed), costing
  // about 6,000 served lines of real coverage -- denials, never leaks, but coverage R3 exists to give.
  // The raw span is taken from the file itself, so the decoded passes get it too without touching them.
  const raw = recRawSpan(path, lineNo, lineText.split("\n").length);
  if (raw === null) return false;                                              // fail-closed
  const links = recLinkTexts(recs, raw);               // W1-W4 on the line AS SERVED; null = not our shape
  if (links === null || !links.length) return false;
  const inside = (a, b) => links.some(([x, y]) => a >= x && b <= y);           // W5 CONTAINMENT
  let found = false;
  for (const [a, b] of recSpansWith(res, raw)) {
    found = true;
    if (!inside(a, b)) return false;
  }
  // W6 (RECVERIFY3 K1/K2): the term that exists only ONCE DECODED is judged too. The decoded per-line
  // passes skip a line whose raw hit was already seen (hook c386's rawSeen), which was safe while every
  // allow instrument covered a WHOLE line -- R3 is the first SPAN-level cover, so an entity-encoded name
  // standing beside the link went unchecked (R401/R402). Each decoded span is mapped back to the raw
  // bytes that produced it (recDecodeMap, a superset) and must sit inside one qualifying anchor there.
  if (raw.includes("&")) {
    const dm = recDecodeMap(raw);
    if (dm.text !== raw) {
      for (const [a, b] of recSpansWith(res, dm.text)) {
        found = true;
        if (!inside(dm.rawOf[a], dm.rawOf[b])) return false;
      }
    }
  }
  return found;                                        // nothing of ours in this text: never covered
};
// ALLOWREC1 BLOCK END
// SITEMAP ENTRIES UNDER THEIR PAGE'S SCOPE (hook c97, lane PRIVACY-SCOPE 2026-10-06; the Janitor's D401 (b)). Gate 297 went red
// because a character id spells a withheld surname: a global deny hit the two sitemap.xml <loc> lines that list that character's
// pages, while the allow covering those pages did not name sitemap.xml. A sitemap.xml line carrying exactly ONE <loc>...</loc>
// is therefore judged under the scope of the repo path its URL names as well as its own: /x/y.html -> x/y.html, /x/ ->
// x/index.html (scheme and host dropped, percent-decoded). An allow whose scope covers that page covers the line (allowedHit);
// a PAGE-scoped deny on that page applies to the line (the scoped pass below). A line with no or several <loc>, or a path with
// "..", is judged as before. Never narrower for a global deny: the strict every-term rule in allowedHit is unchanged, so a term
// in a sitemap URL whose page no allow covers still fails.
const SITEMAP = "sitemap.xml";
// hook c305 (2026-10-12): /sitemap.xml is a <sitemapindex> now and the <loc> lines live in sitemaps/sitemap-N.xml, so
// hook c97's page-scoped reading has to recognise those children as sitemaps too -- otherwise a character id that spells
// a withheld surname reddens the gate from a child file that no allow row can cover (gate 297, exactly). Only this name
// shape, only in that one directory.
const isSitemap = (p) => p === SITEMAP || /^sitemaps\/sitemap-[0-9]+\.xml$/.test(p);
const sitemapPage = (path, text) => {
  if (!isSitemap(path)) return null;
  const locs = text.match(/<loc>[^<]*<\/loc>/g);
  if (!locs || locs.length !== 1) return null;
  let p = locs[0].slice(5, -6).trim().replace(/^[a-z][a-z0-9+.-]*:\/\/[^/]*/i, "").split(/[?#]/)[0];
  try { p = decodeURIComponent(p); } catch { /* keep it as written */ }
  p = p.replace(/^\/+/, "");
  if (p.split("/").includes("..")) return null;
  return p === "" || p.endsWith("/") ? p + "index.html" : p;
};
// A hit line "path:line:text" is allowed when a scoped allow row covers the path and its term is the (only) term on that line.
const allowedHit = (line) => {
  const path = line.split(":")[0];
  const text = line.slice(path.length + 1).replace(/^\d+:/, "");
  const page = sitemapPage(path, text); // hook c97: a sitemap entry is also covered where an allow covers its page
  const azLine = /^(\d+):/.exec(line.slice(path.length + 1)); // hook c280: the hit's line, for an A-Z card anchor
  const azNo = azLine ? parseInt(azLine[1], 10) : null;
  const cover = allowRes.filter((a) => (a.prefixes.some((pfx) => path.startsWith(pfx) || (page !== null && page.startsWith(pfx))) || azCovers(a.cards, path, azNo)
    || recCoversPath(a.recs, path, page)
    // lane ALLOWREC5 (RECVERIFY4 H2): the GLOBAL pass's allow rule judged R3 with the row's own matcher
    // ALONE, while the scoped pass hands recCovers [re, jre]. The strict every-term rule below then
    // accepts a joined takedown form (hook c50) because its term equals the allow's, so a record scope on
    // a takedown term CLEARED the joined form standing OUTSIDE the link (RECVERIFY4 J1/J2) -- the gate
    // disagreeing with itself. Now both matchers' spans must be contained, exactly as the scoped pass has
    // it. Unreachable today (ledger-allow refuses an allow on a takedown term, and no record: part is
    // filed), but the gate carried no guard of its own. The a.recs.length test keeps it free where no
    // record scope exists: recCovers is not even called, as recCoversPath above already requires recs.
    || (a.recs.length > 0 && recCovers(a.recs, path, azNo, text, a.jres.length ? [a.re, ...a.jres] : [a.re]))) && a.re.test(text));   // lane ALLOWREC1: a record scope (lane ALLOWREC2: matchers, not a residue test)
  if (!cover.length) return false;
  // strict: every deny term matching this line must be covered by an allow row
  // hook c72 (lane ALLOW-MISS-7018): compare the TERMS case-insensitively, as every match here is ("iu"). The old test compared
  // String(regex), whose source keeps each row's own casing, so an allow filed in a different case from its deny row never
  // covered it (ledger 14104 vs 3080, thReat news 7018, gate 257). A joined takedown form is covered by an allow of its own term.
  // MEMOISED (lane PRIVSPEED, 2026-10-14): which ledger rows match THIS line's text is a pure function of the text
  // (every d.re is a non-global regex, so .test keeps no state) and the same boilerplate line recurs across thousands of
  // pages, where this filter over every deny row and joined form was 296 s of a 1,483 s run. Same rows in, same rows out.
  return denyOnLine(text).every((d) => cover.some((a) => a.term === d.term.toLowerCase()));
};
const denyOnLineCache = new Map();
const DENY_CACHE_MAX = 4096, DENY_CACHE_LINE_MAX = 4096;
const denyOnLine = (text) => {
  if (text.length > DENY_CACHE_LINE_MAX) return denyResAll.filter((d) => d.re.test(text));
  let v = denyOnLineCache.get(text);
  if (v === undefined) {
    v = denyResAll.filter((d) => d.re.test(text));
    if (denyOnLineCache.size >= DENY_CACHE_MAX) denyOnLineCache.clear();
    denyOnLineCache.set(text, v);
  }
  return v;
};
const sourcesFor = (line) => {
  const hit = [...new Set(denyResAll.filter((d) => d.re.test(line)).map((d) => d.source))];
  return hit.length ? ` [${hit.join(" + ")}]` : "";
};

// ---------- privacy-safe ledger-row tag (2026-09-06, wave-C90-L188) -------
// House rule (a pre-existing leak wave-C90-L166 flagged): stdout/stderr
// from this script must NEVER print ledger term text. Every place that
// used to interpolate a deny/allow term into a console.error/warn/log
// line now cites instead: the ledger ROW NUMBER (1-based line number in
// the ledger file or branch fragment the row came from), the row's
// `class` column, the term's length in characters, and a 6-hex-char
// sha1 prefix of the lowercased term. That is enough to find and verify
// the exact row against the ledger file directly (open the file, jump
// to the line, confirm class/length/hash match) — never enough to
// reconstruct the term from the log alone. File paths and the hit's own
// line number IN THE MUSEUM TREE (not the ledger row) are unchanged.
const shaPrefix = (t) => createHash("sha1").update(String(t).toLowerCase()).digest("hex").slice(0, 6);
const rowTag = (entry) => `ledger-row ${entry.row}${entry.cls ? ` class=${entry.cls}` : ""} len=${entry.term.length} sha1=${shaPrefix(entry.term)}${entry.joined ? " form=joined" : ""}`;
// Redact every ledger term's matched span inside a snippet of MUSEUM
// TREE text (never ledger text) with the literal marker "[term]", so a
// quoted line of surrounding context never carries the term either.
const redactContext = (text) => {
  let out = text;
  for (const d of denyResAll) {
    const re = new RegExp(d.re.source, d.re.flags.includes("g") ? d.re.flags : d.re.flags + "g");
    out = out.replace(re, "[term]");
  }
  return out;
};

// ---------- Aho–Corasick multi-pattern matcher (2026-09-06, wave-C90-L166) -
// wave-C90-L136's patch (see its digest.md §3) fixed the accented-boundary
// bug but left the denyGlobal candidate scan at O(files × terms): one
// `String#includes` call per term per file (~1,800 × ~39,000 ≈ 70M calls),
// measured there at ~6 minutes full-tree — too slow to fold into a gate
// that already runs 15 minutes. This automaton finds candidate hits for
// ALL global terms in ONE left-to-right scan per file — O(file length),
// not O(file length × terms) — by building a single trie over every
// case-folded global term with the standard Aho–Corasick failure-link
// construction (goto + fail + merged output sets), so every position in
// the text is visited exactly once regardless of how many terms exist.
// The boundary/verification step is UNCHANGED from L136's patch: a
// candidate is only ever a report if `wordRe` (the Unicode-aware
// lookaround) also matches on that specific line. The automaton only
// answers "which terms occur as a substring, and on which line" — the
// same question L136's per-file `includes` pre-filter answered, just in
// one pass instead of ~1,800.
class AhoCorasick {
  constructor(patterns) {
    // patterns: array of already-lowercased strings. Indexed by UTF-16
    // code unit throughout (both insert and search), matching the code-unit
    // semantics of String#includes/indexOf — no surrogate-pair mismatch
    // between insertion (which would otherwise iterate by code POINT via
    // `for...of`) and search (which indexes by code unit).
    this.children = [new Map()]; // trie node 0 = root
    this.fail = [0];
    this.output = [[]];          // output[node] = pattern indices ending here (after fail-merge)
    for (let i = 0; i < patterns.length; i++) this.insert(patterns[i], i);
    this.buildFailureLinks();
  }
  insert(pattern, idx) {
    let node = 0;
    for (let i = 0; i < pattern.length; i++) {
      const ch = pattern[i];
      let next = this.children[node].get(ch);
      if (next === undefined) {
        next = this.children.length;
        this.children.push(new Map());
        this.fail.push(0);
        this.output.push([]);
        this.children[node].set(ch, next);
      }
      node = next;
    }
    this.output[node].push(idx);
  }
  buildFailureLinks() {
    const queue = [];
    for (const child of this.children[0].values()) {
      this.fail[child] = 0;
      queue.push(child);
    }
    let qi = 0;
    while (qi < queue.length) {
      const u = queue[qi++];
      for (const [ch, v] of this.children[u]) {
        queue.push(v);
        let f = this.fail[u];
        while (f !== 0 && !this.children[f].has(ch)) f = this.fail[f];
        const cand = this.children[f].get(ch);
        this.fail[v] = (cand !== undefined && cand !== v) ? cand : 0;
        if (this.output[this.fail[v]].length) this.output[v] = this.output[v].concat(this.output[this.fail[v]]);
      }
    }
  }
  // Single left-to-right scan of `lowerText`. Calls `onLine(lineIndex, patternIdxSet)`
  // once per line that has ANY candidate pattern ending on it (0-based line
  // index, counted by '\n' — computed in the SAME pass as the match scan,
  // so this is one true single pass over the text, not a scan plus a
  // separate newline-counting pass).
  scanLines(lowerText, onLine) {
    let node = 0;
    let line = 0;
    let curSet = null; // Set of pattern indices accumulated for the current line
    for (let i = 0; i < lowerText.length; i++) {
      const ch = lowerText[i];
      if (ch === "\n") {
        if (curSet) { onLine(line, curSet); curSet = null; }
        line++;
        node = 0; // a match can't span a line break (no ledger term contains '\n')
        continue;
      }
      while (node !== 0 && !this.children[node].has(ch)) node = this.fail[node];
      const next = this.children[node].get(ch);
      node = next !== undefined ? next : 0;
      const out = this.output[node];
      if (out.length) {
        if (!curSet) curSet = new Set();
        for (const idx of out) curSet.add(idx);
      }
    }
    if (curSet) onLine(line, curSet);
  }
}

// ---------- WRAPPED TERMS (hook c274): the pass's own helpers, unchanged --------------------------------------
// ---------- WRAPPED TERMS (hook c274-privacy-wrapped-terms, lane PRIVACY-WRAPPED-TERMS, 2026-10-11) -------------------
// Every scan above matches a deny term AS WRITTEN, one line at a time: the automaton resets at "\n" ("a match can't span
// a line break"), and the scoped pass tests the term with its own single space. Served Usenet posts are HARD-WRAPPED, so
// lane IIWF-P02 found a 1996 post whose first word ended one line and whose surname began the next, with every scan green
// and privacy-lookup.py reporting no hit. The same hole covers "<br>" between the words, a run of two spaces, a
// non-breaking-space entity and a JSON "\n" escape inside a data/*.json string (the gate reads data/ too).
// THIS PASS closes it, and ADDS ONLY: a deny row of two or more whitespace-separated words is searched again with its
// words joined by a gap of whitespace, &nbsp;-class entities, escaped \n/\r/\t and INLINE tags, where the gap must carry
// at least one real whitespace-like character and is bounded at 40 tokens either side of it. A match whose own text is
// the term as written is skipped -- the passes above already have it -- so nothing here can change an existing line, a
// count or the verdict for a page that was already reported. "AB" fused (the takedown-only joined form) does not match;
// neither does "A said. B", nor a block boundary between the words (</p>, <hr>, <h2>, <td>): those are not a wrap.
// Everything else is the gate's own rule: global rows apply tree-wide, a scoped row only under its own prefixes, a
// same-term scoped allow covering the path carves it out, the memorial exemption already removed its rows upstream,
// a card/roleplay/rp line outside an OOC structure is INFO (never a takedown row), and the term is never printed. No
// context is quoted either: a snippet of a wrapped hit would carry the term, which redactContext cannot mask (it masks
// the as-written form only).
const FLEX_ENT = "&nbsp;|&#160;|&#[xX]0*[aA]0;|\\\\[nrt]";
const FLEX_TAG = "</?(?:strong|nobr|small|span|font|code|big|sup|sub|wbr|em|br|tt|b|i|u|a)(?=[\\s/>])[^<>]{0,160}>";
// ONE deterministic parse of a gap (greedy whitespace, then an entity or inline tag, then whitespace again, bounded).
// This hook's first shape joined bounded TOKENS either side of one mandatory whitespace, and a 5+-word term made that
// exponential -- every way of splitting a whitespace run between the two sides -- which hung a tree-wide scan for ten
// minutes at 100% CPU. There is no such choice here, so the cost stays linear in the gap however long the term.
// hook c386: up to four QUOTE MARKERS directly after the gap's one line break, each followed by up to three
// spaces -- the shape a quoted post wraps a name in ("> ", "&gt; ", ": ", "| ", "JD> "). Markers are allowed
// after the break and NOWHERE else, so "A: B" on one line is still not a wrap; the {0,4} form keeps the old
// no-marker gap as its own first case, so no match this gap already had can change.
const FLEX_QM = "(?:[A-Za-z]{1,3})?(?:&gt;|>)|:|\\|";
// BOX AND TABLE FURNITURE BEFORE THE LINE BREAK (lane BOXNAME1, 2026-12-03; the same rule as
// privacy-lookup.py, the workshop land-check and scripts/ops/land-check.py carry). c386 allowed a
// quote marker directly AFTER the break and nowhere else; an ASCII match-card box closes its line
// with the box's own pipe BEFORE the break, so a name the box sets on two of its lines had
// furniture on both sides of the break and matched neither. A box or table edge -- pipe, plus,
// asterisk, equals, never a dash -- may close the first line, up to three of them, and only when
// a line break follows: "A | B" on one line is still not a wrap.
const FLEX_BOX = "[|+*=#\\u2500-\\u257F]";
// c386 allows a quote marker after the break followed by at most THREE spaces, which is a quoter's
// "> ", not a box: a card box indents its content ten or twenty spaces inside the left-hand pipe.
// So the same bounded edge group stands on BOTH sides of the break.
const FLEX_WSSEG = "(?:"
  // THE BREAK FORM: a box line is a LINE, so each padding run is bounded at 200 and up to six
  // edges may close the line before the break and open the line after it (BOXNAME2 M1, M2).
  + "[^\\S\\n]{0,200}(?:" + FLEX_BOX + "[^\\S\\n]{0,200}){0,6}"
  + "\\n[^\\S\\n]{0,200}(?:(?:" + FLEX_QM + ")[^\\S\\n]{0,3}){0,4}"
  + "(?:" + FLEX_BOX + "[^\\S\\n]{0,200}){0,6}"
  // THE TABLE-ROW FORM (same line, M3): allowed only where the LINE ITSELF is a row -- see the
  // row guard in flexGapOk -- so "A | B" inside a sentence is still not a wrap.
  + "|[^\\S\\n]{0,40}(?:" + FLEX_BOX + "[^\\S\\n]{0,40}){1,6}"
  // THE PLAIN FORM, byte for byte as c274 wrote it.
  + "|[^\\S\\n]{0,40})";
// ONE CELL BOUNDARY of a table row: a closing cell and the next opening cell. By its own shape
// it cannot reach across a "</tr>" into another row, so it is never a block boundary (M3).
const FLEX_CELL = "</t[dh][^<>]{0,40}>[^\\S\\n]{0,200}<t[dh](?=[\\s/>])[^<>]{0,160}>";   // at most ONE line break per gap segment: a wrap, never a blank line; box/table edges may close the line before it and open the line after it
const FLEX_GAP = "(" + FLEX_WSSEG + "(?:(?:" + FLEX_ENT + "|" + FLEX_CELL + "|" + FLEX_TAG + ")" + FLEX_WSSEG + "){0,6})";
// the gap must carry a real whitespace-like character: a space, a newline, an &nbsp; entity, an escaped \n, or a
// <br>/<wbr>. "AB" fused is the takedown-only joined form (hook c50), never a wrap.
const FLEX_WSLIKE = new RegExp("\\s|&nbsp;|&#160;|&#[xX]0*[aA]0;|\\\\[nrt]|</?(?:br|wbr)(?=[\\s/>])[^<>]{0,160}>", "iu");
const flexWords = (t) => t.trim().split(/\s+/).filter(Boolean);
const flexEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const flexRe = (t) => new RegExp(WORD_BEFORE + flexWords(t).map(flexEsc).join(FLEX_GAP) + WORD_AFTER, "giu");
const FLEX_STRIP = new RegExp(FLEX_TAG + "|" + FLEX_ENT + "|" + FLEX_CELL, "giu");
const FLEX_EDGE = new RegExp("[|+*=#\\u2500-\\u257F]", "u");
const FLEX_CELLRE = new RegExp("</t[dh][^<>]{0,40}>", "iu");
// Is the match standing inside a TABLE ROW? -- the line holding it begins and ends, ignoring
// whitespace, with a box or table edge. That is what tells "| A | B |" from "A | B" (BOXNAME2 M3).
const flexRowOk = (m) => {
  const s = m.input === undefined ? "" : m.input, i = m.index === undefined ? 0 : m.index;
  const a = s.lastIndexOf("\n", i === 0 ? 0 : i - 1) + 1;
  const e = s.indexOf("\n", i + m[0].length);
  const ln = s.slice(a, e < 0 ? s.length : e).trim();
  return ln.length >= 2 && FLEX_EDGE.test(ln[0]) && FLEX_EDGE.test(ln[ln.length - 1]);
};
// A gap of box or table EDGES alone joins too (a tight "|A|B|" row), and a gap of one cell
// boundary joins; but a SAME-LINE gap carrying an edge joins only inside a table row.
const flexGapOk = (m) => {
  let row = null;
  for (const g of m.slice(1)) {
    // THE EDGE TEST READS THE PAGE'S OWN BORDER, NOT THE MARKUP THE GAP MAY SPAN: an inline
    // tag carries an "=" in every attribute, and reading that as a box edge cost 87 ordinary
    // wrapped names on the live tree (BOXNAME2, measured 2026-12-04).
    const b = g.replace(FLEX_STRIP, " ");
    if (!(FLEX_WSLIKE.test(g) || FLEX_EDGE.test(b) || FLEX_CELLRE.test(g))) return false;
    if (g.indexOf("\n") < 0 && FLEX_EDGE.test(b)) {
      if (row === null) row = flexRowOk(m);
      if (!row) return false;
    }
  }
  return true;
};
const flexAllow = (t) => allowScoped.filter((a) => a.term.toLowerCase() === t.toLowerCase())
  .flatMap((a) => scopeParts(a.scope));
// ANCHORED MATCHING, never a scan of the whole file per row: a file is tokenised ONCE into letter/digit runs with
// their offsets, and a row's flexible form is tried only AT the offsets of its own first run, with the sticky flag.
// One scan of the text per candidate row is what stalled this lane's first tree-wide scan on
// data/appearances-index.json (62 MB, which the gate reads like any other file) -- the same O(files x terms) trap
// wave-C90-L136 measured at ~6 minutes full-tree.
const RUN_RE = /[\p{L}\p{N}]+/gu;
const flexRuns = (t) => t.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
const flexOff = (t) => { const m = /[\p{L}\p{N}]/u.exec(t); return m ? m.index : 0; };
// hook c297: a term may also START directly after a \n/\r/\t escape (a hard-wrapped post stored in JSON), whose letter
// WORD_BEFORE takes for part of the word. Zero-width, tried after WORD_BEFORE, so every old match is unchanged.
const flexSticky = (t) => new RegExp("(?:" + WORD_BEFORE + "|(?<=\\\\[nrt]))" + flexWords(t).map(flexEsc).join(FLEX_GAP) + WORD_AFTER, "yiu");
const flexEscLead = (s, k) => k >= 2 && s.charCodeAt(k - 2) === 92 && /[nrt]/i.test(s[k - 1]);   // hook c297
  // IN WINDOWS of lines, so the run index stays small whatever the file: data/*.json carries fourteen files of 7-62 MB
  // (appearances-index, shows, characters, matches-index, wanted, documents, ...) which the gate reads like any other.
  // A match spans at most seven lines by construction (one line break per gap segment, six segments), so consecutive
  // windows overlap by twelve and nothing can fall between them; a hit found twice is reported once.
  const WIN_LINES = 400, WIN_OVER = 12;

// ---------- THE ENTITY TABLE AND THE DECODED VIEW (hook c386) -------------------------------------------------------
// An INLINE table: the entities a name, a contact detail or a date can be written with. Anything not here (and any
// numeric form of "<" or ">") is left exactly as the page serves it.
const DEC_ON = process.env.PRIVACY_DECODED !== "0";
const ENT_NAMED = new Map(Object.entries({
  amp: "&", apos: "'", quot: '"', lsquo: "‘", rsquo: "’", sbquo: "‚", ldquo: "“", rdquo: "”",
  bdquo: "„", lsaquo: "‹", rsaquo: "›", laquo: "«", raquo: "»", prime: "′",
  Prime: "″", acute: "´", grave: "`", circ: "ˆ", tilde: "˜", uml: "¨", cedil: "¸",
  macr: "¯", nbsp: " ", ensp: " ", emsp: " ", thinsp: " ", hyphen: "‐", ndash: "–", mdash: "—",
  horbar: "―", minus: "−", hellip: "…", middot: "·", bull: "•", deg: "°",
  ordf: "ª", ordm: "º", iexcl: "¡", iquest: "¿", sect: "§", para: "¶",
  dagger: "†", Dagger: "‡", copy: "©", reg: "®", trade: "™", euro: "€",
  pound: "£", yen: "¥", cent: "¢", curren: "¤", times: "×", divide: "÷",
  frasl: "⁄", sol: "/", commat: "@", lowbar: "_", period: ".", comma: ",", colon: ":", semi: ";", excl: "!",
  quest: "?", num: "#", dollar: "$", percnt: "%", lpar: "(", rpar: ")", lsqb: "[", rsqb: "]", lcub: "{", rcub: "}",
  plus: "+", equals: "=", ast: "*", verbar: "|",
  Agrave: "À", Aacute: "Á", Acirc: "Â", Atilde: "Ã", Auml: "Ä", Aring: "Å",
  AElig: "Æ", Ccedil: "Ç", Egrave: "È", Eacute: "É", Ecirc: "Ê", Euml: "Ë",
  Igrave: "Ì", Iacute: "Í", Icirc: "Î", Iuml: "Ï", ETH: "Ð", Ntilde: "Ñ",
  Ograve: "Ò", Oacute: "Ó", Ocirc: "Ô", Otilde: "Õ", Ouml: "Ö", Oslash: "Ø",
  Ugrave: "Ù", Uacute: "Ú", Ucirc: "Û", Uuml: "Ü", Yacute: "Ý", THORN: "Þ",
  szlig: "ß", agrave: "à", aacute: "á", acirc: "â", atilde: "ã", auml: "ä",
  aring: "å", aelig: "æ", ccedil: "ç", egrave: "è", eacute: "é", ecirc: "ê",
  euml: "ë", igrave: "ì", iacute: "í", icirc: "î", iuml: "ï", eth: "ð",
  ntilde: "ñ", ograve: "ò", oacute: "ó", ocirc: "ô", otilde: "õ", ouml: "ö",
  oslash: "ø", ugrave: "ù", uacute: "ú", ucirc: "û", uuml: "ü", yacute: "ý",
  thorn: "þ", yuml: "ÿ", OElig: "Œ", oelig: "œ", Scaron: "Š", scaron: "š",
  Yuml: "Ÿ", fnof: "ƒ",
}));
const ENT_RE = /&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});/g;
const entSub = (m) => {
  const b = m.slice(1, -1);
  if (b[0] === "#") {
    const cp = b[1] === "x" || b[1] === "X" ? parseInt(b.slice(2), 16) : parseInt(b.slice(1), 10);
    if (!Number.isFinite(cp) || cp === 60 || cp === 62 || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) return m;
    return cp < 32 ? " " : String.fromCodePoint(cp);   // never a line break, never a tag
  }
  const v = ENT_NAMED.get(b);
  return v === undefined ? m : v;   // &lt; and &gt; are not in the table: left as the page serves them
};
const decodeLine = (l) => (l.includes("&") ? l.replace(ENT_RE, entSub) : l);
// The view: the entity-bearing lines with DEC_CTX lines of context either side (a wrapped match spans at most seven
// lines by construction, so a match that touches a decoded line starts inside that window), clusters merged where
// they overlap and separated by ONE sentinel line. The sentinel carries no letter or digit, and it is not one of the
// inline tags a gap may contain, so no match can be fabricated across the join and no pass can report the line.
// lineOf[k] is the page's own 1-based line number of view line k (0 for a sentinel).
const DEC_CTX = 7, DEC_SENTINEL = "<!---->";
function decodedView(text) {
  if (!text.includes("&")) return null;
  const lines = text.split("\n");
  const dec = new Array(lines.length);
  const changed = [];
  for (let i = 0; i < lines.length; i++) {
    const d = decodeLine(lines[i]);
    dec[i] = d;
    if (d !== lines[i]) changed.push(i);
  }
  if (!changed.length) return null;
  const out = [], lineOf = [];
  let ci = 0;
  while (ci < changed.length) {
    const lo = Math.max(0, changed[ci] - DEC_CTX);
    let hi = Math.min(lines.length - 1, changed[ci] + DEC_CTX);
    ci++;
    while (ci < changed.length && changed[ci] - DEC_CTX <= hi + 1) { hi = Math.min(lines.length - 1, changed[ci] + DEC_CTX); ci++; }
    if (out.length) { out.push(DEC_SENTINEL); lineOf.push(0); }
    for (let i = lo; i <= hi; i++) { out.push(dec[i]); lineOf.push(i + 1); }
  }
  return { text: out.join("\n"), lineOf };
}

// ---------- 2 + 3. served-doc scans: the pass's own constants, unchanged -------------------------------------
// ---------- 2 + 3. served-doc scans --------------------------------------
// hook c208 (the Janitor's D480, 2026-10-09: "(a) plain rename"): both wordings count. The marker count is what a
// page's "carries N redactions" row is checked against, so it must not move while the words do; the eight older
// wordings are accepted until the last wave built before D480 has landed.
const MARKER = /\[redacted\s*(?:—|&mdash;)|\[(?:name|detail) withheld\]/g;
const EMAILISH = /([A-Za-z0-9._%+-]+)@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;
const BANGTAIL = /!([A-Za-z0-9._-]{2,})\s*(?:\(.*\))?\s*$/; // a Path: line ending in !login
// Netnews/system accounts are machinery, not people — a prior curation pass
// judged them servable (one doc annotates its own "(netnews admin account)").
const SYSTEM_ACCOUNT = /^(?:usenet(?:usenet)?|news[a-z0-9.]*|nntp|postmaster|daemon|mailer-daemon|notes|ufgate|announce-moderator|root|uucp|gateway|bounce-back|not-for-mail|voting|(?:rec|alt|comp|soc|talk|misc)\.[a-z0-9.-]+)$/i;
// Pseudonymous handles the ledger allows are also servable in headers
// (allowTerms is loaded above, from the ledger and the branch fragment).
const HEADER = /^(?:Path|From|Reply-To|Sender|X-[A-Za-z-]+):/;
const WORDNUM = { one:1, two:2, three:3, four:4, five:5, six:6, seven:7, eight:8, nine:9, ten:10, eleven:11, twelve:12 };
const SERVED_RE = /^promotions\/[^/]+\/(archive|rp)\/.*\.html$/;   // the servedDocs filter, named so one regex serves both

// ---------- 4. THE CONTACT-SHAPE PASS: its own constants (hook c351, lane GATECONTACT, 2026-10-15) ------------
// WARN-ONLY, always. Nothing in this pass can change a count, a verdict or an exit code; it adds stderr lines and a
// summary, and that is all. PRIVACY_CONTACT_SHAPE=0 turns it off (a kill switch, never a widener).
//
// THE GAP IT MEASURES (lane CONTACTFIX, wave-PRIV-CONTACT-MISSES-1015, 2026-10-15). Pass 2 above reads e-mail
// addresses off Usenet HEADER lines and nothing else. Every other contact value on a served page -- a messenger nick
// in a signature block, a 1992 company listing's street address and telephone, an online-service account number --
// reached the gate only if some ledger row already carried it as a term, and for that wave's 68 spans not one row
// existed: none of it was ever going to be a gate red. This pass reads the SHAPE instead of the term, over the same
// served documents, the same text and the same single read the four passes above already do.
//
// WHAT IT NEVER DOES: it never prints a value, a term, a handle, a number or a line of a page's text. A warning is
// the file, the line, the document's own field LABEL, the value's length and the sha1 prefix of its lowercased self
// (infoFp, privacy-lookup.py's own fp) -- enough to find it with privacy-lookup.py and nothing more.
//
// PROMOTION (the lane's finding (F)): a hard failure is a later ruling, after the full-tree census this pass exists
// to produce. PRIVACY_CONTACT_CENSUS=1 adds one tally line of the (B) allowlist's own suppressions, for that census.
const CS_ON = process.env.PRIVACY_CONTACT_SHAPE !== "0";
const CS_CENSUS = process.env.PRIVACY_CONTACT_CENSUS === "1";
// (A) a LABELLED contact field, anywhere on a line -- a label inside an ASCII frame or a quoted block counts, which
// is where every value this wave found stood. The label list is the lane's own, plus the spelling variants.
const CS_LAB_CORE = "e-?mail|mail|aol ?im|aolim|aim|icq|irc|msn|yahoo|yim|messenger|im|telephone|phone|tel|fax|address|p\\.?[ \\t]*o\\.?[ \\t]*box";
// The period online services, whose field value is an ACCOUNT NUMBER (the 1992 PBM list's "CIS:" and "MCI:" lines,
// withheld by the coordinator's ruling of 2026-10-15). These labels warn ONLY on a value carrying a digit, which is
// what keeps them precise -- "Compuserve address: see above" is a non-answer, not an account.
const CS_LAB_SVC = "compuserve|cis|mci ?mail|mci";
const CS_QUAL = "(?:[ \\t]*(?:name|handle|id|nick|number|no|addr|address|account|screen[ \\t]?name)\\b)?";
const CS_FIELD = new RegExp("(?<![a-z0-9])(" + CS_LAB_CORE + "|" + CS_LAB_SVC + ")" + CS_QUAL + "[ \\t]*#?[ \\t]*:", "gi");
// A cheap whole-file gate on the lowercased copy pass 1 already made: a served doc with no contact shape at all
// never reaches the line loop (no second lowercasing, no extra read, no new tree walk).
const CS_PREFILTER = new RegExp("(?<![a-z0-9])(?:" + CS_LAB_CORE + "|" + CS_LAB_SVC + ")(?![a-z])|[0-9]{3}[ .\\-][0-9]{4}", "i");
// A value runs from the label's colon to the first '<' (a tag or a <br>), the first encoded '&lt;', the first run of
// two or more frame characters, or a three-space column break -- the rule the kni-1998 frame taught: "only the value
// between the label and the first run of two or more dashes comes out".
const CS_INLINE = /<\/?(?:strong|nobr|small|span|font|code|big|sup|sub|em|tt|b|i|u|a)(?=[\s/>])[^<>]{0,160}>/gi;
const CS_CUT = /[-=*_~+#]{2,}|\||\t|[ ]{3,}/;   // a frame run, a column pipe, a tab or a three-space column break
const CS_WITHHELD = /\[(?:name|detail) withheld\]|\[redacted/i;
const CS_URLISH = /^(?:https?:|ftp:|mailto:|news:|www\.)|:\/\//i;
const CS_DOTLAB = /[a-z0-9]\.[a-z]{2,}/i;
// (B) THE NON-ANSWER ALLOWLIST. The lane's own typed words -- never read off a page -- plus the three structural
// tests beside them (punctuation only; a URL, which cannot be private, 2026-10-07; multi-word prose carrying no "@",
// no digit and no dot label). On the osw wing's own census these took 59 unwithheld labelled values to 0 warnings.
const CS_NONANSWER = new Set([
  "n a", "na", "n", "none", "non", "nope", "no", "nada", "nil", "nothing", "never", "none yet", "no none",
  "none at this time", "not yet", "not any", "tba", "tbd", "tbc", "pending", "soon", "coming soon", "later",
  "ask", "ask me", "ask me later", "just ask", "pm me", "email me", "e mail me", "message me", "mail me",
  "same", "same as above", "same as the above", "see above", "as above", "ditto", "above", "see below", "below",
  "private", "unlisted", "unknown", "unknown yet", "withheld", "removed", "redacted", "classified", "secret",
  "unavailable", "not available", "not applicable", "none given", "not given", "none listed", "n a none",
  "lol", "i wish", "who knows", "mine", "yes", "maybe", "whatever", "nunya", "none of your business",
]);
const CS_NONANSWER_RE = /^(?:none|n a|no|not|never|nothing|ask|dont|do not|same|see|private|unknown|unlisted|tba|tbd|n\/a)\b/;
// (D) an UNLABELLED postal address run or telephone span. A street line or a PO box line is a CANDIDATE; it warns
// only when a ZIP, a ZIP+4, a UK or Canadian postcode or a "<place>, <ST>" line stands within three lines of it --
// the lane's own reading of what makes a line an address rather than a sentence with a number in it.
const CS_PHONE = /(?<![0-9.\-/])(?:\+?[1-9][0-9]{0,2}[ .\-])?(?:\([0-9]{3}\)[ .\-]?|[0-9]{3}[ .\-])[0-9]{3}[ .\-][0-9]{4}(?![0-9.\-/])/;
const CS_POBOX = /(?<![a-z])p\.?[ \t]*o\.?[ \t]*box[ \t]+[0-9a-z]/i;
const CS_STREET = /(?<![0-9])[0-9]{1,6}[a-z]?[ \t]+(?:[nsew]\.?[ \t]+)?[a-z][a-z'.\-]*(?:[ \t]+[a-z'.\-]+){0,4}[ \t]+(?:street|st|avenue|ave|road|rd|drive|dr|lane|ln|boulevard|blvd|court|ct|circle|cir|place|pl|way|terrace|ter|trail|parkway|pkwy|highway|hwy|route|rte|suite|ste|apartment|apt|unit)\b\.?/i;
const CS_ZIP = /\b[0-9]{5}(?:-[0-9]{4})?\b|\b[a-z]{1,2}[0-9]{1,2}[a-z]?[ \t]*[0-9][a-z]{2}\b|\b[a-z][0-9][a-z][ \t]*[0-9][a-z][0-9]\b/i;
const CS_CITYST = /\b[a-z][a-z.'\- ]{2,30},[ \t]*(?:a[lkzr]|c[aot]|d[ce]|fl|ga|hi|i[adln]|k[sy]|la|m[adeinost]|n[cdehjmvy]|o[hkr]|p[ar]|ri|s[cd]|t[nx]|ut|v[at]|w[aivy])\b\.?/i;
// (C) an UNLABELLED handle standing inside a signature frame or a quoted contact block. PERMANENTLY WARN-ONLY (the
// lane's own finding): one token that carries a digit or handle punctuation, or a bare e-mail address, on a line of
// a block that already speaks contact fields. A plain English word on its own line is not a handle to this pass.
const CS_HANDLEISH = /^[a-z][a-z0-9]*[0-9_.\-][a-z0-9_.\-]*$/i;
// A CONTACT VALUE IS SHORT. A label that is also an ordinary word ("address", "phone", "yahoo", "im") takes
// the rest of the sentence when it stands inside prose; 25 of lane GATECONTACT's first census's 183 rule-A
// warnings were exactly that, 21 of them over 128 characters long. Nothing reachable is this long.
const CS_MAX_VALUE = 64;
// WHAT EACH LABEL'S VALUE MUST LOOK LIKE. The first census's largest false-positive family was 70 pages
// reading "Email: <a single capitalised word>" with no "@" and no mailto anywhere on the line -- a board
// rendering a display name beside an e-mail label, which is not an address and not reachable. An e-mail
// field must carry an address, a phone field a number, an ICQ field a UIN, an online-service field an
// account number, a postal field a number or a comma, and a messenger field ONE handle-shaped token (which
// is what took the 15 `IM: "*emphasis*"` lines of in-fiction roleplay out of the count).
const CS_HANDLE_TOK = /^[A-Za-z0-9][A-Za-z0-9._-]{1,47}$/;
const CS_FAM = (label) => {
  const l = label.replace(/[^a-z]/g, "");
  if (l === "email" || l === "mail") return "mail";
  if (l === "phone" || l === "telephone" || l === "tel" || l === "fax") return "phone";
  if (l === "icq") return "icq";
  if (l === "compuserve" || l === "cis" || l === "mci" || l === "mcimail") return "service";
  if (l === "address" || l === "pobox") return "postal";
  return "handle";   // aim, aolim, msn, yahoo, yim, messenger, im, irc
};
const CS_BLOCK_GAP = 4;       // a field more than four lines below the last starts a new block
const CS_MAX_PER_FILE = 40;   // a bound on one document's warnings, never a rule
const CS_MAX_FIELDS = 600;    // a bound on one document's labelled fields
const csPlain = (s) => s.replace(/<[^<>]{0,400}>/g, " ").replace(/&nbsp;|&#160;/gi, " ")
  .replace(/&lt;/gi, "<").replace(/&gt;/gi, ">").replace(/&quot;/gi, '"')
  .replace(/&#0*39;|&#x0*27;/gi, "'").replace(/&amp;/gi, "&");
// The value, as the rule above cuts it.
function csValue(rest) {
  const r0 = rest.replace(CS_INLINE, "");
  // the GAP between the label's colon and its value is not the value: strip it before looking for the value's end,
  // or a frame's own padding ("IRC:       nick") cuts the value to nothing and the field reads as empty.
  const r = r0.slice(/^[\s:;,.>*_=+-]*/.exec(r0)[0].length);
  let end = r.length;
  const cut = (k) => { if (k >= 0 && k < end) end = k; };
  cut(r.indexOf("<"));
  cut(r.search(/&lt;/i));
  const m = CS_CUT.exec(r);
  if (m) cut(m.index);
  let v = r.slice(0, end);
  v = v.replace(/&nbsp;|&#160;/gi, " ").replace(/&quot;/gi, '"').replace(/&#0*39;|&#x0*27;/gi, "'").replace(/&amp;/gi, "&");
  return v.replace(/^[\s:;,.>|*_=+-]+/, "").replace(/[\s|*_=+~-]+$/, "").trim();
}
// (B) again, as one function: the reason this value is NOT a reachable contact value, or null if it is.
function csAllowed(v, label) {
  if (!v) return "empty";
  if (!/[a-z0-9]/i.test(v)) return "punctuation";
  if (CS_WITHHELD.test(v)) return "withheld";
  if (CS_URLISH.test(v)) return "url";
  if (v.startsWith("#")) return "channel";                       // (E) "#channel" names a place, not a person
  if (allowTerms.includes(v.toLowerCase())) return "ledger-allow";
  // an e-mail value is judged by its LOCAL PART too, exactly as pass 2 judges a header line's: a pseudonymous
  // handle the ledger allows is servable, and a pass that warned on it anyway would be arguing with a ruling.
  {
    const em = v.match(EMAILISH);
    if (em && (allowTerms.includes(em[0].toLowerCase()) || allowTerms.includes(em[1].toLowerCase()))) return "ledger-allow";
  }
  const norm = v.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  if (CS_NONANSWER.has(norm) || CS_NONANSWER_RE.test(norm)) return "non-answer";
  // a bracketed token is a marker or the document's own placeholder, never a value: "[detail withheld]" and
  // "[redacted — ...]" are caught above, and a page that footnotes its redactions ("[2a] ICQ#: [2b]AIM Name:")
  // leaves the next field's marker where this field's value would be.
  if (/^\[[^\]]{0,48}\]$/.test(v)) return "bracketed";
  if (v.length > CS_MAX_VALUE) return "too-long";
  const digits = (v.match(/[0-9]/g) || []).length;
  const fam = CS_FAM(label);
  if (fam === "mail" && !v.includes("@") && !CS_DOTLAB.test(v)) return "not-an-address";
  if (fam === "phone" && digits < 7) return "no-number";
  if (fam === "icq" && digits < 4) return "no-uin";
  if (fam === "service" && digits < 4) return "no-account";
  if (fam === "postal" && digits === 0 && !v.includes(",")) return "not-postal";
  if (fam === "handle" && !CS_HANDLE_TOK.test(v) && !v.includes("@")) return "not-a-handle";
  if (v.split(/\s+/).filter(Boolean).length >= 2 && !v.includes("@") && digits === 0 && !CS_DOTLAB.test(v)) return "prose";
  return null;
}

// ---- PUBFIX1 PUBLISH-SHAPE RULES H, J AND K, EACH A HARD FAILURE (lane PUBFIX1, 2026-12-02; the Janitor's
// ruling of 2026-12-01, "builders read whole and privacy is enforced at publish") -------------------------
// Lane PUBPROOF1 put 80 whole owed items through this check as the ruling's regime serves them: of 105 lines
// carrying a contact detail or an out-of-character real name, the publish side caught 10. Lane HANDSCORE1 then
// scored a builder's own whole read beside it and found the bar met on that sample WITH the three closures
// below, which PUBPROOF1 measured at zero cost (0 fires on an in-character line, 0 on a line the reader keeps):
//   (H) an UNLABELLED e-mail address          -- measured 44 fires, 38 of the through-lines closed, 0 false
//   (J) a PERSONAL HOME PAGE path             -- measured  9 fires,  8 of the through-lines closed, 0 false
//   (K) an unmarked NAME RUN on a credit or staff-label line -- measured 4 fires, 3 closed, 0 false
// They are RED (a hard stop), as rules (A) and (G) are under hook c463. They add NO new matcher family: (H)
// reads EMAILISH, the one address matcher pass 2 and rule (C) already use; (J) reads a URL path, which this
// pass already judges with CS_URLISH; (K) reads ooc-structures.mjs's OWN classifyLines categories -- the
// module the gate already imports and already walks once per file -- never a zone heuristic of this file's.
// WHAT THEY NEVER DO: print a value, a term, a handle, a name or a line of a page's text. A failure line is
// the file, the line, the rule, the shape's own label, the value's LENGTH and the sha1 prefix of its
// lowercased self (infoFp, privacy-lookup.py's own fp) -- enough to find it with privacy-lookup.py, no more.
// They report on their OWN channel (res.p) under their OWN per-file bound, so neither pass's bound can
// swallow the other's lines, and the c351 census's own output is byte-for-byte what it was.
const PF_ON = CS_ON;                 // the pass's own kill switch governs these too; never a widener
// RULE K IS OFF (lane PUBFIX2, 2026-12-02; the coordinator's decision, machinery, logged). K does not
// install: of 60 of its tree fires read against the live cutting reader, 38 are lines the reader KEEPS,
// and 60.2 pct of all 6,224 tree fires are a shape with no small exclusion (lane PUBFIX1's PROOF 2). A
// rule that fires on served fiction would block landing on false stops, which is the backlog the
// Janitor asked to fix. K's code stays here unchanged so that a later lane which proves its redesign
// turns it back on by this ONE line; while it is false, pass 5 never walks rule K's zone at all.
// RULE K IS REDESIGNED AND ON (lanes PUBNAME1 and PUBNAME2, 2026-12-03; the Janitor's rule of 2026-12-01,
// "witting in-character usage of names stands as written; out of character usage, whether witting or not,
// is masked to First L."). PUBFIX2 turned K off because 60.2 pct of its 6,224 tree fires were a shape with
// no small exclusion. PUBNAME1 read a seeded 120-fire sample whole and found the cause, not a shape: the
// run was taken ANYWHERE outside the label spans, so a segment title or a match line above the credit
// fired; and a credit that ALREADY reads as a First L. form with more than one initial ("Given K. D.")
// was not recognised as answered. K now takes its run only AFTER the label, reads the remainder as CREDIT
// SEGMENTS (each of which must itself read as a name), drops the already-First-L. forms, refuses a role or
// status phrase, and refuses a name the museum's own registry carries (a character, alias, unit, title,
// promotion, venue, place, memorial or named public figure is the fiction's own name, and D402 keeps a
// name a person put on their own work). Its zone is the CREDIT zone and the lone staff-label line: the
// masthead zone is in-fiction furniture and is rule K's no longer (PUBNAME2, measured).
// MEASURED on a copy of the served tree: the counts are in the lanes' VERDICTs.
const PF_K_ON = true;
// RULE M IS A REPORT ROW AND NEVER A RED (lane PUBNAME1). It reads the OUT-OF-CHARACTER ATTRIBUTION and
// HANDLER shapes in prose -- the family NAMECUT961 found by hand, which no credit-zone rule can see. Its
// measured precision on a 40-fire read of the served tree is far too low to stop a window (the VERDICT
// gives the number), so every one of its items is written to the publish-shape sweep list and NONE of
// them ever fails a run. A rule that would stop a window on false fires is worse than none.
const PF_M_ON = true;
const PF_MAX_PER_FILE = 40;          // a bound on one document's lines, never a rule (as CS_MAX_PER_FILE is)
// (H) THE REFERENCE CONTEXT. An @-token on one of these lines names an ARTICLE, not a person: a quoted or
// served Usenet header, a References / Message-ID / In-Reply-To line, or the "In article <...>, x wrote:"
// attribution Usenet quoting writes above a quote. The whole line is left to pass 2 and to the builder.
const PF_REF_CTX = /\bin\s+article\b|\bin\s+message\b|\bwrote\s+in\s+message\b|\bin[\s-]?reply[\s-]?to\b|^[\s>|]*(?:references|message-?id|in-reply-to|supersedes|xref|nntp-posting-host|path|newsgroups|followup-to)\s*:/i;
// A MESSAGE ID's OWN LOCAL PART: a generated token ("...$1@", a long leading digit run, the
// "Pine.LNX.3.96.981002" news-software shape). A person's own address does not read so. MEASURED (round 1 of
// this lane, on PUBPROOF1's 80 items): judging this ONLY inside angle brackets left 7 fires standing on lines
// PUBPROOF1 classed message-id furniture -- the served text carries the id with its brackets stripped as often
// as not. Judged on every @-token, those 7 go and all 44 of its contact-email lines stay (44 of 44).
const PF_MSGID_LOCAL = /\$|^[0-9]{4,}|^[A-Za-z][A-Za-z0-9]*(?:\.[A-Za-z0-9]+){2,}\.[0-9]/;
// REDCLEAR960 (2026-12-03, the 20 publish-shape items that held windows 959 and 960 red): TWO
// SHAPES THAT ARE AN ARTICLE'S OWN ID, NOT A PERSON'S ADDRESS, and that PF_REF_CTX and
// PF_MSGID_LOCAL above were already written to leave alone.
//  (1) THE PROVENANCE BLOCK'S OWN GENERATED SOURCE ROW. The museum renders it itself, from the
//      page's data/documents.json sources[] (scripts/fixers/fix-provenance-block.py
//      render_source_row, its {{MSGID}} / {{URL}} templates): the @-token in it is a Usenet
//      Message-ID or the Google Groups url that carries one. 7 of the 8 rule-H items of this red
//      are that row and nothing else (5 of them on pages whose own body addresses are ALREADY
//      withheld). Cutting it is also futile: the fixer re-renders the row on the next preflight
//      and the item returns (lane HCUTV1's F1, 2026-12-02), so the hit can only be cleared where
//      the page is generated FROM -- hook c80's own rule for a generated region.
//  (2) AN @-TOKEN INSIDE A news: ARTICLE URL. A "news:<msgid>" url IS a reference to an article
//      (RFC 1738); the quoting attribution that introduces it ("wrote in message") is PF_REF_CTX's
//      own class and sits on the line ABOVE it where the served text wrapped, and the id's local
//      part carries a '$' outside EMAILISH's own character class, so PF_MSGID_LOCAL never sees it.
// Both are judged per TOKEN or on the generated row's own shape; no page text is read out, no
// value is printed, and nothing else in the pass moves.
const PF_PROV_SRC = /^\s*<dt>Source<\/dt>\s*<dd>/i;     // the generated provenance row, that shape only
const PF_NEWS_AT = /(?:^|[\s(<"'])news:[^\s"'<>]*$/i;     // the bytes before this @ are a news: url body
const PF_EMAIL_G = new RegExp(EMAILISH.source, "gi");   // the same matcher, read line by line
// (J) A PERSONAL PAGE: a '~user' path on any host, or a member path on one of the period's free hosts. The
// host list is the lane's own typed list, never read off a page. A bare host with no path is a site, not a
// personal page, and a fed's own site address is a public address (PUBPROOF1's own reclassification).
const PF_TILDE = /(?:https?:\/\/|www\.)[^\s"'<>()]{0,120}\/~[A-Za-z0-9][A-Za-z0-9._-]*/i;
const PF_FREEHOST = /(?:https?:\/\/|www\.)(?:[a-z0-9-]+\.)*(?:geocities\.(?:com|co\.[a-z]{2})|angelfire\.com|tripod\.(?:com|co\.uk)|fortunecity\.com|homestead\.com|xoom\.com|50megs\.com|freeyellow\.com|crosswinds\.net|freeservers\.com|netfirms\.com|virtualave\.net|cjb\.net|freewebs\.com|webspawner\.com|bizland\.com|hypermart\.net|envy\.nu|f2s\.com|i8\.com|members\.aol\.com|hometown\.aol\.com|users\.aol\.com|members\.tripod\.com)\/[A-Za-z0-9~][^\s"'<>()]{0,120}/i;
// MEASURED (round 1): two of PUBPROOF1's nine personal-page lines carry the member's name as a SUBDOMAIN of a
// free host and no path at all, so a path-only rule cannot see them. The subdomain form is counted under its
// own shape label below, so its cost on the served tree is read separately from the path form's.
const PF_FREESUB = /(?:https?:\/\/|www\.)(?!www\.|members\.|hometown\.|users\.|home\.|pages\.|web\.)[a-z0-9][a-z0-9-]*\.(?:geocities\.com|angelfire\.com|tripod\.com|fortunecity\.com|homestead\.com|50megs\.com|freeyellow\.com|crosswinds\.net|freeservers\.com|netfirms\.com|virtualave\.net|cjb\.net|freewebs\.com|webspawner\.com|bizland\.com|hypermart\.net|envy\.nu|f2s\.com|i8\.com|8m\.com|xoom\.com)(?:\/[^\s"'<>()]{0,120})?/i;
const PF_PAGE_PRE = /\/~|geocities|angelfire|tripod|fortunecity|homestead|xoom\.com|50megs|freeyellow|crosswinds|freeservers|netfirms|virtualave|cjb\.net|freewebs|webspawner|bizland|hypermart|envy\.nu|f2s\.com|i8\.com|members\.aol|hometown\.aol|users\.aol/i;
// (K) THE CREDIT/STAFF LINE and its NAME RUN. The zone is classifyLines's own "credit" and "masthead"
// categories (a masthead line is only one when the page carries MASTHEAD_MIN_HITS of them -- that module's
// own rule, unchanged). The LABEL's own span is cut with the same patterns that classed the line, so a label
// word is never read as the name; what is left must be one to four capitalised words, each of two or more
// letters, or a capitalised word and an initial. A line that already carries a redaction marker or a First
// L. span has been answered and is not a failure.
// MEASURED (round 1, PUBPROOF1's four credit candidates): taking the name run only AFTER the label's end left
// two of the three closable lines standing -- on one the name stands BEFORE the credit phrase ("<name>'s card,
// written by ..."), and on the other the page carries ONE staff-label line, which classifyLines withholds under
// its own MASTHEAD_MIN_HITS rule. So the run is taken anywhere on the line OUTSIDE every label span (a label
// word can then never be read as the name), and a lone staff-label line is judged by MASTHEAD_ROLE_SOURCE
// itself -- the same pattern, the same module, not a zone of this file's invention.
const PF_FIRSTL_SPAN = /<span class="name-shortened">/;
const PF_NAME_RUN_G = /(?<![A-Za-z'’-])[A-Z][a-z][A-Za-z'’-]*(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]*)){0,3}/g;
const PF_CREDIT_CATS = new Set(["credit", "masthead"]);
const PF_LABEL_RES = LINE_PATTERNS.filter((p) => p.category === "credit").map((p) => new RegExp(p.source, p.flags))
  .concat([new RegExp(MASTHEAD_ROLE_SOURCE, MASTHEAD_ROLE_FLAGS)]);
const PF_STAFF_RE = new RegExp(MASTHEAD_ROLE_SOURCE, MASTHEAD_ROLE_FLAGS);
// EVERY LABEL SPAN the credit/staff patterns put on this line (non-global patterns: one span each, from 0).
// LESS ITS LAST CHARACTER: ooc-structures' near-miss credit pattern ends in C225_SPAN and the masthead-role
// pattern in "\s*:\s*\S", so each match deliberately reaches ONE character INTO the name it introduces. Left
// whole, that one character makes the name overlap its own label and the run reads as part of the label (round
// 1 of this lane: one of PUBPROOF1's four credit lines was lost exactly so). A one-character label tail can
// never be a name run of its own (a run needs a capital and a lower-case letter), so nothing else moves.
function pfLabelSpans(p) {
  const out = [];
  for (const re of PF_LABEL_RES) {
    const m = re.exec(p);
    if (m) out.push([m.index, Math.max(m.index, m.index + m[0].length - 1)]);
  }
  return out;
}
// the first capitalised name run that overlaps NO label span, or null
function pfNameRunOutside(p, spans) {
  PF_NAME_RUN_G.lastIndex = 0;
  for (let m; (m = PF_NAME_RUN_G.exec(p)) !== null; ) {
    const a = m.index, b = a + m[0].length;
    let inLabel = false;
    for (const s of spans) if (a < s[1] && b > s[0]) { inLabel = true; break; }
    if (!inLabel) return m[0].trim();
  }
  return null;
}
const PF_CREDIT_PRE = /written|booked|writer|credit|president|commissioner|owner|booker|manager|webmaster|editor|director|ceo|\bgm\b/i;
// ---- the closures on rule K, each one measured on a copy of the served tree -------------------------
// (1) A FULL NAME. A single capitalised word is a ring name as often as a person ("Painkiller: Owner"),
//     and the live run matcher accepted one. A failure needs two or more tokens, or a token and an
//     initial -- the shape a real name takes on a credit line. Two forms are accepted: the plain one and
//     one carrying a lower-case particle (PUBNAMEV1's v06, measured at 0 added fires on the served tree).
//     AN ALL-CAPITALS CREDIT (its v03) IS NOT CLOSED, and the reason is a number: it adds 6 fires on the
//     served tree and ALL SIX were read false (a joke credit, an ASCII banner, a character name, a
//     kayfabe office, a handle, and the museum's own page-title furniture). A closure that buys 6 false
//     reds and no real name costs more than it catches.
const PF_FULLNAME = /^[A-Z][a-z][A-Za-z'’-]+(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))+$/;
const PF_FULLNAME_PART = /^[A-Z][a-z][A-Za-z'’-]+(?:[ \t]+(?:van|von|de|del|della|der|den|di|du|da|la|le|los|st|mac|mc|ter|ten|al|[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))*[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+)$/;
// (2) ALREADY A FIRST L. FORM IN THE TEXT. "Given S." and "Given K. D." are what the First L. pass itself
//     writes; a credit that already reads so has been answered, span or no span (many served pages carry
//     the form as plain text from the source, with no name-shortened span to find).
const PF_FIRSTL_TXT = /^[A-Z][a-z][A-Za-z'’-]+(?:[ \t]+[A-Z]\.)+$/;
// (3) THE CREDIT'S REMAINDER IS READ AS CREDIT SEGMENTS (lane PUBNAME2; PUBNAME1 tested the WHOLE
//     remainder for prose words, which dropped every credit naming two writers joined by "and", every
//     credit with a thanks clause, and every given name that is itself a function word -- PUBNAMEV1's
//     v01, v02, v04). After the label the remainder is split on the separators a credit list uses; a
//     SEGMENT fails only if it reads as a name ON ITS OWN: at most four words, no leading article or
//     pronoun, not a role or status phrase, not an already-First-L. form, not a registry name. A line of
//     dialogue or narration that merely carries a credit word has no such segment, so it is not rule K's.
const PF_CREDIT_MAXW = 12;              // a credit line is short; past this the line is prose
const PF_SEG_MAXW = 4;                  // a name is at most four words ("Given M. Family Jr")
const PF_SEG_SPLIT = /\s*(?:,|;|&|\/|\||•|\band\b|\bwith\b)\s*/i;
const PF_SEG_LEAD = /^(?:thanks\s+to|credits?\s+to|courtesy\s+of|by|from)\s+/i;
const PF_SEG_TRIM = /^[\s:>\-–—*_=+."'`(\[]+|[\s:>\-–—*_=+."'`)\]!?]+$/g;
const PF_SEG_STOP = /^(?:the|a|an|our|your|his|her|their|my|all|both|various|some|every|no|not|this|that|these|those)\b/i;
// the label span deliberately reaches ONE character into what follows (pfLabelSpans's own note). On a
// WRITER credit that character is the label's own last letter ("...written by" -> "y Given Family"); on a
// role label it is the first letter of what follows ("Owner: Painkiller" -> "Painkiller"). A lower-case
// fragment standing before a non-letter is the first case, and only then is it dropped.
const PF_SEG_HEAD = /^[a-z'’-]+(?=[^A-Za-z]|$)/;
// (4) A ROLE OR STATUS PHRASE IS NOT A NAME. "Match Writer: Position Available", "GM: Computer
//     Moderated", "WRITER: Switch Writer" all read as a two-word capitalised name and none of them is one.
const PF_ROLEISH = /\b(?:position|available|computer|human|moderated|assisted|staff|writer|writers|booker|bookers|management|committee|team|crew|board|hiring|wanted|needed|unknown|anonymous|various|multiple|pending|vacant|tba|tbd|none|open|yourself|everyone|nobody|myself|switch|rotating|shared|guest)\b/i;
// (5) THE MUSEUM'S OWN REGISTRY. A name the record carries as a character, an alias, a unit, a title, a
//     promotion, a venue, a place, a memorial or a named public figure is the fiction's own name or a
//     name the museum prints on purpose. The set is built ONCE in the main thread from the register the
//     gate already sits beside and handed to each worker; it is never read off a page, and no privacy
//     file is touched. If the register cannot be read, PF_KNOWN_OK goes false and rule K REPORTS instead
//     of failing (a rule that reds because a data file is missing would stop every window).
const PF_KNOWN = new Set();
const PF_KNOWN_OK = { ok: false };
const PF_NAME_FILES = [
  ["characters.json", "characters", ["name"], ["aliases", "also_known_as", "alt_names", "nicknames", "ring_names"]],
  ["units.json", "units", ["name", "display", "short_name"], []],
  ["titles.json", "titles", ["name", "title"], []],
  ["promotions.json", "promotions", ["name", "display", "short_name"], []],
  ["external-figures.json", "external_figures", ["name", "display"], []],
  ["memorials.json", "memorials", ["name", "display"], []],
  ["venues.json", "venues", ["name", "display", "city"], []],
  ["places.json", "places", ["name", "display", "city"], []],
];
function pfAddName(v) {
  if (typeof v !== "string") return;
  const s = v.replace(/\s+/g, " ").trim();
  if (s.length < 3 || s.length > 80) return;
  PF_KNOWN.add(s.toLowerCase());
}
function pfLoadNames() {
  try {
    for (const [file, key, fields, listFields] of PF_NAME_FILES) {
      const p = join(SCRIPT_ROOT, "data", file);
      if (!existsSync(p)) continue;
      const d = JSON.parse(readFileSync(p, "utf8"));
      const rows = Array.isArray(d) ? d : (d[key] || []);
      for (const r of rows) {
        if (typeof r === "string") { pfAddName(r); continue; }
        if (!r || typeof r !== "object") continue;
        for (const f of fields) pfAddName(r[f]);
        for (const f of listFields) {
          const v = r[f];
          if (Array.isArray(v)) for (const x of v) pfAddName(typeof x === "string" ? x : (x && x.name));
          else if (typeof v === "string") pfAddName(v);
        }
      }
    }
    const ap = join(SCRIPT_ROOT, "data", "aliases.json");
    if (existsSync(ap)) {
      const d = JSON.parse(readFileSync(ap, "utf8"));
      for (const r of (Array.isArray(d) ? d : (d.aliases || []))) {
        if (r && typeof r === "object") { pfAddName(r.from); pfAddName(r.to); }
      }
    }
    PF_KNOWN_OK.ok = PF_KNOWN.size > 1000;   // a register that small is a register that did not load
  } catch {
    PF_KNOWN_OK.ok = false;
  }
  return PF_KNOWN.size;
}
// an unknown name, in any of the three accepted forms: rule K's own test
function pfUnknownCreditName(seg) {
  if (!seg) return null;
  const s = seg.replace(PF_SEG_TRIM, "").replace(PF_SEG_LEAD, "").replace(/\s+/g, " ").trim();
  if (!s || s.split(" ").length > PF_SEG_MAXW) return null;
  if (PF_SEG_STOP.test(s) || PF_ROLEISH.test(s) || PF_FIRSTL_TXT.test(s)) return null;
  if (!(PF_FULLNAME.test(s) || PF_FULLNAME_PART.test(s))) return null;
  return PF_KNOWN.has(s.toLowerCase()) ? null : s;
}
// an unknown FULL name in prose: rule M's own test (the plain form only -- M reads sentences, not labels)
function pfUnknownFullName(run) {
  if (!run || !PF_FULLNAME.test(run)) return false;
  if (PF_FIRSTL_TXT.test(run)) return false;
  if (PF_ROLEISH.test(run)) return false;
  return !PF_KNOWN.has(run.toLowerCase());
}
// the END of the LAST label span on the line, less its one-character reach into the name (pfLabelSpans's
// own note), or -1 when no label is legible
function pfLabelEnd(p) {
  let end = -1;
  for (const s of pfLabelSpans(p)) if (s[1] > end) end = s[1];
  return end;
}
// EVERY unknown name standing in a credit SEGMENT after the label, in the line's own order, deduped
// by its lower-case form (lane PUBNAME3, reader PUBNAMEV2's D-A). This used to return the FIRST one
// only and rule K wrote ONE row per line: a receipted page-scoped PF_EXCLUDE on that first name's
// fingerprint -- the answer PUBNAME2's VERDICT gives for K's largest false family, a writer HANDLE --
// then silenced every later writer on the SAME line, a real out-of-character name among them. A
// receipt for one writer may never hide another, so each unknown segment gets its own row, its own
// fingerprint and its own receipt.
function pfNameRunsAfterLabel(p) {
  const end = pfLabelEnd(p);
  if (end < 0) return [];
  const after = p.slice(end).replace(PF_SEG_HEAD, "");
  if (after.trim().split(/\s+/).filter(Boolean).length > PF_CREDIT_MAXW) return [];
  const out = [], seen = new Set();
  for (const seg of after.split(PF_SEG_SPLIT)) {
    const run = pfUnknownCreditName(seg);
    if (!run) continue;
    const k = run.toLowerCase();
    if (seen.has(k)) continue;          // one name twice on one line is one receipt, not two
    seen.add(k);
    out.push(run);
  }
  return out;
}
// ---- RULE M's shapes: an out-of-character ATTRIBUTION or HANDLER sentence ----------------------------
// (M1) "<verb> by <NAME>", "credit to / thanks to / courtesy of <NAME>" -- the parenthetical attribution
//      NAMECUT961 found ("... originated by <NAME>)").
// (M2) "<NAME>'s character / handler / gimmick / persona", "a <NAME> character", "handled/played by
//      <NAME>", "<NAME> as a handler/fedhead/booker/writer" -- the handler sentence it found beside it.
const PF_M_PATTERNS = [
  ["M1", /\b(?:originated|created|started|written|authored|invented|founded|booked|run|owned|posted|typed|designed|drawn|maintained|compiled|edited|submitted|adapted)\s+by\s+((?:[A-Z][a-z][A-Za-z'’-]+)(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))+)/g],
  ["M1", /\b(?:credit(?:s)?\s+(?:to|goes\s+to)|thanks\s+to|courtesy\s+of|hat\s+tip\s+to|props\s+to)\s+((?:[A-Z][a-z][A-Za-z'’-]+)(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))+)/g],
  ["M2", /\b((?:[A-Z][a-z][A-Za-z'’-]+)(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))+)(?:'s|’s)?\s+(?:character|characters|handler|gimmick|persona)\b/g],
  ["M2", /\b(?:a|an|the)\s+((?:[A-Z][a-z][A-Za-z'’-]+)(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))+)\s+(?:character|gimmick|persona)\b/g],
  ["M2", /\b(?:handler|handled|played|controlled|portrayed)\s+(?:by\s+)?((?:[A-Z][a-z][A-Za-z'’-]+)(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))+)\s*(?:,|\(|$|\.)/g],
  ["M2", /\b((?:[A-Z][a-z][A-Za-z'’-]+)(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z][A-Za-z'’-]+))+)\s+(?:as|is)\s+a\s+(?:handler|fedhead|booker|writer)\b/g],
];
// the PLAIN line's prefilter, and the RAW line's. The raw one is deliberately looser (lane PUBNAME2): the
// name of an attribution often stands inside a link or behind an &nbsp; ("originated by <a ...>Name"), and
// a prefilter asking for "by <capital>" on the RAW bytes never saw those lines at all (PUBNAMEV1's D3,
// v07, v08). The plain-line prefilter below is unchanged, so no line is reported that was not before.
const PF_M_PRE = /\bby\s+[A-Z]|character|gimmick|persona|handler|handled|credit|thanks to|courtesy of/i;
const PF_M_PRE_RAW = /\bby\b|character|gimmick|persona|handler|handled|credit|thanks to|courtesy of/i;
// WHAT EACH RULE IS, for the failure line (term-free, like c463's own).
const PF_WHAT = { H: "an unlabelled e-mail address", J: "a personal home-page path", K: "an unmarked full name on a credit or staff-label line", M: "an out-of-character attribution or handler name in prose (report only)" };
// THE FALSE POSITIVES, PAGE-SCOPED, receipted, exactly as C463_EXCLUDE is keyed and for the same reason:
// {page}::{rule}::{fp of the value} -- no line number, so an unrelated edit to the page keeps the entry, and
// a DIFFERENT value under the same rule on the same page still fails.
const PF_EXCLUDE = new Map([
  // ---- lane JSWEEP8 (2026-12-02): TIER 3 of the FED-OWN class of the standing rule-J
  // backlog -- the values JSWEEP1 had called PERSONAL and lanes JSWEEP4/5/6 then READ, one by
  // one, in page context, as corrected by the fresh reader JSWEEPV4: FED-OWN 505, PERSONAL 241,
  // SUB-PAGE 35 of 781.
  // It is added ON TOP of tier 1 (875 keys) and, where it stands, tier 2 (811): the installer
  // refuses unless the live map holds exactly tier 1 alone or tiers 1 and 2, and nothing else,
  // and unless the live file is one of the two base md5s this lane proved on copies.
  // Key: {served document}::J::{fp of the value}, the shape PF_EXCLUDE already uses.
  // THE RULE SERVED: a federation's own published site address is the fed's record, not a
  // person's home page (D544/D545; RED956 verdict 4(a)).
  // WHAT TIER 3 IS CUT FROM, as against tiers 1 and 2: tier 1 is registry-proved and tier 2
  //   rests on the account segment carrying the wing's own token. Tier 3 rests on NO rule: every
  //   one of its values was read in its page context and classed on the document's own words
  //   (a Site:/Website:/Join: row, a recruitment or re-opening line, a show masthead or
  //   copyright line, a fed-directory or Top-1000 row, a hobby-FAQ row, a fed sig block, or the
  //   account segment being the fed's own name). Doubt after reading went to PERSONAL.
  // THE JSWEEPV4 FIX (why this is 668 keys, not JSWEEP7's 700): two fps are used two ways, and
  //   on the per-document reading they are PERSONAL -- one tilde account root read FED-OWN off a
  //   single 1996 join line but printed as a character's page in handler signatures elsewhere,
  //   and one group sub-page on a third person's account with no fed, league or hobby evidence.
  //   A tilde-root FED value is judged per document, not per value. Both fps moved to PERSONAL
  //   (their 4 + 28 = 32 keys are gone), and HCUTJV2 found the same two cut by ruling.
  // NO KEY FOR A PERSONAL VALUE: the 241 PERSONAL-FINAL values (232 read personal + the 9
  //   read-and-doubtful UNSURE, which the coordinator ruled go with PERSONAL) take no key here,
  //   and no fp stands in both lists (checked: 0 of 668).
  // SUB-PAGE, the tilde defect JSWEEP4 named and JSWEEP5/6 measured: PF_TILDE stops at the
  //   account ROOT, so for 35 values the keyed value is a person-shaped account root while the
  //   fed's tie is one level down. Each such value is keyed ONLY on a document where the address
  //   ACTUALLY PRINTED at the occurrence is that fed sub-page itself -- 71 documents qualify, 26
  //   where the root or another page under it is printed STAY FLAGGED.
  // DROP GUARDS carried over from tiers 1 and 2: no key on a line that carries a SECOND distinct
  //   J value (the gate reports only the first match per line, so excusing the first would hide
  //   the second from every sweep for good), and none whose value stands within two lines of a
  //   first-person self-address cue. 39 candidate keys went that way; a dropped key costs a
  //   later read or a correction wave and exposes no one. One of them is the fp HCUTJV2 named as
  //   the same address as a listed cut-list value with rule J's trailing stop: tier 3 carries no
  //   key for either reading of it.
  // MEASURED: 668 keys, 743 items, 581 served documents, 530 distinct values, 0 overlap with
  //   tier 1 or tier 2. 9 FED-OWN and 1 SUB-PAGE value end with no key at all.
  // THIS NARROWS WHAT THE PUBLISH CHECK BLOCKS, so it needs a fresh reader and then the
  //   Janitor's ! line (12-02, the privacy-check install note). Staged, not cleared.
  // THIS FILE: tier 3, 668 entries.
  ["promotions/international-allied-wrestling-federation-1997/archive/charter-and-heat-wave-card-1997-07-15.html::J::002565fb", 1],
  ["promotions/cwo/archive/cwo-looking-for-new-handlers-2001-05-22.html::J::0066c8be", 1],
  ["promotions/cwo/archive/cwo-inferno-ppv-announcement-2002-07-02.html::J::006bc995", 1],
  ["promotions/icwa-feb-2001/archive/icwa-is-back-2001-12-15.html::J::0089a001", 1],
  ["promotions/tnm-homepage/archive/tnm-board-xhw-is-underconstruction-but-still-needs-members-2002-03-17.html::J::013923b6", 1],
  ["promotions/rspw/archive/rspw-frequently-unasked-questions-2000-10-01.html::J::01858b2b", 1],
  ["promotions/ccw-carolina-2002/archive/ccw-carolina-e-fed-starting-2002-11-20.html::J::01ad7471", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-next-revolution-wrestling-organization-2000-09-18.html::J::0264f91d", 1],
  ["promotions/iga-2003/archive/iga-grapplefest-iii-pointer-2004-05-02.html::J::0291adb8", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-time-warp-wrestling-alliance-2000-09-18.html::J::033c95cb", 1],
  ["promotions/rspwf/archive/fed-directory-frontier-x.html::J::040ffe8d", 1],
  ["promotions/rdw-real-deal-2001/archive/rdw-real-deal-2001-accepting-new-talent-2001-11-10.html::J::0411895e", 1],
  ["promotions/iwf-netomia-2000/archive/iwf-netomia-broken-hearts-2001-02-09.html::J::0483b1fb", 1],
  ["promotions/jtf-squaretable/archive/nbwp-live-from-the-legion-2007-10-11.html::J::04abcfd9", 1],
  ["promotions/iew-frenzy-2000/archive/iew-reopening-2000-06-20-2000-06-20.html::J::0586a5fb", 1],
  ["promotions/ow-outlaw-2002/archive/ow-outlaw-2002-update-2002-05-13.html::J::05ba78e2", 1],
  ["promotions/twa-total-2001/archive/twa-total-2001-looking-for-hardkore-wrestlers-2001-12-31.html::J::0715b018", 1],
  ["promotions/world-wrestling-carnage/archive/debut-title-match-1997-09-13.html::J::09cd04bd", 1],
  ["promotions/cwo/rp/tuesday-night-fever-9-16-97-hour-1.html::J::0ae6be09", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-pro-wrestling-dynasty-2000-09-18.html::J::0c50ff4a", 1],
  ["promotions/cwo/rp/cwo-tuesday-night-fever-1996-11-13.html::J::0c546759", 1],
  ["promotions/wwwa-2001/archive/wwwa-2001-check-out-the-wwwa-2001-03-02.html::J::0c6695d7", 1],
  ["promotions/gcw-xoom-1997/archive/gcw-from-the-core-2-1998-01-11.html::J::0c97c169", 1],
  ["promotions/gcw-xoom-1997/archive/gcw-superfights-3-1998-01-31.html::J::0c97c169", 1],
  ["promotions/gcw-xoom-1997/archive/gcw-superfights-5-1998-02-14.html::J::0c97c169", 1],
  ["promotions/fwlnet/archive/fwlnet-sims-review-aws-2-2000-05-28.html::J::0ca609fb", 1],
  ["promotions/spw-shootfire-2006/archive/shootfire-conquest-2006-02-14.html::J::0d10dc3b", 1],
  ["promotions/acw-atlantic-coast-2001/archive/acw-atlantic-coast-notices-2001-07-12.html::J::0d690a68", 1],
  ["promotions/rspwf/archive/upw-1997-04-28.html::J::0e4fd4fa", 1],
  ["promotions/fwlnet/archive/fwlnet-general-fed-2001-04-10.html::J::0eced06b", 1],
  ["promotions/niwf-1998/archive/niwf-newest-fed-on-the-scene.html::J::0f9140d3", 1],
  ["promotions/gwl-may-2002/archive/gwl-may-2002-are-you-good-enough-2002-05-16.html::J::0ffd6bfc", 1],
  ["promotions/ifw-1997-uk/archive/been-renewed-completely-1997-04-05.html::J::105e1d53", 1],
  ["promotions/uea/archive/uea-ucw-tribute.html::J::1103c657", 1],
  ["promotions/ttwf-2000/archive/ttwf-2000-12-06.html::J::113f1132", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::11a546e6", 1],
  ["promotions/cwo/rp/tuesday-night-fever-9-23-97-hour-1.html::J::12032f6e", 1],
  ["promotions/wow-daily-2000/archive/wow-daily-2000-10-21.html::J::12078c04", 1],
  ["promotions/naw-1998/archive/naw-monday-night-distress-1998-02-23.html::J::12591bcc", 1],
  ["promotions/iloc-1996/archive/iloc-1996-wednesday-turbo-1996-06-05.html::J::13257e4b", 1],
  ["promotions/icwa-feb-2001/archive/icwa-is-back-2002-04-18.html::J::13c49331", 1],
  ["promotions/uff-2000/archive/saturday-night-rage-2000-03-20.html::J::1480c73f", 1],
  ["promotions/icpw-1999/archive/icpw-get-in-the-ring-1999-12-20.html::J::162512d1", 1],
  ["promotions/mcw-malacian-2000/archive/mcw-fantasy-wrestling-at-its-best-2000-09-17.html::J::1625a4db", 1],
  ["promotions/bjwc-2000/archive/the-bjwc-goes-intrafed-2000-06-14.html::J::165c9db0", 1],
  ["promotions/crw-1996/archive/crw-cyberrealm-wrestling-1997-02-18.html::J::17f93884", 1],
  ["promotions/united-extreme-wrestling-2000/archive/united-extreme-wrestling-welcome-2000-05-01.html::J::1972f841", 1],
  ["promotions/ngw-slam-2002/archive/ngw-thursday-night-slam-2002-12-28.html::J::19791e1e", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-international-championship-wrestling-2001-02-15.html::J::1adda9a3", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-south-atlantic-wrestling-2001-02-10.html::J::1b24e36c", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-west-coast-wrestling-2000-09-18.html::J::1b9f03a2", 1],
  ["promotions/cwo/archive/cwo-fever-announcement-2002-04-27.html::J::1ba0e279", 1],
  ["promotions/lli-1999/archive/lli-founding-1999-01-05.html::J::1d675ac7", 1],
  ["promotions/uwf-slam-1999/archive/championship-mania-1999-06-27.html::J::1dec43f1", 1],
  ["promotions/uwf-slam-1999/archive/uwf-slam-summer-scorcher-report-1999-07-28.html::J::1dec43f1", 1],
  ["promotions/fire-and-ice-2001/archive/fire-and-ice-2001-spots-still-open-2001-11-14.html::J::1e4035b7", 1],
  ["promotions/fire-and-ice-2001/archive/fire-and-ice-2001-still-taking-aps-2001-11-24.html::J::1e4035b7", 1],
  ["promotions/ucw-pelham-2000/archive/ucw-pelham-2000-magic-city-mayhem-2001-03-17.html::J::1ea54197", 1],
  ["promotions/rwf-redemption-2000/archive/rwf-lookin-for-new-players-2000-02-05.html::J::1ecb3cf2", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::1f54cde5", 1],
  ["promotions/emwo/archive/inside-the-emwo-3-1998-06-15.html::J::210b412f", 1],
  ["promotions/emwo/archive/saturday-night-live-hour-2-part-2-1998-06-15.html::J::210b412f", 1],
  ["promotions/usx/archive/usx-handbook-1999-01-03.html::J::2128c9f5", 1],
  ["promotions/mwf-2000/archive/mwf-reopening-2000-04-20.html::J::2158a780", 1],
  ["promotions/gcwf-1997-a/archive/the-gcwf-inaugural-brawl.html::J::22f3a874", 1],
  ["promotions/iwa-copresidents-1996/archive/iwa-copresidents-1996-new-iwa-launch-1996-11-13.html::J::23ff3218", 1],
  ["promotions/cpw-1999/archive/cpw-1999-livewire-1999-01-28.html::J::244d9323", 1],
  ["promotions/mecw-main-event-2001/archive/mecw-main-event-2001-new-hardcore-champ-tv-champ-tbd-2001-05-07.html::J::24ba43e0", 1],
  ["promotions/swl-1997b/archive/swl-friday-night-raw-1998-02-20.html::J::25189fbe", 1],
  ["promotions/swl-1997b/archive/swl-presidents-club-6-1997-11-05.html::J::25189fbe", 1],
  ["promotions/swl-1997b/archive/swl-sharp-turn-1998-02-28.html::J::25189fbe", 1],
  ["promotions/uwc-conference-1997/archive/unity-of-feds-1997-12-19.html::J::25189fbe", 1],
  ["promotions/cwo/archive/cwo-fever-2006-04-15.html::J::2670bf5c", 1],
  ["promotions/gcw-apr-2001/archive/gcw-apr-2001-aw-gcw-2001-04-21.html::J::26931905", 1],
  ["promotions/cwo/archive/cwo-report-1996-12-07.html::J::26b3f331", 1],
  ["promotions/sxw-2000/archive/sxw-now-hiring-for-the-new-year-2000-12-24.html::J::270a07b0", 1],
  ["promotions/hcw-hardcore-1997/archive/hcw-name-dispute-1997.html::J::27953f0a", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::285f586d", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::28bfe17d", 1],
  ["promotions/cwo/archive/cwo-hard-knox-announcement-2002-07-13.html::J::292d1933", 1],
  ["promotions/tnm-homepage/archive/tnm-board-new-circuit-2001-10-13.html::J::296dbcf1", 1],
  ["promotions/ufw-1997/archive/ufw-an-old-fed-looking-for-some-new-members.html::J::2b64665c", 1],
  ["promotions/elw-1997/archive/elw-join-the-elw-1997-07-12.html::J::2bd2c8c4", 1],
  ["promotions/iwc-international-2000/archive/armageddon-critique-2000-10-15.html::J::2bdf4e96", 1],
  ["promotions/rspwf/archive/classified-057-gewa-launch-date-set.html::J::2cf801c1", 1],
  ["promotions/nwa-north-american-2001/archive/nwa-north-american-2001-meltdown-links-2001-06-21.html::J::2d00b51c", 1],
  ["promotions/gdwa/archive/hot-links.html::J::2dd80730", 1],
  ["promotions/wfwa-2002/archive/ewc-handbook-wfwa-england-2002-02-26.html::J::2e46e0a5", 1],
  ["promotions/bjwc-2000/archive/two-matches-for-the-psw-2000-06-04.html::J::2e559a0b", 1],
  ["promotions/total-pro-wrestling-2006/archive/tpw-week4a-2006-05-07.html::J::2f49deb7", 1],
  ["promotions/ewc-english-2000/archive/ewc-handbook-2001-07-29.html::J::2f69bcc9", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::3071042e", 1],
  ["promotions/machoking-championship-wrestling/archive/machoking-championship-wrestling.html::J::314b07bb", 1],
  ["promotions/cwo/archive/cwo-fever-announcement-2002-07-07.html::J::31743385", 1],
  ["promotions/niwf-1998/archive/niwf-2002-attention-free-agents-2002-06-15.html::J::324b8178", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-extreme-pro-wrestling-online-2000-09-18.html::J::32d7aac7", 1],
  ["promotions/neojapan-puroresu-1999/archive/neojapan-puroresu-1999-handbook-3-0-1999-12-15.html::J::3303a61a", 1],
  ["promotions/ewf-wrestleweb-1997/archive/the-best-e-fed-around-1997-12-18.html::J::3399bac8", 1],
  ["promotions/rspwf/archive/fed-directory-elite-wrestling-alliance.html::J::33b032c2", 1],
  ["promotions/iaw-1999/archive/iaw-first-revolution-results-1999-10-31.html::J::3446a1f1", 1],
  ["promotions/rspwf/archive/do-i-regret-the-open-flash-system-1997-05-19.html::J::345dc4a2", 1],
  ["promotions/towl/archive/join-these-feds-1996-11-18.html::J::345dc4a2", 1],
  ["promotions/uea/archive/uea-maligned-valentine-day-1-of-2.html::J::345dc4a2", 1],
  ["promotions/war-1995/archive/war-thisiswar-1997-10-07.html::J::345dc4a2", 1],
  ["promotions/war-1995/archive/war-warreport-1997-10-20.html::J::345dc4a2", 1],
  ["promotions/war-1995/archive/war-warstars-trilogy-teaser-1997-02-06.html::J::345dc4a2", 1],
  ["promotions/war-1995/archive/war-warzone-aftermath-1997-10-11.html::J::345dc4a2", 1],
  ["promotions/war-1995/archive/war-warzone-loudandproud-1997-08-24.html::J::345dc4a2", 1],
  ["promotions/war-1995/archive/war-warzone-overkill-1997-09-08.html::J::345dc4a2", 1],
  ["promotions/war-1995/archive/war-weekinwar-1996-11-18.html::J::345dc4a2", 1],
  ["promotions/gpw-global-1999/archive/gpw-interviews-1999-11-12.html::J::34c7429f", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-alliance-wrestling-federation-2000-09-18.html::J::35b20346", 1],
  ["promotions/hcw-hardcore-1997/archive/hcw-name-dispute-1997.html::J::35f905d6", 1],
  ["promotions/wcwf-world-class-2000/archive/wcwf-world-class-recruiting-2000-11-01.html::J::36040211", 1],
  ["promotions/spw-shootfire-2006/archive/shootfire-conquest-2006-02-14.html::J::3655d87f", 1],
  ["promotions/cwo/archive/cwo-forever-ppv-announcement-2002-04-29.html::J::36d456aa", 1],
  ["promotions/xvwo-1997/archive/xvwo-1999-more-recruiting-1999-05-12.html::J::379e3058", 1],
  ["promotions/rspwf/archive/classified-041-second-rate-wrestling.html::J::37eee055", 1],
  ["promotions/gswa/archive/gswa-bigger-and-better-than-ever-1997-08-18.html::J::38f47e1e", 1],
  ["promotions/ice-1999/archive/ice-storm-1996-06-03.html::J::3917cc51", 1],
  ["promotions/ice-1999/archive/ice-thursday-night-mayhem-1996-06-20.html::J::3917cc51", 1],
  ["promotions/ice-1999/archive/melting-of-the-ice-1996-06-30.html::J::3917cc51", 1],
  ["promotions/wave/archive/wave-battle-revolution-roster-spots-2003-10-19.html::J::397efd0d", 1],
  ["promotions/acw-1997/archive/acw-sunday-night-ambush-1997-11-16.html::J::39961683", 1],
  ["promotions/fwlnet/archive/fwlnet-blacklist-this-place-is-a-rip-off-of-my-fed-2001-04-17.html::J::39ad9bf0", 1],
  ["promotions/hcwf-2000/archive/hcwf-recruiting-2000-05-23.html::J::3a1ba39e", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::3a8329df", 1],
  ["promotions/twf-titan-2002/archive/twf-sunday-night-rising-2002-08-04.html::J::3aef1c30", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::3b3a6afd", 1],
  ["promotions/rspwf/archive/chris-king-grade-rp-1998-07-19.html::J::3b404a66", 1],
  ["promotions/rspwf/archive/chris-king-rp-1998-07-02.html::J::3b404a66", 1],
  ["promotions/rcw-oct-2000/archive/rcw-oct-2000-website-open-2000-10-12.html::J::3c3cef39", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::3c6593b7", 1],
  ["promotions/cfw-2000/archive/cfw-looking-for-rpers-2000-03-09.html::J::3c6c624e", 1],
  ["promotions/nww/archive/nww-real-wrestler-e-fed-2004-08-24.html::J::3e5eed3f", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::3e88a7ee", 1],
  ["promotions/extreme-wrestling-orginization/archive/ewo-extreme-1998-handbook-1998-12-17.html::J::3f0406d7", 1],
  ["promotions/extreme-wrestling-orginization/archive/ewo-handbook-1999-01-03.html::J::3f0406d7", 1],
  ["promotions/extreme-wrestling-orginization/archive/ewo-is-looking-for-members.html::J::3f0406d7", 1],
  ["promotions/extreme-wrestling-orginization/archive/ewo-need-new-members.html::J::3f0406d7", 1],
  ["promotions/extreme-wrestling-orginization/archive/ewo-we-made-it-1998-04-01.html::J::3f0406d7", 1],
  ["promotions/ccw-cyber-2001/archive/ccw-cyber-first-episode-2001-01-07.html::J::403fdfb4", 1],
  ["promotions/ifwf-1999/archive/ifwf-version-2-return-1999-05-10.html::J::403fdfb4", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-superstar-world-wrestling-federation-2001-02-15.html::J::412f05cf", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-12-hour-1.html::J::41a98587", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-12-hour-2.html::J::41a98587", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-19-hour-1.html::J::41a98587", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-19-hour-2.html::J::41a98587", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::44387148", 1],
  ["promotions/pfwl/archive/pfwl-ppv-1996-07-01.html::J::453a1233", 1],
  ["promotions/pfwl/archive/pfwl-roughhouse-96-1996-07-22.html::J::453a1233", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-06-27.html::J::453c9ebc", 1],
  ["promotions/rspwf/archive/fed-directory-ryan.html::J::45553d84", 1],
  ["promotions/rspwf/archive/roleplay-r-tv-robbie-tv-presents-the-godfather-1999-03-18.html::J::45b590ff", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::45e8a28f", 1],
  ["promotions/faw/archive/faw-boards-bestrps-i-guess-i-ll-start.html::J::46468cbe", 1],
  ["promotions/faw/archive/faw-boards-ratings-my-latest-rp-i-want-evryones-opinion-very-much.html::J::46468cbe", 1],
  ["promotions/faw/archive/faw-boards-ratings-rate-my-latest-rp-on-the-rp-board-please.html::J::46468cbe", 1],
  ["promotions/faw/archive/faw-boards-signmatch-for-the-next-ppv.html::J::46468cbe", 1],
  ["promotions/dzw-2001/archive/real-audio-show-updated-2001-09-07.html::J::46c238e2", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-euw-2000-09-18.html::J::470ea15f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-06-20.html::J::47aa6c33", 1],
  ["promotions/dwa-1997/archive/dwa-recruitment-1997-07-05.html::J::48f44506", 1],
  ["promotions/uswf-2000/archive/uswf-recruiting-2000-02-04.html::J::490ba476", 1],
  ["promotions/uwcoe/archive/uwcoe-simulator-1997-09-13.html::J::49957ca2", 1],
  ["promotions/euwc/archive/euwc-merchandise-huge-update-2004-10-27.html::J::499ba7d6", 1],
  ["promotions/ewc-groundzero-2000/archive/ewc-webpage-open-2000-05-14-2000-05-14.html::J::49cdf386", 1],
  ["promotions/newa-hub-1997/archive/newa-lord-of-the-ring-2002-01-30.html::J::4a219cde", 1],
  ["promotions/hwo-2001/archive/hwo-carnage-2001-10-17.html::J::4a461a6a", 1],
  ["promotions/hwo-2001/archive/hwo-carnage-2001-07-15.html::J::4a6b8dba", 1],
  ["promotions/uwc-beyondreason-2000/archive/uwc-hey-its-a-uwc-ppv-2000-05-17.html::J::4aa11c7d", 1],
  ["promotions/rspwf/archive/fed-directory-british-pro-wrestling-revolution.html::J::4b576944", 1],
  ["promotions/mwc-2000/archive/mwc-recruiting-2000-05-15.html::J::4bcacbdf", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-championship-wrestling-league-2000-09-18.html::J::4c59cdea", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::4d1f5ca3", 1],
  ["promotions/ecwa-2000/archive/join-the-ecwa-2000-02-07.html::J::4dafb6f7", 1],
  ["promotions/ewf-electronic-2000/archive/ewf-electronic-2000-requests-members-2000-06-27.html::J::4dd08132", 1],
  ["promotions/rspwf/archive/fed-directory-new-era-wrestling.html::J::4f2ddac9", 1],
  ["promotions/bwa-apr-2001/archive/bwa-apr-2001-british-wrestling-alliance-2001-04-30.html::J::4f7152a0", 1],
  ["promotions/fwlnet/archive/fwlnet-strategies-cool-ideas-for-promo-settings-2001-06-06.html::J::500fed04", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-affiliates-program-2002-03-22.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-continues-recruiting-efforts-2002-04-11.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-correction-not-nawc-mhw-2002-04-10.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-hires-its-1st-member-2002-03-26.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-more-contracts-finalized-2002-04-07.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-now-hiring-2002-03-21.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-recruiting-drive-2002-06-14.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-recruiting-free-agents-2002-06-30.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-recruiting-statement-faq-2002-03-29.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-recruiting-statement-faq-may-2002-05-19.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-sample-card-2002-03-27.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-searching-for-tag-teams-2002-04-23.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-signs-another-one-2002-04-03.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-title-tournament-mile-high-rumble-2002-03-23.html::J::508c23c5", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-update-1-2002-04-09.html::J::508c23c5", 1],
  ["promotions/hiwf-entity-e-1998/archive/friday-fights-1998-08-01.html::J::50bc7160", 1],
  ["promotions/icwa-feb-2001/archive/icwa-results-writers-needed-2001-03-29.html::J::517c5ee8", 1],
  ["promotions/hwf-f-1997/archive/hwf-f-maybe-the-hwf-is-for-you-1997-07-13.html::J::5191df0f", 1],
  ["promotions/ewa-elite-1996/archive/ewa-elite-1996-league-faq-1996-04-02.html::J::51fb5243", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-number-one-contender-recap-2000-03-01.html::J::523ccec5", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-quawf-world-wide-web-wrestling-federation-2000-09-18.html::J::52a0c9d0", 1],
  ["promotions/cwo/archive/cwo-hard-knox-announcement-2002-07-06.html::J::52b96aa2", 1],
  ["promotions/icw-insane-jan2000/archive/icw-insane-jan2000-the-icw-2000-01-18.html::J::52fd9d1c", 1],
  ["promotions/wecwa/archive/join-the-wecwa-today-1997-08-17.html::J::530071c1", 1],
  ["promotions/hiwf/rp/hiwf-sym-1998-02-10.html::J::5364851f", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-eastern-championship-wrestling-2001-02-14.html::J::53d19193", 1],
  ["promotions/rspwf/archive/if-you-want-to-critique-1999-10-19.html::J::5404b9d1", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::549e7fc0", 1],
  ["promotions/rspwf/archive/critique-hardcore-pop-star-brandon-spears-2003-04-05.html::J::54ff0b4e", 1],
  ["promotions/rspwf/archive/critique-jonah-ice-keller-2003-04-05.html::J::54ff0b4e", 1],
  ["promotions/rspwf/archive/the-real-promo-that-should-have-aired-2003-04-20.html::J::54ff0b4e", 1],
  ["promotions/swt-2002/archive/swt-kicking-ass-and-taking-apps-2002-12-28.html::J::54ff0b4e", 1],
  ["promotions/swt-2002/archive/swt-two-days-left-2002-12-30.html::J::54ff0b4e", 1],
  ["promotions/ucwa-1999/archive/ucwa-theyre-back-1999-01-02.html::J::565ab9a7", 1],
  ["promotions/hcw-hardcore-1999/archive/hcw-rvalms-1999-01-23-part1.html::J::566e1a02", 1],
  ["promotions/acw-1997/archive/acw-sst-is-looking-for-you-1997-09-15.html::J::5733cd1e", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-xtreme-powerhouse-wrestling-2000-09-18.html::J::5799caee", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::5824efc4", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::583998e8", 1],
  ["promotions/mcw-1999/archive/news-and-views-12-1999-04-19.html::J::58a65cfc", 1],
  ["promotions/mswa-memphis-2002/archive/mswa-memphis-2002-apwa-first-card-2002-03-08.html::J::59ff1766", 1],
  ["promotions/iwf-amsterdam-1998/archive/wednesdaynight-terror-1998-07-01.html::J::5a02890a", 1],
  ["promotions/nwc-1998/archive/the-national-wrestling-council-promo-tour-1997-12-09.html::J::5ae525ce", 1],
  ["promotions/ew-news-2002/archive/ewnews-tv-guide.html::J::5b712590", 1],
  ["promotions/scwf-nov-2001/archive/scwf-nov-2001-the-spectacular-2002-03-25.html::J::5d59fd8a", 1],
  ["promotions/sjpw/archive/news-notes-2004-07-16.html::J::5d680fee", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-golden-competitor-networks-2000-09-18.html::J::5eae0164", 1],
  ["promotions/iwc-international-2000/archive/women-wrestlers-2000-01-26.html::J::61b33561", 1],
  ["promotions/tcwa-2000/archive/tcwa-recruiting-2000-03-30.html::J::61fcdc1a", 1],
  ["promotions/world-net-wrestling-1999/archive/wnw-worldnet-hotter-tour-1999-05-12.html::J::6270db8a", 1],
  ["promotions/rspwf/archive/free-agent-stupid-fed-head-closed-uxcw-1999-11-23.html::J::63e74eac", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::640e4862", 1],
  ["promotions/rspwf/archive/fed-directory-kick-ass-inc.html::J::64259782", 1],
  ["promotions/swa-survival-2000/archive/application-and-rules-2000-03-25.html::J::642fa442", 1],
  ["promotions/hammerlock-1999/archive/hammerlock-new-fed-seeking-wrestlers-1999-07-11.html::J::64ca8163", 1],
  ["promotions/awmc/archive/inside-edition-2000-03-24.html::J::64d45167", 1],
  ["promotions/wcwf-world-class-2000/archive/wcwf-world-class-recruiting-2000-07-19.html::J::64f27816", 1],
  ["promotions/fwlnet/archive/fwlnet-blacklist-this-place-is-a-rip-off-of-my-fed-2001-04-17.html::J::65015d74", 1],
  ["promotions/necw/archive/faq.html::J::65a5657d", 1],
  ["promotions/necw/archive/now-recruiting-sample-card.html::J::65a5657d", 1],
  ["promotions/sbs/archive/sbs-now-accepting-new-wrestlers-established-fed-1997-05-22-3.html::J::65a5657d", 1],
  ["promotions/twf-entity-b/archive/necw-president-endorses-1997-05-31.html::J::65a5657d", 1],
  ["promotions/unwf/archive/unwf-talent-search-1998-06-20.html::J::65c57448", 1],
  ["promotions/cwwo-1999/archive/cwwo-founding-1999-02-03.html::J::66080ae0", 1],
  ["promotions/dwa-1997/archive/dwa-vp-cross-signature-1997-07-27.html::J::669ee198", 1],
  ["promotions/rspwf/archive/classified-163-pacfic-northwest-wrestling.html::J::66f0efa4", 1],
  ["promotions/ncw-california-2001/archive/ncw-needs-faces-2002-01-04.html::J::671d0c5a", 1],
  ["promotions/mew-main-event-1999/archive/mew-main-event-1999-tuesday-night-rage-2002-03-12.html::J::6847229e", 1],
  ["promotions/gcw-jan-2001/archive/gcw-jan-2001-exec-needed-2001-01-06.html::J::68f8af62", 1],
  ["promotions/taw-totally-awesome-2001/archive/taw-totally-awesome-2001-site-fixed-2001-02-18.html::J::69f175a5", 1],
  ["promotions/fwg-2001/archive/fwg-2001-grand-slam-invitational-cup-faq-2001-11-16.html::J::69f65abd", 1],
  ["promotions/cwo/archive/cwo-hard-knox-announcement-2002-07-18.html::J::6ac0aa59", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::6ae4677e", 1],
  ["promotions/xwa-icon-1998/archive/xwa-monday-nightmare-return-card-1998-05-04.html::J::6af52e87", 1],
  ["promotions/global-wrestling-federation-1998/archive/gwf-wednesday-warzone-1998-06-24.html::J::6b6ccd88", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::6b9fbe58", 1],
  ["promotions/marks-championship-wrestling/archive/where-are-all-the-posts.html::J::6c25d333", 1],
  ["promotions/rspwf/archive/here-is-my-first-rp-i-did-for-the-icw-flame-away-1998-12-26.html::J::6c4e788a", 1],
  ["promotions/ifwf-apr-2001/archive/ifwf-apr-2001-looking-for-female-wrestlers-2001-04-26.html::J::6c6bc81e", 1],
  ["promotions/sjpw/archive/too-real-jul1997.html::J::6d9eb630", 1],
  ["promotions/rwf-dice-1998/archive/rwf-dice-recruitment-1998-10-27.html::J::6dab2650", 1],
  ["promotions/vcw-voodoo-2000/archive/vcw-voodoo-2000-04-18.html::J::6e76a9f2", 1],
  ["promotions/rspwf/archive/year-end-awards-1997-results.html::J::6eaaef69", 1],
  ["promotions/bwo-british-2001/archive/bwo-british-2001-faq-v1-2001-01-12.html::J::6ee03be0", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::6f1b8731", 1],
  ["promotions/jwl/archive/jwl-roster-and-feud-1996-08-20.html::J::6ff28341", 1],
  ["promotions/owwa-1999/archive/owwa-is-back-1999-12-05.html::J::6ff9e33e", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::707e097a", 1],
  ["promotions/cfw-1997d/archive/cfw-1997d-recruitment-1997-10-02.html::J::72681f6e", 1],
  ["promotions/nawa-heartland/archive/nawa-faq.html::J::729768a2", 1],
  ["promotions/dvw/archive/dvw-return-to-purgatory-2008-06-25.html::J::72fe3805", 1],
  ["promotions/fwlnet/archive/fwlnet-sims-review-sws-2000-08-21.html::J::7346953d", 1],
  ["promotions/dpw-2003/archive/dpw-news-and-updates-2004-04-26.html::J::734ccd51", 1],
  ["promotions/owa-greensboro-2001/archive/owa-greensboro-2001-reopened-2001-03-19.html::J::73e0a1d2", 1],
  ["promotions/ptc/archive/shockwave-profile-2002.html::J::742c76dc", 1],
  ["promotions/ewa-jun-2001/archive/ewa-check-out-2001-06-19.html::J::74bf43fe", 1],
  ["promotions/rspwf/archive/rspwf-hey-already-hof-reply-1996-05-24.html::J::74c3ac96", 1],
  ["promotions/apw-1997/archive/apw-wic-dispute-coda-1997-11-09a.html::J::754e1402", 1],
  ["promotions/wic/archive/wic-first-round-1997-02-10.html::J::754e1402", 1],
  ["promotions/wic/archive/wic-second-round-1997-02-13.html::J::754e1402", 1],
  ["promotions/wic/archive/wic2000-signups-start-1999-11-04.html::J::754e1402", 1],
  ["promotions/wic/archive/wic2000-still-looking-1999-12-14.html::J::754e1402", 1],
  ["promotions/wic/archive/wic99-cancellation-explained-1999-12-10.html::J::754e1402", 1],
  ["promotions/niwf-1998/archive/niwf-2002-update-schedule-03-23-2002-03-23.html::J::76120f6f", 1],
  ["promotions/cwo/archive/cwo-scorch-11-7-99-1999-11-10.html::J::7626daf9", 1],
  ["promotions/swl-1997b/archive/swl-founding-ad-1997-09-24.html::J::76506424", 1],
  ["promotions/rspwf/archive/classified-138-rampage-world-wrestling.html::J::767591f6", 1],
  ["promotions/cwo/rp/cwo-tuesday-night-fever-1996-11-13.html::J::76a3100e", 1],
  ["promotions/uwc-beyondreason-2000/archive/uwc-talent-from-uwc-looking-for-work-2000-06-04.html::J::76e47ba3", 1],
  ["promotions/ace-1999/archive/ace-handbook-1999-07-07.html::J::770e6611", 1],
  ["promotions/bra-1999/archive/join-form.html::J::770e6611", 1],
  ["promotions/bra-1999/archive/recruiting-notice-2002-11-16.html::J::770e6611", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::770e6611", 1],
  ["promotions/pwa-premier-2000/archive/premier-wrestling-association-an-e-fed-2000-05-26.html::J::770e6611", 1],
  ["promotions/raw-ewu-2000/archive/raw-mini-faq-v3-4-2001-09-28.html::J::770e6611", 1],
  ["promotions/aewf-1997a/archive/aewf-touring-main-event-2014-12-14.html::J::7739526a", 1],
  ["promotions/fwlnet/archive/fwlnet-board-reader-annonymous-important-comments-2001-04-06.html::J::77882143", 1],
  ["promotions/east-wrestling-1998/archive/east-wrestling-extreme-sunday-night-1998-03-22.html::J::78cadc86", 1],
  ["promotions/iwf-netomia-2000/archive/iwf-netomia-broken-hearts-2001-02-09.html::J::79214cca", 1],
  ["promotions/icwf-eznet-1996/archive/icwf-1996-08-07.html::J::7a3a5e4e", 1],
  ["promotions/no-holds-barred-wrestling-federation-1999/archive/nhbwf-recruiting-1999-11-08.html::J::7adc70cd", 1],
  ["promotions/rwf-revolutionary-2000/archive/rwf-join-now-2000-01-05.html::J::7ae53b05", 1],
  ["promotions/mwwa/archive/mwwa-wednesday-wrestlefest-1997-08-27.html::J::7b5af466", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::7c7620b8", 1],
  ["promotions/neojapan-puroresu-1999/archive/neojapan-puroresu-1999-press-conference-1999-11-16.html::J::7d20bb49", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-wewa-world-e-wrestling-alliance-2000-09-18.html::J::7da0f873", 1],
  ["promotions/spw-shootfire-2006/archive/shootfire-conquest-2006-02-14.html::J::7deb8c0b", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-world-internet-championship-wrestling-wicw-2000-09-18.html::J::7e18ac7e", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::7e44e530", 1],
  ["promotions/rspwf/archive/roleplay-just-for-fun-1998-08-26.html::J::7e5c3136", 1],
  ["promotions/rspwf/archive/fed-directory-american-wrestling-alliance.html::J::7e5f9eac", 1],
  ["promotions/uecw-1997/archive/uecw-new-fed-1997-05-04.html::J::7ec820bf", 1],
  ["promotions/gcwo-jan-2001/archive/gcwo-2001-01-04.html::J::7ef6bc31", 1],
  ["promotions/empire-state-1997/archive/acwa-newa-alliance-membership-1997-10-23.html::J::7f3dbd43", 1],
  ["promotions/vwfu-2001/archive/vwfu-2001-a-new-era-2001-06-22.html::J::8001751f", 1],
  ["promotions/bahw/archive/join-the-bahw-you-wont-regret-it-1997-02-26.html::J::802cec64", 1],
  ["promotions/swl-1997b/archive/swl-presidents-club-6-1997-11-05.html::J::8059eec1", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::8067d7b1", 1],
  ["promotions/wow-daily-2000/archive/wow-daily-2000-10-23.html::J::80a08059", 1],
  ["promotions/fwlnet/archive/fwlnet-network-wrestler-syko-2000-09-18.html::J::81665d6d", 1],
  ["promotions/apw-1997/archive/apw-beantown-bedlam-lineup-repost-1997-06-05.html::J::81ea05fc", 1],
  ["promotions/apw-1997/archive/apw-beantown-bedlam-lineup-repost-1997-06-06b.html::J::81ea05fc", 1],
  ["promotions/apw-1997/archive/apw-cross-fed-reply-alliance-dispute-1997.html::J::81ea05fc", 1],
  ["promotions/apw-1997/archive/apw-name-collision-notice-1997-05-31.html::J::81ea05fc", 1],
  ["promotions/apw-1997/archive/apw-name-collision-repeat-notice-1997-06-04.html::J::81ea05fc", 1],
  ["promotions/apw-1997/archive/apw-nationalist-rebuke-reply-1997.html::J::81ea05fc", 1],
  ["promotions/apw-1997/archive/apw-the-real-apw-reply-1997-06-07.html::J::81ea05fc", 1],
  ["promotions/bbf-1997/archive/bbf-community-query-1997-06-09.html::J::81ea05fc", 1],
  ["promotions/bbf-1997/archive/bbf-guestbook-rebuttal-1997-06-06.html::J::81ea05fc", 1],
  ["promotions/efw-2/archive/efw2-question-hardcore-extreme-1997-04-07.html::J::81ea05fc", 1],
  ["promotions/hcw-hardcore-1997/archive/hcw-name-dispute-1997.html::J::81ea05fc", 1],
  ["promotions/ncw/archive/ncw-community-appraisal-1997-06.html::J::81ea05fc", 1],
  ["promotions/rspwf/archive/survey-flash-quality-1997-08-03.html::J::81ea05fc", 1],
  ["promotions/bra-1999/archive/card-preview-2001-11-19.html::J::82ed704d", 1],
  ["promotions/awmc/archive/no-apologies-iii-2000-04-05.html::J::82fcd8d6", 1],
  ["promotions/ase-2001/archive/ase-2001-new-angle-based-fed-2001-01-04.html::J::832a7ca3", 1],
  ["promotions/ewc-english-2000/archive/ewc-handbook-2001-07-29.html::J::83e720ee", 1],
  ["promotions/tewf-twiggs-1999/archive/tewf-twiggs-1999-join-the-tewf-2001-06-26.html::J::84ae90c0", 1],
  ["promotions/wlw-1995/archive/wlw-homepage-1996-05-14.html::J::84d77f26", 1],
  ["promotions/bjwc-2000/archive/bjwc-billy-jay-s-wrestling-company-live-ppv-s-2000-05-12.html::J::860afd23", 1],
  ["promotions/east-wrestling-1998/archive/east-wrestling-application-1998-03-18.html::J::8618aec7", 1],
  ["promotions/gdwa/archive/gdwa-females-in-e-wrestling-1997.html::J::8692bb39", 1],
  ["promotions/rkwf-1997/archive/rkwf-new-great-fed-1997-03-03.html::J::86d73832", 1],
  ["promotions/fwlnet/archive/fwlnet-column-fed-site-tournament-entrants-2001-03-29.html::J::875e512a", 1],
  ["promotions/elw-1997/archive/elw-join-the-elw-1997-07-12.html::J::87f5086c", 1],
  ["promotions/blwf-2000/archive/the-blwf-a-new-and-upcoming-fed-2000-02-09.html::J::88c3dc52", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-08-07.html::J::8951b19e", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-08-28.html::J::8951b19e", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-09-04.html::J::8951b19e", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-10-23.html::J::8951b19e", 1],
  ["promotions/gw/archive/news-new-message-board-location-2003-04-02.html::J::89d03c0e", 1],
  ["promotions/avw-2001/archive/avw-appalachian-extreme-full-card-link-2001-02-05.html::J::89dea76a", 1],
  ["promotions/rspwf/archive/fed-directory-xtreme-world-wrestling.html::J::8a1726ae", 1],
  ["promotions/ttwf-2000/archive/ttwf-2000-ttwf-2001-01-03.html::J::8a83314b", 1],
  ["promotions/egwf/archive/egwf-saturday-night-1997-03-08.html::J::8ae72c1f", 1],
  ["promotions/sefw-2001/archive/sefw-2001-first-card-2001-09-23.html::J::8b1dfb34", 1],
  ["promotions/sefw-2001/archive/sefw-2001-join-my-new-efed-2001-09-09.html::J::8b1dfb34", 1],
  ["promotions/sefw-2001/archive/sefw-returns-with-a-vengeance-2002-03-01.html::J::8b1dfb34", 1],
  ["promotions/ptc/archive/news-2002-07.html::J::8b499959", 1],
  ["promotions/brawl-1997/archive/brawl-powerstorm-ppv-1999-03-05.html::J::8b658685", 1],
  ["promotions/nwf-entity-g/archive/nwf-entity-g-one-belt-1997-12-07.html::J::8c670559", 1],
  ["promotions/npwa-nanet/archive/npwa-mayhem-5th-anniversary-1998-10-13.html::J::8c67397d", 1],
  ["promotions/high-impact-productions-1997/archive/hip-founding-1997-10-16.html::J::8c710273", 1],
  ["promotions/empire-state-1997/archive/guidebook-1998-02.html::J::8cb547b3", 1],
  ["promotions/fwlnet/archive/fwlnet-column-fed-site-tournament-round-1-match-3-2001-04-17.html::J::8cf796e8", 1],
  ["promotions/rspw/archive/rspw-frequently-unasked-questions-2000-10-01.html::J::8d323196", 1],
  ["promotions/fwlnet/archive/fwlnet-sims-review-smash-wrestling-simulator-2000-08-21.html::J::8d3b1a5d", 1],
  ["promotions/rspwf/archive/critique-this-please-1998-12-10.html::J::8d78de05", 1],
  ["promotions/epwa-1997b/archive/epwa-1997-09-07.html::J::8eb09c80", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-franchise-wrestling-association-2000-09-18.html::J::8f4c038e", 1],
  ["promotions/xwo-1997/archive/xwo-open-to-new-wrestlers-1997-01-15.html::J::8fb3549a", 1],
  ["promotions/fwlnet/archive/fwlnet-network-wrestler-dravin-2000-09-18.html::J::8fb35e35", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-world-wrestling-alliance-2000-09-18.html::J::900abdb8", 1],
  ["promotions/world-fantasy-championship-wrestling-1998/archive/wfcw-looking-for-new-talent-1998-11-01.html::J::9015bf42", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-white-lightning-wrestling-federation-2001-02-14.html::J::90688277", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-fitness-wrestling-federation-2000-09-18.html::J::9160437f", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::91913879", 1],
  ["promotions/cwo/archive/cwo-madness-2k2-and-invitation-2002-04-07.html::J::91e9855f", 1],
  ["promotions/rspwf/archive/sex-pistol-roleplay-please-critique-2000-01-26.html::J::923d2cfa", 1],
  ["promotions/ew-news-2002/archive/ewnews-tv-guide.html::J::92692902", 1],
  ["promotions/cwo/rp/tuesday-night-fever-10-7-97-hour-1.html::J::934b34d9", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-national-hardcore-wrestling-federation-2000-09-18.html::J::934d718c", 1],
  ["promotions/fwlnet/archive/fwlnet-column-fed-site-tournament-entrants-2001-03-29.html::J::9398703d", 1],
  ["promotions/newf-newengland-2000/archive/newf-newengland-advertisment-2000-12-08.html::J::93a4a224", 1],
  ["promotions/cwa-entity-c/archive/cwa-c-new-efed-1997-08-20b.html::J::93c28792", 1],
  ["promotions/cwa-entity-c/archive/cwa-c-one-more-time-1997-08-19.html::J::93c28792", 1],
  ["promotions/cwa-entity-c/rp/cwa-c-exhibition-match-1997-08-25.html::J::93c28792", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::93f4f5d2", 1],
  ["promotions/triumph-2001/archive/triumph-2001-megablast-released-2001-04-09.html::J::9496d7d7", 1],
  ["promotions/xwf-jan-2002/archive/xwf-join-the-xwf-2002-01-01.html::J::94981814", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::9504b38c", 1],
  ["promotions/nawf-jun-2001/archive/nawf-jun-2001-new-fed-2001-06-11.html::J::954c32d9", 1],
  ["promotions/rwl-2000/archive/rwl-needs-you-cliche-but-direct-2000-07-25.html::J::959b4e45", 1],
  ["promotions/gwa-2000/archive/gwa-hostile-takeover-deadly-pairings-2000-08.html::J::95fdcfa4", 1],
  ["promotions/cwo/archive/cwo-fever-7-8-99-1999-07-10.html::J::96419fee", 1],
  ["promotions/tnm-homepage/archive/tnm-year-end-awards-1996-best-e-wrestling-fed-voter-comments-1997.html::J::96923073", 1],
  ["promotions/ptc/archive/news-2002-07.html::J::979331f0", 1],
  ["promotions/pcwf/archive/pcwf-results-weekly-war-1997-11-28.html::J::97cbb38b", 1],
  ["promotions/pcwf/archive/pcwf-what-is-iicws-url-1997-12-09.html::J::97cbb38b", 1],
  ["promotions/nwa-north-american-2001/archive/nwa-north-american-2001-meltdown-links-2001-06-21.html::J::9926792d", 1],
  ["promotions/new-extreme-1996/archive/update-1-2000-06-18.html::J::99cd6a0a", 1],
  ["promotions/ewa-euro-2003/archive/new-wrestling-federation-ewa-2003-08-14.html::J::99f2beee", 1],
  ["promotions/xxxwf-2000/archive/xxxwf-most-unique-e-fed-2000-02-16.html::J::99f530ff", 1],
  ["promotions/cwf-realwrestlers-2000/archive/cwf-realwrestlers-recruitment-ad-2000-12-07.html::J::9ab0e138", 1],
  ["promotions/ucw-dallas-2000/archive/ucw-new-concept-2000-03-22.html::J::9acdc234", 1],
  ["promotions/iiwf/archive/iiwf-board-2000-06-memories-1.html::J::9b1039cc", 1],
  ["promotions/iiwf/archive/iiwf-board-2000-11-site-inquiry-10.html::J::9b1039cc", 1],
  ["promotions/iiwf/archive/iiwf-board-2000-11-site-inquiry-4.html::J::9b1039cc", 1],
  ["promotions/iiwf/archive/iiwf-board-2000-11-site-inquiry-8.html::J::9b1039cc", 1],
  ["promotions/swl-1997b/archive/swl-raw-1997-10-17.html::J::9b57280b", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-looking-for-talent-2001-09-10.html::J::9c9e46fd", 1],
  ["promotions/wet-1999/archive/wet-open-to-new-talent-1999-07-26.html::J::9cfe6cab", 1],
  ["promotions/sccw/archive/sccw-rules-and-handbook-2005-02-03.html::J::9d327398", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::9e241479", 1],
  ["promotions/tnm-homepage/archive/tnm-board-the-now-will-open-soon-2001-08-06.html::J::9e5d47fb", 1],
  ["promotions/ewa-rspwf/archive/ewa-extreme-wrestling-association-1996-06-13.html::J::9e85aad9", 1],
  ["promotions/old-school-wrestling-alliance-2000/archive/oswa-lone-star-rebellion-preview-2000-03-03.html::J::9ea3b2fa", 1],
  ["promotions/fwlnet/archive/fwlnet-sims-review-suplex-2000-08-21.html::J::9f189faf", 1],
  ["promotions/pwa-secondgen-2000/archive/the-wwf-of-the-pro-wrestling-alliance-2000-10-28.html::J::9faab634", 1],
  ["promotions/rspwf/archive/free-agent-1997-04-29.html::J::a048b502", 1],
  ["promotions/cwo/rp/tuesday-night-fever-9-23-97-hour-1.html::J::a0504243", 1],
  ["promotions/gswa/archive/check-this-out-1997-06-26.html::J::a0bf3381", 1],
  ["promotions/gswa/archive/gswa-1997-07-05.html::J::a0bf3381", 1],
  ["promotions/new-extreme-1996/archive/update-1-2000-06-18.html::J::a0ebd276", 1],
  ["promotions/rspwf/archive/critique-j-b-destiny-rp-1999-07-22.html::J::a1145471", 1],
  ["promotions/wow-daily-2000/archive/wow-daily-2000-10-22.html::J::a1314f92", 1],
  ["promotions/euwf-1996/archive/euwf-relaunch-1996-12-12.html::J::a15f2013", 1],
  ["promotions/tdw-2001/archive/tdw-2001-posting-on-their-behalf-2001-06-14.html::J::a1ce749c", 1],
  ["promotions/hiwf/archive/hiwf-escape-from-new-york-1997-10-31.html::J::a266af8e", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-06-30.html::J::a266af8e", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-03.html::J::a266af8e", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-08.html::J::a266af8e", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-10.html::J::a266af8e", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-15.html::J::a266af8e", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-18.html::J::a266af8e", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-08-15.html::J::a266af8e", 1],
  ["promotions/pcw-jul-2002/archive/pcw-a-new-fed-2002-07-15.html::J::a3398c27", 1],
  ["promotions/cwa-entity-f/archive/cwa-f-heating-up-1997-06-18.html::J::a33eb165", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-all-4-one-wcw-2000-09-18.html::J::a490912b", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-xtreme-internet-wrestling-2000-09-18.html::J::a4a8f945", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::a4e675b8", 1],
  ["promotions/wgc/archive/wgc-recruitment-1997-11-26.html::J::a55bab67", 1],
  ["promotions/wwa/archive/1999-01-06.html::J::a6eee846", 1],
  ["promotions/uewf-may-1999/archive/uewf-join-the-new-uewf-1999-05-02.html::J::a709926c", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::a768321f", 1],
  ["promotions/ewl-nov-2001/archive/ewl-nov-2001-positions-open-2001-11-24.html::J::a797e3e2", 1],
  ["promotions/iwf-wow-2004/archive/relentless-correction-2004-01-04.html::J::a7d5ab3d", 1],
  ["promotions/bmwa-1997/archive/join-the-bmwa-new-e-wrestling-league.html::J::a801e6cf", 1],
  ["promotions/bjwc-2000/archive/the-bjwc-goes-intrafed-2000-06-14.html::J::a81ab5e8", 1],
  ["promotions/niwf-1998/archive/niwf-2005-best-of-show-3-part-1-2005-02-20.html::J::a84b52ca", 1],
  ["promotions/xhwf/archive/xhwf-good-fed-1997-11-17.html::J::a97110aa", 1],
  ["promotions/pcw/archive/pcw-march-madness-2001-2001-03-04.html::J::a9d8699b", 1],
  ["promotions/dhwa-1999/archive/dhwa-efed-recruitment-1999-06-18.html::J::a9f1df7b", 1],
  ["promotions/ew-news-2002/archive/ewnews-tv-guide.html::J::aa2eb671", 1],
  ["promotions/taw-totally-awesome-2001/archive/taw-totally-awesome-2001-corrected-address-2001-02-18.html::J::aa436857", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-08-07.html::J::ab72c076", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-08-28.html::J::ab72c076", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-09-04.html::J::ab72c076", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-10-23.html::J::ab72c076", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-12-04.html::J::ab72c076", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-12-25.html::J::ab72c076", 1],
  ["promotions/faw/archive/panic-2001-12-29.html::J::ab8c8534", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-new-paradigms-of-wrestling-2000-09-18.html::J::accb90f6", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-ultimate-championship-wrestling-2001-02-10.html::J::ad12232c", 1],
  ["promotions/cwo/archive/cwo-fever-announcement-2002-06-29.html::J::ad7cafbc", 1],
  ["promotions/pwl-2000/archive/pwl-accepting-applications-2000-07-04.html::J::ae5cfaaa", 1],
  ["promotions/ewplanet/archive/ewplanet-e-fed-directory-2001-04-09.html::J::aea98819", 1],
  ["promotions/cew-may-2000/archive/cew-may-2000-looking-for-wrestlers-2000-05-14.html::J::aec7367e", 1],
  ["promotions/fwlnet/archive/fwlnet-sims-review-extreme-warfare-2000-07-09.html::J::afc346e8", 1],
  ["promotions/giw-oct1999/archive/giw-recruiting-2000-01-26.html::J::affc01c8", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::b058c62f", 1],
  ["promotions/cwo/archive/cwo-fever-11-4-99-1999-11-08.html::J::b0ceb3f4", 1],
  ["promotions/w4f-1999/archive/w4f-free-agents-1999-07-15.html::J::b0d0ea39", 1],
  ["promotions/dwf-halfpipe-2000/archive/dwf-halfpipe-recruitment-ad-2000-08-17.html::J::b1c70c2a", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-united-wrestling-league-2000-09-18.html::J::b1e3c477", 1],
  ["promotions/4ww/archive/forum-official-4ww-title-history.html::J::b2402e47", 1],
  ["promotions/acw-1997/archive/acw-sst-heel-wrestlers-1997-10-13.html::J::b251f1ff", 1],
  ["promotions/glcw-2002/rp/the-dogs-of-war-vs-the-krymson-dragons-2003-05-18.html::J::b31eb6c6", 1],
  ["promotions/iwa-alliance-1998/archive/iwa-alliance-recruitment-1998-07-02.html::J::b38ed24a", 1],
  ["promotions/rspwf/archive/looking-for-a-fed-try-this-one-great-cards-2000-01-30.html::J::b3a1359a", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::b468d123", 1],
  ["promotions/aaw-aboveaverage-2001/archive/aaw-slam-ppv-preshow-2001-07-13.html::J::b4d28b82", 1],
  ["promotions/aawa-1997/archive/alive-and-kicking-1997-08-02-part-1.html::J::b509d4d2", 1],
  ["promotions/hwa-mar-2000/archive/hwa-just-opened-2000-03-20.html::J::b510bb2b", 1],
  ["promotions/hwa-mar-2000/archive/hwa-welcome-2000-03-21.html::J::b510bb2b", 1],
  ["promotions/rspwf/archive/fed-directory-pine-street-wrestling.html::J::b530e39b", 1],
  ["promotions/eaw/archive/eaw-launch-ad-1997-12-30.html::J::b5c0c71f", 1],
  ["promotions/uwf-wrestlinginfo-2001/archive/uwf-wrestlinginfo-policies-2001-06-14.html::J::b62e3a5e", 1],
  ["promotions/fwlnet/archive/fwlnet-column-fed-site-tournament-entrants-2001-03-29.html::J::b69dec96", 1],
  ["promotions/neojapan-puroresu-1999/archive/neojapan-puroresu-1999-future-njpw-cards-2000-01-10.html::J::b69f47b2", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::b789f365", 1],
  ["promotions/awmc/archive/no-apologies-iii-2000-04-05.html::J::b7f10024", 1],
  ["promotions/hcw-hardcore-1997/archive/hcw-war-1997-04-19.html::J::b8812bbc", 1],
  ["promotions/niwf-1998/archive/niwf-2002-schedule-and-news-07-01-2002-07-01.html::J::b95e828f", 1],
  ["promotions/vwa-1998/archive/information-package-1997-07-02.html::J::ba5210cf", 1],
  ["promotions/mpw-mega-2000/archive/mpw-mega-writers-wanted-2000-06-28.html::J::bacf2d3b", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::baecd5ef", 1],
  ["promotions/iwa-1997/archive/is-the-iwa-still-in-operation-2.html::J::bc74717e", 1],
  ["promotions/cwo/rp/tuesday-night-fever-12-9-97-hour-2-part-a.html::J::bcd52f44", 1],
  ["promotions/gwf-psyberia-2000/archive/gwf-gcw-spinoff-storyline-2000-05-15.html::J::be4b2585", 1],
  ["promotions/rspwf/archive/womens-divisions-1997-09-09.html::J::be5b8d97", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::be655b54", 1],
  ["promotions/wca/archive/wca-theatre-of-war-1-23-1997-01-24.html::J::be8523bf", 1],
  ["promotions/rspwf/archive/rspwf-faq-2-2-overview-1999-01-12.html::J::bea81cb0", 1],
  ["promotions/neo-alberta-2000/archive/neo-alberta-2000-when-hell-freezes-over-part-1-of-4-2000-12-26.html::J::befa0540", 1],
  ["promotions/mew-main-event-1999/archive/mew-seeking-talent-2000-02-06.html::J::bf9b6752", 1],
  ["promotions/uea/archive/uea-top-ten-1996-10-21b.html::J::bfa94c0d", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::bfadcf5f", 1],
  ["promotions/acw-1997/archive/acw-join-the-best-combined-fed-1997-10-12.html::J::c0519043", 1],
  ["promotions/mlw-1999/archive/mlwa-madhouse-1998-03-10.html::J::c06e990a", 1],
  ["promotions/mlw-1999/archive/mlwa-madhouse-1998-03-18.html::J::c06e990a", 1],
  ["promotions/mlw-1999/archive/mlwa-madhouse-1998-03-25.html::J::c06e990a", 1],
  ["promotions/mlw-1999/archive/mlwa-madhouse-1998-04-01.html::J::c06e990a", 1],
  ["promotions/rpca-2000/archive/rpca-site-2000-02-19.html::J::c07f605d", 1],
  ["promotions/phwa-2001/archive/phwa-2001-needs-you-2001-08-01.html::J::c0820834", 1],
  ["promotions/wwwcw/archive/wwwcw-join-1997-10-26.html::J::c0bfa240", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-underground-wrestling-association-2000-09-18.html::J::c13d5e42", 1],
  ["promotions/wca/archive/wca-theatre-of-war-1996-10-12.html::J::c1476eba", 1],
  ["promotions/swf-baltimore-1997/archive/swf-recruitment-notice-1999-11-10.html::J::c1899e2e", 1],
  ["promotions/ncw-california-2001/archive/ncw-california-2001-needs-help-2001-05-28.html::J::c216e474", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::c29fe4d0", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::c2c50704", 1],
  ["promotions/swl-1997a/archive/accepting-new-wrestlers-1997-03-05.html::J::c3cebe33", 1],
  ["promotions/neojapan-puroresu-1999/archive/neojapan-puroresu-1999-handbook-3-0-1999-12-15.html::J::c3e8c831", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-extreme-wrestling-federation-2000-09-18.html::J::c515268f", 1],
  ["promotions/glcw-2002/rp/the-dogs-of-war-vs-the-krymson-dragons-2003-05-18.html::J::c7184d20", 1],
  ["promotions/bawf-1997b/archive/bawf-friday-night-heat-1998-03-06.html::J::c73b666c", 1],
  ["promotions/jwf-2000/archive/jwf-jipw-update-2000-05-22.html::J::c744802b", 1],
  ["promotions/jwf-2000/archive/jwf-jipw-update-july-2000-07-29.html::J::c744802b", 1],
  ["promotions/gfwwf/archive/gfwwf-wrestling-in-your-own-fed-1997-06-20.html::J::c75e44a8", 1],
  ["promotions/ewf-european-2000/archive/ewf-european-2000-address-to-the-ewf-2000-08-01.html::J::c7691eb5", 1],
  ["promotions/empire-sports-2001/archive/empire-sports-2001-another-promotion-2001-03-28.html::J::c7f316bd", 1],
  ["promotions/empire-sports-2001/archive/empire-sports-2001-handbook-2001-04-07.html::J::c7f316bd", 1],
  ["promotions/empire-sports-2001/archive/empire-sports-2001-handbook-v1-2001-04-04.html::J::c7f316bd", 1],
  ["promotions/empire-sports-2001/archive/empire-sports-2001-what-makes-us-different-2001-03-29.html::J::c7f316bd", 1],
  ["promotions/gwa-2000/archive/gwa-hostile-takeover-deadly-pairings-2000-08.html::J::c8649c27", 1],
  ["promotions/fwlnet/archive/fwlnet-fed-review-iwf-iceman-wrestling-federation-2001-07-11.html::J::c87c5f23", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::c8a9def6", 1],
  ["promotions/fwlnet/archive/fwlnet-column-fed-site-tournament-round-1-match-2-2001-04-11.html::J::c921cd9a", 1],
  ["promotions/hcw-house-of-champions-1999/archive/hcw-now-hiring-match-writers-2002-07-14.html::J::cbf6ce77", 1],
  ["promotions/swa-survival-2000/archive/application-and-rules-2000-03-25.html::J::cc605dd9", 1],
  ["promotions/ewa-apr-2001/archive/ewa-join-2001-04-11.html::J::cca8258a", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-extreme-wrestling-federation-monday-mayhem-and-friday-fury-2000-09-18.html::J::cea448d6", 1],
  ["promotions/rspwf/archive/rspwf-ratings-suggestion-debate-1997-12-05.html::J::cee973b6", 1],
  ["promotions/wiw-1998/archive/wiw-pitfall-1998-10-17.html::J::cf625b83", 1],
  ["promotions/ew-news-2002/archive/ewnews-tv-guide.html::J::d0f50057", 1],
  ["promotions/rspwf/archive/rspwf-classified-form-naec-1997-02-28.html::J::d20f2d46", 1],
  ["promotions/ewplanet/archive/ewplanet-e-fed-directory-2001-04-09.html::J::d2e6c0ea", 1],
  ["promotions/mswa-memphis-2002/archive/mswa-memphis-2002-apwa-mcw-2002-04-05.html::J::d305ee1f", 1],
  ["promotions/brawl-1997/archive/brawl-powerstorm-ppv-1999-03-05.html::J::d3a9c577", 1],
  ["promotions/wpw-professional-2001/archive/wpw-professional-2001-looking-for-applicants-2001-07-30.html::J::d43663be", 1],
  ["promotions/icwa-alliance-2000/archive/icwa-in-your-face-2000-04-03.html::J::d5716fa2", 1],
  ["promotions/wwfl/archive/wwfl-memorial-mayhem-1998-05-27.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-rulebook-1997-12-01.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-spring-breakout-1998-04-27.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-02-11.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-02-19.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-02-24.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-03-11.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-03-17.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-04-21.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-05-19.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-06-10.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-wrestlemania-1998-04-02-part-1.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-wrestlemania-1998-04-02.html::J::d597f063", 1],
  ["promotions/wwfl/archive/wwfl-tuesday-night-torture-1998-02-19.html::J::d617e3d4", 1],
  ["promotions/uff-2000/archive/uff-a-legacy-of-peter-phoenix-2000-03-13.html::J::d65b6445", 1],
  ["promotions/rspwf/archive/classified-074-audio-show-host.html::J::d6b2131d", 1],
  ["promotions/awi/archive/awi-armageddon-97-pt-3-1997-08-14.html::J::d6d8ad75", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-07-12-pt2of3.html::J::d6d8ad75", 1],
  ["promotions/euwc/archive/huge-news-for-the-euwc-roster-2004-11-26.html::J::d6e60473", 1],
  ["promotions/nwf-entity-g/archive/nwf-entity-g-format-change-1997-12-04.html::J::d7ff1b9d", 1],
  ["promotions/rspw/archive/rspw-frequently-unasked-questions-2000-10-01.html::J::d81cf040", 1],
  ["promotions/wca/archive/wca-theatre-of-war-1-23-1997-01-24.html::J::d9881932", 1],
  ["promotions/xvwo-1997/archive/xvwo-fed-directory-excerpt-1997-09-25.html::J::d9ee4059", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-mewf-2000-09-18.html::J::da1b24c3", 1],
  ["promotions/rspwf/archive/fed-directory-burning-spirit-pro-wrestling.html::J::da5581fc", 1],
  ["promotions/vwa-2000/archive/vwa-recruitin-drive-2000-01-06.html::J::da899ed9", 1],
  ["promotions/aiw-internet-1997/archive/aiw-grand-reopening-1997-05-30.html::J::daab4e0a", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::db4383fb", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-09-04.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-10-23.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-12-04.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-1-of-3-overview-1995-12-25.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-3-of-3-the-independent-federations-1995-09-04.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-3-of-3-the-independent-federations-1995-09-18.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-3-of-3-the-independent-federations-1995-10-10.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-3-of-3-the-independent-federations-1995-10-23.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-3-of-3-the-independent-federations-1995-12-04.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/rspwf-faq-3-of-3-the-independent-federations-1995-12-25.html::J::dba0e819", 1],
  ["promotions/rspwf/archive/fed-directory-the-championship-wrestling-federation.html::J::dba7b3c4", 1],
  ["promotions/npwa-nanet/archive/npwa-mayhem-1998-05-25.html::J::dcd887d9", 1],
  ["promotions/world-net-wrestling-1999/archive/wnw-worldnet-join-1999-05-11.html::J::dd4b7ebb", 1],
  ["promotions/scwa/archive/still-need-wrestlers-1997-06-07.html::J::dd7375d2", 1],
  ["promotions/fwlnet/archive/fwlnet-blacklist-owa-2001-03-29.html::J::ddd1969c", 1],
  ["promotions/decwf-1999/archive/decwf-1999-federation-information-1999-02-04.html::J::de33c0e0", 1],
  ["promotions/scwf-nov-2001/archive/scwf-nov-2001-roster-spots-open-2002-04-20.html::J::def5f65f", 1],
  ["promotions/rspwf/archive/a-rp-to-read-critique-comment-on-whatever-2000-08-09.html::J::e03815ea", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::e05c1313", 1],
  ["promotions/twf-titan-2002/archive/twf-deadly-games-ppv-results-2002-07-20.html::J::e14e9567", 1],
  ["promotions/rspwf/archive/free-agent-bubba-logan-2000-05-07.html::J::e1c9eeed", 1],
  ["promotions/uwc-beyondreason-2000/archive/uwc-community-notices-2000.html::J::e1c9eeed", 1],
  ["promotions/uwc-beyondreason-2000/archive/uwc-hey-its-a-uwc-ppv-2000-05-17.html::J::e1c9eeed", 1],
  ["promotions/uwc-beyondreason-2000/archive/uwc-talent-from-uwc-looking-for-work-2000-06-04.html::J::e1c9eeed", 1],
  ["promotions/rpca-2000/archive/come-and-join-rpca-2000-02-29.html::J::e21daed5", 1],
  ["promotions/xwa-association-2000/archive/xwa-association-2000-ewrestling-with-an-attitude-2000-06-17.html::J::e2a8479f", 1],
  ["promotions/hcw-hardcore-1997/archive/hcw-hotline-report-1997-04-26.html::J::e31a30ea", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::e3bc51a5", 1],
  ["promotions/msew/archive/msew-msew-still-accepting-new-wrestlers-to-help-test-the-imw-system-1997-09-19.html::J::e3df0f7b", 1],
  ["promotions/msew/archive/msew-need-help-testing-1997-09-17.html::J::e3df0f7b", 1],
  ["promotions/icwa-feb-2001/archive/icwa-opens-its-doors-2001-02-09.html::J::e430b2c2", 1],
  ["promotions/rspwf/archive/fed-directory-wrestlng-tv.html::J::e44312dd", 1],
  ["promotions/cyberslam/archive/eslam-105-cew-cew-hires-two-executives.html::J::e48235dd", 1],
  ["promotions/wca/archive/wca-theatre-of-war-5-19-1997-05-21.html::J::e5086f3b", 1],
  ["promotions/glhw-1999/archive/glhw-1999-monday-night-carnage-1999-10-05.html::J::e587d993", 1],
  ["promotions/efw-2001/archive/efw-2001-recruiting-2002-02-01.html::J::e609500c", 1],
  ["promotions/twf-titan-2002/archive/twf-heat-wave-results-posted-2002-08-28.html::J::e6320069", 1],
  ["promotions/uwf-mar96/archive/are-you-a-good-roleplayer-1997-09-18.html::J::e6563fcc", 1],
  ["promotions/owf-aug-2001/archive/owf-aug-2001-owo-last-man-standing-2001-09-11.html::J::e684df2f", 1],
  ["promotions/rspwf/archive/fwf-recruiting-fwf-roleplay-just-a-sample-of-the-talent-we-got-1999-04-15.html::J::e6bebc62", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::e6cbecb1", 1],
  ["promotions/hwa-entity-f/archive/hwa-1997-12-26-i-own-this-fed.html::J::e6d8de3e", 1],
  ["promotions/rspwf/archive/new-fed-with-no-flashing-1997-07-21.html::J::e75f6063", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::e77b89e7", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-hardcore-wrestling-organisation-hwo-2000-09-18.html::J::e7b0d6b3", 1],
  ["promotions/cwo/rp/cwo-tuesday-night-fever-4-8-97.html::J::e860f773", 1],
  ["promotions/uwwf-entity-b/archive/join-the-uwwf-1997-12-30.html::J::e897a501", 1],
  ["promotions/usiwwf/archive/join-the-usiwwf-1997-05-27.html::J::e94aa6bc", 1],
  ["promotions/icw-online-2002/archive/icw-online-2002-judging-2002-06-21.html::J::e96d26aa", 1],
  ["promotions/wvw-2001/archive/wvw-2001-exciting-new-fed-2001-01-26.html::J::e9fde19b", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-10-05-hour1.html::J::ea41c7aa", 1],
  ["promotions/icew/archive/hardcore-saturday-night-1997-08-17-5-of-5.html::J::ea55df11", 1],
  ["promotions/cwo/archive/cwo-report-3-2-97.html::J::ea71fbce", 1],
  ["promotions/show-2-2002/archive/show-2-2002-07-17.html::J::eaacf7ef", 1],
  ["promotions/cwo/archive/cwo-recruitment-2000-05-14.html::J::ebcea00a", 1],
  ["promotions/bcw-newa/archive/bcw-recruitment-1999-02-06.html::J::ec4c9f49", 1],
  ["promotions/gwa-aol-1997/archive/gwa-wide-wide-wrestling-1996-10-13.html::J::ed31fd85", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-the-all-world-wrestling-league-2000-09-18.html::J::edde0d1b", 1],
  ["promotions/wcwf-world-class-2000/archive/wcwf-world-class-site-review-2000-02-09.html::J::ee2e7fd6", 1],
  ["promotions/cwo/rp/tuesday-night-fever-11-4-97-hour-2-part-two.html::J::ee3be0de", 1],
  ["promotions/uwf-mar96/archive/uwf-tuesday-night-thrashings-1997-07-10.html::J::ee785c71", 1],
  ["promotions/cwo/rp/tuesday-night-fever-7-15-97-hour-1.html::J::ef1c52a5", 1],
  ["promotions/swa-super-1999/archive/swa-super-founding-1999-02-07.html::J::efdc71fd", 1],
  ["promotions/wwz-2001/archive/wwz-house-show-2001-11-11.html::J::f03d2c9c", 1],
  ["promotions/awa-hkstar-1998/archive/awa-hkstar-first-anniversary-1999-05-25.html::J::f06bb5a0", 1],
  ["promotions/nwa-north-american-2001/archive/nwa-north-american-2001-meltdown-links-2001-06-21.html::J::f079069f", 1],
  ["promotions/efw-2/archive/efw2-angles-1997-02-21-a.html::J::f0d8bf08", 1],
  ["promotions/efw-2/archive/efw2-bloodlust-report-1997-02-22.html::J::f0d8bf08", 1],
  ["promotions/efw-2/archive/efw2-hardcore-tv-preview-1997-02-10.html::J::f0d8bf08", 1],
  ["promotions/efw-2/archive/efw2-problem-with-some-posts-1997-02-21.html::J::f0d8bf08", 1],
  ["promotions/efw-2/archive/efw2-where-ya-gotta-be-extreme-just-to-job-1997-03-31.html::J::f0d8bf08", 1],
  ["promotions/efw-3/archive/efw-where-ya-gotta-be-extreme-just-to-job-1997-03-31.html::J::f0d8bf08", 1],
  ["promotions/swf-signature-2001/archive/swf-signature-2001-monday-night-2001-11-26.html::J::f0f8ad45", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::f2bc46fd", 1],
  ["promotions/gpw-global-1999/archive/gpw-genesis-1999-10-25.html::J::f3680df1", 1],
  ["promotions/twf-titan-2002/archive/twf-new-e-fed-recruiting-2002-07-19.html::J::f3acc0d5", 1],
  ["promotions/twa-total-2001/archive/twa-total-looking-for-good-handlers-2002-01-11.html::J::f41b2f6f", 1],
  ["promotions/chz/archive/chz-the-new-chz-is-open-2001-04-20.html::J::f5c91421", 1],
  ["promotions/ewa-elite-1996/archive/ewa-elite-1996-league-faq-1996-04-02.html::J::f5ca649a", 1],
  ["promotions/wwo/archive/wwo-saturday-night-1996-12-01.html::J::f6b8ff05", 1],
  ["promotions/rspwf/archive/rookie-rp-please-critique-and-1999-10-26.html::J::f78c358b", 1],
  ["promotions/iwc-international-2000/archive/armageddon-critique-2000-08-01.html::J::f9700b51", 1],
  ["promotions/niwf-1998/archive/niwf-2002-schedule-of-events-06-19-2002-06-19.html::J::f9a440e7", 1],
  ["promotions/cwo/archive/cwo-fever-announcement-2002-04-11.html::J::f9b2efe8", 1],
  ["promotions/cgwl/archive/cgwl-fed-1997-02-14.html::J::fad358e7", 1],
  ["promotions/wwa-entity-c/archive/join-the-wwa-1997-07-13.html::J::fc55e571", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::ffe66bde", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::fffaae50", 1],
  // ---- lane JSWEEP3 (2026-12-02): TIER 2 of the FED-OWN class of the standing rule-J
  // backlog, on the key list RE-CUT after the reader JSWEEPV2's HOLD on tier 2.
  // It is added ON TOP of tier 1; the installer refuses unless tier 1's 875 entries already
  // stand in this map.
  // Key: {served document}::J::{fp of the value}, the shape PF_EXCLUDE already uses.
  // THE RULE SERVED: a federation's own published site address is the fed's record, not a
  // person's home page (D544/D545; RED956 verdict 4(a)).
  // THE CLASSING RULE for tier 2, as narrowed here: a key is kept only when the value's
  //   ACCOUNT segment (the ~user, the free-host tenant, or the member subdomain) CARRIES THE
  //   WING'S OWN TOKEN, and every account segment standing before the ~ is fed-named or
  //   structural. Rule A's ~root truncation and rule D's "a site word and a wing token anywhere
  //   within four lines" are not grounds on their own.
  // THE NUMERIC BRANCH IS GONE FROM TIER 2. Under the earlier cut a nameless numeric
  //   neighbourhood address was kept with no name test at all, and the reader JSWEEPV2 found one
  //   such key excusing a wrestler's (handler's) own home page, named in the THIRD person on a
  //   card's commissioner line, which the first-person self-address cue cannot see (1 wrong-way
  //   in 170 keys read). A numeric neighbourhood account is now excused only where the registry
  //   itself records it as the wing's site -- which is tier 1, where all 875 kept keys are
  //   registry-proved down to the account segment.
  // ALSO DROPPED, as in tier 1: every key on a line that carries a SECOND distinct J value (the
  //   gate reports only the first match per line, so excusing the first would hide the second
  //   from every sweep for good), and every key whose value stands within two lines of a
  //   first-person self-address cue.
  // MEASURED: tier 2 811 of 1,167 keys kept, 1,030 items on 787 served documents; 356 keys /
  //   421 items dropped, every one of them a fed's address at worst -- a dropped key costs a
  //   correction wave or a later read and exposes no one.
  // NOT CLEARED BY A READER AS THIS FILE STANDS: the 811-key cut is the reader JSWEEPV2's own
  //   smallest fix and this lane re-derived it independently, but no lane has yet read a fresh
  //   sample of these 811 in page context. That read is owed before the ! line.
  // THIS FILE: tier 2, 811 entries.
  ["promotions/ace-1999/archive/ace-handbook-2000-05-13.html::J::e0553744", 1],
  ["promotions/ace-1999/archive/ace-reopening-2000-05-13.html::J::e603a71d", 1],
  ["promotions/ace-1999/archive/ace-still-seeking-wrestlers-2000-07-29.html::J::e603a71d", 1],
  ["promotions/ace-1999/archive/ace-web-page-2000-07-27.html::J::e603a71d", 1],
  ["promotions/afw-2000/archive/afw-online-2000-08-04.html::J::d1261d8c", 1],
  ["promotions/alpha-wrestling-alliance-1998/archive/alpha-wrestling-alliance-needs-talent-1998-03-19.html::J::3e25e0bb", 1],
  ["promotions/apwf-2000/archive/nudey-efed-2000-06-03.html::J::21769b53", 1],
  ["promotions/aswa-sanfrancisco-2000/archive/aswa-sf-now-accepting-2000-05-07.html::J::e6585541", 1],
  ["promotions/awa-arizona-2001/archive/awa-arizona-2001-still-looking-2001-06-18.html::J::54727dab", 1],
  ["promotions/awa-arizona-2001/archive/awa-arizona-2001-still-recruiting-2001-06-09.html::J::54727dab", 1],
  ["promotions/awa-arizona-2001/archive/awa-arizona-2001-still-recruiting-2001-06-09.html::J::bc9d9fa3", 1],
  ["promotions/awf-action-1997/archive/awf-action-1997-returns-need-more-members-2001-04-29.html::J::c032f519", 1],
  ["promotions/awf-cruiserweight-2001/archive/awf-cruiserweight-2001-for-the-cruisers-2001-04-11.html::J::b7080344", 1],
  ["promotions/awf-cruiserweight-2001/archive/awf-cruiserweight-2001-mid-south-kings-2001-08-28.html::J::18c0ddc7", 1],
  ["promotions/awmc/archive/agw-2000-midyear-awards.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-cheap-shots-2000-05-21.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-cheap-shots-2000-05-27.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-faq-v1-2000-05-30.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-global-warfare-2000-05-29.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-global-warfare-2000-06-05.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-global-warfare-2000-06-12.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-update-150-2000-05-18.html::J::05290d41", 1],
  ["promotions/awmc/archive/agw-update-151-2000-05-30.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-03-03.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-03-19.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-03-23.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-03-26.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-03-31.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-04-02.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-04-21.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-04-27.html::J::05290d41", 1],
  ["promotions/awmc/archive/cheap-shots-2000-05-07.html::J::05290d41", 1],
  ["promotions/awmc/archive/cruise-control-iii-2000-05-14.html::J::05290d41", 1],
  ["promotions/awmc/archive/cruise-control-iii-final-card-2000-05-09.html::J::05290d41", 1],
  ["promotions/awmc/archive/faq-v4-2000-02-20.html::J::f591fa2a", 1],
  ["promotions/awmc/archive/press-conference-2000-05-09.html::J::05290d41", 1],
  ["promotions/awmc/archive/seeking-staff-2000-01-12.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-137-2000-03-01.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-138-2000-03-05.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-139-2000-03-20.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-140-2000-03-29.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-141-2000-04-02.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-142-2000-04-10.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-143-2000-04-11.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-144-2000-04-15.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-145-2000-04-18.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-146-2000-04-27.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-146-2000-04-27.html::J::d4eeeb6f", 1],
  ["promotions/awmc/archive/update-148-2000-05-06.html::J::05290d41", 1],
  ["promotions/awmc/archive/update-148-2000-05-06.html::J::d4eeeb6f", 1],
  ["promotions/awmc/archive/website-updated-2000-04-22.html::J::05290d41", 1],
  ["promotions/awp/archive/awp-breakdown-2001-11-25.html::J::7bcc57a1", 1],
  ["promotions/bjwc-2000/archive/bjwc-billy-jay-s-wrestling-company-live-ppv-s-2000-05-12.html::J::3117317b", 1],
  ["promotions/bjwc-2000/archive/bjwc-s-riot-card-2000-08-14.html::J::d6fc276a", 1],
  ["promotions/bjwc-2000/archive/the-bjwc-goes-intrafed-2000-06-14.html::J::3117317b", 1],
  ["promotions/blaze-joshi-2000/archive/blaze-joshi-website-2000-01-19.html::J::3d914dfb", 1],
  ["promotions/blaze-joshi-2000/archive/blaze-joshi-website-2000-01-19.html::J::6ea5dce3", 1],
  ["promotions/bscw/archive/bscw-detonation-ppv-preview-2000-08-23.html::J::fc0e9239", 1],
  ["promotions/bscw/archive/bscw-from-pillar-to-post-2000-07-15.html::J::fc0e9239", 1],
  ["promotions/bscw/archive/bscw-from-pillar-to-post-2000-08-18.html::J::fc0e9239", 1],
  ["promotions/bscw/archive/bscw-thursday-night-blockbuster-1999-06-24.html::J::a7b5c0fb", 1],
  ["promotions/bscw/archive/bscw-tuesday-night-terror-2000-07-15.html::J::fc0e9239", 1],
  ["promotions/bscw/archive/bscw-tuesday-night-terror-2000-07-18.html::J::fc0e9239", 1],
  ["promotions/bscw/archive/bscw-tuesday-night-terror-2000-07-25.html::J::fc0e9239", 1],
  ["promotions/bscw/archive/bscw-tuesday-night-terror-2000-08-02.html::J::fc0e9239", 1],
  ["promotions/bscw/archive/bscw-tuesday-wednesday-night-terror-2000-08-10.html::J::fc0e9239", 1],
  ["promotions/cal-coalition-2001/archive/cal-coalition-2001-constitution-2001-10-31.html::J::f8f62bbc", 1],
  ["promotions/cal-coalition-2001/archive/cal-coalition-2001-founding-narrative-2001-10-15.html::J::f8f62bbc", 1],
  ["promotions/cal-coalition-2001/archive/cal-coalition-2001-opening-for-a-fed-2001-10-25.html::J::3e26b16d", 1],
  ["promotions/cal-coalition-2001/archive/cal-coalition-2001-opening-for-a-fed-2001-10-25.html::J::f8f62bbc", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-12th-part-1-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-12th-part-2-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-12th-part-3-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-12th-part-4-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-12th-part-5-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-5th-part-1-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-5th-part-2-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-5th-part-3-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-5th-part-4-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-california-2000/archive/ccw-california-tv-week-of-may-5th-part-5-of-5.html::J::e50f52bd", 1],
  ["promotions/ccw-cyberspace/archive/ccw-cyberspace-ssn-preview-1999-12-12.html::J::72701e31", 1],
  ["promotions/ccw-cyberspace/archive/ccw-cyberspace-underground-1999-12-09.html::J::72701e31", 1],
  ["promotions/ccw-cyberspace/archive/ccw-is-your-e-fed-best-2000-01-12.html::J::72701e31", 1],
  ["promotions/ccw-cyberspace/archive/ccw-reopens-2003-09-18.html::J::cd446e86", 1],
  ["promotions/cew-central-florida-2000/archive/cew-central-florida-application-2000-03-05.html::J::25974de1", 1],
  ["promotions/cew-central-florida-2000/archive/cew-central-florida-handbook-2000-02-14.html::J::25974de1", 1],
  ["promotions/cew-central-florida-2000/archive/cew-the-return-2001-05-23.html::J::25974de1", 1],
  ["promotions/cew-central-florida-2000/archive/cew-the-return-2001-05-23.html::J::6acb6c65", 1],
  ["promotions/cew-central-florida-2000/rp/cew-central-florida-talkin-jive-2000-02-25.html::J::25974de1", 1],
  ["promotions/cewa-feb-2001/archive/cewa-feb-2001-monday-night-mayhem-2001-07-16.html::J::3bfccb28", 1],
  ["promotions/cewa-feb-2001/archive/cewa-feb-2001-monday-night-mayhem-2001-08-20.html::J::3bfccb28", 1],
  ["promotions/cewa-feb-2001/archive/cewa-feb-2001-ppv-american-invasion-2001-07-30.html::J::3bfccb28", 1],
  ["promotions/crwe-2000/archive/crwe-faq-2000-08-22.html::J::77a8faee", 1],
  ["promotions/cwa-canadian-2001/archive/cwa-canadian-2001-new-fed-2001-03-06.html::J::c80182c4", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-leaving-las-vegas-announcement-2000-04-13.html::J::dc520530", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-looking-for-wrestlers-2000-02-05.html::J::7ab80fbd", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-sabotage-030500-announcement-2000-03-06.html::J::b4fdef89", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-sabotage-031200-announcement-2000-03-12.html::J::6137c8ac", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-sabotage-031900-announcement-2000-03-19.html::J::977862d7", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-sabotage-040200-announcement-2000-04-02.html::J::407199fb", 1],
  ["promotions/cwa-cwa2k-2000/archive/cwa-cwa2k-sabotage-043000-announcement-2000-05-01.html::J::86cd4c3f", 1],
  ["promotions/cwf-serial-1997/archive/cwf-serial-founding-1997-05-28.html::J::63266c78", 1],
  ["promotions/cwf-serial-1997/archive/cwf-serial-serial-fed-starter-1997-05-30.html::J::63266c78", 1],
  ["promotions/cwu-feb-2001/archive/cwu-opens-doors-2001-02-24.html::J::2bcb42cd", 1],
  ["promotions/dwf-deathow-1998/archive/dwf-deathow-join-an-established-fed-2000-09-01.html::J::1a7a1d7e", 1],
  ["promotions/dwf-motr/archive/dwf-motr-a-woman-2000-04-30.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-blast-from-the-past-2-curtis-vs-case-2002-07-22.html::J::b7cb3843", 1],
  ["promotions/dwf-motr/archive/dwf-motr-huge-news-signings-2000-04-28.html::J::d5dfd594", 1],
  ["promotions/dwf-motr/archive/dwf-motr-master-of-the-ring-iii-announcement-2000-04-29.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-now-taking-applications-2000-09-22.html::J::d5dfd594", 1],
  ["promotions/dwf-motr/archive/dwf-motr-one-more-added-2000-04-30.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-promo-and-history-2000-04-26.html::J::d5dfd594", 1],
  ["promotions/dwf-motr/archive/dwf-motr-recruiting-and-the-roster-2000-09-25.html::J::b7cb3843", 1],
  ["promotions/dwf-motr/archive/dwf-motr-reopening-and-motr-v-pentagon-pain-2002-07-22.html::J::b7cb3843", 1],
  ["promotions/dwf-motr/archive/dwf-motr-selection-show-press-release-2000-05-07.html::J::d5dfd594", 1],
  ["promotions/dwf-motr/archive/dwf-motr-they-signed-styles-2000-04-30.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-total-annihilation-i-2000-04-03.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-total-annihilation-i-2000-04-03.html::J::d5dfd594", 1],
  ["promotions/dwf-motr/archive/dwf-motr-total-annihilation-i-announcement-2000-03-13.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-update-2000-03-13.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-update-2000-04-07.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-update-2000-04-10.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-update-2000-04-10.html::J::d5dfd594", 1],
  ["promotions/dwf-motr/archive/dwf-motr-update-2000-10-08.html::J::b7cb3843", 1],
  ["promotions/dwf-motr/archive/dwf-motr-update-9-27-2000-09-26.html::J::b7cb3843", 1],
  ["promotions/dwf-motr/archive/dwf-motr-war-of-attrition-motr-iii-final-card-2000-06-20.html::J::2b0a52c3", 1],
  ["promotions/dwf-motr/archive/dwf-motr-webpage-and-app-2000-04-30.html::J::d5dfd594", 1],
  ["promotions/dwf-motr/archive/dwf-motr-website-has-moved-2000-09-26.html::J::b7cb3843", 1],
  ["promotions/dwf-motr/archive/dwf-motr-website-has-moved-2000-09-26.html::J::d5dfd594", 1],
  ["promotions/dzw-2001/archive/be-a-part-of-our-pilot-episode-2001-08-26.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/critique-2001-09-03.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/danger-zone-pilot-episode-2001-09-03.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/danger-zone-sept-11-2001-09-11.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/first-real-audio-show-2001-08-25.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/real-audio-show-updated-2001-09-07.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/roster-2001-08-29.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/seeking-puroresu-mainstays-2001-08-28.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/seeking-puroresu-singles-us-tags-2001-09-03.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/still-need-apps-2001-08-23.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/update-aug25-2001-08-25.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/update-aug27-2001-08-27.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/update-sep3-2001-09-03.html::J::16d8d5f7", 1],
  ["promotions/dzw-2001/archive/website-up-2001-08-22.html::J::16d8d5f7", 1],
  ["promotions/eiw-1999/archive/eiw-1999-in-your-face-1999-11-04.html::J::8f30211b", 1],
  ["promotions/eiwl-ehw-2000/archive/eiwl-ehw-site-launch-2000-07-09.html::J::00475dd9", 1],
  ["promotions/elw-east-league-2002/archive/elw-coming-soon-2002-04-17.html::J::df825b52", 1],
  ["promotions/elw-east-league-2002/archive/elw-house-show-results-2002-05-07.html::J::df825b52", 1],
  ["promotions/elw-east-league-2002/archive/elw-wednesday-night-fight-card-2002-05-07.html::J::df825b52", 1],
  ["promotions/empire-sports-2001/archive/empire-sports-2001-blatant-beg-2001-04-12.html::J::77a0c11b", 1],
  ["promotions/empire-sports-2001/archive/empire-sports-2001-what-makes-us-different-2001-03-29.html::J::77a0c11b", 1],
  ["promotions/emwc/archive/emwc-after-an-evening-1998-01-28.html::J::40485608", 1],
  ["promotions/emwc/archive/emwc-an-evening-posting-problems-1998-03-10.html::J::40485608", 1],
  ["promotions/emwc/archive/emwc-the-new-card-is-up-1998-01-27.html::J::40485608", 1],
  ["promotions/emwc/archive/emwc-the-official-web-page-is-open-1998-01-27.html::J::40485608", 1],
  ["promotions/emwo/archive/saturday-night-live-hour-1-part-1-1998-06-13.html::J::8092b4fa", 1],
  ["promotions/emwo/archive/saturday-night-live-preview-show-1-part-1-1998-06-13.html::J::8092b4fa", 1],
  ["promotions/emwo/rp/tuesday-terror-1998-06-23.html::J::8092b4fa", 1],
  ["promotions/euwa/archive/euwa-come-to-the-euwa-2000-04-15.html::J::ee0a1935", 1],
  ["promotions/euwa/archive/euwa-looking-for-exec-types-2000-04-23.html::J::ee0a1935", 1],
  ["promotions/euwa/archive/euwa-recruitment-postings-2000.html::J::3f6cf5d5", 1],
  ["promotions/euwa/archive/euwa-recruitment-postings-2000.html::J::ee0a1935", 1],
  ["promotions/euwa/archive/euwa-reopens-for-the-new-millennium-2000-02-20.html::J::ee0a1935", 1],
  ["promotions/euwa/archive/euwa-the-return-y2k-2000-03-08.html::J::ee0a1935", 1],
  ["promotions/ewa-1998/archive/ewa-1998-faq-v1-0-2000-03-30.html::J::bf0a7c0f", 1],
  ["promotions/ewa-1998/archive/ewa-1998-faq-v1-1-2000-05-05.html::J::bf0a7c0f", 1],
  ["promotions/ewc-english-2000/archive/ewc-handbook-2001-07-29.html::J::28d1fd27", 1],
  ["promotions/ewc-english-2000/archive/ewc-restructuring-2001-07-26.html::J::28d1fd27", 1],
  ["promotions/ewcw-worldwide-2002/archive/ewcw-worldwide-join-2002-12-18.html::J::082be16c", 1],
  ["promotions/ewg/archive/new-fed-to-start-soon-1997-09-18.html::J::29f1626f", 1],
  ["promotions/ewo-eastern-2001/archive/ewo-eastern-2001-sample-match-2001-01-23.html::J::9d695256", 1],
  ["promotions/ewo-eastern-2001/archive/ewo-eastern-2001-website-launch-2001-01-18.html::J::9d695256", 1],
  ["promotions/faw/archive/faw-become-an-affiliate-2001.html::J::61e20f04", 1],
  ["promotions/faw/archive/faw-boards-bestrps-i-guess-i-ll-start.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-fb-it-could-work.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-fb-my-thoughts-about-fiw.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-fb-my-thoughts-about-panic.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-general-to-prez-tom-about-ptc.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-all-read-important-bio-info.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-everyone-read-expecially-johnson-and-mortician.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-guess-at-who-i-am-try-it.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-hello-friend-of-a-rper-here-just-checking-site.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-light-heavy-weight-divison.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-light-heavyweight-title-match-prez-read.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-my-music.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-on-faw-is-war.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-question.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-read-8493.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-roster-bios.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-tournament-all-read.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-you-folks-might-want-to-see-this.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-oocb-you-folks-might-want-to-see-this.html::J::f02a59d3", 1],
  ["promotions/faw/archive/faw-boards-ratings-i-want-to-join-faw-am-i-good-enough.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-ratings-my-latest-rp-i-want-evryones-opinion-very-much.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-ratings-my-roleplays-3977.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-ratings-new-faw-design-ratings.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-ratings-rate-my-latest-rp-on-the-rp-board-please.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-signmatch-a-match-3482.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-signmatch-for-the-next-ppv.html::J::73194c48", 1],
  ["promotions/faw/archive/faw-boards-suggestions-about-the-new-page.html::J::73194c48", 1],
  ["promotions/fwa-hypermart-2000/archive/a-new-fed-2000-06-29.html::J::529a5641", 1],
  ["promotions/fwlnet/archive/fwlnet-blacklist-fwlnet-site-stolen-2001-03-24.html::J::57a4d32f", 1],
  ["promotions/fwlnet/archive/fwlnet-fed-review-primetime-championship-wrestling-2001-03-12.html::J::247054b5", 1],
  ["promotions/fwlnet/archive/fwlnet-general-why-do-so-many-feds-copy-the-fwl-iwos-design-2001-03-28.html::J::57a4d32f", 1],
  ["promotions/fwlnet/archive/fwlnet-top-1000-and-wrestle-1000-lists-1999-10-12.html::J::8f35a95d", 1],
  ["promotions/fwo-fans-1998/rp/suck-it-trebek-2000-09-02.html::J::e274f756", 1],
  ["promotions/gcw-mwc-tripod-1998/archive/gcw-mwc-tripod-1998-looking-for-e-feds-1998-10-31.html::J::bc8457fb", 1],
  ["promotions/gcwo-mar-2001/archive/gcwo-new-fed-2001-03-13.html::J::4203668d", 1],
  ["promotions/gcwo-mar-2001/archive/gcwo-please-check-it-out-2001-03-16.html::J::4203668d", 1],
  ["promotions/gdwa/archive/home-page.html::J::6ea5dce3", 1],
  ["promotions/giwf-jun-2001/archive/giwf-jun-2001-come-join-2001-06-01.html::J::a2c221a4", 1],
  ["promotions/giwf-jun-2001/archive/giwf-jun-2001-new-fed-needs-recruits-2001-06-05.html::J::a2c221a4", 1],
  ["promotions/gnwc-1999/archive/best-fed-unknown-to-you-2000-08-13.html::J::b9b59e34", 1],
  ["promotions/gnwc-1999/archive/gnwc-handbook-v1-1-2000-01-26.html::J::a79a3326", 1],
  ["promotions/gpw-global-1999/archive/gpw-duel-on-the-dunes-2000-2000-04-23.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-duel-on-the-dunes-2000-lineup-2000-04-12.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-faq-v1-1999-10-18.html::J::83af97b4", 1],
  ["promotions/gpw-global-1999/archive/gpw-future-fight-2000-2000-01-16.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-future-fight-2000-lineup-2000-01-09.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-genesis-1999-10-25.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-1999-10-30.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-01-09.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-01-22.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-03-04.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-03-11.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-03-18.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-03-25.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-04-01.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-04-08.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-04-29.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-05-06.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-invasion-2000-05-13.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-1999-10-28.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-1999-11-01.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-1999-11-07.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-1999-11-15.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-1999-11-29.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-1999-12-13.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-1999-12-21.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-01-02.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-01-16.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-01-30.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-02-13.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-02-20.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-02-27.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-03-05.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-04-30.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-global-skyline-report-2000-05-07.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-interviews-1999-11-10.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-1999-11-07.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-1999-11-15.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-1999-12-13.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-01-03.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-03-05.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-03-19.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-03-26.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-04-02.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-04-09.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-04-16.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-04-30.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-05-07.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-2000-05-14.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-black-sunday-1999-11-01.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-the-11th-hour-1999-12-20.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-meltdown-turkey-time-terror-1999-11-29.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-1999-11-25.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-1999-12-01.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-1999-12-18.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-03-07.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-03-14.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-03-16.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-03-21.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-03-23.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-03-29.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-04-04.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-04-06.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-04-11.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-shockwave-2000-05-09.html::J::92c99b94", 1],
  ["promotions/gpw-global-1999/archive/gpw-weekly-line-ups-1999-10-25.html::J::92c99b94", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-a-few-roster-spots-open-2001-09-17-2001-09-17.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-fightfest-2001-10-31-part5-2001-10-31.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-fightfest-correction-2001-11-01.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-information-packet-2001-09-12.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-let-the-games-begin-2001-08-06.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-please-read-2001-09-16.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-roleplaying-tutorial-2001-09-27.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-10-02-2001-10-02.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-10-09-2001-10-09.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-10-16-2001-10-16.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-10-23-2001-10-23.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-11-06-2001-11-06.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-11-13-2001-11-13.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-11-27-2001-11-27.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-12-04-2001-12-04.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-titans-2001-12-11-2001-12-11.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-upcoming-cards-2001-09-24-2001-09-24.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-update-2001-10-02-2001-10-02.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-update-2001-10-10-2001-10-10.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-update-2001-10-16-2001-10-16.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/archive/gwc-grand-update-2001-10-24-2001-10-24.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-still-goin-2001-11-27-2001-11-27.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-still-goin-2001-12-12-2001-12-12.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-10-01-2001-10-01.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-10-08-2001-10-08.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-10-15-2001-10-15.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-10-24-2001-10-24.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-10-29-2001-10-29.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-11-05-2001-11-05.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-11-12-2001-11-12.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-12-03-2001-12-03.html::J::c5bdf2f6", 1],
  ["promotions/gwc-grand-2001/rp/gwc-grand-voices-2001-12-11-2001-12-11.html::J::c5bdf2f6", 1],
  ["promotions/gwf-1997/archive/founding-announcement.html::J::efa1138c", 1],
  ["promotions/gwf-sep-2001/archive/gwf-sep-2001-looking-for-talent-and-writers-2001-09-01.html::J::261ccddb", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-06-09-99-sledge-re-air-2001-02-24.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-graphics-update-2001-03-01.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-handbook-update-2001-02-28.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-handbook-v1-55-2001-03-04.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-1-2001-02-25.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-10-2001-03-18.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-3-2001-03-01.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-4-2001-03-03.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-5-2001-03-05.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-6-2001-03-07.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-7-2001-03-09.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-inferno-8-2001-03-12.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-magazine-2-2001-03-06.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-magazine-3-2001-03-16.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-seeking-new-talent-2001-02-23.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-sledge-2001-03-14.html::J::38885838", 1],
  ["promotions/hammer-wrestling-2001/archive/hammer-wrestling-2001-website-launch-2001-02-23.html::J::38885838", 1],
  ["promotions/hcw-hardcore-1997/archive/hcw-british-invasion-1997-07-01.html::J::02adba1f", 1],
  ["promotions/hiwf-entity-e-1998/archive/hiwf-faq-2001-05-01.html::J::c87bbf7a", 1],
  ["promotions/hiwf-entity-e-1998/archive/hiwf-members-wanted-2001-04-13.html::J::c87bbf7a", 1],
  ["promotions/hiwf-entity-e-1998/archive/superstar-challenge-2001-05-25.html::J::c87bbf7a", 1],
  ["promotions/hw-hellfire-2001/archive/hw-hellfire-2001-accepting-applications-2001-12-22.html::J::152807dd", 1],
  ["promotions/hw-hellfire-2001/archive/hw-hellfire-2001-founding-2001-12-17.html::J::0bd92a32", 1],
  ["promotions/icbinr/archive/icbinr-iowa-slamfest-1999-03-21-part-2.html::J::829b0aa5", 1],
  ["promotions/icbinr/archive/icbinr-iowa-smackdown-1999-02-21-part-4.html::J::829b0aa5", 1],
  ["promotions/icbinr/archive/icbinr-iowa-smackdown-main-event-1999-05-18.html::J::829b0aa5", 1],
  ["promotions/icbinr/archive/icbinr-iowa-squared-circle-1999-02-07-part-2.html::J::829b0aa5", 1],
  ["promotions/icbinr/archive/icbinr-iowa-squared-circle-1999-04-17-part-2.html::J::829b0aa5", 1],
  ["promotions/icw-bloodspread-2000/archive/icw-bloodspread-pays-cash-2000-03-05.html::J::1e1050d1", 1],
  ["promotions/icw-bloodspread-2000/archive/icw-bloodspread-roleplayer-of-month-2000-02-25.html::J::1e1050d1", 1],
  ["promotions/icw-insane-dec1997/archive/icw-insane-dec1997-handbook-v1-1-1999-09-14.html::J::34482408", 1],
  ["promotions/icw-insane-dec1997/archive/icw-insane-dec1997-world-title-tournament-1999-09-20.html::J::34482408", 1],
  ["promotions/icwa-alliance-2000/archive/icwa-magazine-issue1-2000-03-13.html::J::1e9750ff", 1],
  ["promotions/icwa-feb-2001/archive/icwa-results-writers-needed-2001-03-19.html::J::789790ea", 1],
  ["promotions/icwa-feb-2001/archive/icwa-we-are-open-2001-03-18.html::J::789790ea", 1],
  ["promotions/iew-angelfire-2000/archive/iew-angelfire-writer-wanted-2000-01-06-2000-01-06.html::J::1e839131", 1],
  ["promotions/iew-tripod-2000/archive/iew-tripod-founding-2000-04-06-2000-04-06.html::J::ca9ea711", 1],
  ["promotions/iew-tripod-2000/archive/iew-tripod-handbook-2000-11-24-2000-11-24.html::J::ca9ea711", 1],
  ["promotions/iew-tripod-2000/archive/iew-tripod-invasion-2000-04-12-2000-04-12.html::J::ca9ea711", 1],
  ["promotions/iicw/archive/iicw-faq-2000-09-27.html::J::027ad602", 1],
  ["promotions/iicw/archive/iicw-recruitment-september-2000-2000-09-26.html::J::027ad602", 1],
  ["promotions/iicw/archive/iicw-weekend-war-16-september-2000-2000-09-26.html::J::027ad602", 1],
  ["promotions/iicw/archive/iicw-weekend-war-23-september-2000-2000-09-26.html::J::027ad602", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::40485608", 1],
  ["promotions/inwi/archive/inwi-1999-final-ppv-night-one-ffa.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-1999-final-ppv-night-one.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-1999-final-ppv-night-three-ffa.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-1999-final-ppv-night-two-ffa.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-1999-final-ppv-night-two.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-groundhog-was-punted-ii-1999-01-31.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-groundhog-was-punted-ii-free-4-all-1999-01-31-part-5.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-groundhog-was-punted-ii-press-conference-1999-01-30-part-3.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-hall-of-fame-ceremonies-1999-03-17-part-8.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1998-12-01-part-5.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1998-12-08-part-6.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1999-01-05-part-6.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1999-02-09-part-7.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1999-02-16-part-6.html::J::fddc5fff", 1],
  ["promotions/inwi/archive/inwi-two-year-anniversary-press-conference-1999-03-18-part-4.html::J::fddc5fff", 1],
  ["promotions/iwa-entertheiwa-2003/archive/deadly-sins-2-ppv-2003-07-10.html::J::3a8f2d03", 1],
  ["promotions/iwa-onlythestrong-2000/archive/only-the-strong-survive-preview-2000-01-12.html::J::da27b4cb", 1],
  ["promotions/jpa-2000/archive/jpa-arrival-lineup-2000-10-19.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-arrival-results-2000-10-28.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-01-20.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-01-27.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-02-03.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-02-10.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-02-17.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-02-24.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-03-03.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-battle-start-2001-03-10.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-fukuoka-hakata-star-lanes-2001-01-31.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-hachiiuji-multipurpose-hall-2001-01-15.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-hamamatsu-gymnasium-2001-01-22.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-kobe-self-defense-hall-2001-01-25.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-kumamoto-gymnasium-2001-02-01.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-kyoto-kbs-hall-2001-01-28.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-mie-yokka-australia-memorial-hall-2001-01-26.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-niigata-phase-2001-01-20.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-odahara-arena-sub-arena-2001-01-19.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-osaka-prefectural-gym-2-2001-01-27.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-ryogoku-line-up-2001-01-25.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-shiga-prefectural-gym-2001-01-29.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-shizuoka-shin-messe-2001-01-21.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-shizuoka-updated-card-2001-01-13.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-tokyo-differ-ariake-2001-01-13.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-tokyo-ryogoku-sumo-hall-2001-02-03.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-tour-line-ups-2001-01-01.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-coronation-yokosuka-athletics-meeting-hall-2001-01-18.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-flash-bulletin-2000-10-25-2000-10-25.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-january-coronation-tour-2000-12-29.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-chiba-narita-gymnasium-2001-05-08.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-chiba-public-park-gymnasium-2001-05-07.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-dates-and-line-ups-2001-03-19.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-joetsu-welfare-ministry-meeting-hall-2001-05-16.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-quick-weekend-results-2001-05-13.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-roster-and-schedule-2001-04-30.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-tokyo-differ-ariake-2001-05-06.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-tokyo-korakuen-hall-2001-05-14.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-toyama-higashitoyama-gymnasium-2001-05-15.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-junior-struggle-weekend-and-monday-results-2001-05-21.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-press-release-2001-02-01.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-press-release-2001-02-16.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-press-release-2001-02-24.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-press-release-2001-03-05.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-press-release-new-talents-signed-2001-01-25.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-press-release-shaw-out-taylor-challenger-2001-03-16.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-press-release-yamato-speaks-out-2001-05-06.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-riki-fudo-interview-ryo-inoue-2001-04-23.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-akita-prefectural-gym-2001-03-03.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-chugoku-okayama-budokan-2001-03-10.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-fukuoka-hakata-star-lanes-2001-03-16.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-full-tour-line-ups-2001-02-17.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-hiroshima-higashi-ward-sports-center-2001-03-11.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-hokkaido-hakodate-citizens-gym-2001-02-28.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-kumamoto-gymnasium-2001-03-19.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-miyagi-sendai-gymnasium-2-2001-02-27.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-morioka-iwate-prefectural-gym-2001-03-06.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-ookawa-industrial-meeting-hall-2001-03-17.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-oyamoto-factory-gymnasium-2001-03-21.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-ryogoku-line-up-2001-03-17.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-saitama-tota-sports-center-2001-03-22.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-sapporo-teisen-hall-2001-03-01.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-tokushima-municipal-gym-2001-03-14.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-tokyo-differ-ariake-2001-02-24.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-tokyo-korakuen-hall-2001-03-04.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-tokyo-ryogoku-sumo-hall-2001-03-24.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-tour-schedule-2001-01-15.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-yamagata-tsuoka-city-gym-2001-02-26.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-royal-series-yamaguchi-yanai-gymnasium-2001-03-13.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-still-alive-roster-and-tour-info-2001-04-22.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-tokyo-sports-wire-2001-05-07.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-website-and-roster-updated-2001-01-07.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-website-up-2000-10-14.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-website-updated-2001-01-28.html::J::39700290", 1],
  ["promotions/jpa-2000/archive/jpa-website-updated-2001-02-18.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-01-06.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-01-09.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-01-12.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-01-17.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-01-18.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-01-20.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-01-29.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-02-01.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-02-02.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-02-19.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-02-21.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-02-22.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-02-23.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-02-24.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-01.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-03.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-06.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-10.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-12.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-16.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-20.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-22.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-03-24.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-05-04.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-05-06.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-05-07.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-05-10.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-05-14.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-flash-bulletin-2001-05-16.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-press-conference-ryo-inoue-2001-02-15.html::J::39700290", 1],
  ["promotions/jpa-2000/rp/jpa-press-conference-shinji-nakata-2001-03-16.html::J::39700290", 1],
  ["promotions/kwf-keystone-2002/archive/kwf-looking-for-applicants-2002-02-02.html::J::7d659513", 1],
  ["promotions/lvpwa-1999/archive/will-be-missed-2000-09-29.html::J::b7cb3843", 1],
  ["promotions/mawl-philadelphia-2000/archive/annihilation-2000-part-one-2000-05-07.html::J::f8ba6849", 1],
  ["promotions/mawl-philadelphia-2000/archive/annihilation-2000-part-two-2000-05-07.html::J::f8ba6849", 1],
  ["promotions/mawl-philadelphia-2000/archive/breaking-point-2000-04-08-hour-one.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/breaking-point-2000-04-08-hour-two.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/breaking-point-2000-04-15-hour-one.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/breaking-point-2000-04-15-hour-two.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/breaking-point-2000-05-27.html::J::f8ba6849", 1],
  ["promotions/mawl-philadelphia-2000/archive/currently-recruiting-2000-04-17.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/flash-card-2000-05-25.html::J::f8ba6849", 1],
  ["promotions/mawl-philadelphia-2000/archive/flash-card-2000-06-06.html::J::0ffe9afe", 1],
  ["promotions/mawl-philadelphia-2000/archive/flash-card-2000-06-09.html::J::0ffe9afe", 1],
  ["promotions/mawl-philadelphia-2000/archive/flash-card-2000-06-13.html::J::0ffe9afe", 1],
  ["promotions/mawl-philadelphia-2000/archive/flash-card-2000-06-16.html::J::0ffe9afe", 1],
  ["promotions/mawl-philadelphia-2000/archive/four-spots-open-2000-04-01.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/recruiting-drive-2000-03-04.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/still-recruiting-2000-03-06.html::J::736b1c23", 1],
  ["promotions/mawl-philadelphia-2000/archive/still-time-to-join-2000-03-19.html::J::736b1c23", 1],
  ["promotions/mcwf-midcanada-1999/archive/mcwf-information-pamphlet-2000-02-20.html::J::af561639", 1],
  ["promotions/mcwf-midcanada-1999/archive/mcwf-seeking-talent-2000-01-21.html::J::af561639", 1],
  ["promotions/mhw-mile-high-2002/archive/mhw-recruiting-drive-2002-06-14.html::J::5519f6a3", 1],
  ["promotions/mwc-modern-2002/archive/mwc-modern-players-guidebook-2002-01-17.html::J::5f71e993", 1],
  ["promotions/nawa-angelfire-2000/archive/check-out-the-nawa-2000-05-12.html::J::79b14ba1", 1],
  ["promotions/nawa-angelfire-2000/archive/check-out-the-nawa-correction-2000-05-12.html::J::79b14ba1", 1],
  ["promotions/nawc-council-1999/archive/poll-2000-03-16.html::J::e4391ed1", 1],
  ["promotions/nawc-council-1999/archive/return-to-greatness-2000-07-01.html::J::bf187c6d", 1],
  ["promotions/nawc-council-1999/archive/were-back-for-good-2000-06-13.html::J::0ffe9afe", 1],
  ["promotions/nawc-council-1999/archive/were-back-for-good-2000-06-13.html::J::bf187c6d", 1],
  ["promotions/nawf-jul-2002/archive/nawf-opens-its-doors-2002-07-24.html::J::17033b2a", 1],
  ["promotions/nawf-mastersofthemat-2000/archive/nawf-fed-of-the-future-2000-01-05.html::J::93ca41fb", 1],
  ["promotions/nawf-mastersofthemat-2000/archive/nawf-magazine-issue-3-2000-01-16.html::J::93ca41fb", 1],
  ["promotions/ncw-nashville-2002/archive/ncw-live-press-conference-2002-03-26.html::J::d0e829f8", 1],
  ["promotions/ncw-nashville-2002/archive/ncw-nashville-faq-v1-1-2002-03-26.html::J::d0e829f8", 1],
  ["promotions/ncw-nashville-2002/archive/ncw-nashville-faq-v1-2-2002-03-27.html::J::d0e829f8", 1],
  ["promotions/ncw-nashville-2002/archive/ncw-wrestlers-needed-classic-style-fed-2002-03-26.html::J::d0e829f8", 1],
  ["promotions/ncwa-aug-1997/archive/ncwa-fed-looking-for-new-talent-2001-01-27.html::J::5d81a438", 1],
  ["promotions/ncwa-aug-1997/archive/ncwa-looking-for-new-members-2001-02-12.html::J::5d81a438", 1],
  ["promotions/ncwa-newclassic-2000/archive/ncwa-still-in-business-reply-2000-04-24.html::J::46c40097", 1],
  ["promotions/nefw/archive/nefw-looking-for-members-2002-08-22.html::J::db78ff48", 1],
  ["promotions/nefw/archive/nefw-wednesday-heart-attack-1999-01-20.html::J::ec5f4f1c", 1],
  ["promotions/nefw/archive/nefw-wednesday-heart-attack-1999-02-10.html::J::ec5f4f1c", 1],
  ["promotions/newa/archive/a-show-for-the-rspwf-to-enjoy-2000-02-23.html::J::f902a69a", 1],
  ["promotions/newa/archive/where-tradition-rules-2000-05-09.html::J::b9ee2478", 1],
  ["promotions/newf-concordnh-2000/archive/newf-concordnh-looking-2000-03-26.html::J::1e342bc5", 1],
  ["promotions/newf-concordnh-2000/archive/newf-concordnh-looking-for-handlers-2000-07-13.html::J::1e342bc5", 1],
  ["promotions/niwf-1998/archive/niwf-2001-40-wrestlers-top-200-2001-01-05.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-hardcore-edge-01-21-2001-01-21.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-hardcore-edge-01-21-2001-01-21.html::J::ffd5dc4c", 1],
  ["promotions/niwf-1998/archive/niwf-2001-hardcore-edge-01-28-2001-01-28.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-hardcore-edge-01-28-2001-01-28.html::J::ffd5dc4c", 1],
  ["promotions/niwf-1998/archive/niwf-2001-match-writers-wanted-2001-01-26.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-match-writers-wanted-2001-01-26.html::J::ffd5dc4c", 1],
  ["promotions/niwf-1998/archive/niwf-2001-news-rumors-01-10-2001-01-10.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-news-rumors-01-17-2001-01-17.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-pez-factory-relaunch-2001-01-04.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-return-of-the-fed-2001-01-01.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-royal-rumble-call-2001-01-10.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-update-01-08-2001-01-08.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-update-schedule-01-15-2001-01-15.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-update-schedule-01-22-2001-01-22.html::J::ae0ecfa1", 1],
  ["promotions/niwf-1998/archive/niwf-2001-update-schedule-01-22-2001-01-22.html::J::ffd5dc4c", 1],
  ["promotions/niwf-1998/archive/niwf-2001-vocal-explosions-01-20-2001-01-20.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-vocal-explosions-01-20-2001-01-20.html::J::ae0ecfa1", 1],
  ["promotions/niwf-1998/archive/niwf-2001-vocal-explosions-01-27-2001-01-27.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2001-vocal-explosions-01-27-2001-01-27.html::J::f46cf62a", 1],
  ["promotions/niwf-1998/archive/niwf-2001-we-pay-our-wrestlers-2001-01-08.html::J::89844294", 1],
  ["promotions/niwf-1998/archive/niwf-2002-news-rumors-06-21-2002-06-21.html::J::252c6094", 1],
  ["promotions/niwf-1998/archive/niwf-2002-news-schedule-of-events-06-25-2002-06-25.html::J::252c6094", 1],
  ["promotions/niwf-1998/archive/niwf-2002-rankings-and-new-website-2002-06-19.html::J::252c6094", 1],
  ["promotions/nmw-hypermart-2001/archive/nmw-hypermart-2001-new-millennium-wrestling-2001-10-16.html::J::01d92cb8", 1],
  ["promotions/nmw-hypermart-2001/archive/nmw-hypermart-2001-pandemonium-results-2001-10-30.html::J::ddb63026", 1],
  ["promotions/nmw-hypermart-2001/archive/nmw-hypermart-2001-quality-talent-wanted-2001-10-24.html::J::01d92cb8", 1],
  ["promotions/old-school-wrestling-alliance-2000/archive/oswa-new-webpage-2000-02-13.html::J::7c22bc3d", 1],
  ["promotions/owe-2001/archive/owe-2001-fedheads-and-free-agents-2001-06-23.html::J::c34c459d", 1],
  ["promotions/owf-netfirms-2002/archive/owf-netfirms-accepting-single-applications-2002-07-24.html::J::f87969a4", 1],
  ["promotions/owl-hypermart-2000/archive/owl-hypermart-2000-come-join-the-owl-2000-02-20.html::J::db595e28", 1],
  ["promotions/pcw/archive/pcw-turmoil-3-2000-10-10.html::J::247054b5", 1],
  ["promotions/pcwf-productions-2000/archive/join-the-pcwf-2000-03-25.html::J::e6dadbf0", 1],
  ["promotions/pcwf-productions-2000/archive/looking-for-free-agents-2000-03-27.html::J::e6dadbf0", 1],
  ["promotions/pow-professional-2000/archive/pow-y2kade-ppv-2000-01-01.html::J::892c6591", 1],
  ["promotions/pwf-pacific-2001/archive/pwf-pacific-2001-looking-for-creative-talent-2001-05-04.html::J::e6039166", 1],
  ["promotions/raw-carolina-2001/archive/ballpark-bedlam-07-07-01-2001-07-07.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/battle-on-the-beach-06-16-01-2001-06-24.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/capital-city-conflict-08-21-01-2001-08-21.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/carolina-thunder-07-18-01-2001-07-20.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/carolina-thunder-07-28-01-2001-07-28.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/check-out-raw-c-2001-05-21.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/criminal-intent-06-06-01-2001-06-06.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/dog-day-afternoon-08-05-01-2001-08-05.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/faq-and-application-v1-2-2002-01-02.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/faq-v-1-2-2001-07-24.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/from-the-archives-carolina-thunder-1985-2001-07-20.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/grand-strand-slam-06-26-01-2001-06-27.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/house-show-06-29-01-2001-06-29.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/house-show-07-20-01-2001-07-21.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/like-what-you-just-saw-2001-02-07.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/raw-carolina-2001-02-07.html::J::aa313035", 1],
  ["promotions/raw-carolina-2001/archive/raw-carolina-you-know-you-wanna-2001-07-30.html::J::aa313035", 1],
  ["promotions/raw-ewu-2000/archive/battlezone-2000-07-05.html::J::21640c5a", 1],
  ["promotions/raw-ewu-2000/archive/looking-for-fresh-talent-2000-07-05.html::J::21640c5a", 1],
  ["promotions/raw-ewu-2000/archive/raw-at-war-2000-07-29.html::J::21640c5a", 1],
  ["promotions/raw-ewu-2000/archive/raw-at-war-2000-07-29.html::J::921e7868", 1],
  ["promotions/raw-ewu-2000/archive/raw-website-update-2000-06-25.html::J::21640c5a", 1],
  ["promotions/raw-ewu-2000/archive/raw-website-update-2000-06-25.html::J::921e7868", 1],
  ["promotions/rawf-radical-american-2002/archive/rawf-is-open-2002-12-25.html::J::6f6c8e64", 1],
  ["promotions/rawf-radical-american-2002/archive/rawf-now-taking-applications-2002-12-31.html::J::6f6c8e64", 1],
  ["promotions/rewf-jul-1999/archive/rewf-menace-to-society-1998-12-20.html::J::dd4c975e", 1],
  ["promotions/rewf/archive/rewf-september-18th-war-posted-2002-09-18.html::J::4a64fd90", 1],
  ["promotions/rewf/archive/rewf-sunday-night-results-2002-08-18.html::J::4a64fd90", 1],
  ["promotions/rewf/archive/rewf-war-debut-2002-08-13.html::J::1e00576c", 1],
  ["promotions/rewf/archive/rewf-war-results-2002-08-21.html::J::4a64fd90", 1],
  ["promotions/rewf/archive/rewf-wrestlefest-battle-royal-2002-10-05.html::J::4a64fd90", 1],
  ["promotions/rewf/archive/rewf-xtreme-results-2002-09-22.html::J::4a64fd90", 1],
  ["promotions/rsp-ringside-seat-2002/archive/rsp-looking-for-people-2002-03-23.html::J::23f1d0b0", 1],
  ["promotions/rsp-ringside-seat-2002/archive/rsp-ringside-rants-4-pt1-2002-04-04.html::J::23f1d0b0", 1],
  ["promotions/rsp-ringside-seat-2002/archive/rsp-ringside-rants-4-pt2-2002-04-04.html::J::23f1d0b0", 1],
  ["promotions/rsp-ringside-seat-2002/archive/rsp-update-1-2002-03-12.html::J::23f1d0b0", 1],
  ["promotions/rspwf/archive/critique-dangerous-william-devonshire-rp-2001-12-01.html::J::c5bdf2f6", 1],
  ["promotions/rspwf/archive/critique-of-roleplay-2000-12-11.html::J::b7cb3843", 1],
  ["promotions/rspwf/archive/fed-directory-new-internet-wrestling-federation.html::J::89844294", 1],
  ["promotions/rspwf/archive/free-agent-top-gun-ben-tuckwell-2000-05-03.html::J::736b1c23", 1],
  ["promotions/rspwf/archive/rp-crit-another-devonshire-rp-2001-11-20.html::J::c5bdf2f6", 1],
  ["promotions/rspwf/archive/sample-rp-eugene-sparks-robinson-2000-01-21.html::J::83af97b4", 1],
  ["promotions/rspwf/archive/william-devonshire-rp-critique-please-2001-11-19.html::J::c5bdf2f6", 1],
  ["promotions/rwl-2000/archive/rwl-wrestling-promotion-needs-you-2000-07-30.html::J::a86a520f", 1],
  ["promotions/sccw-nwc-1999/archive/nwc-interpromotional-ppv-purgatory-2000-02-10.html::J::3e0faa41", 1],
  ["promotions/scwf-2000/archive/scwf-writers-wanted-2000-04-10.html::J::2ee48615", 1],
  ["promotions/scwf-supreme-1996/archive/scwf-supreme-1996-free-agents-looking-for-a-league-2001-02-06.html::J::eae0646c", 1],
  ["promotions/scwf-supreme-1996/archive/scwf-supreme-1996-new-federation-2001-02-20.html::J::eae0646c", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-faq-2000-02-24.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-faq-now-open-2000-02-25.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-faq-recruitment-drive-2000-02-25.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-slamdance-2000-02-22.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-update-1999-12-25.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-update-2000-01-10.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-update-2000-01-26.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-update-bulletin-1999-12-01.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-web-page-updated-2000-01-11.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-web-page-updated-2000-02-23.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/archive/shootfire-web-page-upgraded-2000-02-07.html::J::f767f041", 1],
  ["promotions/shootfire-pro-1999/rp/shootfire-off-the-chain-2000-02-26.html::J::8eb64ced", 1],
  ["promotions/shootfire-pro-1999/rp/shootfire-off-the-chain-2002-07-23.html::J::5a3a7e70", 1],
  ["promotions/sjpw/archive/frank-a-marano-jr-ppv-1998-01-16-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/frank-a-marano-jr-ppv-1998-01-16-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/frank-a-marano-jr-ppv-1998-01-17-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/frank-a-marano-jr-ppv-1998-01-17-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/frank-a-marano-jr-ppv-1998-01-18-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/frank-a-marano-jr-ppv-1998-01-18-hour-2-part-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/frank-a-marano-jr-ppv-1998-01-18-hour-2-part-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/metro-1998-02-08.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-10may1997.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-01-29-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-01-29-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-02-05-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-02-05-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-02-15-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-02-15-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-02-22-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-02-22-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-03-01-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-03-01-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-03-08-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-03-08-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-05-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-05-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-12-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-12-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-19-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-1998-04-19-hour-2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/ring-wars-3may1997.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-08-03.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-08-09.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-08-17.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-08-24.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-08-31.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-10-05-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-10-12-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-after-dark-1997-10-12-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-battlecade-97-control-center-special-1997-06-06-pt3of3.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-battlecade-97-ppv-1997-06-07-pt4of4.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-control-center-1997-06-10.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-control-center-1997-07-25.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-control-center-1997-08-10.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-control-center-1997-09-01.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-control-center-1997-10-01.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-flashback-1998-09-26.html::J::380afd32", 1],
  ["promotions/sjpw/archive/sjpw-flashback-1998-10-03.html::J::0b4e5c3f", 1],
  ["promotions/sjpw/archive/sjpw-flashback-1998-10-09.html::J::380afd32", 1],
  ["promotions/sjpw/archive/sjpw-flashback-1998-10-17.html::J::380afd32", 1],
  ["promotions/sjpw/archive/sjpw-invasion-usa-ppv-1997-11-07-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-metro-1997-10-03.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-metro-1997-10-10.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-metro-1997-10-17.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-metro-1997-10-24.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-metro-1997-11-16.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-metro-1997-12-12.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-metro-1998-09-27-pt1.html::J::380afd32", 1],
  ["promotions/sjpw/archive/sjpw-metro-1998-09-27-pt2.html::J::380afd32", 1],
  ["promotions/sjpw/archive/sjpw-metro-1998-10-04.html::J::380afd32", 1],
  ["promotions/sjpw/archive/sjpw-metro-1998-10-13-pt1.html::J::c6a0cad3", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-05-17-pt2of2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-05-25-pt2of2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-05-30-pt2of2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-06-11.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-06-20.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-06-27.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-07-02.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-07-07.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-07-12-pt3of3.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-07-26-pt3of3.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-08-15.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-08-27.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-09-03.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-10-08-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-10-08-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-10-15-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-10-24-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-10-24-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-11-23-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-11-23-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-11-30-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-11-30-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-12-07-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-12-07-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-12-15-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-1997-12-15-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-ring-wars-pre-ppv-special-1997-09-07-pt2of2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-super-j-crown-tournament-ppv-1997-09-21-hour1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-super-j-crown-tournament-ppv-1997-09-21-hour2.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-super-j-crown-tournament-ppv-1997-09-21-hour3.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-super-j-crown-tournament-ppv-free-for-all-1997-09-21.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/sjpw-tsunami-1998-10-11-pt1.html::J::c6a0cad3", 1],
  ["promotions/sjpw/archive/sjpw-tsunami-1998-10-11-pt2.html::J::0b4e5c3f", 1],
  ["promotions/sjpw/archive/sjpw-tsunami-1998-10-18-pt2.html::J::c6a0cad3", 1],
  ["promotions/sjpw/archive/sjpw-tsunami-1998-10-18-pt4.html::J::c6a0cad3", 1],
  ["promotions/sjpw/archive/wrestlefest-1998-03-22-ffa.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/wrestlefest-1998-03-22-hour-1.html::J::02adba1f", 1],
  ["promotions/sjpw/archive/wrestlefest-1998-03-22-hour-2.html::J::02adba1f", 1],
  ["promotions/slwa-2000/archive/slwa-currently-recruiting-2000-04-30.html::J::d4eeeb6f", 1],
  ["promotions/slwa-2000/archive/slwa-indy-fed-application-2000-05-01.html::J::d4eeeb6f", 1],
  ["promotions/swa-hypermart-2000/archive/founding-notice-2000-01-01.html::J::f882b5a8", 1],
  ["promotions/swa-hypermart-2000/archive/recruitment-you-wont-regret-it-2000-01-02.html::J::de32f69c", 1],
  ["promotions/swa-superior-2000/archive/seeking-roleplayers-2000-05-14.html::J::64bf3ba0", 1],
  ["promotions/swa-superior-2000/archive/seeks-talent-2000-05-18.html::J::64bf3ba0", 1],
  ["promotions/swa-superior-2000/archive/world-tournament-recruitment-2000-05-10.html::J::64bf3ba0", 1],
  ["promotions/swa-tripod-2000/archive/looking-for-tag-teams-2000-07-25.html::J::ce91c715", 1],
  ["promotions/swf-signature-2001/archive/swf-signature-2001-handlers-wanted-2001-11-04.html::J::54cf7564", 1],
  ["promotions/swf-signature-2001/archive/swf-signature-2001-handlers-wanted-2001-11-06.html::J::54cf7564", 1],
  ["promotions/swf-signature-2001/archive/swf-signature-2001-roster-spots-left-2001-11-09.html::J::54cf7564", 1],
  ["promotions/swf-strikezone-2000/archive/swf-strikezone-join-today-2000-08-15.html::J::038c61c2", 1],
  ["promotions/sxw-2000/archive/new-sxw-wrestling-federation-reply-2001-06-05.html::J::6484d058", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-1-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-10-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-11-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-2-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-3-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-4-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-5-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-6-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-7-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-8-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-friday-night-fury-may-2001-part-9-of-11-2001-05-04.html::J::e4550235", 1],
  ["promotions/sxw-2000/archive/sxw-is-the-w3rd-in-ewrestling-2001-08-31.html::J::6484d058", 1],
  ["promotions/sxw-2000/archive/sxw-wednesday-night-live-2001-part-1-of-7-2001-05-16.html::J::8f641f49", 1],
  ["promotions/sxw-2000/archive/sxw-wednesday-night-live-2001-part-2-of-7-2001-05-16.html::J::8f641f49", 1],
  ["promotions/sxw-2000/archive/sxw-wednesday-night-live-2001-part-3-of-7-2001-05-16.html::J::8f641f49", 1],
  ["promotions/sxw-2000/archive/sxw-wednesday-night-live-2001-part-4-of-7-2001-05-16.html::J::8f641f49", 1],
  ["promotions/sxw-2000/archive/sxw-wednesday-night-live-2001-part-5-of-7-2001-05-16.html::J::8f641f49", 1],
  ["promotions/sxw-2000/archive/sxw-wednesday-night-live-2001-part-6-of-7-2001-05-16.html::J::8f641f49", 1],
  ["promotions/sxw-2000/archive/sxw-wednesday-night-live-2001-part-7-of-7-2001-05-16.html::J::8f641f49", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-1-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-2-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-3-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-4-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-5-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-6-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-7-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-8-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/sxw-2000/archive/sxw-x-trememania-2001-part-9-of-9-2001-05-02.html::J::ca415a0f", 1],
  ["promotions/triumph-2001/archive/triumph-2001-handbook-v1-1-2001-03-20.html::J::542cd933", 1],
  ["promotions/tsc-1999/archive/tsc-superstar-saturday-1999-12-27.html::J::51afb590", 1],
  ["promotions/ucw-underground-2002/archive/ucw-underground-now-open-2002-06-26.html::J::732702a7", 1],
  ["promotions/uffml-2000/archive/uffml-handbook-2000-03-12.html::J::dad817d2", 1],
  ["promotions/uffml-2000/archive/uffml-handbook-2000-03-12.html::J::e68ae6d1", 1],
  ["promotions/uiwa-2001/archive/uiwa-2001-opening-its-doors-2001-02-17.html::J::e3b9bc42", 1],
  ["promotions/ujpw-2002/archive/ujpw-first-signings-2002-05-24.html::J::75a9e03c", 1],
  ["promotions/ujpw-2002/archive/ujpw-gauging-interest-2002-05-23.html::J::75a9e03c", 1],
  ["promotions/ujpw-2002/archive/ujpw-last-call-updated-roster-2002-06-01.html::J::75a9e03c", 1],
  ["promotions/ujpw-2002/archive/ujpw-more-signings-2002-05-27.html::J::75a9e03c", 1],
  ["promotions/uwc-beyondreason-2000/archive/uwc-community-notices-2000.html::J::b43167c1", 1],
  ["promotions/uwl-underground-2001/archive/uwl-underground-2001-notice-2001-02-12.html::J::30f87939", 1],
  ["promotions/uws-2000/archive/uws-recruiting-2000-04-05.html::J::a55bea7e", 1],
  ["promotions/vwf-2000/archive/new-fed-vwf-2000-01-30.html::J::258de250", 1],
  ["promotions/vwf-2000/archive/vwf-vulgar-wrestling-federation-2000-01-31.html::J::ab936cd3", 1],
  ["promotions/w4f-www-2002/archive/w4f-looking-for-new-wrestlers-2002-07-09.html::J::1f0813f0", 1],
  ["promotions/wao-2000/archive/wao-handbook-v1-2000-05-13.html::J::25578d07", 1],
  ["promotions/war-1995/archive/war-wartime-1996-11-13.html::J::25b6900b", 1],
  ["promotions/wcwf-dainja/archive/wcwf-sunday-night-superstars-9-14-from-denver-1997-09-15.html::J::0b69f008", 1],
  ["promotions/wcwf-dainja/archive/wcwf-sunday-night-superstars-9-7-from-grand-rapids-1997-09-08.html::J::0b69f008", 1],
  ["promotions/wcwf-dainja/archive/wcwf-wednesday-night-war-9-10-from-auburn-hills-1997-09-11.html::J::0b69f008", 1],
  ["promotions/wfw-jul-2001/archive/wfw-fun-fed-looking-for-talent-2001-07-12.html::J::a19eefa9", 1],
  ["promotions/wfw-jul-2001/archive/wfw-new-blood-for-the-new-year-2001-12-07.html::J::a19eefa9", 1],
  ["promotions/wfwa-2002/archive/ewc-handbook-wfwa-england-2002-02-26.html::J::1802124f", 1],
  ["promotions/wfwa-2002/archive/ewc-handbook-wfwa-england-2002-02-26.html::J::28d1fd27", 1],
  ["promotions/wfwa-2002/archive/wfwa-8-regions-and-counting-2002-01-06.html::J::1802124f", 1],
  ["promotions/wfwa-2002/archive/wfwa-calling-all-fed-heads-2002-04-14.html::J::28d1fd27", 1],
  ["promotions/wfwa-2002/archive/wfwa-international-war-promo-2002-02-10.html::J::163ea70d", 1],
  ["promotions/wfwa-2002/archive/wfwa-international-war-promo-2002-02-10.html::J::b5003fef", 1],
  ["promotions/wfwa-2002/archive/wfwa-international-wars-ppv-up-2002-02-18.html::J::ad3be482", 1],
  ["promotions/wiwf-mar-2001/archive/wiwf-mar-2001-e-fed-2001-03-21.html::J::920ffb66", 1],
  ["promotions/wod-2000/archive/warriors-of-domination-e-fed-2000-11-05.html::J::1f533c86", 1],
  ["promotions/wpcw/archive/wpcw-looking-for-writers-1997-11-26.html::J::03397248", 1],
  ["promotions/wpcw/archive/wpcw-needs-tag-teams-1997-11-20.html::J::03397248", 1],
  ["promotions/wsew-2000/archive/join-wsew-2000-03-08.html::J::b786a7eb", 1],
  ["promotions/wsew-2000/archive/wsew-handbook-2000-04-22.html::J::b786a7eb", 1],
  ["promotions/wwa-chicago-2003/archive/house-of-pain-2004-08-11.html::J::a48d0c57", 1],
  ["promotions/wwcw-chaos-2001/archive/wwcw-chaos-2001-reckoning-day-pt4-2001-07-25.html::J::718cd06c", 1],
  ["promotions/wwcw-chaos-2001/archive/wwcw-chaos-2001-staff-member-call-2001-07-16.html::J::718cd06c", 1],
  ["promotions/wwcw-chaos-2001/archive/wwcw-chaos-2001-staff-needed-2001-09-01.html::J::718cd06c", 1],
  ["promotions/wwcw-chaos-2001/archive/wwcw-chaos-2001-tuesday-night-massacre-2001-07-12.html::J::718cd06c", 1],
  ["promotions/wwo-sim-2004/archive/wwo-easter-extravaganza-2002-03-31.html::J::45081b8b", 1],
  ["promotions/wwo-sim-2004/archive/wwo-easter-extravaganza-2002-03-31.html::J::f58c7941", 1],
  ["promotions/wwo-sim-2004/archive/wwo-newsgroup-needing-a-fed-reply-2002-01-16.html::J::f58c7941", 1],
  ["promotions/wwo-sim-2004/archive/wwo-wednesday-night-war-2002-03-20.html::J::f58c7941", 1],
  ["promotions/xgw-2000/archive/xgw-recruiting-2000-04-14.html::J::2e4045c3", 1],
  ["promotions/xrd-2001/archive/xrd-2001-full-contact-tournament-2002-01-19.html::J::8e8d3405", 1],
  ["promotions/xwec-2000/archive/xwec-join-now-2000-04-29.html::J::d4eeeb6f", 1],
  ["promotions/xwec-2000/archive/xwec-new-e-fed-currently-recruiting-2000-04-23.html::J::d4eeeb6f", 1],
  ["promotions/xwwa-2001/archive/xwwa-2001-get-yourself-signed-2001-07-02.html::J::17279000", 1],
  ["promotions/xwwa-2001/archive/xwwa-2001-open-and-ready-2001-06-30.html::J::17279000", 1],
  ["promotions/xwwa-2001/archive/xwwa-2001-were-opening-2001-04-09.html::J::17279000", 1],
  // ---- lanes JSWEEP1 + JSWEEPV1 (reader) + JSWEEP2 (2026-12-02): the FED-OWN class of the
  // standing rule-J backlog, on the key lists RE-CUT after the reader's HOLD.
  // Key: {served document}::J::{fp of the value}, the shape PF_EXCLUDE already uses.
  // THE RULE SERVED: a federation's own published site address is the fed's record, not a
  // person's home page (D544/D545; RED956 verdict 4(a)).
  // THE CLASSING RULE, as the reader set it and this lane applied it: a key is kept only when
  //   the value's ACCOUNT segment (the ~user, the free-host tenant, or the member subdomain)
  //   carries the wing's own token, or is a nameless numeric neighbourhood address; EVERY
  //   account segment standing BEFORE the ~ is tested too (a fed-named ~file under a
  //   users/<handle>/ directory is a handler's account, not the fed's). Rule A's ~root
  //   truncation and rule D's "a site word and a wing token anywhere within four lines" are
  //   NOT grounds on their own.
  // ALSO DROPPED: every key on a line that carries a SECOND distinct J value (the gate reports
  //   only the first match per line, so excusing the first would hide the second for good),
  //   and every key whose value stands within two lines of a first-person self-address cue
  //   ("my home page", "I have a home page for ...") -- JSWEEP2's own narrowing, after a fresh
  //   40+40 read found one such key: a handler's own character page on a nameless numeric path.
  // MEASURED: tier 1 876 of 1,521 keys kept, tier 2 1,167 of 1,740. Two fresh 40-per-tier
  //   context reads after the re-cut (160 keys read in all across this lane and the reader):
  //   0 keys excused a person's own page. Doubt went to personal throughout: a dropped key
  //   costs a fed address (a correction wave or a later read) and exposes no one.
  // TIER 1 (registry-proved: the value, or the account directory it sits in, IS the site
  //   address this wing's own data/promotions.json or data/frontier.json row records).
  // TIER 2 (lane-read: the wing's own token stands in the value's account segment).
  // THIS FILE: tier(s) 1, 875 entries.
  ["promotions/5sw-1999/archive/5sw-newsletter-1999-12-14.html::J::21888b9b", 1],
  ["promotions/aawf-1999/archive/aawf-new-fed-looking-for-all-1999-01-17.html::J::f75f6136", 1],
  ["promotions/aawf-1999/archive/aawf-we-are-recruiting-1999-02-24.html::J::f75f6136", 1],
  ["promotions/aewa/archive/aewa-event-center-website-1996-07-31.html::J::1eca67a0", 1],
  ["promotions/agw/archive/1998-08-29-saturday-smashfest.html::J::0f859822", 1],
  ["promotions/agw/archive/free-agent-agw-closes-2000-02-02.html::J::35dff3ee", 1],
  ["promotions/agw/archive/thank-you-from-the-president-1999-12-15.html::J::35dff3ee", 1],
  ["promotions/agw/archive/the-agw-wants-you-1999-09-05.html::J::35dff3ee", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-1.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-10.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-11.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-12.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-13.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-14.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-15.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-2.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-3.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-4.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-5.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-6.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-7.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-8.html::J::7f51e027", 1],
  ["promotions/aicw/archive/dangerous-games-1998-06-28-part-9.html::J::7f51e027", 1],
  ["promotions/aicw/archive/saturday-night-heat-1998-07-11-part-1.html::J::7f51e027", 1],
  ["promotions/aicw/archive/saturday-night-heat-1998-07-11-part-2.html::J::7f51e027", 1],
  ["promotions/aicw/archive/saturday-night-heat-1998-07-11-part-3.html::J::7f51e027", 1],
  ["promotions/aicw/archive/saturday-night-heat-1998-07-11-part-4.html::J::7f51e027", 1],
  ["promotions/aicw/archive/saturday-night-heat-1998-07-11-part-5.html::J::7f51e027", 1],
  ["promotions/aicw/archive/saturday-night-heat-1998-07-11-part-6.html::J::7f51e027", 1],
  ["promotions/aicw/archive/saturday-night-heat-1998-07-11-part-7.html::J::7f51e027", 1],
  ["promotions/aiwa/archive/aiwa-civil-war-98-1998-12-31-part-1.html::J::b39ad1ea", 1],
  ["promotions/aiwa/archive/aiwa-civil-war-98-1998-12-31-part-2.html::J::b39ad1ea", 1],
  ["promotions/aiwa/archive/aiwa-civil-war-98-1998-12-31-part-3.html::J::b39ad1ea", 1],
  ["promotions/american-wrestling-association-1997/archive/awa-weekend-warriors-pt2-1996-11-27.html::J::ae4e6ffe", 1],
  ["promotions/american-wrestling-association-1997/archive/wednesday-night-warriors-ii-1997-03-07.html::J::ae4e6ffe", 1],
  ["promotions/asw-arizona-1999/archive/asw-arizona-regional-action-1999-08-27.html::J::ddc3df3e", 1],
  ["promotions/asw-arizona-1999/archive/asw-arizona-talent-search-1999-08-23.html::J::ddc3df3e", 1],
  ["promotions/aswa-utah-2000/archive/aswa-utah-federation-stealing-2000-12-06.html::J::38962a76", 1],
  ["promotions/aswa-utah-2000/archive/aswa-utah-this-and-that-2000-12-08.html::J::38962a76", 1],
  ["promotions/awa-nov-1998/archive/awa-wrestlers-needed-2000-03-05.html::J::56c4d6c5", 1],
  ["promotions/awa-nov-1998/archive/join-the-awa-2000-03-12.html::J::56c4d6c5", 1],
  ["promotions/awa-park8081-1998/archive/new-e-fed-1998-05-11.html::J::b1b0cc6a", 1],
  ["promotions/awa-steelcity-2003/archive/awa-rebuilding-2003-12-06.html::J::97d1de1d", 1],
  ["promotions/awa-steelcity-2003/archive/awa-rebuilding-2003-12-06.html::J::ddf4017f", 1],
  ["promotions/awf-american-1998/archive/awf-recruitment-1999-11-14.html::J::7b57b770", 1],
  ["promotions/awf-revolution-1999/archive/awf-revolution-reopening-1999-01-10.html::J::0b1002d3", 1],
  ["promotions/awmc/archive/update-63-1999-02-01.html::J::605f7bf5", 1],
  ["promotions/awp/archive/awp-looking-for-work-2001-11-27.html::J::1b970cbf", 1],
  ["promotions/awp/archive/awp-open-invite-best-of-the-best-2002-3-2002-01-05.html::J::801d49c8", 1],
  ["promotions/awp/archive/awp-roster-spots-open-2001-11-15.html::J::1b970cbf", 1],
  ["promotions/awp/archive/awp-seeking-applicants-faq-v3-2001-08-08.html::J::1b970cbf", 1],
  ["promotions/awp/archive/awp-weekly-update-2001-12-03.html::J::801d49c8", 1],
  ["promotions/bawf-1997b/archive/bawf-bad-to-the-bone-1997-12-30.html::J::4c14f161", 1],
  ["promotions/bawf-1997b/archive/bawf-friday-night-heat-1998-03-06.html::J::144ab4bb", 1],
  ["promotions/bawf-1997b/archive/bawf-friday-night-heat-1998-04-12.html::J::4c14f161", 1],
  ["promotions/bawf-1997b/archive/bawf-friday-night-heat-1998-05-04.html::J::4c14f161", 1],
  ["promotions/bawf-1997b/archive/bawf-friday-night-heat-1998-05-18.html::J::4c14f161", 1],
  ["promotions/bawf-1997b/archive/bawf-friday-night-heat-1998-05-22-part2.html::J::4c14f161", 1],
  ["promotions/bawf-1997b/archive/bawf-friday-night-heat-1998-05-22.html::J::4c14f161", 1],
  ["promotions/bawf-1997b/archive/bawf-mayday-massacre-1998-05-09.html::J::4c14f161", 1],
  ["promotions/bawf-1997b/archive/bawf-new-york-live-1998-04-16.html::J::4c14f161", 1],
  ["promotions/bbcw/archive/bbcw-debut-schedule.html::J::bc106b86", 1],
  ["promotions/bbcw/archive/bbcw-kliq-kollision-97-pt-2.html::J::5002fc8c", 1],
  ["promotions/bbcw/archive/bbcw-recruitment-nov30.html::J::5002fc8c", 1],
  ["promotions/bbcw/archive/bbcw-recruitment-oct28.html::J::5002fc8c", 1],
  ["promotions/bbcw/archive/bbcw-saturday-night-drive-by-1998-01-24.html::J::5002fc8c", 1],
  ["promotions/bbcw/archive/bbcw-whup-ass-wednesday-night-1998-02-18-part-2.html::J::5002fc8c", 1],
  ["promotions/bbcw/archive/cruiserweights.html::J::5002fc8c", 1],
  ["promotions/bbcw/archive/good-roleplayers.html::J::5002fc8c", 1],
  ["promotions/bbwf/archive/join-the-bbwf.html::J::973358bd", 1],
  ["promotions/bbwf/archive/looking-for-new-wrestlers.html::J::973358bd", 1],
  ["promotions/bbwf/archive/opening-of-the-bbwf.html::J::973358bd", 1],
  ["promotions/bbwf/archive/wants-new-wrestlers.html::J::973358bd", 1],
  ["promotions/bra-1999/archive/bra-1999-2001-04-14.html::J::bdc79cc7", 1],
  ["promotions/bra-1999/archive/bra-1999-2001-05-07.html::J::bdc79cc7", 1],
  ["promotions/bra-1999/archive/bra-1999-2001-06-11.html::J::bdc79cc7", 1],
  ["promotions/bra-1999/archive/bra-1999-2001-06-26.html::J::bdc79cc7", 1],
  ["promotions/bra-1999/archive/bra-1999-2001-07-01-part-2.html::J::18f0e751", 1],
  ["promotions/bra-1999/archive/bra-1999-2001-08-07-part-3.html::J::bdc79cc7", 1],
  ["promotions/bra-1999/archive/nina-larue-rp-critique-2000-09-10-b.html::J::bdc79cc7", 1],
  ["promotions/bra-1999/archive/recruiting-notice-2000-05-07-b.html::J::d7384c62", 1],
  ["promotions/bra-1999/archive/recruiting-notice-2000-07-04.html::J::d7384c62", 1],
  ["promotions/bra-1999/archive/recruiting-notice-2000-10-06.html::J::bdc79cc7", 1],
  ["promotions/brawl-1997/archive/brawl-returns-1997-07-08.html::J::132b8b03", 1],
  ["promotions/brawl-1997/archive/brawl-sample-1997-07-18.html::J::132b8b03", 1],
  ["promotions/bsw-angelfire-1999/archive/bsw-angelfire-1999-join-bsw-1999-09-22.html::J::3cf0d510", 1],
  ["promotions/bsw-angelfire-1999/archive/bsw-angelfire-1999-join-the-bsw-1999-09-20.html::J::3cf0d510", 1],
  ["promotions/bwfe-1999/archive/bwfe-recruitment-1999-06-02.html::J::21d8ca4a", 1],
  ["promotions/cawa-2000/archive/cawa-join-2000-08-01.html::J::1219d86f", 1],
  ["promotions/ccw-caliber-1999/archive/ccw-caliber-1999-ppv-website-1999-11-02.html::J::f5ce856d", 1],
  ["promotions/ccw-caliber-1999/archive/ccw-caliber-1999-web-site-open-1999-11-09.html::J::31692a1f", 1],
  ["promotions/ccw-classic-1996/archive/ccw-classic-slamfest-1997-07-09.html::J::ada39037", 1],
  ["promotions/ccw-cyberspace/archive/ccw-established-fed-looking-for-fresh-talent-2001-01-17.html::J::1e23176a", 1],
  ["promotions/ccw-cyberspace/archive/ccw-jobs-2000-09-05.html::J::9344980d", 1],
  ["promotions/ccw-cyberspace/archive/ccw-lock-down-results-2000-08-24.html::J::746d4a11", 1],
  ["promotions/ccw-cyberspace/archive/ccw-lock-down-san-antonio-2001-01-12.html::J::9344980d", 1],
  ["promotions/ccw-cyberspace/archive/ccw-lock-down-thursday-hour-1-2000-09-03.html::J::9344980d", 1],
  ["promotions/ccw-cyberspace/archive/ccw-lock-down-thursday-hour-2-2000-09-03.html::J::9344980d", 1],
  ["promotions/ccw-cyberspace/archive/ccw-lookin-for-talent-2000-09-05.html::J::9344980d", 1],
  ["promotions/ccw-cyberspace/archive/ccw-needing-wrestlers-2000-09-14.html::J::9344980d", 1],
  ["promotions/ccw-cyberspace/archive/ccw-openings-for-new-handlers-2000-08-26.html::J::9344980d", 1],
  ["promotions/ccw-cyberspace/archive/ccw-seeks-talent-2000-08-20.html::J::9344980d", 1],
  ["promotions/ccwf-1999/archive/ccwf-house-show-report-1999-03-22.html::J::a8436e21", 1],
  ["promotions/crow/archive/crow-new-members-wanted-1998-11-28.html::J::f9f65d3a", 1],
  ["promotions/crow/archive/crow-press-conference-on-return-1998-10-28.html::J::4e5bbbbe", 1],
  ["promotions/crow/archive/crow-seeking-fresh-blood-1998-10-28.html::J::4e5bbbbe", 1],
  ["promotions/cwa-cyber-1998/archive/cwa-cyber-founding-1998-05-26.html::J::895c18d1", 1],
  ["promotions/cwc-championship-1998/archive/cwc-championship-news-room-1998-07-01.html::J::f8b6bda7", 1],
  ["promotions/cwc-championship-1998/archive/cwc-championship-press-conference-1998-03-30.html::J::f0c9b666", 1],
  ["promotions/cwc-championship-1998/archive/cwc-championship-prime-time-in-north-america-1998-07-21.html::J::f8b6bda7", 1],
  ["promotions/cwc-championship-1998/archive/cwc-championship-public-exercise-1998-04-19.html::J::f8b6bda7", 1],
  ["promotions/cwc-championship-1998/archive/cwc-championship-sunday-night-madhouse-1998-05-26.html::J::f8b6bda7", 1],
  ["promotions/cwc-championship-1998/archive/cwc-championship-sunday-night-madhouse-1998-06-28.html::J::f8b6bda7", 1],
  ["promotions/cwc-championship-1998/archive/hype-night-1998-04-09.html::J::f8b6bda7", 1],
  ["promotions/cwc-coalition-1997/archive/cwc-coalition-application.html::J::e32ddb65", 1],
  ["promotions/cwc-coalition-1997/archive/cwc-coalition-open-for-wrestlers-1997-08-22.html::J::e32ddb65", 1],
  ["promotions/cwc-coalition-1997/archive/cwc-coalition-recruitment-1997-08-21.html::J::e32ddb65", 1],
  ["promotions/cwc-coalition-1997/archive/cwc-coalition-rulebook.html::J::e32ddb65", 1],
  ["promotions/cwc-continental-1998/archive/cwc-founding-recruitment-ad-1998-04-18.html::J::47805e11", 1],
  ["promotions/cwf-baja-1997/archive/cwf-baja-classic-1997-05-17.html::J::a312fbbb", 1],
  ["promotions/cwf-serial-1997/archive/cwf-serial-relaunch-1997-06-04.html::J::ad19bdd7", 1],
  ["promotions/cwo-tripod-1999/archive/cwo-tripod-1999-looking-for-wrestlers-1999-01-04.html::J::2ecaebca", 1],
  ["promotions/dcwl-demented-2002/archive/dcwl-on-location-hawaii-2003-10-17.html::J::7958241f", 1],
  ["promotions/dcwl-demented-2002/archive/dcwl-recruitment-2003-09-10.html::J::41b90fb8", 1],
  ["promotions/dcwl-demented-2002/archive/dcwl-recruitment-2003-09-10.html::J::7958241f", 1],
  ["promotions/dwf-motr/archive/dwf-motr-faq-and-application-2000-09-25.html::J::943c3ed2", 1],
  ["promotions/dwf-motr/archive/dwf-motr-motr-vi-last-call-for-entrants-2001-11-01.html::J::c7b65b0d", 1],
  ["promotions/dwf-motr/archive/dwf-motr-the-oldest-dwf-2000-09-02.html::J::943c3ed2", 1],
  ["promotions/ebw-1997/archive/ebw-bloody-1997-07-01.html::J::5f6e5b0b", 1],
  ["promotions/ebw-1997/archive/ebw-community-reaction-1997-07-02.html::J::5f6e5b0b", 1],
  ["promotions/ebw-1997/archive/ebw-new-e-fed-1997-06-30.html::J::5f6e5b0b", 1],
  ["promotions/ecwa-eventcenter-1998/archive/ecwa-sunday-night-slaughter-1998-05-03.html::J::99898f8a", 1],
  ["promotions/eeol-1999/archive/eeol-founding-1999-04-18.html::J::9adc96b1", 1],
  ["promotions/ehw-1998/archive/ehw-rules-and-application-1998-02-08.html::J::9d00c98f", 1],
  ["promotions/empire-state-1997/archive/empire-state-newa-us-heavyweight-tournament-1997-10-04.html::J::4c735058", 1],
  ["promotions/emwo/archive/final-update-1998-10-25.html::J::74b471fd", 1],
  ["promotions/emwo/archive/saturday-night-live-hour-1-part-1-1998-08-15.html::J::00440ef0", 1],
  ["promotions/emwo/archive/saturday-night-live-hour-2-part-1-1998-08-15.html::J::00440ef0", 1],
  ["promotions/emwo/archive/saturday-night-live-preview-show-part-1-1998-08-15.html::J::00440ef0", 1],
  ["promotions/emwo/rp/tuesday-terror-1998-06-23.html::J::74b471fd", 1],
  ["promotions/emwo/rp/tuesday-terror-1998-07-21.html::J::00440ef0", 1],
  ["promotions/enwa-1999/archive/enwa-title-tournaments-1999-08-24.html::J::d7449180", 1],
  ["promotions/enwo/archive/recruitment-1997-03-26.html::J::08ff0369", 1],
  ["promotions/enwo/archive/recruitment-1997-03-30.html::J::08ff0369", 1],
  ["promotions/eswa/archive/eswa-100-percent-pure-1997-11-30-part-3.html::J::4c14f161", 1],
  ["promotions/eswa/archive/eswa-holiday-havoc-1997-12-23-part-1.html::J::4c14f161", 1],
  ["promotions/eswa/archive/eswa-holiday-havoc-1997-12-23-part-3.html::J::4c14f161", 1],
  ["promotions/eswa/archive/eswa-tnt-thursday-special-1997-12-19.html::J::4c14f161", 1],
  ["promotions/eswa/rp/tour-the-national-wrestling-council.html::J::4c14f161", 1],
  ["promotions/eswp-1996/archive/eswp-recruitment-1997-12-12.html::J::b0fbb167", 1],
  ["promotions/eulw/archive/eulw-looking-for-tag-teams-and-singles-2002-11-06.html::J::4d3b45d4", 1],
  ["promotions/euwa/archive/youve-tried-the-rest-critique-1997-12-26.html::J::4978ca7b", 1],
  ["promotions/ew-news-2002/archive/ewnews-tv-guide.html::J::5a947876", 1],
  ["promotions/ewa-1998/archive/ewa-needs-wrestlers-1998-05-12.html::J::626c6317", 1],
  ["promotions/ewa-1998/archive/ewa-opens-again-1999-05-11.html::J::6ef8a37c", 1],
  ["promotions/ewa-1998/archive/ewa-reopens-all-titles-vacant-1999-05-21.html::J::6ef8a37c", 1],
  ["promotions/ewa-1998/archive/ewa-tag-teams-wanted-1998-11-20.html::J::6ef8a37c", 1],
  ["promotions/ewa-barbwirecity-1998/archive/ewa-barbwirecity-1998-needs-heavyweights-2000-08-17.html::J::4ed256e8", 1],
  ["promotions/ewa-barbwirecity-1998/archive/extreme-assault-results-1998-08-01.html::J::7916498b", 1],
  ["promotions/ewa-euro-2003/archive/extravaganza-2003-09-30.html::J::dcd64f19", 1],
  ["promotions/ewa-euro-2003/archive/extravaganza-2003-10-28.html::J::dcd64f19", 1],
  ["promotions/ewa-euro-2003/archive/night-of-the-champions-2003-09-28.html::J::dcd64f19", 1],
  ["promotions/ewa-euro-2003/archive/redemption-2003-10-26.html::J::dcd64f19", 1],
  ["promotions/ewa-euro-2003/archive/tuesdaynight-extravaganza-2003-09-16.html::J::dcd64f19", 1],
  ["promotions/ewa-euro-2003/archive/tuesdaynight-extravaganza-2003-10-21.html::J::dcd64f19", 1],
  ["promotions/ewa-oct1998b/archive/ewa-established-1998-10-23.html::J::6ec974f8", 1],
  ["promotions/ewa-rspwf/archive/ewa-extreme-realization-1996-07-30.html::J::abb34e65", 1],
  ["promotions/ewa-rspwf/archive/ewa-extreme-realization-control-center-1996-07-24.html::J::abb34e65", 1],
  ["promotions/ewa-rspwf/archive/ewa-new-website-1996-07-22.html::J::abb34e65", 1],
  ["promotions/ewa-rspwf/archive/ewa-sunday-night-rare-27-1996-07-21.html::J::abb34e65", 1],
  ["promotions/ewc-dex5-2000/archive/ewc-extreme-wrestling-corporation-2000-06-30.html::J::11e9d55a", 1],
  ["promotions/ewf-anakin-1997/archive/ewf-needs-cruiserweights-1997-07-15.html::J::f2ae01ae", 1],
  ["promotions/ewf-anakin-1997/archive/ewf-new-fed-for-good-roleplayers-1997-06-29.html::J::f2ae01ae", 1],
  ["promotions/ewf-emailwrestling-1996/archive/ewf-closing-enrollment-1996-05-29.html::J::6e7c9f2c", 1],
  ["promotions/ewf-emailwrestling-1996/archive/ewf-closure-1996-06-15.html::J::78e3c093", 1],
  ["promotions/ewf-emailwrestling-1996/archive/ewf-league-news-1996-05-28.html::J::6e7c9f2c", 1],
  ["promotions/ewwa-1994/archive/ewwa-back-for-real-1996-07-26.html::J::b4f414e7", 1],
  ["promotions/faw/archive/faw-boards-ratings-new-faw-design-ratings.html::J::00cdc944", 1],
  ["promotions/faw/archive/faw-boards-ratings-new-faw-design-ratings.html::J::b8a937ed", 1],
  ["promotions/fcw-b/archive/fcw-join-the-killerz-1997-05-21.html::J::3d5e88b4", 1],
  ["promotions/fcw-b/archive/fcw-the-killers-1997-06-22.html::J::3d5e88b4", 1],
  ["promotions/fcw-jan-1999/archive/fcw-registration-open-1999-01-23.html::J::3cb881c1", 1],
  ["promotions/fcw-jan-1999/archive/fcw-test-of-time-1999-10-24.html::J::3cb881c1", 1],
  ["promotions/ffa-toc-2002/archive/ffa-toc-hardcore-battle-royale-spots-open-2002-05-07.html::J::4082756e", 1],
  ["promotions/ffa-toc-2002/archive/ffa-toc-news-website-and-first-entrants-2002-04-03.html::J::ad293759", 1],
  ["promotions/ffa-toc-2002/archive/ffa-toc-super-8-and-card-announced-2002-05-24.html::J::6248ce36", 1],
  ["promotions/ffa-toc-2002/archive/ffa-toc-update-2002-04-07.html::J::6248ce36", 1],
  ["promotions/ffa-toc-2002/archive/ffa-toc-update-2002-04-18.html::J::6248ce36", 1],
  ["promotions/ffa-toc-2002/archive/ffa-toc-update-2002-04-28.html::J::6248ce36", 1],
  ["promotions/ffa-toc-2002/rp/ffa-toc-flash-show-2002-05-14.html::J::4082756e", 1],
  ["promotions/ffa-toc-2002/rp/ffa-toc-the-tease-2002-06-06.html::J::4082756e", 1],
  ["promotions/ffa-toc-2002/rp/ffa-toc-the-tease-week-3-2002-07-01.html::J::4082756e", 1],
  ["promotions/ffew-1996/archive/ffew-homepage-1996-06-01.html::J::fcea0162", 1],
  ["promotions/fhw/archive/fhw-seven-months-1999-01-27.html::J::7ac1c711", 1],
  ["promotions/fhw/archive/fhw-thursday-night-mayhem-1999-03-22.html::J::7ac1c711", 1],
  ["promotions/fwa-association/archive/fwa-looking-for-good-roleplayers-1997-02-17.html::J::5b745778", 1],
  ["promotions/fwa-dec-1998/archive/fwa-tropics-real-wrestler-guest-appearances-1998-12-06.html::J::3cb881c1", 1],
  ["promotions/fwl-entity-2/archive/join-the-fwl-1997-10-13.html::J::11625c69", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-supreme-wrestling-federation-2000-09-18.html::J::06cdb72f", 1],
  ["promotions/fwlnet/archive/fwlnet-network-entry-swf-we-innovate-the-rest-immitate-2000-09-18.html::J::17c3fa46", 1],
  ["promotions/fww-fire-1997/archive/recruitment-post-1997-04-02.html::J::1f6b228f", 1],
  ["promotions/g-pro-1998/archive/battle-stations-1998-12-11.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/battlefield-1998-11-15.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/battlefield-1999-01-11.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/battlefield-1999-02-21-part-10.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/battlefield-1999-02-28-part-10.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/battlefield-1999-03-07-part-10.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/cold-blood-1999-02-07-part-16.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/el-dias-de-los-muertos-1998-11-02.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/recap-1998-09-02-part-1.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/recap-1998-10-20.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/sound-off-1998-10-10.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/this-week-1-1998-08-13.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/this-week-3-1998-09-02.html::J::a71cfa47", 1],
  ["promotions/g-pro-1998/archive/this-week-4-1998-09-16.html::J::a71cfa47", 1],
  ["promotions/gcw-chaos-1998/archive/gcw-chaos-founding-1998-09-12.html::J::75badb68", 1],
  ["promotions/gcw-chaos-1998/archive/gcw-chaos-newmembers-1998-10-04.html::J::75badb68", 1],
  ["promotions/gcw-georgia-1998/archive/gcw-georgia-founding-1998-09-10.html::J::9107ac8d", 1],
  ["promotions/gcw-georgia-1998/archive/gcw-rise-to-glory-1999-08-02.html::J::4c14f161", 1],
  ["promotions/gcw-georgia-1998/archive/gcw-rise-to-glory-1999-08-02.html::J::9107ac8d", 1],
  ["promotions/gcw-livewire-2000/archive/gcw-wrestlebowl-ii-announcement-2000-07-30.html::J::a6901a76", 1],
  ["promotions/gcw-livewire-2000/rp/gcw-livewire-2000-07-24.html::J::ec5bb7fc", 1],
  ["promotions/gcwa-1999/archive/gcwa-1999-handbook-1999-06-20.html::J::bbcd74ca", 1],
  ["promotions/gdwa/archive/gdwa-call-out-2000-02-20.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-catfight-2000-03-26.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-control-center-2000-01-09.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-cow-palace-catfight-1997-08-26.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-dpn-control-center-1998-02-21.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-dpn-prematch-show-1998-04-04-part-1.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-dpn-prematch-show-1998-04-04-part-2.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-fall-moonsault-1997.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-faq-ver-1-1997.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-females-in-e-wrestling-1997.html::J::b0fbb167", 1],
  ["promotions/gdwa/archive/gdwa-females-in-e-wrestling-1997.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-founders-day-tradition-1997.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-founding-documents-1996.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-grappler-magazine-1997-05.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-icw-memorial-supercard-1997.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-monday-night-mvp-1997-06-30.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-monday-night-tease-1997-07-07.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-monday-night-tease-1997-07-28.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-mvp-1997-08-04.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-real-audio-show-2000-03-27.html::J::a5cf2505", 1],
  ["promotions/gdwa/archive/gdwa-sat-nit-special-1997-06-27.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-sat-nit-tease-1997-09-27.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-saturday-night-special-1998-02-01-part-7.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-saturday-night-tease-1997-08-30.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-saturday-night-tease-1997-09-13.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-saturday-nite-special-1997-06-07.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-saturday-nite-special-1997-09-20.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-saturday-nite-tease-1997-09-07.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-the-locker-room-1997-09-15.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1997-06-30.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1997-07-22.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1997-07-28.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1997-09-10.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1998-06-09-part-7.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1998-06-16-part-6.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1998-06-23-part-4.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-1998-06-30-part-5.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-2000-01-18.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-2000-02-01.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-2000-02-09.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-2000-03-01.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-2000-03-15.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-night-catfight-2000-04-06.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/gdwa-tuesday-nite-catfight-1997-06-16.html::J::c5b1621c", 1],
  ["promotions/gdwa/archive/icw-memorial-weekend-transition.html::J::c5b1621c", 1],
  ["promotions/giw-oct1999/archive/giw-new-indy-fed-1999-10-27.html::J::db730bdd", 1],
  ["promotions/giwf-titans-1998/archive/giwf-titans-open-call-1998-05-23.html::J::4c21de76", 1],
  ["promotions/giwf-weeklywar-1995/archive/giwf-weeklywar-1995-rankings-1996-10-12.html::J::34a8a755", 1],
  ["promotions/giwf-weeklywar-1995/archive/giwf-weeklywar-1995-website-1996-09-06.html::J::c4797073", 1],
  ["promotions/glow-1999/archive/glow-1999-computer-game-1999-05-14.html::J::626ae958", 1],
  ["promotions/glow-1999/archive/glow-genesis-99-1999-05-02.html::J::4291b94d", 1],
  ["promotions/glow-1999/archive/glow-inside-the-ropes-1999-05-01.html::J::4291b94d", 1],
  ["promotions/glow-1999/archive/glow-inside-the-ropes-1999-05-15.html::J::4291b94d", 1],
  ["promotions/glow-1999/archive/glow-inside-the-ropes-1999-12-04.html::J::4291b94d", 1],
  ["promotions/glow-1999/archive/glow-inside-the-ropes-1999-12-10.html::J::4291b94d", 1],
  ["promotions/glow-1999/archive/glow-saturday-night-hot-spot-1999-05-08.html::J::4291b94d", 1],
  ["promotions/glow-1999/archive/glow-saturday-night-hot-spot-1999-05-17.html::J::4291b94d", 1],
  ["promotions/glow-1999/archive/glow-wednesday-warfare-1999-07-07.html::J::4291b94d", 1],
  ["promotions/glw-1998/archive/glw-saturday-night-explosion-1998-02-21.html::J::7b6c00f1", 1],
  ["promotions/glw-1998/archive/glw-saturday-night-explosion-1998-02-28-part-2.html::J::4c287675", 1],
  ["promotions/glw-1998/archive/glw-saturday-night-explosion-1998-03-14-part-2.html::J::7b6c00f1", 1],
  ["promotions/glw-1998/archive/glw-saturday-night-explosion-1998-03-21-part-2.html::J::7b6c00f1", 1],
  ["promotions/gsw-1998/archive/gsw-crunch-time-1998-03-07-part-2.html::J::eeb6370d", 1],
  ["promotions/gsw-1998/archive/gsw-crunch-time-1998-03-15-part-2.html::J::eeb6370d", 1],
  ["promotions/gsw-1998/archive/gsw-crunch-time-1998-03-22-part-2.html::J::eeb6370d", 1],
  ["promotions/gsw-1998/archive/gsw-livewire-12-ppv-edition-1998-04-04.html::J::eeb6370d", 1],
  ["promotions/gsw-1998/archive/gsw-magnitude-1998-04-02.html::J::eeb6370d", 1],
  ["promotions/gsw-1998/archive/gsw-royal-rumble-1998-03-29-part-1.html::J::eeb6370d", 1],
  ["promotions/gsw-1998/archive/gsw-want-to-make-a-name-for-yourself-1998-02-26.html::J::eeb6370d", 1],
  ["promotions/gwa-aol-1997/archive/gwa-aol-reopening-ppv-1999-06-24.html::J::2103b1a0", 1],
  ["promotions/gyeah/archive/gyeah-tag-teams-1999-07-20.html::J::f2ccbd1f", 1],
  ["promotions/hcw-house-of-champions-1999/archive/hcw-wednesday-night-warfair-1999-04-01.html::J::e422139b", 1],
  ["promotions/hewf/archive/hewf-sat-night-main-event-1997-12-07.html::J::3dabcfcc", 1],
  ["promotions/hfwa/archive/hfwa-roleplayers-wanted-1997-07-15.html::J::c889ffdf", 1],
  ["promotions/hfwa/archive/hfwa-wrestling-1997-07-07.html::J::c889ffdf", 1],
  ["promotions/hfwa/archive/hfwa-writers-positions-open-1997-07-16.html::J::c889ffdf", 1],
  ["promotions/hhwo/archive/hhwo-friday-night-frenzy-1998-07-31-part-6.html::J::76031d4b", 1],
  ["promotions/hhwo/archive/hhwo-friday-night-frenzy-1998-08-07-part-6.html::J::76031d4b", 1],
  ["promotions/hhwo/archive/official-handbook.html::J::76031d4b", 1],
  ["promotions/hiwf-entity-e-1998/archive/friday-fights-1998-06-05-part-3.html::J::4f81b296", 1],
  ["promotions/hiwf-entity-e-1998/archive/friday-fights-1998-08-01.html::J::ea7a350c", 1],
  ["promotions/hiwf-entity-e-1998/archive/parade-of-champions-ppv-1998-06-21.html::J::ea7a350c", 1],
  ["promotions/hiwf-entity-e-1998/archive/recruitment-1998-05-29.html::J::ea7a350c", 1],
  ["promotions/hiwf/archive/hiwf-champions-announcement-1997-07-12.html::J::4c4d386a", 1],
  ["promotions/hiwf/archive/hiwf-escape-from-new-york-1997-10-31.html::J::e7b551c3", 1],
  ["promotions/hiwf/archive/hiwf-members-wanted-1997-08-13.html::J::6cf21f5b", 1],
  ["promotions/hiwf/archive/hiwf-recruitment-1997-10-11-a.html::J::e7b551c3", 1],
  ["promotions/hiwf/archive/hiwf-seeking-handlers-1997-06-25.html::J::4c4d386a", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-08.html::J::6cf21f5b", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-10.html::J::6cf21f5b", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-18.html::J::6cf21f5b", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-22.html::J::6cf21f5b", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-25.html::J::6cf21f5b", 1],
  ["promotions/hiwf/rp/hiwf-sym-1997-07-29.html::J::6cf21f5b", 1],
  ["promotions/hwa-entity-e/archive/hwa-looking-for-members-1997-11-29.html::J::8c0383b6", 1],
  ["promotions/hwa-entity-g/archive/hwa-1997-12-30-run-by-50-people.html::J::8c0383b6", 1],
  ["promotions/hwi-1998/archive/hwi-needs-wrestlers-1998-05-06.html::J::404911b1", 1],
  ["promotions/hyper/archive/hyper-bloody-games-ppv-1999-05-22.html::J::e9050a6d", 1],
  ["promotions/hyper/archive/hyper-join-recruitment-1999-04-10.html::J::e9050a6d", 1],
  ["promotions/icbinr/archive/icbinr-iowa-slamfest-1999-03-21-part-2.html::J::f69b5860", 1],
  ["promotions/icbinr/archive/icbinr-iowa-smackdown-1999-02-21-part-4.html::J::f69b5860", 1],
  ["promotions/icbinr/archive/icbinr-iowa-smackdown-main-event-1999-05-18.html::J::f69b5860", 1],
  ["promotions/icbinr/archive/icbinr-iowa-squared-circle-1999-02-07-part-2.html::J::f69b5860", 1],
  ["promotions/icbinr/archive/icbinr-iowa-squared-circle-1999-04-17-part-2.html::J::f69b5860", 1],
  ["promotions/icw-feb-2002/archive/icw-feb-2002-icw-is-back-2002-02-20.html::J::c1bab44b", 1],
  ["promotions/icw-illinois-2000/archive/icw-illinois-coming-soon-2000-12-05.html::J::3e953392", 1],
  ["promotions/icw-jul-2002/archive/icw-jul-2002-brand-new-efed-2002-07-18.html::J::ce575bce", 1],
  ["promotions/icw-tacoma-1995/archive/icw-season-beatings-1997-01-17-lineup.html::J::1cd4b771", 1],
  ["promotions/icwf-1996/archive/icwf-attention-all-free-agents-1999-08-12.html::J::c9733a66", 1],
  ["promotions/icwf-1997/archive/icwf-first-card-monday-night.html::J::ea4946d5", 1],
  ["promotions/icwf-1997/archive/icwf-new-fed.html::J::ea4946d5", 1],
  ["promotions/icwf-1997/archive/join-the-icwf-roleplay-real-life-wrestlers.html::J::ea4946d5", 1],
  ["promotions/icwf-1997/archive/tired-of-the-same-old-e-fed-join-icwf.html::J::ea4946d5", 1],
  ["promotions/icwf-freewebs-2004/archive/launch-pointer-2004-12-21.html::J::773e1330", 1],
  ["promotions/icwf-freewebs-2004/archive/prologue-2006-01-24.html::J::773e1330", 1],
  ["promotions/icwl-1999/archive/icwl-is-open-1999-10-23.html::J::69097742", 1],
  ["promotions/iewa-1997/archive/iewa-advertisement-1997-02-09.html::J::a6dfbfcc", 1],
  ["promotions/iewa-1997/archive/iewa-card-writer-recruitment-1997-10-05.html::J::ae8562a9", 1],
  ["promotions/iewa-1997/archive/iewa-founding-advert-1997-01-02.html::J::ae8562a9", 1],
  ["promotions/iewa-1997/archive/iewa-monday-night-bloodbath-1997-09-22.html::J::ae8562a9", 1],
  ["promotions/iewa-1997/archive/iewa-oh-wow-another-new-fed-1996-12-04.html::J::a6dfbfcc", 1],
  ["promotions/iewa-1997/archive/iewa-pre-tournament-predictions-1996-12-10.html::J::c2e0ce29", 1],
  ["promotions/iewa-1997/archive/iewa-recruitment-1997-01-21.html::J::ae8562a9", 1],
  ["promotions/iewa-1997/archive/iewa-recruitment-1997-07-08.html::J::e55bde56", 1],
  ["promotions/iewa-international-1999/archive/looking-for-talent-1999-03-26.html::J::b9108d8f", 1],
  ["promotions/iewa-international-1999/archive/update-3-1999-03-20.html::J::b9108d8f", 1],
  ["promotions/iewa-international-1999/archive/update-4-1999-03-26.html::J::b9108d8f", 1],
  ["promotions/iewa-international-1999/archive/update-7-1999-04-07.html::J::b9108d8f", 1],
  ["promotions/iewa-international-1999/archive/update-9-1999-04-07.html::J::b9108d8f", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::2cd0577f", 1],
  ["promotions/iiew-1997/archive/ronnies-e-wrestling-links-1998-06-25.html::J::605f7bf5", 1],
  ["promotions/iiwa-2-1998/archive/iiwa-2-needsyou-1998-06-29.html::J::0f1b227c", 1],
  ["promotions/iiwa/archive/iiwa-brand-new-league-advert-1997-03-15.html::J::7deff08e", 1],
  ["promotions/iiwa/archive/iiwa-looking-for-good-roleplayers-1997-03-16.html::J::eb638c6d", 1],
  ["promotions/iiwa/archive/iiwa-recruitment-continuation-1997-03-17.html::J::7deff08e", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1998-09-22-part-8.html::J::ce0a7307", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1998-12-01-part-3.html::J::0ae5a762", 1],
  ["promotions/inwi/archive/inwi-hot-spot-1998-12-01-part-5.html::J::0ae5a762", 1],
  ["promotions/inwi/archive/inwi-inside-the-ropes-1998-09-21-part-3.html::J::ce0a7307", 1],
  ["promotions/ipwa/archive/ipwa-handbook-1998-08-26.html::J::27cd0967", 1],
  ["promotions/irccw/archive/irccw-countdown-1997-05-20.html::J::b3fd5dec", 1],
  ["promotions/irccw/archive/irccw-irccwmania-ii-1997-05-20.html::J::b3fd5dec", 1],
  ["promotions/issw-1999/archive/issw-1999-05-14-report-1999-05-14.html::J::70d1650f", 1],
  ["promotions/issw-1999/archive/issw-1999-faq-1999-05-28.html::J::70d1650f", 1],
  ["promotions/iwa-iewa-1998/archive/iwa-iewa-recruitment-1998-02-12.html::J::c747cd30", 1],
  ["promotions/iwa2-1998/archive/iwa2-hardcore-heaven-preview-1998-08-07.html::J::e422139b", 1],
  ["promotions/iwa2-1998/archive/iwa2-recruitment-1998-06-20.html::J::e422139b", 1],
  ["promotions/iwa2-1998/archive/iwa2-tuesday-trauma-1999-04-20-part-1.html::J::d925a938", 1],
  ["promotions/iwa2-1998/archive/iwa2-tuesday-trauma-1999-04-20-part-2.html::J::d925a938", 1],
  ["promotions/iwa2-1998/archive/iwa2-tuesday-trauma-1999-04-20-part-3.html::J::d925a938", 1],
  ["promotions/iwa2-1998/archive/iwa2-tuesday-trauma-1999-04-20-part-4.html::J::d925a938", 1],
  ["promotions/iwa2-1998/archive/iwa2-tuesday-trauma-1999-04-20-part-5.html::J::d925a938", 1],
  ["promotions/iwa2-1998/archive/iwa2-tuesday-trauma-1999-04-20-part-7.html::J::d925a938", 1],
  ["promotions/iwa2-1998/archive/iwa2-tuesday-trauma-1999-04-20-part-8.html::J::d925a938", 1],
  ["promotions/iwc-colbycup-1998/archive/danger-zone-98-1998-06-28.html::J::d2fc79d2", 1],
  ["promotions/iwc-colbycup-1998/archive/iwc-anniversary-special-1998-11-02-pt2.html::J::d2fc79d2", 1],
  ["promotions/iwf-geocities-2000/archive/iwf-moving-up-recruitment-2000-03-30.html::J::8896f222", 1],
  ["promotions/iwf-may1999/archive/iwf-may1999-reopening-1999-05-15.html::J::53a8f22e", 1],
  ["promotions/iwo-geocities-1998/archive/iwo-geocities-1998-recruitment-1998-06-04.html::J::9c5f9261", 1],
  ["promotions/iww/archive/iww-revamped-1998-02-07.html::J::512ebd35", 1],
  ["promotions/iww/archive/iww-stinger-open-1997-12-20.html::J::512ebd35", 1],
  ["promotions/kwf-knuckles-2000/archive/kwf-knuckles-looking-2000-07-17.html::J::1eaf1c53", 1],
  ["promotions/kwf-knuckles-2000/archive/kwf-knuckles-opened-2000-07-05.html::J::1eaf1c53", 1],
  ["promotions/lpw-legend-1998/archive/lpw-four-days-1999-05-28.html::J::4b030b7d", 1],
  ["promotions/lpw-legend-1998/archive/lpw-heel-president-anthony-1999-06-09.html::J::4b030b7d", 1],
  ["promotions/lpw-legend-1998/archive/lpw-heel-president-diamond-1999-06-09.html::J::4b030b7d", 1],
  ["promotions/lpw-legend-1998/archive/lpw-return-of-a-legend-1999-05-20.html::J::b8ee04f1", 1],
  ["promotions/lpw-legend-1998/archive/lpw-tournament-1999-06-09.html::J::4b030b7d", 1],
  ["promotions/lsw/archive/lsw-founding-invite-1997-12-04.html::J::4c14f161", 1],
  ["promotions/lsw/archive/lsw-monday-massacre-1-1997-12-29.html::J::4c14f161", 1],
  ["promotions/lsw/archive/lsw-monday-massacre-2-1997-12-30.html::J::4c14f161", 1],
  ["promotions/lsw/archive/lsw-monday-massacre-highlight-1997-12-19.html::J::4c14f161", 1],
  ["promotions/lswu/archive/lswu-breaking-point-1999-12-04.html::J::441d64cb", 1],
  ["promotions/lswu/archive/lswu-uncensored-1999-12-03.html::J::441d64cb", 1],
  ["promotions/lvpwa-1999/archive/nick-demola-vs-valtharius-2000-01-21.html::J::342a4480", 1],
  ["promotions/lwa-larose-2000/archive/lwa-larose-check-us-out-2000-04-24.html::J::573d176b", 1],
  ["promotions/lwa-larose-2000/archive/lwa-larose-wants-you-2000-03-26.html::J::573d176b", 1],
  ["promotions/miwf-1996-07/archive/founding-ad-1996-07-06.html::J::898d0fbc", 1],
  ["promotions/mlw-1999/archive/mlw-maplemania-1999-07-17.html::J::342a4480", 1],
  ["promotions/mpw-mega-2000/archive/mpw-mega-how-mpw-works-2000-12-20.html::J::fbc8474f", 1],
  ["promotions/mscw/archive/mscw-fed-council-1998-09-07.html::J::882443de", 1],
  ["promotions/mwa-midwest-2000/archive/mwa-midwest-rearing-up-2001-01-06.html::J::6f2165f0", 1],
  ["promotions/mwa-nwc-1998/archive/mwa-genocide-1999-01-31.html::J::4c14f161", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-damn-i-hate-this-place-but-join-my-world-wrestling-federation-anyway-2000-03-19.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-forget-all-the-soap-opera-crap-in-here-join-my-world-wrestling-federation-2000-03-14.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-get-your-recommended-daily-allowance-of-my-world-wrestling-federation-2000-02-13.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-2000-02-18.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-check-it-out-2000-03-09.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-chill-like-dat-2000-02-08.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-cool-like-dat-2000-02-11.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-eh-why-not-2000-02-18.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-free-agents-wanted-2000-02-22.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-get-your-whompin-here-2000-01-31.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-is-for-lovers-2000-02-07.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-just-check-it-out-2000-02-16.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-makes-mouths-happy-2000-02-15.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-not-for-the-weak-of-heart-2000-02-17.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-on-its-own-booking-style-2000-03-25.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-peace-like-dat-2000-02-11.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-still-checking-it-out-2000-04-01.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-take-a-look-2000-03-25.html::J::d611c36e", 1],
  ["promotions/mwwf-my-world-2000/archive/mwwf-my-world-2000-my-world-wrestling-federation-up-all-night-sleep-all-day-2000-02-14.html::J::d611c36e", 1],
  ["promotions/naaw/archive/naaw-update-12-1999-08-09.html::J::4d17ac28", 1],
  ["promotions/nawc-council-1999/archive/announcement-roleplay-packet-1999-11-05.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/announcements-roleplay-packet-1999-11-19.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/big-announcement-1999-11-13.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/e-wrestling-video-2000-01-30.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/flash-forward-2000-03-04.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/flash-forward-2000-03-15.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-1999-10-29.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-1999-11-05.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-1999-11-12.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-1999-11-19.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-1999-12-10.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-1999-12-24.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-2000-01-07.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-2000-02-18.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/fnf-2000-03-03.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/free-agent-mitch-gatlin-1999-10-23.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/free-agent-tag-team-1999-11-03.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/free-agents-looking-for-email-booked-1999-10-23.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/help-1999-10-23.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/injustice-for-all-1999-11-28.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/last-minute-roleplay-1999-11-12.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/looking-for-a-fed-1999-10-23.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/looking-for-free-agents-2000-08-05.html::J::5244659b", 1],
  ["promotions/nawc-council-1999/archive/march-to-mayhem-2000-04-16.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/napalm-2000-01-15.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/nawc-awards-2000-02-24.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/nawc-faq-1999-12-01.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/nawc-faq-beta-v1-01.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/new-positions-open-2000-02-04.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/news-wire-2000-02-07.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/nuclear-winter-2000-01-30.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/opening-1999-10-20.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/please-join-2000-01-29.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/please-join-us-1999-11-01.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/pre-ppv-show-2000-01-30.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-pack-announcements-1999-11-04.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-1999-11-02.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-1999-11-22.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-1999-11-26.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-1999-12-11.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-1999-12-13.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-1999-12-28.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-01-05.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-01-07.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-01-14.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-01-16.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-01-19.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-01-25.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-01-29.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-2000-02-17.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-announcement-1999-11-11.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-announcement-1999-11-15.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-announcements-1999-11-09.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-announcements-1999-11-17.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-announcements-1999-12-18.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-announcements-1999-12-21.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-announcements-1999-12-23.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/roleplay-packet-quick-announcement-1999-11-12.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/seeking-talent-1999-11-17.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/seeking-women-wrestlers-2000-04-19.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/the-nawc-wants-you-1999-10-23.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/the-nawc-wants-you-join-today-faq-1999-12-18.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/were-back-for-good-2000-06-13.html::J::f13fab1e", 1],
  ["promotions/nawf-1998b/archive/nawf-hot-copy-12-1998-09-01.html::J::ac75e5dd", 1],
  ["promotions/ncw-net-1999/archive/ncw-net-handbook-1999-04-07.html::J::5a947876", 1],
  ["promotions/ncwa/archive/ncwa-essay-1997-09-16-in-my-opinion.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-essay-1997-11-09-jobbing.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-essay-1997-11-09-wrestler-complaints.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-essay-1997-12-09-i-wonder.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-07-15-weeee-doggie.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-08-09-in-effect.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-08-12-question-marks.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-08-15-u-may-b-interested.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-08-16-da-big-dogs.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-08-22-vp-and-bookers.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-09-02-dedicated-rpers.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-09-05-chief-executive.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-09-11-dedicated-writers.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-09-20-looking-for-help-1.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-09-24-best-of-the-best.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-09-28-on-dalnet.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-10-09-if-you-havent.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-10-14-great-rpers-1.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-10-24-artist-needed.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-10-31-staff-position-open.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-11-03-vp.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-11-07-e-wrestling-tips.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-11-14-executive-openings.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-11-15-oh-my-here-we-go.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-11-17-where-the-hell.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-12-02-pay-day.html::J::017f763c", 1],
  ["promotions/ncwa/archive/ncwa-staff-1997-12-20-need-advice.html::J::017f763c", 1],
  ["promotions/neo-international-2006/archive/neo-international-2006-dawn-of-a-new-age-2006-04-13.html::J::84e644e7", 1],
  ["promotions/neo-international-2006/archive/neo-international-2006-dawn-of-a-new-age-2006-04-13.html::J::a307d3aa", 1],
  ["promotions/neo-international-2006/archive/neo-international-2006-dawn-of-a-new-age-2006-04-13.html::J::b06cb69c", 1],
  ["promotions/neo-international-2006/archive/neo-international-2006-dawn-of-a-new-age-2006-04-13.html::J::e567a9db", 1],
  ["promotions/neo-international-2006/archive/neo-international-2006-world-tournament-newsletter-1-2006-02-04.html::J::2db0de32", 1],
  ["promotions/newa/archive/newa-hub-us-heavyweight-tournament-1997-10-04.html::J::4c735058", 1],
  ["promotions/newa/archive/uhm-hi-2000-01-12.html::J::4c14f161", 1],
  ["promotions/nifw/archive/fed-directory-excerpt-1997-09-25.html::J::e38fac43", 1],
  ["promotions/nlw-northren-1999/archive/nlw-attn-free-agents-1999-08-30.html::J::a5350f48", 1],
  ["promotions/nlw-northren-1999/archive/nlw-press-conference-99-1999-07-15.html::J::ead65cfe", 1],
  ["promotions/nop-nagoya-2001/archive/nop-nagoya-2001-faq-2002-03-03.html::J::8932aeff", 1],
  ["promotions/nop-nagoya-2001/archive/nop-nagoya-2001-founding-announcement-2001-10-16.html::J::8932aeff", 1],
  ["promotions/nop-nagoya-2001/archive/nop-nagoya-2001-house-show-1-2001-10-22.html::J::8932aeff", 1],
  ["promotions/nop-nagoya-2001/archive/nop-nagoya-2001-news-and-notes-2001-10-18.html::J::a6cf14b9", 1],
  ["promotions/nticw-2000/archive/nticw-newest-biggest-baddest-2000-11-21.html::J::5c9fd914", 1],
  ["promotions/nwc-1998/archive/eric-rage-history-1998-05-24.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/eugene-sparks-robinson-history-1998-05-24.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/founding-recruitment-1998-01-09.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/hollywood-tony-pride-history-1998-05-24.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/let-me-ask-you-some-questions-1998-01-22.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/nightmare-history-1998-05-24.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/now-hiring-1998-02-09.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/raymond-pierce-history-1998-05-24.html::J::4c14f161", 1],
  ["promotions/nwc-1998/archive/the-national-wrestling-council-promo-tour-1997-12-09.html::J::4c14f161", 1],
  ["promotions/nwf-geocities-2000/archive/nwf-geocities-2000-looking-for-new-talent-2000-05-11.html::J::2bb2196e", 1],
  ["promotions/owf-hypermart-2000/archive/owf-hypermart-grand-reopening-2000-07-21-2000-07-21.html::J::9c388b27", 1],
  ["promotions/owf-ohio-1998/archive/buckeye-buzz-1998-10-28.html::J::380a6ec3", 1],
  ["promotions/owf-ohio-1998/archive/buckeye-buzz-1998-11-11-part-1.html::J::380a6ec3", 1],
  ["promotions/owf-ohio-1998/archive/christmas-carnage-holiday-hellraiser-promo.html::J::380a6ec3", 1],
  ["promotions/owf-ohio-1998/archive/owf-aftercard-update-1999-01-21.html::J::380a6ec3", 1],
  ["promotions/owf-ohio-1998/archive/owf-sunday-inferno-1998-11-15-hour-1-part-1.html::J::380a6ec3", 1],
  ["promotions/owf-ohio-1998/archive/owf-sunday-inferno-1998-11-15-hour-1-part-6.html::J::380a6ec3", 1],
  ["promotions/owf-ohio-1998/archive/view-the-page.html::J::380a6ec3", 1],
  ["promotions/pcw-paradise-2005/archive/faq-v2-3-2005-05-18.html::J::6176bfa6", 1],
  ["promotions/piw-phoenix-1998/archive/piw-wednesday-night-warfare-1998-04-15.html::J::ae8562a9", 1],
  ["promotions/ppwo/archive/foreplay-sudden-death-pre-show-1997-11-14.html::J::fd5f4945", 1],
  ["promotions/ppwo/rp/ppwo-application-1997-11-23.html::J::fd5f4945", 1],
  ["promotions/ppwo/rp/sudden-death-part-4-1997-11-24.html::J::fd5f4945", 1],
  ["promotions/pro-wrestling-glory-2004/archive/legends-are-born-results-2004-07-13.html::J::20c6ed90", 1],
  ["promotions/pro-wrestling-glory-2004/archive/pro-wrestling-glory-looking-for-members-2004-07-21.html::J::20c6ed90", 1],
  ["promotions/pro-wrestling-glory-2004/archive/pwg-press-conference-details-2004-06-23.html::J::20c6ed90", 1],
  ["promotions/ptwl/archive/poll-best-fed-1997-03-03.html::J::5b745778", 1],
  ["promotions/pwc-caribbean-1999/archive/free-agent-application-1999-06-12.html::J::070a310f", 1],
  ["promotions/pwc-caribbean-1999/archive/legacy-1999-06-20-parts-2-11.html::J::070a310f", 1],
  ["promotions/pwc-caribbean-1999/archive/legacy-1999-06-27.html::J::070a310f", 1],
  ["promotions/pwf-pro-1996b/archive/pwf-pro-homepage-1996-08-05.html::J::1cd4b771", 1],
  ["promotions/raw-florida-2002/archive/raw-florida-opening-mid-march-faq-2002-03-03.html::J::25290224", 1],
  ["promotions/raw-florida-2002/archive/results-wwc-over-drive-march-25th-2002-2002-03-26.html::J::25290224", 1],
  ["promotions/rcw-nz-2004/archive/rcw-glory-first-pay-per-view-2002-01-12.html::J::c7b65b0d", 1],
  ["promotions/rcwf-1998/archive/rcwf-1998-champ-is-born-1998-04-30.html::J::1d5fe563", 1],
  ["promotions/rcwf-1998/archive/rcwf-1998-founding-1998-04-29.html::J::92b655e5", 1],
  ["promotions/rewf-jul-1999/archive/rewf-backdraft-1999-07-14.html::J::2b6dd003", 1],
  ["promotions/rewf-jul-1999/archive/rewf-backdraft-1999-07-21.html::J::2b6dd003", 1],
  ["promotions/rewf-jul-1999/archive/rewf-backdraft-preview-1999-07-12.html::J::8118c381", 1],
  ["promotions/rewf-jul-1999/archive/rewf-wrestlefest-99-preview-1999-08-11.html::J::2b6dd003", 1],
  ["promotions/rspw/archive/rspw-frequently-unasked-questions-2000-10-01.html::J::335ae57e", 1],
  ["promotions/rspwf/archive/critique-eddie-rue-1-2-1999-05-30.html::J::4291b94d", 1],
  ["promotions/rspwf/archive/critique-please-the-principal-morgan-de-sade-1999-10-01.html::J::342a4480", 1],
  ["promotions/rspwf/archive/critique-roleplay-xbwl-ia2-home-1999-07-22.html::J::97e0aa3b", 1],
  ["promotions/rspwf/archive/fed-directory-american-wrestling-promotions.html::J::801d49c8", 1],
  ["promotions/rspwf/archive/fed-directory-anything-goes-wrestling.html::J::35dff3ee", 1],
  ["promotions/rspwf/archive/fed-directory-battling-ring-angels.html::J::bdc79cc7", 1],
  ["promotions/rspwf/archive/fed-directory-nogoya-organization-of-puroresu.html::J::a6cf14b9", 1],
  ["promotions/rspwf/archive/fed-directory-world-wrestling-organization.html::J::853dfb9c", 1],
  ["promotions/rspwf/archive/free-agent-1999-06-09.html::J::4291b94d", 1],
  ["promotions/rspwf/archive/free-agent-diabolical-daimon-1998-06-25.html::J::74b471fd", 1],
  ["promotions/rspwf/archive/mid-year-top-200-1999.html::J::342a4480", 1],
  ["promotions/rspwf/archive/owf-christmas-carnage-holiday-hellraiser-promo-1998-11-24.html::J::380a6ec3", 1],
  ["promotions/rspwf/archive/promo-roleplay-so-you-want-to-tour-the-nwc-1997-12-10.html::J::4c14f161", 1],
  ["promotions/rspwf/archive/roleplay-critque-xbwl-matt-austin-1999-08-11.html::J::97e0aa3b", 1],
  ["promotions/rspwf/archive/starman-rp-critique-2002-01-12.html::J::c7b65b0d", 1],
  ["promotions/rspwf/archive/the-knick-man-sample-rp-comments-would-be-appreciated-1998-06-01.html::J::7f51e027", 1],
  ["promotions/rspwf/archive/uwc-flash-gd-west-talks-about-his-partner-and-his-match-tomorrow-night-1998-10-12.html::J::a979256e", 1],
  ["promotions/rspwwcw/archive/crash-at-the-beach-1998-06-30-pt1.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/crash-at-the-beach-1998-06-30-pt2.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/crash-of-the-vampians-iii-1998-09-14.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-buenos-aires-1998-07-29.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-chicago-1998-10-10.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-meadowlands-1998-08-19-pt1.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-meadowlands-1998-08-19-pt2.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-portland-1998-09-21.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-san-francisco-1998-09-01.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-the-forum-1998-09-07.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-utah-1998-10-02.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-winnipeg-1998-10-16.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rspwwcw-rawnitro-thunder-san-antonio-1999-08-21.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rspwwcw-title-histories-1998-09-09.html::J::335ae57e", 1],
  ["promotions/rspwwcw/archive/rspwwcw-title-histories-1998-10-18.html::J::335ae57e", 1],
  ["promotions/scw-entity-a/archive/carolina-update-1998-08-27.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/dixie-land-review-1999-04-12.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/friday-night-fights-1999-02-26.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/one-1999-05-22.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/sunday-night-slam-1998-11-11.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/sunday-night-slam-1999-02-28.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/sunday-night-slam-1999-03-07.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/sunday-night-slam-1999-04-11.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/sunday-night-slam-1999-04-25.html::J::47805e11", 1],
  ["promotions/scw-entity-a/archive/sunday-night-slam-1999-05-09.html::J::47805e11", 1],
  ["promotions/scw-steel-city-1999/archive/heavy-metal-friday-1999-01-09.html::J::af7b32ba", 1],
  ["promotions/sewf/archive/call-for-tag-teams-2001-11-26.html::J::c7b65b0d", 1],
  ["promotions/sewf/archive/call-for-wrestlers-and-writers-2002-01-29.html::J::c7b65b0d", 1],
  ["promotions/sewf/archive/junior-heavyweights-last-call-2001-11-06.html::J::c7b65b0d", 1],
  ["promotions/sewf/archive/monday-night-mothership-preview-2001-11-03.html::J::c7b65b0d", 1],
  ["promotions/sewf/archive/mothership-2002-02-05.html::J::c7b65b0d", 1],
  ["promotions/sewf/archive/old-page-link-2001-06-14.html::J::0d9532c8", 1],
  ["promotions/sewf/archive/recruiting-call-2002-01-15.html::J::c7b65b0d", 1],
  ["promotions/sewf/archive/recruiting-pitch-2002-01-22.html::J::c7b65b0d", 1],
  ["promotions/sewf/archive/webpage-address-2001-11-01.html::J::c7b65b0d", 1],
  ["promotions/sewf/rp/rp-packet-2002-02-01.html::J::c7b65b0d", 1],
  ["promotions/ssw-sunshine-1999/archive/ssw-sunshine-sunday-night-stampede-1998-12-27-part-1.html::J::15744dc8", 1],
  ["promotions/ssw-sunshine-1999/archive/ssw-sunshine-sunday-night-stampede-part1-1999-01-03.html::J::15744dc8", 1],
  ["promotions/steel-city-wrestling-alliance-2001/archive/scwa-round-up-2001-12-07.html::J::d8d343f9", 1],
  ["promotions/steel-city-wrestling-alliance-2001/archive/scwa-round-up-2001-12-09.html::J::d8d343f9", 1],
  ["promotions/swf-baltimore-1997/archive/creation-sheet-1997-04-16.html::J::4bfb1725", 1],
  ["promotions/swf-baltimore-1997/archive/founding-pitch-1997-04-08.html::J::4bfb1725", 1],
  ["promotions/swf-baltimore-1997/archive/world-title-tournament-1997-05-01.html::J::4bfb1725", 1],
  ["promotions/swf-seattle-2000/archive/swf-seattle-federation-intro-2000-09-11.html::J::5d472ffe", 1],
  ["promotions/swf-supreme-swf500-2000/archive/swf-supreme-top-roleplayers-2000-08-16.html::J::17c3fa46", 1],
  ["promotions/swf-supreme-tripod-2000/archive/swf-supreme-new-site-2000-07-13.html::J::06cdb72f", 1],
  ["promotions/tcef/archive/join-the-growing-tcef.html::J::2f594f45", 1],
  ["promotions/tcef/archive/join-the-tcef-today-tuesday-night-torture.html::J::2f594f45", 1],
  ["promotions/tcef/archive/the-tcef-webpage.html::J::ad1420fd", 1],
  ["promotions/towl/archive/join-these-feds-1996-11-18.html::J::ae4e6ffe", 1],
  ["promotions/tropical-wrestling-association/archive/founding-1997-06-21.html::J::97c82f59", 1],
  ["promotions/trw-1998/archive/trw-first-card-announcement-1998-02-14.html::J::aeb44684", 1],
  ["promotions/tsc-1999/archive/tsc-superstar-saturday-1999-12-27.html::J::bc4f5d4e", 1],
  ["promotions/ttwa-1999/archive/ttwa-battlezone-1999-05-16.html::J::b7de8c25", 1],
  ["promotions/twl-1998/archive/twl-1998-a-cold-day-in-hell-1999-01-26.html::J::3fbfca5f", 1],
  ["promotions/twl-1998/archive/twl-1998-award-show-1998-09-28-pt1of2.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-1998-award-show-1998-09-28-pt2of2.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-1998-monday-massacre-1998-09-21-pt1of4.html::J::3fbfca5f", 1],
  ["promotions/twl-1998/archive/twl-1998-monday-massacre-1998-10-12-pt1of3.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-1998-monday-massacre-1998-10-12-pt2of3.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-1998-monday-massacre-1998-10-12-pt3of3.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-1998-monday-massacre-1999-02-15-pt6of8.html::J::3fbfca5f", 1],
  ["promotions/twl-1998/archive/twl-1998-monday-massacre-1999-02-21.html::J::3fbfca5f", 1],
  ["promotions/twl-1998/archive/twl-1998-thursday-night-rewind-1998-10-15.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-1998-thursday-night-terror-1998-10-08-pt1of5.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-recruiting-1998-10-14.html::J::19d7fabe", 1],
  ["promotions/twl-1998/archive/twl-recruiting-1999-05-03.html::J::3fbfca5f", 1],
  ["promotions/ucwf-aol/archive/revolutionary-e-federation-looking-for-members.html::J::bc346655", 1],
  ["promotions/ucwf-aol/archive/revolutionary-fed-needs-more-roleplayers.html::J::bc346655", 1],
  ["promotions/ucwf-aol/archive/ucwf-kicks-off-tuesday.html::J::bc346655", 1],
  ["promotions/ucwf-aol/archive/ucwf-opened-with-a-bang.html::J::bc346655", 1],
  ["promotions/ucwf-aol/archive/ucwf-sunday-doomsday-1998-06-07-part-1.html::J::5963aac5", 1],
  ["promotions/ucwf-aol/archive/ucwf-sunday-doomsday-1998-06-07-part-2.html::J::5963aac5", 1],
  ["promotions/ucwf-aol/archive/ucwf-tournament-tour-sign-up.html::J::bc346655", 1],
  ["promotions/ucwf-aol/archive/ucwf-wednesday-havoc-1998-06-10.html::J::5963aac5", 1],
  ["promotions/uewf-may-1999/archive/uewf-board-of-directors-1999-12-11.html::J::799d2cdd", 1],
  ["promotions/ufw-1997/archive/ufw-an-old-fed-looking-for-some-new-members.html::J::ee483ffe", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-04-03-uwa-long-running-fed-looking-for-great-role-p.html::J::710ec0cc", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-04-06-the-universal-wrestling-association-best-role.html::J::09d450fb", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-04-06-wiwa-information.html::J::09d450fb", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-04-12-tag-team-devision-stinks-does-yours-why.html::J::710ec0cc", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-04-18-established-e-fed-list-uwa-entry-17-april-199.html::J::09d450fb", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-04-20-uwa-saturday-night-slaughter-house-part-2.html::J::09d450fb", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-04-20-uwa-saturday-night-slaughter-house-part-2.html::J::710ec0cc", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-06-uwa-excepting-applications.html::J::0d1733b9", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-08-fantasy-e-fed.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-11-join-the-uwa.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-12-uwa-join-now.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-13-special-announcement.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-18-uwa-saturday-night-s-main-event.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-24-uwa-saturday-night-s-main-event.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-25-uwa-superfight.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-28-uwa-thriller-tuesday-night.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-05-31-uwa-saturday-night-s-main-event.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-06-03-uwa-expierenced-roleplayers-wanted.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-06-03-uwa-thriller-tuesday-night.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-06-07-uwa-good-roleplayers-wanted.html::J::12a11ca4", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-06-07-uwa-saturday-night-s-main-event.html::J::12a11ca4", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-06-30-uwa-application.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-06-30-uwa-saturday-night-s-main-event-part-1.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-04-uwa-application.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-06-uwa-application.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-06-uwa-spotlight-part-1.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-06-uwa-spotlight-part-1.html::J::8f340d90", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-09-uwa-writers-application.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-13-uwa-tag-teams-wanted.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-14-join-the-uwa.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-18-uwa-spotlight-part-1-2.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-18-uwa-spotlight-part-1-2.html::J::8f340d90", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-23-uwa-spotlight-tuesday.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-24-uwa-wednesday-spotlight-7-23-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-07-28-uwa-saturday-night-s-main-event-part1-2.html::J::8f340d90", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-01-uwa-thursday-spotlight-7-31-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-02-uwa-weekend-spotlight-part-1-1.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-02-uwa-writers-application.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-03-uwa-saturday-night-s-main-event-part-1-4.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-03-uwa-saturday-night-s-main-event-part-1-4.html::J::8f340d90", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-05-uwa-monday-spotlight.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-06-acew-a-bit-of-uwa-bashing-to-get-your-day-rol-qvixfm.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-07-acew-a-bit-of-uwa-bashing-to-get-your-day-rol-yj89rx.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-10-uwa-weekend-spotlight-8-9-97-part-1-2.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-11-uwa-sunday-night-s-main-event-1-4.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-11-uwa-sunday-night-s-main-event-1-4.html::J::8f340d90", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-13-uwa-tuesday-spotlight-8-12-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-15-uwa-thursday-spotlight-8-14-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-15-uwa-writers-app.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-18-uwa-weekend-spotlight-8-16-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-19-uwa-sunday-night-s-main-event-8-18-97-1-4.html::J::8f340d90", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-20-uwa-tuesday-spotlight-8-19-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-22-uwa-thursday-spotlight-8-21-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-23-uwa-now-excepting-writers.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-08-31-uwa-weekend-spotlight-8-30-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-09-02-uwa-summer-showdown-part-1-3.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-09-02-uwa-summer-showdown-part-1-3.html::J::8f340d90", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-09-25-122-federation-acronym-directory-uwa-entry-25.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-10-08-uwa-tuesday-night-war-part1-2-10-7-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-11-09-uwa-fnf-11-8-97-pt-1.html::J::02f466a6", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-11-15-uwa-friday-night-fights-11-14-97-part-1.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-11-22-uwa-friday-night-fights-part-1.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-11-28-uwa-friday-night-fights-part-1.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/archive/1997-11-30-uwa-friday-night-fights-nov-28th-part2-2.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-07-uwa-the-bottom-line-10-6-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-10-uwa-the-bottom-line-part-1-2-10-9-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-14-uwa-the-bottom-line-10-12-97-part-1-2.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-14-uwa-the-bottom-line-10-13-97-part-1-2.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-15-uwa-the-bottom-line-10-14-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-16-uwa-the-bottom-line-10-15-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-17-uwa-the-bottom-line-10-16-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-21-uwa-the-bottom-line-10-17-18-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-24-uwa-the-bottom-line-23rd-oct.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-10-30-uwa-the-bottom-line-10-29-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-06-uwa-the-bottom-line-11-5-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-07-uwa-the-bottom-line-11-6-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-09-uwa-the-bottom-line-11-9-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-10-uwa-the-bottom-line-11-10-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-15-uwa-the-bottom-line.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-17-uwa-the-bottom-line-11-16-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-18-uwa-the-bottom-line-11-17-97-pt-1.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-26-uwa-the-bottom-line-11-25-97.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-30-uwa-the-bottom-line-nov-29th-part1-2.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-11-30-uwa-the-bottom-line-nov-29th-part2-2.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-12-03-uwa-the-bottom-line-dec-2nd.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-12-04-uwa-the-bottom-line.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-12-05-uwa-the-bottom-line.html::J::613bc1d8", 1],
  ["promotions/universal-wrestling-alliance/rp/1997-12-06-uwa-the-bottom-line-12-5-97.html::J::613bc1d8", 1],
  ["promotions/uscw-2000-01/archive/uscw-handbook-v1-2000-01-10.html::J::b33bee66", 1],
  ["promotions/uscwf/archive/uscwf-proving-its-greatness-1997-07-06.html::J::136b2197", 1],
  ["promotions/uswa-97b/archive/new-fed-needs-talent.html::J::86698281", 1],
  ["promotions/uwa-angelfire-2000/archive/uwa-grand-opening-2000-02-28.html::J::1727c331", 1],
  ["promotions/uwa-oct-1998/archive/uwa-oct-1998-recruitment-1998-09-30.html::J::c0afc227", 1],
  ["promotions/uwa-superstar7-2000/archive/uwa-4-life-2000-09-27.html::J::4fa55ce8", 1],
  ["promotions/uwa-superstar7-2000/archive/uwa-in-the-house-2000-10-08.html::J::50d003b9", 1],
  ["promotions/uwc-unified-1998/archive/uwc-thursday-night-fights-preview-1998-10-06.html::J::427967d3", 1],
  ["promotions/uwc-unified-1998/archive/uwc-thursday-night-fights-preview-1998-10-06.html::J::874f2c67", 1],
  ["promotions/uwc-unified-1998/archive/uwc-thursday-night-fights-preview-1998-10-06.html::J::a979256e", 1],
  ["promotions/uwf-arena-1998/archive/blackout-1999-02-03.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/fed-heads-handlers-only-the-best-can-hang-with-this-rp-crew-from-mind-2000-04-11.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/ides-of-january-supercard-1999-01-15.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/rage-for-order-1999-01-08.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-application-2000-05-03.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-arena-battle-for-the-belt-round1-1999-02-08.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-arena-since1996-1998-08-09.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-blackout-2000-04.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-can-games-2000-2000-03-21.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-february-ides-supercard-2000-02.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-heavyweight-royal-rumble-2000-05.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-press-releases-2000-05-03.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-proof-since-1996-2000-03-21.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-recent-rps-2000-03-21.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-roster-2000-04-01.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-top-10s-2000-05-13.html::J::c04ce88c", 1],
  ["promotions/uwf-arena-1998/archive/uwf-top-10s-and-champions-2000-05-02.html::J::c04ce88c", 1],
  ["promotions/uwf-mar-2001/archive/uwf-mar-2001-a-different-uwf-2001-03-13.html::J::0b4a5575", 1],
  ["promotions/uwf-slam-1999/archive/uwf-e-fed-ownership-change-2000-07-09.html::J::ca189a7e", 1],
  ["promotions/uwf-slam-1999/archive/uwf-fever-1999-11-18.html::J::ca189a7e", 1],
  ["promotions/uwf-slam-1999/archive/uwf-ocean-wave-2-2000-07.html::J::ca189a7e", 1],
  ["promotions/vcw-victory-1996/archive/character-sheet-1996-09-06.html::J::296f826c", 1],
  ["promotions/vcw/archive/vcw-new-years-revolution-1999-01-28.html::J::f6fa5a74", 1],
  ["promotions/vcw/archive/vcw-pro-1999-03-26.html::J::f6fa5a74", 1],
  ["promotions/vwa-1998/archive/vwa-information-package-1998-01-03.html::J::3abc233f", 1],
  ["promotions/vwf-virtual-1999/archive/vwf-virtual-1999-recruits-needed-2001-09-16.html::J::f927d64f", 1],
  ["promotions/vwf-virtual-1999/archive/vwf-virtual-1999-talent-needed-2001-09-02.html::J::f927d64f", 1],
  ["promotions/wave/archive/wave-battle-revolution-roster-spots-2003-10-19.html::J::41310baa", 1],
  ["promotions/wave/archive/wave-press-conference-2003-09-22.html::J::41310baa", 1],
  ["promotions/wawf-worldamateur-1998/archive/wawf-worldamateur-1998-a-new-e-fed-invitation-1998-12-02.html::J::ea7cc2a8", 1],
  ["promotions/wc-raw-2001/archive/monday-night-havoc-monday-august-13-2001-2001-08-14.html::J::39501b9e", 1],
  ["promotions/wccw-cyber-1999/archive/wccw-cyber-recruiting-1999-02-28.html::J::7575b8f7", 1],
  ["promotions/wcow-1998/archive/control-center-1998-05-03.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-03-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-05-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-06-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-07-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-13-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-15-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-18-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-21-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-23-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-05-25-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-06-06-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-06-09-part-1.html::J::2cd0577f", 1],
  ["promotions/wcow-1998/archive/wcow-bulletin-1998-06-29-part-1.html::J::2cd0577f", 1],
  ["promotions/wcwa-entity-1/archive/wcwa-information-1996-03-09.html::J::c9c91052", 1],
  ["promotions/wcwa-entity-2/archive/i-am-the-president-1997-12-12.html::J::cf106341", 1],
  ["promotions/wcwa-entity-2/archive/i-am-the-president-iwl-slip-1997-12-13.html::J::cf106341", 1],
  ["promotions/wcwa-entity-2/archive/wcwa-angelfire-recruitment-1997-12-09.html::J::cf106341", 1],
  ["promotions/wet-1999/archive/wet-sns-24-july-1999-07-24.html::J::be3004e8", 1],
  ["promotions/wet-1999/archive/wet-sns-31-july-1999-08-01.html::J::be3004e8", 1],
  ["promotions/wet-1999/archive/wet-sns-the-first-1999-07-18.html::J::be3004e8", 1],
  ["promotions/wet-1999/archive/wet-the-update-show-1999-07-19.html::J::be3004e8", 1],
  ["promotions/wet-1999/archive/wet-the-update-show-2-1999-07-26.html::J::be3004e8", 1],
  ["promotions/wet-1999/archive/wet-tv-episode-1-1999-07-17.html::J::be3004e8", 1],
  ["promotions/wet-1999/archive/wet-tv-episode-2-1999-07-24.html::J::be3004e8", 1],
  ["promotions/whw/archive/whw-accepting-new-wrestlers-1997-03-02.html::J::f8163a9b", 1],
  ["promotions/whw/archive/whw-february-massacre-1997-03-03.html::J::61b955e1", 1],
  ["promotions/whw/archive/whw-great-fed-for-roleplayers-1997-02-05.html::J::61b955e1", 1],
  ["promotions/whw/archive/whw-want-some-real-e-wrestling-1997-01-15.html::J::61b955e1", 1],
  ["promotions/wia-1997/archive/tag-teams-1997-10-28.html::J::99dc8743", 1],
  ["promotions/wia-1997/archive/third-week-1997-08-18.html::J::99dc8743", 1],
  ["promotions/wia-1997/archive/wia-president-1997-06-08.html::J::99dc8743", 1],
  ["promotions/wiw-independence-1997/archive/new-league-1997-12-04.html::J::f027a377", 1],
  ["promotions/wiwa-uwa-alliance/archive/wiwa-information-1997-04-06.html::J::09d450fb", 1],
  ["promotions/wlc-1999/archive/wlc-is-back-1999-01-03.html::J::fc3c9137", 1],
  ["promotions/wlc-1999/archive/wlc-is-returning-1999-09-19.html::J::fc3c9137", 1],
  ["promotions/wlc-1999/archive/wlc-reopening-2000-04-02.html::J::fc3c9137", 1],
  ["promotions/wlc-1999/archive/wlc-tv-title-angle-2000-04-17.html::J::fc3c9137", 1],
  ["promotions/world-wrestling-carnage/archive/wwc-recruitment-1999-07-20.html::J::f61403e7", 1],
  ["promotions/wwa-1998/archive/wwa-one-year-and-running-strong-1999-01-17.html::J::ca0efeb6", 1],
  ["promotions/wwa-1998/archive/wwa-the-heat-rises-1998-06-12.html::J::ca0efeb6", 1],
  ["promotions/wwa-entity-b/archive/needs-new-wrestlers-1997-09-13.html::J::44da6948", 1],
  ["promotions/wwa-entity-b/archive/wrestlers-needed-1997-08-19.html::J::56465a11", 1],
  ["promotions/wwa-wwarocks-2000/archive/wwa-wwarocks-hunt-for-tag-teams-2001-01-14.html::J::fe849b60", 1],
  ["promotions/wwa-wwarocks-2000/archive/wwa-wwarocks-newsflash-2001-09-23.html::J::8fe6b640", 1],
  ["promotions/wwa-wwarocks-2000/archive/wwa-wwarocks-one-night-only-2001-08-09.html::J::8fe6b640", 1],
  ["promotions/wwa-wwarocks-2000/archive/wwa-wwarocks-posting-cards-2000-12-13-2000-12-13.html::J::090ba148", 1],
  ["promotions/wwa-wwarocks-2000/archive/wwa-wwarocks-war-of-the-words-2001-09-21.html::J::8fe6b640", 1],
  ["promotions/wwa-wwarocks-2000/archive/wwa-wwarocks-war-of-the-words-2001-09-24.html::J::8fe6b640", 1],
  ["promotions/wwc-whenworldscollide-2000/archive/wwc7-tournament-rules-2000-06-21.html::J::d925a938", 1],
  ["promotions/wwl-wwlnet-2000/archive/wwl-accepting-applications-2000-07-05.html::J::f43c00c5", 1],
  ["promotions/wwl-wwlnet-2000/archive/wwl-saturday-night-alert-broadcast-2000-07-16.html::J::f43c00c5", 1],
  ["promotions/wwl-wwlnet-2000/archive/wwl-saturday-night-alert-card-2000-07-12.html::J::f43c00c5", 1],
  ["promotions/wwl-wwlnet-2000/archive/wwl-special-dinner-at-the-garden-2000-07-14.html::J::ae3219c5", 1],
  ["promotions/wwl-wwlnet-2000/archive/wwl-special-dinner-at-the-garden-2000-07-14.html::J::f43c00c5", 1],
  ["promotions/wwo/archive/information-and-faq.html::J::4c3b81ef", 1],
  ["promotions/wwo/archive/the-source-v3-i1-2001-01-13.html::J::853dfb9c", 1],
  ["promotions/wwo/archive/the-source-v3-i4-2001-02-22.html::J::853dfb9c", 1],
  ["promotions/wwo/archive/wwo-heroes-of-the-world-unite-2002-02-16.html::J::c5b730b3", 1],
  ["promotions/wwo/archive/wwo-inquisition-2001-link-post-2001-06-20.html::J::337e0897", 1],
  ["promotions/wwo/archive/wwo-inquisition-2001-link-post-2001-06-20.html::J::a0187341", 1],
  ["promotions/wwo/archive/wwo-recruitment-2002-02-20.html::J::c5b730b3", 1],
  ["promotions/wwo/archive/wwo-recruitment-drive-2001-03-27.html::J::c5b730b3", 1],
  ["promotions/wwo/archive/wwo-searching-for-tag-teams-2001-09-29.html::J::c5b730b3", 1],
  ["promotions/wwo/archive/wwo-spotlight-2002-07-03.html::J::c5b730b3", 1],
  ["promotions/wwo/archive/wwo-spotlight-2002-08-17.html::J::c5b730b3", 1],
  ["promotions/wwo/archive/wwo-superstar-showcase-2002-10-11.html::J::c5b730b3", 1],
  ["promotions/wwo/archive/wwo-tag-teams-welcomed-2001-11-08.html::J::c5b730b3", 1],
  ["promotions/wwwa-1997/archive/wwwa-semi-new-fed-1997-05-19.html::J::2a5f27fb", 1],
  ["promotions/wwwcw/archive/fed-directory-excerpt-1997-09-25.html::J::e6fabeaf", 1],
  ["promotions/wwwwf-1997/archive/wwwwf-check-it-out-1997-03-17.html::J::5df6723a", 1],
  ["promotions/xbwl/archive/xbwl-monday-mayhem-1999-08-10.html::J::97e0aa3b", 1],
  ["promotions/xbwl/archive/xbwl-recruitment-1999-06-21.html::J::97e0aa3b", 1],
  ["promotions/xbwl/archive/xbwl-summer-sizzler-1999-08-04.html::J::97e0aa3b", 1],
  ["promotions/xbwl/archive/xbwl-wednesday-warfare-1999-06-30.html::J::97e0aa3b", 1],
  ["promotions/xwa-apr-2000/archive/xwa-apr-2000-welcome-to-the-real-deal-2000-04-13.html::J::47bc67b0", 1],
  ["promotions/xwa-apr-2000/archive/xwa-apr-2000-welcome-to-the-real-deal-2000-04-13.html::J::fe6a8736", 1],
  // ---- lane REDCLEAR960 (2026-12-03): TIER 4 of the FED-OWN class -- the 12 rule-J items of
  // windows 959/960, on 9 of the 11 documents window 958's after-window delta added. Each value
  // was read in its own page WHOLE, in context, and is the published site address of a
  // FEDERATION or of an e-wrestling site, printed by the document itself as such (a webmaster or
  // fedhead sign-off naming the fed and then its address, a "check our website at" recruitment
  // line, a "the NACW homepage" line, a "Supporter of:" row, a show-review header pointing at the
  // fed's own card file, a QOTW row crediting another e-w site): the fed's record, not a person's
  // home page (D544/D545; RED956 verdict 4(a); the same rule tiers 1-3 above serve). No account
  // segment of the 8 distinct values spells a real name; 6 of the 8 carry the fed's own token.
  // DROP GUARDS as tiers 1-3: every keyed line carries exactly ONE J value (checked, 12 of 12),
  // and no key is a duplicate of a key above (checked).
  ["promotions/ewh/archive/one-night-event-1999-06-09.html::J::868abd09", 1],
  ["promotions/ewh/archive/one-night-event-1999-06-09.html::J::1909ab0a", 1],
  ["promotions/ewh/archive/site-posted-and-operating-1999-06-04.html::J::3b5161be", 1],
  ["promotions/gswp-1999/archive/dream-opponents-ot-read-1999-06-26.html::J::868abd09", 1],
  ["promotions/gswp-1999/archive/dream-opponents-ot-read-1999-06-26.html::J::1909ab0a", 1],
  ["promotions/spring-classic-2002/archive/spring-classic-reply-the-legend-maker-2002-06-06.html::J::fb707a7a", 1],
  ["promotions/spring-classic-2002/archive/spring-classic-reply-the-legend-maker-2002-06-06.html::J::4cba9f92", 1],
  ["promotions/nacw-1997/archive/recruitment-drive-faq-and-application-form-1997-09-24.html::J::dae14cb6", 1],
  ["promotions/nawc-council-1999/archive/free-agent-eppitome-alonzo-epps-2000-01-08.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/free-agent-playboy-aidan-madison-2000-01-17.html::J::f13fab1e", 1],
  ["promotions/nawc-council-1999/archive/free-agents-damagecase-2000-01-17.html::J::f13fab1e", 1],
  ["promotions/spw-nz-2003/archive/spw-random-acts-of-violence-review-2003-10-02.html::J::63a67520", 1],
  // ---- lane RULEJ1 (2026-12-04): TIER 5 of the FED-OWN class -- the 13 rule-J items (10
  // free-host path, 3 member subdomain) the gate's own publish-shape check refuses on 8 READY
  // waves, standing on 9 served documents and taking 11 distinct keys. Each value was read in
  // its own page WHOLE, in context: every one is A FEDERATION'S OWN PUBLISHED SITE on a period
  // free host (or a member subdomain that IS the fed), printed by the document itself as such
  // -- A CITATION OF THE FED, NOT A CONTACT ROUTE, and not a person's home page (D544/D545;
  // RED956 verdict 4(a); the same rule tiers 1-4 above serve). What each rests on, in the
  // document's own words: a "<fed> Homepage" / "<fed> HP" / "Home Site -" / "located at" row,
  // a partner-fed listing, a fed sig block directly under the office its writer holds, a
  // newsletter copyright block, or an account segment spelling the fed's own name or acronym.
  // No account segment of the 11 values spells a real name. The collection's own site table
  // holds the exact value of 3 of the items in a row that also carries the wing id, and a
  // promotion row carrying the wing id carries the host for 3 more; the rest rest on the
  // document's own words. 0 of the 13 is a route to a person, so no page is cut.
  // DROP GUARDS as tiers 1-4: every keyed line carries exactly ONE J value (checked, 13 of
  // 13), and no key is a duplicate of a key above (checked, 0 duplicates). The gate's own
  // value fingerprint was confirmed against all 13 of the gate's own numbers before a key was
  // written (13 of 13), so every key below is keyed on the gate's number and never on a guess.
  ["promotions/nefw/archive/nefw-wednesday-heart-attack-1997-02-26.html::J::81ea05fc", 1],
  ["promotions/awmc/archive/agw-international-affairs-6-2000-07-19.html::J::c8f4dec5", 1],
  ["promotions/awmc/archive/agw-international-affairs-6-2000-07-19.html::J::7b0763c8", 1],
  ["promotions/ihwa-1999/archive/hwaor-recruiting-call-and-application-1999-01-10.html::J::b205759a", 1],
  ["promotions/iwc-colbycup-1998/archive/iwc-update-1999-01-21.html::J::0d4fdb26", 1],
  ["promotions/new-extreme-1996/archive/friday-night-slam-dance-1998-08-01-part-3.html::J::0da02768", 1],
  ["promotions/cwf-2003/archive/cwf-fed-review-2003-09-01.html::J::c6d9edce", 1],
  ["promotions/sewer/archive/sewer-smokeout-2-1997-12-16.html::J::21457cbe", 1],
  ["promotions/sewer/archive/sewer-update-4-1997-12-03.html::J::21457cbe", 1],
  ["promotions/sewer/archive/sewer-update-4-1997-12-03.html::J::ba17e0b1", 1],
  ["promotions/ucwf-aol/rp/ucwf-the-funeral-of-the-golden-boy-1998-07-28.html::J::bc346655", 1],
  // ---- lane OWNER772 (2026-12-05): TIER 6 of the FED-OWN class -- ONE rule-J value, the
  // ~user arm, on the TWO served documents of one wave of the cwo wing (2 keys, 1 distinct
  // value, fp d167bc9e). Each page was read WHOLE in context: the value stands alone on the
  // document's own CLOSING COPYRIGHT BLOCK, between the copyright holder's line and the
  // federation's own full name with All Rights Reserved -- the federation's own published
  // site, printed by the document itself as the fed's address: A CITATION OF THE FED, NOT A
  // CONTACT ROUTE, and not a person's home page (D544/D545; RED956 verdict 4(a); D746, which
  // ruled this exact shape -- a 1990s university address university.edu/~login in a served
  // source document -- stays as printed, an account segment inside an address the fed itself
  // published being the fed's own location and not a personal detail). The same wing already
  // holds 28 keyed rule-J receipts of this class. 0 of the 2 is a route to a person, so no
  // page is cut and no build is changed.
  // DROP GUARDS as tiers 1-5: each keyed line carries exactly ONE J value (checked, 2 of 2),
  // no key duplicates a key above (checked, 0 duplicates), and each key's fingerprint was
  // taken with the gate's own infoFp over the gate's own PF_TILDE match on the page's own
  // plain line (checked, 2 of 2; OWNER772/rulej.py, rulej.out).
  ["promotions/cwo/archive/cwo-report-2-12-98-1998-02-12.html::J::d167bc9e", 1],
  ["promotions/cwo/archive/cwo-report-2-15-98-1998-02-17.html::J::d167bc9e", 1],
  // ---- lane JFEDSITE3 (2026-12-05): TIER 7 of the FED-OWN class -- FIVE rule-J values on FOUR
  // served documents of THREE wings, each one a FEDERATION'S OWN PUBLISHED SITE ADDRESS printed by
  // the document itself. RECEIPTS ONLY: this insert adds these five keys and this comment and
  // changes NO RULE. The general rule-J "fed's own site" arms that lanes JFEDSITE1/JFEDSITE2
  // staged for this class were DROPPED by the coordinator on 2026-12-05 after two independent
  // verifications refused them (VERIFYJF1, VERIFYJF2: near-miss PERSONAL shapes cleared) and the
  // strict version cleared 1 of 680 hand-read fed-own items: a rule may not be the thing that
  // publishes a person's page, so this class stays a whole-page read and a page-scoped receipt.
  // THE RULING: a federation's own published site address is the fed's own record and stands as
  // printed -- a citation of the fed, not a route to a person (D544/D545; RED956 verdict 4(a)).
  // THE ~LOGIN SHAPE: D746, which ruled this exact form -- a 1990s account address in a served
  // source document -- stays as printed, the account segment inside an address the fed itself
  // published being the fed's own location and not a personal detail.
  // THREE INDEPENDENT PAGE READS, each whole and in context, agree on all five: lane JFEDSITE2
  // (its VERDICT section 2), lane VERIFYJF1 and lane VERIFYJF2 (its section 3). Per key:
  //   fp b2677257 (ciwf-canadian, free-host path, len 41): a partner-fed directory row in the
  //     document's own closing notice ("if you're looking for a new fed to join, I strongly
  //     recommend any of the following"), the address alone on its line directly under that
  //     federation's own initials -- that federation's record (D544/D545).
  //   fp 5203c5ca (ciwf-canadian, ~login, len 36): the same directory-row form under the next
  //     federation's initials, that fed's site on a member account (D544/D545; D746).
  //   fp 0d6f038b (ciwf-canadian, ~login, len 27): the last line of the same notice -- the closing
  //     federation's OWN site under the author's own login, the printed path continuing into a
  //     directory named with the wing's own initials, labelled with those initials on the line
  //     above (D544/D545; D746's exact shape). The one address on that page that IS a person's
  //     account -- a student home-pages path -- stays withheld in the delta and gets no receipt.
  //   fp 8efd6b1a (iwl-international-1997, ~login, len 30): the second of "these two International
  //     Wrestling League web sites" in the document's own words two lines above, the printed path
  //     continuing past the login into the federation's own directory (D544/D545; D746).
  //   fp 9440a643 (new-extreme-1996, member subdomain, len 33): the last line of the post's own
  //     closing copyright block, under the promotion's own name and its registered mark -- the
  //     promotion's own site, printed by the promotion (D544/D545). Builder OWEDBUILD780 read it
  //     the same way.
  // DROP GUARDS as tiers 1-6: each keyed line carries exactly ONE rule-J value (checked, 5 of 5),
  // each key's value occurs exactly once on its page (checked, 5 of 5), no key duplicates a key
  // above (checked, 0 duplicates), each key's fingerprint was recomputed with the gate's own
  // infoFp over the gate's own PF_TILDE/PF_FREEHOST/PF_FREESUB match on the page's own plain line
  // (checked, 5 of 5; lane JFEDSITE3's prove.mjs / prove.out), and no key stands for a value any
  // lane read as PERSONAL or SUB-PAGE (checked against JSWEEP8's PERSONAL-FINAL and SUBPAGE-FINAL
  // and the OW646 key: 0 of 5). Every key names rule J, so no other rule's lookup can match one.
  // NO PAGE IS CUT and no build is changed by these rows.
  ["promotions/ciwf-canadian/archive/ciwf-the-time-has-come-1998-06-29.html::J::b2677257", 1],
  ["promotions/ciwf-canadian/archive/ciwf-the-time-has-come-1998-06-29.html::J::5203c5ca", 1],
  ["promotions/ciwf-canadian/archive/ciwf-the-time-has-come-1998-06-29.html::J::0d6f038b", 1],
  ["promotions/iwl-international-1997/archive/iwl-international-balance-of-power-1997-11-23.html::J::8efd6b1a", 1],
  ["promotions/new-extreme-1996/archive/desert-storm-ii-1998-07-03-part-8.html::J::9440a643", 1],
  // ---- lane EXCLUDES1 (2026-12-23), four rule-K rows, each place READ in its scene by lane
  // LABELNAMES1 and by this lane (its TABLE.tsv, CONTEXT reading files and the batches' own
  // papers). D1059 (2026-12-21): a privacy hit that is provably NOT A USE is allowed on that one
  // page. Every row names rule K, so no other rule's lookup can match one; no page is cut and no
  // build is changed by these rows. NEITHER OTHER ROUTE WAS OPEN, in the tools' own words: the
  // rule-K receipt is refused ("that fingerprint is the fingerprint of NO character or unit
  // record -- neither one live in the museum's own register nor one a landable row of the batch
  // mints"), because a serve-first batch mints none; and the page-scoped handle allow (hook c369)
  // is refused ("no byline of that fingerprint on that page"), because the land-check's own credit
  // pattern does not read these lines at all.
  //   (1)-(2) batch DSWA240: NOT A NAME. One vacancy notice stands where a name would be, repeated
  //   under nine and then eight of the federation's own WRITER- labels, directly under four credits
  //   the First L. pass has already shortened on the same page; rule K's name run reads the
  //   notice's three capitalised words as a full name. 17 items on these two pages, one value.
  ["promotions/dswa/archive/dswa-update-3-1999-01-27.html::K::a14392aa", 1],
  ["promotions/dswa/archive/dswa-update-5-1999-02-08.html::K::a14392aa", 1],
  //   (3) batch SWP193: a credit inside a match's own banner, in the quotation marks the card
  //   itself uses. The banner bills two other figures in that match; the credited one is a RING
  //   NAME that the museum already holds, with live character pages of its own. No person's name.
  ["promotions/swp-sundevil/archive/swp-btsb-hour-1-part-1-1998-09-20.html::K::7a0e7c30", 1],
  //   (4) batch EGW241: a credit standing inside the match's own banner, naming a figure of the
  //   federation's own fiction.
  ["promotions/egw-1998/archive/egw-sunday-night-showtime-pt2-1998-05-10.html::K::2297f063", 1],
]);
// ---- PUBJROUTE4 (2026-12-05): THE FED-OWN RULE-J RECEIPTS AS FILED DATA ROWS ----------------------
// The route lanes PUBJROUTE1, PUBJROUTE2 and PUBJROUTE3 staged, restaged a fourth time: after the
// independent verifier VERIFYPJ3 failed the one-address test on two mechanisms, and after the
// Janitor's ruling of 2026-12-05, which SUPERSEDES D439 FOR WEB ADDRESSES and so takes the AOL/AIM
// arm out of this route altogether. The route's shape is unchanged: a fed-own rule-J exception, which
// could until today be filed only as a page-scoped receipt INSTALLED INTO THIS FILE (the tiers above:
// JSWEEP3, JSWEEP8, REDCLEAR960, RULEJ1, OWNER772, JFEDSITE3 -- one tool install, one independent
// read and one ! line per batch of pages), becomes a FILED DATA ROW written by the allow route a
// builder already uses. One wave of 2026-12-05 carries 17 such lines over 9 pages on its own and lane
// JSWEEP hand-read 680 fed-own items, so the install route does not scale.
// WHAT IS NOT CHANGED, and why. The two general rule-J "fed's own site" ARMS that lanes JFEDSITE1 and
// JFEDSITE2 staged were refused by two independent verifications (VERIFYJF1, VERIFYJF2: near-miss
// PERSONAL shapes cleared) and dropped by the coordinator on 2026-12-05. NOTHING HERE IS A RULE: the
// judgement stays a WHOLE-PAGE READ, page-scoped and filed by the lane that read the page, and the law
// it rests on is unmoved -- a federation's own published site address on its own page stands as
// printed (D544/D545; RED956 verdict 4(a); D746 for the ~login shape), while a person's home page or
// any route to a person stays withheld. No regex, bound, label, order or output line of any rule is
// touched by this block.
// THE RULING OF 2026-12-05 (the Janitor, in chat, confirmed; the desk records it as the SUPERSEDED
// note under "### D439."): an AOL or AIM screen name inside a web address now SERVES as a site or a
// source -- "keep the direct emails withheld, but as we've been going I've been more and more
// cognizant of giving credit and making our work verifiable, and I'm worried about erasing either in
// favor of limited privacy gains when the privacy leaking detail is in the URL. Universities are
// still the one that worries me the most here, because university + name is very identifiable."
// WHAT IS STILL WITHHELD, AND BY WHAT -- NONE OF IT BY THIS BLOCK:
//   an E-MAIL ADDRESS, a screen name written as name@aol.com included, is RULE H, which this block
//     does not touch and which NO filed row can ever excuse (guard (2) below: every key names rule J);
//   a MAILING-LIST UNSUBSCRIBE TOKEN or a REFERRAL ACCOUNT NUMBER is land-check.py's own L-SLUG-NAME
//     referral arm (_C131_REFERRAL) and the ledger's contact-detail rows, neither of them here;
//   a UNIVERSITY OR PERSONAL SITE WHOSE ADDRESS SPELLS A PERSON'S REAL NAME is rule J itself, which
//     is why this route stays a whole-page read and a page-scoped row: such a value is never filed,
//     and L-SLUG-NAME's ledgered-surname reach holds it at land time as well.
// So the AOL/AIM host test that lanes PUBJROUTE2 and PUBJROUTE3 carried in BOTH this reader and the
// writer is GONE, and the 75 installed AOL/AIM rule-J receipts in the map above STAND UNTOUCHED, as
// live has them: this restage drops no receipt and withholds nothing that serves today.
// THE REGISTER. One TSV in the museum's own tree, eight columns:
//   page <TAB> rule <TAB> fp <TAB> class <TAB> shape <TAB> len <TAB> date <TAB> note
// It carries NO VALUE and no term -- a row is the page, the rule, the gate's own 8-hex value
// fingerprint and the reading -- so filing one prints no address anywhere. It is written ONLY by
// tools/coordinator-2026-09-03/ledger-allow.py --pf-receipt (the allow route: one row per call, a
// cycle-lock check, a backup and a log line), which refuses any rule but J, any class but fed-site,
// any scope but ONE EXACT served document, and a row the lane's own gate output does not carry.
// HOW IT IS READ, and the FIVE things it cannot do:
//   (1) it is keyed EXACTLY as PF_EXCLUDE is keyed -- {page}::J::{fp}, one page and one value, no line
//       number -- so there is no host-wide, pattern or term-wide clear, and a DIFFERENT value on the
//       same page still fails;
//   (2) every key names rule J literally, so a filed row can never excuse a rule H (an unlabelled
//       e-mail), K or M item -- A CONTACT CLASS IS NEVER CLEARED BY THIS ROUTE, and an e-mail address
//       is withheld by rule H whatever this register says;
//   (3) a row whose page does not carry that value clears nothing: the lookup only ever answers an
//       item the pass itself found on that page;
//   (4) ONE ADDRESS PER LINE (VERIFYPJ1 check 4, and the two mechanisms VERIFYPJ3 found in the counts
//       PUBJROUTE2 and PUBJROUTE3 staged). Rule J itemises ONE address per line: the ~user test runs
//       first and shadows the free-host and subdomain tests, so a line carrying the fed's own address
//       AND a second, personal one yields a single item, and a filed row would have cleared the whole
//       line and served the personal address -- new exposure the installed receipts never opened (in
//       base such a line is hard anyway, its first item failing). So the rule-J loop carries on the
//       item, as an unprinted field, HOW MANY rule-J-shaped addresses stand on its plain line, and A
//       FILED ROW IS HONOURED ONLY WHEN THAT COUNT IS 1. A line with two or more J-shaped values stays
//       hard, whatever is filed. The installed PF_EXCLUDE path is unchanged by this test.
//       HOW THE COUNT IS TAKEN (lane PUBJROUTE4, the count VERIFYPJ3 specified). Over the WHOLE PLAIN
//       LINE, every position at which one of rule J's OWN THREE PATTERNS matches WHEN ANCHORED THERE
//       is one address. There is NO SPAN OWNERSHIP -- VERIFYPJ3 (a), the ~login shadow: the ~user
//       pattern ends at the last "/~" segment, while the free-host pattern's span for the same start
//       runs on through a joiner into the second address, so an overlap rule discarded the one span
//       that held the second address's start and the count read 1 on a line with two -- and NO
//       LOOKBEHIND -- VERIFYPJ3 (b): rule J's own patterns carry none, so a second "www." standing
//       after "/", ".", "_", a word character, "//", "ftp://" or "hxxp://" IS a rule-J address when it
//       stands alone and is counted here as one. The ONLY position skipped is the "www." of a
//       "scheme://www." whose own scheme position was itself counted: one address, counted once. NO
//       JOINER IS LISTED ANYWHERE -- a comma, a pipe, a semicolon, a slash, nothing at all or a joiner
//       nobody has thought of yet puts the second address's own start on the line, and a start is
//       counted wherever it stands;
//   (5) FAIL CLOSED, every way. A missing register, an unreadable one, a short row, a bad fingerprint,
//       a rule or class that is not J/fed-site, a page outside promotions/<wing>/{archive,rp}/*.html, a
//       shape that is not one of rule J's own three, an item whose address count is MISSING (anything
//       but exactly 1) or any throw leaves the row UNHONOURED and the item HARD. With no register file
//       at all this file's output is byte-identical to its own base.
const PF_FILED_PATH = join(SCRIPT_ROOT, "scripts", "ops", "publish-shape-receipts.tsv");
const PF_FILED_PAGE = /^promotions\/[A-Za-z0-9._-]+\/(?:archive|rp)\/[A-Za-z0-9._-]+\.html$/;
// ---- OWNSITE1 ROUND 5 (D1044, the Janitor 2026-12-19; the coordinator's wing-scoped-receipt
// design, with lane OWNSITEV1's conditions through its round-3 read) -- A WING-SCOPED RULE-J
// RECEIPT, AND AMBIGUITY IS A REFUSAL -----------------------------------------------------------
// WHAT THIS IS. Round 1 read the registry and OWNSITEV1 failed it: an addresses[] entry is a
// provenance label, not a line anyone read. THE REGISTRY IS NOT READ ANYWHERE HERE. What is
// widened instead is the RECEIPT, the one thing the ruling's test ("nothing passes that has not
// been read once") can stand on: every receipt is a line the coordinator read.
// A WING ROW's scope is promotions/<wing>/archive/ or promotions/<wing>/rp/ -- one wing's own
// served documents and nothing wider: no council scope, no host scope, no pattern. A council's
// address on a member wing is read once FOR THAT WING and filed for that wing. A row carries the
// gate's own value fingerprint, the fingerprint of the WHOLE ADDRESS TOKEN read on the line, and
// that token's length, and it clears an item only when every page-receipt test of today holds --
// the same value fingerprint, exactly ONE rule-J address on the line -- and the token matches.
// THE TOKEN RULE, AND WHY IT IS WHAT IT IS. Round 3 read the line "as a browser shows it" by
// deciding each tag and each invisible character from the ONE character beside it. OWNSITEV1
// round 3 broke that with RUNS: nested tags, an empty element pair, "</a><font>", a comment then
// a tag, two zero-width characters together -- in each, a tag or an invisible character sees
// another one beside it and is read as a space, so the checker saw the filed token while a reader
// saw a longer address. Eight lines passed that should not have.
// SO THE RULE IS NOT "GUESS THE READER'S VIEW" ANY MORE. IT IS "IF THE LINE CAN BE READ TWO WAYS,
// IT HAS NO TOKEN". Every honest reading is computed and they must agree:
//   reading A: every tag, comment and processing instruction removed with NOTHING in its place,
//              and every format character (Unicode Cf) and soft hyphen removed;
//   reading B: every tag, comment and instruction replaced by ONE space, and every format
//              character and soft hyphen replaced by one space;
//   each of those with the entities csPlain decodes decoded ONCE and decoded TWICE: four readings.
// If any reading does not carry EXACTLY ONE rule-J address, or the four tokens differ in any
// character or in length, THE LINE HAS NO TOKEN: no wing row can match it, and the filing tool
// refuses to file from it. Such a line is not forbidden -- it needs an ordinary PAGE receipt,
// which a person reads.
// WHAT THAT GIVES, by construction and not case by case: a tag, a comment, an instruction, a
// zero-width or bidi character or a soft hyphen INSIDE OR TOUCHING the address makes the two
// readings differ, so the line is refused however long the run and whatever its kind. A clean
// address between spaces, between quotes, or wrapped whole in a tag pair ("<b>address</b>") reads
// the same every way and passes. The eight lines OWNSITEV1 found are refused by the rule itself;
// not one of them is patched for.
// STILL TRUE FROM THE EARLIER ROUNDS: a deeper path, a plain file, a query, a fragment, userinfo,
// a glued prefix and an address inside a redirect are each a DIFFERENT TOKEN (F1, F3); two
// addresses on one line stay hard (F2); the value fingerprint test is today's, unchanged.
// WHO CAN WRITE A ROW is not answered in this file: OWNSITEV1 found that a wave's page-corrections
// row can reach any path in the museum (its C1), which is older and wider than this change and is
// lane PAGECORRPATH1's. THIS CHANGE INSTALLS ONLY AFTER THAT FIX.
const PF_FILED_WING = /^promotions\/[A-Za-z0-9._-]+\/(?:archive|rp)\/$/;
const PF_FILED_W = new Map();          // scope -> (value fp -> Set of token fps read for it)
let PF_FILED_WN = { rows: 0, ok: 0, bad: 0, offered: 0, honoured: 0, notoken: 0, multi: 0 };
function pfWingScopeOf(f) {
  const m = /^(promotions\/[A-Za-z0-9._-]+\/(?:archive|rp)\/)[A-Za-z0-9._-]+\.html$/.exec(String(f || ""));
  return m ? m[1] : "";
}
// the boundary set: every Unicode white-space character (U+00A0, U+2007 and U+202F among them),
// both quotation marks and the angle brackets. Format characters never reach it -- every reading
// has already taken them out -- but they are named here as well, so the set is the same set the
// filing tool has.
const PF_TOK_STOP = /[\s​‌‍⁠﻿"'<>]/;
function pfTokenBounds(s, idx) {
  let a = idx, b = idx;
  while (a > 0 && !PF_TOK_STOP.test(s[a - 1])) a--;
  while (b < s.length && !PF_TOK_STOP.test(s[b])) b++;
  return [a, b];
}
function pfTokenAt(p, idx) {
  const s = String(p);
  const [a, b] = pfTokenBounds(s, idx);
  return s.slice(a, b);
}
// the markup a reading takes out: a comment, a processing instruction, a declaration, a tag. In
// that order, so a comment carrying ">" is not cut short by the tag pattern.
const PF_MARKUP = [/<!--[\s\S]*?-->/g, /<\?[\s\S]*?\?>/g, /<![^>]*>/g, /<[^<>]{0,400}>/g];
const PF_FORMATC = /[\p{Cf}­]/gu;      // every format character, and the soft hyphen
// R4-2: the bidi controls -- the Arabic letter mark, the two marks, the embeddings, the overrides,
// their terminator and the four isolate characters.
const PF_BIDI = /[؜‎‏‪-‮⁦-⁩]/;
const pfEnt = (s) => s.replace(/&nbsp;|&#160;/gi, " ").replace(/&lt;/gi, "<").replace(/&gt;/gi, ">")
  .replace(/&quot;/gi, '"').replace(/&#0*39;|&#x0*27;/gi, "'").replace(/&amp;/gi, "&");
// ONE reading of a raw line: `fill` is what markup and format characters leave behind ("" or " "),
// `times` how often the entities are decoded.
function pfRead(raw, fill, times) {
  let s = String(raw);
  for (const rx of PF_MARKUP) s = s.replace(rx, fill);
  s = s.replace(PF_FORMATC, fill);
  for (let i = 0; i < times; i++) s = pfEnt(s);
  return s;
}
// kept under its round-3 name, and it is reading B: the view that matches csPlain's own habit of
// leaving a space where markup stood.
const pfVisible = (raw) => pfRead(raw, " ", 1);
// every position at which one of rule J's own three patterns matches when anchored there --
// pfJCount's own method, as positions. (PF_J_ANCHOR and PF_J_CAND stand further down this file;
// this runs at scan time, long after they are initialised.)
function pfJAt(s) {
  const p = String(s);
  PF_J_CAND.lastIndex = 0;
  const at = [];
  for (let m; (m = PF_J_CAND.exec(p)) !== null; ) {
    if (!m[0]) { PF_J_CAND.lastIndex++; continue; }
    const i = m.index;
    if (m[0].length === 4) {
      let same = false;
      for (const k of [7, 8]) if (i >= k && at.includes(i - k) && PF_J_SCHEME.test(p.slice(i - k, i))) same = true;
      if (same) continue;
    }
    for (const rx of PF_J_ANCHOR) { rx.lastIndex = i; if (rx.test(p)) { at.push(i); break; } }
  }
  return at;
}
// THE TOKEN OF A LINE, or "" when the line can be read two ways. Four readings; each must carry
// exactly one rule-J address; all four tokens must be the same string.
function pfVisibleToken(raw) {
  // R4-2 (OWNSITEV1 round 4): ANY bidi control ANYWHERE on the line makes the line tokenless. An
  // override, an embedding, an isolate, a terminator or a mark changes the ORDER in which a reader
  // sees the characters -- inside an RTL isolate the address's own trailing "/" moves to the other
  // end, and an override shows it mirrored -- so "the same address in the same order" stops being
  // true. On 1990s English pages such a character is never innocent, and the verifier measured the
  // cost at zero: not one of the 52 lines PROMOTE.tsv names, their 42 pages, or the 234 rule-J
  // pages of the live register carries one.
  if (PF_BIDI.test(String(raw))) return "";
  let tok = null;
  for (const fill of ["", " "]) {
    for (const times of [1, 2]) {
      const v = pfRead(raw, fill, times);
      // R4-1 (OWNSITEV1 round 4): markup the tag pattern did not take out. A tag longer than 400
      // characters, and a tag or comment left open at the end of a line that the NEXT line closes
      // (ordinary hand-written 1990s HTML), both leave a "<" standing where a browser is still
      // inside markup -- and a reader then sees a longer address than this line shows. So a "<"
      // still followed by a letter, "!", "/" or "?" in ANY reading makes the line tokenless.
      if (/<[A-Za-z!/?]/.test(v)) return "";
      const at = pfJAt(v);
      if (at.length !== 1) return "";
      const t = pfTokenAt(v, at[0]);
      if (!t) return "";
      if (tok === null) tok = t;
      else if (t !== tok || t.length !== tok.length) return "";
    }
  }
  return tok || "";
}
// THE ONE NORMALIZATION, and no other: a scheme rule J's own patterns can begin with (http, https,
// ftp) dropped, ONE leading "www." dropped, the host lower-cased, ONE trailing "/" dropped; the
// path, its case, a tilde, a query and a fragment EXACT. No index.htm(l) rule, no decoding. A
// generic scheme rule would read the glued prefix of "xyzhttp://host/..." as a scheme of its own
// and make that token equal to the clean one -- measured, it passed until this was narrowed.
function pfTokenNorm(t) {
  let s = String(t).trim();
  s = s.replace(/^(?:https?|ftp):\/\//i, "");
  s = s.replace(/^www\./i, "");
  const i = s.search(/[/?#]/);
  const host = (i === -1 ? s : s.slice(0, i)).toLowerCase();
  let rest = i === -1 ? "" : s.slice(i);
  rest = rest === "/" ? "" : rest.replace(/\/$/, "");
  return host + rest;
}
const pfTokenFp = (t) => createHash("sha1").update(pfTokenNorm(t)).digest("hex").slice(0, 8);
// the fingerprint a rule-J item carries: "" where the line reads two ways, so an item can never be
// cleared by a row that happens to carry the hash of nothing.
const pfLineTokenFp = (raw) => { const t = pfVisibleToken(raw); return t ? pfTokenFp(t) : ""; };
// ---- end OWNSITE1 ROUND 5 (the matcher is in pfExcused, the parse in the register loop)
const PF_FILED_SHAPES = new Set(["(personal page, ~user path)", "(personal page, free-host path)",
                                 "(personal page, member subdomain)"]);
const PF_FILED = new Map();
let PF_FILED_N = { rows: 0, ok: 0, bad: 0, why: "", multi: 0 };
// ---- PUBK1 (2026-12-17): RULE K ON THE RECEIPT ROUTE ------------------------------------------------
// WHY A RECEIPT AND NOT A RULE. L-PUBSHAPE judges a batch before it lands, so a served verbatim document
// that bills one of the batch's OWN wrestlers after a credit label fails rule K although the gate passes
// the same bytes after landing. Two earlier rounds of this lane tried to answer that inside the checker
// -- by reading the batch's own minted names into the register. The independent read PUBKREAD1 showed
// that no automatic test can tell a character from a credit dressed as one: one builder-written row (an
// appearance, a unit membership, a tenure, or an alias on another record) satisfied every version of the
// test, and no judge law refuses any of them. The cost of being wrong is a real person's name served
// unwithheld. So THE CHECKER LEARNS NO NAME BY ITSELF (addendum 2 T1): with no receipt, every rule here
// knows exactly what it knows today, the live register, and the pre-landing refusal STANDS -- it is the
// one place a reader is made to look. The exception is a RECEIPT the coordinator files after reading the
// line, exactly as rule J already has one (T2).
// WHAT A K RECEIPT IS, and all it is: one page, rule K, one value fingerprint, class
// credit-by-own-character. It excuses that one item on that one page and nothing else -- not the same
// name on another page, not another rule's item on the same page, never rule H or M, and never a deny
// row, a takedown hit or a contact class (none of which reads this map).
// AND IT IS HONOURED ONLY WHILE THE NAME IS A RECORD (T2 (c)): the fingerprint must be the fingerprint
// of the name, or an aka, of a CHARACTER OR UNIT that is live in the museum's own register now, or that
// a LANDABLE row of the batch under judgement mints (the appliers' own tests, the live-target-shard
// array test included). A receipt for a name that is no record at all honours nothing, and a receipt for
// a batch that never lands excuses nothing once the batch is gone.
const PF_K_SHAPE = "(credit full name)";                 // rule K's own item label, and the only one
const PF_KRCPT = { filed: 0, offered: 0, honoured: 0, norecord: 0, malformed: 0, nocount: 0,
                   overcount: 0, spent: new Map(), built: false, why: "" };
const PF_K_FPS = new Set();          // infoFp of every name/aka a live or batch-minted character or unit carries
const PF_K_NAME_FIELDS = [["name"], ["aliases", "also_known_as", "alt_names", "nicknames", "ring_names",
                                     "aka"]];
function pfKAddRow(r) {
  if (!r || typeof r !== "object") return;
  for (const f of PF_K_NAME_FIELDS[0]) if (typeof r[f] === "string" && r[f].trim()) PF_K_FPS.add(infoFp(r[f]));
  for (const f of PF_K_NAME_FIELDS[1]) {
    const v = r[f];
    if (Array.isArray(v)) {
      for (const x of v) {
        const s = typeof x === "string" ? x : (x && typeof x === "object" ? x.name : null);
        if (typeof s === "string" && s.trim()) PF_K_FPS.add(infoFp(s));
      }
    } else if (typeof v === "string" && v.trim()) PF_K_FPS.add(infoFp(v));
  }
}
// THE BATCH'S OWN MINTS, by the appliers' own tests -- read ONLY to test a receipt, never to learn a
// name for any rule: scripts/ops/apply-delta.py (line 117 the seven shard names, 129-130 a dict row,
// 126-134 a new id appended, 82-94 a changed live row refuses the whole wave) and
// scripts/fixers/apply-shard-append.py (11-12 the name and kind, 13-21 the target shard must exist,
// 31-32 BOTH the live target shard AND the delta file must be bare ARRAYS -- the test PUBKREAD1 found
// missing in round 2, where 7 live shard files under data/shards/_headers/ are dicts -- 35 a dict with a
// truthy id, 38 a new id).
function pfKWaveMints(dir) {
  const arrAt = (p) => { try { const d = JSON.parse(readFileSync(p, "utf8")); return Array.isArray(d) ? d : null; } catch { return null; } };
  const sd = join(dir, "shards");
  const own = new Map();                                  // "<wing>/<kind>" -> the batch's own array
  if (existsSync(sd)) {
    for (const w of readdirSync(sd).sort()) {
      for (const k of ["characters", "units"]) {
        const rows = arrAt(join(sd, w, `${k}.json`));
        if (rows === null) continue;                      // not a bare array: apply-delta merges nothing
        own.set(`${w}/${k}`, rows);
        for (const r of rows) if (r && typeof r === "object" && !Array.isArray(r)) pfKAddRow(r);
      }
    }
  }
  for (const n of readdirSync(dir).sort()) {
    const m = /^(characters|units)-append-(.+)\.json$/.exec(n);
    if (!m) continue;
    const [, k, slug] = m;
    const live = arrAt(join(SCRIPT_ROOT, "data", "shards", slug, `${k}.json`));
    const mine = own.get(`${slug}/${k}`);
    if (live === null && !Array.isArray(mine)) continue;   // no array to append into: nothing lands
    const rows = arrAt(join(dir, n));
    if (rows === null) continue;                           // the delta file itself must be an array
    for (const r of rows) {
      if (!r || typeof r !== "object" || Array.isArray(r)) continue;
      if (typeof r.id !== "string" || !r.id) continue;     // apply-shard-append.py line 35
      pfKAddRow(r);
    }
  }
}
// Built ONCE, and only when a K receipt is actually offered against an item: with no K receipt in the
// register nothing here reads a byte, so the output is byte-identical to this file's own base.
function pfKBuild() {
  PF_KRCPT.built = true;
  try {
    for (const f of ["characters.json", "units.json"]) {
      const p = join(SCRIPT_ROOT, "data", f);
      if (!existsSync(p)) continue;
      const d = JSON.parse(readFileSync(p, "utf8"));
      const rows = Array.isArray(d) ? d : (d[f.slice(0, -5)] || []);
      for (const r of rows) pfKAddRow(r);
    }
    const ap = join(SCRIPT_ROOT, "data", "aliases.json");
    if (existsSync(ap)) {
      const d = JSON.parse(readFileSync(ap, "utf8"));
      for (const r of (Array.isArray(d) ? d : (d.aliases || []))) {
        if (r && typeof r === "object") pfKAddRow({ name: r.to });   // an alias row forwards to a record
      }
    }
    if (PF_WAVE_DATA.dir && existsSync(PF_WAVE_DATA.dir)) pfKWaveMints(PF_WAVE_DATA.dir);
  } catch (e) {
    PF_K_FPS.clear();                                      // FAIL CLOSED: no receipt is honoured
    PF_KRCPT.why = (e && (e.code || e.name)) || "error";
  }
}
const pfKNameIsRecord = (fp) => {
  if (!PF_KRCPT.built) pfKBuild();
  return PF_K_FPS.has(fp);
};
try {
  const ftxt = readFileSync(PF_FILED_PATH, "utf8");
  for (const ln of ftxt.split("\n")) {
    if (!ln.trim() || ln.startsWith("#")) continue;
    PF_FILED_N.rows++;
    const c = ln.split("\t");
    // lane PUBK1 (addendum 3): a rule-J row is EIGHT columns, exactly as base, and anything else is bad
    // for rule J. A rule-K row is TEN or ELEVEN: the eight, the LINE fingerprint, the FILER word, and
    // (round 5, the coordinator on the reader's FIX 1) HOW MANY identical lines the gate reported on that
    // page when the row was filed. A row with no count, or a count that is not a plain number of at least
    // one, is read as a count of ONE: a receipt clears exactly what was read when it was filed, and never
    // a second line that was not.
    // OWNSITE1 round 5: a rule-J row is EIGHT columns with a PAGE scope, exactly as base, or TEN
    // with a WING scope, the token fingerprint as the ninth and that token's length as the tenth.
    // Rule K's ten- and eleven-column rows are told apart by their own rule letter.
    if (c.length !== 8 && !((c.length === 10 || c.length === 11) && c[1].trim() === "K")
        && !(c.length === 10 && c[1].trim() === "J")) { PF_FILED_N.bad++; continue; }
    const page = c[0].trim(), rule = c[1].trim(), fp = c[2].trim();
    const cls = c[3].trim(), shape = c[4].trim(), len = c[5].trim();
    const when = (c[6] || "").trim(), note = (c[7] || "").trim();
    const lfp = (c[8] || "").trim(), filer = (c[9] || "").trim();
    const cnt = (c[10] || "").trim();
    if (rule === "K" && c.length !== 10 && c.length !== 11) { PF_FILED_N.bad++; continue; }
    // OWNSITE1 round 5 (OWNSITEV1's C5): A WING ROW IS CHECKED LIKE EVERY OTHER ROW, and here,
    // before the page tests below, because its scope is a folder and not a page. Class fed-site,
    // rule J's own shape label, an 8-hex value fingerprint, a plain value length, a wing scope
    // with no ".." and no "*", an 8-hex token fingerprint, and a token length that is a plain
    // number from 4 to 400 and never shorter than the value in it. Any one of them wrong: the row
    // is IGNORED and COUNTED, and the counts are printed.
    if (rule === "J" && c.length === 10) {
      const tfp = (c[8] || "").trim().toLowerCase(), tlen = (c[9] || "").trim();
      PF_FILED_WN.rows++;
      const badRow = (cls !== "fed-site")
        || !PF_FILED_SHAPES.has(shape)
        || !/^[0-9a-f]{8}$/.test(fp)
        || !/^[0-9]{1,4}$/.test(len)
        || page.includes("..") || page.includes("*") || !PF_FILED_WING.test(page)
        || !/^[0-9a-f]{8}$/.test(tfp)
        || !/^[0-9]{1,4}$/.test(tlen) || Number(tlen) < 4 || Number(tlen) > 400
        || Number(tlen) < Number(len);
      if (badRow) { PF_FILED_WN.bad++; PF_FILED_N.bad++; continue; }
      let m = PF_FILED_W.get(page);
      if (!m) { m = new Map(); PF_FILED_W.set(page, m); }
      let s = m.get(fp);
      if (!s) { s = new Set(); m.set(fp, s); }
      s.add(tfp);
      PF_FILED_WN.ok++;
      PF_FILED_N.ok++;
      continue;
    }
    // lane PUBK1 (2026-12-17, the coordinator's addendum 2 T2): rule K joins rule J on this route, with
    // ONE class of its own -- credit-by-own-character -- and nothing else changes. A row of any other
    // rule or class is still counted bad and honours nothing: never rule H, never rule M, never a deny
    // row, a takedown hit or a contact class (none of those reaches this map at all).
    if (rule !== "J" && rule !== "K") { PF_FILED_N.bad++; continue; }       // never a contact rule
    if (rule === "J" && cls !== "fed-site") { PF_FILED_N.bad++; continue; } // the one class rule J files
    if (rule === "K" && cls !== "credit-by-own-character") { PF_FILED_N.bad++; continue; }
    if (!/^[0-9a-f]{8}$/.test(fp)) { PF_FILED_N.bad++; continue; }          // the gate's own infoFp shape
    if (page.includes("..") || page.includes("*") || !PF_FILED_PAGE.test(page)) { PF_FILED_N.bad++; continue; }
    if (rule === "J" && !PF_FILED_SHAPES.has(shape)) { PF_FILED_N.bad++; continue; }   // rule J's own three
    if (rule === "K" && shape !== PF_K_SHAPE) { PF_FILED_N.bad++; continue; }          // rule K's own label
    if (!/^[0-9]{1,4}$/.test(len)) { PF_FILED_N.bad++; continue; }
    if (rule === "K") {
      // A K ROW IS HONOURED ONLY WHEN IT IS WHOLE (addendum 3 X2): the line fingerprint, a filer word, a
      // date-time in the house form and a note of at least twenty characters, every one of them
      // non-empty. A row lacking any of them is IGNORED and COUNTED -- a careless hand-written row is
      // inert, not fatal, and the count says one was seen.
      if (!/^[0-9a-f]{8}$/.test(lfp) || !filer || filer.length < 2 ||
          !/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?$/.test(when) || note.length < 20) {
        PF_KRCPT.malformed++;
        continue;
      }
      // ONE PAGE, ONE NAME, ONE LINE -- and at most as many occurrences of that line as the gate
      // reported when the row was filed (round 5). A missing or malformed count is ONE, which is what
      // every row written before this change means: one line read, one line cleared.
      const n = /^[0-9]{1,3}$/.test(cnt) && Number(cnt) >= 1 ? Number(cnt) : 1;
      if (!/^[0-9]{1,3}$/.test(cnt) || Number(cnt) < 1) PF_KRCPT.nocount++;
      PF_FILED.set(`${page}::K::${fp}::${lfp}`, n);
      PF_KRCPT.filed++;
      PF_FILED_N.ok++;
      continue;
    }
    PF_FILED.set(`${page}::${rule}::${fp}`, 1);
    PF_FILED_N.ok++;
  }
} catch (e) {
  PF_FILED.clear();                                                         // FAIL CLOSED: nothing cleared
  PF_FILED_W.clear();                                                       // OWNSITE1 round 5: and no wing row
  PF_FILED_WN = { rows: 0, ok: 0, bad: 0, offered: 0, honoured: 0, notoken: 0, multi: 0 };
  PF_FILED_N = { rows: 0, ok: 0, bad: 0, multi: 0,
                 why: (e && e.code === "ENOENT") ? "absent" : "unreadable" };
}
// HOW MANY rule-J-shaped addresses stand on ONE plain line. Rule J's own three patterns, ANCHORED at
// each position the line offers (the sticky flag), and nothing else: every position where one of them
// matches is one address. The candidates are the only positions any of the three can begin at, since
// all three begin with (?:https?:\/\/|www\.); the one candidate skipped is the "www." of a
// "scheme://www." whose scheme position was itself counted, which is the same address's own start.
const PF_J_ANCHOR = [PF_TILDE, PF_FREEHOST, PF_FREESUB].map((rx) => new RegExp(rx.source, "iy"));
const PF_J_CAND = /https?:\/\/|www\./gi;
const PF_J_SCHEME = /^https?:\/\/$/i;
function pfJCount(p) {
  const s = String(p);
  PF_J_CAND.lastIndex = 0;
  const at = [];
  for (let m; (m = PF_J_CAND.exec(s)) !== null; ) {
    if (!m[0]) { PF_J_CAND.lastIndex++; continue; }
    const i = m.index;
    if (m[0].length === 4) {                      // a bare "www."
      let same = false;                           // ... belonging to a scheme start already counted
      for (const k of [7, 8]) if (i >= k && at.includes(i - k) && PF_J_SCHEME.test(s.slice(i - k, i))) same = true;
      if (same) continue;
    }
    for (const rx of PF_J_ANCHOR) {
      rx.lastIndex = i;
      if (rx.test(s)) { at.push(i); break; }
    }
  }
  return at.length;
}
// the ONE membership test both lookups below use: the installed map first, then the filed rows under
// every guard above. The installed map's own behaviour is unchanged.
const pfExcused = (w) => {
  if (PF_EXCLUDE.has(`${w.f}::${w.r}::${w.fp}`)) return true;
  if (w.r === "K") {                                               // lane PUBK1, addendum 2 T2
    // addendum 3 X1: the key carries the ITEM'S OWN LINE as well, so a receipt answers the one line a
    // person read. A second credit line with the same name on the same page needs its own receipt, and
    // an edited line no longer matches: it fails closed and is read again. A rule-K item is never looked
    // up under rule J's three-part key, and a rule-J row can never carry this one.
    // ROUND 5 (the coordinator on the reader's FIX 1): the line fingerprint is the line's TEXT, so a
    // BYTE-IDENTICAL second credit line on the same page carries the same key. A receipt clears exactly
    // what was read when it was filed: at most as many occurrences as the row's count, taken in PAGE
    // ORDER, and any further identical line stays HARD until it is read and receipted itself. Each item
    // is classified twice in one run, so the decision AND the allowance it spent are settled once, on
    // the item itself.
    if (w.pubk1K) return w.pubk1OK === true;
    const key = `${w.f}::K::${w.fp}::${w.lfp || ""}`;
    if (!PF_FILED.has(key)) return false;
    w.pubk1K = 1;
    PF_KRCPT.offered++;
    const allowed = PF_FILED.get(key) || 1;
    const spent = PF_KRCPT.spent.get(key) || 0;
    if (spent >= allowed) {              // this line was read `allowed` times; this occurrence was not
      PF_KRCPT.overcount++;
      w.pubk1OK = false;
      return false;
    }
    const ok = pfKNameIsRecord(w.fp);                              // live record, or one this batch mints
    if (ok) {
      PF_KRCPT.spent.set(key, spent + 1);
      PF_KRCPT.honoured++;
    } else {
      PF_KRCPT.norecord++;
    }
    w.pubk1OK = ok;
    return ok;                                                     // no record: honours nothing
  }
  if (!PF_FILED.has(`${w.f}::${w.r}::${w.fp}`)) return pfWingReceipt(w);   // base's own lookup, for rule J
  if (w.r !== "J") return false;                                   // else a filed row answers rule J alone
  if (w.jn !== 1) { PF_FILED_N.multi++; return false; }             // one address per line, and fail-closed
  return true;
};
// OWNSITE1 ROUND 5: THE WING-SCOPED ROW'S OWN LOOKUP. Asked only where no page row answers, so
// every page receipt behaves exactly as today and no page-row count moves. Every test of a page
// receipt holds here too, and one more: the line's own token -- the one every honest reading of
// the line agrees on -- must be a token the coordinator read and filed. A line that reads two
// ways carries no token and is never cleared. Each item is decided once.
function pfWingReceipt(w) {
  if (!w || w.r !== "J") return false;
  if (w.ownSeen !== undefined) return w.ownSeen;
  w.ownSeen = false;
  const scope = pfWingScopeOf(w.f);                                // a served document of ONE wing
  if (!scope) return false;
  const m = PF_FILED_W.get(scope);
  if (!m) return false;
  const s = m.get(w.fp);                                           // the gate's own value fingerprint
  if (!s) return false;
  PF_FILED_WN.offered++;
  if (w.jn !== 1) { PF_FILED_WN.multi++; PF_FILED_N.multi++; return false; }   // one address per line
  if (typeof w.tfp !== "string" || !w.tfp) { PF_FILED_WN.notoken++; return false; }  // fail closed
  if (!s.has(w.tfp)) { PF_FILED_WN.notoken++; return false; }      // another token: its own read
  w.ownSeen = true;
  w.ownScope = scope;
  PF_FILED_WN.honoured++;
  return true;
}
// ---- end PUBJROUTE4
// ---- PUBRED1 (2026-12-02): THE PUBLISH SHAPES BIND WHAT IS BEING PUBLISHED --------------------------
// Window 954's gate went red at the privacy step on 6,751 publish-shape items, 20 minutes after the
// 03:58 install: H 543 on 463 files, J 6,208 on 4,654 files, 5,100 served documents on 1,004 wings --
// and every one of them a STANDING served artifact, committed in the museum tree long before the
// window (measured by lane PUBRED1 from the gate's own two logs; this window's delta contributed 0).
// ops/cycle.sh runs preflight -> gate -> chain -> window and the WINDOW is where READY waves land, so
// the gate's privacy step reads the tree BEFORE the window it gates has added anything to it. A hard
// shape bound to the whole served tree therefore cannot be answered by the window it blocks: 10 READY
// waves sat behind 6,751 items that no one of them put there, and the red handler waited 6 h for an
// input that was never going to move.
// THE RULE NOW: a publish-side rule binds what is about to be PUBLISHED -- the files this cycle adds
// or changes, which is git's own working-tree change set against HEAD, exactly the bytes the chain is
// about to commit. On those, H and J are hard failures exactly as lane PUBFIX1 staged them.
// A STANDING item is NOT dropped and NOT softened: it is counted by rule and by wing and written,
// term-free, to a sweep list beside the privacy-info sidecar, so the backlog is owned and worked by
// withholding waves (PUBFIX1's own verdict: "the size of the publish-side backlog the switch will
// have to work through") instead of holding every window red for ever.
// FAIL CLOSED: where git cannot name the change set, every item is hard, exactly as today.
let PF_CHANGED = null;          // Set of repo-relative paths this cycle adds or changes, or null
let PF_CHANGED_WHY = "";        // why it is null, when it is
const PF_STANDING = [];         // the sweep list's rows (term-free: rule, page, line, shape, len, fp)

// ---- PUBHEADJ1 (lane RED956, 2026-12-02): A STANDING J ITEM IS STILL STANDING WHEN ITS PAGE IS TOUCHED -----
// Gate 956 went red on 12 rule-J items on 9 served documents in 4 wings. Every one of the 12 stood COMMITTED
// in those same files (committed 10-23 to 11-23) and not one was added or changed by anything this cycle did:
// eleven MIMECORR correction waves landed in window 955 and took MIME transport line breaks out of ten served
// documents (69 lines joined into 20; markers, words and all three ~-paths identical on both sides of the
// diff). Under PUBRED1's file-level scope that touch promoted every standing item on those pages to a hard
// failure -- and no window could answer them: the one-writer withhold route REFUSES a fingerprint no deny row
// carries (withhold_fp_build.py line 52) and there is no house route to declare a new deny row (journal
// 2026-11-24 22:03), the two in-place redactors resolve a value by LEDGER ROW and a publish-shape line carries
// none (HSWEEP1 VERDICT 2(c)), and a wave lands in the WINDOW, which comes after the gate it is blocked by.
// So the red handler sat WAITING for an input that could not move -- the exact failure PUBRED1 was installed
// to end, one scope-level down. 6,196 further standing J items on 4,647 served documents across 937 wings are
// one fixer or correction wave away from the same red.
// THE RULE NOW, for rule J only: an item on a file this cycle changes is hard unless THE SAME VALUE ALREADY
// STANDS, UNWITHHELD AND UNDER RULE J, IN THAT VERY FILE AT HEAD -- in which case the museum is not publishing
// it anew and it is STANDING, counted and swept exactly as PUBRED1 counts and sweeps it. PUBRED1's ARM C still
// holds where it means something: a NEW personal page in a wave still reds, item for item, and so does a new
// path on an old page. Rule H is NOT narrowed (PUBRED1 read 39 of 39 H items as a person's own address; J it
// read as "NOT right on most standing items", at least 27 pct the fed's own site).
// FAIL CLOSED, every way out: an untracked or new file, a blob git cannot show, no allow list loaded, a null
// scope, or ANY throw leaves the set null and the item HARD. The HEAD scan is the live J scan's own code --
// the same three regexes, the same CS_WITHHELD skip, the same csPlain, the same allowTerms, the same
// PF_MAX_PER_FILE bound -- so it can only ever find FEWER items than a true scan of those bytes, never more.
// It never reads a value out, prints a path or a value, writes anything, or touches the worktree (one
// read-only `git show` per changed served file, at most once each, cached).
// ---- KSTAND1 (2026-12-29): ONE READ OF A FILE'S HEAD BYTES, shared by the rule-J scan above and the
// rule-K scan below, so a changed served file carrying items of both rules is still shown ONCE. Read
// only, cached by path, and null on ANY failure -- which each caller turns into a HARD item.
const PF_HEAD_TEXT = new Map();  // repo path -> the file's bytes at HEAD as text, or null
function pfHeadText(f) {
  if (PF_HEAD_TEXT.has(f)) return PF_HEAD_TEXT.get(f);
  let t = null;
  try {
    t = execFileSync("git", ["show", "HEAD:" + f], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  } catch (e) {
    t = null;                    // an untracked or new file, or a blob git cannot show
  }
  PF_HEAD_TEXT.set(f, t);
  return t;
}
const PF_HEAD_J = new Map();     // repo path -> Set of value fps standing under J in that file at HEAD, or null
function pfHeadJFps(f) {
  if (PF_HEAD_J.has(f)) return PF_HEAD_J.get(f);
  let out = null;
  try {
    if (!Array.isArray(allowTerms)) throw new Error("no allow list loaded");
    const text = pfHeadText(f);
    if (text === null) throw new Error("no HEAD blob");
    const set = new Set();
    if (PF_PAGE_PRE.test(text.toLowerCase())) {
      for (const ln of text.split("\n")) {
        if (set.size >= PF_MAX_PER_FILE) break;
        if (!PF_PAGE_PRE.test(ln)) continue;
        const p = csPlain(ln);
        if (CS_WITHHELD.test(p)) continue;
        const t = PF_TILDE.exec(p);
        const h = t ? null : PF_FREEHOST.exec(p);
        const sd = (t || h) ? null : PF_FREESUB.exec(p);
        if (!t && !h && !sd) continue;
        const u = (t || h || sd)[0];
        if (allowTerms.includes(u.toLowerCase())) continue;
        set.add(infoFp(u));
      }
    }
    out = set;
  } catch (e) {
    out = null;                  // FAIL CLOSED: the item stays hard
  }
  PF_HEAD_J.set(f, out);
  return out;
}
// ---- KSTAND1 (lane KSTAND1, 2026-12-29): THE SAME RULE FOR K --------------------------------------
// PUBHEADJ1 above gave rule J what PUBRED1 gives a file this cycle does not touch: a value that
// ALREADY STANDS, unwithheld and under its own rule, in that very file at HEAD is not being published
// anew, so it is STANDING -- counted and swept, never a red. Rule K had no such rule, and the cost is
// the same one measured twice: gate 1068 went red on a rule-K credit line
// that stands committed in its own file, on a page this cycle touched for another reason, and 96 such
// standing K items sit on served documents across the tree (the 17:27:02Z sweep list). Every one of
// them is a landing stopped as soon as a fixer or a correction wave so much as reflows its page, and
// no window can answer it: a wave lands AFTER the gate it is blocked by, and the rule-K receipt route
// answers one READ line, not a backlog.
// THE RULE NOW, for rule K: an item on a file this cycle changes is hard unless THE SAME NAME ALREADY
// STANDS, UNWITHHELD, ON THE SAME CREDIT LINE, UNDER RULE K, IN THAT VERY FILE AT HEAD -- and no more
// often than it stands there.
// ROUND 2 (the coordinator on reader KSTAND1V's F1a-F1d, 2026-12-29). Round 1 keyed on the VALUE's
// fingerprint alone and the reader walked through it four ways. Every one of the four is closed here,
// and the narrowing costs nothing: cycle 1068's own item keeps its LINE fingerprint across the reflow
// that moved it (HEAD line 917, working tree line 938, both da8b5281), so the narrowed key still
// reads it as standing.
//   F1c THE KEY IS THE VALUE'S FINGERPRINT **AND THE LINE'S**. A NEW credit line carrying a name that
//       stands at HEAD on ANOTHER line was being read as standing; it is the page publishing that name
//       on a line it never carried, and it is HARD. The line fingerprint is the item's own lfp -- the
//       field lane PUBK1 already puts on every rule-K item -- against the same fingerprint taken of
//       HEAD's line. An item with no legible lfp fails closed.
//   F1b/F1a COUNT CAPPED, AND A RECEIPTED LINE STAYS THE RECEIPT'S. The HEAD map carries HOW MANY
//       times each (value, line) pair stands at HEAD, and a clearance is spent at most that many
//       times, in PAGE ORDER, exactly as a filed rule-K receipt's count is spent. And where a filed
//       receipt NAMES this very line, this rule clears NOTHING at all: the receipt decides it, with
//       the receipt's own count, so a byte-identical second line past that count stays HARD instead of
//       walking out through HEAD. Each item is decided ONCE (pfStandsAtHead is asked twice on a
//       land-time run), so a decision and the allowance it spends are settled on the item itself.
//   F1d-F1n COULD A READER HAVE SEEN IT? A credit a reader never saw at HEAD cannot be a thing
//       the museum is already publishing. Three rounds answered that with a list of hiding
//       shapes and then with a hand-written tag walk, and the reader walked through both: a
//       close tag inside a <script> or a <textarea>, a close tag the browser ignores in a table
//       cell, text lying inside a tag. A hand-made walker is not how a browser reads a page, so
//       the question goes to A REAL HTML5 PARSER -- scripts/plain-text-node.py, html5lib, asked
//       ONLY for an item about to be cleared. Everything it does not answer with a clean PLAIN,
//       errors and timeouts included, is HARD. See pfPlainAtHead below.
// WHAT STILL REDS, item for item: a name new to the page, a NEW LINE carrying an old name, a page new
// to the tree (git can show no blob), a name the page withheld at HEAD and serves now, a name that
// stood only inside a comment, a renamed page, and PUBRED1's ARM C entire.
// THE SCAN IS THE LIVE RULE-K SCAN'S OWN CODE, over HEAD's bytes: the same PF_CREDIT_PRE prefilter,
// the same classifyLines categories, the same PF_FIRSTL_SPAN skip, the same csPlain, the same
// PF_STAFF_RE and CS_WITHHELD skips, the same pfNameRunsAfterLabel, the same allowTerms, the same
// infoFp and the same PF_MAX_PER_FILE bound. classifyLines is called DIRECTLY and never through
// pfLabelsOf: that cache is keyed by path, and HEAD's labels must never be able to answer for the
// working tree's.
// FAIL CLOSED, every way out: rule K off, no allow list loaded, the record register that rule K joins
// on not loaded (PF_KNOWN_OK false -- then a K item is report-only anyway, and here it never clears),
// no HEAD blob, no legible line fingerprint on the item, or ANY throw leaves it HARD.
// It never reads a value out, prints a path or a value, writes anything, or touches the worktree.
// ---- IS THE CREDIT IN PLAIN PAGE TEXT? ASKED OF A REAL HTML5 PARSER ----------------------------
// ROUND 5 (the coordinator, 2026-12-29, on reader KSTAND1V's fourth read). Rounds 2 and 3 answered
// "what a reader never saw at HEAD was never published" with a LIST of hiding shapes; round 4
// answered it with a hand-written tag walk. The reader walked through both, and his fourth read put
// the three remaining faults under one cause: a `</div>` inside a <script> or a <textarea> (F1k), a
// close tag the browser ignores inside a table cell or a button (F1l), text that lies inside a tag
// -- an attribute value over several lines, a tag cut in half, a quote never closed (F1m). THE
// RULING: a hand-made walker is not how a browser reads a page. Stop, and let a real HTML5 parser
// answer it. The walker is gone, into this lane's trash; nothing here parses HTML any more.
// WHO ANSWERS. scripts/plain-text-node.py, which stands beside this file, with html5lib from the
// system python's own dist-packages -- nothing fetched, nothing vendored. It is asked ONLY for a
// line this check is about to CLEAR AS STANDING, which on the whole site is 96 credits, so the cost
// is 96 short runs and not one per page. The page's HEAD bytes go on its stdin as DATA; the credit's
// own text is its one argument; it answers PLAIN, NOTPLAIN or ERROR on one line.
// ANYTHING THAT IS NOT A CLEAN `PLAIN` IS NOT STANDING: NOTPLAIN, ERROR, a crash, a non-zero exit, a
// timeout, no python, no html5lib, a stylesheet it cannot read. Each is the old hard rule and a red
// a person can answer by looking at the page, and each prints one line saying which it was.
// WHAT DOES NOT MOVE: the line fingerprint, HEAD's own count, the receipt's precedence and every
// other arm of this rule. The parser answers one question and nothing else.
const PF_PLAIN_TOOL = join(SCRIPT_ROOT, "scripts", "plain-text-node.py");
const PF_PLAIN_CSS = join(SCRIPT_ROOT, "style.css");
const PF_PLAIN_MS = 20000;                     // one page, one credit: a second is already generous
const PF_PLAIN = { asked: 0, plain: 0, notplain: 0, error: 0, why: new Map(), ms: 0 };
// F1o (reader KSTAND1V): the cache is keyed by the VALUE AND THE LINE, because the answer is
// about the credit on that line. Keyed by value alone it carried the same blindness as the
// question did: one answer for every line of the page that happens to name the same person.
const PF_PLAIN_CACHE = new Map();              // "path::valueFp::lineFp" -> true/false
// true only when a text node of the page at HEAD holds this credit, ON ITS OWN LINE, with
// nothing hiding above it
function pfPlainAtHead(f, value, line, vfp, lfp) {
  const key = `${f}::${vfp}::${lfp}`;
  if (PF_PLAIN_CACHE.has(key)) return PF_PLAIN_CACHE.get(key);
  let ok = false, why = "", answered = false;   // answered: the tool really did answer, one way
  const t0 = Date.now();
  try {
    const text = pfHeadText(f);
    if (text === null) throw Object.assign(new Error("no HEAD blob"), { pfWhy: "no HEAD blob" });
    if (typeof value !== "string" || !value.trim()) throw Object.assign(new Error("no value"), { pfWhy: "no value to ask about" });
    if (typeof line !== "string" || !line.trim()) throw Object.assign(new Error("no line"), { pfWhy: "no line to ask about" });
    const r = execFileSync("python3", ["-B", "-I", PF_PLAIN_TOOL, value, "--line", line, "--css", PF_PLAIN_CSS], {
      input: text, encoding: "utf8", timeout: PF_PLAIN_MS, maxBuffer: 8 * 1024 * 1024,
      stdio: ["pipe", "pipe", "pipe"],
    });
    const answer = String(r || "").split("\n")[0].trim();
    answered = true;
    ok = answer === "PLAIN";
    if (!ok) {
      if (answer.startsWith("NOTPLAIN")) why = answer.slice(9).trim() || "not plain";
      else { answered = false; why = "an answer this caller does not know"; }
    }
  } catch (e) {
    ok = false;
    const first = String((e && (e.stdout || "")) || "").split("\n")[0].trim();
    // a NOTPLAIN comes back as a non-zero exit, so it arrives here too: that IS an answer.
    if (first.startsWith("NOTPLAIN")) answered = true;
    why = (e && e.pfWhy) || (first && first !== "" ? first.replace(/^(NOTPLAIN|ERROR)\s*/, "") : "")
      || (e && e.code === "ETIMEDOUT" ? `the check did not answer within ${PF_PLAIN_MS} ms` : "")
      || (e && (e.code || e.name)) || "the check could not be run";
  }
  PF_PLAIN.ms += Date.now() - t0;
  PF_PLAIN.asked++;
  if (ok) PF_PLAIN.plain++;
  else {
    if (answered) PF_PLAIN.notplain++; else PF_PLAIN.error++;
    PF_PLAIN.why.set(why, (PF_PLAIN.why.get(why) || 0) + 1);
  }
  PF_PLAIN_CACHE.set(key, ok);
  return ok;
}
const PF_HEAD_K = new Map();     // repo path -> Map of "valueFp::lineFp" -> how many times it stands at HEAD, or null
const PF_KSTAND = { offered: 0, honoured: 0, overcount: 0, nolfp: 0, receipted: 0, notplain: 0, spent: new Map() };
function pfHeadKFps(f) {
  if (PF_HEAD_K.has(f)) return PF_HEAD_K.get(f);
  let out = null;
  try {
    if (!PF_K_ON) throw new Error("rule K is off");
    if (!Array.isArray(allowTerms)) throw new Error("no allow list loaded");
    if (!PF_KNOWN_OK.ok) throw new Error("the record register rule K joins on did not load");
    const text = pfHeadText(f);
    if (text === null) throw new Error("no HEAD blob");
    // ROUND 5: this scan reads HEAD's own bytes line for line, exactly as the live rule-K scan reads
    // a page's, so every line number, every line fingerprint and classifyLines' own walk are the
    // document's own and nothing is altered. WHETHER A READER COULD SEE a credit is no longer asked
    // here at all: it is asked of the parser, once, at the moment an item would be cleared.
    const map = new Map();
    if (PF_CREDIT_PRE.test(text.toLowerCase())) {
      const lines = text.split("\n");
      const labels = classifyLines(text);                            // the module's own one walk, this text's
      for (let li = 0; li < lines.length; li++) {
        if (map.size >= PF_MAX_PER_FILE) break;
        const lab = labels[li];
        if (!lab || lab.category !== "credit") continue;              // only a writer/production credit line
        if (PF_FIRSTL_SPAN.test(lines[li])) continue;                 // a First L. span already stands here
        const p = csPlain(lines[li]);
        if (PF_STAFF_RE.test(p)) continue;                            // a role/office label: in-fiction furniture
        if (CS_WITHHELD.test(p)) continue;                            // the page withheld it here
        const lfp = infoFp(p);                                        // the item's own line fingerprint, same way
        for (const run of pfNameRunsAfterLabel(p)) {
          if (map.size >= PF_MAX_PER_FILE) break;
          if (allowTerms.includes(run.toLowerCase())) continue;
          const key = `${infoFp(run)}::${lfp}`;
          // the credit's OWN TEXT and ITS OWN LINE are kept beside the count: the parser is asked
          // about the credit ON THAT LINE, not about a fingerprint and not about the name loose on
          // the page (reader KSTAND1V's F1o). Neither is ever printed, here or anywhere.
          const at = map.get(key);
          if (at) at.n++; else map.set(key, { n: 1, run, line: p });   // F1b: how many times it stands there
        }
      }
    }
    out = map;
  } catch (e) {
    out = null;                  // FAIL CLOSED: the item stays hard
  }
  PF_HEAD_K.set(f, out);
  return out;
}
// rule K's own arm, decided ONCE per item (the land-time run asks twice)
function pfStandsAtHeadK(w) {
  if (w.kstHead !== undefined) return w.kstHead;
  w.kstHead = false;
  if (typeof w.lfp !== "string" || !/^[0-9a-f]{8}$/.test(w.lfp)) { PF_KSTAND.nolfp++; return false; }
  // F1a/F1b: a line a FILED RECEIPT names is the receipt's to clear, under the receipt's own count,
  // and this rule adds nothing to it -- so an occurrence past that count stays hard.
  if (PF_FILED.has(`${w.f}::K::${w.fp}::${w.lfp}`)) { PF_KSTAND.receipted++; return false; }
  const m = pfHeadKFps(w.f);
  if (!m) return false;
  const key = `${w.fp}::${w.lfp}`;
  const at = m.get(key);
  if (!at) return false;
  PF_KSTAND.offered++;
  const sk = `${w.f}::${key}`;
  const spent = PF_KSTAND.spent.get(sk) || 0;
  if (spent >= at.n) { PF_KSTAND.overcount++; return false; }        // more copies than HEAD carries
  // THE LAST QUESTION, and the only one a parser can answer: could a reader of the page at HEAD
  // actually SEE this credit? Asked once per page and value, and only here -- where this check is
  // about to clear an item as standing.
  if (!pfPlainAtHead(w.f, at.run, at.line, w.fp, w.lfp)) { PF_KSTAND.notplain++; return false; }
  PF_KSTAND.spent.set(sk, spent + 1);
  PF_KSTAND.honoured++;
  w.kstHead = true;
  return true;
}
// true when this exact value already stands published under its own rule in this very file at HEAD
function pfStandsAtHead(w) {
  if (w.r === "J") { const s = pfHeadJFps(w.f); return !!s && s.has(w.fp); }
  if (w.r === "K") return pfStandsAtHeadK(w);
  return false;                                                      // H is NOT narrowed (PUBRED1 read 39 of 39)
}

// ---- c463 CONTACT-SHAPE RULES G AND A ARE A HARD FAILURE (lane CONTACTTRI, 2026-10-22; board card
// gate-contact-shape-pass). Hook c351 added the contact-shape pass WARN-ONLY and left promotion to "a later ruling on
// this census". The census at museum HEAD b72bf3b3d45 (2026-10-22) was 241 warnings on 201 files: A=10 G=1 D=218
// C=12. Every G and A warning was read in its own lines (the workshop's desk/contact-triage-1022/TRIAGE.tsv): 7 were real
// contact details -- four pages' labelled IRC nick under one poster's sign-off, a second poster's IRC nick under a
// signature whose name is already withheld, an MSN name in a contact block whose three siblings are withheld, and an
// in-fiction house-number address -- and wave-CONTACT-CUTS-1022 withholds all seven. The other 4 are below.
// So from this hook on, rule G (a labelled field standing unwithheld in a block that withholds another contact field)
// and rule A (a labelled contact field with a reachable value) FAIL the gate; rule D (an address run or phone span,
// whose census is mostly venues the museum serves on purpose) and rule C (a bare handle with no label, which cannot be
// precise) stay warn-only. The pass itself, its allowlist, its warning lines and its summary are untouched; this block
// only decides which of its warnings are failures. The failure line is term-free, exactly as the warning line is.
const C463_HARD = new Set(["G", "A"]);
// THE FALSE POSITIVES, PAGE-SCOPED. Key: {page}::{label as the warning prints it}::{fp of the value} -- no line number,
// so an unrelated edit to the page keeps the entry, and a DIFFERENT value under the same label on the same page still
// fails. Each was read in its own lines; none is a contact detail:
const C463_EXCLUDE = new Map([
  // a commentator's initials used as a speaker tag in a show transcript; the "value" is the first word of his line
  ["promotions/efw-3/archive/efw-extreme-monday-night-1998-12-23.html::im::a9c14f46", "speaker tag (commentator's initials)"],
  // a character named for the label, as a speaker tag in a promo; the "value" is a word and an ellipsis
  ["promotions/euwc/archive/summer-sizzler-1997-07-27.html::yahoo::d86a8a61", "speaker tag (a character's name)"],
  // a messenger character's speaker tag in a show script ("Messenger: ..."); the "value" is the first word of his line (desk D866, hook c609)
  ["promotions/fcc-firehouse-2003/archive/prelude-2003-11-14.html::messenger::50fa5790", "speaker tag (a messenger character in a show script)"],
  // a mock title in a list of joke titles ("... Ambassador to IRC : <handle>"); the value is a title holder's handle
  ["promotions/rspwwcw/archive/rawnitro-and-thunder-san-francisco-1998-09-01.html::irc::702cbb73", "a joke title, not a field"],
  // the fed's own messenger account in its own recruiting ad, the same string as the fed's served site path two lines
  // up; the wing's two sibling ads already serve it beside a withheld personal handle, which is the house reading
  ["promotions/scwf-nov-2001/archive/scwf-nov-2001-in-the-hunt-2002-08-25.html::im::244b601b", "the fed's own account"],
]);
function c463Hard(w) {
  if (!C463_HARD.has(w.r)) return false;                           // D and C stay warn-only
  return !C463_EXCLUDE.has(`${w.f}::${w.lb}::${w.fp}`);            // a receipted page-scoped false positive
}
// ---- end c463 (contact-shape rules G and A fail the gate)

// ---- c479 A PUBLIC VENUE'S OWN ADDRESS UNDER ITS VENUE LINE (lane CONTACTVENUE, 2026-10-23; desk D748, the Janitor:
// "narrow the rule"). Hook c463 made rule A a hard failure for every labelled contact field with a reachable value.
// Cycle 653 went red on a show card's "Address:" line printed directly under its "Location:" line: a Wikidata-named
// arena's public street address, not a person's contact detail. This block lets exactly that shape stand. A rule-A
// warning passes only when ALL of these hold, and every other labelled address (and every rule-G warning) still fails:
//  (1) its label is "address", and the line DIRECTLY above it is a venue label ("Location:", "Venue:" or "Arena:")
//      naming a venue;
//  (2) that venue is a public building by the museum's own record: a data/venues.json row of kind "real" WITH a
//      wikidata id, matched by its name or an aka (case, spacing and trailing punctuation aside);
//  (3) the address matches that venue and carries no residence mark: the value is a numbered street with a street
//      suffix, then only that venue's own place (data/places.json): its city, its region (name or postal code), a ZIP
//      and the country -- so a person's name, a unit, suite, apartment, room or lot, a PO box, a '#', a phone number or
//      an e-mail on the line each keep the failure;
//  (4) the line carries no other labelled contact field, and the value re-read from the page has the warning's own
//      fp, so the exemption judges exactly the warned value.
// A file or registry read error fails closed (the failure stands). The warning line itself still prints.
const C479_ABOVE = /^\s*(?:location|venue|arena)\s*:\s*(.+?)\s*$/i;
const C479_BB = /\[\/?[a-z]+(?:=[^\]]{0,40})?\]/gi;   // a BBCode tag ([glow=red,2,300], [/glow]) is markup, not text
const C479_RESIDENCE = /[#@]|(?<![a-z])(?:apt|apartment|unit|suite|ste|room|rm|flat|lot|floor|box|c\/o|attn|care of)(?![a-z])/i;
const C479_US = new Map(("alabama:al alaska:ak arizona:az arkansas:ar california:ca colorado:co connecticut:ct delaware:de "
  + "florida:fl georgia:ga hawaii:hi idaho:id illinois:il indiana:in iowa:ia kansas:ks kentucky:ky louisiana:la maine:me "
  + "maryland:md massachusetts:ma michigan:mi minnesota:mn mississippi:ms missouri:mo montana:mt nebraska:ne nevada:nv "
  + "new_hampshire:nh new_jersey:nj new_mexico:nm new_york:ny north_carolina:nc north_dakota:nd ohio:oh oklahoma:ok "
  + "oregon:or pennsylvania:pa rhode_island:ri south_carolina:sc south_dakota:sd tennessee:tn texas:tx utah:ut "
  + "vermont:vt virginia:va washington:wa west_virginia:wv wisconsin:wi wyoming:wy district_of_columbia:dc")
  .split(" ").map((p) => p.split(":")).map(([n, c]) => [n.replace(/_/g, " "), c]));
const C479_N = { n: 0 };
let C479_REG = null;   // null: not read yet; false: unreadable (fails closed)
const c479Norm = (s) => String(s || "").toLowerCase().replace(/&amp;/g, "&").replace(/\s+/g, " ").replace(/[\s.,;:]+$/, "").trim();
// The registry index, pure: only kind "real" rows WITH a wikidata id are public buildings here.
function c479Build(venues, places) {
  const pl = new Map();
  for (const p of places || []) if (p && p.id) pl.set(p.id, p);
  const vn = new Map();
  for (const v of venues || []) {
    if (!v || v.kind !== "real" || !v.wikidata || !v.place) continue;
    for (const n of [v.name, ...((v.aka || []).map((a) => a && a.name))]) {
      const k = c479Norm(n);
      if (!k) continue;
      if (!vn.has(k)) vn.set(k, []);
      vn.get(k).push(v);
    }
  }
  return { venues: vn, places: pl };
}
function c479Registry() {
  if (C479_REG !== null) return C479_REG;
  try {
    const v = JSON.parse(readFileSync(join(SCRIPT_ROOT, "data", "venues.json"), "utf8"));
    const p = JSON.parse(readFileSync(join(SCRIPT_ROOT, "data", "places.json"), "utf8"));
    C479_REG = c479Build(Array.isArray(v) ? v : v.venues, Array.isArray(p) ? p : p.places);
  } catch { C479_REG = false; }
  return C479_REG;
}
// Does the rest of an address (after its street) name only this place: its city, region, ZIP and country?
function c479PlaceOnly(rest, place) {
  const city = c479Norm(place.name);
  if (!city) return false;
  let r = " " + rest.toLowerCase().replace(/[.,]/g, " ").replace(/\s+/g, " ").trim() + " ";
  if (!r.includes(" " + city + " ")) return false;
  r = r.replace(" " + city + " ", " ");
  const ok = new Set();
  const region = c479Norm(place.region);
  if (region) { for (const t of region.split(" ")) ok.add(t); if (C479_US.has(region)) ok.add(C479_US.get(region)); }
  const cc = c479Norm(place.country);
  if (cc) ok.add(cc);
  if (cc === "us") for (const t of ["usa", "u", "s", "a", "united", "states", "america"]) ok.add(t);
  for (const t of r.trim().split(" ").filter(Boolean)) {
    if (ok.has(t)) continue;
    if (/^[0-9]{4,5}(?:-[0-9]{4})?$/.test(t)) continue;   // a ZIP / postal code
    return false;
  }
  return true;
}
// The judgement on the warned line and the line above it; pure, so the hook's fixtures drive it with no museum read.
function c479Judge(aboveRaw, lineRaw, w, reg) {
  if (!reg || !w || w.r !== "A" || w.lb !== "address") return false;
  const m = C479_ABOVE.exec(csPlain(String(aboveRaw)).replace(C479_BB, " "));
  if (!m) return false;
  const rows = reg.venues.get(c479Norm(m[1]));
  if (!rows || !rows.length) return false;
  const line = String(lineRaw);
  const ms = [];
  CS_FIELD.lastIndex = 0;
  for (let x; (x = CS_FIELD.exec(line)) !== null; ) ms.push(x);
  CS_FIELD.lastIndex = 0;
  if (ms.length !== 1 || ms[0][1].toLowerCase() !== "address") return false;
  const v = csValue(line.slice(ms[0].index + ms[0][0].length));
  if (infoFp(v) !== w.fp) return false;
  const plainLine = csPlain(line).replace(C479_BB, " ");
  if (EMAILISH.test(plainLine) || CS_PHONE.test(plainLine) || CS_POBOX.test(plainLine)) return false;
  const val = csPlain(v).replace(C479_BB, " ").replace(/\s+/g, " ").trim();
  if (C479_RESIDENCE.test(val)) return false;
  const parts = val.split(/\s*,\s*/).filter(Boolean);
  if (parts.length < 2) return false;
  const sm = CS_STREET.exec(parts[0]);
  if (!sm || sm.index !== 0 || !/^[0-9]/.test(parts[0]) || parts[0].slice(sm[0].length).replace(/[\s.]/g, "") !== "") return false;
  const rest = parts.slice(1).join(", ");
  for (const row of rows) {
    const place = reg.places.get(row.place);
    if (place && c479PlaceOnly(rest, place)) return true;
  }
  return false;
}
function c479VenueAddress(w) {
  if (!w || w.r !== "A" || w.lb !== "address" || !(w.l >= 2)) return false;
  const reg = c479Registry();
  if (!reg) return false;
  let lines;
  try { lines = readFileSync(pfSrcOf(w.f), "utf8").split("\n"); } catch { return false; }   // the worker's own read of w.f
  return c479Judge(lines[w.l - 2] || "", lines[w.l - 1] || "", w, reg);
}
// ---- end c479 (a public venue's own address under its venue line)

// The two row-shape predicates the matchers and the main thread's own counts share, so neither can drift.
const isJoinedRow = (d) => d.takedown && joinRuns(d.term).length >= 2;
const isWrapRow = (d) => { const ws = flexWords(d.term); return ws.length >= 2 && ws.length <= 6 && flexRuns(d.term).length > 0; };

// ---------- THE MATCHERS, built once per scanning thread ------------------------------------------------------
// Every line in buildMatchers() was a top-level const or a pass block's own setup; only WHERE it is built moved
// (each worker builds its own; a serial run builds them here). The rules, regexes and indexes are untouched.
let denyTerms = [], denyRes = [], joinedRes = [], denyResAll = [], allowRes = [], automaton = null;
let scopedRows = [], gateCache = new Map(), byPrefix = new Map(), pfxLengths = [], seenAt = new Int32Array(0);
let wrapRows = [], byFirst = new Map();
const GATE_CHUNK = 256;
const GATE_CACHE_MAX = 512;
function buildMatchers() {
  // ---- JUDGERATE1 C1: the term indexes. The five scans below asked allowScoped (and
  // joinedRes) for the rows whose term is this row's term, once per deny row. The answer
  // is the same, read from a Map built by ONE pass over the same list in the same order,
  // so each lookup returns the array the .filter() returned. PRIVACY_MATCH_INDEX=0
  // restores the scans byte for byte.
  const __C1_ON = process.env.PRIVACY_MATCH_INDEX !== "0";
  const __c1_index = (xs) => { const m = new Map();
    for (const x of xs) { const k = x.term.toLowerCase(); let l = m.get(k);
      if (!l) { l = []; m.set(k, l); } l.push(x); }
    return m; };
  const __c1_allowByTerm = __C1_ON ? __c1_index(allowScoped) : null;
  const __c1_allowOf = (t) => __C1_ON
    ? (__c1_allowByTerm.get(t.toLowerCase()) || [])
    : allowScoped.filter((a) => a.term.toLowerCase() === t.toLowerCase());
  denyTerms = denyGlobal.map((d) => d.term); // global list feeds the bulk scan
  denyRes = denyGlobal.map((d) => ({ source: d.source, re: wordRe(d.term), row: d.row, cls: d.cls, term: d.term, takedown: d.takedown }));
  joinedRes = denyGlobal.filter((d) => d.takedown && joinRuns(d.term).length >= 2)
    .map((d) => ({ source: d.source, re: joinedRe(d.term), row: d.row, cls: d.cls, term: d.term, takedown: true, joined: true, allowKey: String(wordRe(d.term)), key: joinKey(d.term) }));
  denyResAll = denyRes.concat(joinedRes);
  // lane ALLOWREC1: recs. lane ALLOWREC5 (RECVERIFY4 H2): jres, this term's joined takedown matchers (hook
  // c50), built once here so allowedHit can hand recCovers the SAME matcher pair the scoped pass hands it.
  const __c1_joinedByTerm = __C1_ON ? __c1_index(joinedRes) : null;
  const __c1_joinedOf = (t) => __C1_ON
    ? (__c1_joinedByTerm.get(t.toLowerCase()) || [])
    : joinedRes.filter((j) => j.term.toLowerCase() === t.toLowerCase());
  allowRes = allowScoped.map((a) => ({ re: wordRe(a.term), prefixes: scopeParts(a.scope), term: a.term.toLowerCase(), cards: azCardsOf(a.scope), recs: recsOf(a.scope),
    jres: __c1_joinedOf(a.term).map((j) => j.re) }));
  if (denyTerms.length) {
    // hook c50: the automaton also carries each takedown joined form's prefilter key (index >= denyTerms.length)
    const lowerTerms = denyTerms.map((t) => t.toLowerCase()).concat(joinedRes.map((j) => j.key));
    automaton = new AhoCorasick(lowerTerms);
  }
  scopedRows = denyScoped.map(({ term, scope, source, row, cls, takedown }) => ({
    term, source, row, cls, takedown,
    prefixes: scopeParts(scope),
    allowPfx: __c1_allowOf(term).flatMap((a) => scopeParts(a.scope)),
    allowCards: new Set(__c1_allowOf(term).flatMap((a) => [...azCardsOf(a.scope)])), // hook c280
    allowRecs: __c1_allowOf(term).flatMap((a) => recsOf(a.scope)),   // lane ALLOWREC1
    re: wordRe(term),
    // hook c50: a scoped takedown row of two or more runs is matched in its joined forms too (none exist today)
    jre: takedown && joinRuns(term).length >= 2 ? joinedRe(term) : null,
    // the gate's alternative for this row: the term itself (and its joined forms) WITHOUT the boundary lookarounds, so a
    // match of re/jre always implies a match of lit (a superset, never a narrowing)
    lit: (() => {
      const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const alts = [esc(term)];
      if (takedown && joinRuns(term).length >= 2) alts.push(joinRuns(term).map(esc).join(JOIN_SEP));
      return alts.map((a) => "(?:" + a + ")").join("|");
    })(),
  }));
  byPrefix = new Map(); // scope prefix -> row indices
  for (let r = 0; r < scopedRows.length; r++) {
    for (const pfx of scopedRows[r].prefixes) {
      let list = byPrefix.get(pfx);
      if (!list) { list = []; byPrefix.set(pfx, list); }
      list.push(r);
    }
  }
  pfxLengths = [...new Set([...byPrefix.keys()].map((p) => p.length))].sort((a, b) => a - b);
  seenAt = new Int32Array(scopedRows.length); // dedupe a row reached through two of its own prefixes
  wrapRows = [];
  for (const d of denyGlobal.concat(denyScoped)) {
    const ws = flexWords(d.term);
    // a wrapped NAME, never a sentence: six ledger rows carry 46-924 words in column 1, and such a row's flexible walk
    // costs words x positions on every page that shares its vocabulary. Those rows keep being matched as written, and
    // in their joined form, exactly as before.
    if (ws.length < 2 || ws.length > 6) continue;
    const runs = flexRuns(d.term);
    if (!runs.length) continue;
    wrapRows.push({
      ...d,
      prefixes: d.scope ? scopeParts(d.scope) : null,
      allowPfx: flexAllow(d.term),
      allowCards: new Set(__c1_allowOf(d.term).flatMap((a) => [...azCardsOf(a.scope)])), // hook c280
      allowRecs: __c1_allowOf(d.term).flatMap((a) => recsOf(a.scope)),   // lane ALLOWREC1
      runs,
      off: flexOff(d.term),
      re: flexSticky(d.term),
    });
  }
  byFirst = new Map();   // first run -> rows, so a file meets only the rows whose own first run it carries
  for (let i = 0; i < wrapRows.length; i++) {
    let l = byFirst.get(wrapRows[i].runs[0]); if (!l) { l = []; byFirst.set(wrapRows[i].runs[0], l); } l.push(i);
  }
}

// ---------- ONE FILE, ALL FOUR PASSES, ONE READ ---------------------------------------------------------------
// The four blocks below are the four passes' own loop bodies. Only their console lines moved: each is buffered in
// `res` and printed by the main thread, in the original order, under the original caps.
function scanFile(fi, f) {
  const res = { i: fi, g: [], gi: [], s: [], si: [], w: null, d: [], c: null, cs: null, de: null, p: null };   // c/cs: hook c351; de: hook c386; p: lane PUBFIX1
  // hook c386: which (pass, row, line) the RAW text already carries. The decoded pass below reports a hit only
  // where the raw text had none of that row on that line -- the four passes above own those.
  const rawSeen = new Set();
  // BOUNDED (lane PRIVSPEED): both caches below are only ever asked about the file being scanned -- every
  // isOocLine / azCardAt / azCovers call passes this file's own path -- so one file's entries is all they ever
  // serve. Keeping every file's entries was what made six scanning threads peak at 6.6 GB. Nothing cached here
  // feeds a decision about another file, so clearing them per file cannot change a single line of the report.
  oocLineCache.clear();
  pfLabelCache.clear();   // lane PUBFIX1, the same bound for the same reason
  azSpanCache.clear();
  recFileCache.clear();   // lane ALLOWREC5 (RECVERIFY4's lead): the same bound, for the same reason
  let text; try { text = maskMsgIdTokens(readFileSync(pfSrcOf(f), "utf8")); } catch { return res; }   // as every pass did, a file it cannot read is skipped
  const lowerText = text.toLowerCase();
  let splitLines = null;
  const getLines = () => (splitLines === null ? (splitLines = text.split("\n")) : splitLines);

  // ---------- 1. ledger scan (the global rows) ----------
  if (denyTerms.length) {
    const hits = [];
    const lines = getLines();
      automaton.scanLines(lowerText, (lineIdx, candidateSet) => {
        const line = lines[lineIdx];
        if (line === undefined) return; // defensive; text.split("\n") always has >= line count seen
        for (const i of candidateSet) {
          if (i < denyTerms.length ? wordRe(denyTerms[i]).test(line) : joinedRes[i - denyTerms.length].re.test(line)) {
            rawSeen.add("g:" + i + ":" + (lineIdx + 1));   // hook c386
            hits.push(`${f}:${lineIdx + 1}:${line}`);
            return; // one hit per matching line, same as grep's own per-line report
          }
        }
      });
    const kept = hits.filter((h) => !allowedHit(h));
    for (const h of kept) {
      const path = h.split(":")[0];
      const afterPath = h.slice(path.length + 1);
      const lineNoMatch = afterPath.match(/^(\d+):/);
      const lineNo = lineNoMatch ? parseInt(lineNoMatch[1], 10) : null;
      const text = afterPath.replace(/^\d+:/, "");
      const matched = denyResAll.filter((d) => d.re.test(h));
      const tagStr = matched.length
        ? matched.map((d) => `[${d.source}] ${rowTag(d)}`).join("; ")
        : "(no matching ledger row resolved)";
      const context = `${path}:${lineNo ?? "?"}:${redactContext(text.slice(0, 300))}`;

      let ooc = null; // null = context rule doesn't apply to this page at all
      if (lineNo !== null && isFictionPage(path)) {
        let fullText; try { fullText = readFileSync(pfSrcOf(path), "utf8"); } catch { fullText = null; }
        if (fullText !== null) ooc = isOocLine(path, fullText, lineNo);
      }

      // D177 (b): a takedown row gets no in-character carve-out; hook c346: nor does a contact-class row
      const noCarve = matched.filter((d) => d.takedown || isContactClass(d.cls));
      if (ooc === false && !noCarve.length) {
        { const onLine = denyResAll.filter((d) => d.re.test(text)); // hook c225: the full list (rows matching the line itself)
          for (const d of (onLine.length ? onLine : matched)) res.gi.push(["global", path, lineNo ?? "?", d.source, d.row, infoFp(d.term), d.cls || "", d.term.length]); }
        res.g.push({ t: "i", msg: `in-character use of a ledgered name {${tagStr}}: ${context}` });
      } else {
        const oocNote = ooc === true ? " [out-of-character structure]" : (ooc === false ? carveNote(noCarve) : "");
        res.g.push({ t: "f", msg: `ledger term in tree {${tagStr}}${oocNote}: ${context}` });
      }
    }
  }

  // ---------- scoped rows, one pass (hook c69) ----------
  if (scopedRows.length) scoped: {
      const stamp = fi + 1;
      const cand = [];
      for (const L of pfxLengths) {
        if (L > f.length) break;
        const list = byPrefix.get(f.slice(0, L));
        if (!list) continue;
        for (const r of list) {
          if (seenAt[r] === stamp) continue;
          seenAt[r] = stamp;
          if (scopedRows[r].allowPfx.some((pfx) => f.startsWith(pfx))) continue;
          cand.push(r);
        }
      }
      // hook c97 (D401 (b)): a sitemap <loc> line is judged under its page's scope too. A PAGE-scoped deny row (a scope part equal
      // to the page's own repo path, found in byPrefix by one lookup) is tested on the line that lists that page, unless a
      // same-term allow covers the page or sitemap.xml. A row whose own scope already covers sitemap.xml is judged on the whole
      // file below, as before. One FAIL per row per file; the page path is never printed (a slug can spell a term).
      if (isSitemap(f)) {
        let stext; try { stext = readFileSync(pfSrcOf(f), "utf8"); } catch { stext = null; }
        const done = new Set();
        const slines = stext === null ? [] : stext.split("\n");
        for (let li = 0; li < slines.length; li++) {
          const page = sitemapPage(f, slines[li]);
          const list = page === null ? null : byPrefix.get(page);
          if (!list) continue;
          for (const r of list) {
            if (done.has(r)) continue;
            const sr = scopedRows[r];
            if (sr.prefixes.some((pfx) => f.startsWith(pfx))) continue;
            if (sr.allowPfx.some((pfx) => f.startsWith(pfx) || page.startsWith(pfx))) continue;
            if (!sr.re.test(slines[li]) && !(sr.jre && sr.jre.test(slines[li]))) continue;
            res.s.push([r, true, `scoped ledger term ${rowTag({ term: sr.term, row: sr.row, cls: sr.cls })} [${sr.source}] in ${f}:${li + 1} (sitemap entry, judged under its page's scope; hook c97)`]);
            done.add(r);
          }
        }
      }
      if (!cand.length) break scoped;
      cand.sort((a, b) => a - b);
      const key = cand.join(",");
      let gate = gateCache.get(key);
      if (!gate) {
        gate = []; // chunks of GATE_CHUNK rows, so no single alternation grows past what the regex engine compiles well
        for (let i = 0; i < cand.length; i += GATE_CHUNK) gate.push(new RegExp(cand.slice(i, i + GATE_CHUNK).map((r) => scopedRows[r].lit).join("|"), "iu"));
        if (gateCache.size >= GATE_CACHE_MAX) gateCache.clear();   // bounded: a cache of compiled alternations, nothing more
        gateCache.set(key, gate);
      }
      if (!gate.some((g) => g.test(text))) break scoped; // no candidate row's term occurs at all, boundaries aside (superset gate)
      let lines = null;
      const fiction = isFictionPage(f);
      for (const r of cand) {
        const { term, source, row, cls, takedown, re, jre, allowCards, allowRecs } = scopedRows[r];
        if (!re.test(text) && !(jre && jre.test(text))) continue; // exact prefilter (see above)
        if (!lines) lines = getLines();
        // PRIVACY-SAFE (wave-C90-L188): file path is unchanged; the term
        // itself is never printed — cited by ledger-row tag instead.
        //
        // CONTEXT-FIRST SPLIT (PRIVACY-CONTEXT-01, 2026-09-13): same rule as
        // the global scan above — a scoped deny term is only judged per LINE
        // now (it used to be a single whole-file boolean test), so a fiction-
        // class hit outside an OOC structure can be reported as INFO instead
        // of failing, while every other page (and every OOC-structure hit)
        // still fails on the first matching line, same as the old whole-file
        // test's own effect.
        //
        // `failReported` gates only the FAIL side, preserving the old
        // one-failure-per-file behavior for actual failures (no per-line
        // spam of the same scoped term across a long page) — it must NOT
        // stop the scan outright, or a later in-character line in the same
        // file would silently never get its own INFO report (a real bug
        // this lane's own synthetic fixture test caught before this comment
        // was written: a "Written by:" failure on line 4 was swallowing
        // three later in-fiction INFO-worthy lines below it).
        let failReported = false;
        for (let li = 0; li < lines.length; li++) {
          if (!re.test(lines[li]) && !(jre && jre.test(lines[li]))) continue;
          const lineNo = li + 1;
          rawSeen.add("s:" + r + ":" + lineNo);   // hook c386
          if (azCovers(allowCards, f, lineNo)) continue; // hook c280: a same-term allow's A-Z card anchor owns this line
          if (recCovers(allowRecs, f, lineNo, lines[li], [re, jre])) continue; // lane ALLOWREC1 (ALLOWREC2: both matchers' spans must be contained)
          const ooc = fiction ? isOocLine(f, text, lineNo) : null;
          if (ooc === false && !takedown && !isContactClass(cls)) { // D177 (b) + hook c346 (a contact-class row): no carve-out
            res.si.push(["scoped", f, lineNo, source, row, infoFp(term), cls || "", term.length]); // hook c225: the full list
            res.s.push([r, false, `in-character use of a ledgered name (scoped) ${rowTag({ term, row, cls })} [${source}] in ${f}:${lineNo}`]);
            continue; // keep scanning: a later line in the same file may land inside a structure
          }
          if (failReported) continue; // already failed this file/term once; keep scanning for more INFO lines only
          const oocNote = ooc === true ? " [out-of-character structure]" : (ooc === false ? carveNote([{ takedown }]) : "");
          res.s.push([r, true, `scoped ledger term ${rowTag({ term, row, cls })} [${source}]${oocNote} in ${f}:${lineNo}`]);
          failReported = true;
        }
      }
  }

  // ---------- wrapped terms (hook c274) ----------
  if (wrapRows.length) {
    res.w = { ev: [], hits: 0, hitHere: false };
        const ls = [0];   // line starts, once per file
        for (let z = 0; z < text.length; z++) if (text.charCodeAt(z) === 10) ls.push(z + 1);
        let fiction = null, hitHere = false;
        const failedRow = new Set(), seenHit = new Set();
        for (let w = 0; w < ls.length; w += Math.max(1, WIN_LINES - WIN_OVER)) {
          const base = ls[w];
          const endLine = w + WIN_LINES;
          const chunk = text.slice(base, endLine < ls.length ? ls[endLine] : text.length);
          let lower = chunk.toLowerCase();
          // hook c296: `lower` gives the run offsets, `chunk` takes the exec. "İ" (U+0130) lowercases to two code units, so
          // where the lengths differ each lowered offset is read back through `back` to the chunk code point that made it
          // (else an earlier "İ" shifted every later offset and a wrapped hit was missed: the pass failed open). Where they
          // agree, `back` stays null and nothing changes.
          let back = null;
          if (lower.length !== chunk.length) {
            const bk = [], pcs = [];
            for (let z = 0; z < chunk.length; ) {
              const cp = chunk.codePointAt(z), lc = String.fromCodePoint(cp).toLowerCase();
              for (let y = 0; y < lc.length; y++) bk.push(z);
              pcs.push(lc); z += cp > 0xffff ? 2 : 1;
            }
            const pc = pcs.join("");
            if (pc.length !== lower.length) lower = pc;   // a context mapping that changes length: use the pieces the map was built from
            back = bk;
          }
          const at = new Map();   // letter/digit run -> ascending offsets inside this window
          RUN_RE.lastIndex = 0;
          for (let t2; (t2 = RUN_RE.exec(lower)) !== null; ) {
            let a = at.get(t2[0]); if (!a) { a = []; at.set(t2[0], a); } a.push(t2.index);
          }
          // hook c297: a \n/\r/\t escape fuses its letter with the next word ("\nquindlemoor" indexes as "nquindlemoor"), so
          // the candidate filter dropped a name wrapped across it (fail open). Each escape followed by a run ADDS that run at
          // its true offset (two chars on); no old run starts there, so nothing is duplicated or removed.
          if (lower.includes("\\")) {
            const ESC_RE = /\\[nrt]/g, AFTER_RE = /[\p{L}\p{N}]+/uy, grown = new Set();
            for (let e; (e = ESC_RE.exec(lower)) !== null; ) {
              AFTER_RE.lastIndex = e.index + 2;
              const t3 = AFTER_RE.exec(lower);
              if (t3 === null) continue;
              let a = at.get(t3[0]); if (!a) { a = []; at.set(t3[0], a); } a.push(t3.index); grown.add(a);
            }
            for (const a of grown) a.sort((x, y) => x - y);
          }
          if (!at.size) continue;
          const cand = new Set();
          for (const k of at.keys()) for (const i of (byFirst.get(k) || [])) {
            if (wrapRows[i].runs.every((x) => at.has(x))) cand.add(i);
          }
          if (!cand.size) continue;
          for (const i of [...cand].sort((a, b) => a - b)) {
            const r = wrapRows[i];
            if (r.prefixes && !r.prefixes.some((pfx) => f.startsWith(pfx))) continue;   // a scoped row reaches only its own prefixes
            if (r.allowPfx.some((pfx) => f.startsWith(pfx))) continue;                  // a same-term scoped allow covers the path
            for (const p0l of at.get(r.runs[0])) {
              const p0 = back === null ? p0l : back[p0l];   // hook c296: a lowered offset, read back as a chunk offset
              if (p0 < r.off) continue;
              r.re.lastIndex = p0 - r.off;
              const m = r.re.exec(chunk);
              if (m === null) continue;
              if ((m[0].toLowerCase() === r.term.toLowerCase() && !flexEscLead(chunk, m.index)) || !flexGapOk(m)) continue;   // as written (the passes above report it; hook c297: not right after an escape, which they cannot see), or a gapless/fused form
              const abs = base + m.index;
              const key = i + ":" + abs;
              if (seenHit.has(key)) continue;   // the window overlap can show the same hit twice
              seenHit.add(key);
              let lo = 0, hi = ls.length; while (lo < hi) { const mid = (lo + hi) >> 1; if (ls[mid] <= abs) lo = mid + 1; else hi = mid; }
              const lineNo = lo;
              if (r.allowCards.size) { // hook c280: covered only when one anchored card owns the hit's first AND last line
                const endAbs = abs + Math.max(0, m[0].length - 1);
                let lo2 = 0, hi2 = ls.length; while (lo2 < hi2) { const mid = (lo2 + hi2) >> 1; if (ls[mid] <= endAbs) lo2 = mid + 1; else hi2 = mid; }
                if (azCovers(r.allowCards, f, lineNo) && azCardAt(f, lo2) === azCardAt(f, lineNo)) continue;
              }
              if (r.allowRecs.length) {   // lane ALLOWREC1: a record scope, judged with the wrapped matcher
                // lane ALLOWREC2 F1: the hit's WHOLE SPAN, first line THROUGH LAST (hook c280 above computes the
                // same lo2 for its own pair). The old shape sliced the first line only, so a name wrapped across
                // a break was never found in the slice and the line's own link cleared it.
                const endAbs = abs + Math.max(0, m[0].length - 1);
                let lo4 = 0, hi4 = ls.length; while (lo4 < hi4) { const mid = (lo4 + hi4) >> 1; if (ls[mid] <= endAbs) lo4 = mid + 1; else hi4 = mid; }
                const lineTxt = text.slice(ls[lineNo - 1] ?? 0, lo4 < ls.length ? ls[lo4] : text.length);
                // lane ALLOWREC3 H4 (RECVERIFY2 N191/N192, proven on the staged slice in its DIAG.out): THE
                // MATCHER THAT JUDGES CONTAINMENT MUST BE THE MATCHER THAT FOUND THE HIT. This pass finds hits
                // with r.re = flexSticky, which (hook c297) also starts a term right after a \n/\r/\t escape;
                // flexRe does NOT (its WORD_BEFORE fails on the escape's letter). Handing recCovers [flexRe]
                // therefore left the escape-led hit OUT of the spans being checked, so "every span is
                // contained" was answered about some OTHER occurrence -- and any occurrence inside the
                // record's own link cleared a plain-text, out-of-character one two characters past a "\n".
                // A GLOBAL clone of r.re itself: same source, g instead of y (sticky would only ever test at
                // lastIndex), fresh per call so no lastIndex is carried, and r.re is left untouched.
                if (recCovers(r.allowRecs, f, lineNo, lineTxt, [new RegExp(r.re.source, "giu")])) continue;   // flexGapOk is deliberately NOT applied, so the matcher finds a SUPERSET of real hits and every one of them must be contained (fail-closed)
              }
              rawSeen.add("w:" + i + ":" + lineNo);   // hook c386
              if (fiction === null) fiction = isFictionPage(f);
              const ooc = fiction ? isOocLine(f, text, lineNo) : null;
              const failReported = failedRow.has(i);
              res.w.hits++; hitHere = true;
              if (ooc === false && !r.takedown && !isContactClass(r.cls)) {   // D177 (b) + hook c346 (a contact-class row)
                res.w.ev.push({ t: "i", msg: `in-character use of a WRAPPED ledgered name (hook c274) {[${r.source}] ${rowTag(r)}}: ${f}:${lineNo} — the term is split across a line break or inline markup; no context is quoted` });
                continue;   // keep scanning: a later line in the same file may land inside a structure
              }
              if (failReported) continue;   // one failure per row per file, as the scoped pass does; INFO lines keep coming
              res.w.ev.push({ t: "f", msg: `WRAPPED ledger term (hook c274) {[${r.source}] ${rowTag(r)}}${r.prefixes ? " [scoped row]" : ""}${ooc === false ? carveNote([r]) : ""}: ${f}:${lineNo} — the term is split across a line break or inline markup; no context is quoted (a quoted span would carry the term)` });
              failedRow.add(i);
            }
          }
        }
        res.w.hitHere = hitHere;
  }


  // ---------- 5. THE ENTITY-DECODED VIEW (hook c386): the global, scoped and wrapped passes again, decoded ----------
  // No context is ever quoted here (redactContext masks the as-written form only, so a decoded snippet would carry
  // the name). A hit is reported only where the raw text had no hit of that row on that line.
  if (DEC_ON && text.includes("&") && (denyTerms.length || scopedRows.length || wrapRows.length)) {
    const dv = decodedView(text);
    if (dv !== null) {
      res.de = { ev: [], hits: 0, hitHere: false };
      const dtext = dv.text, dlower = dtext.toLowerCase(), dlines = dtext.split("\n"), lineOf = dv.lineOf;
      const say = (kind, msg) => { res.de.ev.push({ t: kind, msg }); res.de.hits++; res.de.hitHere = true; };
      const fiction = isFictionPage(f);
      const oocAt = (lineNo) => (fiction ? isOocLine(f, text, lineNo) : null);
      const TAIL = " — the term stands on the page with an HTML entity inside it (an apostrophe written &#x27;, an accent, a dash) and the raw bytes carry no hit on that line; no context is quoted (a quoted span would carry the term)";

      // (a) the global rows, line by line over the decoded view
      if (denyTerms.length) {
        automaton.scanLines(dlower, (k, candidateSet) => {
          const line = dlines[k];
          if (line === undefined) return;
          const lineNo = lineOf[k];
          if (!lineNo) return;   // a sentinel line belongs to no page line
          for (const i of candidateSet) {
            if (!(i < denyTerms.length ? wordRe(denyTerms[i]).test(line) : joinedRes[i - denyTerms.length].re.test(line))) continue;
            if (rawSeen.has("g:" + i + ":" + lineNo)) continue;
            if (allowedHit(`${f}:${lineNo}:${line}`)) continue;   // the gate's own allow rule, read on the decoded line
            const d = i < denyTerms.length ? denyRes[i] : joinedRes[i - denyTerms.length];
            const tagStr = `[${d.source}] ${rowTag(d)}`;
            const ooc = oocAt(lineNo);
            if (ooc === false && !(d.takedown || isContactClass(d.cls))) {   // D177 (b) + hook c346
              res.gi.push(["global-decoded", f, lineNo, d.source, d.row, infoFp(d.term), d.cls || "", d.term.length]);
              say("i", `in-character use of an ENTITY-ENCODED ledgered name (hook c386) {${tagStr}}: ${f}:${lineNo}${TAIL}`);
            } else {
              const oocNote = ooc === true ? " [out-of-character structure]" : (ooc === false ? carveNote([d]) : "");
              say("f", `ENTITY-ENCODED ledger term (hook c386) {${tagStr}}${oocNote}: ${f}:${lineNo}${TAIL}`);
            }
            return;   // one hit per line, as the raw global pass reports
          }
        });
      }

      // (b) the scoped rows whose own prefixes reach this file (the same candidate rule as the scoped pass above)
      if (scopedRows.length) {
        const cand = [], seen = new Set();
        for (const L of pfxLengths) {
          if (L > f.length) break;
          const list = byPrefix.get(f.slice(0, L));
          if (!list) continue;
          for (const r of list) {
            if (seen.has(r)) continue;
            seen.add(r);
            if (scopedRows[r].allowPfx.some((pfx) => f.startsWith(pfx))) continue;   // a same-term scoped allow covers the path
            cand.push(r);
          }
        }
        cand.sort((a, b) => a - b);
        for (const r of cand) {
          const { term, source, row, cls, takedown, re, jre, allowCards, allowRecs } = scopedRows[r];
          if (!re.test(dtext) && !(jre && jre.test(dtext))) continue;
          let failReported = false;
          for (let k = 0; k < dlines.length; k++) {
            if (!re.test(dlines[k]) && !(jre && jre.test(dlines[k]))) continue;
            const lineNo = lineOf[k];
            if (!lineNo || rawSeen.has("s:" + r + ":" + lineNo)) continue;
            if (azCovers(allowCards, f, lineNo)) continue;   // hook c280
            if (recCovers(allowRecs, f, lineNo, dlines[k], [re, jre])) continue;   // lane ALLOWREC1 (the DECODED line; an href survives decoding)
            const ooc = oocAt(lineNo);
            if (ooc === false && !takedown && !isContactClass(cls)) {   // D177 (b) + hook c346
              res.si.push(["scoped-decoded", f, lineNo, source, row, infoFp(term), cls || "", term.length]);
              say("i", `in-character use of an ENTITY-ENCODED ledgered name (scoped, hook c386) {[${source}] ${rowTag({ term, row, cls })}}: ${f}:${lineNo}${TAIL}`);
              continue;
            }
            if (failReported) continue;   // one failure per row per file, as the scoped pass does
            const oocNote = ooc === false ? carveNote([{ takedown }]) : "";
            say("f", `ENTITY-ENCODED ledger term (scoped, hook c386) {[${source}] ${rowTag({ term, row, cls })}}${oocNote}: ${f}:${lineNo}${TAIL}`);
            failReported = true;
          }
        }
      }

      // (c) the wrapped rows over the decoded view (a name both wrapped AND escaped; the same anchored matching)
      if (wrapRows.length) {
        const ls = [0];
        for (let z = 0; z < dtext.length; z++) if (dtext.charCodeAt(z) === 10) ls.push(z + 1);
        const failedRow = new Set(), seenHit = new Set();
        for (let w = 0; w < ls.length; w += Math.max(1, WIN_LINES - WIN_OVER)) {
          const base = ls[w];
          const endLine = w + WIN_LINES;
          const chunk = dtext.slice(base, endLine < ls.length ? ls[endLine] : dtext.length);
          let lower = chunk.toLowerCase();
          let back = null;   // hook c296: a context mapping that changes length (read every lowered offset back)
          if (lower.length !== chunk.length) {
            const bk = [], pcs = [];
            for (let z = 0; z < chunk.length; ) {
              const cp = chunk.codePointAt(z), lc = String.fromCodePoint(cp).toLowerCase();
              for (let y = 0; y < lc.length; y++) bk.push(z);
              pcs.push(lc); z += cp > 0xffff ? 2 : 1;
            }
            const pc = pcs.join("");
            if (pc.length !== lower.length) lower = pc;
            back = bk;
          }
          const at = new Map();
          RUN_RE.lastIndex = 0;
          for (let t2; (t2 = RUN_RE.exec(lower)) !== null; ) {
            let a = at.get(t2[0]); if (!a) { a = []; at.set(t2[0], a); } a.push(t2.index);
          }
          if (!at.size) continue;
          const cand = new Set();
          for (const k of at.keys()) for (const i of (byFirst.get(k) || [])) {
            if (wrapRows[i].runs.every((x) => at.has(x))) cand.add(i);
          }
          if (!cand.size) continue;
          for (const i of [...cand].sort((a, b) => a - b)) {
            const r = wrapRows[i];
            if (r.prefixes && !r.prefixes.some((pfx) => f.startsWith(pfx))) continue;
            if (r.allowPfx.some((pfx) => f.startsWith(pfx))) continue;
            for (const p0l of at.get(r.runs[0])) {
              const p0 = back === null ? p0l : back[p0l];
              if (p0 < r.off) continue;
              r.re.lastIndex = p0 - r.off;
              const m = r.re.exec(chunk);
              if (m === null) continue;
              if ((m[0].toLowerCase() === r.term.toLowerCase() && !flexEscLead(chunk, m.index)) || !flexGapOk(m)) continue;
              const abs = base + m.index;
              const key = i + ":" + abs;
              if (seenHit.has(key)) continue;
              seenHit.add(key);
              let lo = 0, hi = ls.length; while (lo < hi) { const mid = (lo + hi) >> 1; if (ls[mid] <= abs) lo = mid + 1; else hi = mid; }
              const lineNo = lineOf[lo - 1] || 0;
              if (!lineNo || rawSeen.has("w:" + i + ":" + lineNo)) continue;
              if (r.allowCards.size) {   // hook c280: one anchored card must own the hit's first AND last line
                const endAbs = abs + Math.max(0, m[0].length - 1);
                let lo2 = 0, hi2 = ls.length; while (lo2 < hi2) { const mid = (lo2 + hi2) >> 1; if (ls[mid] <= endAbs) lo2 = mid + 1; else hi2 = mid; }
                const endNo = lineOf[lo2 - 1] || 0;
                if (azCovers(r.allowCards, f, lineNo) && endNo && azCardAt(f, endNo) === azCardAt(f, lineNo)) continue;
              }
              if (r.allowRecs.length) {   // lane ALLOWREC1, on the decoded view
                // lane ALLOWREC2 F1: the hit's WHOLE SPAN of the DECODED text, first line through last (the raw
                // twin above does the same); ls indexes dtext, so dtext is sliced directly.
                let lo3 = 0, hi3 = ls.length; while (lo3 < hi3) { const mid = (lo3 + hi3) >> 1; if (ls[mid] <= abs) lo3 = mid + 1; else hi3 = mid; }
                const endAbs3 = abs + Math.max(0, m[0].length - 1);
                let lo4 = 0, hi4 = ls.length; while (lo4 < hi4) { const mid = (lo4 + hi4) >> 1; if (ls[mid] <= endAbs3) lo4 = mid + 1; else hi4 = mid; }
                const lineTxt = dtext.slice(ls[lo3 - 1] ?? 0, lo4 < ls.length ? ls[lo4] : dtext.length);
                // lane ALLOWREC3 H4, the decoded twin of the same fault: judged with a GLOBAL clone of this
                // pass's OWN matcher (r.re, flexSticky), never with the looser flexRe -- see the raw pass above
                if (recCovers(r.allowRecs, f, lineNo, lineTxt, [new RegExp(r.re.source, "giu")])) continue;
              }
              const ooc = oocAt(lineNo);
              if (ooc === false && !r.takedown && !isContactClass(r.cls)) {
                say("i", `in-character use of a WRAPPED, ENTITY-ENCODED ledgered name (hook c386) {[${r.source}] ${rowTag(r)}}: ${f}:${lineNo}${TAIL}`);
                continue;
              }
              if (failedRow.has(i)) continue;
              say("f", `WRAPPED, ENTITY-ENCODED ledger term (hook c386) {[${r.source}] ${rowTag(r)}}${r.prefixes ? " [scoped row]" : ""}${ooc === false ? carveNote([r]) : ""}: ${f}:${lineNo}${TAIL}`);
              failedRow.add(i);
            }
          }
        }
      }
    }
  }

  // ---------- 2 + 3. served-doc scans ----------
  if (SERVED_RE.test(f)) {

    // 2: usenet header hygiene
    if (/Newsgroups:|Message-ID:/.test(text)) {
      for (const rawLine of text.split("\n")) {
        const line = rawLine.replace(/<[^>]+>/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&#x27;/g, "'").trim();
        if (!HEADER.test(line)) continue;
        if (/\[redacted|\[(?:name|detail) withheld\]/.test(line)) continue;   // already redacted (hook c208, D480: either wording)
        if (/^Message-ID:|^X-(?:Newsreader|Mailer):/i.test(line.split(" ")[0] + ":")) continue;
        const em = line.match(EMAILISH);
        const bt = line.startsWith("Path:") ? line.match(BANGTAIL) : null;
        const local = em ? em[1] : bt ? bt[1] : null;
        if (!local) continue;
        if (SYSTEM_ACCOUNT.test(local)) continue;
        if (allowTerms.includes(local.toLowerCase())) continue;
        res.d.push(`unredacted header detail in ${f}: "${line.slice(0, 120)}"`);
      }
    }

    // 3: disclosure consistency
    const markers = (text.match(MARKER) || []).length;
    if (markers > 0) {
      // Disclosure lives in the structured provenance <dl> (PROVENANCE-BACKFILL-01,
      // 2026-09-13 — museum/scripts/templates/provenance-block.tpl), the older
      // free-prose provenance <p>, or the <footer> citation block (oldest
      // template) — accept any of the three so pages not yet migrated by
      // fix-provenance-block.py keep passing during the rollout window.
      const provs = text.match(/<p class="muted small(?: provenance)?"[^>]*>[\s\S]*?<\/p>/g) || [];
      const dls = text.match(/<dl class="muted small(?: provenance)?"[^>]*>[\s\S]*?<\/dl>/g) || [];
      const foot = text.match(/<footer[\s\S]*?<\/footer>/);
      const provText = provs.join("\n") + dls.join("\n") + (foot ? foot[0] : "");
      const ms = [...provText.matchAll(/(?:carries\s+)?\b(?:(\d+)|(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve))\s+redactions?\b/gi)];
      const declared = ms.reduce((a, m) => a + (m[1] ? parseInt(m[1], 10) : (WORDNUM[m[2].toLowerCase()] ?? 0)), 0);
      if (!ms.length) {
        res.d.push(`${f}: ${markers} redaction marker(s) but provenance discloses none`);
      } else if (declared !== markers) {
        res.d.push(`${f}: ${markers} redaction marker(s) but provenance declares ${declared}`);
      }
    }
  }

  // ---------- 4. CONTACT SHAPE (hook c351): served docs only, WARN-ONLY ----------
  // The same text, the same read, the same served-doc set as passes 2 and 3; the cheap prefilter runs on the one
  // lowercased copy pass 1 already made. Nothing here fails, counts or redacts: it reports a shape, term-free.
  // ONE PLAIN VIEW FOR BOTH PASSES (lane PUBFIX1). The c351 pass's own declarations are hoisted here, with
  // the same values in the same order, so pass 5's rules read the same lines without a second csPlain walk.
  // A file the c351 pass skips has no labelled contact field at all (every CS label matches CS_PREFILTER),
  // so fieldLine standing empty for it is the true answer and not a gap.
  const csServed = SERVED_RE.test(f);
  const hdrDoc = csServed && /Newsgroups:|Message-ID:/.test(text);   // pass 2 owns THIS document's own header lines
  const csLines = csServed ? getLines() : [];
  const plain = new Array(csLines.length).fill(null);
  const plainOf = (li) => (li < 0 || li >= csLines.length ? "" : (plain[li] === null ? (plain[li] = csPlain(csLines[li])) : plain[li]));
  const fieldLine = new Set();
  if (CS_ON && csServed && CS_PREFILTER.test(lowerText)) {
    res.c = [];
    res.cs = null;
    const tally = {};
    const bump = (k) => { tally[k] = (tally[k] || 0) + 1; };
    const lines = csLines;
    const fields = [];   // {li, label, v, reason, withheld}
    const add = (rule, li, label, v) => {
      if (res.c.length >= CS_MAX_PER_FILE) return;
      res.c.push({ r: rule, f, l: li + 1, lb: label, n: v.length, fp: infoFp(v) });
    };

    // ---- (A) + (B) + (E): every labelled contact field, anywhere on a line -------------------------------------
    for (let li = 0; li < lines.length && fields.length < CS_MAX_FIELDS; li++) {
      const line = lines[li];
      if (line.indexOf(":") === -1) continue;
      // a Usenet header line is pass 2's own: never warned on twice, and never second-guessed here
      if (hdrDoc && HEADER.test(line.replace(/<[^>]+>/g, "").trim())) continue;
      // every labelled field on the line first, so a value STOPS AT THE NEXT LABEL: a framed block writes several
      // fields on one line ("[2a] ICQ#: [2b]AIM Name: [2c]MSN Name:") and a value read to the end of the line would
      // be the next field's label (17 of the first census's rule-A warnings were exactly that).
      const ms = [];
      CS_FIELD.lastIndex = 0;
      for (let m; (m = CS_FIELD.exec(line)) !== null; ) ms.push([m.index, m[0].length, m[1]]);
      for (let k = 0; k < ms.length && fields.length < CS_MAX_FIELDS; k++) {
        const label = ms[k][2].toLowerCase().replace(/[ \t]+/g, " ");
        const rest = line.slice(ms[k][0] + ms[k][1], k + 1 < ms.length ? ms[k + 1][0] : line.length);
        const v = csValue(rest);
        // a value a marker already stands in front of is withheld, tag or no tag: the marker decides, not the cut
        const withheld = CS_WITHHELD.test(csPlain(rest).slice(0, 200));
        const reason = withheld ? "withheld" : csAllowed(v, label);
        fields.push({ li, label, v, reason, withheld });
        fieldLine.add(li);
        if (reason) bump(reason);
      }
    }

    // ---- (G) the sibling-field rule: a block that withholds one contact field must not serve an unwithheld
    //          value in a sibling field. Same detection as (A); the block's own withholding is what names it.
    const blocks = [];
    for (let k = 0, bs = 0; k < fields.length; k++) {
      if (k > 0 && fields[k].li - fields[k - 1].li > CS_BLOCK_GAP) { blocks.push(fields.slice(bs, k)); bs = k; }
      if (k === fields.length - 1) blocks.push(fields.slice(bs));
    }
    for (const b of blocks) {
      const wh = b.some((x) => x.withheld);
      for (const x of b) if (x.reason === null) add(wh ? "G" : "A", x.li, x.label, x.v);

      // ---- (C) an unlabelled handle inside the same signature frame or quoted contact block. PERMANENTLY
      //          warn-only: a handle has no label to make it precise, and this is a nudge, not a verdict.
      if (!(wh || b.length >= 2)) continue;
      let cn = 0;
      for (let li = b[0].li - 2; li <= b[b.length - 1].li + 2 && cn < 6; li++) {
        if (li < 0 || li >= lines.length || fieldLine.has(li)) continue;
        const p = plainOf(li).replace(/^[\s>|*_=+-]+/, "").replace(/[\s>|*_=+-]+$/, "").trim();
        if (!p || p.length > 64) continue;
        const em = p.match(EMAILISH);
        if (em && !SYSTEM_ACCOUNT.test(em[1])
            && !allowTerms.includes(em[0].toLowerCase()) && !allowTerms.includes(em[1].toLowerCase())) {
          add("C", li, "(bare e-mail)", em[0]); cn++; continue;
        }
        if (p.split(/\s+/).length !== 1 || p.length < 3 || p.length > 24) continue;
        if (!CS_HANDLEISH.test(p) || CS_DOTLAB.test(p) || CS_URLISH.test(p)) continue;
        if (csAllowed(p, "") !== null) continue;
        add("C", li, "(bare handle)", p); cn++;
      }
    }

    // ---- (D) an unlabelled postal address run or telephone span ------------------------------------------------
    for (let li = 0; li < lines.length; li++) {
      if (res.c.length >= CS_MAX_PER_FILE) break;
      const line = lines[li];
      if (!/[0-9]/.test(line)) continue;
      const p = plainOf(li);
      const box = CS_POBOX.exec(p);
      const street = box ? null : CS_STREET.exec(p);
      if (box || street) {
        let ok = false;
        for (let k = li; k <= li + 3 && !ok; k++) { const q = plainOf(k); if (CS_ZIP.test(q) || CS_CITYST.test(q)) ok = true; }
        if (ok) add("D", li, box ? "(po box)" : "(street)", (box || street)[0].trim());
        else bump("address-unconfirmed");
      }
      const ph = CS_PHONE.exec(p);
      if (ph && !fieldLine.has(li) && !CS_WITHHELD.test(p)) add("D", li, "(phone span)", ph[0].trim());
    }
    if (CS_CENSUS && Object.keys(tally).length) res.cs = tally;
    if (!res.c.length) res.c = [];
  }

  // ---------- 5. PUBLISH SHAPE (lane PUBFIX1): served docs only, EACH RULE A HARD FAILURE ----------------
  // The same served-doc set, the same single read and the same plain line view as pass 4; its own channel and
  // its own bound. Rules and their receipts are at PF_ON above. Nothing here prints a value or page text.
  if (PF_ON && csServed) {
    res.p = [];
    let pn = 0;
    const padd = (rule, li, label, v, extra) => {
      if (pn >= PF_MAX_PER_FILE) return;
      pn++;
      const o = { r: rule, f, l: li + 1, lb: label, n: v.length, fp: infoFp(v) };
      if (extra) for (const k of Object.keys(extra)) o[k] = extra[k];
      res.p.push(o);
    };
    const lines = csLines;

    // ---- (H) an UNLABELLED e-mail address ----------------------------------------------------------------
    if (lowerText.indexOf("@") >= 0) {
      for (let li = 0; li < lines.length && pn < PF_MAX_PER_FILE; li++) {
        if (lines[li].indexOf("@") === -1) continue;
        if (fieldLine.has(li)) continue;                       // a labelled field is rule (A)/(G)'s own
        if (hdrDoc && HEADER.test(lines[li].replace(/<[^>]+>/g, "").trim())) continue;   // pass 2 owns it
        const p = plainOf(li);
        if (CS_WITHHELD.test(p)) continue;                     // the page already withholds here
        if (PF_REF_CTX.test(p)) continue;                      // a reference to an article, not a person
        if (PF_PROV_SRC.test(lines[li])) continue;              // REDCLEAR960 (1): the generated Source row
        PF_EMAIL_G.lastIndex = 0;
        for (let m; (m = PF_EMAIL_G.exec(p)) !== null && pn < PF_MAX_PER_FILE; ) {
          const addr = m[0], local = m[1];
          if (PF_MSGID_LOCAL.test(local)) continue;             // a message id's own token, not a person
          if (PF_NEWS_AT.test(p.slice(0, m.index))) continue;   // REDCLEAR960 (2): inside a news: article url

          if (SYSTEM_ACCOUNT.test(local)) continue;             // pass 2's own list: netnews plumbing
          if (allowTerms.includes(addr.toLowerCase()) || allowTerms.includes(local.toLowerCase())) continue;
          padd("H", li, "(unlabelled e-mail)", addr);
        }
      }
    }

    // ---- (J) a PERSONAL HOME PAGE path -------------------------------------------------------------------
    if (PF_PAGE_PRE.test(lowerText)) {
      for (let li = 0; li < lines.length && pn < PF_MAX_PER_FILE; li++) {
        if (!PF_PAGE_PRE.test(lines[li])) continue;
        const p = plainOf(li);
        if (CS_WITHHELD.test(p)) continue;
        const t = PF_TILDE.exec(p);
        const h = t ? null : PF_FREEHOST.exec(p);
        const sd = (t || h) ? null : PF_FREESUB.exec(p);
        if (!t && !h && !sd) continue;
        const u = (t || h || sd)[0];
        if (allowTerms.includes(u.toLowerCase())) continue;
        padd("J", li, t ? "(personal page, ~user path)" : h ? "(personal page, free-host path)" : "(personal page, member subdomain)", u,
             // OWNSITE1 round 5: tfp is the fingerprint of the line's OWN ADDRESS TOKEN -- the
             // token every honest reading of the line agrees on -- 8 hex and never the value, and
             // "" where the line reads two ways, which fails closed. It is what a wing-scoped
             // receipt is matched on.
             { jn: pfJCount(p), tfp: pfLineTokenFp(lines[li]) });   // lane PUBJROUTE4: never printed
        // ^ how many rule-J-shaped addresses stand on this plain line, for the filed-row lookup's own
        // one-address test. There is no AOL/AIM host field: the Janitor's ruling of 2026-12-05
        // supersedes D439 for web addresses, and an e-mail address stays withheld by rule H.
      }
    }

    // ---- (K) an unmarked FULL NAME on a CREDIT or STAFF-LABEL line (lanes PUBNAME1, PUBNAME2) -----------
    // RULE K IS A WRITER/PRODUCTION CREDIT RULE. Its zone is classifyLines' own "credit" category, and a
    // line whose label is a ROLE OR OFFICE (president, commissioner, owner, GM, head booker -- the
    // MASTHEAD_ROLE_SOURCE labels, whether the page's role lines were classed masthead or not) is NOT in
    // it: that is the fed's in-fiction staff furniture, kayfabe officers of a promotion that never
    // existed, minted or not, and the museum's registry cannot tell a reader which of them is a person.
    // MEASURED by lane PUBNAME2 on a copy of the served tree, with each fire read in its page context:
    // the role-label family is read false at a far higher rate than the writer-credit family, and a false
    // red holds a window. The counts, and what the exclusion costs, are in the lane's VERDICT.
    if (PF_K_ON && PF_CREDIT_PRE.test(lowerText)) {
      const labels = pfLabelsOf(f, text);
      for (let li = 0; li < lines.length && pn < PF_MAX_PER_FILE; li++) {
        const lab = labels[li];
        if (!lab || lab.category !== "credit") continue;        // only a writer/production credit line
        if (PF_FIRSTL_SPAN.test(lines[li])) continue;           // a First L. span already stands here
        const p = plainOf(li);
        if (PF_STAFF_RE.test(p)) continue;                      // a role/office label: in-fiction furniture
        if (CS_WITHHELD.test(p)) continue;                      // already withheld
        // EVERY credit segment after the label that reads as an unknown name, each one its own row
        // (lane PUBNAME3, PUBNAMEV2's D-A): a receipt for one writer may never hide another. The
        // per-file bound pn is unchanged -- padd keeps it, and the loop stops at it.
        for (const run of pfNameRunsAfterLabel(p)) {
          if (pn >= PF_MAX_PER_FILE) break;
          if (allowTerms.includes(run.toLowerCase())) continue;
          // lane PUBK1 (addendum 3 X1): a rule-K item carries the fingerprint of ITS OWN LINE as well,
          // so a receipt can be for the ONE line a person read. The line is the same plain line this
          // rule itemises, through the same infoFp (trimmed, lowercased, sha1, 8 hex): a short hash and
          // never the text. Rule J's items and rows are untouched; no other rule gains a field.
          padd("K", li, "(credit full name)", run, { lfp: infoFp(p) });
        }
      }
    }

    // ---- (M) an OUT-OF-CHARACTER ATTRIBUTION or HANDLER name in prose -- A REPORT ROW, NEVER A RED -----
    // Its own counter, so rule M can never swallow a line rule H, J or K would have failed on.
    if (PF_M_ON && PF_M_PRE_RAW.test(lowerText)) {
      let mn = 0;
      for (let li = 0; li < lines.length && mn < PF_MAX_PER_FILE; li++) {
        const raw = lines[li];
        if (!PF_M_PRE_RAW.test(raw)) continue;
        if (PF_FIRSTL_SPAN.test(raw)) continue;
        const p = plainOf(li);
        if (!PF_M_PRE.test(p) || CS_WITHHELD.test(p)) continue;
        const seen = new Set();
        for (const [id, re] of PF_M_PATTERNS) {
          re.lastIndex = 0;
          for (let m; (m = re.exec(p)) !== null && mn < PF_MAX_PER_FILE; ) {
            const run = (m[1] || "").trim();
            if (!pfUnknownFullName(run)) continue;
            if (allowTerms.includes(run.toLowerCase())) continue;
            const k = id + "|" + run.toLowerCase();
            if (seen.has(k)) continue;
            seen.add(k);
            mn++;
            res.p.push({ r: "M", f, l: li + 1, lb: id === "M1" ? "(attribution in prose)" : "(handler in prose)", n: run.length, fp: infoFp(run) });
          }
        }
      }
    }
    if (!res.p.length) res.p = [];
  }
  return res;
}

// ---------- a scanning worker: build the matchers once, then scan the batches the main thread hands out -------
if (!isMainThread) {
  // the registry name set rule K and rule M join on, built ONCE in the main thread (see pfLoadNames)
  if (workerData && Array.isArray(workerData.names)) {
    for (const n of workerData.names) PF_KNOWN.add(n);
    PF_KNOWN_OK.ok = workerData.namesOk === true;
  }
  // lane JLAND1: the wave file map, handed over whole (empty on every gate run)
  if (workerData && Array.isArray(workerData.src)) for (const [k, v] of workerData.src) PF_SRC.set(k, v);
  buildMatchers();
  parentPort.on("message", (msg) => {
    docClassMap = new Map();   // this batch's own doc_class rows only (never the whole register)
    for (const b of msg.batch) if (b[2] !== undefined) docClassMap.set("/" + b[1], b[2]);
    const out = [];
    for (const b of msg.batch) out.push(scanFile(b[0], b[1]));
    parentPort.postMessage({ results: out, big: msg.big === true });
  });
}

if (isMainThread) {
  // ---------- report the memorial exemption's own work (MEMORIAL-EXEMPTION-01) --
  // Privacy-safe, same house rule as every other report here: the term is never
  // printed, only its ledger-row tag. An inert deny row is worth saying out loud
  // once per run — it is either a row to retire, or a namesake question for the
  // desk, and either way a silent suppression is how the ledger would rot.
  for (const s of memorialSuppressed) {
    info(`memorial exemption (CURATION #privacy v74; GAVELS 2026-09-24 D2): deny row suppressed by data/memorials.json {[${s.source}] ${rowTag(s)}} — the register is the exemption; this row is inert and wants retiring or a namesake ruling`);
  }

  // ---------- the status vocabulary's own report (hook c346) ----------------
  // An unruled status word is a FAILURE, by row and class only. A known allow wording that is not the filed status
  // "allow" granted nothing before this hook and grants nothing now: it is reported so it can be refiled as a ruling.
  for (const u of unknownStatus) {
    fail(`ledger row with an UNRULED status (hook c346) {[${u.source}] ${rowTag(u)}} — its status base is ${JSON.stringify(u.base)}, which is in neither the deny vocabulary (deny / already-denied / applied) nor the ruled non-denying one (allow / retired / superseded / flag / flag-not-filed / watch-note / report / no-finding / unrecoverable / excluded / ambiguous / mint-from-location / n/a / stands); nothing enforces it and nothing allows it. Rule the row: write the status as deny (the rest goes in the note column), or as one of the non-denying words.`);
  }
  for (const a of allowUnfiled) {
    info(`allow row whose status is not the filed word "allow" (hook c346) {[${a.source}] ${rowTag(a)}} — status ${JSON.stringify(a.status)}; it granted no carve-out before this hook and grants none now (a carve-out is a ruling, not a status wording). Refile it as allow, or retire it.`);
  }
  if (annotatedDeny || allowUnfiled.length || unknownStatus.length) {
    console.log(`privacy-check: status vocabulary (hook c346): ${annotatedDeny} deny-like row(s) enforced whose status is not the exact word "deny", ${allowUnfiled.length} allow wording(s) granting nothing, ${unknownStatus.length} unruled status word(s).`);
  }

  // ---------- THE LAND-TIME RUN (lane JLAND1): --wave-files <tsv> ------------------------------
  // One row per page: "{repo path}\t{file to read}". The listed pages ARE the file list and ARE the
  // change set: they are what this wave adds or changes, which is exactly what the gate's own scope
  // (PF_CHANGED) means. git is not asked anything about them -- a wave's page is not in the tree
  // yet -- so none of the scope's git states can arise. An unreadable, empty or malformed list FAILS
  // CLOSED, as the targeted re-check's does. Like that re-check this run is NEVER a gate verdict: it
  // writes no manifest and no sweep list, and the gate still scans the whole tree afterwards.
  let waveFiles = null;
  {
    const wi = process.argv.indexOf("--wave-files");
    if (wi !== -1) {
      let raw = null;
      try { raw = readFileSync(process.argv[wi + 1] || "", "utf8"); } catch { raw = null; }
      const rows = (raw === null ? [] : raw.split("\n").map((s) => s.trim()).filter(Boolean))
        .map((s) => s.split("\t"));
      const bad = rows.filter((r) => r.length !== 2 || !r[0].trim() || !r[1].trim()).length;
      if (!rows.length || bad) {
        console.error(`PRIVACY-FAIL: the --wave-files list is missing, unreadable, empty or malformed (${rows.length} row(s), ${bad} malformed)`);
        console.error("privacy-check: RED");
        process.exit(2);
      }
      waveFiles = new Map();
      for (const r of rows) waveFiles.set(r[0].trim().replace(/^\/+/, ""), r[1].trim());
      for (const [k, v] of waveFiles) PF_SRC.set(k, v);
      // lane PUBK1: the batch's own delta data folder, read ONLY to test a filed rule-K receipt's name
      // (PF_KRCPT). An argv flag, never an environment variable, so it cannot reach a gate run by
      // inheritance; and this block is inside the --wave-files branch, which a gate run never enters.
      const di = process.argv.indexOf("--wave-data");
      if (di !== -1) PF_WAVE_DATA.dir = String(process.argv[di + 1] || "");
    }
  }
  // ---------- the file list (tracked + untracked-unignored, minus .claude) --
  const fileListAll = waveFiles ? [...waveFiles.keys()]
    : execSync("git ls-files -co --exclude-standard -z", { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 })
    .split("\0")
    .filter((f) => f && !f.startsWith(".claude/") && !f.startsWith("node_modules/"));
  // ---------- PUBRED1: the files THIS CYCLE adds or changes (see PF_CHANGED above) ----------
  // git's own two answers, not a status parse: every tracked file whose bytes differ from HEAD, and
  // every untracked unignored file. Their union is every file the chain is about to commit. Read-only,
  // in the main thread only, once per run. Any failure leaves PF_CHANGED null and every publish-shape
  // item hard, which is the behaviour installed at 03:58.
  if (waveFiles) {
    // lane JLAND1: the wave's own pages are the change set. Nothing here is read off git, so the
    // three fail-open git states below cannot arise and the HARD/STANDING split is the gate's own.
    PF_CHANGED = new Set(waveFiles.keys());
    PF_WAVE_ON.on = true;                 // from here failures are counted by class as well
    // THE WHOLE RULE SET RUNS AT LAND TIME (the coordinator, 2026-12-04: every check the gate runs
    // on a page a wave delivers runs on that wave at its land-check, with the gate's own code):
    // the ledger passes, the contact-shape pass and the publish-shape rules, over the wave's pages.
    // --wave-publish-shape-only drops the DENY rows (and with them the automaton build, which is
    // essentially the whole fixed cost of such a run: 47 s of a 48 s run on one page) for a caller
    // that has already run the ledger over the same delta itself. The publish-shape rules read the
    // ALLOW list only -- never a deny row -- so that switch cannot move a publish-shape item. The
    // GATE is untouched either way: waveFiles is null there.
    if (process.argv.includes("--wave-publish-shape-only")) {
      denyGlobal = []; denyScoped = [];
      console.log("privacy-check: land-time run (lane JLAND1): publish-shape and contact-shape only; the ledger passes are the caller's own this run");
    }
    console.log(`privacy-check: publish-shape scope (lane JLAND1, land time): ${PF_CHANGED.size} page(s) this wave delivers or rewrites; a standing item is reported, not failed`);
  } else
  try {
    const zsplit = (s) => s.split("\0").filter(Boolean);
    // ---- PUBRECUT1 (2026-12-02): THE THREE FAIL-OPEN CASES, CLOSED (PUBREDV1's F1-F3) ----------
    // PUBREDV1's independent read of this scope found three git states in which a NEW item on a NEW or
    // CHANGED served document would be read as STANDING -- fail OPEN, the one thing this scope may never
    // do. None is present on the live tree (every index entry tag H; no mode-120000 entry; npm, gate.sh
    // and red-handler.sh all run at the package root) and none is a state the machinery creates. They are
    // closed here because the FAIL CLOSED promise above has to hold in every git state, not in the
    // measured one.
    //  F1 an index entry carrying assume-unchanged (a lowercase tag) or skip-worktree (S): git is told not
    //     to compare that path against the worktree, so `git diff HEAD` hides a changed served document
    //     and its items would be reported instead of failed. An unmerged entry (M) reads the same way.
    //  F2 the check run from a SUBDIRECTORY cwd: `git diff --name-only` prints repo-root-relative paths
    //     while `git ls-files` and this gate's own file list are cwd-relative, so NOTHING matches the
    //     scope and every item on every file is read as standing -- the whole publish-shape bar off, and
    //     silently.
    //  F3 a TRACKED SYMLINK (mode 120000): git compares the link's text, not the bytes it names, so a
    //     change behind the link never enters the change set.
    // Each is a question about the INDEX or the CWD and not about one file, so each nulls the WHOLE scope
    // through the catch below: every publish-shape item is hard, which is the behaviour installed at
    // 03:58. The index tests are bounded to SERVED_RE paths, the only documents the publish-shape pass
    // ever reads, so a marked entry or a symlink elsewhere in the tree cannot hide a publish-shape item
    // and cannot stop a window. Read-only (three git reads). The count rides in the thrown code so the
    // existing FAILING CLOSED line names the state; no path and no value is ever printed.
    const pfPrefix = execSync("git rev-parse --show-prefix", { encoding: "utf8" }).trim();
    if (pfPrefix) throw Object.assign(new Error("subdirectory cwd"), { code: "PF_SCOPE_SUBDIR_CWD" });
    let pfMarked = 0, pfLinks = 0;
    for (const e of execSync("git ls-files -v -z", { encoding: "utf8", maxBuffer: 256 * 1024 * 1024 }).split("\0")) {
      if (e.length > 2 && e[0] !== "H" && SERVED_RE.test(e.slice(2))) pfMarked++;
    }
    if (pfMarked) throw Object.assign(new Error("index tags"), { code: `PF_SCOPE_INDEX_TAG(${pfMarked})` });
    for (const e of execSync("git ls-files -s -z", { encoding: "utf8", maxBuffer: 256 * 1024 * 1024 }).split("\0")) {
      const tab = e.indexOf("\t");
      if (tab > 0 && e.startsWith("120000 ") && SERVED_RE.test(e.slice(tab + 1))) pfLinks++;
    }
    if (pfLinks) throw Object.assign(new Error("tracked symlinks"), { code: `PF_SCOPE_SYMLINK(${pfLinks})` });
    const ch = new Set();
    for (const p of zsplit(execSync("git diff --name-only -z HEAD", { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }))) ch.add(p);
    for (const p of zsplit(execSync("git ls-files -o --exclude-standard -z", { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 }))) ch.add(p);
    PF_CHANGED = ch;
    console.log(`privacy-check: publish-shape scope (lane PUBRED1): ${ch.size} file(s) this cycle adds or changes, of the tree's ${fileListAll.length}; a standing item is reported, not failed`);
  } catch (e) {
    PF_CHANGED = null;
    PF_CHANGED_WHY = String((e && (e.code || e.name)) || "git failed");
    console.warn(`privacy-check: publish-shape scope (lane PUBRED1): the change set could NOT be read (${PF_CHANGED_WHY}) -- FAILING CLOSED: every publish-shape item is a hard failure this run`);
  }

  // ---------- THE TARGETED RE-CHECK (hook c226-red-handler-targeted, 2026-10-09) -------------------------------------------
  // `--only-files <list>` (one repo-relative path per line): every check below runs exactly as on the whole tree, over git's own
  // file list INTERSECTED with the listed paths. scripts/ops/red-handler.sh uses it to re-check a privacy red on only the files
  // that red named (seconds, not a whole-tree scan); a pass there is never a verdict: the handler goes on to preflight and the
  // full gate, whose `npm run privacy` carries no flag and scans the whole tree. An argv flag, never an environment variable, so
  // it cannot reach the gate's own run by inheritance. An unreadable or empty list FAILS CLOSED.
  let onlyFiles = null;
  {
    const oi = process.argv.indexOf("--only-files");
    if (oi !== -1) {
      let raw = null;
      try { raw = readFileSync(process.argv[oi + 1] || "", "utf8"); } catch { raw = null; }
      const want = raw === null ? [] : [...new Set(raw.split("\n").map((s) => s.trim()).filter(Boolean))];
      if (!want.length) {
        console.error("PRIVACY-FAIL: targeted re-check: the --only-files list is missing, unreadable or empty");
        console.error("privacy-check: RED");
        process.exit(2);
      }
      onlyFiles = new Set(want);
    }
  }
  const fileList = onlyFiles ? fileListAll.filter((f) => onlyFiles.has(f)) : fileListAll;
  if (onlyFiles) console.log(`privacy-check: TARGETED re-check (hook c226): ${fileList.length} of ${onlyFiles.size} listed file(s) are in the tree's ${fileListAll.length}; not a gate verdict`);

  // ---------- THE INCREMENTAL SCAN (hook c752, lane GATEINC1, 2026-11-17) --------------------------------------------
  // THE JANITOR, 2026-11-17, asked why the gate rebuilds the whole site rather than only the modified files: "That just
  // seems pointlessly wasteful". This scan was one of the whole-tree parts: 196,001 files and three whole-tree matcher
  // passes every gate, 372-640 s measured over cycles 866-868, whatever the cycle actually changed (the link pass
  // re-walked 4,932-5,156 pages of 61,808 in the same cycles).
  // THE RULE, unchanged in meaning -- only in the work done: every file whose bytes changed since the last green run is
  // checked against EVERY ledger term, and every file is checked against only the rows ADDED since that run. A removed
  // row needs no check. A change to this script, to the ledger's FORM (its header and column count), to the allow file,
  // to data/documents.json (the served-doc header/disclosure check reads it) or to data/memorials.json (the memorial
  // exemption register), a manifest from another root or schema, a damaged manifest, a stamp over 7 days old (the weekly
  // full run), or anything unexpected at all, forces ONE FULL RUN -- which refreshes the manifest, so the next run is
  // incremental again. A TARGETED re-check (--only-files) is never a gate verdict and neither reads nor writes one.
  // WHY THE OUTPUT IS BYTE-IDENTICAL, not merely the verdict: a file is CLEAN when its scan result contributes nothing
  // to any report, count or verdict. Pass A takes every changed, new or not-previously-clean file against the full term
  // set. Pass B takes the rest against the ADDED rows alone. Any pass-B file that comes back not-clean is re-scanned in
  // pass C against the FULL term set -- so every file that contributes anything was scanned exactly as a full run scans
  // it, in file order, under the same caps. A carried-forward clean file is given scanFile's own empty result object,
  // which adds 0 to every counter and no line to any report.
  // THE MANIFEST holds, per file, its path, its bytes' sha1 and that clean flag, plus opaque row KEYS (a digest of a
  // row's identity and content). NO TERM, no page text, no line number, no fingerprint: nothing privacy-bearing leaves
  // the scan, so it is ops-scratch data exactly as cross-reference.mjs's xref-manifest.json is, and it lives beside it,
  // outside the museum tree. It is written ONLY after a green verdict (see the end of this file).
  const c752Full = (() => {
    const a = process.argv;
    return a.includes("--full") || a.includes("--no-manifest") || process.env.PRIVACY_MODE === "pristine";
  })();
  let c752Inc = false, c752Reason = "", c752Prev = null;
  const c752Schema = "privacy-scan-manifest-1";
  const c752Sha = (b) => createHash("sha1").update(b).digest("hex");
  const c752FileSha = (p) => { try { return c752Sha(readFileSync(p)); } catch { return null; } };
  const c752ManPath = (() => {
    if (waveFiles) return null;   // lane JLAND1: a land-time run scans every listed page, always
    const env = process.env;
    const dir = env.SCRATCH_ROOT || (env.WORKSHOP_ROOT ? join(env.WORKSHOP_ROOT, "ops-scratch") : join(SCRIPT_ROOT, "..", "archive", "ops-scratch"));
    const abs = resolve(dir);
    if (abs === SCRIPT_ROOT || abs.startsWith(SCRIPT_ROOT + "/") || !existsSync(abs)) return null;
    return join(abs, "privacy-scan-manifest.json");
  })();
  // The ledger's FORM: its header line and its column count. NEVER the row count and never a row body -- the ledger
  // gains rows every cycle, and a row added or changed is exactly what the added-row pass is for; a row count here
  // would force a full run every single cycle and this hook would do nothing at all.
  const c752LedgerForm = (() => {
    try {
      const raw = readFileSync(ledgerPath, "utf8");
      const head = raw.slice(0, raw.indexOf("\n") + 1 || raw.length);
      return c752Sha(Buffer.from(c752Sha(Buffer.from(head, "utf8")) + ":" + head.split("\t").length, "utf8"));
    } catch { return null; }
  })();
  const c752Code = [
    c752FileSha(resolve(SCRIPT_ROOT, "scripts", "privacy-check.mjs")),
    c752FileSha(resolve(SCRIPT_ROOT, "scripts", "ooc-structures.mjs")),
    c752FileSha(resolve(SCRIPT_ROOT, "data", "documents.json")),
    c752FileSha(resolve(SCRIPT_ROOT, "data", "memorials.json")),
    c752LedgerForm,
    String(fragmentLoaded) + ":" + (fragmentPath ? basename(fragmentPath) : ""),
    String(CS_ON) + ":" + String(DEC_ON),
  ].join("|");
  // A ROW KEY: the row's own identity and content, digested. Never the term itself. A row whose term, class, scope,
  // takedown or joined form CHANGES gets a new key, so it reads as ADDED and the added-row pass covers it.
  const c752RowKey = (d, kind) => kind + ":" + d.source + ":" + d.row + ":" +
    createHash("sha1").update(String(kind) + "\u0000" + String(d.term) + "\u0000" + String(d.cls || "") + "\u0000" +
      String(d.scope || "") + "\u0000" + String(d.takedown || false) + "\u0000" + String(d.joined || false), "utf8").digest("hex").slice(0, 16);
  const c752Keys = () => {
    const m = new Map();
    for (const d of denyGlobal) m.set(c752RowKey(d, "g"), ["g", d]);
    for (const d of denyScoped) m.set(c752RowKey(d, "s"), ["s", d]);
    for (const t of allowTerms) m.set("at:" + createHash("sha1").update(String(t), "utf8").digest("hex").slice(0, 16), ["at", t]);
    for (const a of allowScoped) m.set(c752RowKey(a, "as"), ["as", a]);
    return m;
  };
  const c752Now = Date.now();
  let c752Added = null;          // the rows added since the stamp, or null for a full run
  if (onlyFiles) c752Reason = "a targeted re-check is never a gate verdict and keeps no manifest";
  else if (waveFiles) c752Reason = "a land-time wave check is never a gate verdict and keeps no manifest";
  else if (c752Full) c752Reason = "--full / --no-manifest / PRIVACY_MODE=pristine";
  else if (!c752ManPath) c752Reason = "no workshop scratch directory outside the museum tree";
  else {
    try {
      c752Prev = JSON.parse(readFileSync(c752ManPath, "utf8"));
      if (!c752Prev || c752Prev.schema !== c752Schema) c752Reason = "manifest schema is not this build's";
      else if (c752Prev.root !== resolve(SCRIPT_ROOT)) c752Reason = "manifest belongs to another museum root";
      else if (c752Prev.code !== c752Code) c752Reason = "this script, the ledger's form, the allow file, documents.json or memorials.json changed";
      else if (!c752Prev.files || !c752Prev.rows || !Array.isArray(c752Prev.rows)) c752Reason = "manifest is missing a section";
      else if (!(c752Prev.at > 0) || c752Now - c752Prev.at > 7 * 24 * 3600 * 1000) c752Reason = "the last full-term stamp is over 7 days old (the weekly full run: GAVELS 2026-11-17, the Janitor — cycles check only what changed; the whole site once a WEEK)";
      else {
        const was = new Set(c752Prev.rows);
        const nowKeys = c752Keys();
        // A CARVE-OUT THAT IS GONE CAN TURN A CLEAN PAGE RED (the coordinator, 2026-11-17, on the first cut of this
        // hook). An added row is what pass B is for, but a REMOVED or CHANGED ALLOW row is the other direction: a page
        // that carried a ledgered name and was clean ONLY because an allow excused it goes red the moment that allow
        // is withdrawn, narrowed, or refiled under a status that grants nothing -- and its bytes never moved, so pass A
        // would not take it and pass B has no added row to find it with. Every allow key that is in the manifest and
        // not in this run's set forces ONE FULL RUN. (The alternative, re-scanning that row's old scope alone, cannot
        // be proved for an UNSCOPED allow -- allowTerms rows carry no scope at all, so their old scope is the whole
        // tree and the "narrow" rescan is the full run anyway. The whole-run rule is the one that can be proved, and
        // allow rows are withdrawn rarely, so it costs a full run almost never.)
        // A removed DENY row may stay incremental: a row that no longer denies cannot redden a page that was clean.
        // A deny row whose SCOPE or term CHANGED is keyed by its scope and term (see c752RowKey), so it reads as an
        // ADDED row and pass B scans every carried file against it -- a widened deny scope reaches its new pages.
        const goneAllow = [];
        for (const k of was) if (!nowKeys.has(k) && (k.startsWith("at:") || k.startsWith("as:"))) goneAllow.push(k);
        if (goneAllow.length) {
          c752Reason = `${goneAllow.length} allow row(s) withdrawn, narrowed or refiled since the last green run (a carve-out that is gone can redden a page whose bytes never moved)`;
        } else {
          const added = [];
          for (const [k, v] of nowKeys) if (!was.has(k)) added.push(v);
          c752Added = added;
          c752Inc = true;
        }
      }
    } catch (e) { c752Reason = `no usable manifest (${(e && (e.code || e.message)) || "error"})`; }
  }
  const c752All = fileList.map((_, i) => i);
  let c752A = c752All, c752B = [];
  if (c752Inc) {
    const prevFiles = c752Prev.files;
    const A = [], B = [];
    for (let i = 0; i < fileList.length; i++) {
      const e = prevFiles[fileList[i]];
      // anything but [sha1, 1] -- a file that was not clean, a shape this build does not recognise, a new file -- is
      // pass A, the full term set. Only an unchanged, previously-CLEAN file may be carried.
      if (!Array.isArray(e) || e.length !== 2 || e[1] !== 1 || typeof e[0] !== "string") { A.push(i); continue; }
      if (c752FileSha(fileList[i]) !== e[0]) A.push(i); else B.push(i);
    }
    c752A = A; c752B = B;
    console.log(`privacy-check: incremental scan (hook c752) — ${A.length} of ${fileList.length} file(s) changed, new or not clean last run (full term set); ${B.length} unchanged clean file(s) against the ${c752Added.length} row(s) added since the last green run.`);
  } else {
    console.log(`privacy-check: FULL scan over ${fileList.length} files (${c752Reason || "no manifest"}); the manifest is refreshed for the next run.`);
  }

  // ---------- run the scan: worker threads, else this process alone ----------
  const results = new Array(fileList.length).fill(null);
  const sizeOf = (f) => { try { return statSync(f).size; } catch { return 0; } };
  // hook c752: both runners take THIS PASS's index list and (for a worker pass) THIS PASS's rows. With the pass list
  // left null and the rows left alone, each is byte for byte the whole-tree runner it has always been.
  let c752Idx = null, c752Rows = null;
  const c752List = () => (c752Idx === null ? c752All : c752Idx);
  function runSerial() {
    // lane PUBNAME1: the single-threaded runner joins rules K and M on the same register the pool does
    if (PF_ON) {
      const n = pfLoadNames();
      console.warn(`privacy-check: publish-shape: ${n} registered name(s) loaded for rules K and M` +
        (PF_KNOWN_OK.ok ? "" : " -- THE REGISTER DID NOT LOAD: rule K reports this run instead of failing"));
    }
    buildMatchers();
    for (const i of c752List()) results[i] = scanFile(i, fileList[i]);
  }
  async function runWorkers(n) {
    const rows = c752Rows || { denyGlobal, denyScoped, allowTerms, allowScoped };
    const small = [], big = [];
    const c752Pass = c752List();
    for (const i of c752Pass) (sizeOf(fileList[i]) >= BIG_FILE ? big : small).push(i);
    const BATCH = 192;
    let si = 0, bi = 0, bigOut = 0, left = c752Pass.length;
    // lane PUBNAME1: the registry name set, built once here and handed to every worker (never per file)
    const PF_NAMES_N = PF_ON ? pfLoadNames() : 0;
    const PF_NAMES_ARR = PF_ON ? [...PF_KNOWN] : [];
    if (PF_ON) {
      console.warn(`privacy-check: publish-shape: ${PF_NAMES_N} registered name(s) loaded for rules K and M` +
        (PF_KNOWN_OK.ok ? "" : " -- THE REGISTER DID NOT LOAD: rule K reports this run instead of failing"));
    }
    const entry = (i) => [i, fileList[i], docClassMap.get("/" + fileList[i])];
    const nextBatch = () => {
      // the big files FIRST (their own chain is the longest single thread of work in the scan), BIG_SLOTS at a time
      if (bi < big.length && bigOut < BIG_SLOTS) { bigOut++; return { batch: [entry(big[bi++])], big: true }; }
      if (si < small.length) {
        const out = [];
        for (let k = 0; k < BATCH && si < small.length; k++) out.push(entry(small[si++]));
        return { batch: out, big: false };
      }
      return null;   // every big slot is busy, or there is nothing left to hand out
    };
    const pool = [];
    const idle = new Set();
    try {
      await new Promise((resolve, reject) => {
        let settled = false;
        const finish = (err) => { if (settled) return; settled = true; err ? reject(err) : resolve(); };
        const feed = (w) => { const m = nextBatch(); if (m === null) { idle.add(w); return; } idle.delete(w); w.postMessage(m); };
        for (let k = 0; k < n; k++) {
          const w = new Worker(fileURLToPath(import.meta.url), { workerData: { rows, names: PF_NAMES_ARR, namesOk: PF_KNOWN_OK.ok, src: [...PF_SRC] }, resourceLimits: { maxOldGenerationSizeMb: WORKER_HEAP_MB } });
          pool.push(w);
          w.on("message", (m) => {
            for (const r of m.results) { results[r.i] = r; left--; }
            if (m.big) bigOut--;
            if (left === 0) { finish(null); return; }
            feed(w);
            for (const o of [...idle]) feed(o);
          });
          w.on("error", (e) => finish(e));
          w.on("exit", (code) => { if (code !== 0) finish(new Error("a privacy scan worker exited with code " + code)); });
        }
        for (const w of pool) feed(w);
        if (left === 0) finish(null);
      });
    } finally {
      for (const w of pool) { try { await w.terminate(); } catch { /* already gone */ } }
    }
  }
  // hook c752: the scan driver, unchanged, as a function of ONE PASS -- its index list and its rows. A worker pool that
  // fails or leaves a file unscanned still falls back to one process over THIS PASS's files, and a file no pass covered
  // still reaches the fail-closed coverage check just below.
  async function c752Pass(idx, rows) {
    c752Idx = idx; c752Rows = rows;
    // the serial fallback and scanFile read the module-level row arrays, so an added-row pass swaps them for its own
    // and puts them back in a finally: a throw can never leave the next pass judging against a partial ledger.
    const saved = rows ? { denyGlobal, denyScoped, allowTerms, allowScoped } : null;
    if (rows) { denyGlobal = rows.denyGlobal; denyScoped = rows.denyScoped; allowTerms = rows.allowTerms; allowScoped = rows.allowScoped; }
    try {
      let scanned = false;
      if (WORKERS >= 2 && idx.length) {
        try {
          await runWorkers(WORKERS);
          scanned = idx.every((i) => results[i] !== null);
          if (!scanned) console.error("privacy-check: the parallel scan left files unscanned; re-scanning in one process (fail closed)");
        } catch (e) {
          console.error(`privacy-check: the scan worker pool failed (${(e && (e.code || e.message)) || "error"}); re-scanning in one process (fail closed)`);
          scanned = false;
        }
      }
      if (!scanned) { for (const i of idx) results[i] = null; runSerial(); }
    } finally {
      if (saved) { denyGlobal = saved.denyGlobal; denyScoped = saved.denyScoped; allowTerms = saved.allowTerms; allowScoped = saved.allowScoped; }
      c752Idx = null; c752Rows = null;
    }
  }
  // CLEAN: this result contributes nothing to any report, count or verdict. ONLY a clean file may be carried forward.
  const c752Clean = (r) => Boolean(r) && !r.g.length && !r.gi.length && !r.s.length && !r.si.length && !r.d.length
    && (!r.c || !r.c.length) && (!r.cs || !Object.keys(r.cs).length)
    && (!r.w || (!r.w.hits && !r.w.hitHere && (!r.w.ev || !r.w.ev.length)))
    && (!r.de || (!r.de.hits && !r.de.hitHere && (!r.de.ev || !r.de.ev.length)));
  // scanFile's own empty result (its first line's initializer), for a carried-forward clean file
  const c752Empty = (i) => ({ i, g: [], gi: [], s: [], si: [], w: null, d: [], c: null, cs: null, de: null });

  await c752Pass(c752A, null);
  if (c752Inc) {
    let carried = c752B;
    if (c752Added.length && c752B.length) {
      const aG = [], aS = [], aAT = [], aAS = [];
      for (const [kind, v] of c752Added) {
        if (kind === "g") aG.push(v); else if (kind === "s") aS.push(v);
        else if (kind === "at") aAT.push(v); else if (kind === "as") aAS.push(v);
      }
      // pass B: the unchanged clean files against the ADDED rows alone. The allow rows are carried whole (an added
      // allow can only ever widen, never make a clean file dirty) so pass B judges an added deny exactly as a full
      // run would -- and any file it finds anything on goes to pass C below.
      await c752Pass(c752B, { denyGlobal: aG, denyScoped: aS, allowTerms: allowTerms.concat(aAT), allowScoped: allowScoped.concat(aAS) });
      const dirty = c752B.filter((i) => !c752Clean(results[i]));
      if (dirty.length) {
        console.log(`privacy-check: incremental scan (hook c752) — ${dirty.length} unchanged file(s) hit by an added row; re-scanned against the full term set.`);
        await c752Pass(dirty, null);
        const dset = new Set(dirty);
        carried = c752B.filter((i) => !dset.has(i));
      }
    }
    // every carried file was clean last run, its bytes are unchanged, and no added row touched it.
    for (const i of carried) if (results[i] === null) results[i] = c752Empty(i);
  }
  for (let i = 0; i < results.length; i++) {
    if (results[i] !== null) continue;
    console.error(`PRIVACY-FAIL: the scan did not cover every file (${i + 1} of ${results.length})`);
    console.error("privacy-check: RED");
    process.exit(2);
  }
  for (const r of results) for (const row of r.gi) infoRows.push(row);
  for (const r of results) for (const row of r.si) infoRows.push(row);

  // ---------- 1. ledger scan: the report, in file order, under the original caps ----------
  if (denyGlobal.length) {
    let infoCapped = 0, failCapped = 0;
    for (const r of results) for (const m of r.g) {
      if (m.t === "i") { if (infoCapped < 40) info(m.msg); infoCapped++; }
      else { if (failCapped < 40) fail(m.msg); failCapped++; }
    }
    if (failCapped > 40) fail(`...and ${failCapped - 40} more ledger hits`);
    if (infoCapped > 40) info(`...and ${infoCapped - 40} more in-character ledgered-name hits`);
  }

  // ---------- scoped rows: row by row, and within a row file by file (hook c69's own report order) ----------
  {
    const reports = denyScoped.map(() => null);
    for (const r of results) for (const [row, isFail, msg] of r.s) (reports[row] || (reports[row] = [])).push([isFail, msg]);
    for (const out of reports) if (out) for (const [isFail, msg] of out) (isFail ? fail : info)(msg);
  }

  // ---------- wrapped terms: file order, the original caps, counters and summary line ----------
  {
    const nWrap = denyGlobal.concat(denyScoped).filter(isWrapRow).length;
    if (nWrap) {
      let wrapFail = 0, wrapInfo = 0, wrapHits = 0, wrapFiles = 0;
      for (const r of results) {
        if (!r.w) continue;
        wrapHits += r.w.hits;
        if (r.w.hitHere) wrapFiles++;
        for (const e of r.w.ev) {
          if (e.t === "i") { if (wrapInfo < 40) info(e.msg); wrapInfo++; }
          else { if (wrapFail < 40) fail(e.msg); wrapFail++; }
        }
      }
      if (wrapFail > 40) fail(`...and ${wrapFail - 40} more wrapped ledger hits (hook c274)`);
      if (wrapInfo > 40) info(`...and ${wrapInfo - 40} more in-character wrapped ledgered-name hits (hook c274)`);
      console.log(`privacy-check: wrapped-term pass (hook c274): ${nWrap} multi-word deny row(s) searched across line breaks and inline markup — ${wrapHits} hit(s) on ${wrapFiles} file(s), ${wrapFail} failing, ${wrapInfo} in-character.`);
    }
  }

  // ---------- the entity-decoded view (hook c386): file order, the same caps, its own counters and summary ----------
  {
    let decFail = 0, decInfo = 0, decHits = 0, decFiles = 0;
    for (const r of results) {
      if (!r.de) continue;
      decHits += r.de.hits;
      if (r.de.hitHere) decFiles++;
      for (const e of r.de.ev) {
        if (e.t === "i") { if (decInfo < 40) info(e.msg); decInfo++; }
        else { if (decFail < 40) fail(e.msg); decFail++; }
      }
    }
    if (decFail > 40) fail(`...and ${decFail - 40} more entity-encoded ledger hits (hook c386)`);
    if (decInfo > 40) info(`...and ${decInfo - 40} more in-character entity-encoded ledgered-name hits (hook c386)`);
    console.log(`privacy-check: entity-decoded pass (hook c386): ${DEC_ON ? "on" : "off"} — ${decHits} hit(s) on ${decFiles} file(s) the raw bytes carry no hit for, ${decFail} failing, ${decInfo} in-character.`);
  }

  // ---------- 2 + 3. served-doc scans: file order ----------
  const servedDocs = fileList.filter((f) => SERVED_RE.test(f));
  for (const r of results) for (const msg of r.d) fail(msg);

  // ---------- FORENAME+INITIAL SHAPE WARNING (STRUCTURAL GUARDRAILS,
  // 2026-09-03, warn-only, never fails) ---------------------------------------
  // A global `deny` row shaped like a bare forename plus a single initial
  // ("Chris B", "Alex Q") is too short to stand safely across a ~28,000-file
  // tree: gate run 6 on 2026-09-03 reddened on exactly this shape colliding
  // with an unrelated public figure's name that happened to sit inside an
  // in-fiction show script. The fix each time is the same one CURATION's
  // "James F" precedent already models — scope the row to the promotion(s)
  // where the real disclosure actually sits, or add a specific `allow` row
  // for the collision — but that is a human triage call, not something this
  // script can safely do on its own (a scope narrowed wrong is a privacy
  // miss, not a privacy win). This is a NUDGE to make that triage happen
  // before the next collision, never a gate: it changes no exit code.
  {
    const FORENAME_INITIAL_RE = /^[A-Za-z][A-Za-z'-]*\s+[A-Za-z]\.?$/;
    const shortShaped = denyGlobal.filter((d) => FORENAME_INITIAL_RE.test(d.term));
    if (shortShaped.length) {
      console.warn(`\nprivacy-check: ${shortShaped.length} global deny row(s) are forename+initial-shaped (two tokens, second a bare initial) — consider scoping (CURATION's "James F" precedent: scope: <promotions/wing/>, with a note why):`);
      for (const d of shortShaped) console.warn(`  ⚠ ${rowTag(d)} [${d.source}]`);
      console.warn("");
    }
  }

  // ---------- 4. CONTACT SHAPE (hook c351): the census, term-free, WARN-ONLY ------------------------------------
  // Every line below goes to stderr, like the forename+initial warning above, and the verdict never sees them. A
  // warning names the file, the line, the document's own field label, the value's LENGTH and the sha1 prefix of its
  // lowercased self (privacy-lookup.py's fp) -- never the value. Rules: (A) a labelled contact field standing with
  // a reachable value; (G) the same, in a block that withholds another contact field (the sibling-field rule, the
  // strongest of the four: the page has already said it withholds here); (D) an unlabelled postal address run or
  // telephone span; (C) an unlabelled handle inside a signature frame or quoted contact block, which is permanently
  // warn-only. Promotion of any rule to a hard failure is a ruling, after this census -- not this hook's doing.
  // Hook c463 (2026-10-22) is that ruling for rules G and A: see C463_HARD; D and C stay warn-only.
  // Hook c479 (2026-10-23, desk D748) narrows rule A: a public venue's own address under its venue line (c479Judge).
  if (CS_ON) {
    const cwarns = [];
    for (const r of results) if (r.c && r.c.length) for (const w of r.c) cwarns.push(w);
    const cfiles = new Set(cwarns.map((w) => w.f)).size;
    console.warn(`\nprivacy-check: contact-shape: ${cwarns.length} warning(s) on ${cfiles} file(s) (warn-only)`);
    if (cwarns.length) {
      const byRule = new Map();
      for (const w of cwarns) byRule.set(w.r, (byRule.get(w.r) || 0) + 1);
      const order = ["A", "G", "D", "C"];
      console.warn(`  by rule: ${order.filter((k) => byRule.has(k)).map((k) => `${k}=${byRule.get(k)}`).join(" ")} — (A) labelled contact field, (G) sibling field withheld in the same block, (D) address run or phone span, (C) bare handle in a contact block (permanently warn-only); no value, term or page text is printed`);
      let shown = 0;   // the gate's own output stays bounded; the census run (PRIVACY_CONTACT_CENSUS=1) prints every one
      for (const w of cwarns) {
        if (shown++ >= 400 && !CS_CENSUS) continue;
        console.warn(`  ⚠ contact-shape ${w.r}: ${w.f}:${w.l} label=${w.lb} len=${w.n} fp=${w.fp}`);
      }
      if (cwarns.length > 400 && !CS_CENSUS) console.warn(`  ⚠ ...and ${cwarns.length - 400} more contact-shape warning(s) (every one counted in the line above)`);
      console.warn("");
    }
    // hook c463: rules G and A are a HARD failure; D and C stay warn-only. Term-free, exactly as the warning lines.
    {
      let hard = 0, excused = 0;
      for (const w of cwarns) {
        if (!C463_HARD.has(w.r)) continue;
        if (c479VenueAddress(w)) { C479_N.n++; console.warn(`  ok contact-shape ${w.r} (hook c479): ${w.f}:${w.l} label=${w.lb} fp=${w.fp} -- a public venue's own address under its venue line, not a failure`); continue; }
        if (!c463Hard(w)) { excused++; continue; }
        hard++;
        fail(`contact-shape ${w.r} (hook c463: a hard failure): a labelled contact field serves unwithheld in ${w.f}:${w.l} label=${w.lb} len=${w.n} fp=${w.fp} -- withhold the value behind [detail withheld] in a wave (CURATION #privacy-redaction), or, if it is not a contact detail, add a receipted page-scoped C463_EXCLUDE entry`);
      }
      console.warn(`privacy-check: contact-shape: ${hard} hard failure(s) (rules G and A, hook c463), ${excused} page-scoped exclusion(s); rules D and C stay warn-only`);
      console.warn(`privacy-check: contact-shape: ${C479_N.n} labelled address(es) passed as a public venue's own address under its venue line (hook c479, D748)`);
    }

    // ---------- 5. PUBLISH SHAPE (lane PUBFIX1): rules H, J and K, each a HARD failure ------------------
    // Their own channel and their own bound (see PF_ON above), so neither pass can swallow the other's
    // lines. The failure line is term-free, exactly as hook c463's is.
    if (PF_ON) {
      const pwarns = [];
      for (const r of results) if (r.p && r.p.length) for (const w of r.p) pwarns.push(w);
      // lane PUBNAME2 (PUBNAMEV1's D4): rule M is report-only, so it is NOT counted in the hard line's
      // total, its file count or its by-rule list -- a reader was being told M's 1,400-odd report rows
      // were hard failures. M's own count stands on the REPORT-ONLY line below.
      const pwarnsHard = pwarns.filter((w) => w.r !== "M");
      const byRule = new Map();
      for (const w of pwarnsHard) byRule.set(w.r, (byRule.get(w.r) || 0) + 1);
      let phard = 0, pexcused = 0, pstanding = 0;
      const pstandRule = new Map(), pstandWings = new Set(), pstandFiles = new Set();
      let preport = 0;
      const preportRule = new Map();
      for (const w of pwarns) {
        if (pfExcused(w)) {
          pexcused++;
          // OWNSITE1 round 5: ONE LINE for every item a WING row clears, so a batch's log shows
          // what was cleared and on which read. A page row prints nothing new, exactly as today.
          if (w.ownScope) console.log(`privacy-check: publish-shape J cleared by a WING-SCOPED receipt (OWNSITE1, D1044): scope=${w.ownScope} fp=${w.fp} token-fp=${w.tfp} page=${w.f}:${w.l}`);
          continue;
        }
        // lane PUBNAME1: rule M is a REPORT ROW and never a red, changed file or not; and rule K reports
        // when the register rules K joins on did not load. Both go to the sweep list, like a standing item.
        if (w.r === "M" || (w.r === "K" && !PF_KNOWN_OK.ok)) {
          preport++;
          preportRule.set(w.r, (preportRule.get(w.r) || 0) + 1);
          PF_STANDING.push([w.r, w.f, w.l, w.lb, w.n, w.fp]);
          continue;
        }
        // PUBRED1: a STANDING served document -- one this cycle neither adds nor changes -- is counted
        // and listed, never failed. Nothing this gate can do publishes it anew, and nothing a wave of
        // this window carries can withhold it; it is a sweep of its own. The delta is still hard.
        if (PF_CHANGED && (!PF_CHANGED.has(w.f) || pfStandsAtHead(w))) {
          pstanding++;
          pstandRule.set(w.r, (pstandRule.get(w.r) || 0) + 1);
          pstandFiles.add(w.f);
          const seg = w.f.split("/");
          if (seg[0] === "promotions" && seg[1]) pstandWings.add(seg[1]);
          PF_STANDING.push([w.r, w.f, w.l, w.lb, w.n, w.fp]);
          continue;
        }
        phard++;
        fail(`publish-shape ${w.r} (lane PUBFIX1: a hard failure): ${PF_WHAT[w.r]} serves unwithheld in ${w.f}:${w.l} shape=${w.lb} len=${w.n} fp=${w.fp} -- withhold it in a wave (CURATION #privacy-redaction: a detail behind [detail withheld], a name behind [name withheld] or a First L. span), or, if it is not one, add a receipted page-scoped PF_EXCLUDE entry`);
      }
      console.warn(`privacy-check: publish-shape: ${phard} hard failure(s) on ${new Set(pwarnsHard.map((w) => w.f)).size} file(s) (rules H, J, K, lane PUBFIX1), ${pexcused} page-scoped exclusion(s)${byRule.size ? `; by rule: ${["H", "J", "K"].filter((k) => byRule.has(k)).map((k) => `${k}=${byRule.get(k)}`).join(" ")} — (H) unlabelled e-mail, (J) personal home-page path, (K) full name on a credit or staff-label line` : ""}`);
      // lane PUBJROUTE4: the filed page-scoped rule-J rows' own state, counts only. Silent when no
      // register stands (then this file's output is byte-identical to its base), loud when one is
      // unreadable, carries a row this gate refused to honour, or names a line this gate would not
      // clear (two or more rule-J addresses on it).
      // OWNSITE1 round 5: the wing rows' own line, counts only, the malformed ones included.
      // Silent when the register carries none, so a run with no wing row is byte-identical to base.
      if (PF_FILED_WN.rows) {
        console.warn(`privacy-check: publish-shape WING-SCOPED receipts (OWNSITE1, D1044): ${PF_FILED_WN.ok} row(s) read, ${PF_FILED_WN.bad} IGNORED as malformed (scope form, class, shape label, value length, either fingerprint or the token length), ${PF_FILED_WN.offered} offered against an item, ${PF_FILED_WN.honoured} honoured, ${PF_FILED_WN.notoken} refused because the line's own address token is not the token that was read (a line that reads two ways has none), ${PF_FILED_WN.multi} refused because the line carries two or more rule-J addresses`);
      }
      if (PF_FILED_N.rows || (PF_FILED_N.why && PF_FILED_N.why !== "absent")) {
        console.warn(`privacy-check: publish-shape receipts (lane PUBJROUTE4): ${PF_FILED_N.ok} filed page-scoped rule-J row(s) read, ${PF_FILED_N.bad} refused as malformed, ${PF_FILED_N.multi} not honoured (two or more rule-J addresses on the line)` + (PF_FILED_N.why ? ` -- the register is ${PF_FILED_N.why}, so every item stays hard` : ""));
      }
      if (preport) {
        console.warn(`privacy-check: publish-shape REPORT-ONLY (lane PUBNAME1): ${preport} item(s)` +
          `${preportRule.size ? `; by rule: ${["K", "M"].filter((k) => preportRule.has(k)).map((k) => `${k}=${preportRule.get(k)}`).join(" ")}` : ""}` +
          ` — rule M (an out-of-character attribution or handler name in prose) never fails a run: it is a reading sweep, in the list named below`);
      }
      // ---- lane JLAND1: the land-time answer, term-free, for the land-check that called this run.
      // One row per HARD item (the six fields the failure line carries, no value) and one summary
      // line the caller must see: a run that crashed prints none, and the law then refuses to judge.
      if (waveFiles) {
        for (const w of pwarns) {
          if (pfExcused(w)) continue;
          if (w.r === "M" || (w.r === "K" && !PF_KNOWN_OK.ok)) continue;
          if (PF_CHANGED && (!PF_CHANGED.has(w.f) || pfStandsAtHead(w))) continue;
          // lane PUBK1 (addendum 3 X1): a rule-K item row carries its LINE fingerprint as an eighth
          // field, which is what the filing tool takes a receipt's line from (it computes nothing from a
          // page itself). Every other rule's row is exactly as base, and the land-check reads fields 1-6
          // only, so no reader of this line moves.
          console.log(`PUBLISH-SHAPE-WAVE-ITEM\t${w.r}\t${w.f}\t${w.l}\t${w.lb}\t${w.n}\t${w.fp}` +
            (w.r === "K" ? `\t${w.lfp || ""}` : ""));
        }
        console.log(`PUBLISH-SHAPE-WAVE: hard=${phard} standing=${pstanding} excluded=${pexcused} report=${preport} pages=${waveFiles.size}`);
        // lane PUBK1 (addendum 2 T2 (d)): the K receipts this run honoured, in counts and nothing else.
        // Printed on every land-time run, 0 and all, so a reader can see that a page was cleared by a
        // receipt a person filed and not by a rule the checker invented.
        // OWNSITE1 round 5: the wing rows' land-time line, counts only, beside the rule-K one. The
        // PUBLISH-SHAPE-WAVE: summary keeps its exact shape, so land-check.py's reader is unmoved.
        console.log(`PUBLISH-SHAPE-WAVE-WINGRECEIPTS: read=${PF_FILED_WN.ok} malformed=${PF_FILED_WN.bad} offered=${PF_FILED_WN.offered} ` +
          `honoured=${PF_FILED_WN.honoured} refused-other-token=${PF_FILED_WN.notoken} refused-two-addresses=${PF_FILED_WN.multi}`);
        console.log(`PUBLISH-SHAPE-WAVE-KRECEIPTS: filed=${PF_KRCPT.filed} offered=${PF_KRCPT.offered} ` +
          `honoured=${PF_KRCPT.honoured} refused-no-record=${PF_KRCPT.norecord} malformed=${PF_KRCPT.malformed} ` +
          `over-count=${PF_KRCPT.overcount} no-count-read-as-one=${PF_KRCPT.nocount}` +
          (PF_KRCPT.why ? ` (the record register could not be read: ${PF_KRCPT.why}; nothing honoured)` : ""));
      }
      // lane PUBK1: on a GATE run nothing of this is printed unless a K receipt was actually offered
      // against an item, so a gate run with no K receipt in the register is byte-identical to base.
      if (!waveFiles && (PF_KRCPT.offered || PF_KRCPT.malformed)) {
        console.log(`privacy-check: publish-shape rule K receipts (lane PUBK1): offered=${PF_KRCPT.offered} ` +
          `honoured=${PF_KRCPT.honoured} refused-no-record=${PF_KRCPT.norecord} malformed=${PF_KRCPT.malformed} ` +
          `over-count=${PF_KRCPT.overcount} no-count-read-as-one=${PF_KRCPT.nocount}`);
      }
      // lane KSTAND1: the rule-K HEAD arm's own counts, and nothing else. Silent where it was never
      // offered an item, so a run with no changed served document carrying a K item is byte-identical
      // to base. No page and no value: counts only.
      if (PF_KSTAND.offered || PF_KSTAND.receipted || PF_KSTAND.nolfp) {
        console.warn(`privacy-check: publish-shape rule K STANDS-AT-HEAD (lane KSTAND1): ${PF_KSTAND.offered} item(s) whose value AND line both stand under rule K in that very file at HEAD, ${PF_KSTAND.honoured} read as standing, ${PF_KSTAND.overcount} refused because the working tree carries that line more often than HEAD does, ${PF_KSTAND.receipted} left to a filed rule-K receipt for that very line (and its own count), ${PF_KSTAND.nolfp} refused for want of a legible line fingerprint, ${PF_KSTAND.notplain} refused because no reader of that page at HEAD could have seen the credit (scripts/plain-text-node.py, html5lib: ${PF_PLAIN.asked} asked, ${PF_PLAIN.plain} plain, ${PF_PLAIN.notplain} not plain, ${PF_PLAIN.error} unanswerable and so hard, ${PF_PLAIN.ms} ms in all${PF_PLAIN.why.size ? `; reasons: ${[...PF_PLAIN.why].sort((x, y) => y[1] - x[1]).slice(0, 6).map(([k, v]) => `${v}x ${k}`).join(', ')}` : ''})`);
      }
      if (pstanding) {
        console.warn(`privacy-check: publish-shape STANDING (lane PUBRED1): ${pstanding} item(s) on ${pstandFiles.size} served document(s) across ${pstandWings.size} wing(s) this cycle neither adds nor changes, or that already stand unwithheld in a changed file at HEAD (lane RED956 for rule J, lane KSTAND1 for rule K)${pstandRule.size ? `; by rule: ${["H", "J", "K", "M"].filter((k) => pstandRule.has(k)).map((k) => `${k}=${pstandRule.get(k)}`).join(" ")}` : ""} — reported, not failed: they are a withholding sweep of their own, in the list named below, and no window can answer them`);
      }
    }
    if (CS_CENSUS) {
      const t = new Map();
      for (const r of results) if (r.cs) for (const k of Object.keys(r.cs)) t.set(k, (t.get(k) || 0) + r.cs[k]);
      if (t.size) console.warn(`  contact-shape: the (B) allowlist suppressed ${[...t.values()].reduce((a, b) => a + b, 0)}: ${[...t.keys()].sort().map((k) => `${k}=${t.get(k)}`).join(" ")}`);
    }
  }

  // ---------- the full in-character list, term-free (hook c225-ooc-credit-nearmiss) ---------------------------------------
  // Written to $SCRATCH_ROOT (exported by scripts/ops/_common.sh to the gate), else $WORKSHOP_ROOT/ops-scratch, else the
  // historical <museum>/../archive/ops-scratch; never inside the museum tree (everything there is gated and published). Skipped
  // with a note when no such directory exists (a worktree, a clone). A failure to write never changes the verdict.
  {
    const { writeFileSync: c225Write, renameSync: c225Rename } = await import("node:fs");
    const env = process.env;
    const dir = env.SCRATCH_ROOT || (env.WORKSHOP_ROOT ? join(env.WORKSHOP_ROOT, "ops-scratch") : join(SCRIPT_ROOT, "..", "archive", "ops-scratch"));
    const absDir = resolve(dir);
    if (absDir === SCRIPT_ROOT || absDir.startsWith(SCRIPT_ROOT + "/") || !existsSync(absDir)) {
      console.log(`PRIVACY-INFO-LIST: ${infoRows.length} in-character ledgered-name hit(s); not written (no workshop scratch directory outside the museum tree)`);
    } else {
      const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
      const out = join(absDir, `privacy-info-${stamp}.tsv`);
      const key = (r) => `${r[0]}\t${r[1]}\t${String(r[2]).padStart(9, "0")}\t${String(r[4]).padStart(9, "0")}`;
      const rows = infoRows.slice().sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0));
      try {
        c225Write(out + ".tmp", "#scope\tpage\tline\tledger\trow\tfp\tclass\tlen\n" + rows.map((r) => r.join("\t")).join("\n") + (rows.length ? "\n" : ""));
        c225Rename(out + ".tmp", out);
        console.log(`PRIVACY-INFO-LIST: ${rows.length} in-character ledgered-name hit(s) (global + scoped, uncapped), term-free, in ${out}`);
      } catch (e) {
        console.log(`PRIVACY-INFO-LIST: ${rows.length} in-character ledgered-name hit(s); the list could not be written (${e.code || e.name})`);
      }
    }
  }
  // ---------- PUBRED1: THE PUBLISH-SHAPE SWEEP LIST, a report and not a red ------------------------
  // The standing publish-shape items, term-free and uncapped, written exactly where the privacy-info
  // sidecar is written and under the same refusal: never inside the museum tree, and a failure to
  // write never changes the verdict. One row per item: rule, page, line, shape label, value length and
  // the value's own fingerprint -- the same six fields the failure line carries, and no value.
  if (PF_STANDING.length && !waveFiles) {
    const { writeFileSync: pfWrite, renameSync: pfRename } = await import("node:fs");
    const env = process.env;
    const dir = env.SCRATCH_ROOT || (env.WORKSHOP_ROOT ? join(env.WORKSHOP_ROOT, "ops-scratch") : join(SCRIPT_ROOT, "..", "archive", "ops-scratch"));
    const absDir = resolve(dir);
    if (absDir === SCRIPT_ROOT || absDir.startsWith(SCRIPT_ROOT + "/") || !existsSync(absDir)) {
      console.log(`PUBLISH-SHAPE-SWEEP: ${PF_STANDING.length} standing item(s); not written (no workshop scratch directory outside the museum tree)`);
    } else {
      const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
      const out = join(absDir, `publish-shape-sweep-${stamp}.tsv`);
      const key = (r) => `${r[0]}\t${r[1]}\t${String(r[2]).padStart(9, "0")}`;
      const rows = PF_STANDING.slice().sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0));
      try {
        pfWrite(out + ".tmp", "#rule\tpage\tline\tshape\tlen\tfp\n" + rows.map((r) => r.join("\t")).join("\n") + "\n");
        pfRename(out + ".tmp", out);
        console.log(`PUBLISH-SHAPE-SWEEP: ${rows.length} standing publish-shape item(s), term-free, in ${out} — an owned withholding sweep, not this window's work`);
      } catch (e) {
        console.log(`PUBLISH-SHAPE-SWEEP: ${rows.length} standing item(s); the list could not be written (${e.code || e.name})`);
      }
    }
  }
  // ---------- verdict -------------------------------------------------------
  // ---- lane JLAND1: the land-time answer for EVERY check this run made, term-free. A caller
  // that does not see the WAVE-CHECK: line did not get a verdict and must refuse to judge the
  // wave -- a run it cannot make is a refusal, never a pass.
  if (waveFiles) {
    for (const [k, n] of [...PF_WAVE_FAILCLASS].sort()) console.log(`WAVE-CHECK-FAIL-CLASS\t${k}\t${n}`);
    console.log(`WAVE-CHECK: failures=${failures} pages=${waveFiles.size} denyrows=${denyGlobal.length + denyScoped.length} allowscopes=${allowScoped.length}`);
  }
  if (failures) {
    console.error(`privacy-check: RED — ${failures} failure(s).`);
    process.exit(1);
  }
  if (disclosureWarns) console.error(`privacy-check: ${disclosureWarns} disclosure warning(s) — legacy debt, not blocking until STRICT_DISCLOSURE=1.`);
  // infoCount now covers two INFO classes: in-character ledgered-name hits (the context rule)
  // and memorial-exemption suppressions (MEMORIAL-EXEMPTION-01). Neither fails; the line says so.
  if (infoCount) console.log(`privacy-check: ${infoCount} INFO line(s), none failed — in-character ledgered-name hits (card/roleplay/rp context rule, LANE-RULES.md rule 6) and ${memorialSuppressed.length} memorial-exemption suppression(s) (CURATION #privacy v74).`);
  const fragNote = fragmentLoaded ? `, incl. fragment ${basename(fragmentPath)}` : "";
  const memNote = memorialNames.size
    ? `; memorial exemption: ${memorialNames.size} registered name form(s), ${memorialSuppressed.length} deny row(s) suppressed`
    : `; memorial exemption: EMPTY (data/memorials.json unreadable — every ledger row stands)`;
  console.log(`privacy-check: OK — ${denyGlobal.length} global + ${denyScoped.length} scoped deny terms (${denyGlobal.filter(isJoinedRow).length} takedown rows also in joined forms) (${allowScoped.length} scoped allow carve-outs)${fragNote} across ${fileList.length} files; ${servedDocs.length} served docs header/disclosure-checked${memNote}.`);
  // ---------- hook c752: the manifest, written ONLY after a green verdict ---------------------------------------------
  // The failing paths above all exit before this line, so a RED run records nothing and the next run is a full one: a
  // manifest never describes a tree that failed. The write is atomic (tmp + rename), and a failure to write never
  // changes the verdict -- it costs the next run its shortcut and says so.
  if (c752ManPath && !onlyFiles && !waveFiles) {
    try {
      const { writeFileSync: c752W, renameSync: c752R } = await import("node:fs");
      const files = {};
      for (let i = 0; i < fileList.length; i++) files[fileList[i]] = [c752FileSha(fileList[i]) || "", c752Clean(results[i]) ? 1 : 0];
      const out = { schema: c752Schema, root: resolve(SCRIPT_ROOT), code: c752Code, at: c752Now, rows: [...c752Keys().keys()], files };
      c752W(c752ManPath + ".tmp", JSON.stringify(out));
      c752R(c752ManPath + ".tmp", c752ManPath);
      console.log(`privacy-check: scan manifest refreshed (hook c752): ${fileList.length} file(s), ${out.rows.length} ledger row key(s) — the next run checks only what changed.`);
    } catch (e) {
      console.log(`privacy-check: the scan manifest could not be written (${(e && (e.code || e.message)) || "error"}); the next run is a full one.`);
    }
  }
}
