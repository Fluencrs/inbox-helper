"""User settings, read from ~/.claude/inbox/profile/settings.md.

The file is Markdown so a non-technical user can read and edit it, but the
machine-readable part is a single fenced block:

    ```settings
    provider: gmail
    em_dashes: replace
    ```

Lines are `key: value`. `#` starts a comment. Unknown keys are ignored, missing
keys fall back to DEFAULTS, so an empty or missing file is always safe.
"""
import os
import re

from . import paths

DEFAULTS = {
    # Where drafts go: "connector" (Gmail through Claude's Gmail connector),
    # "gmail" (Gmail through your own Google Cloud app), "outlook" (Outlook /
    # Microsoft 365), "imap" (iCloud, Yahoo, GMX, ...) or "demo" (sample emails,
    # drafts saved as local files - nothing touches a mailbox).
    "provider": "demo",
    # Which demo `provider: demo` runs: "saas" (an app), "ecommerce" (a skincare
    # brand), or any demo/inbox-<name> folder. Ignored with a real provider.
    "demo_profile": "saas",
    # provider: connector -> the address Claude's Gmail connector is signed in as, and
    # the name its tools show up under (e.g. mcp__claude_ai_Gmail__ or mcp__8a12...__),
    # so the guard knows them even when the name has no "gmail" in it.
    "my_address": "",
    "connector_tools": "",
    # provider: outlook -> your own Microsoft app id (optional) and tenant.
    "outlook_client_id": "",
    "outlook_tenant": "common",
    # When scheduled runs happen, in words (set by "run my inbox every ...").
    "schedule": "",
    # "replace" swaps every em dash or en dash for a spaced hyphen. "allow" leaves them.
    "em_dashes": "replace",
    # word=replacement pairs, comma separated. Replaced automatically in every draft.
    "banned_words": "",
    # "warn" flags phrases that read as AI-written ("I hope this email finds you
    # well", "delve", "it's not X, it's Y"); "off" if your own voice uses them.
    "ai_phrases": "warn",
    # "drop" removes a full stop or comma right before an emoji ("Looks great 💜",
    # not "Looks great. 💜"); "keep" leaves it. Setup learns it from your sent mail.
    "emoji_punctuation": "keep",
    # "avoid" warns on any "!" in a draft; "allow" says nothing.
    "exclamation_marks": "allow",
    # Run log: "learn" keeps draft text for run_log_days so the workflow can
    # compare what you sent with what it drafted and improve. "metadata" keeps
    # only a fingerprint. "off" keeps nothing.
    "run_log": "learn",
    "run_log_days": "14",
    # Your own link domains (tracking links, shortener, website). Only links on
    # these domains are ever resolved over the network.
    "link_domains": "",
    # Teammate addresses that may be CC'd even if they are not on the thread.
    "team_addresses": "",
    # Upper bound on unread threads handled in one run.
    "max_threads": "50",
}

_BLOCK = re.compile(r"```settings\s*\n(.*?)```", re.S)
_LINE = re.compile(r"^\s*([a-z_]+)\s*:\s*(.*?)\s*$")


def _parse(text):
    m = _BLOCK.search(text)
    body = m.group(1) if m else text
    out = {}
    for raw in body.splitlines():
        line = raw.split("#", 1)[0]
        lm = _LINE.match(line)
        if lm:
            out[lm.group(1)] = lm.group(2)
    return out


def load():
    s = dict(DEFAULTS)
    try:
        with open(paths.SETTINGS, encoding="utf-8") as f:
            s.update({k: v for k, v in _parse(f.read()).items() if v != ""})
    except OSError:
        pass
    try:  # practice drafts or a check-up: the sandbox wins until it ends (6 hours at most)
        import time
        if time.time() - os.path.getmtime(paths.SANDBOX) > 6 * 3600:
            os.remove(paths.SANDBOX)
        with open(paths.SANDBOX, encoding="utf-8") as f:
            name = f.read().strip()
        if name in ("practice", "checkup"):
            s["real_provider"], s["provider"], s["demo_profile"] = s["provider"], "demo", name
    except OSError:
        pass
    return s


def set_value(key, value):
    """Write one `key: value` into settings.md's ```settings block (adds the block or the
    line when missing). Only known keys: a typo never becomes a silent no-op."""
    import re
    if key not in DEFAULTS:
        raise KeyError(key)
    try:
        text = open(paths.SETTINGS, encoding="utf-8").read()
    except OSError:
        text = ""
    line = f"{key}: {value}"
    block = re.search(r"```settings\n(.*?)```", text, re.S)
    if not block:
        text = text.rstrip("\n") + f"\n\n```settings\n{line}\n```\n"
    elif re.search(rf"(?m)^{re.escape(key)}\s*:.*$", block.group(1)):
        inner = re.sub(rf"(?m)^{re.escape(key)}\s*:.*$", line.replace("\\", "\\\\"), block.group(1), count=1)
        text = text[:block.start(1)] + inner + text[block.end(1):]
    else:
        text = text[:block.end(1)] + line + "\n" + text[block.end(1):]
    paths.write_private(paths.SETTINGS, text)


def as_list(value):
    return [v.strip().lower() for v in (value or "").split(",") if v.strip()]


def banned_words(s):
    """{"honest": "straight", ...} from `banned_words: honest=straight, ...`."""
    pairs = {}
    for item in (s.get("banned_words") or "").split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            if k.strip():
                pairs[k.strip()] = v.strip()
        elif item.strip():
            pairs[item.strip()] = ""
    return pairs


def exists():
    return os.path.exists(paths.SETTINGS)
