"""Outlook, Microsoft 365, Hotmail and Live, through Microsoft Graph.

Sign-in is "Sign in with Microsoft" with a one-time code (the device-code flow), in
two steps so Claude can show the code while you sign in:
`inbox auth` gets the code (copied to the clipboard on a Mac) and opens
microsoft.com/devicelogin; you paste the code, sign in and click Accept; then
`inbox auth --finish` completes it. Python standard library only.

Permissions requested (and nothing else):

    Mail.ReadWrite  - read mail and create drafts
    User.Read       - your address
    offline_access  - stay signed in

NOT requested: Mail.Send. Unlike Gmail, Microsoft separates sending, so this
connection cannot send mail at all. Mail.ReadWrite could move or delete mail; the
tool has no command for either and the guard blocks Graph calls that try.

Threads are Outlook conversations (conversationId). Drafts are real replies
(createReply), so they sit in the conversation with the quoted original.
"""
import base64
import json
import mimetypes
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import formataddr, parseaddr

from . import body as body_mod, paths

GRAPH = "https://graph.microsoft.com/v1.0"
LOGIN = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0"
SCOPES = "offline_access User.Read Mail.ReadWrite"
TOKEN = os.path.join(paths.HOME, "outlook_token.json")
# The Fluencrs "Creator Management Inbox" app registration (public client, no
# secret). Override with `outlook_client_id:` in settings.md to use your own.
DEFAULT_CLIENT_ID = "ff5a0a92-f1d1-4862-8a02-c1bafa4eeff3"  # the Fluencrs app (public client, no secret)


class AuthError(Exception):
    pass


def _client_id(settings):
    cid = (settings.get("outlook_client_id") or DEFAULT_CLIENT_ID).strip()
    if not cid:
        raise AuthError("No Outlook app id yet: set `outlook_client_id:` in settings.md "
                        "(see 'Outlook' in the inbox-setup skill's references/connect-email.md)")
    return cid


def _post_form(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode() or "{}")


PENDING = os.path.join(paths.HOME, "outlook_pending.json")


def device_start(settings):
    """Step 1 of signing in: ask Microsoft for a one-time code. Returns the code and
    the page to type it on; the code works for about 15 minutes."""
    cid, tenant = _client_id(settings), settings.get("outlook_tenant") or "common"
    dc = _post_form(LOGIN.format(tenant=tenant) + "/devicecode", {"client_id": cid, "scope": SCOPES})
    if "device_code" not in dc:
        raise AuthError(f"Microsoft refused the sign-in: {dc.get('error_description') or dc}")
    paths.write_private(PENDING, json.dumps({
        "device_code": dc["device_code"], "interval": int(dc.get("interval", 5)),
        "expires_at": time.time() + int(dc.get("expires_in", 900)),
        "client_id": cid, "tenant": tenant}))
    return {"code": dc["user_code"],
            "page": dc.get("verification_uri") or "https://microsoft.com/devicelogin",
            "minutes": int(dc.get("expires_in", 900)) // 60}


def device_finish(settings, sleep=time.sleep, wait=300):
    """Step 2: wait (up to `wait` seconds) until the user has entered the code and
    accepted, then save the sign-in owner-only."""
    try:
        with open(PENDING, encoding="utf-8") as f:
            p = json.load(f)
    except (OSError, ValueError):
        raise AuthError("no sign-in in progress: run `inbox auth` first")
    base = LOGIN.format(tenant=p["tenant"])
    deadline = min(p["expires_at"], time.time() + wait)
    while time.time() < deadline:
        tok = _post_form(base + "/token", {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": p["client_id"], "device_code": p["device_code"]})
        if "access_token" in tok:
            _save(tok, p["client_id"], p["tenant"])
            os.remove(PENDING)
            return tok
        err = tok.get("error")
        if err == "expired_token":
            break
        if err not in ("authorization_pending", "slow_down"):
            os.remove(PENDING)
            raise AuthError(f"sign-in stopped: {tok.get('error_description') or err}")
        sleep(p["interval"])
    if time.time() >= p["expires_at"]:
        os.remove(PENDING)
        raise AuthError("the code expired before it was entered: run `inbox auth` for a new one")
    raise AuthError("not signed in yet: enter the code on the Microsoft page and click "
                    "Accept, then run `inbox auth --finish` again")


def _save(tok, cid, tenant):
    paths.write_private(TOKEN, json.dumps({
        "access_token": tok["access_token"], "refresh_token": tok.get("refresh_token", ""),
        "expires_at": time.time() + int(tok.get("expires_in", 3600)) - 60,
        "client_id": cid, "tenant": tenant}))


def _token():
    try:
        with open(TOKEN, encoding="utf-8") as f:
            t = json.load(f)
    except (OSError, ValueError):
        raise AuthError("Outlook is not connected yet. Say 'connect my Outlook'.")
    if t.get("expires_at", 0) > time.time():
        return t["access_token"]
    if not t.get("refresh_token"):
        raise AuthError("Your Outlook sign-in expired. Run: inbox auth")
    new = _post_form(LOGIN.format(tenant=t.get("tenant", "common")) + "/token", {
        "grant_type": "refresh_token", "client_id": t["client_id"],
        "refresh_token": t["refresh_token"], "scope": SCOPES})
    if "access_token" not in new:
        raise AuthError("Your Outlook sign-in expired or was removed. Run: inbox auth")
    new.setdefault("refresh_token", t["refresh_token"])
    _save(new, t["client_id"], t.get("tenant", "common"))
    return new["access_token"]


def _addr(r):
    e = (r or {}).get("emailAddress") or {}
    return formataddr((e.get("name", ""), e.get("address", ""))) if e.get("name") \
        else e.get("address", "")


def _recips(addrs):
    return [{"emailAddress": {"address": a}} for a in addrs]


def translate(query):
    """A Gmail-style query (what the skills write) -> (folder, $filter parts, $search)."""
    q = query or "is:unread in:inbox"
    folder = "sentitems" if "in:sent" in q else "inbox" if "in:inbox" in q else None
    filters, words = [], []
    for tok in re.findall(r'"[^"]*"|\S+', q):
        if tok in ("in:sent", "in:inbox", "in:anywhere"):
            continue
        if tok == "is:unread":
            filters.append("isRead eq false")
        elif m := re.fullmatch(r"newer_than:(\d+)([dmy])", tok):
            days = int(m.group(1)) * {"d": 1, "m": 30, "y": 365}[m.group(2)]
            since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
            filters.append(f"receivedDateTime ge {since}")
        elif m := re.fullmatch(r"from:(\S+)", tok):
            filters.append(f"from/emailAddress/address eq '{m.group(1).replace(chr(39), '')}'")
        else:
            words.append(tok.strip('"'))
    return folder, filters, " ".join(words)


class Outlook:
    name = "outlook"

    def __init__(self, settings=None):
        self.settings = settings or {}
        _token()
        self._me = None

    # --- HTTP (one place, so tests can replace it) -------------------------
    def _call(self, method, path, body=None, params=None):
        url = path if path.startswith("http") else GRAPH + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": "Bearer " + _token(), "Content-Type": "application/json",
            "Prefer": 'outlook.body-content-type="html"'})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read().decode()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                if e.code in (429, 503, 504) and attempt < 3:  # busy: wait as told, then retry
                    time.sleep(min(30, int(e.headers.get("Retry-After") or 2 ** (attempt + 1))))
                    continue
                raise AuthError(f"Outlook said {e.code}: {e.read().decode()[:200]}")
            except urllib.error.URLError as e:
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise AuthError(f"can't reach Outlook ({e.reason}); check the internet connection")

    # --- identity -------------------------------------------------------
    def whoami(self):
        if not self._me:
            me = self._call("GET", "/me", params={"$select": "mail,userPrincipalName"})
            self._me = me.get("mail") or me.get("userPrincipalName")
        return self._me

    def _folder_ids(self):
        """Sent Items and Inbox ids: the folder, not the From address, says who sent a
        message (a Microsoft account made with an outside email sends from a hidden
        outlook_... address)."""
        if not hasattr(self, "_folders"):
            self._folders = {}
            for name in ("sentitems", "inbox"):
                try:
                    self._folders[name] = self._call(
                        "GET", f"/me/mailFolders/{name}", params={"$select": "id"}).get("id")
                except Exception:
                    pass
        return self._folders

    def reply_from(self, thread):
        return self.whoami()

    def signature(self, sender=None):
        return None  # Graph has no signature API: profile/signature.html is used

    # --- reading --------------------------------------------------------
    def unread(self, max_threads, query="is:unread in:inbox"):
        folder, filters, search = translate(query)
        path = f"/me/mailFolders/{folder}/messages" if folder else "/me/messages"
        params = {"$select": "conversationId,bodyPreview,receivedDateTime,isRead",
                  "$top": str(min(50, max(10, max_threads * 2)))}
        if search:
            params["$search"] = f'"{search}"'
        elif filters:
            params["$filter"] = " and ".join(filters)
        if not search:
            params["$orderby"] = "receivedDateTime desc"
        out, seen, page = [], set(), self._call("GET", path, params=params)
        while page and len(out) < max_threads:
            for m in page.get("value", []):
                if search and "isRead eq false" in filters and m.get("isRead"):
                    continue  # $search can't combine with $filter: unread is checked here
                cid = m.get("conversationId")
                if cid and cid not in seen:
                    seen.add(cid)
                    out.append({"thread_id": cid, "snippet": (m.get("bodyPreview") or "")[:120]})
            nxt = page.get("@odata.nextLink")
            page = self._call("GET", nxt) if nxt and len(out) < max_threads else None
        return out[:max_threads]

    def _conversation(self, thread_id):
        page = self._call("GET", "/me/messages", params={
            "$filter": f"conversationId eq '{thread_id.replace(chr(39), '')}'",
            "$select": "id,from,toRecipients,ccRecipients,replyTo,subject,body,uniqueBody,"
                       "receivedDateTime,sentDateTime,isDraft,isRead,hasAttachments,parentFolderId,"
                       "internetMessageHeaders",
            "$top": "50"})
        msgs = page.get("value", [])
        while page.get("@odata.nextLink") and len(msgs) < 500:
            page = self._call("GET", page["@odata.nextLink"])
            msgs += page.get("value", [])
        return sorted(msgs, key=lambda m: m.get("sentDateTime") or m.get("receivedDateTime") or "")

    def thread(self, thread_id, html=False):
        me = (self.whoami() or "").lower()
        folders = self._folder_ids()
        msgs = []
        for m in self._conversation(thread_id):
            h = {x.get("name", "").lower(): x.get("value", "")
                 for x in m.get("internetMessageHeaders") or []}
            content = (m.get("body") or {}).get("content", "")
            sender = _addr(m.get("from"))
            when = m.get("sentDateTime") or m.get("receivedDateTime") or ""
            msgs.append({
                "id": m["id"], "labels": [], "is_draft": bool(m.get("isDraft")),
                "is_sent": _is_sent(m.get("parentFolderId"), folders, sender, me),
                "from": sender, "to": ", ".join(_addr(r) for r in m.get("toRecipients") or []),
                "cc": ", ".join(_addr(r) for r in m.get("ccRecipients") or []),
                "reply_to": ", ".join(_addr(r) for r in m.get("replyTo") or []),
                "delivered_to": "", "date": when, "internal_ms": _ms(when),
                # uniqueBody: only this message's own words, without the quoted history
                "subject": m.get("subject", ""),
                "body": _text((m.get("uniqueBody") or {}).get("content") or content),
                "auto_submitted": h.get("auto-submitted", ""),
                "list_unsubscribe": h.get("list-unsubscribe", ""),
                "precedence": h.get("precedence", ""), "x_autoreply": h.get("x-autoreply", ""),
                "attachments": ["(attachment)"] if m.get("hasAttachments") else [],
            })
            if html:
                msgs[-1]["html"] = content
        return {"thread_id": thread_id, "messages": msgs}

    def attachment_files(self, thread_id, dest):
        saved = []
        for m in self._conversation(thread_id):
            if not m.get("hasAttachments"):
                continue
            for a in self._call("GET", f"/me/messages/{m['id']}/attachments").get("value", []):
                if a.get("contentBytes") and a.get("name"):
                    p = os.path.join(dest, os.path.basename(a["name"]))
                    paths.write_private(p, base64.b64decode(a["contentBytes"]), mode="wb")
                    saved.append(p)
        return saved

    def drafts(self):
        page = self._call("GET", "/me/mailFolders/drafts/messages",
                          params={"$select": "id,conversationId", "$top": "100"})
        items = page.get("value", [])
        while page.get("@odata.nextLink") and len(items) < 2000:
            page = self._call("GET", page["@odata.nextLink"])
            items += page.get("value", [])
        return [{"draft_id": d["id"], "thread_id": d.get("conversationId")} for d in items]

    # --- writing (drafts only) -------------------------------------------
    def create_draft(self, thread_id, to, cc, subject, body_html, text, attachments,
                     signature_html, quote=True, sender=None):
        real = [m for m in self._conversation(thread_id) if not m.get("isDraft")]
        if not real:
            raise AuthError("this conversation has no message to reply to")
        draft = self._call("POST", f"/me/messages/{real[-1]['id']}/createReply", body={})
        html = body_mod.spaced(body_html) + (f"<br><div>-- <br>{signature_html}</div>"
                                             if signature_html else "")
        quoted = (draft.get("body") or {}).get("content", "") if quote else ""
        self._call("PATCH", f"/me/messages/{draft['id']}", body={
            "subject": subject, "toRecipients": _recips(to), "ccRecipients": _recips(cc),
            "body": {"contentType": "html", "content": f"<div>{html}</div>{_after_body(quoted)}"}})
        for path in attachments:
            ctype, _ = mimetypes.guess_type(path)
            with open(path, "rb") as fh:
                data = base64.b64encode(fh.read()).decode()
            self._call("POST", f"/me/messages/{draft['id']}/attachments", body={
                "@odata.type": "#microsoft.graph.fileAttachment", "name": os.path.basename(path),
                "contentType": ctype or "application/octet-stream", "contentBytes": data})
        for m in real:  # createReply marks the original read: put unread mail back
            if m.get("isRead") is False:
                try:
                    self._call("PATCH", f"/me/messages/{m['id']}", body={"isRead": False})
                except Exception:  # noqa: BLE001 - the draft exists; never lose track of it
                    pass
        return {"draft_id": draft["id"], "thread_id": thread_id, "in_reply_to": True,
                "signature": bool(signature_html)}

    def delete_draft(self, draft_id):
        self._call("DELETE", f"/me/messages/{draft_id}")


def _after_body(html):
    """The quoted history createReply prepared (everything inside <body>)."""
    m = re.search(r"<body[^>]*>(.*)</body>", html or "", re.S | re.I)
    return m.group(1) if m else (html or "")


def _text(html):
    return body_mod.to_text(html)  # one HTML-to-text for every provider


def _ms(iso):
    try:
        return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)
    except (ValueError, AttributeError):
        return 0


def _is_sent(folder_id, folders, sender, me):
    if folder_id and folder_id == folders.get("sentitems"):
        return True
    if folder_id and folder_id == folders.get("inbox"):
        return False
    return bool(me) and parseaddr(sender)[1].lower() == me
