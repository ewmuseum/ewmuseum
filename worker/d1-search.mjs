/**
 * THE E-WRESTLING MUSEUM — the D1 text search's pure half (lane SEARCHD1, 2026-11-29; STAGED, NOT DEPLOYED).
 *
 * The replacement for search.mjs's AI-Search-shaped half: the same query language (parseTextQuery stays in
 * search.mjs and is shared), the same JSON row shape the search page already reads
 * ({ page, title, wing, doc_class, snippet }), and the same two metadata filters (wing, doc_class) — but the
 * backend is one SQL statement against a D1 database with an FTS5 index, not a vector store.
 *
 * No I/O here: the MATCH expression, the one statement, and the row shaping, so a test runs them without a
 * Worker runtime. Everything that touches the database is in index.mjs.
 *
 * 2026-11-30, lane SEARCHFIX1: the statement is now TWO STAGES -- rank and cut inside the FTS5 index, then
 * read `pages` and call snippet() only for the rows that survived the cut -- and the wing / doc_class filters
 * are index-only EXISTS tests. The first shape evaluated the join and the snippet for every matching part row
 * before LIMIT cut, so a common word read the whole stored text of tens of thousands of parts and D1 answered
 * `D1 DB is overloaded` / `exceeded its CPU time limit` (code 7429), which /api/search turned into
 * 502 {"error":"unavailable"} for wrestling, world, tag and heavyweight. The rows, their order and their
 * snippets are unchanged: see d1SearchStatement's own note for the numbers.
 *
 * PARTS. D1 limits a statement to 100 KB and a row to 2 MB, so a page whose text is longer than
 * d1-search-sync.py's PART_BYTES is stored as several rows keyed (page, part) -- 7,814 of 104,540 pages
 * (7.5%) today, 119,310 rows in all, the longest page in 25 parts. The statement below therefore ranks PARTS and collapses them to one row per page with a
 * row_number() window, so the JSON the search page reads is unchanged: one result per page, best part's
 * snippet, still in bm25 order.
 *
 * THE RANKING. bm25(pages_fts, 10.0, 1.0): the title column weighted ten times the body, which is the SQL form
 * of what search.mjs did with SEARCH_TITLE_NUDGE on top of the backend's own score. bm25 is negative, best
 * first, so ORDER BY is plain ascending. The snippet comes from FTS5's own snippet() over the body column,
 * which places the passage on the matched terms exactly as snippetOf() did by hand.
 *
 * KEYWORD SEMANTICS. The AI Search instance ran keyword_match_mode 'or'; the MATCH expression keeps that:
 * every token is OR-ed, so a page matching one word of five still answers, and bm25 ranks the page that holds
 * more of them first. A "quoted phrase" stays a phrase.
 */

export const D1_SNIPPET_TOKENS = 40;   // snippet()'s own limit is 64; 40 tokens ~ the 280 characters search.mjs showed
export const D1_TITLE_WEIGHT = 10.0;   // bm25 column weights: (title, body)
export const D1_BODY_WEIGHT = 1.0;

/** An FTS5 string literal: double every embedded quote. */
function lit(s) {
  return '"' + String(s).replace(/"/g, '""') + '"';
}

/**
 * The FTS5 MATCH expression for a parsed query, or "" when nothing is searchable.
 * Tokens are quoted string literals, so an FTS5 operator word (AND, OR, NOT, NEAR) or a bare `*`, `^`, `:`
 * or `-` can never be read as syntax. Pure.
 */
export function matchExprOf(parsed) {
  const raw = String((parsed && parsed.text) || "");
  const parts = [];
  for (const m of raw.matchAll(/"[^"]*"|\S+/g)) {
    const t = m[0];
    // an unbalanced leading quote ("word, with no closing one) must not lose the word's last letter
    const inner = t[0] === '"' ? (t.length > 1 && t.endsWith('"') ? t.slice(1, -1) : t.slice(1)) : t;
    // keep only what the unicode61 tokenizer would index; a token of punctuation alone matches nothing
    const words = inner.match(/[\p{L}\p{N}']+/gu) || [];
    if (!words.length) continue;
    parts.push(lit(words.join(" ")));
  }
  return parts.join(" OR ");
}

/**
 * The one statement every D1 search runs, with its bound parameters. `pages` holds one row per served
 * document page; `pages_fts` is the FTS5 index over (title, body) with content='pages'. Pure.
 */
export function d1SearchStatement(parsed, pages = 10, { snippetTokens = D1_SNIPPET_TOKENS } = {}) {
  const match = matchExprOf(parsed);
  if (!match) return null;
  const f = (parsed && parsed.filters) || {};
  // THE FILTERS, index-only (lane SEARCHFIX1, 2026-11-30). `JOIN pages p ... AND p.wing = ?` made SQLite read
  // the whole `pages` ROW -- body and all -- for every match before it could test the filter. An EXISTS
  // against the wing / doc_class index answers the same question from the index alone: the plan reads
  // "SEARCH w EXISTS USING COVERING INDEX pages_wing (wing=? AND rowid=?)", no table page touched. Measured on
  // the real database, warm: `wing:pcw wrestling` 1,016 ms -> 29 ms, `class:rp wrestling` 356 ms -> 54 ms.
  // The filters stay INSIDE the ranking, before the cut, so a filtered query can never be starved by rows
  // that the filter would have dropped.
  const inWhere = [];
  const params = [match];
  if (typeof f.wing === "string" && f.wing) {
    inWhere.push("EXISTS (SELECT 1 FROM pages w WHERE w.wing = ? AND w.id = pages_fts.rowid)");
    params.push(f.wing);
  }
  if (typeof f.doc_class === "string" && f.doc_class) {
    inWhere.push("EXISTS (SELECT 1 FROM pages c WHERE c.doc_class = ? AND c.id = pages_fts.rowid)");
    params.push(f.doc_class);
  }
  // LIMIT is bound, so it must be a whole number: ?n=2.5 bound 7.5 and D1 answered 502. Floor, then clamp.
  const want = Math.max(1, Math.min(50, Math.floor(Number(pages)) || 1));
  // A page over PART_BYTES is stored as several part rows (see d1-search-sync.py's parts()), so the ranked
  // rows are PARTS. The inner query ranks parts; row_number() keeps each page's best-ranked part only; the
  // outer query returns one row per page, still in bm25 order. The inner LIMIT is wider than the outer so
  // that collapsing a few split pages cannot starve the answer. Measured on the full local index: the 25
  // known-item questions score hit@1 19/25 and hit@10 22/25 in this shape, against 18 and 21 when every
  // page was one row -- splitting shortens the matched document, which bm25 rewards.
  const inner = Math.max(want, Math.min(200, want * 4 + 20));
  //
  // TWO STAGES, AND WHY (lane SEARCHFIX1, 2026-11-30; the 502s of 2026-11-30 07:2x).
  // The first shape of this statement joined `pages` and called snippet() in the SAME select that MATCHed,
  // with `ORDER BY r LIMIT n` outside it. SQLite's plan for that was
  //     SCAN pages_fts VIRTUAL TABLE INDEX 0:M2 / SEARCH p USING INTEGER PRIMARY KEY (rowid=?)
  //     USE TEMP B-TREE FOR ORDER BY
  // -- the join and the snippet were evaluated for EVERY matching part row and pushed into the sorter, and
  // only then did LIMIT cut. For `wrestling` (77,381 matching part rows) that read 232,540 rows, among them
  // the full stored text of 77,381 parts, so D1 answered either in seconds or not at all: the Worker's
  // D1 call came back `D1 DB is overloaded. Too many resources consumed within a 10 second window` /
  // `D1 DB exceeded its CPU time limit and was reset` (both code 7429), index.mjs caught it, and /api/search
  // answered 502 {"error":"unavailable"} for exactly the commonest words.
  // So: RANK AND CUT INSIDE THE INDEX FIRST. The `sel` CTE touches nothing but the FTS5 index (bm25 needs the
  // doclist and the docsizes, not the text) and is MATERIALIZED, so it cannot be inlined back into the join.
  // Only then are `pages` and snippet() reached, and only for the `inner` rows that survived the cut -- the
  // two CROSS JOINs pin that order, which a plain JOIN did not (the planner put pages_fts back on the outside
  // and the cost came straight back). The second `pages_fts MATCH ?` is the same expression as the first:
  // snippet() must have a match to place the passage on, and the rowid equality keeps it a point lookup
  // (plan: SCAN sel / pages_fts VIRTUAL TABLE INDEX 0:=M2 / SEARCH p USING INTEGER PRIMARY KEY (rowid=?)).
  // The ranking, the cut and the collapse are unchanged, so the rows and their order are unchanged too
  // (proved row for row over 54 queries, 0 differences).
  // Measured on the real database: `wrestling` 3,485 ms -> 76 ms, `world` 1,216 -> 59, `tag` 492 -> 47,
  // `heavyweight` 230 -> 26, `champion` 391 -> 58, rows_read 232,540 -> 155,399 on the worst of them.
  params.push(inner, match, want);
  const sql =
    "WITH sel AS MATERIALIZED (" +
      "SELECT rowid AS rid," +
      ` bm25(pages_fts, ${D1_TITLE_WEIGHT}, ${D1_BODY_WEIGHT}) AS r` +
      " FROM pages_fts WHERE pages_fts MATCH ?" +
      (inWhere.length ? " AND " + inWhere.join(" AND ") : "") +
      " ORDER BY r LIMIT ?" +
    ") " +
    "SELECT page, title, wing, doc_class, snippet FROM (" +
      "SELECT q.page AS page, q.title AS title, q.wing AS wing, q.doc_class AS doc_class," +
      " q.snippet AS snippet, q.r AS r," +
      " row_number() OVER (PARTITION BY q.page ORDER BY q.r) AS rn FROM (" +
        "SELECT p.page AS page, p.title AS title, p.wing AS wing, p.doc_class AS doc_class," +
        ` snippet(pages_fts, 1, '', '', '…', ${Number(snippetTokens) | 0}) AS snippet,` +
        " sel.r AS r" +
        " FROM sel CROSS JOIN pages_fts ON pages_fts.rowid = sel.rid" +
        " CROSS JOIN pages p ON p.id = sel.rid" +
        " WHERE pages_fts MATCH ?" +
      ") q" +
    ") WHERE rn = 1 ORDER BY r LIMIT ?";
  return { sql, params };
}

/** The same page-path guard the AI-Search half applied to a chunk's key/metadata. Pure. */
export function safePage(page) {
  const p = typeof page === "string" ? page : "";
  if (!/^\/promotions\/[^?#]+\.html$/.test(p) || p.includes("..") || p.includes("//")) return "";
  return p;
}

/**
 * D1 rows -> the rows the search page reads, unchanged in shape. The indexed body opens with "# <title>"
 * (the sync's own shape, shared with the AI Search ingest), so a snippet that starts at the top of the page
 * drops that line exactly as snippetOf() did. Pure.
 */
export function shapeD1Rows(rows, pages = 10) {
  const out = [];
  for (const r of rows || []) {
    const page = safePage(r && r.page);
    if (!page) continue;
    let snippet = String((r && r.snippet) || "").replace(/^#\s+[^\n]*\n+/, "").replace(/\s+/g, " ").trim();
    out.push({
      page,
      title: String((r && r.title) || "").slice(0, 200),
      wing: String((r && r.wing) || ""),
      doc_class: String((r && r.doc_class) || ""),
      snippet,
    });
    if (out.length >= pages) break;
  }
  return out;
}
