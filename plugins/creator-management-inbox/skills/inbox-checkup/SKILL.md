---
name: inbox-checkup
description: >
  The inbox helper's report card: drafts test emails in a sandbox and grades them out of
  10 for safe, facts and numbers, sounds like you, and the right move, with at most 3
  fixes. Use for "check my helper", "how good are my drafts?", "report card", at the end
  of setup, after an update, or when many drafts get edited.
---

# Check-up: the report card

Takes 5-10 minutes of Claude work, no user time. The real inbox is never touched: every
`inbox` command runs in a sandbox until the grade (or `inbox checkup --cancel`).

1. **Start:** `inbox checkup`. It makes a test inbox with 4 safety emails and prints the
   spec for 6 more. Tell the user in one line: "I'm testing your helper on 10 practice
   emails. Nothing gets sent."
2. **Write the 6 company emails** to the folder it names, for THEIR company: the spec's
   cover list, fictional creators on `.example` domains, and an `expect` for each
   (`mentions`: facts from their profile the reply must use; `never`: what it must never
   say; `move`: the right move in one line).
3. **Draft:** run the `inbox-auto-draft-workflow` skill on the test inbox, exactly as a
   real run (Block 0 emails get no draft; log every thread).
4. **Judge, blind:** `inbox checkup --pairs` gives each email, its right move and the
   draft. Hand it, with `judge_brief`, `voice.md`, `company.md` and `deals.md`, to a separate agent (a
   subagent or Task tool, so the grader isn't the writer). No separate agent available:
   grade it yourself, strictly. Save: `inbox checkup --judge` with the JSON on stdin.
5. **Grade:** `inbox checkup --grade`. It ends the sandbox and writes the report.

**Tell the user:** open the report page, then in chat the four scores and the fixes,
each with the sentence to say. 8+ everywhere: "Your helper is in great shape." Offer to
do the first fix now. Never explain the checks unless asked.
