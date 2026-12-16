"""A song typed in another alphabet is still found.

"Lastochka" is how people type «Ласточка» on a Latin keyboard, and the catalogue (Deezer) only knows the song by its
real, Cyrillic name: a search for "Lastochka Leningrad" found nothing at all (beta.53), where Spotify shows the song
first. Two things fix that, and neither sends anything anywhere new (the extra searches go to the same catalogue):

1. `variants(query)`: the same search spelled in Cyrillic ("ласточка ленинград"), and, when that finds nothing,
   with only some of the words changed ("солдатик NITI DILA": the song's name is Cyrillic, the artist's isn't).
2. `fold(text)`: one plain form for comparing spellings, so "Lastochka", "Ласточка" and "LÁSTOCHKA" are the same
   word. `merge` uses it to keep only results that really have the words you typed, the best-known first.

Other alphabets (Japanese, Korean, Arabic, Hindi…) can't be spelled back from Latin letters by rule. The catalogue
itself knows the usual Latin spelling of well-known songs in those ("Yoru ni Kakeru" finds 夜に駆ける), and
tools/online_check_spellings.py asks the real service about a list of them in every build.
"""
import re
import unicodedata

# --- one plain form for comparing -------------------------------------------------------------------------------

_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ґ": "g", "д": "d", "е": "e", "ё": "e", "є": "e", "ж": "zh", "з": "z",
    "и": "i", "і": "i", "ї": "i", "й": "i", "ј": "i", "к": "k", "л": "l", "љ": "li", "м": "m", "н": "n", "њ": "ni",
    "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "ћ": "ch", "ђ": "d", "у": "u", "ў": "u", "ф": "f", "х": "h",
    "ц": "ts", "ч": "ch", "џ": "dzh", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "iu",
    "я": "ia",
}
_GREEK = {
    "α": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "i", "θ": "th", "ι": "i", "κ": "k", "λ": "l",
    "μ": "m", "ν": "n", "ξ": "ks", "ο": "o", "π": "p", "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "υ": "i", "φ": "f",
    "χ": "h", "ψ": "ps", "ω": "o",
}
# The many ways the same sound is written in Latin letters, brought to one (applied to both sides, in this order).
_SAME = (("shch", "sh"), ("sch", "sh"), ("tch", "ch"), ("kh", "h"), ("tz", "ts"), ("ph", "f"), ("w", "v"),
         ("y", "i"), ("j", "i"), ("io", "e"), ("ie", "e"), ("x", "ks"), ("q", "k"))
# Vowel marks that Arabic and Hebrew are usually written without (and the Arabic stretching line): the same word
# with and without them must compare equal. (Hindi and Thai vowel signs are letters of the word: never removed.)
_OPTIONAL_MARKS = re.compile("[\u0591-\u05c7\u0640\u064b-\u065f\u0670]")
_C_NOT_CH = re.compile(r"c(?!h)")                            # "Victor" and "Viktor"; "ch" stays
_C_SOFT = re.compile(r"c(?=[eiy])")                          # "Centr" and "Tsentr" (Центр)


def _plain(text):
    """Lower case, and accents off Latin and Greek letters (é → e, ώ → ω). Every other alphabet is left exactly as
    it is: taking marks off Korean, Japanese, Hindi or Thai letters would turn them into other letters."""
    text = unicodedata.normalize("NFKC", text or "").casefold()
    out = []
    for ch in text:
        if ch < "\u0080" or ch in _CYR:
            out.append(ch)
            continue
        base = unicodedata.normalize("NFD", ch)
        if len(base) > 1 and unicodedata.name(base[0], "").startswith(("LATIN", "GREEK")):
            out.append("".join(c for c in base if unicodedata.category(c) != "Mn"))
        else:
            out.append(ch)
    return "".join(out)


def fold_word(word):
    """One word in its plain comparing form: "Ласточка", "Lastochka" and "lastotchka" all give "lastochka"."""
    w = "".join(_CYR.get(ch, _GREEK.get(ch, ch)) for ch in _plain(word))
    w = w.replace("'", "").replace("’", "").replace("ʹ", "").replace("`", "")
    w = _OPTIONAL_MARKS.sub("", w)
    w = _C_SOFT.sub("ts", w)
    for a, b in _SAME:
        w = w.replace(a, b)
    w = _C_NOT_CH.sub("k", w)
    return re.sub(r"([a-z])\1+", r"\1", w)                  # "gruppa" and "grupa", "tamally" and "tamaly"


def _pieces(text):
    """Runs of letters, digits and the marks that belong to letters (Hindi and Thai vowel signs, Arabic vowel
    marks: a word must not fall apart at them), with apostrophes inside a word."""
    out, word = [], []
    for ch in text:
        if ch in "'’" or unicodedata.category(ch)[0] in "LMN":
            word.append(ch)
        elif word:
            out.append("".join(word))
            word = []
    if word:
        out.append("".join(word))
    return out


def words(text):
    """The words of a text in comparing form. Scripts without spaces stay as they are, one piece per run."""
    return [f for f in (fold_word(w) for w in _pieces(_plain(text))) if f]


def fold(text):
    return " ".join(words(text))


def has_words(query, *texts):
    """True when every word of the search is in the texts (a song's title, its artist), whatever the spelling.
    The last word may be unfinished: results come while you type."""
    want = words(query)
    if not want:
        return False
    got = set()
    for t in texts:
        got.update(words(t))
    for i, w in enumerate(want):
        if w in got:
            continue
        if i == len(want) - 1 and len(w) >= 3 and any(g.startswith(w) for g in got):
            continue
        return False
    return True


def share_of_words(query, *texts):
    """How many of the search's words are in the texts (0..1), counted generously: a word that isn't in Latin
    letters also counts inside a longer one (Japanese and Chinese names are written without spaces: 夜に駆ける in
    夜に駆ける弾いてみた), and two neighbours count when they are written as one ("ac dc" and "ACDC"). A Latin word
    must be a whole word ("rain" is not in "Brain training")."""
    want = words(query)
    if not want:
        return 0.0
    got = set()
    for t in texts:
        got.update(words(t))

    def there(i, w):
        if w in got:
            return True
        if not w.isascii() and any(w in g for g in got):
            return True
        return (i + 1 < len(want) and w + want[i + 1] in got) or (i > 0 and want[i - 1] + w in got)
    return sum(1 for i, w in enumerate(want) if there(i, w)) / len(want)


# --- the same search in Cyrillic --------------------------------------------------------------------------------

_LATIN = re.compile(r"[a-z]")
_VOWELS = "aeiouy"
# Longest first. What people type for Russian (and close languages) on a Latin keyboard.
_TO_CYR = (
    ("shch", "щ"), ("sch", "щ"), ("tch", "ч"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("tz", "ц"), ("ch", "ч"),
    ("sh", "ш"), ("yu", "ю"), ("ju", "ю"), ("ya", "я"), ("ja", "я"), ("yo", "ё"), ("jo", "ё"), ("ye", "е"),
    ("je", "е"), ("iy", "ий"), ("ij", "ий"), ("yi", "ый"), ("yj", "ый"), ("ph", "ф"), ("ck", "к"),
    ("a", "а"), ("b", "б"), ("c", "к"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "х"), ("i", "и"),
    ("j", "й"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "к"), ("r", "р"),
    ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"), ("w", "в"), ("x", "кс"), ("z", "з"),
)


_E_WORDS = ("et", "ekh", "eh", "ey", "elektr", "energ", "epo", "eks", "ekr", "ekz")


def to_cyrillic(word):
    """A word typed in Latin letters as it is probably written in Cyrillic, or "" when it has no Latin letters."""
    w = _plain(word)
    if not _LATIN.search(w):
        return ""
    out, i = [], 0
    while i < len(w):
        if w[i] in "'’`ʹ":                                  # "lyubov'" → любовь
            out.append("ь")
            i += 1
            continue
        if w[i] == "y":                                      # й after a vowel ("moy"), ы otherwise ("ty", "krasny")
            nxt = w[i + 1] if i + 1 < len(w) else ""
            if nxt and nxt in "uaoeij":
                pass                                         # "yu", "ya", "yo", "ye", "yi", "yj": the pairs below
            else:
                out.append("й" if i and w[i - 1] in _VOWELS else "ы")
                i += 1
                continue
        if w[i] == "e" and i == 0 and w.startswith(_E_WORDS):    # "eto" → это; otherwise е ("Elena", "leto")
            out.append("э")
            i += 1
            continue
        if w[i] == "c" and i + 1 < len(w) and w[i + 1] in "eiy":   # "centr" → центр; otherwise к
            out.append("ц")
            i += 1
            continue
        if w.startswith("ia", i):                            # "Rossia" → Россия at the end, "Diana" → Диана inside
            out.append("ия" if i + 2 == len(w) else "иа")
            i += 2
            continue
        if w.startswith("ye", i) and i and w[i - 1] not in _VOWELS:   # "novye" → новые; "Yesenin", "moye" → е
            out.append("ые")
            i += 2
            continue
        for a, b in _TO_CYR:
            if w.startswith(a, i):
                out.append(b)
                i += len(a)
                break
        else:
            out.append(w[i])                                 # a digit, a letter of another alphabet: kept
            i += 1
    return "".join(out)


def variants(query, mixed=False):
    """Other spellings of a search to try, best first.

    `mixed=False`: only the whole search in Cyrillic (one more search, always worth trying).
    `mixed=True` (when that found nothing): two or three words with only some of them changed, because a song's
    name can be Cyrillic while the artist's is Latin ("Солдатик" by NITI DILA) or the other way round. At most six.
    """
    parts = (query or "").split()
    if not parts or len(parts) > 6 or len(query) > 120:
        return []
    cyr = [to_cyrillic(p) for p in parts]
    if not any(cyr):
        return []
    whole = " ".join(c or p for c, p in zip(cyr, parts))
    if not mixed:
        return [whole]
    can = [i for i, c in enumerate(cyr) if c]
    if not 2 <= len(parts) <= 3 or len(can) < 2:
        return []
    out = []
    for i in can:                                            # one word changed, the others as typed
        out.append(" ".join(cyr[j] if j == i else parts[j] for j in range(len(parts))))
    if len(parts) == 3:
        for i in can:                                        # one word as typed, the others changed
            out.append(" ".join(parts[j] if j == i or not cyr[j] else cyr[j] for j in range(len(parts))))
    seen, unique = {whole, " ".join(parts)}, []
    for v in out:
        if v not in seen:
            seen.add(v)
            unique.append(v)
    return unique[:6]


# --- putting the results together -------------------------------------------------------------------------------

def merge(query, base, others, limit=25):
    """`base` and `others` are lists of (track, how well known). The songs that really have the search's words
    (in any spelling) come first, best known first; then the rest of what the search as typed gave, in its order.
    When the other spellings found nothing that fits, the result is exactly `base`: an ordinary search is unchanged.
    """
    def fits(t):
        return has_words(query, t.title, t.artist)

    def ident(t):
        return (t.source, t.source_id) if t.source_id else (t.source, fold(t.artist), fold(t.title), t.duration_ms)

    seen_base = {ident(t) for t, _r in base}
    extra = [(t, r) for t, r in others if fits(t) and ident(t) not in seen_base]
    if not extra:
        return [t for t, _r in base][:limit]
    first, seen = [], set()
    for t, r in [(t, r) for t, r in base if fits(t)] + extra:
        if ident(t) not in seen:
            seen.add(ident(t))
            first.append((t, r))
    first.sort(key=lambda tr: -int(tr[1] or 0))              # stable: equally known songs keep their order
    rest = [t for t, _r in base if ident(t) not in seen]
    return ([t for t, _r in first] + rest)[:limit]
