---
name: inbox-setup
description: >
  Guided setup for non-technical users, in the order the page promises: connect the
  inbox, learn from their sent mail, ask only the gaps, practice drafts, first run,
  schedule. Use for "set up my inbox", "connect my email", "learn from my emails",
  "where am I?", "is it working?", "run it every day", or a missing-setup error.
---

# Inbox setup

The user may be non-technical. Do the work, explain each step in one plain sentence,
never leave them at an error, hand over only what needs their hands (a click, a password).
Name stages, never number them (the web page has its own numbers). Email only: other
channels (LinkedIn, DMs) are out of scope - say so in one line.

`inbox` is on PATH once the plugin is installed; if a shell says `command not found`,
use `"${CLAUDE_PLUGIN_ROOT}/bin/inbox"` and suggest `/reload-plugins`.

**How every stage ends:** a ✓ line saying what just happened, then `inbox progress`'s
`next_say` as **Next, say: "…"**. "Where am I?" -> `inbox progress` (its `summary`,
e.g. "4 of 7 done; next: practice drafts"). One step at a time: show it, say what they
should see on screen ("a blue **Enable** button, top left"), wait for "done". A step
fails twice -> explain it plainly and offer help from hello@fluencrs.com; never loop.

## 1 - Install (2 minutes)

`inbox setup`: the private folder `~/.claude/inbox/`, templates, libraries (no or old Python
-> "Installing Python"). The demo (`provider: demo`, fictional, nothing connected) is optional.

## 2 - Connect your inbox (5 minutes)

Ask: "Which email do you answer creators from: Gmail, Outlook, or something else?" One
setup = one brand and one mailbox. Agency: say plainly that every unread Inbox email gets
drafted for that brand, so other clients' mail needs its own mailbox or a mail rule moving
it out of the Inbox; a "skip brand X" rule goes in `house-rules.md`, never only in chat.
Then follow that section of `references/connect-email.md`:

- **Gmail or Google Workspace** -> Claude's Gmail connector (`provider: connector`).
  One switch, no Google Cloud. Their company blocks connectors -> `connect-gmail.md`.
- **Outlook, Microsoft 365, Hotmail** -> `provider: outlook`, run `inbox auth` at once.
- **Anything else** (iCloud, Yahoo, GMX, WEB.DE, T-Online, Fastmail, Zoho, Proton...)
  -> `provider: imap` with an app password.

A work account that needs approval -> `inbox it-note` to forward. Never read, print or
copy a token or password file.

## 3 - Learn from their emails (10 minutes, mostly yours)

Learn first, ask later, in parallel: 1. **Voice** -> the `voice-builder` skill (it reads their sent mail).
2. **Business** -> ask for the website once; read it and its pricing page; draft
   `company.md` and the pitch in `program.md`.
3. **Deals** -> `inbox learn` (connector: first pipe their sent creator threads from the
   last year into `inbox screen`). From `deals`: how they open, counter and settle. From
   `terms`: payment, usage rights, exclusivity, tax -> draft `deals.md`, `affiliate.md`.
   From `creators`: offer a creator note each.
4. **Rates** -> `rate_rows` are candidates: show them ("You settled at $1,100 for a reel
   with Maya. Use these?"), then `inbox rate-bands` and the `rate-engine` skill. Never
   set a money number they haven't confirmed.

Tell them what you learned in 5 lines, with one example each.

## 4 - Ask only the gaps (5-10 minutes)

`inbox profile-status`, then ask about what's still `TODO`, 3 at a time, with examples
and `none` allowed; `program.md` only for what `inbox program` lists as unset. Money and
terms are confirmed, never assumed; unknown -> `TODO` (drafts stay silent on it).
`settings.md`: link domains, teammates, `emoji_punctuation` from `inbox learn`'s `style`
(none: ask "Looks great. 💜 or Looks great 💜?"; the second is `drop`).

## 5 - Practice drafts (15 minutes)

`inbox practice` turns on the practice sandbox and prints the spec: write the six emails
for THEIR company (fictional creators, real products and prices), run the
`inbox-auto-draft-workflow` skill, open `~/.claude/inbox/demo-output/index.html`. They
correct in plain words ("too generous for a first collab") -> a rule (the workflow's
`references/self-tuning.md`), redraft. Happy -> `inbox practice --done` (sandbox off).

## 6 - First real run

Recommend "Safer permissions" below. "Run my inbox, only the 5 most recent unread." Show
where drafts are (Drafts, threaded under each email; originals stay unread) and how it
learns: "send what you like, edit what you don't".

## 7 - Put it on a schedule

"Twice every weekday?" Never a chat timer (`/loop`, a reminder: they die with the chat).
- **Claude desktop app:** a tool that creates scheduled tasks -> create it yourself; else
  **Scheduled** in the sidebar -> new task: folder `claude-workspace`, the times, mode
  **Bypass permissions** ("so it doesn't stop to ask while you're away; it still can't
  send"), prompt *Run my inbox (scheduled): start with `inbox run start --scheduled`; if
  it says skipped, stop.* Runs while the app is open (a missed run starts on open, once).
- **Terminal only:** `inbox schedule-line --times 09:30,15:30 --weekdays`, into `crontab -e`.
Write the times to `schedule:` only once the task exists; the step counts as done after
the first scheduled run (`inbox last-run` warns if runs stop). "Pause" -> you run `inbox
pause`/`resume` (never tell them to type `inbox ...`: it only exists inside Claude).

Finish with `inbox start-here` (open it for them), then the `inbox-checkup` skill.

## Safer permissions (recommend, and do it with their OK)

- **Scheduled runs: Bypass permissions** (nobody is there to click). **Sessions they
  watch: normal prompts**, a real extra layer. The guard works in both modes.
- To avoid a prompt on every `inbox` call, add `"permissions": {"allow": ["Bash(inbox:*)"]}`
  to `~/.claude/settings.json`. Show them the change before saving it.
- Any mail connector (Gmail, Outlook): find its send, reply, forward and trash tools in
  your tool list by what they do - in the Claude app the server part is often an id
  (`mcp__1a2b3c4d__send_message`), which the guard can't tell is mail outside a run.
  Propose `"deny"` rules for those exact names. Keep its read tools and `create_draft`:
  the guard lets `create_draft` through only with an `inbox approve`.

## Installing Python

Mac: `python3 --version`; accept the developer tools if offered. Below 3.9: install from
<https://www.python.org/downloads/> and re-run `inbox setup`. Windows: python.org, **Add
python.exe to PATH** ticked; commands in Git Bash or WSL.

## When something fails

Read the error, say what it means in one sentence, fix it, re-run.

| Error | Meaning / fix |
|---|---|
| `not connected yet`, `expired`, `could not sign in` | stage 2 again for that provider |
| `my_address` missing | connector mode: set it to the Gmail connector's address |
| `not screened yet` | connector mode: read the thread with get_thread, pipe it to `inbox screen` |
| `no rates.md` / rates `TODO` | stage 3, or carry on - money drafts ask for stats |
| a draft refused with `errors` | the safety checks caught something; fix the draft, not the check |
