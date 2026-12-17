# Creator Management Inbox

**Your creator inbox, drafted in your voice.** Claude reads your unread partnership
emails, decides what an experienced influencer marketing manager would do, and
leaves a ready-to-send draft under each one in Gmail, Outlook or any other mailbox.
Rate negotiations, script
feedback, go-live instructions, renewals, reschedules, declines. **It never sends
anything.** You glance, edit if you want, and hit send.

Built for people who run creator partnerships - brand-side partnership managers,
founders doing influencer marketing themselves, and anyone answering creators,
UGC makers and affiliates who is short on time.

> **Try it in about 15 minutes without connecting anything.** The demo answers six
> fictional creator emails (a rate counter, a script review, a renewal, a
> reschedule, an affiliate question and an email that tries to trick the AI), so
> you can judge the drafts before you give it access to anything. Sell physical
> products? Ask Claude to *switch to the e-commerce demo* for eight emails to a
> skincare brand: seeding, a late post, usage rights, an unpaid invoice, a payment scam.

---

## What you get

| | |
|---|---|
| **Inbox auto-draft** | Reads every unread email, sorts it (admin -> content -> money), drafts the reply you'd have written, threads it in Gmail, leaves the original unread, and gives you a one-page report |
| **Negotiation playbook** | Adapts to how your program runs - always-on or campaigns, per-creator fees or a budget pot, sales or reach or UGC - on top of a full rates-and-terms doctrine: the two-piece first deal, never a bare number, Voss-style calibrated questions, the re-scope counter, renewals, recalibrations, graceful exits |
| **Rate engine** | OPEN / TARGET / private MAX for every negotiation, from *your* rate bands - set up by interview or built from your past deals |
| **Your voice** | Reads your sent emails and interviews you for 5 minutes, then every draft sounds like you. House rules (no em dashes, words you never use) enforced automatically |
| **Content reviewer** | Reviews scripts and videos against a performance rubric and writes the feedback in your voice |
| **Creator notes** | One private note per creator: history, results, preferences, fees - so replies and renewals start from facts, not memory |
| **Safety built in** | Drafts only. Emails are treated as untrusted. A guard blocks send tools. Details in [SECURITY.md](SECURITY.md) |

It gets better the more you use it: each run compares its drafts with what you
actually sent and proposes rules from your edits. Target: 90%+ of drafts sent
without a single change.

## How it works (30 seconds)

```mermaid
flowchart LR
  A[Unread emails] --> B{Sort by stakes}
  B -->|admin, thanks, dates| C[Block 1: light replies]
  B -->|script or video| D[Block 2: content review]
  B -->|rates, renewals, terms| E[Block 3: negotiation + rate engine]
  B -->|legal, disputes, suspicious| F[Block 0: flagged for you]
  C & D & E --> G[Safety checks]
  G --> H[Draft in Gmail, threaded, original left unread]
  H --> I[You review and send]
```

Full walkthrough: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md).

---

## Get started

### What you need

- **Claude Code** - in the Claude desktop app (Code tab) or the terminal.
  [Install guide](https://code.claude.com/docs/en/setup).
- **A Mac, Linux, or Windows with WSL**, and Python 3.9+. A Mac has it, but the first
  use may ask to install Apple's free developer tools: click Install and wait a few
  minutes. Claude will help on other systems.
- **Your mailbox:** Gmail or Google Workspace (through Claude's Gmail connector),
  Outlook or Microsoft 365, or iCloud, Yahoo, GMX, WEB.DE, Fastmail, Zoho, Proton and
  other mailboxes over IMAP.
- About **45-60 minutes** for the full setup, most of it Claude's work, not yours.
- **One brand per setup.** One setup is one company and one mailbox. Agencies running
  several client brands from one inbox aren't supported yet.

### Step 1 - Install (2 minutes)

In Claude Code, type these two commands:

```
/plugin marketplace add Fluencrs/inbox-helper
```

```
/plugin install creator-management-inbox@creator-management-inbox-skills
```

Then **turn on updates** so you get improvements automatically: type `/plugin`,
open **Marketplaces**, select **creator-management-inbox-skills**, choose **Enable
auto-update**. Run `/reload-plugins` (or restart Claude Code).

### Step 2 - Hand it to Claude

Paste this into Claude Code:

```
Set up my Creator Management Inbox. Start by connecting my inbox and learning from my
emails, then ask me about anything you couldn't work out, then show me practice drafts
to check. I'm not very technical, so explain each step in plain words.
```

That's it. Claude runs the `inbox-setup` skill and guides you through:

| Stage | Time | What happens |
|---|---|---|
| 1. Install | 2 min | A private folder on your computer for your profile and settings |
| 2. Connect your inbox | 5 min | Gmail through Claude's connector, Outlook with a sign-in code, other mailboxes with an app password ([guide](plugins/creator-management-inbox/skills/inbox-setup/references/connect-email.md)) |
| 3. Learn from your emails | 10 min | Your voice, your program, your terms and how you price (opening offer, how far you go, where you settle), from your sent mail and your website |
| 4. The gaps | 5-10 min | Questions only about what it couldn't work out |
| 5. Practice drafts | 15 min | Six practice emails for your own company, answered in your browser; fix anything in plain words |
| 6. First real run | 5 min | Drafts for your 5 newest unread emails, in your mailbox |
| 7. Schedule | 2 min | Twice every weekday, or whenever you like; a missed run starts when you open your laptop |

Want to look around first? Say "show me the demo": fictional emails, nothing connected.

### Step 3 - Use it

| Say | What happens |
|---|---|
| `run my inbox` | Drafts replies to every unread email, then reports |
| `run my inbox, only the 5 newest` | Same, limited |
| `reply to the email from Maya` | One thread |
| `what should I offer Maya? 41k views, US audience, she asked for $2,400` | A rate card and the recommended move |
| `review this script` + paste | Approve / request edits, feedback in your voice |
| `add Leo to my creator notes` | Creates his note from your email history |
| `Maya's draft is too generous: never more than $1,200 for a first collab` | Becomes a rule; affected drafts are redone |
| `run my inbox every weekday at 9:30 and 15:30` | Puts it on a schedule |
| `is it working?` / `pause my inbox` | When it last ran and what it did / stop scheduled runs |
| `build my voice` / `set up my rates` | Improve drafts / numbers any time |
| `where am I?` / `is everything set up?` | Setup progress / health check with the fix for anything missing |
| `check my helper` | A report card: test emails drafted in a sandbox, scored out of 10 for safe, facts, sounds like you and the right move, with up to 3 fixes |

---

## You are the sender

Every draft is a suggestion. You read it, you decide, you press send, and what you
send is yours: the numbers, the terms, the promises. Check every money email
before it goes out. The tool is provided as-is under the MIT licence, with no
warranty and no guarantee that a draft is correct.

## Support

Maintained by a small team, best effort. **Supported today:** Gmail (connector or your
own Google app), Outlook and Microsoft 365, and IMAP mailboxes, on macOS, in Claude Code.
Linux and Windows (WSL) should work but are less tested. Bugs and setup problems go in [Issues](../../issues/new/choose),
questions in [Discussions](../../discussions). We read everything and prioritise
what affects the most people; we can't offer one-to-one setup help or response
times.

## Your data stays yours

Everything personal lives in **one private folder on your computer**,
`~/.claude/inbox/`, readable only by your user account. It is never inside the
plugin, so updates never touch it, and it's never uploaded anywhere by this tool.

```
~/.claude/inbox/
  profile/      your program, company facts, voice, rates, settings (plain text, edit freely)
  creators/     one note per creator
  attachments/  the only folder drafts may attach files from
  runs/         what was drafted, for learning (text auto-deleted after 14 days)
  token.json, outlook_token.json, imap.json
                your mailbox sign-in, if you use one (never read by Claude directly)
```

**Please know:** to write a reply, Claude reads the email. That means email content
is processed by Anthropic's Claude models under your Claude account's terms.
If your company has an AI policy, check it first. See [SECURITY.md](SECURITY.md).

## Your Voice (a second plugin in this marketplace)

Want your voice in everything you write, not just creator emails? **Your Voice**
writes email, chat, LinkedIn posts and docs the way you would. It starts with a
strong default voice, learns yours from your sent writing when you say "build my
voice", and keeps it current with "refresh my voice". Your voice is one plain
`voice.md` in `~/.claude/voice/` that you can take to any AI tool.

```
/plugin install your-voice@creator-management-inbox-skills
```

Details: [plugins/your-voice/README.md](plugins/your-voice/README.md).

## FAQ

**Can it send emails by accident?** The tool has no send command, a guard blocks
mail connectors' send tools (and, during runs, every acting tool), and every draft
needs you to press send. Outlook and IMAP connections can't send at all (no send
permission, no sending server). Google has no "drafts only" permission, so for Gmail
we'd rather tell you exactly how this is enforced than promise more:
[SECURITY.md](SECURITY.md).

**Does it work with Outlook?** Yes: Outlook, Microsoft 365, Hotmail and Live, signed in
with a code. Also iCloud, Yahoo, GMX, WEB.DE, T-Online, Fastmail, Zoho, Proton and other
IMAP mailboxes, with an app password.

**What does it cost?** The skills are free and MIT-licensed. You need a Claude plan
that includes Claude Code. Every connection is free (the optional own Google app too).

**Will it work for my niche?** The playbook is niche-agnostic; your profile, rates
and voice make it yours. It's written from the brand/partnerships side of the table.

**How do I update it?** With auto-update on, nothing to do - you'll see "Plugin
updated, run /reload-plugins". Your profile is never touched by updates.

**How do I remove it?** Say "disconnect my inbox", then `/plugin uninstall
creator-management-inbox@creator-management-inbox-skills`, then delete `~/.claude/inbox/` if you
want your profile gone too.

## Feedback and support

- **Something broken?** [Open an issue](../../issues/new/choose).
- **A draft that wasn't good enough?** Use the "Draft quality" issue template -
  fictional or redacted examples only, please. This is how the playbook improves
  for everyone.
- **Ideas and questions:** [Discussions](../../discussions).
- If this saves you time, a star helps other partnership people find it.

Maintained by [Fluencrs](https://github.com/Fluencrs). See [CONTRIBUTING.md](CONTRIBUTING.md).
Licensed [MIT](LICENSE).
