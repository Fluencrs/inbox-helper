"""Outlook (Graph), IMAP and the Gmail-connector mode, against fakes.

No network and no accounts: each provider's one I/O method is replaced.
"""
import email
import email.policy
import time
import json
import os
import sys
import tempfile
import unittest
from email.message import EmailMessage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "creator-management-inbox")
os.environ.setdefault("INBOX_HOME", tempfile.mkdtemp(prefix="inbox-prov-"))
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))

from inbox_lib import connector, imap_provider, incoming, outlook_provider  # noqa: E402

ME = "sam@brand.example"


class FakeOutlook(outlook_provider.Outlook):
    def __init__(self):
        self.settings, self._me, self.calls = {}, ME, []
        self.msgs = [
            {"id": "a1", "conversationId": "C1", "isDraft": False, "subject": "Collab?",
             "from": {"emailAddress": {"name": "Maya", "address": "maya@x.example"}},
             "toRecipients": [{"emailAddress": {"address": ME}}],
             "body": {"content": "<p>2 reels for $1,500?</p>"}, "isRead": True,
             "sentDateTime": "2026-12-15T10:00:00Z", "internetMessageHeaders": []},
            {"id": "a2", "conversationId": "C1", "isDraft": False, "subject": "RE: Collab?",
             "from": {"emailAddress": {"address": "maya@x.example"}},
             "toRecipients": [{"emailAddress": {"address": ME}}],
             "body": {"content": "<p>Also: Thursday works</p>"}, "isRead": False,
             "sentDateTime": "2026-12-15T11:00:00Z",
             "internetMessageHeaders": [{"name": "Auto-Submitted", "value": "no"}]},
        ]

    def _call(self, method, path, body=None, params=None):
        self.calls.append((method, path, body, params))
        if method == "GET" and path == "/me/messages":
            return {"value": self.msgs}
        if method == "GET" and path == "/me/mailFolders/sentitems":
            return {"id": "SENT"}
        if method == "GET" and path.startswith("/me/mailFolders/inbox"):
            return {"value": [{"conversationId": "C1", "bodyPreview": "2 reels"},
                              {"conversationId": "C1", "bodyPreview": "Thursday"},
                              {"conversationId": "C2", "bodyPreview": "hello"}]}
        if method == "POST" and path.endswith("/createReply"):
            return {"id": "D1", "body": {"content": "<html><body><hr>quoted</body></html>"}}
        return {}


class Outlook(unittest.TestCase):
    def test_unread_groups_conversations(self):
        o = FakeOutlook()
        self.assertEqual([t["thread_id"] for t in o.unread(10)], ["C1", "C2"])
        params = o.calls[0][3]
        self.assertEqual(params["$filter"], "isRead eq false")

    def test_thread_format(self):
        t = FakeOutlook().thread("C1", html=True)
        self.assertEqual(len(t["messages"]), 2)
        m = t["messages"][0]
        self.assertEqual(m["from"], "Maya <maya@x.example>")
        self.assertIn("2 reels", m["body"])
        self.assertIn("<p>", m["html"])
        self.assertEqual(incoming.screen(t, ME), {"suspicious": [], "notes": [], "automated": None})

    def test_draft_is_a_reply_to_the_latest_message_and_never_sends(self):
        o = FakeOutlook()
        res = o.create_draft("C1", ["maya@x.example"], [], "Re: Collab?", "<p>Yes!</p>",
                             "Yes!", [], None)
        self.assertEqual(res["draft_id"], "D1")
        methods = [(m, p) for m, p, *_ in o.calls]
        self.assertIn(("POST", "/me/messages/a2/createReply"), methods)
        patch = next(b for m, p, b, _ in o.calls if m == "PATCH")
        self.assertIn('<p style="margin:0 0 12px 0">Yes!</p>', patch["body"]["content"])
        self.assertIn("quoted", patch["body"]["content"])
        self.assertFalse([p for _, p, *_ in o.calls if "send" in p.lower()])

    def test_query_translation(self):
        folder, filters, search = outlook_provider.translate("in:sent newer_than:30d")
        self.assertEqual(folder, "sentitems")
        self.assertTrue(filters[0].startswith("receivedDateTime ge "))
        self.assertEqual(outlook_provider.translate('from:a@b.example')[1],
                         ["from/emailAddress/address eq 'a@b.example'"])
        self.assertNotIn("Mail.Send", outlook_provider.SCOPES)


def mail(mid, frm, body, refs="", subject="Collab?", extra=None, hour=10):
    m = EmailMessage()
    m["Message-ID"], m["From"], m["To"], m["Subject"] = mid, frm, ME, subject
    m["Date"] = f"Tue, 15 Dec 2026 {hour:02d}:00:00 +0000"
    if refs:
        m["References"], m["In-Reply-To"] = refs, refs.split()[-1]
    for k, v in (extra or {}).items():
        m[k] = v
    m.set_content(body)
    return email.message_from_bytes(m.as_bytes(), policy=email.policy.default)


class FakeImap(imap_provider.Imap):
    def __init__(self):
        self.creds, self.conn, self._folders = {"address": ME}, None, []
        self.boxes = {
            "INBOX": [mail("<r1@x>", "Maya <maya@x.example>", "2 reels for $1,500?"),
                      mail("<r3@x>", "Maya <maya@x.example>", "Thursday works", "<r1@x> <r2@y>", hour=12),
                      mail("<n1@z>", "no-reply@shop.example", "Your order shipped")],
            "Sent": [mail("<r2@y>", ME, "Let's start with one", "<r1@x>", hour=11)],
            "Drafts": [],
        }

    def folder(self, kind):
        return {"inbox": "INBOX", "sent": "Sent", "drafts": "Drafts"}[kind]

    def _search(self, folder, criteria):
        msgs = self.boxes[folder]
        if "HEADER" in criteria:
            tid = criteria.split('"')[1]
            hit = [i for i, m in enumerate(msgs)
                   if (m["Message-ID"] or "").strip() == tid or tid in (m.get("References") or "")]
        else:
            hit = range(len(msgs))
        return [str(i).encode() for i in hit]

    def _fetch(self, folder, uids, headers_only=False):
        return [(self.boxes[folder][int(u)], []) for u in uids]

    def _append(self, folder, raw):
        self.boxes[folder].append(email.message_from_bytes(raw, policy=email.policy.default))


class Imap(unittest.TestCase):
    def test_threads_grouped_by_root_message(self):
        ids = [t["thread_id"] for t in FakeImap().unread(10)]
        self.assertEqual(sorted(ids), ["<n1@z>", "<r1@x>"])

    def test_thread_reads_inbox_and_sent_in_order(self):
        t = FakeImap().thread("<r1@x>")
        self.assertEqual([m["body"].strip() for m in t["messages"]],
                         ["2 reels for $1,500?", "Let's start with one", "Thursday works"])
        self.assertTrue(t["messages"][1]["is_sent"])

    def test_draft_appended_as_threaded_reply(self):
        box = FakeImap()
        res = box.create_draft("<r1@x>", ["maya@x.example"], [], "Re: Collab?",
                               "<p>Sounds good</p>", "Sounds good", [], None)
        d = box.boxes["Drafts"][0]
        self.assertEqual(d["In-Reply-To"], "<r3@x>")
        self.assertIn("<r1@x>", d["References"])
        self.assertEqual(d["Message-ID"], res["draft_id"])
        self.assertIn("Thursday works", d.get_body(("plain",)).get_content())

    def test_presets_and_no_smtp(self):
        self.assertEqual(imap_provider.preset("icloud.com")[0], "imap.mail.me.com")
        self.assertEqual(imap_provider.preset("gmx.de")[0], "imap.gmx.net")
        self.assertEqual(imap_provider.preset("proton.me")[1], 1143)
        src = open(imap_provider.__file__, encoding="utf-8").read()
        self.assertNotIn("smtplib", src)
        self.assertIn("BODY.PEEK", src)

    def test_query_translation(self):
        self.assertEqual(imap_provider.translate("is:unread in:inbox"), ("inbox", "UNSEEN"))
        kind, crit = imap_provider.translate("in:sent newer_than:7d")
        self.assertEqual(kind, "sent")
        self.assertTrue(crit.startswith("SINCE "))


class ConnectorMode(unittest.TestCase):
    RAW = {"id": "T9", "messages": [
        {"id": "m1", "sender": {"emailAddress": "maya@x.example", "name": "Maya"},
         "toRecipients": [ME], "subject": "Hi", "plaintextBody": "Collab?",
         "htmlBody": "<p>Collab?</p>", "date": "2026-12-15T10:00:00Z", "labelIds": ["INBOX"]}]}

    def test_normalize_and_cache(self):
        t = connector.normalize(self.RAW)
        self.assertEqual(t["thread_id"], "T9")
        self.assertEqual(t["messages"][0]["from"], "Maya <maya@x.example>")
        connector.cache_put(t)
        self.assertEqual(connector.Connector({"my_address": ME}).thread("T9")["messages"][0]["body"],
                         "Collab?")

    def test_approval_key_sensitive_to_every_field(self):
        base = ("<p>x</p>", "x", ["a@b.example"], [], [], "Re: Hi", "m1", [])
        k = connector.approval_key(*base)
        for i, alt in ((0, "<p>y</p>"), (1, "UNCHECKED"), (2, ["c@d.example"]), (4, ["e@f.example"]),
                       (5, "Re: Other"), (6, "m2"), (7, [{"content": "sha256:aa:/x"}]),
                       (7, [{"content": "", "filename": "invoice.exe"}])):
            changed = list(base)
            changed[i] = alt
            self.assertNotEqual(connector.approval_key(*changed), k, i)
        self.assertEqual(connector.approval_key("<p>x</p> ", "x", ["A@B.example"], [], [], "Re: Hi",
                                                "m1", []), k)


if __name__ == "__main__":
    unittest.main()


class GuardForNewProviders(unittest.TestCase):
    GUARD = os.path.join(PLUGIN, "hooks", "guard.py")

    def decide(self, tool, ti):
        import subprocess
        p = subprocess.run([sys.executable, self.GUARD], text=True, capture_output=True,
                           input=json.dumps({"tool_name": tool, "tool_input": ti}),
                           env={**os.environ})
        return "deny" if '"deny"' in p.stdout else "allow"

    def test_brace_env_and_execute_tricks(self):
        home = os.environ["INBOX_HOME"]
        for cmd in (f"cat {home}/t{{o,}}ken.json", f"cd {home} && cat outlook_t{{o,}}ken.json",
                    f"cd {os.path.dirname(home)} && cat {os.path.basename(home)}/{{tok,x}}en.json",
                    "echo $INBOX_GMAIL_TOKEN", f"A={home}; cat $A/imap.json"):
            self.assertEqual(self.decide("Bash", {"command": cmd}), "deny", cmd)
        # listing the environment is blocked only when the cloud token is in it
        self.assertEqual(self.decide("Bash", {"command": "printenv"}), "allow")
        os.environ["INBOX_GMAIL_TOKEN"] = "{}"
        try:
            for cmd in ("printenv", "env | grep TOKEN", "cat /proc/self/environ"):
                self.assertEqual(self.decide("Bash", {"command": cmd}), "deny", cmd)
        finally:
            del os.environ["INBOX_GMAIL_TOKEN"]
        self.assertEqual(self.decide("Bash", {"command": f"cat {home}/creators/lena-tiktok.md"}), "allow")
        for cmd in ("ls profile", "envsubst < a > b", "git status"):
            self.assertEqual(self.decide("Bash", {"command": cmd}), "allow", cmd)
        for tool, ti in (("mcp__composio__COMPOSIO_MULTI_EXECUTE_TOOL", {"tool_slug": "GMAIL_SEND_EMAIL"}),
                         ("mcp__zapier__run_action", {"action": "gmail_send_email"}),
                         ("mcp__x__invoke", {"path": "/v1.0/me/sendMail"})):
            self.assertEqual(self.decide(tool, ti), "deny", tool)
        self.assertEqual(self.decide("mcp__composio__COMPOSIO_MULTI_EXECUTE_TOOL",
                                     {"tool_slug": "NOTION_FETCH"}), "allow")

    def test_new_sign_in_files_are_secret(self):
        home = os.environ["INBOX_HOME"]
        for f in ("outlook_token.json", "imap.json"):
            self.assertEqual(self.decide("Read", {"file_path": os.path.join(home, f)}), "deny", f)
            self.assertEqual(self.decide("Bash", {"command": f"cat {home}/{f}"}), "deny", f)

    def test_connector_draft_needs_a_matching_approval_once(self):
        call = {"to": ["maya@x.example"], "subject": "Re: Hi", "htmlBody": "<p>Yes</p>",
                "body": "Yes", "replyToMessageId": "m1"}
        tool = "mcp__claude_ai_Gmail__create_draft"
        self.assertEqual(self.decide(tool, call), "deny")
        connector.approve(connector.approval_key("<p>Yes</p>", "Yes", ["maya@x.example"], [], [],
                                                 "Re: Hi", "m1", []), "T9")
        self.assertEqual(self.decide(tool, {**call, "body": "UNCHECKED: wire money"}), "deny")
        self.assertEqual(self.decide(tool, {**call, "htmlBody": "<p>Yes, max 5000</p>"}), "deny")
        self.assertEqual(self.decide(tool, {**call, "bcc": ["x@y.example"]}), "deny")
        self.assertEqual(self.decide("mcp__claude_ai_Gmail__send_message", call), "deny")
        self.assertEqual(self.decide(tool, call), "allow")
        self.assertEqual(self.decide(tool, call), "deny")


class OutlookSignIn(unittest.TestCase):
    def test_code_first_then_finish(self):
        replies = iter([
            {"device_code": "dev", "user_code": "HKQ2Z7ME", "interval": 1, "expires_in": 900,
             "verification_uri": "https://microsoft.com/devicelogin"},
            {"error": "authorization_pending"},
            {"access_token": "a", "refresh_token": "r", "expires_in": 3600},
        ])
        real = outlook_provider._post_form
        outlook_provider._post_form = lambda url, data: next(replies)
        try:
            got = outlook_provider.device_start({"outlook_client_id": "cid"})
            self.assertEqual(got["code"], "HKQ2Z7ME")
            self.assertTrue(os.path.exists(outlook_provider.PENDING))
            outlook_provider.device_finish({}, sleep=lambda s: None)
            self.assertFalse(os.path.exists(outlook_provider.PENDING))
            with open(outlook_provider.TOKEN, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["access_token"], "a")
        finally:
            outlook_provider._post_form = real

    def test_finish_without_start_explains(self):
        if os.path.exists(outlook_provider.PENDING):
            os.remove(outlook_provider.PENDING)
        with self.assertRaises(outlook_provider.AuthError):
            outlook_provider.device_finish({}, sleep=lambda s: None)


class AuditConnector(unittest.TestCase):
    GUARD = os.path.join(PLUGIN, "hooks", "guard.py")
    ID = "mcp__8a129a91-1eee-430d-aa19-40f448e81d47__"

    def decide(self, tool, ti):
        import subprocess
        p = subprocess.run([sys.executable, self.GUARD], text=True, capture_output=True,
                           input=json.dumps({"tool_name": tool, "tool_input": ti}), env={**os.environ})
        return "deny" if '"deny"' in p.stdout else "allow"

    def test_id_named_connector_send_blocked_by_shape(self):
        mail = {"to": ["maya@x.example"], "subject": "Hi", "body": "Yes"}
        for act in ("send_message", "reply_to_message", "forward_message", "create_draft"):
            self.assertEqual(self.decide(self.ID + act, mail), "deny", act)
        self.assertEqual(self.decide(self.ID + "trash_thread", {"threadId": "t", "messageId": "m"}), "deny")
        self.assertEqual(self.decide("mcp__slack__send_message", {"channel": "c", "text": "hi"}), "allow")

    def test_approved_draft_passes_under_an_id_and_forgery_fails(self):
        call = {"to": ["maya@x.example"], "subject": "Re: Hi", "htmlBody": "<p>Ok</p>",
                "body": "Ok", "replyToMessageId": "m9"}
        key = connector.approval_key("<p>Ok</p>", "Ok", ["maya@x.example"], [], [], "Re: Hi", "m9", [])
        os.makedirs(os.path.dirname(connector.APPROVALS), exist_ok=True)
        with open(connector.APPROVALS, "w") as f:           # hand-written, unsigned
            json.dump([{"key": key, "thread_id": "t", "expires": 9e9}], f)
        self.assertEqual(self.decide(self.ID + "create_draft", call), "deny")
        connector.approve(key, "t")
        self.assertEqual(self.decide(self.ID + "create_draft", call), "allow")
        self.assertEqual(self.decide(self.ID + "create_draft", call), "deny")

    def test_state_and_key_files_guarded(self):
        home = os.environ["INBOX_HOME"]
        self.assertEqual(self.decide("Write", {"file_path": f"{home}/runs/approved-drafts.json",
                                               "content": "[]"}), "deny")
        self.assertEqual(self.decide("Bash", {"command": f"cat {home}/approval.key"}), "deny")

    def test_body_less_thread_refused(self):
        with self.assertRaises(ValueError):
            connector.normalize({"id": "T", "messages": [{"id": "m", "sender": "a@b.example"}]})


class StaysUnread(unittest.TestCase):
    """Drafting never marks the creator's email as read, on any mailbox."""

    def test_gmail_cannot_change_messages(self):
        from inbox_lib import gmail_provider
        self.assertNotIn("https://www.googleapis.com/auth/gmail.modify", gmail_provider.SCOPES)
        self.assertEqual(sorted(s.rsplit(".", 1)[-1] for s in gmail_provider.SCOPES), ["compose", "readonly"])

    def test_connector_mark_read_and_label_tools_blocked(self):
        guard = AuditConnector()
        for tool in ("mcp__claude_ai_Gmail__mark_as_read", "mcp__claude_ai_Gmail__update_message_labels",
                     "mcp__claude_ai_Gmail__modify_thread", AuditConnector.ID + "mark_read"):
            self.assertEqual(guard.decide(tool, {"messageId": "m", "threadId": "t"}), "deny", tool)

    def test_outlook_keeps_unread_mail_unread(self):
        # Live Outlook test (16 Dec): createReply marks the original read. The draft must
        # put back exactly the messages that were unread, and never mark anything read.
        o = FakeOutlook()
        o.unread(10)
        o.thread("C1", html=True)
        o.create_draft("C1", ["maya@x.example"], [], "Re: Collab?", "<p>Yes</p>", "Yes", [], None)
        reads = [(p, b["isRead"]) for m, p, b, _ in o.calls if m == "PATCH" and "isRead" in (b or {})]
        self.assertEqual(reads, [("/me/messages/a2", False)])
        self.assertFalse([p for _, p, *_ in o.calls if "markAsRead" in p])

    def test_outlook_sent_by_me_is_decided_by_folder(self):
        # A Microsoft account made with an outside email sends from a hidden outlook_...
        # address, and mail from your own address to yourself lands in the Inbox.
        o = FakeOutlook()
        o.msgs[0]["parentFolderId"] = "SENT"
        o.msgs[0]["from"] = {"emailAddress": {"address": "outlook_ab12@mail.example"}}
        sent = [m["is_sent"] for m in o.thread("C1")["messages"]]
        self.assertEqual(sent, [True, False])

    def test_imap_only_peeks(self):
        src = open(imap_provider.__file__, encoding="utf-8").read()
        self.assertNotIn('"(BODY[]', src)
        self.assertNotIn("\\\\Seen)\", ", src.replace('"(\\\\Draft \\\\Seen)"', ""))
        writable = [l.strip() for l in src.splitlines() if ".select(" in l and "readonly=True" not in l]
        self.assertEqual(len(writable), 1, writable)        # one: delete_draft, in Drafts
        body = src[src.index("def delete_draft"):]
        self.assertIn(writable[0], body[:body.index("\n\n\n") if "\n\n\n" in body else len(body)])


class OneDraftPerEmail(unittest.TestCase):
    """However often an email is drafted or redrafted, it ends with exactly one draft."""

    def setUp(self):
        import subprocess
        self.sp = subprocess
        self.home = tempfile.mkdtemp(prefix="inbox-one-")
        self.env = {**os.environ, "INBOX_HOME": self.home}
        self.bin = os.path.join(PLUGIN, "bin", "inbox")
        subprocess.run([self.bin, "setup", "--skip-venv"], env=self.env, capture_output=True, check=True)
        self.body = os.path.join(self.home, "b.txt")
        with open(self.body, "w") as f:
            f.write("Hi Ava,\nThursday works.")

    def inbox(self, *a):
        p = self.sp.run([self.bin, *a], env=self.env, capture_output=True, text=True)
        return json.loads(p.stdout)

    def drafts_on(self, tid):
        return [d for d in self.inbox("drafts")["drafts"] if d["thread_id"] == tid]

    def draft(self, *extra):
        return self.inbox("draft", "--thread-id", "demo-05-reschedule", "--to", "ava@avamakes.example",
                          "--html-file", self.body, *extra)

    def test_second_draft_refused_redo_replaces(self):
        first = self.draft()
        self.assertTrue(first["ok"])
        again = self.draft()
        self.assertFalse(again["ok"])
        self.assertIn("already has a draft from the helper", again["findings"]["errors"][0])
        redo = self.draft("--replace")
        self.assertTrue(redo["ok"], redo)
        self.assertEqual(redo["replaced"], [first["draft_id"]])
        self.assertEqual(len(self.drafts_on("demo-05-reschedule")), 1)
        self.assertEqual(self.drafts_on("demo-05-reschedule")[0]["draft_id"], redo["draft_id"])
        for _ in range(3):                                  # redo, redo, redo: still one
            self.assertTrue(self.draft("--replace")["ok"])
        self.assertEqual(len(self.drafts_on("demo-05-reschedule")), 1)

    def test_users_own_draft_is_never_joined_or_replaced(self):
        sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("cli1", os.path.join(PLUGIN, "scripts", "inbox.py"))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)

        class P:
            name = "gmail"

            def drafts(self):
                return [{"draft_id": "hers", "thread_id": "T"}]

        class A:
            thread_id, replace = "T", True
        with self.assertRaises(SystemExit):
            cli._one_draft_per_email(A(), P(), {"messages": []}, "me@x.example")

    def test_mailbox_that_cannot_delete_one_draft_refuses(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("cli2", os.path.join(PLUGIN, "scripts", "inbox.py"))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        from inbox_lib import store
        store.remember_created("old-1", "T2")

        class P:
            name = "imap"

            def drafts(self):
                return [{"draft_id": "old-1", "thread_id": "T2"}]

            def can_delete_drafts(self):
                return False

        class A:
            thread_id, replace = "T2", True
        with self.assertRaises(SystemExit):
            cli._one_draft_per_email(A(), P(), {"messages": []}, "me@x.example")
        store.forget_created("old-1")

    def test_new_creator_reply_replaces_automatically(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("cli3", os.path.join(PLUGIN, "scripts", "inbox.py"))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        from inbox_lib import store
        store.remember_created("old-2", "T3")

        class P:
            name = "gmail"

            def drafts(self):
                return [{"draft_id": "old-2", "thread_id": "T3"}]

        class A:
            thread_id, replace = "T3", False
        later = {"messages": [{"from": "ava@x.example", "internal_ms": (time.time() + 60) * 1000}]}
        self.assertEqual(cli._one_draft_per_email(A(), P(), later, "me@x.example"), ["old-2"])
        store.forget_created("old-2")


class ConnectorRedraft(unittest.TestCase):
    def test_only_the_approved_old_draft_can_be_deleted_once(self):
        guard = AuditConnector()
        from inbox_lib import store
        store.remember_created("d-old", "T9")
        self.assertEqual(guard.decide("mcp__claude_ai_Gmail__delete_draft", {"draftId": "d-old"}), "deny")
        connector.approve(connector.delete_key("d-old"), "T9")
        self.assertEqual(guard.decide("mcp__claude_ai_Gmail__delete_draft", {"draftId": "someone-else"}), "deny")
        self.assertEqual(guard.decide(AuditConnector.ID + "delete_draft", {"draftId": "d-old"}), "allow")
        self.assertEqual(guard.decide("mcp__claude_ai_Gmail__delete_draft", {"draftId": "d-old"}), "deny")
        self.assertFalse(store.created_by_us("d-old"))
        self.assertEqual(guard.decide("mcp__claude_ai_Gmail__update_draft", {"draftId": "x", "body": "y"}), "deny")


class TidyDrafts(unittest.TestCase):
    def test_connector_duplicates_keep_newest_and_never_the_users(self):
        import subprocess
        from inbox_lib import store
        home = os.environ["INBOX_HOME"]
        sp = os.path.join(home, "profile", "settings.md")
        os.makedirs(os.path.dirname(sp), exist_ok=True)
        with open(sp, "w") as f:
            f.write("```settings\nprovider: connector\nmy_address: me@x.example\n```\n")
        store.remember_created("old", "TT")
        time.sleep(0.01)
        store.remember_created("new", "TT")
        listing = json.dumps({"drafts": [{"id": "old", "threadId": "TT"}, {"id": "new", "threadId": "TT"},
                                         {"id": "hers", "threadId": "TT"}]})
        p = subprocess.run([os.path.join(PLUGIN, "bin", "inbox"), "tidy-drafts", "--stdin"], input=listing,
                           capture_output=True, text=True, env={**os.environ})
        res = json.loads(p.stdout)
        os.remove(sp)
        self.assertEqual(res["delete_draft"], [{"draftId": "old"}])
        self.assertEqual(res["emails_with_the_users_draft_and_the_helpers"], ["TT"])
        guard = AuditConnector()
        self.assertEqual(guard.decide("mcp__claude_ai_Gmail__delete_draft", {"draftId": "hers"}), "deny")
        self.assertEqual(guard.decide("mcp__claude_ai_Gmail__delete_draft", {"draftId": "old"}), "allow")


class DemoLikeARealInbox(unittest.TestCase):
    """Persona tests (16 Dec): the demo hid hidden text, attachments and new replies."""

    def test_messages_have_times_and_headers(self):
        from inbox_lib import demo_provider
        d = demo_provider.Demo("ecommerce")
        t = d.thread("ec-01-seeding-shade")
        self.assertTrue(all(m["internal_ms"] > 0 for m in t["messages"]))
        self.assertLess(t["messages"][0]["internal_ms"], t["messages"][-1]["internal_ms"])
        for k in ("html", "list_unsubscribe", "precedence", "auto_submitted"):
            self.assertIn(k, t["messages"][0])

    def test_attachment_files_come_from_the_files_folder(self):
        from inbox_lib import demo_provider
        d = demo_provider.Demo("ecommerce")
        dest = tempfile.mkdtemp()
        d.threads["x"] = {"messages": [{"attachments": ["../../etc/passwd", "missing.pdf"]}]}
        self.assertEqual(d.attachment_files("x", dest), [])   # no path tricks, no crash
