"""Any other mailbox (iCloud, Yahoo, GMX, WEB.DE, T-Online, Fastmail, Zoho, IONOS,
mailbox.org, Posteo, AOL, Proton through Proton Bridge...) over IMAP.

IMAP is how every mail app reads mail. This provider only READS (always with
BODY.PEEK, so nothing is marked read) and APPENDS drafts to the Drafts folder.
There is no SMTP here: this connection cannot send mail at all.

Sign-in is an app password from the provider's security settings (never the
normal password), stored owner-only in imap.json next to the other tokens.

Threads: IMAP has no thread ids, so a thread is identified by its first
Message-ID (the root of References / In-Reply-To), like mail apps group them.
"""
import email
import email.policy
import imaplib
import json
import os
import re
import time
from datetime import datetime, timedelta
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr, parsedate_to_datetime

from . import body as body_mod, paths

CREDENTIALS = os.path.join(paths.HOME, "imap.json")

# domain -> (host, port, help page for the app password)
PRESETS = {
    "icloud.com": ("imap.mail.me.com", 993, "https://support.apple.com/102654"),
    "me.com": ("imap.mail.me.com", 993, "https://support.apple.com/102654"),
    "mac.com": ("imap.mail.me.com", 993, "https://support.apple.com/102654"),
    "yahoo.com": ("imap.mail.yahoo.com", 993, "https://help.yahoo.com/kb/SLN15241.html"),
    "yahoo.de": ("imap.mail.yahoo.com", 993, "https://help.yahoo.com/kb/SLN15241.html"),
    "ymail.com": ("imap.mail.yahoo.com", 993, "https://help.yahoo.com/kb/SLN15241.html"),
    "aol.com": ("imap.aol.com", 993, "https://help.aol.com/articles/Create-and-manage-app-password"),
    "gmx.de": ("imap.gmx.net", 993, "https://hilfe.gmx.net/pop-imap/imap/imap-serverdaten.html"),
    "gmx.net": ("imap.gmx.net", 993, "https://hilfe.gmx.net/pop-imap/imap/imap-serverdaten.html"),
    "gmx.com": ("imap.gmx.com", 993, "https://support.gmx.com/pop-imap/toggle.html"),
    "web.de": ("imap.web.de", 993, "https://hilfe.web.de/pop-imap/imap/imap-serverdaten.html"),
    "t-online.de": ("secureimap.t-online.de", 993, "https://www.telekom.de/hilfe/passwort-e-mail-programme"),
    "fastmail.com": ("imap.fastmail.com", 993, "https://www.fastmail.help/hc/en-us/articles/360058752854"),
    "zoho.com": ("imap.zoho.com", 993, "https://www.zoho.com/mail/help/imap-access.html"),
    "zoho.eu": ("imap.zoho.eu", 993, "https://www.zoho.com/mail/help/imap-access.html"),
    "ionos.de": ("imap.ionos.de", 993, "https://www.ionos.de/hilfe/e-mail/"),
    "mailbox.org": ("imap.mailbox.org", 993, "https://kb.mailbox.org/"),
    "posteo.de": ("posteo.de", 993, "https://posteo.de/hilfe"),
    "proton.me": ("127.0.0.1", 1143, "https://proton.me/mail/bridge"),
    "protonmail.com": ("127.0.0.1", 1143, "https://proton.me/mail/bridge"),
}
SENT_NAMES = ("Sent", "Sent Messages", "Sent Items", "Gesendet", "Gesendete Objekte",
              "Gesendete Elemente", "INBOX.Sent", "Envoyés")
DRAFT_NAMES = ("Drafts", "Entwürfe", "Draft", "INBOX.Drafts", "Brouillons")


class AuthError(Exception):
    pass


def utf7_decode(name):
    """IMAP folder names are modified UTF-7: "Entw&APw-rfe" -> "Entwürfe"."""
    import base64

    def dec(m):
        if m.group(1) == "":
            return "&"
        b = m.group(1).replace(",", "/")
        return base64.b64decode(b + "=" * (-len(b) % 4)).decode("utf-16-be", "replace")
    return re.sub(r"&([A-Za-z0-9+,]*)-", dec, name)


def preset(address_or_domain):
    return PRESETS.get(address_or_domain.rsplit("@", 1)[-1].lower())


def save_login(address, password, host=None, port=None):
    """Check the login works, then store it owner-only."""
    p = preset(address)
    host, port = host or (p[0] if p else None), int(port or (p[1] if p else 993))
    if not host:
        raise AuthError(f"no known IMAP server for {address}: pass --host (your provider's "
                        "help pages call it the 'IMAP server')")
    creds = {"address": address, "host": host, "port": port, "password": password}
    conn = _connect(creds)
    conn.logout()
    paths.write_private(CREDENTIALS, json.dumps(creds))
    return {"address": address, "host": host, "port": port}


def _connect(c):
    try:
        if c["port"] == 993:
            conn = imaplib.IMAP4_SSL(c["host"], c["port"], timeout=30)
        else:  # Proton Bridge and other local bridges: STARTTLS on localhost
            conn = imaplib.IMAP4(c["host"], c["port"], timeout=30)
            if c["host"] not in ("127.0.0.1", "localhost"):
                conn.starttls()
        conn.login(c["address"], c["password"])
        return conn
    except (imaplib.IMAP4.error, OSError) as e:
        raise AuthError(f"could not sign in to {c['host']}: {e}. Use an APP password "
                        "(not your normal one) and check IMAP is switched on.")


def _dec(v):
    try:
        return str(make_header(decode_header(v or "")))
    except (ValueError, LookupError):
        return v or ""


def _root(msg):
    refs = re.findall(r"<[^>]+>", (msg.get("References") or "") + " " + (msg.get("In-Reply-To") or ""))
    return (refs[0] if refs else (msg.get("Message-ID") or "")).strip()


def _body(msg, want):
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() == want and not part.get_filename():
            try:
                return part.get_content()
            except (LookupError, KeyError):
                return part.get_payload(decode=True).decode("utf-8", "replace")
    return ""


def translate(query):
    """A Gmail-style query -> (folder kind, IMAP search criteria)."""
    q = query or "is:unread in:inbox"
    kind = "sent" if "in:sent" in q else "inbox"
    crit = []
    for tok in re.findall(r'"[^"]*"|\S+', q):
        if tok in ("in:sent", "in:inbox", "in:anywhere"):
            continue
        if tok == "is:unread":
            crit.append("UNSEEN")
        elif m := re.fullmatch(r"newer_than:(\d+)([dmy])", tok):
            days = int(m.group(1)) * {"d": 1, "m": 30, "y": 365}[m.group(2)]
            crit.append("SINCE " + (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y"))
        elif m := re.fullmatch(r"from:(\S+)", tok):
            crit.append(f'FROM "{m.group(1)}"')
        else:
            crit.append(f'TEXT "{tok.strip(chr(34))}"')
    return kind, " ".join(crit) or "ALL"


class Imap:
    name = "imap"

    def __init__(self, settings=None):
        try:
            with open(CREDENTIALS, encoding="utf-8") as f:
                self.creds = json.load(f)
        except (OSError, ValueError):
            raise AuthError("No mailbox connected yet. Say 'connect my email'.")
        self.conn = None
        self._folders = None

    # --- IMAP access (one place, so tests can replace it) -----------------
    def _imap(self):
        if self.conn is None:
            self.conn = _connect(self.creds)
        return self.conn

    def folder(self, kind):
        """The real folder name for inbox / sent / drafts (special-use flags first)."""
        if kind == "inbox":
            return "INBOX"
        if self._folders is None:
            typ, data = self._imap().list()
            self._folders = []
            for raw in data or []:
                line = raw.decode() if isinstance(raw, bytes) else str(raw)
                m = re.match(r'\((?P<flags>[^)]*)\) "?[^"]*"? (?P<name>.+)$', line)
                if m:
                    self._folders.append((m.group("flags"), m.group("name").strip().strip('"')))
        flag, names = ("\\Sent", SENT_NAMES) if kind == "sent" else ("\\Drafts", DRAFT_NAMES)
        for flags, name in self._folders:
            if flag.lower() in flags.lower():
                return name
        for want in names:
            for _, name in self._folders:
                if utf7_decode(name).lower() == want.lower():
                    return name
        raise AuthError(f"no {kind} folder found on this mailbox")

    def _search(self, folder, criteria):
        c = self._imap()
        c.select(f'"{folder}"', readonly=True)
        if criteria.isascii():
            typ, data = c.uid("SEARCH", None, criteria)
        else:  # non-English words: say the search is UTF-8
            typ, data = c.uid("SEARCH", "CHARSET", "UTF-8", criteria.encode("utf-8"))
        return [u for u in (data[0] or b"").split()] if typ == "OK" else []

    def _fetch(self, folder, uids, headers_only=False):
        """Messages, never marked read (PEEK). headers_only: just what a thread list
        needs, so listing never downloads attachments."""
        if not uids:
            return []
        c = self._imap()
        c.select(f'"{folder}"', readonly=True)
        what = ("(FLAGS BODY.PEEK[HEADER.FIELDS (MESSAGE-ID REFERENCES IN-REPLY-TO FROM SUBJECT "
                "DATE)])" if headers_only else "(FLAGS BODY.PEEK[])")
        typ, data = c.uid("FETCH", b",".join(uids), what)
        out = []
        for item in data or []:
            if isinstance(item, tuple):
                flags = re.findall(rb"\\(\w+)", item[0])
                out.append((email.message_from_bytes(item[1], policy=email.policy.default),
                            [f.decode() for f in flags]))
        return out

    def _append(self, folder, raw):
        typ, _ = self._imap().append(f'"{folder}"', "(\\Draft \\Seen)",
                                     imaplib.Time2Internaldate(time.time()), raw)
        if typ != "OK":
            raise AuthError("the mailbox refused to save the draft")

    # --- identity -------------------------------------------------------
    def whoami(self):
        return self.creds["address"]

    def reply_from(self, thread):
        return self.whoami()

    def signature(self, sender=None):
        return None  # IMAP has no signature: profile/signature.html is used

    # --- reading --------------------------------------------------------
    def unread(self, max_threads, query="is:unread in:inbox"):
        kind, crit = translate(query)
        folder = self.folder(kind)
        uids = self._search(folder, crit)[-max_threads * 3:]
        out, seen = [], set()
        for msg, _ in reversed(self._fetch(folder, uids, headers_only=True)):
            root = _root(msg)
            if root and root not in seen:
                seen.add(root)
                out.append({"thread_id": root,
                            "snippet": f"{_dec(msg.get('From'))}: {_dec(msg.get('Subject'))}"[:120]})
            if len(out) >= max_threads:
                break
        return out

    def _messages(self, thread_id):
        # In-Reply-To too: some apps reply without References
        crit = (f'OR HEADER Message-ID "{thread_id}" OR HEADER References "{thread_id}" '
                f'HEADER In-Reply-To "{thread_id}"')
        got = []
        for kind in ("inbox", "sent", "drafts"):
            try:
                folder = self.folder(kind)
            except AuthError:
                continue
            for msg, flags in self._fetch(folder, self._search(folder, crit)):
                got.append((msg, flags, kind))
        uniq = {}
        for msg, flags, kind in got:
            uniq.setdefault(msg.get("Message-ID") or id(msg), (msg, flags, kind))
        return sorted(uniq.values(), key=lambda x: _when(x[0]))

    def thread(self, thread_id, html=False):
        me = self.whoami().lower()
        msgs = []
        for msg, flags, kind in self._messages(thread_id):
            frm = _dec(msg.get("From"))
            msgs.append({
                "id": (msg.get("Message-ID") or "").strip(), "labels": flags,
                "is_draft": kind == "drafts" or "Draft" in flags,
                "is_sent": kind == "sent" or parseaddr(frm)[1].lower() == me,
                "from": frm, "to": _dec(msg.get("To")), "cc": _dec(msg.get("Cc")),
                "reply_to": _dec(msg.get("Reply-To")), "delivered_to": _dec(msg.get("Delivered-To")),
                "date": msg.get("Date", ""), "internal_ms": int(_when(msg) * 1000),
                "subject": _dec(msg.get("Subject")),
                "body": _body(msg, "text/plain") or _strip(_body(msg, "text/html")),
                "auto_submitted": msg.get("Auto-Submitted", ""),
                "list_unsubscribe": msg.get("List-Unsubscribe", ""),
                "precedence": msg.get("Precedence", ""), "x_autoreply": msg.get("X-Autoreply", ""),
                "attachments": [p.get_filename() for p in msg.walk() if p.get_filename()],
            })
            if html:
                msgs[-1]["html"] = _body(msg, "text/html")
        return {"thread_id": thread_id, "messages": msgs}

    def attachment_files(self, thread_id, dest):
        saved = []
        for msg, _, kind in self._messages(thread_id):
            if kind == "drafts":
                continue
            for part in msg.walk():
                if part.get_filename():
                    p = os.path.join(dest, os.path.basename(part.get_filename()))
                    paths.write_private(p, part.get_payload(decode=True) or b"", mode="wb")
                    saved.append(p)
        return saved

    def drafts(self):
        folder = self.folder("drafts")
        return [{"draft_id": (m.get("Message-ID") or "").strip(), "thread_id": _root(m)}
                for m, _ in self._fetch(folder, self._search(folder, "ALL"), headers_only=True)]

    # --- writing (drafts only) -------------------------------------------
    def create_draft(self, thread_id, to, cc, subject, body_html, text, attachments,
                     signature_html, quote=True, sender=None):
        real = [x for x in self._messages(thread_id) if x[2] != "drafts"]
        last = real[-1][0] if real else None
        html = body_mod.spaced(body_html) + (f"<br><div>-- <br>{signature_html}</div>"
                                             if signature_html else "")
        if quote and last is not None:
            old = _body(last, "text/plain")
            text += f"\n\nOn {last.get('Date', '')}, {_dec(last.get('From'))} wrote:\n" + \
                "\n".join("> " + l for l in old.splitlines())
            html += (f"<br><blockquote style=\"margin:0 0 0 .8ex;border-left:1px solid #ccc;"
                     f"padding-left:1ex\">{_body(last, 'text/html') or old}</blockquote>")
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = sender or self.whoami(), ", ".join(to), subject
        if cc:
            msg["Cc"] = ", ".join(cc)
        if last is not None and last.get("Message-ID"):
            mid = last["Message-ID"].strip()
            msg["In-Reply-To"] = mid
            msg["References"] = f"{last.get('References', '')} {mid}".strip()
        draft_id = make_msgid(domain=self.whoami().rsplit("@", 1)[-1])
        msg["Date"] = formatdate(localtime=True)  # so a stale draft can be told apart
        msg["Message-ID"] = draft_id
        msg.set_content(text)
        msg.add_alternative(f"<div>{html}</div>", subtype="html")
        import mimetypes
        for path in attachments:
            ctype, _ = mimetypes.guess_type(path)
            main, sub = (ctype or "application/octet-stream").split("/", 1)
            with open(path, "rb") as fh:
                msg.add_attachment(fh.read(), maintype=main, subtype=sub,
                                   filename=os.path.basename(path))
        self._append(self.folder("drafts"), msg.as_bytes())
        return {"draft_id": draft_id, "thread_id": thread_id, "in_reply_to": last is not None,
                "signature": bool(signature_html)}

    def can_delete_drafts(self):
        return "UIDPLUS" in (self._imap().capabilities or ())

    def delete_draft(self, draft_id):
        """Only with UIDPLUS (UID EXPUNGE), so nothing else marked deleted is removed."""
        c, folder = self._imap(), self.folder("drafts")
        if "UIDPLUS" not in (c.capabilities or ()):
            raise AuthError("this mailbox can't delete one draft safely: delete it in your mail app")
        c.select(f'"{folder}"')
        typ, data = c.uid("SEARCH", None, f'HEADER Message-ID "{draft_id}"')
        for uid in (data[0] or b"").split():
            c.uid("STORE", uid, "+FLAGS", "(\\Deleted)")
            c.uid("EXPUNGE", uid)


def _when(msg):
    try:
        return parsedate_to_datetime(msg.get("Date")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _strip(html):
    return body_mod.to_text(html)  # one HTML-to-text for every provider