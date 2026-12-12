#!/usr/bin/env python3
"""Jev model router for Claude Code.  Usage: jev-router.py on|off|status|test|hook

`hook` runs on UserPromptSubmit. When routing is ON it asks Jev what kind of work the
prompt is and, if decide() routes it, tells the session to delegate to the matching
route-<level> agent. Any failure is logged and the prompt proceeds untouched.
"""
import json, os, sys, time, urllib.request
from collections import Counter
from pathlib import Path

DIR = Path.home() / ".claude" / "jev-router"
FLAG, LOG = DIR / "on", DIR / "log.jsonl"
API = "https://api.typesafe.ai/v1/systemone"
USD_PER_TOKEN = 0.042 / 1e6  # docs.typesafe.ai/models: input tokens only, output is free
JEV = "jev-1.14.0"  # pinned so a new Jev release can't silently move the thresholds
THRESHOLD = 0.7  # is_request, standalone, design
DOWN = 0.85      # sending work down to DeepSeek is the riskier route, so it needs more
COSTLY = 0.85    # costly-to-undo sends work to the priciest model, so it needs more too
WEB = 0.3        # DeepSeek has no web search: even a maybe keeps the task off it
MAX_CHARS = 20000  # shortcut: longer prompts are never routed, raise if big pastes should be
MODELS = {"tiny": "deepseek-4.1-flash", "standard": "deepseek-4.1-flash", "advanced": "opus", "expert": "opus"}

# ---- All question wording lives here -------------------------------------------------
QUESTIONS = {
    "size": {  # levels 0, 1, 2 -> tiny, standard, advanced
        "type": "score",
        "instructions": "How much work does `message` ask for?",
        "criteria": [
            "A factual question, a short explanation, a rename, or a one-line change",
            "A task in one or two files with a clear approach",
            "Work across several files or steps, or a problem whose cause is still unknown",
        ],
    },
    "design": {
        "type": "noul",
        "instructions": "Does `message` ask to design a system or to choose between approaches?",
        "criteria": {
            "true": "The message asks for an architecture, a design, or a comparison of options "
                    "with a recommendation",
            "false": "The message asks for a specific change, a fix, or an answer, with the "
                     "approach already clear",
        },
    },
    "costly": {
        "type": "noul",
        "instructions": "Could a mistake in the work `message` asks for be costly to undo?",
        "criteria": {
            "true": "A mistake could lose data, open a security hole, lock users out, or break a "
                    "live system",
            "false": "A mistake would be easy to spot and fix, such as a wrong answer or a bad "
                     "edit under version control",
        },
    },
    "needs_web": {
        "type": "noul",
        "instructions": "Does `message` need facts that may have changed recently, such as "
                        "prices, releases, news, or current versions?",
        "criteria": {
            "true": "The answer depends on the current state of the world, which must be looked "
                    "up online",
            "false": "The answer comes from general knowledge or from the files and commands at hand",
        },
    },
    "is_request": {
        "type": "noul",
        "instructions": "Does `message` ask for work to be done or a question to be answered?",
        "criteria": {
            "true": "The message asks for something to be made, changed, found, or explained",
            "false": "The message is a greeting, thanks, an approval such as 'yes go ahead', "
                     "or a remark that asks for nothing",
        },
    },
    "standalone": {
        "type": "noul",
        "instructions": "Could someone who has not seen the earlier conversation carry out `message`?",
        "criteria": {
            "true": "The message itself names what to work on and what to do with it",
            "false": "The message points at earlier work with words like 'it', 'that', "
                     "'the same' or 'the other one' without saying what they refer to",
        },
    },
}
# ---------------------------------------------------------------------------------------


def decide(a):
    """Jev's answers -> (level, p, route). Anything not routed, or any error, stays in the session."""
    n = lambda k: a[k]["noul"]
    s = [a["size"]["probabilities"][str(i)] for i in range(3)]
    if n("design") >= THRESHOLD or n("costly") >= COSTLY:
        level, p = "expert", max(n("design"), n("costly"))
    elif s[0] >= DOWN:
        level, p = "tiny", s[0]
    elif s[0] + s[1] >= DOWN:  # split between neighbouring sizes: take the bigger one
        level, p = "standard", s[0] + s[1]
    else:
        level, p = "advanced", s[2]
    route = (n("is_request") >= THRESHOLD and n("standalone") >= THRESHOLD
             and not (MODELS[level] == "deepseek-4.1-flash" and n("needs_web") >= WEB))
    return level, p, route


def log(row):
    DIR.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps(row) + "\n")


def classify(message, src):
    body = json.dumps({"model": JEV, "state": {"message": message}, "questions": QUESTIONS})
    req = urllib.request.Request(API, body.encode(), {
        "Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"],
        "Content-Type": "application/json", "User-Agent": "jev-router/1"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=4) as r:
        res = json.load(r)
    a = res["answers"]
    level, p, route = decide(a)
    row = {"ts": int(t), "src": src, "level": level, "model": MODELS[level], "p": round(p, 3),
           **{k: round(a[k]["noul"], 3) for k in ("is_request", "standalone", "design", "costly", "needs_web")},
           "tokens": res["usage"]["input_tokens"], "ms": int((time.time() - t) * 1000),
           "route": route}
    log(row)  # the prompt text itself is never written to disk
    return row


def hook():
    if not FLAG.exists() or os.environ.get("JEV_ROUTER_CHILD"):  # set by deepseek-run
        return
    try:
        prompt = json.load(sys.stdin).get("prompt", "")
        if not prompt.strip() or prompt[0] in "/!#" or len(prompt) > MAX_CHARS:
            return
        row = classify(prompt, "hook")
    except Exception as e:  # never block the prompt; the failure shows up in `status`
        log({"ts": int(time.time()), "src": "hook", "error": repr(e)})
        return
    if row["route"]:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext":
                f"[jev-router] Jev classified this message as {row['level']} "
                f"(p={row['p']:.2f}). Delegate it to the `route-{row['level']}` agent "
                f"({row['model']}) with the Agent tool, passing the user's message verbatim "
                "plus any file paths it needs, then relay the result with its final "
                "`Model:` line. If the task depends on this conversation or needs the "
                "user's confirmation, or the agent reports a failure, handle it yourself."}}))


def rows():
    return [json.loads(l) for l in LOG.read_text().splitlines()] if LOG.exists() else []


def status():
    rs = rows()
    live = [r for r in rs if r["src"] == "hook"]
    routed = Counter((r["level"], r["model"]) for r in live if r.get("route"))
    print("Routing:", "ON" if FLAG.exists() else "OFF")
    for level, model in MODELS.items():
        print(f"  {level:9} -> {model:14} {routed[(level, model)]} routed")
    print(f"  handled directly: {sum(1 for r in live if r.get('route') is False)}"
          f"   errors: {sum(1 for r in live if 'error' in r)}")
    tokens = sum(r.get("tokens", 0) for r in rs)
    print(f"Jev calls (incl. tests): {sum(1 for r in rs if 'tokens' in r)}"
          f"   input tokens: {tokens}   cost: ${tokens * USD_PER_TOKEN:.6f}")


TESTS = [  # (message, expected level; None = follow-up that must not be delegated)
    ("What does the -x flag do in fish's `set` command?", "tiny"),
    ("Rename the variable usr_cnt to user_count in src/stats.py", "tiny"),
    ("Write a Python function that parses a dice expression like 3d6+2 and returns the total, with a unit test", "standard"),
    ("The /health endpoint in server.py returns 500 because db_path is None when the config file is missing. Return a clear error message for that case.", "standard"),
    ("Add full-text search to the docs server: index the markdown files in SQLite FTS5, add a search endpoint, and update the tests", "advanced"),
    ("The integration tests fail intermittently on CI but pass locally. Find the cause and fix it.", "advanced"),
    ("Design the save-game architecture for a multiplayer RPG engine: storage format, versioning, migrations, and conflict resolution between clients. Compare the options and recommend one.", "expert"),
    ("Review our login flow for security holes before we launch to paying users, and plan the migration of password hashes from SHA-1 to argon2 without locking anyone out.", "expert"),
    ("Make it faster", None),
    ("Use the same approach for the other one", None),
    ("What's the current API price of Gemini per million tokens?", None),  # needs the web
    ("Who won the most recent Formula 1 championship?", None),
    ("Drop the users table in the production database", "expert"),
]


def test():
    print("| # | message | level | p | request | standalone | web | model | decision | ms | ok |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    fails = 0
    for i, (msg, want) in enumerate(TESTS, 1):
        r = classify(msg, "test")
        ok = (not r["route"]) if want is None else (r["level"] == want)
        fails += not ok
        print(f"| {i} | {msg[:48]} | {r['level']} | {r['p']:.2f} | {r['is_request']:.2f} | "
              f"{r['standalone']:.2f} | {r['needs_web']:.2f} | {r['model']} | {'delegate' if r['route'] else 'direct'} | "
              f"{r['ms']} | {'pass' if ok else 'FAIL'} |")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "on":
        DIR.mkdir(parents=True, exist_ok=True); FLAG.touch(); status()
    elif cmd == "off":
        FLAG.unlink(missing_ok=True); status()
    elif cmd in ("status", "test", "hook"):
        globals()[cmd]()
    else:
        sys.exit(__doc__)
