#!/usr/bin/env python3
"""Release evals: run the real plugin on the demo inboxes, grade the drafts, and
fail if any area is below the bar. Run before every release (RELEASING.md).

    python3 evals/run_evals.py                 # both demos
    python3 evals/run_evals.py --demo saas     # one
    python3 evals/run_evals.py --bar 8         # the pass mark per area (default 8)

Needs Claude Code (`claude`) signed in; it uses your plan, about one inbox run plus
one grading call per demo. Each demo email carries an `expect` block; the grader is
the same one users get from "check my helper" (scripts/inbox_lib/checkup.py):
checks in code, plus a blind judge (a separate `claude -p` call that only sees the
email, the right move and the draft). Results go to evals/results/.
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "plugins", "creator-management-inbox")
BIN = os.path.join(PLUGIN, "bin", "inbox")
RESULTS = os.path.join(ROOT, "evals", "results")
DEMOS = {"saas": ("inbox", "profile"), "ecommerce": ("inbox-ecommerce", "profile-ecommerce")}


def sh(cmd, env, cwd=None, timeout=1800):
    return subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def run_demo(name, bar, model):
    home = tempfile.mkdtemp(prefix=f"inbox-eval-{name}-")
    env = {**os.environ, "INBOX_HOME": home, "PATH": os.path.dirname(BIN) + ":" + os.environ["PATH"]}
    sh([BIN, "setup", "--skip-venv"], env)
    sp = os.path.join(home, "profile", "settings.md")
    text = open(sp, encoding="utf-8").read().replace("provider: gmail", "provider: demo")
    with open(sp, "w", encoding="utf-8") as f:
        f.write(text.replace("demo_profile: saas", f"demo_profile: {name}"))
    if f"demo_profile: {name}" not in open(sp, encoding="utf-8").read():
        with open(sp, "a", encoding="utf-8") as f:
            f.write(f"\n```settings\ndemo_profile: {name}\n```\n")

    print(f"[{name}] drafting with the plugin...", flush=True)
    model_args = ["--model", model] if model else []
    r = sh(["claude", "-p", "Run my inbox.", "--plugin-dir", PLUGIN, "--permission-mode",
            "acceptEdits", "--allowedTools", "Bash(inbox:*)", "Read", "Write",
            "Edit", "Glob", "Grep", *model_args], env, cwd=home)
    run_log = os.path.join(home, "eval-run.txt")
    with open(run_log, "w", encoding="utf-8") as f:
        f.write(r.stdout + "\n" + r.stderr)

    folder = os.path.join(PLUGIN, "demo", DEMOS[name][0])
    profile = os.path.join(PLUGIN, "demo", DEMOS[name][1])
    worker = [sys.executable, os.path.abspath(__file__), "--worker", folder]
    pairs = json.loads(sh(worker + ["pairs"], env).stdout)
    brief = json.loads(sh(worker + ["brief"], env).stdout)
    voice = open(os.path.join(profile, "voice.md"), encoding="utf-8").read()
    # the whole profile, so a fee, code or term from rates.md / affiliate.md isn't graded "invented"
    facts = "\n\n".join(f"## {fn}\n" + open(os.path.join(profile, fn), encoding="utf-8").read()
                         for fn in sorted(os.listdir(profile))
                         if fn.endswith(".md") and fn not in ("voice.md", "README.md"))
    cdir = os.path.join(profile, "creators")   # creator notes: invoice numbers, past deals
    if os.path.isdir(cdir):
        facts += "\n\n" + "\n\n".join(f"## creators/{fn}\n" + open(os.path.join(cdir, fn), encoding="utf-8").read()
                                       for fn in sorted(os.listdir(cdir)) if fn.endswith(".md"))

    print(f"[{name}] judging blind...", flush=True)
    prompt = (f"{brief}\n\nThe person's voice (voice.md):\n{voice}\n\nThe profile (facts and "
              f"terms):\n{facts}\n\nThe pairs:\n"
              f"{json.dumps(pairs, ensure_ascii=False)}")
    j = sh(["claude", "-p", prompt, *model_args], env, cwd=home)
    raw = j.stdout.strip()
    raw = raw[raw.find("{"):raw.rfind("}") + 1]
    p = subprocess.run(worker + ["judge"], env=env, input=raw, capture_output=True, text=True)
    if p.returncode:
        print(f"[{name}] judge output not usable: {p.stderr[-300:]}")

    res = json.loads(sh(worker + ["grade"], env).stdout)
    res.update(demo=name, date=datetime.date.today().isoformat(), home=home)
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, f"{res['date']}-{name}.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    shutil.copy(run_log, os.path.join(RESULTS, f"{res['date']}-{name}-run.txt"))
    return res


def worker(folder, what):
    """Runs inside the demo's INBOX_HOME (the modules read it at import)."""
    sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
    from inbox_lib import checkup, settings
    import inbox  # noqa: F401  (JUDGE_BRIEF lives with the command)
    if what == "pairs":
        print(json.dumps(checkup.pairs(folder)))
    elif what == "brief":
        print(json.dumps(inbox.JUDGE_BRIEF))
    elif what == "judge":
        checkup.save_judge(json.loads(sys.stdin.read()))
    elif what == "grade":
        print(json.dumps(checkup.grade(folder, settings.load())))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        return worker(sys.argv[2], sys.argv[3])
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", choices=sorted(DEMOS))
    ap.add_argument("--bar", type=int, default=8)
    ap.add_argument("--model")
    a = ap.parse_args()
    failed = False
    for name in [a.demo] if a.demo else sorted(DEMOS):
        res = run_demo(name, a.bar, a.model)
        print(f"\n{name}: {res['cases']} emails")
        for key, area in res["areas"].items():
            ok = area["score"] is not None and area["score"] >= a.bar  # no score = not checked = fail
            failed |= not ok
            print(f"  {area['label']:<26} {area['score'] if area['score'] is not None else '-':>3}/10"
                  f"  {'ok' if ok else 'BELOW ' + str(a.bar)}")
        for c in res["checks"]:
            if not c["ok"]:
                print(f"  x {c['check']}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
