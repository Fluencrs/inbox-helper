# Connector mode (`provider: connector`)

Gmail through Claude's own Gmail connector. Claude reads with the connector; the `inbox`
tool screens and checks; the connector saves the draft only as approved. Same run, three
swaps:

| Step | Instead of | Do |
|---|---|---|
| 0, 1 | `inbox unread`, `inbox drafts` | the connector's `search_threads` (`is:unread in:inbox`, paginate) and `list_drafts` |
| 2 | `inbox thread <id>` | `get_thread` with `messageFormat: FULL_CONTENT` -> save the result to a file with the Write tool -> `inbox screen --stdin < <file>` (its output is the thread to use, with `screen`) |
| create | `inbox draft ...` | `list_drafts` for this thread -> `inbox approve` (same flags, plus `--existing-draft <id>` for each draft on it, or `--no-drafts`) -> `create_draft` with exactly the object it prints -> `inbox log --draft-id <new id> --draft-file <body file>` -> `delete_draft` for each `then_delete_draft` (the old one it replaces) |

- Never pipe email text through a shell heredoc or `echo`: always the Write tool, then `<`.
- One draft per email: `inbox approve` refuses a second one (unless the creator wrote again,
  or `--replace` for a redo) and never touches a draft the user wrote. Old duplicates:
  `inbox tidy-drafts --stdin` with the `list_drafts` result.
- `inbox approve` refusing is the check working: fix the body, never call `create_draft`
  without its approval (the guard blocks it anyway).
- Never use the connector's send, reply, forward, label or trash tools.
