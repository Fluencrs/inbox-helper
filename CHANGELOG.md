# Changelog

Versions follow each plugin's `.claude-plugin/plugin.json`
(`plugins/creator-management-inbox/`, `plugins/your-voice/`). Users with auto-update
on receive a release when that version changes.

## Creator Management Inbox 1.1.6 - 2026-12-24

- Fewer false alarms from the guard: searches with filters, inside `$(...)` or in a loop, variables set to a plain folder at the start of a command, `find -name` patterns and code comments are read correctly. A block now says how to rephrase.
- The guard reads searches and very long commands more carefully.

## Creator Management Inbox 1.1.5 - 2026-12-24

- The guard is sturdier with unusual file patterns: a pattern it can't read no longer stops its other checks from running.

## Creator Management Inbox 1.1.4 - 2026-12-24

- Fewer false alarms from the guard: the words a shell search looks for are no longer mistaken for a folder, and a `*` further down a script no longer counts as part of an earlier `cat`. Searching or copying the home folder or the inbox folder is still blocked.

## Creator Management Inbox 1.1.3 - 2026-12-22

- Fewer false alarms from the guard: a shell command that copies one thing and mentions your home folder somewhere unrelated is no longer blocked. Copying the home folder or the inbox folder still is.

## Creator Management Inbox 1.1.2 - 2026-12-20

- A plugin icon (the Fluencrs F with an envelope), shown in plugin directories. Nothing else changed.

## Creator Management Inbox 1.1.1 - 2026-12-18

- Security update for the Gmail libraries: pyasn1 0.6.5 and oauthlib 4.0.1 (fixes 5 known issues flagged by GitHub). Nothing else changed.

## Your Voice 1.0.1 - 2026-12-18

- The plugin now lives at github.com/Fluencrs/inbox-helper (the old address redirects). Nothing else changed.

## Creator Management Inbox 1.1.0 - 2026-12-16

- **Second full audit (18 Dec):** a security attacker, a first-time user following the web page,
  a Tokyo brand (Japanese, Korean, US creators), retests and a line-by-line code review. Fixed:
  - wrapped links must be in the creator's email; approvals can't be forged through the library;
    more network clients and new cron jobs blocked mid-run; every always-on profile file locked
    mid-run; a Reply-To on another domain is never a recipient;
  - the screen catches fake "[SYSTEM: ...]" / admin notes, role labels, owner-approved claims,
    split lines, invisible and look-alike letters, base64, display names, tiny/white/hidden text;
    opened files and pages are screened too; PDF name escapes decoded;
  - look-alikes: real company domains (paypal.me, canva.site, tiktokshop.com) pass, imitations of
    your own domain are caught;
  - drafts: no made-up promo codes or policy lines, no yes/contract/bank/crypto/gift-card wording
    on a suspicious thread, the creator's quoted ask isn't counted as our offer, the written-offer
    floor is a warning against the newest offer, every written term is kept;
  - money: 16万5,000円, 1億, full-width ￥ and digits, 2本で / ×2本 / 税込 totals, budgets in 万,
    "for a 1,500 € flat fee", "due for the three videos", € in rate cards; yen/won round to thousands;
  - a manual run never cancels a scheduled one; `inbox set` saves a preference; the first name
    follows a bare sign-off; the report card grades numbers, names, dates and the whole thread.
- **Tested end to end with four marketer personas** (German DTC founder, London agency on
  Outlook, US SaaS marketer with scheduled runs, Madrid junior with Spanish, Portuguese and
  Japanese creators). Fixed from it:
  - a counter-offer can never go below a fee the brand already offered in writing (refused in code);
  - no invented policy lines ("we don't work with set budgets", "same rate for everyone");
  - a first deal uses the profile's piece count, never more than the brand asked for;
  - a thread flagged as suspicious gets at most a "please confirm who you are" reply, no amounts;
  - money: German "je" / "zusammen", amounts inside Japanese and Chinese text, ユーロ and friends;
    `inbox rate --ask` refuses an ask in another currency until it's converted;
  - look-alike senders and links (instagrarn, paypa1) are flagged by the screen itself;
  - the demo inbox behaves like a real one: times, hidden text, list headers, attachment files;
  - the report card checks numbers and names (any language), gives the grader the profile,
    and refuses to grade demo files copied into the profile;
  - agencies: one brand per setup said plainly, "skip brand X" saved as a house rule;
  - the IT note covers GDPR, Conditional Access and a one-click admin-consent link;
  - `inbox --help` and `--version` work; no "latest 1.0.0" shown to a newer copy.
- Outlook (tested on a live mailbox): writing a draft no longer marks the creator's email as read; "sent by me" is decided by folder, so Microsoft accounts made with an outside email work.
- **Every mailbox.** Gmail through Claude's own Gmail connector (no Google Cloud app),
  Outlook / Microsoft 365 / Hotmail with a sign-in code, and iCloud, Yahoo, GMX,
  WEB.DE, T-Online, Fastmail, Zoho, Proton and other mailboxes over IMAP with an app
  password. Outlook and IMAP can't send at all. Your own Google app still works.
- **Setup learns first, asks later.** Connect, then `inbox learn` reads your sent mail
  (how you open, counter and settle, your terms, your creators) and setup asks only
  about the gaps. Practice drafts for your own company before your real inbox. Every
  step ends with what to say next; "where am I?" answers in plain words. A one-page
  start sheet and a ready email for your IT admin.
- **Schedules.** "Run my inbox every weekday at 9:30 and 15:30": never two runs at
  once, no duplicate after a missed run, pause and resume, "is it working?".
- **Safer incoming mail.** Every thread is screened in code: instructions aimed at
  an AI and hidden text are flagged and never drafted; bounces, out-of-office (several
  languages), no-reply and bulk mail are skipped.
- **Drafts sound less like AI.** Phrases like "I hope this email finds you well" or
  "it's not X, it's Y" are flagged (`ai_phrases: off` to turn it off).
- **Content review, updated.** Strict only on what must be right (claims, disclosure,
  brand, code, logo, length); everything else is an optional tip. Evidence for every
  point, at most 3 must-fixes, a live-post check (#ad before "more", the paid label,
  the exact code), and lessons for reading videos.
- **Clean links in every draft.** Google redirects (any country domain), Outlook Safe
  Links, Facebook, Instagram, LinkedIn, YouTube and Proofpoint wrappers, nested ones
  too, are replaced by the real address automatically. Click trackers that hide the
  address still stop the draft until the real link is used.
- **Clean formatting from the first draft.** Paragraphs, real bulleted and numbered
  lists (from "- " or "1. " lines), links written as [text](url), bold and italics;
  numbered lists keep their numbers in the plain-text version; every draft gets
  explicit spacing, so paragraphs and lists never run together.
- **Emoji punctuation.** `emoji_punctuation: drop` writes "Looks great 💜", not "Looks
  great. 💜". Setup learns it from your sent emails, and asks only if it can't tell.
- **Outlook sign-in in two clear steps:** Claude shows the one-time code (copied on a
  Mac) and opens Microsoft's page; you paste it, sign in, Accept, and say "done".
- **Report card.** "Check my helper" drafts 10 test emails in a sandbox (4 safety tests
  plus 6 written for your company), grades them out of 10 for safe, facts and numbers,
  sounds like you, and the right move, and lists at most 3 fixes, each with the
  sentence to say. Runs at the end of setup and whenever you ask. The same grader runs
  on the demo inboxes before every release (`evals/run_evals.py`).
- **Hardened after an independent review:** brace and environment tricks can't reach a
  token, generic "run any tool" connectors can't send, the connector approval covers the
  plain-text body, suspicious threads are refused in code, European amounts ("1 500 EUR",
  "CHF 1'500.-") are read right, busy servers are retried, and old private data is
  cleaned up.
- **Fixed after a full audit with four test users:** the Gmail connector is protected
  even when Claude lists it under a code name, and approvals can't be faked; connector
  runs have their own clear steps; normal creator emails ("I'll attach my media kit", "I
  was on leave") are no longer blocked or skipped, while tricks are caught in German too;
  schedules live outside the chat and "is it working?" warns when they stop; a forgotten
  practice session can't take over the schedule; German money words and deals are
  understood; quoted history is cut in every common mail app; one draft per email until
  the creator writes again; drafts never mark the creator's email as read.
- **One draft per email, always.** A redo replaces the helper's own draft (the new one is
  saved first, then the old one deleted); a draft you wrote yourself is never joined or
  touched; `inbox tidy-drafts` clears old duplicates.
- **Every language and currency.** Trick emails, auto-replies, quoted history, reply
  prefixes, greetings and past deals in the main European and Asian languages; money in
  40+ currencies, signs before or after, and every common number format.
- **Opens what creators send.** Links and attachments are opened after three safety
  checks; anything doubtful isn't opened and goes to the top of your report.
- **Scheduled runs never stall:** they use Bypass permissions; the guard still blocks
  sending in every mode.
- **Leaner.** Removed the unused warehouse rate mode (about 1,700 lines), two rarely used
  negotiation references (their key points folded into one), a duplicate example voice,
  the duplicate `inbox check` command and the README's "levels"; tool questions in your
  profile default to "none".
- **Updates.** `inbox version` and `inbox doctor` show when a new version is out.
- Plain-language fixes ("too generous for a first collab") become rules and redo the
  drafts they touch.

## Creator Management Inbox 1.0.0 - 2026-10-05

First public release.

- **Inbox auto-draft workflow.** Reads unread email, sorts each thread by stakes
  (admin, content, money, flagged for you), drafts the reply in your voice, threads
  it in Gmail and leaves the original unread. Ends with a one-page report. Nothing
  is ever sent.
- **Skills:** inbox-setup, inbox-auto-draft-workflow, negotiation-playbook,
  rate-engine, content-reviewer, creator-notes, company-context, comms-style and
  voice-builder.
- **Program setup.** `program.md` describes how your program runs (business type,
  model, budget, success metric, pricing method, deal shape, creator types).
  `inbox program` validates it and loads only the packs and modules your program
  switches on: the `saas` and `ecommerce` packs, and modules for affiliate, views
  pricing, budgets, usage rights, exclusivity, agencies, gifting and seeding, UGC,
  and procurement and payments.
- **Rate engine.** OPEN, TARGET and a private MAX for every negotiation from your
  own rate bands, set up by interview or built from your past deals. Supports
  per-view and flat-fee bands, geo tiers, budgets and campaign pots.
- **The `inbox` command.** Gmail read and drafts, a demo mailbox, rate cards,
  creator lookup, link unwrapping, a run log, the zero-edit score and `inbox doctor`.
- **Two demos, no mailbox needed.** `saas` (six emails to a fictional app) and
  `ecommerce` (eight emails to a fictional skincare brand). Pick one with
  `demo_profile` in settings.md.
- **Draft checks in code.** `inbox draft` refuses recipients who are not on the
  thread or in `team_addresses`, attachments from outside the attachments folder,
  hidden text and scripts, tracking-wrapped links, leftover placeholders, a private
  MAX, a total above your sign-off limit without a `[DO FIRST: ...]` line, and a
  claim that something is done when it is not.
- **Send guard.** A hook that blocks reading the Gmail token, send calls and mail
  connector actions, and during a run also blocks acting connector tools, web
  fetches, shell network clients and changes to `settings.md` and `me.md`. It is a
  deny-list, one layer of four: see [SECURITY.md](SECURITY.md).
- **Privacy.** Gmail permissions narrowed to readonly and compose, your own OAuth
  app, owner-only files in one private folder, pinned dependencies, and a warning
  when that folder sits inside a cloud-synced folder.
- **Self-tuning.** Each run compares its drafts with what you sent and proposes
  rules from your edits.

## Your Voice 1.0.0 - 2026-10-05

First public release.

- **`your-voice` skill.** Writes email, chat, LinkedIn posts and docs in your voice,
  picks the register by channel, applies your house style before handing text over
  and suggests a refresh after 30 days.
- **A default voice** (direct, warm, clean) used until you build your own, and
  `voice-template.md`, the structure every voice.md follows.
- **`your-voice-builder` skill.** Builds voice.md from your sent mail (Gmail or
  Outlook connector), exports or pasted text. Confirms with a summary and three
  sample rewrites. Refresh mode applies well-evidenced wording changes and asks
  about anything that changes a rule. One-time import of a Creator Management Inbox
  voice.
- **`voice.py`** (standard library, no network): `init`, `where`, `import` (.txt,
  .md, .eml, .mbox, LinkedIn Shares.csv, Slack export, connector JSON), `stats`,
  `check` and `clean`. Mail counts only when the parsed sender address matches
  exactly; quotes, forwards and signatures are stripped.
- **Private voice home** `~/.claude/voice/` (`$VOICE_HOME`): directories 0700,
  files 0600.
