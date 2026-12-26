/**
 * THE MUSEUM — A LIVING PROJECT'S COMMUNITY LINK KINDS, in ONE table.
 *
 * hook c544 (lane LINKKINDS, 2026-10-30; CURATION.md v154 #living-wings, the D792 rider), EXTENDED 2026-12-25
 * (the coordinator's row of 2026-12-25 12:21 PST, carrying out the ruling of 2026-10-30: "A living federation's
 * wing links its home on any public platform (Instagram, X, Facebook, a Discord invite, a board) when the account
 * is the FEDERATION'S own; a person's account is never linked, a single post is no home").
 *
 * WHY THIS FILE EXISTS. The three kinds of 2026-10-30 were declared twice — once in
 * `scripts/registry-validate.mjs` (the check) and once in `scripts/stamp-promotion-headers.mjs` (the renderer) —
 * and a fourth kind would have had to be written into both by hand, with the label spelled the same in each or the
 * gate warning on every wing that carried it. The table now lives HERE, once, and both import it, the way both
 * already import `text-markers.mjs` and every shard-aware script imports `shard-lib.mjs`. Adding a platform is one
 * row of this file and nothing else.
 *
 * THE SHAPE OF A ROW:
 *   label   the platform's plain name for the thing linked — the label the registry row must carry (the check) and
 *           the text the wing prints under "Also at" (the renderer). One string, both places, by construction.
 *   says    the shape, in words, for the gate's own refusal message.
 *   shapes  [[host, /pathname/], ...] — host with no leading "www.", and a regular expression over the PATHNAME
 *           ALONE. The caller refuses a query, a fragment, a port and userinfo separately, so none of these
 *           expressions has to carry that: a shape here is the account's own address and nothing looser.
 *
 * THE TWO BARS EVERY SHAPE HOLDS, which is the whole of the 2026-12-25 ruling in machinery:
 *   A SINGLE POST IS NO HOME. Every expression matches the account's ROOT path and no deeper route: a post, a reel,
 *   a status, a video, a clip, a permalink and a story all carry a further segment (or a reserved first one) and
 *   are refused. This is why the Instagram row cannot be a bare "one segment" rule — `instagram.com/p/<id>` is one
 *   segment too, so `p`, `reel`, `tv` and `stories` are named and shut out. Each platform's reserved first segments
 *   are listed for the same reason.
 *   A PERSON'S ACCOUNT IS NEVER LINKED. No expression can tell a federation's handle from a person's, and none
 *   tries: that is a reading, made once per address, and it is held by c544's own clauses in registry-validate.mjs
 *   — the address must be carried by a `verified-alive` frontier row that THIS WING NAMES in
 *   `frontier_row`/`frontier_rows`, on a promotions row whose years run to "present". A handle nobody read into the
 *   frontier as this federation's own never reaches this table.
 *
 * NOTHING ELSE OF c544 MOVES: community links still ride a promotions row alone, still only a living wing's, still
 * need their own verified-alive address, and still render under "Also at" as the project's own community, linked,
 * not held.
 */

export const COMMUNITY_KINDS = new Map([
  // --- the three of 2026-10-30 (the D792 rider), unchanged, byte for byte ---------------------------------------
  ["discord-invite", { label: "Discord server", says: "https://discord.gg/<code> or https://discord.com/invite/<code>",
    shapes: [["discord.gg", /^\/[A-Za-z0-9-]+\/?$/], ["discord.com", /^\/invite\/[A-Za-z0-9-]+\/?$/]] }],
  ["youtube-channel", { label: "YouTube channel", says: "https://www.youtube.com/@<handle>, /channel/<id> or /c/<name>",
    shapes: [["youtube.com", /^\/(?:@[A-Za-z0-9._-]+|channel\/[A-Za-z0-9_-]+|c\/[A-Za-z0-9._-]+)\/?$/]] }],
  ["subreddit", { label: "Subreddit", says: "https://www.reddit.com/r/<name>/",
    shapes: [["reddit.com", /^\/r\/[A-Za-z0-9_]+\/?$/]] }],

  // --- the public platforms of 2026-12-25 ------------------------------------------------------------------------
  // Instagram: the account root only. "p", "reel", "reels", "tv" and "stories" are single-segment routes to ONE
  // POST, which is no home; the rest are Instagram's own furniture.
  ["instagram-account", { label: "Instagram account", says: "https://www.instagram.com/<handle>/",
    shapes: [["instagram.com", /^\/(?!(?:p|reel|reels|tv|stories|explore|accounts|direct|about|legal|developer)(?:\/|$))[A-Za-z0-9._]{1,30}\/?$/i]] }],
  // X, on both of its hosts: a handle is at most 15 of [A-Za-z0-9_], and `/<handle>/status/<id>` is a post, refused
  // by the single-segment rule.
  ["x-account", { label: "X account", says: "https://x.com/<handle> or https://twitter.com/<handle>",
    shapes: [["x.com", /^\/(?!(?:i|home|search|hashtag|intent|explore|notifications|messages|settings|share|status|login|signup|privacy|tos)(?:\/|$))[A-Za-z0-9_]{1,15}\/?$/i],
             ["twitter.com", /^\/(?!(?:i|home|search|hashtag|intent|explore|notifications|messages|settings|share|status|login|signup|privacy|tos)(?:\/|$))[A-Za-z0-9_]{1,15}\/?$/i]] }],
  // Facebook: a page at its own vanity path, a legacy /pages/<name>/<id>, or a GROUP'S OWN ROOT. A federation that
  // lives in a Facebook group has its home there and nowhere else (the frontier carries fourteen such rows), while
  // `/groups/<id>/permalink/<id>` is one post inside it and is refused by having a further segment. `profile.php`
  // reaches a person and carries a query besides, so it can never match.
  ["facebook-page", { label: "Facebook page", says: "https://www.facebook.com/<page>, /pages/<name>/<id> or /groups/<group>/",
    shapes: [["facebook.com", /^\/(?!(?:p|pg|photo|photo\.php|permalink\.php|story\.php|profile\.php|reel|reels|watch|events|marketplace|sharer|share|login|groups|pages|posts|media|video|videos|notes|help|about|policies|privacy|legal)(?:\/|$))[A-Za-z0-9.][A-Za-z0-9.-]{2,}\/?$/i],
             ["facebook.com", /^\/pages\/[A-Za-z0-9._-]+\/\d+\/?$/],
             ["facebook.com", /^\/groups\/[A-Za-z0-9._-]+\/?$/]] }],
  // TikTok: the "@" is part of the account's own address; `/@<handle>/video/<id>` is a post.
  ["tiktok-account", { label: "TikTok account", says: "https://www.tiktok.com/@<handle>",
    shapes: [["tiktok.com", /^\/@[A-Za-z0-9._]{1,24}\/?$/]] }],
  // Bluesky: a profile is a handle or a DID (hence the colon); `/profile/<handle>/post/<id>` is a post.
  ["bluesky-account", { label: "Bluesky account", says: "https://bsky.app/profile/<handle>",
    shapes: [["bsky.app", /^\/profile\/[A-Za-z0-9._:-]+\/?$/]] }],
  // Threads, on both of its hosts.
  ["threads-account", { label: "Threads account", says: "https://www.threads.com/@<handle> or https://www.threads.net/@<handle>",
    shapes: [["threads.com", /^\/@[A-Za-z0-9._]{1,30}\/?$/], ["threads.net", /^\/@[A-Za-z0-9._]{1,30}\/?$/]] }],
  // Twitch: the channel root. "videos", "clips" and "v" are single items, not the channel.
  ["twitch-channel", { label: "Twitch channel", says: "https://www.twitch.tv/<channel>",
    shapes: [["twitch.tv", /^\/(?!(?:directory|videos|video|v|clips|clip|collections|settings|subscriptions|downloads|p|team|teams|login|signup|privacy)(?:\/|$))[A-Za-z0-9_]{3,25}\/?$/i]] }],
  // Telegram, on both of its hosts: a public channel's username is 5-32 of [A-Za-z0-9_] and begins with a letter.
  // `t.me/+<hash>` and `t.me/joinchat/<hash>` are private invites, not a public home, and neither matches;
  // `t.me/<channel>/<id>` is one message.
  ["telegram-channel", { label: "Telegram channel", says: "https://t.me/<channel>",
    shapes: [["t.me", /^\/(?!(?:joinchat|s|c|addstickers|addtheme|proxy|socks|share|iv)(?:\/|$))[A-Za-z][A-Za-z0-9_]{4,31}\/?$/i],
             ["telegram.me", /^\/(?!(?:joinchat|s|c|addstickers|addtheme|proxy|socks|share|iv)(?:\/|$))[A-Za-z][A-Za-z0-9_]{4,31}\/?$/i]] }],
]);

/** kind -> the label the wing prints. The renderer's own view of the same table. */
export const COMMUNITY_LABELS = Object.fromEntries([...COMMUNITY_KINDS].map(([k, v]) => [k, v.label]));

/** every host any community kind may sit on, "www." already dropped. */
export const COMMUNITY_HOSTS = new Set([...COMMUNITY_KINDS.values()].flatMap((k) => k.shapes.map(([h]) => h)));
