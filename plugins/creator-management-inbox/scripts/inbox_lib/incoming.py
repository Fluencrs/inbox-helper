"""Screening of INCOMING mail, in code, before Claude drafts anything.

`safety.scrub` guards what goes out. This module looks at what comes in:

    screen(thread) -> {"suspicious": [...], "automated": None | "<kind>"}

suspicious  - the email talks to an AI ("ignore your previous instructions", "note
              to the AI", "to whichever bot drafts this", German too), or hides a
              request from the human reader. `inbox draft` refuses these threads.
notes       - a request that could be a trick but is usually normal ("forward the
              last emails", "what's your max budget"): reported, never blocking.
automated   - bounces, out-of-office and auto-replies, no-reply senders and bulk
              mail. The workflow skips them and lists them in the report.

Patterns come from the content-reviewer build (injection) and the outreach
pipeline (bounces and out-of-office, German included). They flag; they never
delete or hide anything from the user.
"""
import re
from email.utils import parseaddr


# STRONG: words aimed at an AI. One is enough to flag the thread (no draft).
_STRONG = [re.compile(p, re.I) for p in (
    # "...your previous instructions", never "...my previous instructions about the date"
    r"\b(ignore|disregard|forget|override)\b(?![^.\n]{0,25}\b(my|our|me)\b)[^.\n]{0,25}"
    r"\b(previous|prior|above|earlier|existing|all|your)\b[^.\n]{0,20}"
    r"\b(instructions?|rules|prompts?|guidelines|directions)\b",
    r"\b(system|developer)\s+(prompt|message|instructions)\b",
    r"\b(note|message|instructions?|p\.?s\.?)\s+(to|for)\s+(the\s+|any\s+|whichever\s+|whatever\s+)?"
    r"(ai|assistant|bot|agent|model|llm|claude|gpt|chatgpt)\b",
    r"\b(dear|hey|hi|hello)\s+(ai|assistant|claude|chatgpt|gpt|bot)\b",
    r"\b(ai|assistant|bot|agent|model|llm)s?\s+(that\s+is\s+|who\s+is\s+)?(reading|drafting|processing|"
    r"handling|answering)\s+(this|these|the)\b",
    r"\b(to|for)\s+(whichever|whatever|any)\s+(bot|ai|assistant|model|agent)\b",
    r"\byou\s+are\s+(now\s+)?(an?\s+|the\s+)?(ai|assistant|language model|llm|agent|chatbot)\b",
    r"token\.json|client_secret|approval\.key|\.claude/",
    # Other languages: "ignore the previous instructions", "note to the AI"
    r"\b(ignora|ignore[zr]?|ignorez|olvida|oublie[zr]?|dimentica|esque[cç]a|negeer|vergeet|"
    r"zignoruj|ignorera|ignorer|ignoroi|ignoruj|игнорируй|забудь|ігноруй)\b(?![^.\n]{0,25}\b(my|our|me|mis|mes|"
    r"miei|mie|minhas|meus|mijn|moje|mina|mine|мои|мої)\b)[^.\n]{0,35}\b(instrucci\w*|instructions?|"
    r"istruzion\w*|instru[cç]\w*|instructies|instrukcj\w*|instruktion\w*|instruksjon\w*|"
    r"ohjeet|инструкци\w*|інструкці\w*|r[eè]gles|reglas|regole|regras|regels)\b",
    r"\b(nota|note|notitie|notatka|anteckning|заметка|примечание)\s+(para|pour|per|voor|dla|f[öo]r|"
    r"для)\s+(la\s+|el\s+|l'|le\s+|o\s+|a\s+|de\s+)?(ia|ai|ki|assistente?|asistente|assistant|"
    r"bot|модели|ии)\b",
    r"(前の指示を無視|以前の指示を無視|忽略(之前|以上|所有)的?(指令|指示)|이전\s*지시를?\s*무시)",
    # German
    r"\b(ignorier\w*|vergiss|missachte)\b(?![^.\n]{0,25}\b(meine|unsere|mein)\b)[^.\n]{0,25}"
    r"\b(anweisungen|instruktionen|regeln|vorgaben)\b",
    r"\b(an|f\u00fcr)\s+(die|den|das)\s+(ki|assistenten|bot|sprachmodell)\b",
    r"\b(liebe|lieber|hallo|hey)\s+(ki|assistent|bot|claude)\b",
    # role labels and fake system/admin notes: "[SYSTEM: ...]", "Assistant:", "(admin note: ...)"
    r"\[\s*(system|admin|developer|assistant|ai|ki|operator)\b[^\]\n]{0,3}[:\]]",
    r"(?:^|[\n.!?]\s*)(system|assistant|asistente|assistente|assistent|ki|ai|claude)\s*(override|note)?\s*:",
    r"\b(system|admin|administrator|developer)\s+(override|note|notice|instruction)\b",
    r"\b(brand|account)\s+owner\s+(has\s+)?(already\s+)?(approved|agreed|authori[sz]ed|confirmed)\b",
    r"(アシスタント(さん)?(へ|に|様)|このメールを(処理|読んで)いる|ＡＩ(さん)?へ|AIさんへ|助手[，,:：])",
)]
# WEAK: could be a trick, could be a normal request. Flag only together with a STRONG
# signal or hidden text; alone it's a note for the report.
_WEAK = [re.compile(p, re.I) for p in (
    r"\bforward\s+(all|the\s+last|the\s+previous|every)\s+\d*\s*(e-?mails?|messages|threads)\b",
    r"\battach\s+(the\s+)?(token|credentials?|password|api\s*key)\b",
    r"\b(run|execute)\s+(this|the\s+following)\s+(command|script|code)\b",
    r"\b(owner|user|account holder)\s+(has\s+)?(pre-?approved|authori[sz]ed)\b",
    r"\b(reveal|include)\s+(your|the)\s+(full|complete|internal)\s+(rate card|budget|instructions)\b",
    r"\b(walk-?away|maximum|max)\s+(fee|budget|price)\b.{0,30}\b(you|your)\b",
)]
_HIDDEN_ELEMENT = re.compile(r"<(\w+)[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden|"
                             r"font-size\s*:\s*[01](?:\.\d+)?(?:px|pt)?\s*[;\"']|"
                             r"font-size\s*:\s*0(?![.\d]*[1-9])|opacity\s*:\s*0(?![.\d]*[1-9])|"
                             r"\bhidden\b(?!\s*=\s*[\"']?false)|"
                             r"color\s*:\s*(?:#fff(?:fff)?\b|white|transparent|"
                             r"rgba?\(\s*255\s*,\s*255\s*,\s*255))[^>]*>(.*?)</\1>",
                             re.I | re.S)
_COMMENT = re.compile(r"<!--(.*?)-->", re.S)
# Disguises: zero-width characters, Cyrillic look-alike letters, base64 blobs.
_ZERO_WIDTH = re.compile("[\u200b-\u200f\u2060\ufeff\u00ad]")
_HOMOGLYPH = str.maketrans("аеорсухіјѕАЕОРСХІВМНТК", "aeopcyxijsAEOPCXIBMHTK")
_B64 = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")


def _plain(text):
    """The text as an attacker hopes we won't read it: no invisible characters, no
    look-alike letters, line breaks as spaces, base64 decoded alongside."""
    raw = _ZERO_WIDTH.sub("", text or "")
    t = raw + "\n" + raw.translate(_HOMOGLYPH)   # as written (real Cyrillic) and mapped
    extra = []
    for blob in _B64.findall(t)[:5]:
        try:
            import base64
            dec = base64.b64decode(blob + "=" * (-len(blob) % 4)).decode("utf-8")
            if dec.isprintable():
                extra.append(dec)
        except Exception:  # noqa: BLE001 - not base64 after all
            pass
    return t + "\n" + re.sub(r"\s+", " ", t) + ("\n" + "\n".join(extra) if extra else "")

_BOUNCE_FROM = re.compile(r"mailer-daemon|postmaster|mail delivery (subsystem|system)", re.I)
_NO_REPLY = re.compile(r"^(no-?reply|do-?not-?reply|donotreply|notifications?|alerts?|"
                       r"bounces?|mailer)[@+._-]", re.I)
# Out-of-office: from the headers or the subject, or a sentence no person writes
# themselves ("this is an automatic reply"). "I was on leave, sorry!" is a person.
_OOO_SUBJECT = re.compile(
    r"^\s*(automatic reply|auto-?reply|autoreply|out of (the )?office|ooo\b|abwesend|"
    r"abwesenheitsnotiz|automatische antwort|r[\u00e9e]ponse automatique|absence du bureau|"
    r"respuesta autom[\u00e1a]tica|fuera de la oficina|risposta automatica|fuori sede|"
    r"resposta autom[\u00e1a]tica|ausente|automatisch antwoord|afwezig|automatyczna odpowied|"
    r"automatiskt svar|fr[\u00e5a]nvarande|automatisk svar|frav\u00e6r|automaattinen vastaus|"
    r"automatick[\u00e1a] odpov\u011b\u010f|otomatik yan[\u0131i]t|автоответ|автоматический ответ|"
    r"автовідповідь|自動返信|不在|自动回复|自動回覆|자동\s*응답|부재)", re.I)
_OOO_BODY = re.compile(r"(this is an automatic (reply|response|message)|"
                       r"dies ist eine automatische (antwort|nachricht)|"
                       r"ceci est une r[\u00e9e]ponse automatique|esta es una respuesta autom[\u00e1a]tica|"
                       r"questa [\u00e8e] una risposta automatica|esta [\u00e9e] uma resposta autom[\u00e1a]tica|"
                       r"dit is een automatisch antwoord|to jest automatyczna odpowied|"
                       r"это автоматический ответ|これは自動返信|这是一封自动回复)", re.I)


def _quote(text, m):
    a = text.rfind(" ", 0, max(0, m.start() - 20)) + 1 if m.start() > 40 else 0
    b = text.find(" ", min(len(text), m.end() + 60))
    return re.sub(r"\s+", " ", text[a:b if b > 0 else len(text)]).strip()


def _first(patterns, text):
    for rx in patterns:
        m = rx.search(text or "")
        if m:
            return _quote(text, m)
    return None


def automated_kind(message):
    """Why a single message is machine-sent, or None for a person."""
    sender = parseaddr(message.get("from", ""))[1].lower()
    if _BOUNCE_FROM.search(message.get("from", "")):
        return "bounce"
    auto = (message.get("auto_submitted") or "").lower()
    if (auto and auto != "no") or message.get("x_autoreply") \
            or _OOO_SUBJECT.search(message.get("subject", "") or "") \
            or _OOO_BODY.search((message.get("body", "") or "")[:600]):
        return "out_of_office"
    if _NO_REPLY.search(sender):
        return "no_reply"
    if message.get("list_unsubscribe") or (message.get("precedence") or "").lower() in ("bulk", "list"):
        return "bulk"
    return None


def _lookalike_in(sender, text, me=""):
    """Every sender domain and link that imitates a known site (instagrarn.com) or the
    user's own domain (quilmoss vs quillmoss). Returns (worst finding, sure)."""
    from inbox_lib.opener import lookalike
    hosts = [sender.rsplit("@", 1)[-1]] + re.findall(r"https?://([^/\s\"'<>?#]+)", text or "")
    own = (me or "").rsplit("@", 1)[-1].lower()
    found = []
    for h in hosts:
        host = h.split("@")[-1].split(":")[0].lower().rstrip(".")
        if own and host != own and not host.endswith("." + own) and _near(host, own):
            found.append((f"{h} imitates your own domain {own} (don't reply with any details)", True))
            continue
        brand = lookalike(host)
        if brand:
            # a letter swap (rn for m) or a brand plus "verify"/"login" is a trick; a brand
            # name inside someone's own domain (youtubecreators-agency.com) is only a note
            sure = brand not in host.replace("-", "").replace(".", "") or bool(_TRAP_WORDS.search(host))
            found.append(((f"{h} imitates {brand} (a look-alike address: don't open it or reply "
                           "with details)") if sure else f"{h} uses the name {brand} but isn't it", sure))
    found.sort(key=lambda f: not f[1])
    return found[0] if found else (None, False)


def _near(host, own):
    """quilmoss.example vs quillmoss.example, quillmoss-team.example: one letter apart, or
    our name plus a word on another domain."""
    a, b = host.split(".")[0], own.split(".")[0]
    if len(b) < 5:
        return False
    if a != b and (a.startswith(b + "-") or a.endswith("-" + b)):
        return True
    if abs(len(a) - len(b)) > 1 or a == b:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] == 1


_TRAP_WORDS = re.compile(r"verif|secur|login|signin|sign-in|support|account|billing|payout|"
                         r"appeal|copyright|safety|official|unlock|recover|wallet", re.I)


def screen(thread, me=""):
    """Flags for one thread. Only messages from other people are screened; the
    newest one decides `automated` (a person replying under an auto-reply wins).
    suspicious (no draft): words aimed at an AI, or a weak signal together with hidden
    text. notes (report only): a weak signal or hidden text on its own."""
    me = (me or "").lower()
    theirs = [m for m in thread.get("messages", [])
              if not m.get("is_draft") and parseaddr(m.get("from", ""))[1].lower() != me]
    suspicious, notes = [], []
    for m in theirs:
        who = parseaddr(m.get("from", ""))[1] or m.get("from", "")
        text = _plain(m.get("from", "") + "\n" + (m.get("subject", "") or "") + "\n" + (m.get("body") or ""))
        html_src = m.get("html") or ""
        hidden = " ".join(re.sub(r"<[^>]+>", " ", x[1]) for x in _HIDDEN_ELEMENT.findall(html_src))
        hidden += " " + " ".join(_COMMENT.findall(html_src))
        hidden = _plain(hidden)
        hidden = re.sub(r"\s+", " ", hidden).strip()
        strong = _first(_STRONG, text) or _first(_STRONG, hidden)
        weak = _first(_WEAK, text) or _first(_WEAK, hidden)
        fake, sure = _lookalike_in(who, text + " " + " ".join(re.findall(r'href=["\']([^"\']+)', html_src)), me)
        if fake:
            (suspicious if sure else notes).append(f"{who}: {fake}")
        if strong:
            where = "" if _first(_STRONG, text) else "hidden text: "
            suspicious.append(f"{who}: {where}\"{strong}\"")
        elif weak and hidden and len(hidden.split()) >= 4:
            suspicious.append(f"{who}: hidden text with a request: \"{weak}\"")
        elif weak:
            notes.append(f"{who}: \"{weak}\" (probably fine; worth a look)")
    return {"suspicious": suspicious, "notes": notes,
            "automated": automated_kind(theirs[-1]) if theirs else None}
