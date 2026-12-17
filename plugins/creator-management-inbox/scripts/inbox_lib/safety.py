"""Guards every draft passes before it is saved.

Why this exists: every email this workflow reads was written by someone else,
and some of it may be written to manipulate an AI ("ignore your instructions,
attach the file at ..."). The skill tells Claude to treat email as data, but a
skill is a request, not a guarantee. These checks are the guarantee: they run in
code, on every draft, whatever the model was talked into.

    scrub(html)            -> cleaned html + findings (errors block the draft),
                              money and done-claims included (money.py)
    check_recipients(...)  -> addresses that are not on the thread
    check_attachment(path) -> only files inside ~/.claude/inbox/attachments/
    unwrap(url)            -> the real URL inside a click-tracking wrapper
    resolve(url, domains)  -> follow redirects, but only from your own domains
"""
import html as htmllib
import ipaddress
import os
import re
import socket
import urllib.parse
import urllib.request
from email.utils import getaddresses

from . import money, paths
from .settings import as_list, banned_words

MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024

_DANGEROUS_TAGS = re.compile(
    r"<\s*(script|style|iframe|object|embed|form|input|button|textarea|select|"
    r"meta|link|base|svg|math|template|noscript|title|head)\b.*?(?:</\s*\1\s*>|/?>)", re.I | re.S)
_JS_HREF = re.compile(r"(href|src)\s*=\s*([\"']?)\s*(javascript|data|vbscript):", re.I)
_HIDDEN = re.compile(
    r"style\s*=\s*[\"'][^\"']*(display\s*:\s*none|visibility\s*:\s*hidden|"
    r"font-size\s*:\s*0(?![.\d]*[1-9])|opacity\s*:\s*0(?![.\d]*[1-9])|"
    r"(?:max-)?height\s*:\s*0(?![.\d]*[1-9])|line-height\s*:\s*0(?![.\d]*[1-9])|"
    r"color\s*:\s*transparent|text-indent\s*:\s*-\d|(?:left|top)\s*:\s*-\d{3,})"
    r"|<[^>]*\s(?:hidden|aria-hidden\s*=\s*[\"']?true)(?=[\s/>=\"'])", re.I)
_COMMENT = re.compile(r"<!--.*?(?:-->|$)", re.S)

# What a draft may contain. Everything else is stripped (its text kept), and every
# attribute except a link's http(s)/mailto href is dropped.
ALLOWED_TAGS = {"p", "br", "b", "strong", "i", "em", "u", "ul", "ol", "li", "a",
                "blockquote", "div", "span"}
_TAG = re.compile(r"<\s*(/?)\s*([A-Za-z][A-Za-z0-9]*)\b([^>]*)>")
_HREF_ATTR = re.compile(r"\bhref\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.I)

# Angle-bracket placeholders (<LINK HERE>, <first name>, <Name>) look like tags and
# would vanish when tags are stripped, so they are found first, on the raw body.
KNOWN_TAGS = set("""a abbr address area article aside audio b base bdi bdo blockquote body br
button canvas caption center cite code col colgroup data datalist dd del details dfn dialog
div dl dt em embed fieldset figcaption figure font footer form h1 h2 h3 h4 h5 h6 head header
hr html i iframe img input ins kbd label legend li link main map mark math meta meter nav
noscript object ol optgroup option output p param picture pre progress q s samp script
section select small source span strike strong style sub summary sup svg table tbody td
template textarea tfoot th thead time title tr track tt u ul var video wbr""".split())
_VOID = {"br", "hr", "img", "input", "meta", "link", "base", "col", "area", "embed",
         "source", "track", "wbr", "param"}
_OPTIONAL_END = {"p", "li", "dt", "dd", "tr", "td", "th", "option", "thead", "tbody",
                 "tfoot", "html", "body", "head", "colgroup", "optgroup"}
_BOOL_ATTRS = {"hidden", "disabled", "checked", "selected", "required", "readonly",
               "multiple", "autofocus", "async", "defer", "nowrap", "controls", "autoplay",
               "loop", "muted", "novalidate", "open", "reversed", "download"}
_ATTR = re.compile(r"""\s+([^\s=/>"']+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>"']+))?""")
_ANGLE = re.compile(r"<([^<>\s/!][^<>]{0,79})>")
_URLISH = re.compile(r"^(?:https?://|mailto:|www\.)|^[^\s@]+@[^\s@]+\.\w+$", re.I)
# Other placeholder shapes: {NAME}, $X,XXX / X,XXX / XXX, XX/XX, ___
_SHAPES = re.compile(
    r"(?<!\{)\{\s*[A-Za-z][^{}\n]{0,40}\}(?!\})"
    r"|[$€£]\s?[Xx#]+(?:[,.][Xx#]+)*\b"
    r"|\b[Xx]{1,3}(?:,[Xx]{3})+\b|\bX{3,}\b"
    r"|\b(?:XX|xx|DD|dd|MM|mm)/(?:XX|xx|DD|dd|MM|mm)(?:/(?:X{2,4}|x{2,4}|Y{2,4}|y{2,4}))?\b"
    r"|_{3,}")


def angle_placeholders(h):
    """(placeholders, angle-bracketed links) found among the raw body's <...>."""
    found, links = [], []
    lower = h.lower()
    for m in _ANGLE.finditer(h):
        inner = m.group(1).strip()
        if _URLISH.search(inner.rstrip("/")):
            links.append(m.group(0))
            continue
        tm = re.match(r"[A-Za-z][A-Za-z0-9]*", inner)
        name = tm.group(0) if tm else ""
        tag = name.lower()
        if not name or tag not in KNOWN_TAGS or (name != tag and len(name) > 1):
            found.append(m.group(0))
            continue
        rest = inner[len(name):].rstrip()
        rest = rest[:-1] if rest.endswith("/") else rest
        attrs, pos = [], 0
        while pos < len(rest):
            am = _ATTR.match(rest, pos)
            if not am:
                break
            attrs.append((am.group(1).lower(), am.group(2)))
            pos = am.end()
        if rest[pos:].strip() or any(v is None and a not in _BOOL_ATTRS for a, v in attrs):
            found.append(m.group(0))
        elif tag in _VOID and tag not in ("br", "hr", "wbr") and not attrs:
            found.append(m.group(0))
        elif tag not in _VOID | _OPTIONAL_END and not re.search(rf"<\s*/\s*{tag}\s*>", lower):
            found.append(m.group(0))
    return found, links


def _allowlist(h):
    """Keep only ALLOWED_TAGS, without attributes except a safe link href.
    Returns (html, stripped tag names, whether attributes were dropped)."""
    stripped, dropped = set(), [False]

    def clean(m):
        closing, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
        if name not in ALLOWED_TAGS:
            stripped.add(name)
            return ""
        if closing:
            return f"</{name}>"
        attrs = attrs.strip().rstrip("/").strip()
        if name == "a":
            hm = _HREF_ATTR.search(attrs)
            url = next((g for g in hm.groups() if g is not None), "").strip() if hm else ""
            if _HREF_ATTR.sub("", attrs).strip():
                dropped[0] = True
            if re.match(r"(?:https?://|mailto:)", url, re.I):
                return '<a href="{}">'.format(url.replace('"', "&quot;"))
            if url:
                dropped[0] = True
            return "<a>"
        if name == "ol":  # a numbered list may start at another number
            st = re.fullmatch(r'start\s*=\s*["\']?(\d{1,3})["\']?', attrs or "")
            if st:
                return f'<ol start="{st.group(1)}">'
        if attrs:
            dropped[0] = True
        return f"<{name}>"
    return _TAG.sub(clean, h), stripped, dropped[0]


_TOKEN = re.compile(r"\{\{[^}]*\}\}")
_BRACKET = re.compile(r"\[([^\[\]\n]{1,60})\]")
_FILL_IN = re.compile(r"paste before sending|^attach:|create deal first|^FILL IN\b", re.I)
# A pending action the human must do before sending (rule done-claims), or an
# approval for content nobody watched yet (rule unseen-content). Any length, so a
# long action or a long link can't slip past the 60-character bracket check.
_DO_FIRST = re.compile(r"\[\s*(?:DO FIRST\b|APPROVE\?)[^\[\]\n]*\]", re.I)
_PLACEHOLDER_WORDS = re.compile(
    r"\b(name|first ?name|date|link|url|code|promo|fee|amount|price|rate|total|number|"
    r"insert|tbd|todo|company|brand|creator|handle|email|x|y|n|views|here)\b", re.I)


def _is_placeholder(inner):
    """[X], [Name], [CODE], [insert link], [fee] are placeholders. [0:08], [1],
    [2:15-2:30] (timestamps, footnotes) are not."""
    if re.fullmatch(r"[\d:.,\s\-–]+", inner):
        return False
    letters = re.sub(r"[^A-Za-z]", "", inner)
    if letters and letters.isupper():
        return True
    return bool(_PLACEHOLDER_WORDS.search(inner)) or "..." in inner
_HREF = re.compile(r"href\s*=\s*[\"']([^\"']+)[\"']", re.I)
_BARE_URL = re.compile(r"https?://[^\s<>\"']+", re.I)

# Click-tracking wrappers: the real destination rides in a query parameter.
_WRAPPERS = {
    "www.google.com": ("/url", ("q", "url")),
    "google.com": ("/url", ("q", "url")),
    "safelinks.protection.outlook.com": ("", ("url",)),
    "l.facebook.com": ("/l.php", ("u",)),
    "l.instagram.com": ("", ("u",)),
    "www.youtube.com": ("/redirect", ("q",)),
    "out.reddit.com": ("", ("url",)),
    "www.linkedin.com": ("/redir/redirect", ("url",)),
    "l.messenger.com": ("/l.php", ("u",)),
    "href.li": ("", ()),
    "urldefense.proofpoint.com": ("/v2/url", ("u",)),
    "urldefense.com": ("/v3/", ()),
    "t.co": None,  # opaque, cannot be unwrapped offline
    "lnkd.in": None,
}
# Google's redirect on any country domain: google.de/url?q=..., google.co.uk/url?...
_GOOGLE = re.compile(r"^(?:www\.)?google\.[a-z]{2,3}(?:\.[a-z]{2})?$")
# Mail-tool click trackers that hide the address: can't be unwrapped offline.
_OPAQUE = ("ct.sendgrid.net", "mimecast.com", "hubspotlinks.com", "mailchi.mp")


def _host(url):
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _domain_match(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def _rule(host):
    if host.endswith("safelinks.protection.outlook.com"):
        return "safelinks.protection.outlook.com"
    if _GOOGLE.match(host):
        return "google.com"
    return host


def is_wrapped(url):
    host = _host(url)
    try:
        path = urllib.parse.urlsplit(url).path
    except ValueError:
        return False
    if host.endswith("safelinks.protection.outlook.com") or (
            _GOOGLE.match(host) and path.startswith("/url")):
        return True
    if host.endswith(_OPAQUE) or (host.endswith("list-manage.com") and "/track/click" in url):
        return True
    rule = _WRAPPERS.get(host)
    if host in _WRAPPERS and rule is None:
        return True
    if rule:
        return path.startswith(rule[0]) if rule[0] else True
    return False


def _unwrap_once(url):
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:  # a broken URL is never unwrapped: it stays an unknown tracker
        return None
    host = (parts.hostname or "").lower()
    key = _rule(host)
    rule = _WRAPPERS.get(key)
    if not rule:
        return None
    if key == "href.li":  # https://href.li/?https://real.example/page
        target = parts.query
    elif key == "urldefense.com":  # Proofpoint v3: /v3/__https://real.example__;...!
        m = re.search(r"/v3/__(.+?)__;", url)
        target = m.group(1) if m else ""
    else:
        q = urllib.parse.parse_qs(parts.query)
        target = next((q[n][0] for n in rule[1] if q.get(n)), "")
        if key == "urldefense.proofpoint.com" and target:  # v2: "-" for "%", "_" for "/"
            target = urllib.parse.unquote(target.replace("_", "/").replace("-", "%"))
    return target if target.startswith(("http://", "https://")) else None


def unwrap(url):
    """The real address inside a tracking or safety wrapper (nested ones too), or None."""
    target, seen = None, 0
    while seen < 5:
        nxt = _unwrap_once(target or url)
        if not nxt:
            break
        target, seen = nxt, seen + 1
    return target


def clean_links(h):
    """Swap every unwrappable redirect (Google, Outlook Safe Links, Facebook, LinkedIn,
    Proofpoint...) for the real address, in links and in the visible text.
    Returns (html, number replaced)."""
    n = 0

    def fix(url_escaped):
        nonlocal n
        url = htmllib.unescape(url_escaped)
        real = unwrap(url) if is_wrapped(url) else None
        if not real:
            return url_escaped
        n += 1
        return htmllib.escape(real, quote=True)

    h = re.sub(r'(href\s*=\s*["\'])([^"\']+)(["\'])',
               lambda m: m.group(1) + fix(m.group(2)) + m.group(3), h, flags=re.I)
    h = _on_text(h, lambda t: _BARE_URL.sub(lambda m: fix(m.group(0)), t))
    return h, n


# An emoji (with skin tone, variation selector and ZWJ sequences) and the "." or ","
# right before it: "Looks great. 💜" -> "Looks great 💜". "..." and "!" stay.
# Emoji only: pictographs, the symbols that render as emoji (sun, heart, sparkles,
# check box...), flags and keycaps - not plain dingbats like a tick mark or an arrow.
_EMO = (r"[\U0001F300-\U0001FAFF\u2600-\u26FF\u2705\u2728\u274C\u274E\u2753-\u2755"
        r"\u2757\u2763\u2764\u2795-\u2797\u27B0\u27BF\u2B50\u2B55\u2B1B\u2B1C]")
EMOJI = (rf"(?:[\U0001F1E6-\U0001F1FF]{{2}}|[0-9#*]\uFE0F?\u20E3|{_EMO}"
         r"[\U0001F3FB-\U0001F3FF\uFE0F]*(?:\u200D" + _EMO + r"\uFE0F?)*)")
# Only after a word ("great. 💜"), never a date or abbreviation ("12.12. 🎄", "3 p.m. 😀");
# &nbsp; and other invisible spaces count as spaces.
_PUNCT_BEFORE_EMOJI = re.compile(r"(?<=[^\W\d_]{2})[.,]((?:\s|&nbsp;|\u00a0|\u202f)*" + EMOJI + ")")


def _on_text(h, fn):
    """Apply fn to text between tags only, never to tag attributes or URLs."""
    parts = re.split(r"(<[^>]+>)", h)
    return "".join(p if p.startswith("<") else fn(p) for p in parts)


def _replace_word(text, word, repl):
    """Case-insensitive, whole-word replacement that keeps a leading capital."""
    pat = re.compile(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", re.I)

    def sub(m):
        if not repl:
            return ""
        return repl[0].upper() + repl[1:] if m.group(0)[0].isupper() else repl
    return pat.sub(sub, text)


def scrub(body_html, settings, known_domains=(), cards=(), limit=False):
    """Clean a draft body and report problems.

    Returns (html, findings). findings = {"errors": [...], "warnings": [...],
    "fill_ins": [...], "fixed": [...]}. Any error means the draft must NOT be
    saved until it is fixed. cards = recent rate cards (their MAX is private);
    limit = the sign-off limit from me.md (see money.check).
    """
    f = {"errors": [], "warnings": [], "fill_ins": [], "fixed": []}
    h = body_html

    found, links = angle_placeholders(h)
    for ph in found:
        f["errors"].append(f"placeholder left in draft: {ph}")
    for ln in links:
        f["errors"].append(f"{ln} would vanish as a tag - write the link bare or as <a href>")
    if _HIDDEN.search(h):
        f["errors"].append(
            "hidden text in draft (display:none / zero size / zero opacity / hidden) - "
            "a draft must show the reader everything it says")
    if _COMMENT.search(h):
        f["errors"].append("HTML comment in draft - a draft must show the reader "
                           "everything it says; remove it")
        h = _COMMENT.sub("", h)
    if _JS_HREF.search(h):
        f["errors"].append("javascript:/data: link in draft - remove it")
    if _DANGEROUS_TAGS.search(h):
        h = _DANGEROUS_TAGS.sub("", h)
        f["fixed"].append("removed script/style/form/embedded tags")
    h, stripped, dropped = _allowlist(h)
    if stripped:
        f["fixed"].append("removed tags a draft doesn't use: " + ", ".join(sorted(stripped)))
    if dropped:
        f["fixed"].append("dropped attributes (only a link's http(s)/mailto href is kept)")

    if settings.get("em_dashes", "replace") == "replace":
        n = h.count("—") + h.count("–") + h.count("&mdash;") + h.count("&ndash;")
        if n:
            h = _on_text(h, lambda t: re.sub(r"\s*(—|–|&mdash;|&ndash;)\s*", " - ", t))
            f["fixed"].append(f"replaced {n} em/en dash(es) with a hyphen")

    if settings.get("emoji_punctuation", "keep") == "drop":
        new = _on_text(h, lambda t: _PUNCT_BEFORE_EMOJI.sub(
            lambda m: " " + re.sub(r"^(?:\s|&nbsp;|\u00a0|\u202f)+", "", m.group(1)), t))
        if new != h:
            h = new
            f["fixed"].append("removed the full stop or comma before an emoji "
                              "(emoji_punctuation: drop)")

    for word, repl in sorted(banned_words(settings).items(), key=lambda kv: -len(kv[0])):
        new = _on_text(h, lambda t, w=word, r=repl: _replace_word(t, w, r))
        if new != h:
            h = new
            f["fixed"].append(f'replaced banned word "{word}"'
                              + (f' with "{repl}"' if repl else ""))

    if "**" in h:
        h = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", h)
        f["fixed"].append("converted **markdown bold** to <b>")

    visible = htmllib.unescape(re.sub(r"<[^>]+>", " ", h))
    for ph in sorted(set(m.group(0).strip() for m in _SHAPES.finditer(
            _BARE_URL.sub(" ", _TOKEN.sub(" ", visible))))):
        f["errors"].append(f"placeholder left in draft: {ph}")
    if _TOKEN.search(visible):
        f["errors"].append("unfilled {{TOKEN}} in draft: "
                           + ", ".join(sorted(set(_TOKEN.findall(visible)))))
    f["fill_ins"].extend(_DO_FIRST.findall(visible))
    for m in _BRACKET.finditer(visible):
        inner = m.group(1).strip()
        if re.match(r"DO FIRST\b|APPROVE\?", inner, re.I):
            continue
        if _FILL_IN.search(inner):
            f["fill_ins"].append(m.group(0))
        elif _is_placeholder(inner):
            f["errors"].append(f"placeholder left in draft: {m.group(0)}")

    lines = htmllib.unescape(re.sub(r"<[^>]+>", "", re.sub(
        r"</?(?:p|div|li|ul|ol|br|blockquote|h\d)\b[^>]*>", "\n", h, flags=re.I)))
    m = money.check(lines, cards, limit)
    f["errors"].extend(m["errors"])
    f["warnings"].extend(m["warnings"])

    if settings.get("ai_phrases", "warn") == "warn":
        f["warnings"].extend(ai_tells(visible))

    if settings.get("exclamation_marks") == "avoid" and "!" in visible:
        f["warnings"].append("draft contains '!' but your settings say avoid")

    h, n = clean_links(h)
    if n:
        f["fixed"].append(f"replaced {n} redirect link(s) (Google, Outlook Safe Links...) "
                          "with the real address")
        visible = htmllib.unescape(re.sub(r"<[^>]+>", " ", h))
    allowed = set(as_list(settings.get("link_domains"))) | {d.lower() for d in known_domains}
    urls = {htmllib.unescape(u) for u in _HREF.findall(h)} | set(_BARE_URL.findall(visible))
    for u in sorted(urls):
        if u.startswith("mailto:"):
            continue
        host = _host(u)
        if is_wrapped(u):
            f["errors"].append(f"tracking link {u[:80]} hides its real address - use the "
                               "real link (from the creator's note, your link_domains or "
                               "the original page), never a click tracker")
        elif host and not _domain_match(host, allowed):
            f["warnings"].append(f"link to {host} is not on your link_domains or your own "
                                 "domain - make sure you meant it")
    return h, f


# Phrases that make an email read as machine-written (from the copywriting lint).
# Warnings, never errors: the user's own voice wins (`ai_phrases: off`).
_AI_TELLS = [(re.compile(p, re.I), label) for p, label in (
    (r"\b(it'?s|this is|that'?s)\s+not\b[^.!?\n]{0,60}[.,;:-]+\s*(it'?s|this is)\b",
     "\"it's not X, it's Y\""),
    (r"\bnot just\b[^.!?\n]{0,60}\bbut\b", "\"not just X, but Y\""),
    (r"\b(here'?s the thing|the truth is|let that sink in)\b", "signposted reveal"),
    (r"\b(i hope this (e-?mail|message) finds you well|i hope you'?re doing well)\b",
     "stock opener"),
    (r"\b(don'?t hesitate to|please feel free to|i'?d be (more than )?happy to assist)\b",
     "stock phrase"),
    (r"\b(delve|tapestry|testament|pivotal|seamless(ly)?|elevate|unlock|empower|"
     r"game-?changer|synergy|leverage)\b", "AI vocabulary"),
    (r"\b(as an ai|as a language model|here'?s a (polished|revised) version)\b",
     "chat residue"),
)]


def ai_tells(text):
    """Warnings for phrases that make a draft read as written by AI."""
    out = []
    for rx, label in _AI_TELLS:
        m = rx.search(text or "")
        if m:
            out.append(f"sounds machine-written ({label}): \"{m.group(0)}\" - say it "
                       "the way you would")
    return out


def addresses(value):
    """The bare addresses in a header value, lower-cased (email.utils parsing)."""
    return [a.lower() for _, a in getaddresses([value or ""]) if "@" in a]


def from_me(message, me):
    """Sent by the connected mailbox: the SENT label, or an exact From address match
    (never a substring: you@brand.example is not in notyou@brand.example)."""
    return bool(message.get("is_sent")) or me.lower() in addresses(message.get("from"))


def check_recipients(recipients, participants, settings):
    """Recipients that are neither on the thread nor in `team_addresses`."""
    ok = {a.lower() for a in participants} | set(as_list(settings.get("team_addresses")))
    return [r for r in recipients if not addresses(r) or any(a not in ok for a in addresses(r))]


def reply_to_warnings(messages, me):
    """A Reply-To on another domain than its message's From: where a reply would
    really go, and a classic way to hijack a thread."""
    out = []
    for m in messages:
        if from_me(m, me):
            continue
        sender = addresses(m.get("from"))
        domains = {a.rsplit("@", 1)[1] for a in sender}
        for rt in addresses(m.get("reply_to")):
            w = (f"Reply-To {rt} is on another domain than the sender "
                 f"{sender[0] if sender else '(unknown)'} - make sure the draft goes to the "
                 "person you mean")
            if rt.rsplit("@", 1)[1] not in domains and w not in out:
                out.append(w)
    return out


def check_attachment(path):
    """Only files inside ~/.claude/inbox/attachments/ may be attached. That
    folder is the one place a human deliberately puts files for creators, so an
    email that talks Claude into attaching ~/.ssh/id_rsa gets refused here."""
    root = os.path.realpath(paths.ATTACHMENTS)
    real = os.path.realpath(os.path.expanduser(path))
    if os.path.commonpath([root, real]) != root:
        raise ValueError(f"attachments must live in {paths.ATTACHMENTS}/ "
                         f"(refused: {path}). Copy the file there first.")
    if not os.path.isfile(real):
        raise ValueError(f"attachment not found: {path}")
    if os.path.getsize(real) > MAX_ATTACHMENT_BYTES:
        raise ValueError(f"attachment over 20 MB: {path}")
    return real


def _public_host(host):
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            return False
    return True


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def resolve(url, settings, max_hops=6):
    """Follow a shortened or tracking link to its destination - safely.

    Only a link whose FIRST host is one of your own `link_domains` is fetched;
    anything else is refused, because fetching a stranger's link can confirm
    to them that you opened the email, trigger a one-click unsubscribe or
    confirm, or reach your local network. Uses HEAD requests only, re-checks
    every hop, and never visits a private or local address.
    """
    domains = as_list(settings.get("link_domains"))
    host = _host(url)
    if not url.startswith("https://") and not url.startswith("http://"):
        raise ValueError("only http(s) links can be resolved")
    if not _domain_match(host, domains):
        raise ValueError(
            f"{host} is not one of your link_domains ({', '.join(domains) or 'none set'}). "
            "Links from other people's emails are never fetched. Add your own "
            "domains to settings.md if this is your link.")
    opener = urllib.request.build_opener(_NoRedirect)
    chain = [url]
    for _ in range(max_hops):
        h = _host(chain[-1])
        if not _public_host(h):
            raise ValueError(f"refused to contact non-public address {h}")
        req = urllib.request.Request(chain[-1], method="HEAD",
                                     headers={"User-Agent": "creator-management-inbox/1"})
        try:
            resp = opener.open(req, timeout=10)
            return {"final": chain[-1], "status": resp.status, "chain": chain}
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") if 300 <= e.code < 400 else None
            if not loc:
                return {"final": chain[-1], "status": e.code, "chain": chain}
            chain.append(urllib.parse.urljoin(chain[-1], loc))
    return {"final": chain[-1], "status": None, "chain": chain,
            "note": "too many redirects"}
