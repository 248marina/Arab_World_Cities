"""Text and pattern features (Role 3: scraping and text lead).

Pure functions, no file or network access, so they are easy to test and to re-run
from saved data. Used by parse_wikipedia.py and available to the cleaning stage
(fuzzy matching of city names between Wikipedia and GeoNames).

Contents
  * parse_population()   - split a scraped population cell into number / year / footnotes / scope
  * normalize_arabic()   - Arabic text normalization (diacritics, tatweel, alef/yaa forms, digits)
  * normalize_name()     - Latin-script city name normalization
  * name_key()           - normalize_name() + removal of Arabic transliteration articles (al-, el-)
  * split_alternate_names(), pick_arabic_name() - GeoNames "alternatenames" cell helpers
  * find_keywords()      - tag a text with keyword categories (English + Arabic)
"""
from __future__ import annotations

import re
import unicodedata

# --------------------------------------------------------------------------- digits
# Arabic-Indic (U+0660..) and Eastern Arabic-Indic (U+06F0..) digits -> ASCII
_DIGIT_MAP = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_DIGIT_MAP.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
_DIGIT_MAP[ord("٬")] = ","   # Arabic thousands separator
_DIGIT_MAP[ord("٫")] = "."   # Arabic decimal separator


def to_ascii_digits(text: str) -> str:
    return text.translate(_DIGIT_MAP)


# --------------------------------------------------------------------------- footnotes
# [1]  [a]  [note 2]  [citation needed]  [nb 3]  [Note A]
_FOOTNOTE_TOKEN_RE = re.compile(r"\[([^\]]{1,30})\]")
# trailing symbol markers used instead of numbered refs
_SYMBOL_MARK_RE = re.compile(r"[*†‡§¶#]+")


def extract_footnotes(text: str) -> tuple[str, list[str]]:
    """Remove footnote markers from `text`. Returns (clean_text, [markers])."""
    if text is None:
        return "", []
    markers = [m.strip() for m in _FOOTNOTE_TOKEN_RE.findall(text)]
    clean = _FOOTNOTE_TOKEN_RE.sub(" ", text)
    symbols = _SYMBOL_MARK_RE.findall(clean)
    markers.extend(symbols)
    clean = _SYMBOL_MARK_RE.sub(" ", clean)
    return re.sub(r"\s+", " ", clean).strip(), markers


# --------------------------------------------------------------------------- keywords
# Category -> keywords (lowercase English or normalized Arabic). Edit here, not in the code below.
KEYWORDS: dict[str, list[str]] = {
    "metro": ["metro", "metropolitan", "agglomeration", "greater", "urban area", "conurbation",
              "الكبرى", "منطقه حضريه", "مدينه كبرى", "تجمع حضري", "عمران"],
    "city_proper": ["city proper", "proper", "city limits", "municipality", "municipal", "administrative",
                    "داخل المدينه", "حدود المدينه", "بلديه"],
    "governorate": ["governorate", "province", "region", "prefecture", "wilaya", "emirate",
                    "محافظه", "ولايه", "منطقه", "امارة", "اماره"],
    "estimate": ["est", "estimate", "estimated", "approx", "approximately", "about", "around", "circa",
                 "c.", "ca.", "~", "تقديري", "تقديرات", "حوالي", "نحو", "تقريبا"],
    "census": ["census", "تعداد", "احصاء", "إحصاء"],
}

_SCOPE_PRIORITY = ["city_proper", "metro", "governorate"]  # first match wins for pop_scope


def find_keywords(text: str, keywords: dict[str, list[str]] | None = None) -> list[str]:
    """Return the sorted list of keyword categories present in `text` (English or Arabic)."""
    keywords = keywords or KEYWORDS
    if not text:
        return []
    low = normalize_arabic(text, aggressive=True).lower()   # same normalization on both sides
    found = set()
    for category, words in keywords.items():
        for w in words:
            w_n = normalize_arabic(w, aggressive=True).lower()
            if re.search(r"[؀-ۿ]", w_n):
                hit = w_n in low
            elif w_n in ("c.", "ca.", "~"):
                hit = w_n in low
            else:
                hit = re.search(rf"(?<![a-z]){re.escape(w_n)}(?![a-z])", low) is not None
            if hit:
                found.add(category)
                break
    return sorted(found)


# --------------------------------------------------------------------------- population
_MULT = {"thousand": 1_000, "k": 1_000, "million": 1_000_000, "m": 1_000_000, "mn": 1_000_000,
         "billion": 1_000_000_000, "bn": 1_000_000_000,
         "الف": 1_000, "ألف": 1_000, "مليون": 1_000_000, "مليار": 1_000_000_000}

_YEAR = r"(?:1[5-9]\d{2}|20\d{2}|2100)"
# contexts that make a 4-digit number a YEAR and not a population:
_YEAR_CONTEXTS = [
    re.compile(rf"\(\s*(?:[A-Za-z.,؀-ۿ ]{{0,40}})?\b({_YEAR})\b[^)]{{0,30}}\)"),  # (2020) (2020 census) (est. 2019) (metro area, 2019)
    re.compile(rf"\b(?:as of|in|census|est\.?|estimate|estimated|عام|سنة|تعداد|بتاريخ)\s+({_YEAR})\b", re.I),
    re.compile(rf"^\s*({_YEAR})\s*(?:[:\-–—]|census|est\b|estimate)", re.I),          # 2020: 1,234,567
    re.compile(rf"\b({_YEAR})\s+(?:census|est\.?|estimate|estimated)\b", re.I),
    re.compile(rf"/\s*({_YEAR})\b"),                                                    # 1,234,567 / 2020
]

_NUM = (r"(?P<num>\d{1,3}(?:[,    ]\d{3})+(?:\.\d+)?"      # 1,234,567  or 1 234 567
        r"|\d+(?:\.\d+)?)"                                                  # 9539673 or 9.5
        r"(?:\s*(?P<mult>thousand|million|billion|mn|bn|k|m|ألف|الف|مليون|مليار)\b)?")
_NUM_RE = re.compile(_NUM, re.IGNORECASE)
_RANGE_RE = re.compile(_NUM + r"\s*(?:[-–—]|to)\s*" + _NUM.replace("num", "num2").replace("mult", "mult2"),
                       re.IGNORECASE)
_APPROX_RE = re.compile(r"(?:~|≈|\bc\.|\bca\.|\bcirca\b|\babout\b|\baround\b|\bapprox\w*\b|\best\.?\b|"
                        r"\bestimated?\b|حوالي|نحو|تقريبا|تقريباً)", re.IGNORECASE)


def _to_number(num: str, mult: str | None) -> float:
    n = float(re.sub(r"[,    ]", "", num))
    if mult:
        n *= _MULT.get(mult.lower(), 1)
    return n


def parse_population(raw) -> dict:
    """Split a scraped population cell into its parts.

    Examples
      "9,539,673 (2020)[3]"          -> population=9539673, pop_year=2020, pop_footnotes="3"
      "23,200,000"                   -> population=23200000, pop_year=None
      "c. 4.5 million (2019 est.)"   -> population=4500000, pop_year=2019, pop_approx=True
      "2020: 1 234 567 (metro)"      -> population=1234567, pop_year=2020, pop_scope="metro"
      "1.2-1.5 million"              -> population=1350000 (midpoint), pop_range=True
      "0" / "" / "N/A"               -> population=None with a pop_parse_status explaining why

    Returned keys: population (int|None), pop_year (int|None), pop_scope (str|None),
    pop_approx (bool), pop_range (bool), pop_footnotes (str, '|' separated),
    pop_keywords (str, '|' separated), pop_parse_status (str).
    """
    out = {"population": None, "pop_year": None, "pop_scope": None, "pop_approx": False,
           "pop_range": False, "pop_footnotes": "", "pop_keywords": "", "pop_parse_status": "ok"}
    if raw is None or (isinstance(raw, float) and raw != raw):
        out["pop_parse_status"] = "empty"
        return out

    text = unicodedata.normalize("NFKC", str(raw))
    text = to_ascii_digits(text)
    text, footnotes = extract_footnotes(text)
    out["pop_footnotes"] = "|".join(footnotes)
    if not text or text.lower() in {"n/a", "na", "—", "–", "-", "?", "unknown", "tbd"}:
        out["pop_parse_status"] = "empty"
        return out

    kws = find_keywords(text)
    out["pop_keywords"] = "|".join(kws)
    out["pop_approx"] = bool(_APPROX_RE.search(text)) or "estimate" in kws
    for scope in _SCOPE_PRIORITY:
        if scope in kws:
            out["pop_scope"] = scope
            break

    # 1) find the year using context, and blank it out so it is not read as a population
    work = text
    for pat in _YEAR_CONTEXTS:
        m = pat.search(work)
        if m:
            out["pop_year"] = int(m.group(1))
            work = work[:m.start()] + " " + work[m.end():]
            break

    # 2) find the population number in what is left
    # A leading or standalone minus is not a positive population.
    # A dash between two positive numbers remains a range separator.
    if re.search(r"(?<![\d.,])[-−–]\s*\d", work) and not _RANGE_RE.search(work):
        out["pop_parse_status"] = "negative_population"
        return out
    if re.search(r"^\s*[-−–]\s*\d", work):
        out["pop_parse_status"] = "negative_population"
        return out
    rng = _RANGE_RE.search(work)
    if rng:
        lo = _to_number(rng.group("num"), rng.group("mult") or rng.group("mult2"))
        hi = _to_number(rng.group("num2"), rng.group("mult2") or rng.group("mult"))
        value, out["pop_range"] = (lo + hi) / 2, True
    else:
        candidates = list(_NUM_RE.finditer(work))
        if not candidates:
            out["pop_parse_status"] = "no_number"
            return out
        # prefer numbers with thousands grouping or a multiplier, else the largest
        scored = []
        for m in candidates:
            v = _to_number(m.group("num"), m.group("mult"))
            grouped = bool(re.search(r"[,    ]", m.group("num"))) or bool(m.group("mult"))
            scored.append((grouped, v, m))
        value = max(scored, key=lambda t: (t[0], t[1]))[1]

    if value <= 0:
        out["pop_parse_status"] = "zero"   # 0 is a placeholder for "unknown", not a real population
        return out
    out["population"] = int(round(value))
    return out


# --------------------------------------------------------------------------- Arabic normalization
_AR_DIACRITICS = re.compile(r"[ً-ٰٟۖ-ۭ]")   # tashkeel, dagger alef, Quranic marks
_TATWEEL = "ـ"
_AR_LETTER_MAP = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",      # alef forms -> bare alef
    "ى": "ي", "ی": "ي", "ې": "ي",                # alef maqsura / Persian yeh -> yaa
    "ک": "ك",                                    # Persian kaf -> Arabic kaf
    "ہ": "ه", "ھ": "ه",                          # heh variants -> heh
}
_AR_AGGRESSIVE_MAP = {"ؤ": "و", "ئ": "ي", "ة": "ه"}   # hamza carriers and taa marbuta
_AR_RE = re.compile(r"[؀-ۿݐ-ݿ]")


def has_arabic(text: str) -> bool:
    return bool(text and _AR_RE.search(text))


def normalize_arabic(text: str, aggressive: bool = False) -> str:
    """Normalize Arabic text so that spelling variants compare equal.

    Always: NFKC, Arabic digits -> ASCII, remove diacritics and tatweel, unify alef / yaa / kaf / heh,
            collapse spaces.
    aggressive=True also maps ؤ->و, ئ->ي, ة->ه (useful for matching, loses information).
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = to_ascii_digits(text)
    text = _AR_DIACRITICS.sub("", text).replace(_TATWEEL, "")
    text = "".join(_AR_LETTER_MAP.get(ch, ch) for ch in text)
    if aggressive:
        text = "".join(_AR_AGGRESSIVE_MAP.get(ch, ch) for ch in text)
    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------------------------------- Latin name normalization
_ARTICLE_RE = re.compile(r"^(?:al|el|ad|an|ar|as|ash|at|az|ed|es|er)\s+(?=\S{2,})")
_PAREN_RE = re.compile(r"\([^)]*\)")


def normalize_name(text: str, drop_parenthetical: bool = True) -> str:
    """Latin-script city name -> lowercase, no accents, no punctuation, single spaces.

    "Ad-Dammām (city)[2]" -> "ad dammam"
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text, _ = extract_footnotes(text)
    if drop_parenthetical:
        text = _PAREN_RE.sub(" ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[ʰ-˿]", "", text)           # modifier letters: ʿ ʻ ʽ ʾ ʼ (ayn / hamza marks)
    text = text.replace("’", "").replace("'", "").replace("`", "")
    text = re.sub(r"[-_/.,;:]+", " ", text)
    text = re.sub(r"[^\w\s]", "", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def name_key(text: str) -> str:
    """normalize_name() without the leading Arabic article (al-, el-, ad-, ...), glued form.

    Al-Mansoura / El Mansoura / Mansoura -> "mansoura"; used as the join/fuzzy-match key
    (always compared inside the same country).
    """
    n = normalize_name(text)
    n = _ARTICLE_RE.sub("", n)
    return n


# --------------------------------------------------------------------------- GeoNames alternate names
def split_alternate_names(cell) -> list[str]:
    """GeoNames packs alternate names in one comma separated cell."""
    if cell is None or (isinstance(cell, float) and cell != cell):
        return []
    seen, out = set(), []
    for part in str(cell).split(","):
        part = part.strip()
        if part and part not in seen:
            seen.add(part)
            out.append(part)
    return out


# Letters used by Persian / Urdu / Kurdish / Pashto but not by standard Arabic: a name that has one
# of them is a spelling from another language that GeoNames also writes in Arabic script.
_NON_ARABIC_LETTERS = re.compile(r"[ەکیھہۆڕڵێڤپچژگںۓےۀپچژگکیھہەڕ]")


def pick_arabic_name(cell) -> str:
    """Best Arabic-language name from a GeoNames alternatenames cell (normalized), or ''.

    GeoNames lists Arabic, Persian, Urdu and Kurdish names together, all in Arabic script. So we
    1) keep names in Arabic script, 2) drop the ones with Persian/Urdu/Kurdish-only letters,
    3) prefer a name that starts with the article 'ال' (القاهرة), else the first one left.
    """
    candidates = [n for n in split_alternate_names(cell) if has_arabic(n)]
    arabic_only = [n for n in candidates if not _NON_ARABIC_LETTERS.search(n)]
    pool = arabic_only or candidates
    if not pool:
        return ""
    with_article = [n for n in pool if normalize_arabic(n).startswith("ال")]
    return normalize_arabic((with_article or pool)[0])


# --------------------------------------------------------------------------- self-tests
# Run independently: python src/text_features.py
# No network access, files, or third-party packages are required.
def run_self_tests() -> None:
    """Check text and pattern features using synthetic edge cases."""
    passed = 0

    def check(label, actual, expected):
        nonlocal passed
        assert actual == expected, f"{label}: expected {expected!r}, got {actual!r}"
        passed += 1
        print(f"PASS: {label}")

    def population_case(label, raw, **expected):
        result = parse_population(raw)
        check(label, {key: result[key] for key in expected}, expected)

    population_case("Population, year and footnote", "9,539,673 (2020)[3]",
                    population=9539673, pop_year=2020, pop_footnotes="3", pop_parse_status="ok")
    population_case("Population without year", "23,200,000", population=23200000, pop_year=None)
    population_case("Approximate population", "c. 4.5 million (2019 est.)",
                    population=4500000, pop_year=2019, pop_approx=True)
    population_case("Year prefix and metro scope", "2020: 1 234 567 (metro)",
                    population=1234567, pop_year=2020, pop_scope="metro")
    population_case("Population range midpoint", "1.2-1.5 million", population=1350000, pop_range=True)
    population_case("Arabic population digits", "١٬٢٣٤٬٥٦٧ (2020)", population=1234567, pop_year=2020)
    population_case("Zero is missing", "0", population=None, pop_parse_status="zero")
    for raw in ("-500", "−500", "-٥٠٠", "2020: -500", "-1.2 million", "-100-200"):
        population_case(f"Negative population {raw}", raw, population=None, pop_parse_status="negative_population")
    for raw in (None, "", "N/A", float("nan")):
        population_case(f"Missing population {raw!r}", raw, population=None, pop_parse_status="empty")
    population_case("No numeric value", "not reported", population=None, pop_parse_status="no_number")
    population_case("Year alone is not population", "(2020)", population=None, pop_year=2020, pop_parse_status="no_number")
    check("Arabic and Eastern Arabic digits", to_ascii_digits("١٬٢٣٤ / ۵٫۶"), "1,234 / 5.6")
    check("Footnote tokens and symbols", extract_footnotes("Cairo [1] [note 2]†"), ("Cairo", ["1", "note 2", "†"]))
    check("English keywords", find_keywords("Estimated metro population, 2020 census"), ["census", "estimate", "metro"])
    check("Arabic keywords", find_keywords("تعداد سكاني في محافظة القاهرة"), ["census", "governorate"])
    check("Keyword word boundary", find_keywords("forest"), [])
    check("Arabic normalization", normalize_arabic("  إِسْكَنْدَرِيَّة  "), "اسكندرية")
    check("Aggressive Arabic normalization", normalize_arabic("الإسكندرية", aggressive=True), "الاسكندريه")
    check("Tatweel and alef maqsura", normalize_arabic("مـوسى"), "موسي")
    check("Latin name normalization", normalize_name("Ad-Dammām (city)[2]"), "ad dammam")
    check("Arabic article variants", [name_key(n) for n in ("Al-Mansoura", "El Mansoura", "Mansoura")], ["mansoura"] * 3)
    check("Alternate name deduplication", split_alternate_names("Cairo, القاهرة, Cairo, , Al Qahirah"), ["Cairo", "القاهرة", "Al Qahirah"])
    check("Missing alternate names", split_alternate_names(None), [])
    check("Arabic name selection", pick_arabic_name("Cairo,قاهرة,القاهرة"), "القاهرة")
    check("No Arabic name", pick_arabic_name("Cairo,Al Qahirah"), "")
    check("Arabic script detection", (has_arabic("القاهرة"), has_arabic("Cairo")), (True, False))
    print(f"\nAll {passed} self-tests passed.")


if __name__ == "__main__":
    run_self_tests()
