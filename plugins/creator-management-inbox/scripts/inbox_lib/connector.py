"""Gmail through Claude's own Gmail connector (`provider: connector`).

The easy way to connect: switch on Claude's Gmail connector, no Google Cloud app.
The `inbox` tool then never touches the mailbox itself. Claude reads threads
with the connector and pipes each one into `inbox screen`; drafts are checked by
`inbox approve` and created with the connector's create_draft. The guard hook
lets that create_draft through only with an approval: the exact text,
recipients, subject and attachments `inbox approve` checked, once, within
APPROVAL_TTL. Anything else a mail connector tries to draft is still blocked,
and its send tools always are.

    normalize(raw)        connector get_thread JSON (or ours) -> our thread format
    cache_put / cache_get the last screened copy of a thread (for approve and score)
    approval_key(...)     the fingerprint the guard compares
    approve(...)          record a one-time approval
"""
import hashlib
import json
import os
import re
import time
from email.utils import formataddr, getaddresses

from . import paths

CACHE = os.path.join(paths.RUNS, "connector")
APPROVALS = os.path.join(paths.RUNS, "approved-drafts.json")
APPROVAL_TTL = 30 * 60


class ConnectorMode(Exception):
    pass


def _addr(x):
    """A connector address: "Name <a@b>", "a@b" or {"emailAddress": .., "name": ..}."""
    if isinstance(x, dict):
        a = x.get("emailAddress") or x.get("email") or x.get("address") or ""
        n = x.get("name") or x.get("displayName") or ""
        return formataddr((n, a)) if n else a
    return str(x or "")


def _addrs(v):
    if isinstance(v, list):
        return ", ".join(_addr(x) for x in v if x)
    return _addr(v)


def unwrap_tool_output(raw):
    """A tool result can arrive wrapped: [{"type": "text", "text": "<json>"}]."""
    if isinstance(raw, list) and raw and isinstance(raw[0], dict) and "text" in raw[0]:
        return json.loads(raw[0]["text"])
    return raw


def normalize(raw, connector_only=False):
    """Our thread format from a connector thread. Already ours -> unchanged, unless
    connector_only (what `inbox screen` uses): then it must look like the connector's
    own get_thread output, never a hand-made thread."""
    raw = unwrap_tool_output(raw)
    if not isinstance(raw, dict) or not isinstance(raw.get("messages"), list):
        raise ValueError("expected the connector's get_thread result (with a messages list)")
    if "thread_id" in raw and all("body" in m for m in raw.get("messages", [])):
        if connector_only:
            raise ValueError("pipe the Gmail connector's get_thread result itself, unchanged")
        return raw
    tid = raw.get("threadId") or raw.get("id") or raw.get("thread_id")
    msgs = []
    for m in raw.get("messages", []):
        labels = m.get("labelIds") or m.get("labels") or []
        html = m.get("htmlBody") or ""
        body = m.get("plaintextBody") or m.get("body") or ""
        if not body and html:
            body = re.sub(r"<[^>]+>", " ", html)
        msgs.append({
            "id": m.get("id", ""), "labels": labels,
            "is_draft": "DRAFT" in labels, "is_sent": "SENT" in labels,
            "from": _addrs(m.get("sender") or m.get("from")),
            "to": _addrs(m.get("toRecipients") or m.get("to")),
            "cc": _addrs(m.get("ccRecipients") or m.get("cc")),
            "reply_to": _addrs(m.get("replyTo") or m.get("reply_to")),
            "delivered_to": "", "date": m.get("date", ""),
            "internal_ms": _ms(m.get("date") or m.get("internalDate")),
            "subject": m.get("subject", ""), "body": body, "html": html,
            "attachments": [a.get("filename", "") for a in m.get("attachments") or []
                            if isinstance(a, dict)],
        })
    if not tid:
        raise ValueError("no threadId in the connector output - pipe the whole get_thread result")
    if msgs and not any((m["body"] or "").strip() for m in msgs):
        raise ValueError("this thread has no message text: read it with get_thread, "
                         "messageFormat FULL_CONTENT")
    return {"thread_id": tid, "messages": msgs}


def _ms(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)) or str(v).isdigit():
        return int(v)
    try:
        from datetime import datetime
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime
            return int(parsedate_to_datetime(str(v)).timestamp() * 1000)
        except (TypeError, ValueError):
            return 0


def _safe(tid):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", tid)[:120]


def cache_put(thread):
    paths.ensure_private_dir(CACHE)
    paths.write_private(os.path.join(CACHE, _safe(thread["thread_id"]) + ".json"),
                        json.dumps({"at": time.time(), "thread": thread}))


def cache_get(thread_id):
    try:
        with open(os.path.join(CACHE, _safe(thread_id) + ".json"), encoding="utf-8") as f:
            return json.load(f)["thread"]
    except (OSError, ValueError, KeyError):
        return None


def _norm_list(v):
    return sorted(a.lower() for _, a in getaddresses(v if isinstance(v, list) else [v or ""]) if a)


def approval_key(html, text, to, cc, bcc, subject, reply_to_message_id, attachments):
    """What must match between `inbox approve` and the connector's create_draft: both
    bodies (HTML and the plain-text one), recipients, subject, reply target and every
    attachment's name, type and content reference."""
    blob = json.dumps({
        "html": (html or "").strip(), "text": (text or "").strip(),
        "to": _norm_list(to), "cc": _norm_list(cc),
        "bcc": _norm_list(bcc), "subject": (subject or "").strip(),
        "reply": reply_to_message_id or "",
        "attachments": sorted(json.dumps({k: a.get(k) for k in ("filename", "content",
                                                                "mimeType", "inline")},
                                         sort_keys=True) if isinstance(a, dict) else str(a)
                              for a in attachments or []),
    }, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def load_approvals():
    try:
        with open(APPROVALS, encoding="utf-8") as f:
            items = json.load(f)
    except (OSError, ValueError):
        return []
    now = time.time()
    return [a for a in items if a.get("expires", 0) > now]


APPROVAL_KEY = os.path.join(paths.HOME, "approval.key")


def _signed(key):
    """An approval is stored signed with a secret only the `inbox` tool reads (the
    guard blocks every other read of approval.key), so writing the approvals file by
    hand approves nothing."""
    import hmac
    if not os.path.exists(APPROVAL_KEY):
        paths.write_private(APPROVAL_KEY, os.urandom(32).hex())
    with open(APPROVAL_KEY, encoding="utf-8") as f:
        secret = f.read().strip().encode()
    return hmac.new(secret, key.encode(), hashlib.sha256).hexdigest()


def delete_key(draft_id):
    return "delete:" + str(draft_id)


def consume(key):
    """True once for a matching, unexpired approval (then it's used up)."""
    import hmac
    sig = _signed(key)
    items = load_approvals()
    hit = next((a for a in items if hmac.compare_digest(str(a.get("key", "")), sig)), None)
    if not hit:
        return False
    items.remove(hit)
    paths.write_private(APPROVALS, json.dumps(items))
    return True


def approve(key, thread_id):
    """One approval per key: approving the same draft twice still allows one draft."""
    key = _signed(key)
    items = [a for a in load_approvals() if a.get("key") != key] + [{"key": key, "thread_id": thread_id,
                                 "expires": time.time() + APPROVAL_TTL}]
    paths.write_private(APPROVALS, json.dumps(items))


def file_ref(path):
    """The connector's file reference for an attachment: sha256:<hex>:<absolute path>."""
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    return f"sha256:{digest}:{os.path.abspath(path)}"


class Connector:
    """Provider shim: everything that needs the mailbox comes from what Claude
    piped in through `inbox screen`."""
    name = "connector"

    def __init__(self, settings):
        self.me = (settings.get("my_address") or "").strip()

    def whoami(self):
        if not self.me:
            raise ConnectorMode("set `my_address:` in settings.md to the address the Gmail "
                                "connector is signed in as (say 'connect my Gmail')")
        return self.me

    def reply_from(self, thread):
        return self.whoami()

    def signature(self, sender=None):
        return None  # the connector appends the Gmail signature (includeSignature)

    def unread(self, max_threads, query=None):
        if query and "in:sent" in query:  # learning from sent mail: what was piped in
            out = []
            for fn in sorted(os.listdir(CACHE)) if os.path.isdir(CACHE) else []:
                t = cache_get(fn[:-5])
                if t and any(m.get("is_sent") for m in t["messages"]):
                    out.append({"thread_id": t["thread_id"], "snippet": ""})
            return out[:max_threads]
        raise ConnectorMode(
            "connector mode (Gmail through Claude's connector): 1) list threads with the "
            "Gmail connector's search_threads, query 'is:unread in:inbox'; 2) for each, "
            "get_thread (messageFormat FULL_CONTENT) and pipe the result into `inbox screen "
            "--stdin` - it replaces `inbox thread`; 3) each draft: `inbox approve` (same "
            "flags as `inbox draft`), then the connector's create_draft with exactly the "
            "arguments it prints")

    def thread(self, thread_id, html=False):
        t = cache_get(thread_id)
        if not t:
            raise ConnectorMode(f"thread {thread_id} not screened yet: read it with the Gmail "
                                "connector's get_thread (FULL_CONTENT) and pipe it into "
                                "`inbox screen`")
        if not html:
            t = {**t, "messages": [{k: v for k, v in m.items() if k != "html"}
                                   for m in t["messages"]]}
        return t

    def drafts(self):
        return []

    def create_draft(self, *a, **k):
        raise ConnectorMode("connector mode: `inbox approve` checks the draft, then the "
                            "Gmail connector's create_draft saves it")

    def delete_draft(self, draft_id):
        raise ConnectorMode("connector mode: delete the draft in Gmail (the guard blocks "
                            "the connector's delete tools)")
