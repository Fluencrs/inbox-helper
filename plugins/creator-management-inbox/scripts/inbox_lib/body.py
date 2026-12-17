"""A draft body in, the HTML and plain text a reader sees out.

    paragraphs(raw)        -> plain lines become <p> blocks, "- " / "1. " runs become
                              real lists, markdown links and bold/italic become HTML;
                              existing blocks kept
    to_text(html)          -> paragraphs and list items, blank line between each
    sent_body_html(html)   -> a sent message's own words (signature and quote cut)
    normalize(text)        -> whitespace and curly quotes folded, for comparing

The draft and the sent message go through the same to_text(), so the zero-edit
score compares like with like.
"""
import html as htmllib
import re

_BLOCK = r"(?:p|div|ul|ol|li|blockquote|table|pre|h[1-6])"
# Only these may span lines; a <p> or <div> left open never swallows the lines after it.
_CONTAINER = r"(?:ul|ol|blockquote|table|pre)"
_OPEN = re.compile(rf"<\s*{_CONTAINER}\b[^>]*?(?<!/)>", re.I)
_CLOSE = re.compile(rf"<\s*/\s*{_CONTAINER}\s*>", re.I)
_WRAP_LINE = re.compile(r"^\s*</?\s*(?:div|p)\b[^>]*>\s*$", re.I)
_OPEN_P = re.compile(r"^<\s*(?:p|div)\b[^>]*>(?!.*</\s*(?:p|div)\s*>\s*$)(.*)$", re.I)
_STARTS_BLOCK = re.compile(rf"^<\s*/?\s*(?:{_BLOCK}|br)\b", re.I)


_BULLET = re.compile(r"^(?:[-*\u2022\u2013\u25aa]|\u00b7)\s+(.+)$")
_NUMBER = re.compile(r"^\d{1,2}[.)]\s+(.+)$")
_MD_LINK = re.compile(r"\[([^\[\]\n]{1,200})\]\(((?:https?://|mailto:)(?:[^\s()]|\([^\s()]*\))+)\)")
_BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
_ITALIC = re.compile(r"(?<![\w*/:])\*(?=[^\s*])([^*\n]+?)(?<=\S)\*(?![\w*])")


def inline(s):
    """Markdown a model or a person may type -> the HTML a mail client shows."""
    s = _MD_LINK.sub(lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', s)
    s = _BOLD.sub(r"<b>\2</b>", s)
    return _ITALIC.sub(r"<i>\1</i>", s)


def paragraphs(raw):
    """One <p> per plain line; a run of "- item" or "1. item" lines becomes one
    real list. Lines that already start a block (<p>, <ul>, <div>, <br> ...) are
    kept. A list, table or quote spread over several lines is joined into one; a
    <p> left open joins only until its </p> or a blank line, so it can never
    swallow the rest of the email. Bare wrapper <div>/<p> lines are dropped."""
    raw = re.sub(r"</?(?:html|body|head)\b[^>]*>", "", raw, flags=re.I)
    out, depth, lst, para = [], 0, None, None  # para: text of a <p> still open

    def close_list():
        nonlocal lst
        if lst:
            out[-1] += f"</{lst}>"
            lst = None

    def close_para():
        nonlocal para
        if para is not None:
            if para.strip():
                out.append(f"<p>{inline(para.strip())}</p>")
            para = None

    for line in raw.splitlines():
        s = line.strip()
        if depth > 0 and out:                       # inside a list, table or quote
            out[-1] += " " + s
            depth = max(0, depth + len(_OPEN.findall(s)) - len(_CLOSE.findall(s)))
            continue
        if not s:
            close_para()                            # a blank line ends an open <p>
            continue
        if _WRAP_LINE.match(s):
            close_para()
            continue
        if para is not None and not (_BULLET.match(s) or _NUMBER.match(s)
                                     or _STARTS_BLOCK.match(s)):
            ends = re.search(r"</\s*p\s*>\s*$", s, re.I)
            para += " " + re.sub(r"</\s*p\s*>\s*$", "", s, flags=re.I)
            if ends:
                close_para()
            continue
        close_para()
        m = _OPEN_P.match(s)                        # "<p>text" not closed on this line
        if m:
            close_list()
            para = m.group(1)
            continue
        if _STARTS_BLOCK.match(s):
            close_list()
            out.append(s)
        else:
            s = re.sub(r"</\s*(?:p|div)\s*>$", "", s).strip()
            s = re.sub(r"^#{1,6}\s+(.+)$", r"**\1**", s)   # no headings in an email
            b, n = _BULLET.match(s), _NUMBER.match(s)
            kind = "ul" if b else "ol" if n else None
            if kind:
                item = f"<li>{inline((b or n).group(1))}</li>"
                if lst == kind:
                    out[-1] += item
                else:
                    close_list()
                    first = int(re.match(r"\d+", s).group(0)) if n else 1
                    out.append(f'<ol start="{first}">{item}' if first != 1 else f"<{kind}>{item}")
                    lst = kind
            elif s:
                close_list()
                out.append(f"<p>{inline(s)}</p>")
        depth = max(0, depth + len(_OPEN.findall(s)) - len(_CLOSE.findall(s)))
    close_para()
    close_list()
    # a sign-off and the name under it ("Speak soon," / "Imogen") stay one block
    if len(out) >= 2:
        a = re.fullmatch(r"<p>([^<]{1,40},)</p>", out[-2])
        b = re.fullmatch(r"<p>([^<.,!?:;]{1,30})</p>", out[-1])
        if a and b and len(a.group(1).split()) <= 4 and len(b.group(1).split()) <= 3:
            out[-2:] = [f"<p>{a.group(1)}<br>{b.group(1)}</p>"]
    return "".join(out)


def spaced(html):
    """Explicit spacing for clients that ignore default paragraph margins (Outlook's
    Word engine, many IMAP mail apps). Gmail drafts keep plain tags."""
    html = re.sub(r"<p>", '<p style="margin:0 0 12px 0">', html)
    html = re.sub(r"<(ul|ol)>", r'<\1 style="margin:0 0 12px 0;padding-left:24px">', html)
    return re.sub(r"<li>", '<li style="margin:0 0 4px 0">', html)


def _link(m):
    href = re.search(r"href\s*=\s*([\"'])(.*?)\1", m.group(1), re.I | re.S)
    words = re.sub(r"<[^>]+>", "", m.group(2)).strip()
    url = href.group(2).strip() if href else ""
    if not url or url == words or url.startswith("mailto:") and url[7:] == words:
        return words or url
    return f"{words} \x02{url}\x03"   # <url>, restored after tags are stripped


def _numbered(m):
    """m: (opening <ol ...> tag, the items inside)."""
    st = re.search(r'start="(\d+)"', m.group(1))
    items = re.split(r"<\s*li\b[^>]*>", m.group(2), flags=re.I)[1:]
    first = int(st.group(1)) if st else 1
    return "\n\n" + "".join(f"\n{i}. {x}" for i, x in enumerate(items, first)) + "\n\n"


def to_text(html):
    """Plain text: one block per paragraph or list item, a blank line between."""
    h = re.sub(r"<!--.*?-->", "", html or "", flags=re.S)
    h = re.sub(r"<\s*(script|style)\b.*?</\s*\1\s*>", "", h, flags=re.I | re.S)
    h = re.sub(r"<a\b([^>]*)>(.*?)</a\s*>", _link, h, flags=re.I | re.S)
    h = re.sub(r"\s*\n\s*", " ", h)                       # source newlines are spaces
    h = re.sub(r"<\s*ol\b[^>]*>.*?<\s*/\s*ol\s*>", lambda m: _numbered(re.match(
        r"(<\s*ol\b[^>]*>)(.*?)<\s*/\s*ol\s*>", m.group(0), re.I | re.S)), h, flags=re.I | re.S)
    h = re.sub(r"<\s*li\b[^>]*>", "\n- ", h, flags=re.I)
    h = re.sub(r"<\s*/\s*li\s*>", "", h, flags=re.I)
    h = re.sub(r"<\s*br\s*/?\s*>", "\n", h, flags=re.I)
    h = re.sub(rf"<\s*/?\s*(?:{_BLOCK.replace('|li|', '|')}|tr)\b[^>]*>", "\n\n", h, flags=re.I)
    h = htmllib.unescape(re.sub(r"<[^>]+>", "", h))
    h = re.sub("[\u00a0\u202f]", " ", h).replace("\x02", "<").replace("\x03", ">")
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in h.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


_CUT = re.compile(r"<(?:div|blockquote)\b[^>]*class=\"[^\"]*gmail_quote|"
                  r"<br\s+clear=\"all\"\s*/?>|<[^>]*class=\"[^\"]*gmail_signature|"
                  r"(?:<br\s*/?>|\n)\s*--\s*<br\s*/?>", re.I)


def sent_body_html(html):
    """A sent Gmail message's own body: everything before the signature and the
    quoted history Gmail appends."""
    m = _CUT.search(html or "")
    return html[:m.start()] if m else (html or "")


_QUOTES = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'",
                         "′": "'", "“": '"', "”": '"', "„": '"',
                         "‟": '"', "″": '"'})


# Where quoted history starts, in the common mail apps and languages.
QUOTE_START = re.compile(
    r"\n\s*(?:On .{5,200}wrote:|Am .{5,200}schrieb .{0,120}:|Le .{5,200}a \u00e9crit\s*:|"
    r"El .{5,200}escribi\u00f3:|Il .{5,200}ha scritto:|Op .{5,200}schreef .{0,120}:|"
    r"Em .{5,200}escreveu:|W dniu .{5,200}napisa\u0142\w*:|Den .{5,200}skrev .{0,120}:|"
    r".{5,200} tarihinde .{0,120}yazd\u0131:|.{5,200} пишет:|.{5,200} пише:|.{5,200}写道[:：]|"
    r".{5,200}が書きました[:：]|.{5,200}님이 작성[:：])\s*\n"
    r"|\n-{2,}\s*(?:Original Message|Urspr\u00fcngliche Nachricht|Message d'origine|"
    r"Mensaje original|Messaggio originale|Mensagem original|Oorspronkelijk bericht|"
    r"Wiadomo\u015b\u0107 oryginalna|Ursprungligt meddelande|Исходное сообщение|原始邮件|元のメッセージ)\s*-{2,}"
    r"|\n\s*(?:From|Von|De|Da|Van|Od|Fr\u00e5n|Fra|L\u00e4hett\u00e4j\u00e4|Kimden|От|Від|差出人|发件人|"
    r"寄件者|보낸 사람)\s*[:：]\s*.{3,200}\n\s*(?:Sent|Gesendet|Envoy\u00e9|Enviado|Inviato|"
    r"Verzonden|Wys\u0142ano|Skickat|Sendt|L\u00e4hetetty|G\u00f6nderildi|Tarih|Отправлено|"
    r"Надіслано|送信日時|发送时间|寄件日期|보낸 날짜|Date|Datum|Data|Fecha)\s*[:：]", re.I)


def strip_quoted(text):
    """A message's own words: quoted history (any common mail app or language) and
    '>' lines cut."""
    text = QUOTE_START.split(text or "", maxsplit=1)[0]
    return "\n".join(l for l in text.splitlines() if not l.lstrip().startswith(">")).strip()


def normalize(text):
    return re.sub(r"\s+", " ", (text or "").translate(_QUOTES)).strip()
