#!/usr/bin/env python3
"""music_venue_scan.py -- the ENTRANCE-THEME and VENUE statements on a wave's served pages (hook c422, lane MUSVEN, 2026-10-20).

The Janitor, chat 2026-10-20: "Please fix the theme music and venue points, structurally, moving forward. We've had this happen
twice now; it will happen again if we don't change the machinery now." The 10-17..10-20 forum packets (409 waves, 6,886 pages)
set entrance_music on 0 tenures and venue on 7 of 192 show rows. This is the DETECTOR. land-check.py's rule L-MUSICVENUE
(waves dated 1021 on) requires a holdings/MUSIC-VENUE.tsv row for every (page, kind) it hits; the workshop standing check
the workshop's music-venue-landed.py reports landed waves against it. The lane brief is
the workshop's desk/briefs/MUSIC-VENUE.md. A hit is a page to READ, not a value: the lane reads the page whole and records or declines.

  music -- every served page. A cue (EN/ES/PT: "entrance music", "theme song", "hits the speakers", "blares", "<Title> plays",
           "begins to play", "musica/tema de entrada", "suena", "comienza a sonar", "sigue sonando", "al ritmo de", "su tema",
           "se escucha", "ao som de", "toca a musica", "comeca a tocar" ...) counts only when a SONG OR ARTIST is named beside
           it: a quoted title (after, or up to 8 words before), "by <Artist>", "faixa de", "del grupo", a Capitalised title
           straight after the verb or noun ("Suena Voices de Rev Theory", "Toca a musica Holy Wars"), "la cancion <Title>",
           "(Title)" after the owner, a title on the next line after a bare "suena...", or a label line "Entrance Music: X".
           Refused: the owner alone ("suena la musica de X", "Toca a musica de X"), the bell/phone/crowd/voice ("suena la
           campana", chants, "se oye la voz"), "me/te/os suena", "suena bien/raro", the event's own song ("cancion oficial",
           "theme of the PPV"), a YouTube link alone, an announcer's quote ("Desde ...", "Ladies ..."), ALL-CAPS capitals.
  venue -- show and news pages: a page that is a show row's `page` in the wave's shows-append, a documents-append row of
           doc_class "card", or a page under the wing's news/ (hook c862). A Capitalised proper name with a building word
           (Arena, Center/Centre, Garden, Coliseum/Coliseo,
           Stadium/Estadio, Dome, Hall, Pavilion/Pabellon, Forum, Auditorium/Auditorio, Gimnasio/Ginasio, Palacio/Palace,
           Fieldhouse, Spectrum, Theatre/Teatro, Ballroom, Bowl, Budokan ...) in the document's first 12 lines, after a
           staging cue ("live from", "welcome to", "here at", "en vivo desde", "desde el", "nos encontramos en", "ao vivo do")
           or straight after "at/in/inside/fill the/en/desde/no/na". `city` is the place-name printed right after it (", Orlando",
           "in St. Louis"), so the rule can ask for the show's city too. Refused: lower-case "arena" (sand, the ring), a bare
           "the Arena", "Hall of Fame", "Linkin/Jurassic Park", event names ("Battle Dome", a name with a year), hometown
           billing ("hails from"), future-show plugs ("next week", "la proxima semana", "proximo", "coming up", "tickets"), and
           a page naming 4+ distinct buildings (a calendar or news listing: no one show's venue).
  Measured on the 10-17..10-20 packets (2026-10-20, a 100-page stratified sample read whole, tuned on it): 573 (page, kind)
  rows over 409 packets, mean 1.4 per packet (median 1, 90th percentile 4, max 16; 195 packets owe none).

Usage:  music_venue_scan.py <wave dir> [...]          one line per hit: <page>\t<kind>\t<line>\t<cue>\t<snippet>
        music_venue_scan.py --pages <wave dir> [...]  one line per (page, kind) owed a MUSIC-VENUE.tsv row
        import: scan_wave(wave) -> [{page, kind, line, cue, snippet[, city]}]; hit_pages(wave) -> [(page, kind)]
Hook c481 (lane MVDETECT, 2026-10-24; the workshop's desk/mv-sample-1024): *Title* in asterisks, "blared"/"from|on the speakers|PA",
"<Name>'s "Title" plays", Plaza, a self-named Superdome/Budokan; refused: video-package music, a bare City Hall.
Hook c509 (lane MUSICES, 2026-10-26; the workshop's desk/music-detector-es-1026): "De repente suena" is no longer refused as "te suena";
resuena, PT soa/ecoa/ressoa, "entra con "Title"", "entra ao som/com o tema", "sonando de fondo", **Title**, [b]Title[/b], an
apostrophe inside a double-quoted title, an unquoted English title before "y sale"; refused: "tema" as a topic, a song in a
promo's first-person speech.
Hook c862 (lane CUELEFT1, 2026-11-21; the workshop's desk/mv-unflagged-yield-1121): a wing's news/ pages join the VENUE
pass. They print a show's building in plain words and the old gate (a show row's page, or doc_class card) never read one.
Nothing of what a venue line IS changes: the staging cue, the opening lines, the future-show plug and the 4+ buildings
listing refusal all judge a news page exactly as they judge a card.
Read-only: it reads the wave's delta pages and data rows and prints served page text (the snippet) only in the default mode.
"""
import glob
import html
import html.parser
import json
import os
import re
import sys

BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote", "hr", "table", "ul",
         "ol", "dd", "dt", "section", "article", "header", "footer", "td"}


class _Doc(html.parser.HTMLParser):
    """The text of the page's <div class="document"> only (chrome, notices and the English gloss are not the document)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth, self.skip, self.out, self.found = 0, 0, [], False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
            return
        if self.depth:
            if tag == "div":
                self.depth += 1
            if tag in BLOCK:
                self.out.append("\n")
            return
        if tag == "div" and "document" in (dict(attrs).get("class") or "").split():
            self.depth, self.found = 1, True

    def handle_startendtag(self, tag, attrs):
        if self.depth and tag in BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
            return
        if self.depth:
            if tag == "div":
                self.depth -= 1
            if tag in BLOCK:
                self.out.append("\n")

    def handle_data(self, data):
        if self.depth and not self.skip:
            self.out.append(data)


def doc_lines(path):
    p = _Doc()
    try:
        p.feed(open(path, encoding="utf-8", errors="replace").read())
    except Exception:
        return []
    t = "".join(p.out) if p.found else ""
    return [re.sub(r"[ \t ]+", " ", l).strip() for l in t.split("\n") if l.strip()]


# ---- MUSIC -------------------------------------------------------------------------------------------------------------
QT = r"[\"“«„‘'`´¨](?!(?i:desde |from |ladies|damas|se[nñ]oras|and now|y ahora|introducing))[^\"“”«»„‘’'`´¨\n]{2,80}[\"”»’'`´¨]"     # a quoted title
# cues that make an entrance-music statement once a song or artist is named beside them
CUE_STRONG = re.compile(
    r"entrance (?:music|theme|song)|theme (?:music|song)|ring ?music|(?:his|her|their) (?:music|theme)\b|"
    r"hits? the (?:speakers|loud ?speakers?|pa\b|p\.a\.|sound ?system)|(?:over|on|from|through) the (?:pa\b|p\.a\.|speakers|loud ?speakers?|sound ?system)|blare[sd]|blaring|blasts? (?:through|over|out)|"   # hook c481: blared, from/on/through; MVSCAN1: loud speaker(s)
    r"m[uú]sica de entrada|tema de entrada|canci[oó]n de entrada|m[uú]sica de (?:presentaci[oó]n|salida)|"
    r"(?:sale|salen|entra|entran|aparece|aparecen|llega|llegan|camina|caminan)[^.\n]{0,40}?(?:al ritmo(?: de)?\b|al son(?: de)?\b|con el tema|con la canci[oó]n|con la m[uú]sica)|"
    r"al (?:ritmo|son) de|(?:su|sus) (?:m[uú]sica|tema|canci[oó]n)\b|"
    r"(?:comienza|empieza|empiezan|comienzan|se pone|vuelve|vuelven|empezar[aá]|comenzar[aá]) a sonar|(?:sigue|siguen|contin[uú]a|contin[uú]an) sonando|"
    r"(?:suena|suenan|retumba|se escucha|se escuchan|se oye|se oyen)\b|los acordes|acordes de|"
    r"(?<=[\"”»'´*] )que resuenan?\b|al comp[aá]s de|(?:sonando|como m[uú]sica) de fondo|"   # hook c509: "Title" que resuena
    r"(?:soa|soam|ecoa|ecoam|ressoa|ressoam|se ouve|ouve-se|come[cç]am? a soar)(?=\s+(?:(?:apenas|agora|ent[aã]o|logo)\s+)?(?:a |o )?(?:m[uú]sica|tema|can[cç][aã]o|faixa)\b)|"   # hook c509 (PT): soa a musica/o tema
    r"(?:entra|entram|sai|saem|aparece|aparecem|chega|chegam|caminha|caminham)[^.\n]{0,40}?(?:ao som(?: d[eoa]s?)?\b|com (?:o tema|a m[uú]sica|a can[cç][aã]o))|"   # hook c509 (PT)
    r"(?:entra|entran|sale|salen|aparece|aparecen|llega|llegan|sai|saem|chega|chegam)\s+(?:al ring\s+|ao ringue\s+)?(?:con|com)(?=\s+[\"“«*](?![^\"”»*\n]{2,80}[\"”»*]\s+(?-i:[A-ZÀ-Þ])))|"   # hook c509: entra con "Title"
    r"ao som d[eoa]s?|(?:come[cç]a|come[cç]am|passa) a tocar|toca(?:m)? (?:a|o) (?:m[uú]sica|tema|can[cç][aã]o)|"
    r"(?:sua|seu) (?:m[uú]sica|tema|can[cç][aã]o)\b|m[uú]sica tema|tema musical|to the (?:tune|sound|strains) of|music (?:hits|starts|plays|kicks in)|"
    r"(?:begins?|starts?) to (?:play|blare)|plays? over|\bplays\b|chords (?:of|to)|cue[sd]? (?:the|his|her) music|kicks? (?:up|the crowd)|cue[sd]?\s*up|cranks? up",   # MVSCAN2: kicks up / cue up / cranks up
    re.I)
# the verbs after which a bare Capitalised title is the song ("Suena Voices de Rev Theory", "Comienza a sonar Aint No Make Believe")
START_VERB = re.compile(r"(?i)^(?:suena|suenan|retumba|(?:comienza|empieza|empiezan|comienzan|vuelve|vuelven) a sonar|"
                        r"(?:sigue|siguen|contin[uú]a|contin[uú]an) sonando|(?:begins?|starts?) to (?:play|blare)|toca(?:m)? (?:a|o) .*)$")
# the cue is a bell, a crowd, the event's own song, not a character's entrance
MUSIC_TRAP = re.compile(
    r"(?:suena|suenan|sonar|se escucha|se oye)\s+(?:la |el |un |una )?(?:campana|campanazo|campanada|gong|bell|silbato|tel[eé]fono|celular|m[oó]vil|alarma|"
    r"p[uú]blico|grito|golpe|cuenta|abucheo|ovaci[oó]n|disparo|voz|llamada)|"
    r"canci[oó]n oficial|tema oficial|official (?:theme|song)|theme (?:song )?of the (?:show|event|ppv|pay-per-view)|"
    r"(?:del|of the) (?:ppv|pay[- ]per[- ]view|evento|show)\b|m[uú]sica oficial|can[cç][aã]o oficial|suena (?:a|como|bien|mal|cool|genial|interesante|raro|extra[nñ]o|l[oó]gico|incre[ií]ble|perfecto|familiar)\b(?! todo volumen| tope| m[aá]ximo volumen)|"   # hook c509: not "suena a todo volumen"
    r"\b(?:me|te|le|nos|os|les) suena|(?:the )?bell (?:rings|sounds)|plays (?:the|a|an|with|to|him|her|it|for|in|on|out|dead|possum|mind|games?|along|by|fair)\b(?! the (?:pa\b|p\.a\.|speakers|loudspeakers?|sound ?system))",   # hook c481: not "plays on the PA"
    re.I)
NOISE = re.compile(r"(?i)murmullo|ruido|sonido|\bclick|tong\b|holl?y shit|gong|corea|c[aá]ntico|cantos? de|chant|\bvoz\b|\ba voice\b|\bthe voice of\b|grit[oa]|"
                   r"abuche|ovaci|aplauso|por parte del p[uú]blico|from the crowd|risas|bocina|sirena|siren|explosi|disparo|pasos|steps")
NOISE_BEFORE = re.compile(r"(?i)ultras?\b|ultrasur|(?<!de )\bfondo\b|grada|afici[oó]n|\bfans?\b|p[uú]blico|crowd")
LABEL = re.compile(r"^(?:entrance (?:music|theme|song)|theme(?: music| song)?|ring music|m[uú]sica(?: de entrada)?|"
                   r"tema(?: de entrada| musical)?|canci[oó]n(?: de entrada)?|music|soundtrack)\s*[:\-–—=]\s*(\S.{1,120})$", re.I)
NOUN = r"(?:m[uú]sica|musica|canci[oó]n|cancion|tema|can[cç][aã]o|song|theme|track|music|faixa|hit|acordes|chords|riff|melod[ií]a)"
ASTQ = r"(?<![\w*])\*(?=[^*\n]{0,60}[a-z])[A-Z0-9][^*\n]{1,60}?(?<![\s*])\*(?![\w*])"   # *Title* (hook c481)
QTD = r"[\"“«](?!(?i:desde |from |ladies|damas|se[nñ]oras|and now|y ahora|introducing))[^\"“”«»\n]{2,80}[\"”»]"   # an apostrophe inside (hook c509)
BOLDQ = r"\*\*[^*\n]{2,80}?\*\*|\[b\][^\[\]\n]{2,80}?\[/b\]"                                  # **Title**, [b]Title[/b] (hook c509)
QTA = "(?:" + QT + "|" + QTD + "|" + ASTQ + ")"                                                  # a quoted or *asterisked* title (hook c481)
QT_BEFORE = re.compile(QTA + r"\s*$")       # "<Name>'s "Title" plays": the title straight before the bare verb (hook c481)
QT_ARTIST_BEFORE = re.compile(QTA + r"(?:\s+(?:by|de|do|da)\s+[^,.;:!?\"“]{1,40})?[\s,]{0,2}(?:[\w'’]+\s+){0,2}$")   # MVSCAN1: ""Title" by Artist plays"
SONG_AFTER = re.compile(r"^[^\"“«„\n]{0,40}?(?<!\bde )(?<!\bdel )(?<!\bof )(?<!\bDE )(?<!\bDEL )(?<!\bOF )" + QTA)   # a quoted title within 40 chars after
SONG_BEFORE = re.compile(QTA + r"(?:\s+(?:by|of|de|do|da)\s+[^,.;:!?]{1,40})?[\s,.:]{0,4}(?:\S+\s+){0,8}$")         # ... or up to 8 words before
NOUN_TITLE_BEFORE = re.compile(r"(?i:canci[oó]n|cancion|tema|theme|song|track)\s+[\"“]?[A-Z][\w'’]*(?:\s+[\w'’]+){0,5}[\"”]?\s*$")
CAPS_BEFORE = re.compile(r"(?:^|[(\[,]\s*|\b(?:and|as|while|then|when|y|mientras)\s+)((?:[A-Z][\w'’!]*\s+){2,7})$")   # "and The Final War plays"
# MVSCAN2: an UNQUOTED title before the cue -- "(Theme from Total Recall plays over the PA", "[<Owner>'s Music Starts]":
# a capitalised run, from a bracket or a joiner, with at most two lower-case particles between words, up to the cue
# MVSCAN3: cost bounds. The longest readable line on any real page of 284 waves is 2,112 characters and
# only 6 lines reach 1,000, so both caps sit well above anything served; they bound the per-cue work of
# lines 221-250, which a long line with many cue words would otherwise pay hundreds of times over.
MAX_CUES = 40      # cue occurrences examined on one line (a real line carries a handful)
JOIN_MAX = 3000    # neither line of a wrap-join pair may be longer than this
CAPS_RUN_BEFORE = re.compile(r"(?:[(\[<{,]\s*|\b(?:and|as|while|then|when|y|mientras)\s+)"
                             r"[A-Z0-9][\w'’!&.%]*(?:(?:\s+(?:by|of|from|the|de|del|do|da|and|y|e|&|feat\.?|ft\.?|in|on|a|an)){0,2}\s+[A-Z0-9][\w'’!&.%]*){0,6}"
                             r"\s*(?:(?:then|just|now)\s+)?(?:(?:begins?|starts?)\s+(?:to\s+)?)?(?:plays?|playing|blares?|blaring)?\s*$")
VIDEO_PKG = re.compile(r"(?i)video package|\bmontage|\bclips\b|\bfootage\b|highlight (?:reel|package|video)|\brecap\b|\bvignette|"
                       r"slide ?show|music video|\bas we see\b|\bdissolv")   # hook c481: video-package music
BOLD_AFTER = re.compile(r"^\s*(?:(?:la|el|su|sua|seu|a|o|the|his|her)\s+)?(?:" + NOUN + r"\s+)?(?:(?:de entrada|musical|de presentaci[oó]n)\s+)?(?:" + BOLDQ + ")", re.I)   # hook c509
EN_VERB = re.compile(r"(?i)^(?:suena|suenan|retumba|resuena|resuenan|se escucha|se escuchan|se oye|se oyen|soa|ecoa|ressoa|se ouve|ouve-se|"
                     r"(?:comienza|empieza|empiezan|comienzan|vuelve|vuelven) a sonar|come[cç]a a (?:tocar|soar))$")   # hook c509
EN_FRAME = re.compile(r"^\s+([\w'’!?]+(?:[ ]+[\w'’!?]+){0,6}?)\s*(?:\.{2,}|…|,|!)?\s*(?:y|e|mientras)\s+"
                      r"(?:sale|salen|entra|entran|aparece|aparecen|llega|llegan|camina|caminan|hace|surge|surgen|sai|saem|chega|chegam)\b", re.I)   # hook c509
EN_HINT = {"the", "is", "of", "my", "you", "your", "i", "i'm", "it", "it's", "to", "on", "we", "are", "be", "this", "that", "for",
           "and", "all", "can", "don't", "here", "comes", "with", "what", "our", "who", "will"}                          # hook c509
TOPIC = re.compile(r"(?i)\b(?:habl\w+|sobre|acerca de|cambi\w+ de|fal\w+|el mismo|otro|este|ese|delicado|del)\s+(?:de\s+|del\s+|do\s+|o\s+|el\s+)?(?:su\s+|seu\s+)?tema\b(?! de entrada| musical)|"
                   r"\btema (?:de conversaci[oó]n|del (?:d[ií]a|momento)|central|principal)")   # "tema" as a topic (hook c509)
SPEECH = re.compile(r"^(?![^:]*(?i:music|m[uú]sica|theme|tema|song|canci[oó]n|can[cç][aã]o|entrance|entrada))[\w .'’-]{2,30}:\s*[\"“«]")   # a speaker's quoted speech, not a label (hook c509)
FIRST_PERSON = re.compile(r"\b(?:mi|mis|yo|Yo|t[uú]|tus|nosotros|nuestr[oa]s?|minha|meu|eu|voc[eê])\b")   # ES/PT, lower case: an English title's I/my/you is not the speaker (hook c509)


def _en_title(after):
    """hook c509: -> True when an unquoted run of English words follows the verb and the entrance follows it"""
    m = EN_FRAME.match(after)
    if not m:
        return False
    ws = [w.lower() for w in re.findall(r"[\w'’]+", m.group(1))]
    return bool(ws) and ws[0] not in SKIPW and ws[0] not in STOPW and bool(EN_HINT & set(ws))


BY_AFTER = re.compile(r"\b(?:by|faixa d[eoa]|(?:banda|grupo|group|band) (?:d[eoa]l?\s+)?)\s*[A-Z0-9\"“]")
SKIPW = {"la", "el", "a", "o", "the", "un", "una", "um", "uma", "nueva", "nuevo", "nova", "novo", "new", "musica", "música",
         "cancion", "canción", "canciones", "tema", "canção", "cancao", "song", "theme", "track", "music", "faixa", "hit",
         "acordes", "chords", "riff", "melodia", "melodía", "los", "las", "of"}
STOPW = {"de", "del", "da", "do", "dos", "das", "y", "e", "entrada", "presentacion", "presentación", "fondo", "ambiente",
         "siempre", "en", "por", "para", "con", "que", "and", "for", "from", "in", "on", "as", "at", "to", "yeah", "wow", "oh",
         "si", "sí", "ok", "mientras", "cuando", "nuevamente", "otra", "otro", "esa", "ese", "esta", "este", "aqui", "aquí",
         "ahora", "luego", "titantron", "titatron", "titantrón", "tron", "pantalla", "despues", "después", "entonces", "de", "pero", "fuerte", "fuertemente", "muy"}


def _first_title_word(after, skip=True):
    """-> the first word after the cue's article/noun if it is a Capitalised title word, else None"""
    seg = re.split(r"[,.;:!?…()\[\]*\n]", after[:80])[0]
    if not re.search(r"[a-zà-ÿ]", seg):
        return None                              # an ALL-CAPS line: a capital proves nothing
    ws = re.findall(r"[\w'&’]+", seg)[:7]
    for k, w in enumerate(ws):
        lw = w.lower()
        if skip and lw in SKIPW:
            continue
        if lw in STOPW or not w[0].isupper():
            return None
        if re.match(r"\s*:", after[after.find(w) + len(w):]):
            return None                          # "Michael Cole: ..." is a speaker
        return w
    return None


OWNER_PAREN = re.compile(r"^[\s,:]*(?i:la|el|a|o|the)?\s*(?i:" + "(?:m[uú]sica|musica|canci[oó]n|tema|can[cç][aã]o|theme|music)" +
                         r")\s+(?i:de|del|da|do|of)\s+[^()\n]{2,40}?\((?!(?i:c|champion|campe[oó]n)\))(?![^()\n]*(?i:theme|tema|m[uú]sica|music)\))[^()\n]{3,50}\)")


def _music_hit(line, nxt="", prev=""):
    m = LABEL.match(line)
    if (m and len(m.group(1)) <= 120 and not re.match(r"(?i)(?:n/?a|none|ninguna?|nenhuma|tbd|\?+|-+)$", m.group(1).strip())
            and not re.match(r"(?i)\s*(?:https?://|www\.)\S+\s*$", m.group(1))):
        return "label: " + line.split(":", 1)[0][:30]
    for n, c in enumerate(CUE_STRONG.finditer(line)):
        if n >= MAX_CUES:                        # MVSCAN3: bound the per-line cost
            break
        if (MUSIC_TRAP.search(line[max(0, c.start() - 10): c.end() + 40]) or NOISE.search(line[max(0, c.start() - 40): c.end() + 30])
                or NOISE_BEFORE.search(line[max(0, c.start() - 30): c.start()])):
            continue
        if VIDEO_PKG.search(line[max(0, c.start() - 100): c.end() + 100]) or VIDEO_PKG.search(prev):
            continue                             # hook c481: music over a video package or a show open, not an entrance
        win = line[max(0, c.start() - 120): c.end() + 160]
        if MUSIC_TRAP.search(win) and not re.search(r"(?i)entrance|entrada", c.group(0)):
            continue
        after = line[c.end(): c.end() + 120]
        before = line[max(0, c.start() - 90): c.start()]
        cue = c.group(0)
        if re.search(r"(?i)\btema\b", cue) and TOPIC.search(line[max(0, c.start() - 40): c.end() + 40]):
            continue                             # hook c509: "tema" as a topic, not a theme
        if SPEECH.match(line) and FIRST_PERSON.search(line[max(0, c.start() - 40): c.end() + 60]):
            continue                             # hook c509: a song in a promo's first-person speech, not an entrance
        if re.fullmatch(r"(?i)plays", cue):          # the bare EN verb: only "<Title Words> plays"
            if CAPS_BEFORE.search(before) or QT_BEFORE.search(before) or QT_ARTIST_BEFORE.search(before):   # hook c481: or a quoted title straight before; MVSCAN1: or a quoted title with its artist before
                return cue
            continue
        noun = re.search(NOUN, cue, re.I) or re.match(r"^[\s,:]*(?:\w+\s+){0,2}" + NOUN, after, re.I)
        if (SONG_AFTER.search(after) or SONG_BEFORE.search(before) or BY_AFTER.search(after[:80])
                or NOUN_TITLE_BEFORE.search(before[-70:]) or (CAPS_RUN_BEFORE.search(before) and not re.match(r"^\s*:?\s*$", after)) or OWNER_PAREN.match(after)   # MVSCAN2: unquoted title, but not a bare form label
                or (noun and _first_title_word(after))
                or (START_VERB.match(cue) and _first_title_word(after))
                or BOLD_AFTER.match(after) or (EN_VERB.match(cue) and _en_title(after))):   # hook c509
            return cue[:40]
        if START_VERB.match(cue) and not after.strip(" .…!¡") and 2 < len(nxt) <= 60 and _first_title_word(" " + nxt):
            return cue[:40] + " (title on the next line)"
    return None


# ---- VENUE -------------------------------------------------------------------------------------------------------------
BW = (r"(?:Arena|Arenas|Center|Centre|Centro|Garden|Gardens|Coliseum|Coliseo|Coliseu|Colosseum|Stadium|Estadio|Est[aá]dio|"
      r"Dome|Domo|Hall|Pavilion|Pabell[oó]n|Pavilh[aã]o|Forum|F[oó]rum|Auditorium|Auditorio|Audit[oó]rio|Gimnasio|Gin[aá]sio|"
      r"Palacio|Pal[aá]cio|Palace|Fieldhouse|Spectrum|Theatre|Theater|Teatro|Ballroom|Budokan|Kokugikan|Armory|Armoury|Amphitheatre|"
      r"Amphitheater|Anfiteatro|Bowl|Plaza|Superdome|Astrodome|Kingdome|Skydome|SkyDome|Coliseo|Plaza de Toros|Polideportivo|Velodrome)")
CAPW = r"(?:[A-ZÀ-Þ][\w'&.!-]*|de|del|la|el|do|da|of|y|e|&)"
VENUE_NAME = re.compile(
    rf"(?<![\w])((?:(?:[A-ZÀ-Þ][\w'&.!-]*)\s+(?:{CAPW}\s+){{0,4}})?{BW}(?![a-z])(?:\s+(?:de |del |do |da |of )?[A-ZÀ-Þ0-9][\w'&.!-]*){{0,3}})")
PRE_CUE = re.compile(r"(?i)(?:\b(?:at|in|inside|from|fill|fills|filling|filled|pack|packs|packed|into|to|en|desde|dentro de|ao|no|na|do|da|direto do|direto da)\s+(?:the|el|la|o|a)?\s*|\bdel\s+)$")
STAGE_CUE = re.compile(
    r"live (?:from|at|in)|coming to you (?:live )?from|broadcast (?:live )?from|welcome (?:to|back to)|here (?:at|in|inside)|"
    r"inside (?:the|a)|sold[- ]out|packed|tonight (?:at|from|in)|from (?:the|a) (?:sold|packed)|"
    r"en vivo (?:desde|en)|directo desde|en directo desde|desde (?:el|la|los|las)\b|transmitiendo desde|bienvenidos? (?:a|al)\b|"
    r"nos encontramos en|estamos en|aqu[ií] en|aqu[ií] desde|llenazo|lleno total|repleto|abarrotad[oa]|"
    r"ao vivo (?:d[aoe]|em|no|na)|direto d[aoe]|diretamente d[aoe]|bem-vindos? (?:a|ao|à)|estamos (?:no|na)|aqui n[oa]|lotad[oa]",
    re.I)
VENUE_TRAP = re.compile(
    r"battle ?dome|thunder ?dome|elimination chamber|hall of fame|sal[oó]n de la fama|hall da fama|linkin park|jurassic park|hails? from|proveniente|procedente|"
    r"from the (?:hall|garden) of|next (?:week|show|month|time|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"la pr[oó]xima (?:semana|vez|edici[oó]n)|pr[oó]xim[oa]s? (?:semana|show|evento|ppv|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo)|"
    r"coming (?:up|soon)|will (?:be held|take place|emanate)|se (?:realizar[aá]|llevar[aá] a cabo|celebrar[aá])|ser[aá] (?:en|desde)|"
    r"ser[aá] realizado|acontecer[aá]|vai acontecer|tickets?|entradas a la venta|ingressos",
    re.I)
NOT_VENUE = re.compile(r"(?i)^(?:the |la |el )?(?:arena|center|centre|centro|garden|hall|dome|ring|stadium|estadio)$")
_CT = r"(?:St\.|Mt\.|[A-ZÀ-Þ][\w'’-]*)"
CITY_AFTER = re.compile(r"^\s*(?:,|;|\(|/|–|-|\bin\b|\ben\b|\bem\b|\bde\b)\s*(" + _CT + r"(?:(?:\s+|,\s*)" + _CT + r"){0,3})")
SELF_NAMED = re.compile(r"(?:Superdome|Astrodome|Kingdome|Skydome|SkyDome|Budokan|Kokugikan)")   # a building word that is its own name (hook c481)
CIVIC_HALL = re.compile(r"(?:City|Town|Village) Hall")                                               # hook c481
OPENING = 12          # a named building in the document's first lines is the card's own staging
LISTING = 4           # this many distinct buildings on one page is a listing, not a card
NEWS_PAGE = re.compile(r"^/promotions/[^/]+/news/[^/]+\.html$")   # a wing's news page prints a show's building (hook c862)


def _venue_hits(lines):
    out = []
    for i, line in enumerate(lines):
        if VENUE_TRAP.search(line):
            continue
        for m in VENUE_NAME.finditer(line):
            name = m.group(1).strip(" .,;:!")
            if NOT_VENUE.match(name) or len(name) < 6:
                continue
            if not re.search(r"[A-Z0-9][\w'&.!-]*", name.replace(re.search(BW, name).group(0), "", 1)) and not SELF_NAMED.fullmatch(name):
                continue                         # a building word with no proper name beside it ("the Arena")
            if CIVIC_HALL.fullmatch(name):
                continue                         # hook c481: a bare City/Town Hall is a story location
            if re.search(r"\b(?:19|20)\d\d\b", name):
                continue                         # an event title with its year ("Battle Dome 2000")
            ctx = line[max(0, m.start() - 70): m.start()]
            if STAGE_CUE.search(ctx) or PRE_CUE.search(line[max(0, m.start() - 25): m.start()]) or (i < OPENING and len(line) <= 160):
                cm = CITY_AFTER.match(line[m.end():m.end() + 60])
                out.append((i + 1, name[:60], line, cm.group(1).strip(" ,") if cm else ""))
                break
    return out


# ---- the wave ----------------------------------------------------------------------------------------------------------
def _show_pages(wave):
    pages, cls = set(), {}
    for f in glob.glob(f"{wave}/delta/data/shows-append*.json"):
        try:
            rows = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        rows = rows.get("shows", []) if isinstance(rows, dict) else rows
        pages |= {r.get("page") for r in rows if isinstance(r, dict) and r.get("page")}
    for f in glob.glob(f"{wave}/delta/data/documents-append*.json"):
        try:
            rows = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and r.get("page"):
                cls[r["page"]] = r.get("doc_class")
    return pages, cls


def wave_pages(wave):
    root = os.path.join(wave, "delta")
    return sorted("/" + os.path.relpath(f, root) for f in glob.glob(f"{root}/promotions/*/**/*.html", recursive=True))


def scan_page(wave, page, show_pages=None, cls=None):
    if show_pages is None:
        show_pages, cls = _show_pages(wave)
    lines = doc_lines(os.path.join(wave, "delta") + page)
    hits = []
    for i, l in enumerate(lines):
        nx = lines[i + 1] if i + 1 < len(lines) else ""
        c = _music_hit(l, nx, lines[i - 1] if i else "")   # hook c481: prev
        if not c and nx and 55 <= len(l) < JOIN_MAX and len(nx) < JOIN_MAX and not re.search(r"[.!?:;]\s*$", l):
            c = _music_hit(l + " " + nx, "", lines[i - 1] if i else "")   # MVSCAN2: a cue or title split across the post's hard wrap
        if c:
            hits.append({"page": page, "kind": "music", "line": i + 1, "cue": c, "snippet": l[:200]})
    if page in show_pages or (cls or {}).get(page) == "card" or NEWS_PAGE.match(page):   # hook c862: news pages too
        vh = _venue_hits(lines)
        if len({v[1].lower() for v in vh}) >= LISTING:
            vh = []                              # a calendar or news page listing several shows' buildings: no one show's venue
        for n, name, l, city in vh:
            hits.append({"page": page, "kind": "venue", "line": n, "cue": name, "city": city, "snippet": l[:200]})
    return hits


def scan_wave(wave):
    wave = wave.rstrip("/")
    sp, cls = _show_pages(wave)
    out = []
    for p in wave_pages(wave):
        out += scan_page(wave, p, sp, cls)
    return out


def hit_pages(wave):
    """-> sorted [(page, kind)] the wave's pages owe a MUSIC-VENUE.tsv row for."""
    return sorted({(h["page"], h["kind"]) for h in scan_wave(wave)})


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    only_pages = a[0] == "--pages"
    for w in (a[1:] if only_pages else a):
        if only_pages:
            for p, k in hit_pages(w):
                print(f"{p}\t{k}")
        else:
            for h in scan_wave(w):
                print("\t".join(str(h[k]) for k in ("page", "kind", "line", "cue", "snippet")))
