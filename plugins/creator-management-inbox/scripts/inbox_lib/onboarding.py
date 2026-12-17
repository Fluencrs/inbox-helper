"""Setup helpers: learn from sent mail, where-am-I, the IT note, the start page,
and the practice inbox.

    learn(threads, me)     voice samples, past deal numbers, terms and creators
                           found in the user's own mail - setup fills the profile
                           from these and asks only about the gaps
    progress(state)        the 7 setup steps, done or not, and what to say next
    it_note(provider, me)  a ready email for the IT admin who approves the connection
    start_here(...)        the one-page "start here" sheet (HTML)
"""
import html as h
import json
import os
import re

from . import paths
from .body import strip_quoted
from email.utils import parseaddr

MONEY = re.compile(
    r"(?:(?P<cur1>[$€£]|USD|EUR|GBP)\s?(?P<a1>\d[\d.,]*\s?[kK]?)"
    r"|(?P<a2>\d[\d.,]*\s?[kK]?)\s?(?P<cur2>[$€£]|USD|EUR|GBP|dollars|euros?|pounds))")
FORMAT = re.compile(r"\b(reels?|tiktoks?|shorts?|videos?|stor(?:y|ies)|posts?|carousels?|"
                    r"integrations?|dedicated|ugc|lives?|streams?|podcasts?|newsletters?|"
                    r"bundles?|packages?|beitr\u00e4ge|beitrag|pakete?)\b", re.I)
# Per-view pricing and caps: "$25 CPM", "25 EUR per 1,000 views", "capped at $3,000".
PER_VIEW = re.compile(r"\b(cpm|per\s*1[,.]?000\s*views|per\s+thousand\s+views|"
                      r"pro\s*1\.?000\s*(views|aufrufe)|tkp)\b", re.I)
CAP_BEFORE = re.compile(r"(capped\s+at|cap\s+of|up\s+to|max(imum)?(\s+of)?|h\u00f6chstens|"
                        r"maximal|bis\s+zu|gedeckelt\s+(bei|auf))\s*$", re.I)
VIEWS = re.compile(r"(\d[\d.,]*\s?[kKmM]?)\s*(?:avg\.?|average|median)?\s*views", re.I)
AGREED = re.compile(r"\b(deal|agreed|confirmed|works for (me|us)|sounds good|let'?s do it|"
                    r"perfect|happy with that|locked in|signed|einverstanden|abgemacht|passt|"
                    r"machen wir|klingt gut|d'accord|parfait|c'est bon|[\u00e7c]a marche|"
                    r"de acuerdo|perfecto|trato hecho|vale|va bene|perfetto|d'accordo|affare fatto|"
                    r"combinado|fechado|perfeito|akkoord|prima|afgesproken|zgoda|umowa|"
                    r"[\u00f6o]verenskommet|avtalat|aftalt|anla[s\u015f]t[\u0131i]k|договорились|"
                    r"согласен|согласна)\b", re.I)
TERMS = {
    "payment": r"\b(paypal|wise|bank transfer|iban|invoice|net ?\d{2}|within \d+ (?:days|business days)|"
               r"upfront|50 ?%|on delivery|after (?:the )?post(?:ing)?|rechnung|\u00fcberweisung|"
               r"zahlbar|zahlungsziel|innerhalb von \d+ tagen|vorkasse|factura|fattura|fatura|"
               r"facture|factuur|faktur\w*|transferencia|virement|bonifico|transfer\u00eancia|"
               r"overboeking|przelew|счет|сч[её]т)\b",
    "usage_rights": r"\b(usage rights?|whitelist\w*|spark ads?|paid usage|boost\w*|"
                    r"\d+[- ]days? of usage|in perpetuity|organic only|nutzungsrechte?|"
                    r"werberechte?|\d+ tage nutzung|derechos de uso|droits d'(?:utilisation|usage)|"
                    r"diritti di utilizzo|direitos de uso|gebruiksrechten|prawa do wykorzystania|"
                    r"anv\u00e4ndningsr\u00e4tt\w*|brugsret\w*|права на использование)\b",
    "exclusivity": r"\b(exclusiv\w+|competitors?|exklusiv\w*|wettbewerb\w*|esclusiv\w+|"
                   r"exclusividad|concorren\w+|competencia|concurren\w+|wy\u0142\u0105czno\w+|"
                   r"эксклюзив\w*)\b",
    "tax": r"\b(vat|ust|w-?9|w-?8\w*|tax id|reverse charge|mwst|zzgl|netto|brutto|"
           r"kleinunternehmer|iva|tva|btw|moms|mva|alv|kdv|dph|ндс|gst|irpf|nif|cif)\b",
    "gifting": r"\b(gift(?:ed|ing)?|send (?:you )?(?:a|the) (?:kit|box|product)|seeding|pr package)\b",
    "affiliate": r"\b(affiliate|commission|discount code|promo code|% off)\b",
}


def _amount(txt):
    t = txt.replace(" ", "").lower()
    mult = 1000 if t.endswith("k") else 1
    t = t.rstrip("k")
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", t):
        t = t.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t):
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", ".")
    try:
        return round(float(t) * mult, 2)
    except ValueError:
        return None


def money_mentions(text):
    out = []
    for m in MONEY.finditer(text or ""):
        amt = _amount(m.group("a1") or m.group("a2") or "")
        if not amt or amt < 20:
            continue
        a, b = max(0, m.start() - 80), min(len(text), m.end() + 80)
        ctx = re.sub(r"\s+", " ", text[a:b]).strip()
        fmt = FORMAT.search(ctx)
        views = VIEWS.search(ctx)
        near = text[max(0, m.start() - 30):min(len(text), m.end() + 40)]
        out.append({"amount": amt, "currency": (m.group("cur1") or m.group("cur2")),
                    "pricing": "cap" if CAP_BEFORE.search(text[max(0, m.start() - 25):m.start()])
                    else "per_view" if PER_VIEW.search(near) else "flat",
                    "format": fmt.group(1).lower() if fmt else None,
                    "views": _amount(views.group(1).lower().replace("m", "000k"))
                    if views else None, "context": ctx})
    return out


def learn(threads, me):
    """Everything setup can learn from the user's mail, without asking."""
    me = me.lower()
    deals, creators, terms, own = [], {}, {k: [] for k in TERMS}, []
    for t in threads:
        mine, theirs, agreed = [], [], False
        for m in t["messages"]:
            if m.get("is_draft"):
                continue
            sender = parseaddr(m.get("from", ""))[1].lower()
            from_me = sender == me or m.get("is_sent")
            body = strip_quoted(m.get("body") or "")
            if from_me:
                own.append(body)
            if not from_me and sender:
                creators[sender] = creators.get(sender, 0) + 1
            for mm in money_mentions(body):
                (mine if from_me else theirs).append(mm)
            if AGREED.search(body) and (mine or theirs):
                agreed = True
            for k, rx in TERMS.items():
                hit = re.search(rx, body, re.I)
                if hit and len(terms[k]) < 6:
                    a = max(0, hit.start() - 60)
                    terms[k].append({"thread_id": t["thread_id"], "from_me": bool(from_me),
                                     "quote": re.sub(r"\s+", " ", body[a:hit.end() + 80]).strip()})
        if mine or theirs:
            deals.append({
                "thread_id": t["thread_id"], "subject": t["messages"][0].get("subject", ""),
                "your_first": mine[0] if mine else None,
                "their_first": theirs[0] if theirs else None,
                "your_last": mine[-1] if mine else None,
                "their_last": theirs[-1] if theirs else None,
                "looks_agreed": agreed})
    rows = []
    style = emoji_style(own)
    for d in deals:
        settled = d["your_last"] if d["looks_agreed"] and d["your_last"] else None
        if settled and settled["format"] and settled["pricing"] == "flat":
            rows.append({"format": settled["format"], "fee": settled["amount"],
                         "views": settled["views"] or "", "thread_id": d["thread_id"]})
    return {
        "deals": deals,
        "rate_rows": rows,
        "terms": {k: v for k, v in terms.items() if v},
        "style": style,
        "writing": _writing(own),
        "creators": sorted(({"email": e, "messages": n} for e, n in creators.items()),
                           key=lambda x: -x["messages"])[:60],
        "per_view": sorted({f"{m['amount']:g} {m['currency']} per 1,000 views" for d in deals
                            for k in ("your_first", "your_last")
                            if (m := d[k]) and m["pricing"] == "per_view"}),
        "read": "deals: per thread, your first offer, their first ask and where each ended "
                "(looks_agreed = a yes after a number). rate_rows are candidates for "
                "`inbox rate-bands`: confirm them with the user before using any. terms: "
                "how they handle payment, usage rights and so on, quoted - fill deals.md "
                "from these and ask only about what's missing.",
    }


def _writing(bodies):
    from .checkup import writing_style
    return writing_style(bodies) if bodies else {}


def emoji_style(bodies):
    """How the user writes around emojis, from their own emails: how often they use
    one, and whether a "." or "," comes before it. suggest = the emoji_punctuation
    setting to propose, or None when there isn't enough to tell (then ask)."""
    from .safety import EMOJI
    with_emoji = [b for b in bodies if re.search(EMOJI, b)]
    joined = "\n".join(with_emoji)
    before = len(re.findall(r"(?<![.,])[.,]\s*" + EMOJI, joined))       # "great. 💜" ("..." isn't)
    bare = len(re.findall(r"[^\W_]\)?\s+" + EMOJI, joined))          # "great 💜", any alphabet
    total = before + bare
    suggest = None if total < 3 else ("drop" if bare >= 0.75 * total else
                                      "keep" if before >= 0.75 * total else None)
    return {"emails": len(bodies), "with_emoji": len(with_emoji),
            "punct_before_emoji": before, "no_punct_before_emoji": bare,
            "suggest_emoji_punctuation": suggest}


STEPS = [
    ("installed", "Install the helper", "set up my inbox"),
    ("connected", "Connect your inbox", "connect my email"),
    ("learned", "Learn from your emails", "learn from my emails"),
    ("profile", "Answer what it couldn't work out", "finish my profile"),
    ("practiced", "Check practice drafts", "show me practice drafts"),
    ("first_run", "First real run", "run my inbox"),
    ("scheduled", "Put it on a schedule", "run my inbox every weekday at 9:30 and 15:30"),
]


def progress(state):
    done = [k for k, *_ in STEPS if state.get(k)]
    nxt = next(((k, label, say) for k, label, say in STEPS if not state.get(k)), None)
    return {
        "steps": [{"step": i + 1, "name": label, "done": bool(state.get(k))}
                  for i, (k, label, _) in enumerate(STEPS)],
        "done": len(done), "of": len(STEPS),
        "summary": (f"{len(done)} of {len(STEPS)} done; next: {nxt[1].lower()}" if nxt
                    else "All set: it runs on its own. Say 'is it working?' any time."),
        "next_say": nxt[2] if nxt else None,
    }


ACCESS = {
    "connector": ("Claude's Gmail connector (Google Workspace add-on approval may be needed)",
                  "read mail and create drafts through Claude's Gmail connector"),
    "gmail": ("a private Google Cloud OAuth app in our own project",
              "gmail.readonly (read) and gmail.compose (create drafts)"),
    "outlook": ("Microsoft Graph, signed in by the user (device code)",
                "Mail.ReadWrite (read and create drafts), User.Read, offline_access - NOT Mail.Send"),
    "imap": ("IMAP with an app password", "read over IMAP and save drafts to the Drafts folder; "
             "no SMTP (no sending)"),
}


OUTLOOK_DETAIL = (
    "\nFor Microsoft 365 specifically:\n"
    "- App: \"Creator Management Inbox\", a public client (no secret), published by Fluencrs"
    "{app}. It signs in with a one-time code (device code flow), as the user.\n"
    "- Delegated permissions: Mail.ReadWrite (read mail, create drafts), User.Read (the "
    "address), offline_access (stay signed in). NOT Mail.Send, so it cannot send.\n"
    "- Mail.ReadWrite would also allow moving or deleting mail. The tool has no command for "
    "either, and its guard blocks Graph calls that try.\n"
    "- Sign-in uses the device code flow. If Conditional Access blocks device code sign-in, "
    "an exception for this app (or for me) is needed.\n"
    "- Publisher: Fluencrs is not a Microsoft-verified publisher yet, so users can't approve it "
    "themselves in most companies: an admin approves it once.\n"
    "- To approve for everyone: open https://login.microsoftonline.com/organizations/adminconsent"
    "?client_id={client_id} as an admin. Afterwards it is under Entra admin center -> "
    "Enterprise applications -> Creator Management Inbox. Or register your own app (Entra -> "
    "App registrations -> New, public client flows on, the three delegated permissions above) "
    "and send me its Application (client) ID.\n")


def repo_url():
    try:
        with open(os.path.join(paths.PLUGIN_ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("repository") or "the project's GitHub repo"
    except (OSError, ValueError):
        return "the project's GitHub repo"


def it_note(provider, me, app_id=""):
    how, scopes = ACCESS.get(provider, ACCESS["connector"])
    return (
        f"Subject: Approval request: AI drafting assistant for {me or 'my mailbox'}\n\n"
        "Hi,\n\n"
        "I'd like to use the Creator Management Inbox, an open-source helper that runs in "
        "Claude Code on my laptop and drafts replies to creator emails for me to review. "
        "Could you approve the connection below?\n\n"
        f"- Mailbox: {me or '(my work address)'}\n"
        f"- How it connects: {how}\n"
        f"- Access it needs: {scopes}\n"
        "- What it never does: send, delete, forward or label mail. Every reply stays a "
        "draft until I press send myself. A guard blocks send tools, and the code has no "
        "send command.\n"
        "- Where data stays: on my laptop (profile, notes and the sign-in, readable only by "
        "my user account). Nothing is sent to the authors of the tool. Emails are "
        "processed by Anthropic under our Claude account's terms when drafting.\n"
        "- Personal data (GDPR): creator emails hold names, addresses and rates. Anthropic acts "
        "as a processor under our Claude plan's commercial terms (check that plan's data "
        "retention and training settings); the tool itself keeps notes only on my laptop, and "
        "run logs are deleted after 90 days.\n"
        "- How to remove it: revoke the app in the admin console (or I run "
        "`inbox disconnect`), and delete ~/.claude/inbox.\n"
        f"- Source and security notes: {repo_url()} (see SECURITY.md).\n"
        + (OUTLOOK_DETAIL.format(app=f" (app id {app_id})" if app_id else "",
                                 client_id=app_id or "<app id>")
           if provider == "outlook" else "")
        + "\nThanks!\n")


def start_here(provider, me, schedule=None, version=""):
    where = {
        "connector": "in Gmail, under Drafts, threaded under each email",
        "gmail": "in Gmail, under Drafts, threaded under each email",
        "outlook": "in Outlook, in the Drafts folder and inside each conversation",
        "imap": "in your mail app's Drafts folder",
        "demo": "in the practice page that opens in your browser",
    }.get(provider, "in your Drafts folder")
    say = [("run my inbox", "drafts a reply to every unread creator email"),
           ("Maya's draft is too generous: never more than $1,200 for a first collab",
            "fix a draft in plain words; it becomes a rule and the drafts are redone"),
           ("run my inbox every weekday at 9:30 and 15:30", "put it on a schedule"),
           ("is it working?", "when it last ran and what it did"),
           ("pause my inbox / resume my inbox", "stop or restart scheduled runs")]
    rows = "".join(f"<li><b>&ldquo;{h.escape(a)}&rdquo;</b><br><span>{h.escape(b)}</span></li>"
                   for a, b in say)
    sched = (f"<p>Scheduled: <b>{h.escape(schedule)}</b>. Your laptop needs to be on; a run "
             "it missed starts when you open it.</p>") if schedule else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport"
content="width=device-width,initial-scale=1"><title>Start here - Creator Management Inbox</title>
<style>body{{font:16px/1.5 -apple-system,system-ui,sans-serif;max-width:640px;margin:40px auto;
padding:0 20px;color:#1d1b19}}h1{{font-size:28px;margin:0 0 4px}}.sub{{color:#666;margin:0 0 28px}}
h2{{font-size:18px;margin:28px 0 8px}}li{{margin:0 0 12px}}li span{{color:#555}}
.box{{background:#f6f3ee;border-radius:12px;padding:14px 18px}}</style></head><body>
<h1>Your inbox helper is ready</h1>
<p class="sub">{h.escape(me or '')} &middot; version {h.escape(version)}</p>
<div class="box"><b>Where your drafts appear:</b> {where}. It never sends: you read, change a
word if you like, and press send.</div>{sched}
<h2>Things to say to Claude</h2><ol>{rows}</ol>
<h2>If something looks off</h2>
<p>Say <b>&ldquo;check my inbox setup&rdquo;</b>: Claude finds and fixes it. Still stuck?
Email <a href="mailto:hello@fluencrs.com">hello@fluencrs.com</a>.</p>
<h2>To stop it</h2><p>Say <b>&ldquo;disconnect my inbox&rdquo;</b>. Your mail is untouched.</p>
</body></html>"""
