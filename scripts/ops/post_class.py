"""post_class.py -- classify one forum post (D721, lane FORUMCLS, 2026-10-21).

A pure function of a post's parsed text (its served lines, or the parse's text) and its board/section name (and,
optionally, its thread title):

    classify(text, board="", title="", thread_card=False) -> (cls, reason)
    cls in {"card", "rp", "news", "rules", "staff", "roster"}
    classify_thread(posts, board="", title="") -> [(cls, reason), ...]   (classfix5 2026-10-27: one thread's posts, with
        their authors when known; a part of a card thread's show write-up -- the opening, an interview, the after-show --
        is a card without a lane override; threadcls 2026-11-02, hook c562: the turns of a play-by-post match thread are
        one class -- every turn is a card when a turn tells the match as a results card)

Conservative by design (the Janitor, D721: "fix at the source and re-file the landed ones"): a post is a CARD only when
it is a results post (a show told as it happened: matches with their outcomes, or a segment of a show write-up in a
results/reports section that narrates the show's ring) or a card for a dated show (a lineup of at least two matches,
"X vs Y", headed by the show's name or date, with no first-person promo body). Promos, challenges, backstage segments
written by one character, in-ring roleplay turns (IRP "combates" threads, practices) and anything uncertain stay "rp".
News, rules and staff/out-of-character posts get their own classes only when the section says so AND the text agrees.
A character's record page (a list of that character's past matches, each with its own date or result) is "roster"
(classfix4 2026-10-27).

Spanish, Portuguese and English boards. No I/O, no imports beyond re; deterministic. Run as a script with a file of
text and a board name to print the verdict:  python3 -B -I post_class.py <textfile> [board] [title]
"""
import re

_F = re.I | re.U

# ---- section (board) cues ---------------------------------------------------------------------------------------
SEC_RESULTS = re.compile(r"result|report|cr[oó]nica|recap|resumen", _F)
SEC_CARD = re.compile(r"cartelera|\bcard(s)?\b|\bline-?up|carteleras", _F)
SEC_SHOW = re.compile(r"\bshows?\b|\bppv|pay.per.view|\bevento|\bespecial|\braw\b|smack ?down|\bimpact\b|nitro|thunder|"
                      r"velocity|monday night|tuesday night|friday night|saturday night|night of|\bhouse show|dangerous|"
                      r"dinamite|demolition|massive attack|adrenaline|wrestshow|attitude", _F)
SEC_PROMO = re.compile(r"promo|reto|desaf[ií]o|challenge|backstage|interview|entrevista|storyline|feudo", _F)
# forumcls3 2026-11-03 (hook c582, board card forumcls-new-wing-blind): an English board named a roleplay board ("WAR XVII
# Roleplay Board", "RP Board") is a promo/roleplay board, as "Promos y Retos" is, when its name carries no show, card or
# results cue ("Shows and Roleplays", "Roleplaying and Results" keep their old reading). Its posts are one writer's promos:
# a tournament talked of ("the winner of War"), a past "three count" and a "ladies and gentlemen" no longer make a card
# (wave-ACC-WCF-P65-1102, The Princess Diaries chapter 3). It only moves a verdict toward rp, never to card.
SEC_RP = re.compile(r"role.?play|\brps?\b", _F)
SEC_IRP = re.compile(r"combate|\birp\b|\bring\b|pr[aá]ctica|practice|gimnasio|entrenamiento|training|luchas? de cartelera|"
                     r"\bmatches\b|\bluchas\b|dark match", _F)
SEC_NEWS = re.compile(r"noticia|\bnews\b|novedad|anuncio|announce|rumor|comunicado|\bprensa\b|top ?10|ranking", _F)
SEC_RULES = re.compile(r"regla|norma|\brules?\b|reglamento|manual|\bfaq\b|tutorial|gu[ií]a", _F)
SEC_STAFF = re.compile(r"\bstaff\b|administra|moderaci|\booc\b|off.?topic|registro|inscripci|\baltas?\b|\bbajas?\b|"
                       r"presentaci[oó]n|sugerencia|queja|papelera|bienvenid|ausencia|vacaciones|\bchat\b|offtopic", _F)

# ---- text cues ----------------------------------------------------------------------------------------------------
# a pin count or a decision: the strongest sign a match ended in this text. A count that runs on past 3 (1.2.3.4.5,
# a ring-out count, a run of punches) or "1,2,3 times" is not a pin (hook c437, 2026-10-21).
PIN = re.compile(r"(?<![\d.,])\b1\s*[,.\-…]+\s*2\s*[,.\-…]+\s*(?:y\s+|e\s+|and\s+)?3\b(?![\s.,\-…]*(?:\d|(?:veces|vees|vezes|times)\b))|\buno\s*[,.\-…]*\s*dos\s*[,.\-…]*\s*(?:y\s+)?tres\b|"
                 r"\bone\s*[,.\-…]*\s*two\s*[,.\-…]*\s*(?:and\s+)?three\b|\bum\s*[,.\-…]*\s*dois\s*[,.\-…]*\s*(?:e\s+)?tr[eê]s\b|"
                 r"cuenta\s+(?:de|hasta|los)\s+tres|conteo\s+de\s+tres|three.count|(?<![\d.,])1-2-3(?![\s.,\-…]*\d)|contagem\s+de\s+tr[eê]s", _F)
WINNER = re.compile(r"^\W*(?:ganador(?:a|es|as)?|winners?|vencedor(?:a|es)?|ganan|resultado)\b[^:\n]{0,40}[:\-–]|"
                    r"\b(?:y\s+(?:aun|aún|todav[ií]a)|and\s+still|e\s+ainda|y\s+(?:el\s+|la\s+)?nuev[oa]s?|and\s+new|e\s+nov[oa]s?)\s+"
                    r"(?:campe[oó]n|campeona|campeones|champions?|campe[aã]o|campe[aã]s)\b|"
                    r"\b(?:here\s+is|aqu[ií]\s+est[aá])\s+(?:your|su|tu)\s+ganador|"
                    r"^\W*ganador(?:a|es|as)?\s+(?:el|la|los|las)\s+[^:\n]{1,40}!", _F | re.M)
DECIDE = re.compile(r"\b(?:gana(?:n|dor)?|gan[oó]|vence|venci[oó]|derrota|derrot[oó]|wins?|defeats?|def\.|beats?|venceu|derrotou|"
                    r"ganhou|vence(?:m)?)\b[^\n]{0,80}\b(?:por|via|vía|by|com|pinfall|cuenta|sumisi[oó]n|submission|"
                    r"descalificaci[oó]n|disqualification|desqualifica[cç][aã]o|count.?out|cuenta\s+fuera|ko|nocaut|tap)\b\b|"
                    r"\b(?:venci[oó]|derrot[oó]|gan[oó]|venceu|derrotou|defeated|beat)\s+a?\s*[^\n]{1,40}?\s+(?:en|em|in)\s+\d+\s*(?:min|:)", _F)
BELL = re.compile(r"suena\s+la\s+campana|toca(?:n)?\s+la\s+campana|campana\s+suena|the\s+bell\s+rings|bell\s+rings|"
                  r"soa\s+o\s+gongo|toca\s+o\s+gongo|ding\s*ding|el\s+[aá]rbitro\s+(?:cuenta|da|pide|llama|levanta)|"
                  r"the\s+referee\s+(?:counts|calls|raises)|[aá]rbitro\s+(?:conta|levanta)|levanta\s+(?:el|la)\s+brazo", _F)
ANNOUNCE = re.compile(r"(?:la\s+)?siguiente\s+(?:lucha|combate|contienda)|pactad[oa]\s+a\s+una\s+ca[ií]da|"
                      r"following\s+(?:contest|match)|scheduled\s+for\s+one\s+fall|a\s+seguinte\s+luta|"
                      r"marcad[oa]\s+para\s+uma\s+queda|damas\s+y\s+caballeros|ladies\s+and\s+gentlemen|senhoras\s+e\s+senhores", _F)
ANNOUNCED = re.compile(r"\b(?:el|la|los|las|o|a|os|the|and\s+the|y\s+(?:el|la)|e\s+o|your)\s+(?:ganador(?:a|es|as)?|vencedor(?:a|es)?|winners?)\b"
                       r"(?:\s+(?:de|del|deste|desta|of|por|via|vía|is|es|é|y|e|and|this))|"
                       r"\b(?:ha|han)\s+ganado\s*(?:!|$|la\s+lucha|el\s+combate)|\bwins?!|\bse\s+lleva(?:n)?\s+la\s+victoria|\bvia\s+(?:pin|conteo|cuenta|rendici[oó]n|sumisi[oó]n)|"
                       r"\bv[ií]a\s+(?:pinfall|submission|dq)|\bconteo\s+de\s+(?:3|tres)\b|\bgana(?:n|dor)?\s+(?:la\s+lucha|el\s+combate|por\s+(?:pin|dq|descalif|sumisi|rendici|cuenta))|"
                       r"\bvit[oó]ria\s+(?:para|de)\b|\bmant[eé]m\s+o\s+t[ií]tulo", _F | re.M)
RINGACT = re.compile(r"\b(?:cubre|cobertura|cover|conteo|contagem|clothesline|suplex|dropkick|elimin\w+|lona|esquinero|esquina|cuerdas|"
                     r"cordas|ringue|turnbuckle|ropes|referee|[aá]rbitro|piledriver|spear|ddt|powerbomb|chokeslam|big\s+boot|"
                     r"superkick|leg\s*drop|neckbreaker|backbreaker|kickout|pin|tocado|rinde|safa-se)\b", _F)
ALTEND = re.compile(r"\bfinal\s*(?:1|2|uno|dos|alternativo|a|b)\b|\b(?:dos|2|two)\s+finales\b|\balternate\s+endings?\b", _F)
GANA_NAME = re.compile(r"\b[Gg]ana(?:n)?\s+(?:el\s+|la\s+)?[A-ZÁÉÍÓÚÑ][\w.'’]+[^\n]{0,40}?!")   # "y gana Craig Blake!!!" (case kept)
ROSTER = re.compile(r"^\W*(?:gimmick|finisher|finishers?|tema\s+de\s+entrada|entrance\s+(?:music|theme)|movimiento\s+final|"
                    r"apodo|peso|altura|procedencia|hometown|height|weight|nick|nombre)\s*:", _F | re.M)
MATCHHEAD = re.compile(r"^\W*(?:(?:primer[ao]?|segund[ao]|tercer[ao]?|cuart[ao]|quint[ao]|sext[ao]|s[eé]ptim[ao]|first|second|third|fourth|fifth)"
                       r"\s+(?:lucha|combate|match|luta|pelea|bout)|main\s+event|evento\s+(?:principal|estelar)|lucha\s+estelar|dark\s+match|"
                       r"pre-?main\s+event|(?:single|singles|tag\s+team|triple\s+threat|fatal\s+4|fatal\s+four|ladder|hardcore|normal)\s+match)\b|"
                       r"^\W*(?:vs\.?\s*)+$", _F | re.M)
VS = re.compile(r"^[^\n]{1,80}?\s(?:vs\.?|v/s|versus|contra)\s[^\n]{1,80}$", _F | re.M)
DATE = re.compile(r"\b\d{1,2}\s*(?:de\s+)?(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|sept?iembre|octubre|noviembre|"
                  r"diciembre|janeiro|fevereiro|mar[cç]o|maio|junho|julho|setembro|outubro|novembro|dezembro|january|february|"
                  r"march|april|may|june|july|august|september|october|november|december)\b|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b|"
                  r"\b(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|sept?iembre|octubre|noviembre|diciembre|january|"
                  r"february|march|april|june|july|august|september|october|november|december)\s+\d{1,2}\b", _F)
CARD_HEAD = re.compile(r"\bcartelera\b|\bcard\b|\bline-?up\b|\bpactad[oa]s?\b|\bconfirmad[oa]s?\b|\bmain\s+event\b|"
                       r"\bevento\s+principal\b|\bopen(?:ing)?\s+match\b|\blucha\s+(?:estelar|titular|por\s+el)|\bmatch\s+card\b", _F)
COMMENT = re.compile(r"^\W*([A-ZÁÉÍÓÚÑ][\w.'’]+(?:\s+[A-ZÁÉÍÓÚÑ\"'“][\w.'’\"”]+){0,3})\s*:\s", re.M)
FIRST = re.compile(r"\b(?:yo|m[ií]|me|mi|conmigo|eu|meu|minha|comigo|i|me|my|myself|i'm|i’m)\b", _F)
NEWS_TXT = re.compile(r"\bnoticia|\bnews\b|\bcomunicado|\bse\s+informa|\bconfirm(?:a|ado|ed)\b|\bfirma(?:do)?\b|\bsigned\b|"
                      r"\bse\s+anuncia|\bannounce|\bnovidade|\brumor", _F)
RULES_TXT = re.compile(r"\bregla|\bnorma|\brules?\b|\bprohibid|\bno\s+se\s+permit|\bdeber[aá]n?\b|\bmust\b|\bsanci[oó]n|"
                       r"\bstrike\b|\bpuntos?\b|\bm[ií]nimo\b|\bplazo\b|\bdeadline\b", _F)
STAFF_TXT = re.compile(r"\badmin|\bmoderador|\bstaff\b|\booc\b|\bforo\b|\bforum\b|\busuario|\bmember|\bposte[ae]|\binactiv|"
                       r"\bvacacion|\bausen|\bregistr", _F)


# postcls 2026-10-25 (hook c498): a decision told with its method is a result ("gana por pinfall", "via submission")
_C498_METHOD = re.compile(r"\b(?:pinfall|pin|sumisi[oó]n|submission|rendici[oó]n|descalificaci[oó]n|disqualification|dq|"
                          r"desqualifica[cç][aã]o|count.?out|cuenta\s+fuera|ko|nocaut|knockout|tap(?:\s*out)?)\b", _F)

# forumcls1 2026-11-05: the English noun form of ANNOUNCED's first branch said in talk ("the winner of", "the winners of this",
# "walk out the winner and"); a ring announcer's call ("your winner", "the winner is", "the winner by/via") is not in it, nor
# is the Spanish or Portuguese form ("el ganador de" names the winner of a category or a match in six served posts: those keep
# their reading). And a writing game named in a thread title (Survivor; "Survivor Series" is a show's name and never matches).
_NOUN_WIN = re.compile(r"\b(?:the|and\s+the)\s+winners?\s+(?:of|and|this)\b", _F | re.M)
_WGAME_TITLE = re.compile(r"\bsurvivor\b(?!\s*series)", _F)


def _n(rx, t):
    return len(rx.findall(t))


# classfix4 2026-10-27: a character's RECORD PAGE (a "Camerino"/locker-room sheet: the character's titles, a won-drawn-lost
# count and a list of past matches "X vs. Y - Show date - (V)") is no lineup: one name stands in most of its "X vs Y" lines and
# each line carries its own date or result. A show card's lines name different wrestlers and carry no per-line date or result.
_REC_SPLIT = re.compile(r"\s(?:vs\.?|v/s|versus|contra)\s", _F)
_REC_TAG = re.compile(r"\((?:v|d|w|l|e|nc|dq|win|loss|lost|draw|victoria|derrota|empate|vit[oó]ria|vitoria|ganada|perdida)\)\s*$|"
                      r"\b(?:19|20)\d\d\b|\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b", _F)


def _record(t):
    """-> (vs lines, share of them naming the most frequent wrestler, share carrying their own date or result)."""
    vsl = VS.findall(t)
    if not vsl:
        return 0, 0.0, 0.0
    seen = {}
    for l in vsl:
        sides = _REC_SPLIT.split(l)
        sides[-1] = re.split(r"\s[-–—]\s|\s\(", sides[-1])[0]
        names = set()
        for sd in sides:
            for nm in re.split(r"\s*(?:&|,|\by\b|\band\b|\be\b)\s*", re.sub(r"\((?:c|cc)\)", "", sd, flags=re.I)):
                nm = " ".join(nm.lower().strip(" .:-*[]").split())
                if len(nm) >= 3:
                    names.add(nm)
        for nm in names:
            seen[nm] = seen.get(nm, 0) + 1
    top = max(seen.values()) / len(vsl) if seen else 0.0
    tagged = sum(1 for l in vsl if _REC_TAG.search(l)) / len(vsl)
    return len(vsl), top, tagged


def features(text, board="", title=""):
    t = text if isinstance(text, str) else "\n".join(text)
    lines = [l for l in t.split("\n") if l.strip()]
    t2 = re.sub(r"\s*\n\s*", " ", t)                     # a pin count told one number per line
    words = max(1, len(t.split()))
    spk = COMMENT.findall(t)
    spk_n = {}
    for s in spk:
        spk_n[s] = spk_n.get(s, 0) + 1
    # classfix2 2026-10-24: an ending on a line in a character's own voice (first person, 3 words in 100 or more) is TOLD, not
    # a match on this show: "I beat their top guy via submission", "my match ... the referee counted the one, two, three"
    voiced = [l for l in t.split("\n") if _n(FIRST, l) >= 0.03 * len(l.split())]
    told = sum(_n(PIN, l) + _n(WINNER, l) + _n(ANNOUNCED, l) + _n(GANA_NAME, l) for l in voiced)
    told_decide = sum(_n(DECIDE, l) for l in voiced)
    return {
        "words": words, "lines": len(lines),
        "pin": _n(PIN, t2), "winner": _n(WINNER, t) + _n(ANNOUNCED, t) + _n(GANA_NAME, t), "ringact": _n(RINGACT, t),
        "altend": _n(ALTEND, t), "roster": _n(ROSTER, t), "decide": _n(DECIDE, t), "bell": _n(BELL, t),
        "announce": _n(ANNOUNCE, t), "vs": _n(VS, t), "matchhead": _n(MATCHHEAD, t), "date": _n(DATE, t), "cardhead": _n(CARD_HEAD, t),
        "speakers": len(spk_n), "speaker_lines": len(spk), "top_speaker_share": (max(spk_n.values()) / len(spk)) if spk else 0.0,
        "first_rate": _n(FIRST, t) / words, "told": told, "told_decide": told_decide,
        "sec_results": bool(SEC_RESULTS.search(board or "")) or bool(SEC_RESULTS.search(title or "")),
        "sec_card": bool(SEC_CARD.search(board or "")) or bool(re.search(r"\bcartelera\b|\bcard\b", title or "", _F)),
        "sec_show": bool(SEC_SHOW.search(board or "")),
        "sec_promo": bool(SEC_PROMO.search(board or "")) or bool(re.search(r"\bpromo\b|\breto\b|\bdesaf[ií]o\b", title or "", _F)) or \
            (bool(SEC_RP.search(board or "")) and not (SEC_SHOW.search(board or "") or SEC_CARD.search(board or "") or
                                                       SEC_RESULTS.search(board or ""))),
        "sec_irp": bool(SEC_IRP.search(board or "")),
        "sec_news": bool(SEC_NEWS.search(board or "")),
        "sec_rules": bool(SEC_RULES.search(board or "")),
        "sec_staff": bool(SEC_STAFF.search(board or "")),
        "news_txt": _n(NEWS_TXT, t), "rules_txt": _n(RULES_TXT, t), "staff_txt": _n(STAFF_TXT, t),
    }


def classify(text, board="", title="", thread_card=False):
    """-> (cls, reason). text: the post's parsed text (str, or a list of lines); board: its board/section name;
    title: its thread title (optional); thread_card: True when the caller knows the post continues the write-up of a show
    whose other posts in the same thread, by the same writer, are cards (classfix3 2026-10-24: the text alone cannot say it;
    default False = every earlier verdict unchanged)."""
    f = features(text, board, title)
    ended = f["pin"] + f["winner"]                      # a match ended in this text (count / decision / announced winner)
    narrated = f["bell"] + f["announce"]                # the ring is narrated (bell, referee, ring announcer)
    resultsy = f["sec_results"]
    promoish = f["sec_promo"] or f["sec_irp"]
    showy = (f["sec_show"] or f["sec_card"]) and not promoish
    staged = narrated + f["ringact"] // 4               # how much of the post is ring action
    # classfix2 2026-10-24: endings and decisions told in a character's voice do not count; a post with no live ring sign
    # (an ending or decision not told, a bell or referee, a match header, an "X vs Y" line) written in the first person is a
    # promo even on a results/reports board (The Experts' tournament promos): the board name alone does not make it a card
    # (a show whose ring is narrated -- a bell or referee, a match header, eight ring words -- keeps every ending it has)
    ring_live = f["bell"] + f["matchhead"] >= 1 or f["ringact"] >= 8
    ended_live = ended if ring_live else max(0, ended - f["told"])
    decide_live = f["decide"] if ring_live else max(0, f["decide"] - f["told_decide"])
    # (a thread TITLED "... Results" is the show's own write-up thread and keeps the old reading: 6CW's backstage segments)
    promo_voice = ended_live + decide_live + f["bell"] + f["matchhead"] + f["vs"] == 0 and f["first_rate"] >= 0.02 and \
        not SEC_RESULTS.search(title or "")

    # 0. not a post about the ring at all: a roster/registration template
    if f["roster"] >= 6:
        return "staff", f"staff: a roster or registration template ({f['roster']} field lines: gimmick, finisher, theme ...)"
    # classfix4 2026-10-27: a character's record page (five or more "X vs Y" lines, one wrestler in 60% or more of them, half or
    # more carrying their own date or result, no pin count, bell or referee, at most one match header) lists past results under
    # one character's sheet and tells no show of its own: the house serves it as "roster" (post 3943 of resefed-2015, packet 42;
    # the Aaron Frost profile of wave-ACC-WWX-P5-1026)
    _rec_n, _rec_top, _rec_tag = _record(text if isinstance(text, str) else "\n".join(text))
    if _rec_n >= 5 and _rec_top >= 0.6 and _rec_tag >= 0.5 and f["pin"] + f["bell"] == 0 and f["matchhead"] <= 1:
        return "roster", (f"roster: a character's record page ({_rec_n} past matches, one wrestler in {round(100 * _rec_top)}% of them, "
                          f"each with its own date or result), no show of its own")
    # classfix4 2026-10-27: a thread TITLED as results ("Analizando el resultado") on a promo/roleplay board, whose post tells no
    # match (no bell, referee or announcer, no match header, no "X vs Y" line, fewer than four ring words, at most one ending
    # mentioned in talk), is a scene about a result -- a role-played interview or segment -- not the show's write-up: the title
    # cue does not make it a results post (post 4771 of WLA, packet 19). A results/reports BOARD keeps its reading (6CW).
    if resultsy and not SEC_RESULTS.search(board or "") and (SEC_PROMO.search(board or "") or SEC_IRP.search(board or "")) and \
            f["bell"] + f["announce"] + f["matchhead"] + f["vs"] == 0 and f["ringact"] < 4 and ended <= 1:
        resultsy = False
    # forumcls1 2026-11-05 (board card forumcls-writing-game-results-1105; wave-PTCALL-005-1105 post 43323): a WRITING GAME's
    # results thread ("PTC Survivor Results #2... Talent Show!": a Survivor game's challenge, each team's entry written in
    # character) is no show write-up. When the thread title names the game (Survivor, never "Survivor Series"), no results/
    # reports BOARD says otherwise, and the post tells no match at all (no pin count, ending or decision, no bell, referee or
    # announcer, no match header, no "X vs Y" line, fewer than four ring words), the title's "Results" does not make it a
    # card: it is the characters' roleplay (GAVELS 2026-11-05 WRITING GAMES, D843: "a writing-game post written in character
    # by a character the museum holds serves with that character (an RP)"). It only moves a verdict toward rp, never to card.
    _f1_game = resultsy and bool(_WGAME_TITLE.search(title or "")) and not SEC_RESULTS.search(board or "") and \
        f["pin"] + f["winner"] + f["decide"] + f["bell"] + f["announce"] + f["matchhead"] + f["vs"] == 0 and f["ringact"] < 4
    if _f1_game:
        resultsy = False
    # a match drafted with alternate endings ("final 1 / final 2") decides nothing: the show post carries the result
    if f["altend"] >= 2 and not resultsy:
        return "rp", "rp: a match draft with alternate endings (no decided outcome); the show write-up carries the result"

    # 1. a results post: matches told with their outcomes
    # classfix3 2026-10-24: a decision told in a character's voice (a first-person promo that recaps a show) is no result: the
    # thread-title cue ("Cronicas...") never outweighs a first-person body with no live ring sign (post 108683, ESTWA29)
    if resultsy and not promo_voice and (ended or staged >= 1 or decide_live or (f["speakers"] >= 2 and f["top_speaker_share"] < 0.8)):
        return "card", (f"results: {ended} match ending(s) in a results/reports section" if ended else
                        "results: a segment of a show write-up (ring action or several voices) in a results/reports section")
    # classfix3 2026-10-24: a segment (interview, after-show) of a show write-up whose other posts in the thread are cards, in a
    # show/card section and not in the first person, is part of the card (posts 26350 ESCPW29, 62663 ESPWS27); needs thread_card
    # classfix5 2026-10-27: the same in a results/reports section (WLA's Reportajes: the fifth part of Thunder War 21, post 5265),
    # never on a promo/roleplay or matches board; classify_thread() below sets thread_card from the thread itself
    if thread_card and (showy or (resultsy and not promoish)) and f["first_rate"] < 0.03 and not f["sec_irp"]:
        return "card", "card: a segment of a card thread's show write-up (same thread, same writer), in a show section, not a first-person promo"
    # classfix 2026-10-23: an awards ceremony (announced winners, no pin, decision, bell, referee or ring action anywhere, no
    # "X vs Y" line) has no match to end; ringed = some sign a ring was told at all (an Elo Show's "el ganador de la categoria")
    ringed = f["pin"] + f["decide"] + narrated + f["ringact"] + f["vs"] + f["matchhead"] >= 1
    # postcls 2026-10-25 (hook c498): a card needs a match TOLD. An ending or decision phrase with no match told anywhere in
    # the post -- no pin count, no bell or referee, no match header, no "X vs Y" line, no result line ("Ganador: X", "and
    # still champion"), no decision by a method ("gana por pinfall", "via submission") and fewer than two ring words -- is a
    # promo's talk, not a result: a prediction ("el ganador de la lucha saldra de nosotros"), an announcer line quoted in a
    # promo, past wins told in conversation, a rap. Such a post ends no match, so the two show-section ending branches below
    # do not fire (results sections, lineups, news, rules and staff are judged as before). Post 21071 of wwe-yr-2009.
    _c498_t = text if isinstance(text, str) else "\n".join(text)
    _c498_how = sum(1 for _m in DECIDE.finditer(_c498_t) if _C498_METHOD.search(_m.group(0)))
    _c498_told = f["pin"] + f["bell"] + f["matchhead"] + f["vs"] + _n(WINNER, _c498_t) + _c498_how >= 1 or f["ringact"] >= 2
    if not _c498_told:
        ended_live = 0
    # ---- end postcls (hook c498)
    # forumcls1 2026-11-05 (board card forumcls-writing-game-results-1105; wave-PTCALL-038-1105, gw Crossfire 2004 War Games):
    # "the winner" said as a noun in talk ("the winner of the 2003 Awards Ceremony match" in a chat host's introduction, "who
    # is going to walk out the winner", "we will be the winners of this epic battle") ends no match. In a post that tells no
    # match by a strong sign -- no pin count, no bell or referee, no match header, no "X vs Y" line, no result line ("Ganador:
    # X", "and still champion"), no decision by a method, fewer than four ring words -- and on a board with no show or card
    # cue, those noun hits do not count toward the ending branches below (ten in-character team promos before a War Games
    # match: 3 noun hits, 3 ring words in 23,800 words). Every other ending sign is judged as before; a show or card board
    # (hook c582's negatives) and a results/reports section are judged as before.
    if ended_live and not showy and f["ringact"] < 4 and \
            f["pin"] + f["bell"] + f["matchhead"] + f["vs"] + _n(WINNER, _c498_t) + _c498_how == 0:
        _f1_noun = _n(_NOUN_WIN, _c498_t) if ring_live else \
            sum(_n(_NOUN_WIN, l) for l in _c498_t.split("\n") if _n(FIRST, l) < 0.03 * len(l.split()))
        ended_live = max(0, ended_live - _f1_noun)
    # ---- end forumcls1
    # forumcls4 2026-11-06 (board card forumcls-writing-game-results-1105; wave-ACC-PWA-P3-1106, the PWA board's Genesis X
    # thread "Sirus Moran vs. Jethro Hayes"): ONE match told inside a long promo is no results card. A writer's build-up
    # promo can set a scene at a ring (Jethro on commentary at an indy show in his home town: "a German suplex into a pin and
    # the ref slaps the mat 1, 2, and 3. Ding Ding Ding ... Ladies and gentlemen, the winner of the match is none other than
    # ... Jake Slater!", then his promo for the coming match); that one match's pin count and its announced winner were read
    # as two endings. When the post is on no show, card or results/reports board or title, tells exactly one pin count and
    # one announced winner on lines at most five apart, no decision by a method, no match header, at most one "X vs Y" line
    # (the thread's own billing of the coming match), fewer than eight ring words, and is a long promo (1,000 words or more,
    # 3 first-person words in 100 or more), those two hits are ONE ending: the branches below need two. It only moves a
    # verdict toward rp, never to card; a show or card board, a results section and any second match are judged as before.
    _f4_one = False
    if ended_live == 2 and not showy and not resultsy and f["pin"] == 1 and f["winner"] == 1 and f["decide"] == 0 and \
            f["matchhead"] == 0 and f["vs"] <= 1 and f["ringact"] < 8 and f["words"] >= 1000 and f["first_rate"] >= 0.03:
        _f4_l = _c498_t.split("\n")
        _f4_p = [i for i, l in enumerate(_f4_l) if PIN.search(l)]
        _f4_w = [i for i, l in enumerate(_f4_l) if WINNER.search(l) or ANNOUNCED.search(l) or GANA_NAME.search(l)]
        if len(_f4_p) == 1 and len(_f4_w) == 1 and abs(_f4_p[0] - _f4_w[0]) <= 5:
            ended_live, _f4_one = 1, True
    # ---- end forumcls4
    if ended_live >= 2 and (narrated >= 1 or showy) and ringed and not f["sec_irp"] and not (f["sec_promo"] and ended_live < 3):
        return "card", f"results: {ended} match endings (pin count / decision / announced winner) with the ring narrated"
    # classfix 2026-10-23: several voices alone no longer count (a promo's banter with one stray "three count" in a card-titled
    # thread, EPW's flash packet); the ring must be told: bell / announcer, a decision, or four ring words
    if ended_live >= 1 and showy and (narrated >= 1 or decide_live >= 1 or f["ringact"] >= 4):
        return "card", "results: a match ending in a show section, the ring or the commentary told"
    if f["sec_irp"] and ended >= 3 and narrated >= 2 and f["vs"] >= 2:
        return "card", "results: three or more match endings with match headers, though filed in a matches section"

    # 2. a card for a dated show: a lineup of matches headed by the show's name/date, no promo body
    bouts = max(f["vs"], f["matchhead"])
    lineup = bouts >= 2 and (f["cardhead"] >= 1 or f["sec_card"] or f["date"] >= 1 or showy)
    if lineup and f["first_rate"] < 0.03 and not f["sec_irp"] and not f["sec_promo"] and \
            (f["words"] <= 60 * bouts + 120 or (f["sec_card"] and f["words"] <= 150 * bouts + 300)):
        return "card", f"card: a lineup of {bouts} matches for a show (X vs Y / match headers), no promo body"

    # 3. news / rules / staff only where the section says so and the text agrees
    if f["sec_rules"] and f["rules_txt"] >= 2:
        return "rules", "rules: a rules section and rule wording"
    if f["sec_news"] and not promoish and (f["news_txt"] >= 1 or f["first_rate"] < 0.02):
        return "news", "news: a news/announcements section, not a first-person promo"
    if f["sec_staff"] and not (f["sec_show"] or f["sec_card"]) and f["staff_txt"] >= 1:
        return "staff", "staff: an out-of-character/administration section and wording"

    # 4. everything else stays a roleplay
    if f["sec_irp"]:
        return "rp", "rp: an in-ring roleplay turn or a matches-section post (one match or none decided)"
    if _f1_game:
        return "rp", "rp: a writing game's entry written in character (a Survivor results thread), no match told"
    if _f4_one:
        return "rp", "rp: one match told inside a long promo (its pin count and its announced winner), no show write-up"
    if ended or narrated:
        return "rp", "rp: a ring mention without a show write-up's shape (promo or angle by one character)"
    return "rp", "rp: a promo, challenge or backstage segment (no match outcome, no lineup)"


def _post(p):
    """a thread post -> (text, author or None): a str, a (text, author) pair, or a dict with 'text' and 'author'/'name'."""
    if isinstance(p, dict):
        return p.get("text", ""), (p.get("author") or p.get("name") or None)
    if isinstance(p, (tuple, list)) and len(p) == 2 and not isinstance(p[0], (tuple, list)):
        return p[0], (p[1] or None)
    return p, None


# classfix5 2026-10-27: a thread whose TITLE names one match ("Kofi Kingston vs AJ Styles", "The Rock (C) vs Shawn ...") is a
# play-by-post match thread: its turns are not parts of a show write-up (they are judged by _pbp_match below, hook c562)
_MATCH_TITLE = re.compile(r"\s(?:vs\.?|v/s|versus|contra)\s", _F)
_THREAD_MIN_WORDS = 150

# threadcls 2026-11-02 (hook c562; board card pbp-match-turns-one-class): a PLAY-BY-POST MATCH THREAD is one class. Its title
# names one match (an "X vs Y" line, or a match header: "2o Combate", "Main Event", "Six Man Tag Team Match"), it carries no
# results/report cue, it stands on no promo/roleplay or matches board, it has two or more turns (posts of 60 words or more)
# and every turn tells that one match: no turn is a news, rules, staff or record post, and none is a write-up of several
# matches (two or more numbered match headers: "Primera lucha ... Segunda lucha"). When one or more turns tell the match on
# the show's board as a results card BY THEIR OWN TEXT, every turn is that card: the match is one document of the show told
# across turns (wrestlingstruggels-2008: the commentators' turns of one match, filed half card and half rp, one post at a
# time). A thread where no turn reads as a results card keeps its verdicts (all rp); a post under 60 words (a reply, an
# out-of-character "your turn") is no turn and keeps its own verdict.
_MATCH_NAMED = re.compile(r"\b(?:combate|match|main\s+event)\b", _F)
_ORD_HEAD = re.compile(r"^\W*(?:primer[ao]?|segund[ao]|tercer[ao]?|cuart[ao]|quint[ao]|sext[ao]|s[eé]ptim[ao]|octav[ao]|"
                       r"first|second|third|fourth|fifth|sixth|\d{1,2}\s*(?:º|ª|o|a|er|do|to|vo|st|nd|rd|th)?\.?)\s+"
                       r"(?:lucha|combate|match|luta|pelea|bout)\b", _F | re.M)
_TURN_MIN_WORDS = 60


def _pbp_match(P, base, board, title):
    """-> the thread's verdicts when it is a play-by-post match thread whose match is told as a results card, else None."""
    if not (_MATCH_TITLE.search(title or "") or _MATCH_NAMED.search(title or "")) or SEC_RESULTS.search(title or ""):
        return None
    if SEC_PROMO.search(board or "") or SEC_IRP.search(board or "") or re.search(r"\bpromo\b|\breto\b|\bdesaf[ií]o\b", title or "", _F):
        return None
    turns = [i for i, (t, _a) in enumerate(P) if len(t.split()) >= _TURN_MIN_WORDS]
    if len(turns) < 2:
        return None
    for i in turns:
        if base[i][0] not in ("card", "rp") or len(_ORD_HEAD.findall(P[i][0])) >= 2:
            return None
    told = [i for i in turns if base[i][0] == "card" and base[i][1].startswith("results:")]
    if not told:
        return None
    why = (f"card: a turn of a play-by-post match thread (the title names one match; {len(told)} of its {len(turns)} turns "
           f"tell it as a results card): one match, one class")
    return [(c, r) if i not in turns or c == "card" else ("card", why) for i, (c, r) in enumerate(base)]


def classify_thread(posts, board="", title=""):
    """classfix5 2026-10-27: classify every post of ONE thread -> [(cls, reason)], in the order given.
    posts: the thread's posts in thread order (all of them, served or not), each a str (its parsed text), a (text, author)
    pair or a dict {text, author}; author is the poster's forum name, or None when the source does not keep it.
    THE SIGNAL (lane overrides rp -> card: wave-ES-CPW-P40-1027 x11, wave-ES-WLAP-P20-1027 post 5265, ESCPW29 26350, ESPWS27):
    a post the text alone calls rp is a PART OF A CARD THREAD -- the opening, an interview, a backstage or hospital segment,
    the after-show of a show write-up told across several posts -- when (a) another post of the same thread is a RESULTS card
    by its own text (a lineup does not count: replies to a lineup are the members' promos for the show), (b) the thread's
    title does not name one match (a play-by-post match thread is judged by _pbp_match instead: one match, one class, hook
    c562), and (c) when authors are known,
    the post's writer wrote at least half of the thread's results cards (the show's poster; a member's post, or a thread whose
    matches are posted by many members, is not a part of one write-up); when the source keeps no author, the post has 150
    words or more and lies BETWEEN two results cards of the thread. It is then a card only when classify(..., thread_card=True)
    agrees: a show or results/reports section (never a promo/roleplay or matches board) and not written in the first person.
    A standalone interview thread stays rp (no results card in its thread); a results post stays card (verdicts the text
    gives are never changed, only rp -> card). NOT covered: a thread with no results card at all (a ceremony's or the
    concerts' own thread: Hall of Fame 2010, Conciertos CPWMania II) -- the 2026-10-23 ruling lets an awards ceremony be
    filed either way (EWF's Elo Show awards stay rp), so those remain the lane's reading. board and title: the thread's
    board/section and its thread title, as for classify(). The text-only classify() and its thread_card=False default are
    unchanged (land-check's L-FORUMCLS calls classify() alone)."""
    P = [_post(p) for p in posts]
    base = [classify(t, board, title) for t, _a in P]
    pbp = _pbp_match(P, base, board, title)           # threadcls 2026-11-02 (hook c562): one match, one class
    if pbp is not None:
        return pbp
    if _MATCH_TITLE.search(title or ""):
        return base
    res = [i for i, (c, r) in enumerate(base) if c == "card" and r.startswith("results:")]
    if not res:
        return base
    by = {}
    for i in res:
        by[P[i][1]] = by.get(P[i][1], 0) + 1
    known = all(P[j][1] is not None for j in res)
    cand = {}                                         # i -> the thread_card=True verdict of a possible part
    for i, ((t, a), (c, r)) in enumerate(zip(P, base)):
        if c != "rp":
            continue
        if known:                                     # (c) the show's poster: at least half of the results cards are theirs
            if a is None or 2 * by.get(a, 0) < len(res):
                continue
        elif len(t.split()) < _THREAD_MIN_WORDS:        # no authors: a reply or a comment is never a part
            continue
        c2, r2 = classify(t, board, title, thread_card=True)
        if c2 == "card":
            cand[i] = (c2, r2)
    if not known:
        # no authors: a part must lie BETWEEN two results cards of the thread (the night goes on before and after it), so a
        # member's reply or promo after the show's last part stays rp (WWE Y!R's Carteleras threads, BSWE's PPV thread)
        cand = {i: v for i, v in cand.items() if res[0] < i < res[-1]}
    return [cand.get(i, b) for i, b in enumerate(base)]


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(0)
    txt = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    c, r = classify(txt, sys.argv[2] if len(sys.argv) > 2 else "", sys.argv[3] if len(sys.argv) > 3 else "")
    print(f"{c}\t{r}")
