"""Money and claims checks on a draft's visible text, in code.

    committed_total(text)     -> what the draft commits: (total, currency, items)
    sign_off_limit(me_md)     -> (amount, currency) from `{{SIGN_OFF_LIMIT}}` in me.md
    check(text, cards, limit) -> {"errors": [...], "warnings": [...]}

Detection is deliberately conservative. A fee is a number WITH a currency
(740 USD, $740, USD 740, 2.4k EUR). It is multiplied only by an unambiguous count
next to it: "3 x 740 USD", "3 videos at 740 USD", "740 USD each for 3 videos",
"740 USD x 3". A stated total ("1,480 USD in total", "total: 1,480 USD") is the
headline. A fee named as a past or current figure ("your current 900 USD",
"was 900 USD", "instead of 900 USD") is a reference, not a commitment.
"""
import re
import time

NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
             "both": 2,
             # de, es/pt, fr, it, nl: the counts creators write most
             "zwei": 2, "drei": 3, "vier": 4, "f\u00fcnf": 5, "dos": 2, "tres": 3, "cuatro": 4,
             "dois": 2, "duas": 2, "tr\u00eas": 3, "deux": 2, "trois": 3, "quatre": 4,
             "due": 2, "tre": 3, "quattro": 4, "twee": 2, "drie": 3, "vier": 4}
_NW = "|".join(NUM_WORDS)
CODES = ("USD|EUR|GBP|CAD|AUD|NZD|CHF|SEK|NOK|DKK|ISK|PLN|CZK|HUF|RON|BGN|INR|JPY|CNY|KRW|"
         "SGD|HKD|TWD|THB|VND|IDR|MYR|PHP|BRL|MXN|ARS|CLP|COP|PEN|ZAR|NGN|KES|EGP|AED|SAR|QAR|"
         "TRY|RUB|UAH|ILS")
# Signs that stand before the number ("$900", "R$ 1.500", "kr 1 500") and after it
# ("1.500 €", "1 500 zł", "15 000 Kč", "¥150,000" / "150,000円").
_SYM = (r"(?:US\$|CA\$|C\$|AU\$|A\$|NZ\$|S\$|HK\$|MX\$|R\$|Rs\.?|RM|Rp|\$|€|£|¥|₹|₩|₺|₽|₱|₪|฿|₫|"
        r"₦|₴|zł|kr\.?|Fr\.)")
_SYM_AFTER = (r"(?:US\$|CA\$|AU\$|NZ\$|S\$|HK\$|R\$|C\$|A\$|€|£|¥|₹|₩|₺|₽|₱|₪|฿|₫|₦|₴|zł|zl|kr\.?|Kč|"
              r"Ft|lei|Fr\.|円|元|원|\$)")
_WORDS = (r"dollars?|[Ee]uros?|pounds?|Pfund|yen|rupees?|reais|real|z[łl]oty|z[łl]otych|"
          r"kronor|krona|kroner|krone|francs?|Franken|pesos?|lira|won|rand|dirhams?|riyals?|"
          r"baht|yuan|renminbi|rubles?|roubles?|rubel|hryvnias?|forint|korun[ay]?|ringgit|"
          r"rupiah|shekels?|naira|ユーロ|欧元|歐元|유로|ドル|美元|달러|ポンド|英镑|ウォン|ルピー")
# Thousands: "," "." a space (normal, no-break or narrow) or an apostrophe ("1'500",
# "1’500" in Switzerland); India groups in twos ("1,50,000"); a trailing ",-" / ".-" /
# ".–" means "no cents" ("2.400,- €", "CHF 1'500.–").
_NUM = (r"\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d{1,2})?(?!\d)"
        r"|\d{1,3}(?:[,.   '’]\d{3})+(?:[.,]\d{1,2}|[.,][-–])?(?!\d)"
        r"|\d+(?:[.,]\d{1,2}|[.,][-–])?(?!\d)")
# Shorthand multipliers: 1.5k, 2 Tsd., 1.5 lakh, 2 crore, 15万, 50만, 3千
_MULT = r"(?:\s?(?:(?:[kK]|lakhs?|lacs?|crores?)\b|[Tt]sd\.?(?!\w))|万|千|만|천)"
FEE = re.compile(
    rf"(?:(?P<sym>{_SYM})\s?(?P<n1>{_NUM})(?P<k1>{_MULT})?(?:\s?(?P<code1>{CODES})\b)?"
    rf"|\b(?P<code2>{CODES})\s?(?P<n2>{_NUM})(?P<k2>{_MULT})?"
    rf"|(?<![0-9A-Za-z_\u00c0-\u024f\u0370-\u04ff.,$€£¥₹])(?P<n3>{_NUM})(?P<k3>{_MULT})?\s?"
    rf"(?:(?P<code3>{CODES})(?:\b|(?=[\u3040-\u9fff\uac00-\ud7af]))|(?P<sym3>{_SYM_AFTER})"
    rf"|(?P<word>{_WORDS})(?:\b|(?<=[\u3040-\u9fff\uac00-\ud7af]))))")
_UNITS = (r"(?:videos?|integrations?|posts?|reels?|shorts?|tiktoks?|stories|story|pieces?|"
          r"deliverables?|uploads?|episodes?|mentions?|spots?|slots?|segments?|carousels?|"
          r"newsletters?|clips?|dedicateds?|streams?|lives?|v[\u00edi]deos?|vid[\u00e9e]os?|"
          r"beitr[\u00e4a]ge|beitrag|publicaciones|publicaci[\u00f3o]n|publications?|"
          r"pubblicazioni|historias|filmy|film\u00f3w|filmpjes|видео)")
# A count is never half of a range or a duration: "60-90 second", "a 30-day window".
_COUNT = (rf"(?<!\d[-–])(?P<n>\d+|{_NW})(?!\s*(?:[-–]|to)\s*\d)"
          r"(?!\s*-?\s*(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?"
          r"|%|percent)\b)")
# Left of a fee: "3 x [up to 4 words] [at|for|@]" or "3 [up to 3 words] videos [at|for|:]".
_LEFT_X = re.compile(rf"\b{_COUNT}\s*[x×]\s*(?:[A-Za-z][\w'-]*\s+){{0,4}}?(?:(?:at|for|@)\s*)?$", re.I)
_LEFT_UNITS = re.compile(rf"\b{_COUNT}\s+(?:(?!(?:\d+|{_NW})\s)[A-Za-z0-9][\w'\-–]*\s+){{0,3}}?{_UNITS}\s*"
                         r"(?:(?:,|f\u00fcr|for|por|pour)\s+(?=je\b|jeweils\b|à))?(?P<prep>jeweils|at|for|@|of|:|-|,|\u00e0|a|je|zu|f\u00fcr|por|pour|per|voor|"
                         r"za|po|по)?\s*$", re.I)
# Right of a fee: "each", "per video", "x 3", "each for 3 videos".
_EACH = re.compile(rf"^\s*(?:each|apiece|je(?:weils)?|cada\s+uno|cada\s+una|cada|chacun[e]?|"
                   rf"ciascun[oa]|l'uno|per\s+stuk|za\s+sztuk\u0119|ka\u017cdy|за\s+штуку|"
                   rf"pro\s+(?:st\u00fcck|{_UNITS})|"
                   rf"per\s+(?:{_UNITS}|piece|one)|/\s*{_UNITS})\b", re.I)
_RIGHT_X = re.compile(r"^\s*(?:\(?税[込抜別]\)?\s*)?(?:(?:each|per\s+\w+)\s*)?[x×]\s*(?P<n>\d+)"
                      r"(?:\b|(?=[本個件回つ]))", re.I)
_LEFT_JA = re.compile(r"(?P<n>\d+)\s*(?:本|個|件|回|投稿|つ)(?P<total>で|分で|合計)?\s*$")
_TAX_TOTAL = re.compile(r"(?:税込|税抜|税別|合計|総額|=)\s*$")
_RIGHT_UNITS = re.compile(rf"^\s*(?:each|apiece|per\s+\w+)\s+(?:for|across|over|on)\s+"
                          rf"(?:the\s+|all\s+)?{_COUNT}\s+(?:[A-Za-z][\w'-]*\s+){{0,3}}?{_UNITS}",
                          re.I)
_TOTAL_LEFT = re.compile(r"(?:\btotal(?:\s+(?:of|is|comes\s+to|would\s+be|fee))?|\bin\s+total|"
                         r"\bzusammen|\binsgesamt|\bgesamt|\ben\s+total|\ben\s+tout|\bin\s+totale|"
                         r"\bno\s+total|\bem\s+total|\bsamen|\bw\s+sumie|合計|合わせて|总共|합계|"
                         r"\baltogether|\boverall|\bcombined|\bpackage(?:\s+(?:of|is|at|for))?|=|"
                         r"\bcomes\s+to|\badds\s+up\s+to|\bsum\s+of)\s*[:\-]?\s*(?:is\s+)?$", re.I)
_TOTAL_RIGHT = re.compile(r"^\s*(?:in\s+total|in\s+all|total|altogether|overall|combined|all[- ]in|"
                          r"zusammen|insgesamt|gesamt|en\s+total|au\s+total|in\s+totale|no\s+total|em\s+total|"
                          r"for\s+(?:the\s+)?(?:whole|full|entire)\s+(?:package|deal|round)|"
                          r"for\s+(?:all|both)\b"
                          rf"|for\s+(?:the\s+|all\s+)?(?:{_NW}|\d+)\b(?!\s*(?:[-–x×]|to\b)))", re.I)
_REFERENCE = re.compile(r"\b(?:current(?:ly)?|previous(?:ly)?|old|was|were|instead\s+of|"
                        r"down\s+from|up\s+from|compared\s+(?:to|with)|versus|vs\.?|"
                        # the creator's own figure named back: "you asked for £700", "your rate of"
                        r"you\s+(?:asked\s+for|quoted|proposed|suggested|mentioned|requested|wanted)|"
                        r"du\s+(?:hast|wolltest))\s*"
                        r"(?:(?:rate|fee|price|of|at|is|was|the|your|our|my|a|an)\s+){0,3}$", re.I)
# "your rate of £700 - we can offer £450": their figure, when we name our own next to it.
_THEIRS = re.compile(r"\b(?:your|dein(?:e|en)?|tu|ton|votre)\s+(?:rate|ask|quote|fee|price|proposal|figure|"
                     r"preis|satz|angebot|tarifa|precio|propuesta|tarif)(?:\s+(?:of|von|de))?\s*$", re.I)
# "$2,400 is your usual rate": their figure, named back, not our offer.
_REFERENCE_RIGHT = re.compile(r"^\s*(?:(?:is|was|were)\s+(?:your|their|his|her)\s+(?:usual\s+|normal\s+|"
                              r"standard\s+|current\s+|regular\s+|typical\s+)?(?:rate|fee|price)"
                              # "2,400 USD is a bit out of range": their figure judged, not offered.
                              r"|(?:is|was|would\s+be|feels|sits)\s+(?:a\s+(?:bit|little)\s+|well\s+|far\s+|"
                              r"way\s+|quite\s+|still\s+|just\s+)?(?:out\s+of\s+(?:range|budget|reach)|above|"
                              r"over|beyond|outside|more\s+than|higher\s+than|too\s+(?:high|much|steep)))",
                              re.I)
# "At 900 USD a video, the bar was 40": conversion-bar math, not an offer.
_BAR = re.compile(r"\b(?:bar|break-?even|threshold)\b", re.I)
_AT_LEFT = re.compile(r"\bat\s+(?:your\s+|the\s+|a\s+|our\s+)?$", re.I)
# "spend capped at 5,000 USD per post per 30 days": an ad-spend cap, not a fee to the creator.
_SPEND = re.compile(r"\b(?:ad\s+)?spend\b|\bad\s+budget\b|\bmedia\s+budget\b", re.I)
_CAP_LEFT = re.compile(r"\b(?:capped\s+at|cap\s+(?:of|at)|limit(?:ed)?\s+(?:of|to|at)|"
                       r"max(?:imum)?\s+(?:of|at)?|up\s+to)\s*$", re.I)
_PER_PERIOD_RIGHT = re.compile(r"^\s*(?:per|a|/|every)\s+(?:\w+\s+){0,3}?(?:\d+\s*)?"
                               r"(?:days?|weeks?|months?|flights?)\b", re.I)
# "- Video 2: 740 USD": an itemized line keeps its own label, so two equal fees
# on two labelled lines are two deliverables, not one fee said twice.
_LABEL = re.compile(r"^\W*(?P<label>[A-Za-z][^:\n]{0,40}):\s*$")
_SIGNOFF_LINE = re.compile(r"\[\s*DO FIRST\s*:\s*get\s+sign-?off\b[^\[\]\n]*\]", re.I)
_DO_FIRST = re.compile(r"\[\s*DO FIRST\b[^\[\]\n]*\]", re.I)
_FILL_INS = re.compile(r"\[[^\[\]\n]*\]")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)

DOLLARS = {"USD", "CAD", "AUD", "NZD", "SGD", "HKD"}

# Rule done-claims, in code: past-tense claims that an action happened.
DONE_CLAIM = re.compile(
    r"\bpayment(?:'s|\s+is|\s+has\s+been|\s+was)?\s+(?:now\s+|already\s+|just\s+)?"
    r"on\s+(?:its|the)\s+way\b"
    r"|\bpayment\s+(?:has\s+been\s+|was\s+|'s\s+been\s+)?(?:now\s+|already\s+|just\s+)?"
    r"(?:sent|triggered|processed|released|initiated)\b"
    r"(?!\s+(?:within|after|once|when|upon|as\s+soon|every|each|in\s+\d|\d))"
    r"|\b(?:it|that|this|everything|all)(?:'s|\s+is|\s+has\s+been|'s\s+been)\s+"
    r"(?:now\s+|all\s+|already\s+)?(?:logged|updated|added|unlocked|upgraded)\b"
    r"(?!\s+(?:daily|weekly|monthly|hourly|every|each|in\s+real[- ]time|automatically|"
    r"live|regularly|once|when|whenever|after|within|value))"
    r"|\bI(?:'ve|\s+have)\s+(?:just\s+|already\s+|now\s+)?"
    r"(?:logged|updated|added|unlocked|upgraded)\b"
    r"(?!\s+(?:a\s+few\s+|a\s+couple\s+of\s+|some\s+|my\s+|the\s+|two\s+|three\s+)?"
    r"(?:notes?|comments?|feedback|thoughts|timestamps?|suggestions?|edits?|questions?|"
    r"details?|links?|points?)\b)"
    r"|\bjust\s+(?:logged|updated)\b", re.I)
_HERE = re.compile(r"\b(?:below|above|inline|in\s+this\s+email)\b", re.I)
_IF = re.compile(r"\b(?:once|when|whenever|after|as\s+soon\s+as|if|until|before)\s+$", re.I)


MULTIPLIERS = {"k": 1e3, "tsd": 1e3, "lakh": 1e5, "lac": 1e5, "crore": 1e7,
               "万": 1e4, "千": 1e3, "만": 1e4, "천": 1e3}


def _mult(k):
    """k: a multiplier word from the text ("k", "lakh", "万"), True (= thousand), or None."""
    if k is True:
        return 1e3
    if not k:
        return 1
    k = k.strip().lower().rstrip(".s")
    return next((v for w, v in MULTIPLIERS.items() if k.startswith(w)), 1)


def parse_number(s, k=False):
    s = re.sub(r"[.,][-\u2013]$", "", s.strip())
    s = re.sub(r"[ \u00a0\u202f'\u2019]", "", s)
    if re.fullmatch(r"\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d{1,2})?", s):   # India: 1,50,000
        return float(s.replace(",", "")) * _mult(k)
    if re.fullmatch(r"\d{1,3}([,.])\d{3}(?:\1\d{3})*(?:[.,]\d{1,2})?", s):
        sep = s[len(re.match(r"\d+", s).group(0))]
        whole, _, dec = s.replace(sep, "\x00").partition("." if sep == "," else ",")
        x = float(whole.replace("\x00", "") + ("." + dec if dec else ""))
    else:
        x = float(s.replace(",", "."))
    return x * _mult(k)


SIGN_ISO = {"US$": "USD", "CA$": "CAD", "C$": "CAD", "AU$": "AUD", "A$": "AUD", "NZ$": "NZD",
            "S$": "SGD", "HK$": "HKD", "MX$": "MXN", "R$": "BRL", "€": "EUR", "£": "GBP",
            "¥": "JPY", "円": "JPY", "元": "CNY", "₹": "INR", "Rs": "INR", "Rs.": "INR",
            "₩": "KRW", "원": "KRW", "₺": "TRY", "₽": "RUB", "₱": "PHP", "₪": "ILS", "฿": "THB",
            "₫": "VND", "₦": "NGN", "₴": "UAH", "zł": "PLN", "zl": "PLN", "Kč": "CZK",
            "Ft": "HUF", "lei": "RON", "RM": "MYR", "Rp": "IDR", "Fr.": "CHF",
            "kr": "kr", "kr.": "kr"}   # kr: SEK, NOK, DKK or ISK - the profile decides
WORD_ISO = (("dollar", "$"), ("euro", "EUR"), ("pound", "GBP"), ("pfund", "GBP"), ("yen", "JPY"),
            ("rupiah", "IDR"), ("rupee", "INR"), ("real", "BRL"), ("reais", "BRL"),
            ("zloty", "PLN"), ("złot", "PLN"), ("kron", "kr"), ("franc", "CHF"), ("franken", "CHF"),
            ("peso", "peso"), ("lira", "TRY"), ("won", "KRW"), ("rand", "ZAR"),
            ("dirham", "AED"), ("riyal", "SAR"), ("baht", "THB"), ("yuan", "CNY"),
            ("renminbi", "CNY"), ("rub", "RUB"), ("roubl", "RUB"), ("hryvnia", "UAH"),
            ("forint", "HUF"), ("korun", "CZK"), ("ringgit", "MYR"), ("shekel", "ILS"),
            ("naira", "NGN"), ("ユーロ", "EUR"), ("欧元", "EUR"), ("歐元", "EUR"), ("유로", "EUR"),
            ("ドル", "$"), ("美元", "USD"), ("달러", "$"), ("ポンド", "GBP"), ("英镑", "GBP"),
            ("ウォン", "KRW"), ("ルピー", "INR"))


def _currency(m):
    code = m.group("code1") or m.group("code2") or m.group("code3")
    if code:
        return code.upper()
    sym = (m.group("sym") or m.group("sym3") or "").strip()
    word = (m.group("word") or "").lower()
    if word:
        return next((iso for w, iso in WORD_ISO if word.startswith(w)), "$")
    return SIGN_ISO.get(sym, "$")


def currency_of(label):
    """"€", "eur", "EUR (€)", "euros" -> "EUR"; "" when it names no currency."""
    label = (label or "").strip()
    m = re.search(rf"\b({CODES})\b", label.upper())
    if m:
        return m.group(1)
    f = fee_mentions("1 " + label) or fee_mentions(label + " 1")
    return f[0]["currency"] if f else ""


def same_currency(a, b):
    if not a or not b or a == b:
        return True
    if "kr" in (a, b) and {a, b} - {"kr"} <= {"SEK", "NOK", "DKK", "ISK"}:
        return True
    return {a, b} <= DOLLARS | {"$"} and "$" in (a, b)


def _count(word):
    return int(word) if word.isdigit() else NUM_WORDS[word.lower()]


_CJK_AMOUNT = re.compile(r"(?P<oku>\d+(?:\.\d+)?)億(?:(?P<man1>\d+(?:\.\d+)?)万)?"
                         r"|(?P<man>\d+(?:\.\d+)?)万(?P<rest>\d{1,4}(?:,\d{3})?|\d千)(?![\d万])")


def _cjk(text):
    """Full-width signs and digits to plain ones (￥, ＝, １５), and compound amounts to one
    number: 16万5,000円 -> 165000円, 1億2000万 -> 120000000. Tax notes kept."""
    import unicodedata
    text = unicodedata.normalize("NFKC", text)

    def one(m):
        if m.group("oku"):
            n = float(m.group("oku")) * 1e8 + float(m.group("man1") or 0) * 1e4
        else:
            rest = m.group("rest")
            rest = float(rest[:-1]) * 1000 if rest.endswith("千") else float(rest.replace(",", ""))
            n = float(m.group("man")) * 1e4 + rest
        return str(int(n))
    return _CJK_AMOUNT.sub(one, text)


def _segments(text):
    """Sentences and lines: a count never multiplies a fee across a full stop."""
    text = _FILL_INS.sub(" ", _URL.sub(" ", _cjk(text)))
    for line in text.splitlines():
        # never split after an abbreviation that belongs to an amount ("Rs. 1,50,000",
        # "2 Tsd. €", "1'500 Fr.") or a short one like "e.g." / "z.B."
        for seg in re.split(r"(?<!\bRs\.)(?<!\bTsd\.)(?<!\btsd\.)(?<!\bFr\.)(?<!\bkr\.)"
                            r"(?<!\b[a-zA-Z]\.[a-zA-Z]\.)(?<=[.!?;])\s+", line):
            if seg.strip():
                yield seg


def fee_mentions(text):
    """Every fee in the text: {amount, currency, n, kind, text}. kind is
    multiplied (n x amount), total, single or reference."""
    out = []
    for seg in _segments(text):
        for m in FEE.finditer(seg):
            n_raw = m.group("n1") or m.group("n2") or m.group("n3")
            k = m.group("k1") or m.group("k2") or m.group("k3")
            try:
                amount = parse_number(n_raw, k)
            except ValueError:
                continue
            left, right = seg[:m.start()], seg[m.end():]
            label = _LABEL.match(left)
            item = {"amount": amount, "currency": _currency(m), "n": 1, "kind": "single",
                    "text": m.group(0).strip(),
                    "label": label.group("label").strip().lower() if label else None}
            lx, lu = _LEFT_X.search(left), _LEFT_UNITS.search(left)
            rx, ru = _RIGHT_X.match(right), _RIGHT_UNITS.match(right)
            start = m.start()
            if lx:
                item.update(n=_count(lx.group("n")), kind="multiplied")
                start = lx.start()
            elif lu:
                each = (lu.group("prep") or "").lower() in ("at", "@", "\u00e0", "a", "je", "zu", "po", "по") \
                    or _EACH.match(right)
                n = _count(lu.group("n"))
                # "one reel for 700" is one line of the deal, not its headline total
                item.update(n=n, kind="multiplied" if (each or n == 1) and not _TOTAL_RIGHT.match(right)
                            else "total")
                start = lu.start()
            elif rx:
                item.update(n=_count(rx.group("n")), kind="multiplied")
            elif ru:
                item.update(n=_count(ru.group("n")), kind="multiplied")
            elif _LEFT_JA.search(left):
                ja = _LEFT_JA.search(left)
                if ja.group("total"):
                    item.update(n=int(ja.group("n")), kind="total")
                start = ja.start()
            elif _TOTAL_LEFT.search(left) or _TOTAL_RIGHT.match(right) or _TAX_TOTAL.search(left):
                item["kind"] = "total"
            if (_REFERENCE.search(seg[:start]) or _REFERENCE_RIGHT.match(right)
                    or (_BAR.search(seg) and _AT_LEFT.search(left))
                    or (_SPEND.search(seg) and (_CAP_LEFT.search(left)
                                                or _PER_PERIOD_RIGHT.match(right)))):
                item["kind"] = "reference"
            item["theirs"] = bool(_THEIRS.search(left))
            if item["kind"] == "multiplied" and item["n"] < 2:
                item["kind"] = "single"
            if item["kind"] == "multiplied":
                item["text"] = f"{item['n']} x {item['text']}"
            out.append(item)
    return out


def committed_total(text, currency=None):
    """(total, items) for the fees in `currency` (any, when None). The headline
    total wins when it is the largest figure; otherwise multiplied lines plus
    distinct other fees add up. Restatements of a line's unit price or of a
    total are not counted twice."""
    ms = [f for f in fee_mentions(text) if f["kind"] != "reference"
          and same_currency(f["currency"], currency)]
    if any(f.get("theirs") for f in ms) and not all(f.get("theirs") for f in ms):
        ms = [f for f in ms if not f.get("theirs")]   # their figure named next to our own
    multiplied, seen = [], set()
    for f in ms:
        key = (f["n"], f["amount"])
        if f["kind"] == "multiplied" and key not in seen:
            seen.add(key)
            multiplied.append(f)
    totals = [f for f in ms if f["kind"] == "total"]
    units = {f["amount"] for f in multiplied}
    whole = {f["n"] * f["amount"] for f in multiplied} | {f["amount"] for f in totals}
    singles, keys = [], set()
    for f in ms:
        key = (f["label"], f["amount"])
        if f["kind"] == "single" and f["amount"] not in units | whole and key not in keys:
            keys.add(key)
            singles.append(f)
    lines = sum(f["n"] * f["amount"] for f in multiplied) + sum(f["amount"] for f in singles)
    top = max([f["amount"] for f in totals] or [0])
    return max(top, lines), (multiplied + singles) or [f for f in totals if f["amount"] == top][:1]


def sign_off_limit(me_text):
    """(amount, currency) from the `{{SIGN_OFF_LIMIT}}` line of me.md, or None
    while it is TODO, none or missing."""
    m = re.search(r"`?\{\{SIGN_OFF_LIMIT\}\}`?\s*:\s*(.+)", me_text or "")
    if not m or re.match(r"\s*(todo|none)\b", m.group(1), re.I):
        return None
    value = m.group(1)
    f = FEE.search(value)
    if f:
        n_raw = f.group("n1") or f.group("n2") or f.group("n3")
        return parse_number(n_raw, f.group("k1") or f.group("k2") or f.group("k3")), \
            _currency(f)
    n = re.search(_NUM, value)
    return (parse_number(n.group(0)), None) if n else None


def _fmt(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".") if x % 1 else f"{x:,.0f}"


def _numbers(text):
    """Numbers a reader sees, outside URLs and fill-in lines. Bare numbers under
    100 and four-digit years are skipped (durations, counts, dates)."""
    out = []
    for seg in _segments(text):
        fees = {(m.start(), m.end()) for m in FEE.finditer(seg)}
        for m in re.finditer(rf"(?<![\w.,])(?P<n>{_NUM})(?P<k>[kK]\b)?", seg):
            try:
                x = parse_number(m.group("n"), bool(m.group("k")))
            except ValueError:
                continue
            money = any(a <= m.start() < b for a, b in fees)
            year = re.fullmatch(r"(19|20)\d\d", m.group("n"))
            if money or (x >= 100 and not year):
                out.append((x, m.group(0)))
    return out


def check(text, cards=(), limit=False):
    """Errors for a private MAX in the draft, a total over the sign-off limit
    without its DO FIRST line, and a done-claim without a DO FIRST line.
    limit: (amount, currency), None (me.md has none: warn) or False (skip)."""
    errors, warnings = [], []
    public = {v for c in cards for v in c.get("public", [])}
    for value, raw in _numbers(text):
        for c in cards:
            if value == c.get("max"):
                when = time.strftime("%H:%M", time.localtime(c.get("ts", 0)))
                if value in public:
                    warnings.append(f"{raw} is the private MAX of the {c['format']} card "
                                    f"printed at {when} and also another card's offer - "
                                    "make sure this draft goes to that other creator")
                else:
                    errors.append(f"{raw} is the private MAX of the {c['format']} card "
                                  f"printed at {when}: MAX never goes to a creator - use "
                                  "that card's OPEN, TARGET or a ladder step")
                break

    if limit:
        amount, cur = limit
        total, items = committed_total(text, cur)
        if total > amount and not _SIGNOFF_LINE.search(text):
            t, lim = " ".join(filter(None, (_fmt(total), cur))), \
                " ".join(filter(None, (_fmt(amount), cur)))
            detail = " + ".join(f["text"] for f in items)
            errors.append(
                f"this draft commits {t} ({detail}), above the {lim} sign-off limit in "
                f"me.md: add `[DO FIRST: get sign-off for {t} - then delete this line]` "
                "where the total sits, or bring the total under the limit (rule signoff-total)")
        other = sorted({f["currency"] for f in fee_mentions(text)
                        if f["kind"] != "reference" and not same_currency(f["currency"], cur)})
        if other:
            warnings.append(f"fees in {', '.join(other)} can't be checked against the sign-off "
                            "limit in me.md (another currency) - check the total by hand")
    elif limit is None and any(f["kind"] != "reference" for f in fee_mentions(text)):
        warnings.append("me.md has no `{{SIGN_OFF_LIMIT}}` yet - the deal total was not checked")

    pending = [x for x in _DO_FIRST.findall(text) if not _SIGNOFF_LINE.fullmatch(x)]
    if not pending:
        for seg in _segments(text):
            for m in DONE_CLAIM.finditer(seg):
                if _IF.search(seg[:m.start()]) or (
                        m.group(0).lower().startswith("i") and _HERE.search(seg[m.end():])):
                    continue
                errors.append(
                    f'the draft says "{m.group(0)}": a draft calls an action done only once '
                    "it is done (rule done-claims) - add `[DO FIRST: <the action> - then "
                    "delete this line]` where the claim sits, or say it as pending")
    return {"errors": errors, "warnings": warnings}
