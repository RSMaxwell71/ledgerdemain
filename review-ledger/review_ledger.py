#!/usr/bin/env python3
"""review-ledger: what each code review costs, per problem found.

Spec: ~/.claude/review-ledger/SPEC.md. Standard library only; one SQLite file.
Holds file paths and one-line summaries only, never code, secrets or game content.
"""
import argparse
import collections
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = str(Path(__file__).resolve().parent)
# The database stays in one place whatever folder the code is moved to.
DB = os.environ.get("REVIEW_LEDGER_DB", os.path.expanduser("~/.claude/review-ledger/ledger.db"))
PRICES = os.environ.get("REVIEW_LEDGER_PRICES", os.path.join(HERE, "prices.toml"))
PROJECTS = os.environ.get("REVIEW_LEDGER_PROJECTS", os.path.expanduser("~/.claude/projects"))

VERDICTS = ("real-fixed", "real-deferred", "already-fixed", "not-real", "duplicate", "unverified")
REAL = ("real-fixed", "real-deferred")

SCHEMA = """
create table if not exists runs(
  id integer primary key, project text, pr integer, branch text, commits text,
  source text not null, reviewer text not null, level text,
  started text, finished text, session text, agents text, workflow text, inline_skill text,
  external_id text unique, note text, created text default current_timestamp);
create table if not exists usage(
  run_id integer not null references runs(id), model text, effort text,
  input integer, cache_write_5m integer, cache_write_1h integer, cache_read integer,
  output integer, thinking integer, messages integer, usd real);
create table if not exists charges(
  run_id integer not null references runs(id), credits real, usd real, note text);
create table if not exists findings(
  id integer primary key, run_id integer not null references runs(id), file text, line text,
  summary text not null, severity_reported text, severity text,
  verdict text not null default 'unverified', duplicate_of integer references findings(id),
  fix text, external_id text unique);
"""


def connect(path=None):
    os.makedirs(os.path.dirname(path or DB), exist_ok=True)
    db = sqlite3.connect(path or DB)
    db.row_factory = sqlite3.Row
    db.execute("pragma foreign_keys = on")
    db.executescript(SCHEMA)
    return db


def load_prices(path=None):
    with open(path or PRICES, "rb") as f:
        return tomllib.load(f)


def price_for(prices, model):
    models = prices.get("models", {})
    if model in models:
        return models[model]
    # A dated or suffixed id (claude-opus-5-5-20261101) takes its base price.
    hits = [k for k in models if model and model.startswith(k)]
    return models[max(hits, key=len)] if hits else None


def cost(prices, model, u):
    p = price_for(prices, model)
    if p is None:
        return None
    return (u["input"] * p["input"] + u["cache_write_5m"] * p["cache_write_5m"]
            + u["cache_write_1h"] * p["cache_write_1h"] + u["cache_read"] * p["cache_read"]
            + u["output"] * p["output"]) / 1e6


# ---------- transcripts ----------

def session_dir(session):
    hits = [p for p in glob.glob(os.path.join(PROJECTS, "*", session)) if os.path.isdir(p)]
    if not hits:
        sys.exit(f"no transcript folder for session {session} under {PROJECTS}")
    return hits[0]


def agent_index(sdir):
    """agent id -> (jsonl path, meta dict), for every agent of the session, workflows included."""
    idx = {}
    for path in glob.glob(os.path.join(sdir, "subagents", "**", "agent-*.jsonl"), recursive=True):
        aid = os.path.basename(path)[len("agent-"):-len(".jsonl")]
        meta_path = path[:-len(".jsonl")] + ".meta.json"
        meta = {}
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                meta = json.load(f)
        meta["_workflow"] = os.path.basename(os.path.dirname(path)) if "/workflows/" in path else None
        idx[aid] = (path, meta)
    return idx


def agent_tree(idx, roots, workflows):
    """The given agents and workflows' agents, plus every descendant by parentAgentId."""
    want = set(roots) | {a for a, (_, m) in idx.items() if m["_workflow"] in set(workflows)}
    missing = set(roots) - set(idx)
    if missing:
        sys.exit(f"agent(s) not found in the session: {', '.join(sorted(missing))}")
    for wf in workflows:
        if not any(m["_workflow"] == wf for _, m in idx.values()):
            sys.exit(f"workflow {wf} has no agents in the session")
    children = collections.defaultdict(list)
    for a, (_, m) in idx.items():
        if m.get("parentAgentId"):
            children[m["parentAgentId"]].append(a)
    todo = list(want)
    while todo:
        for c in children[todo.pop()]:
            if c not in want:
                want.add(c)
                todo.append(c)
    return sorted(want)


def sum_usage(paths, keep=lambda line: True):
    """Per (model, effort) token sums. Each API message is counted once: transcripts repeat a
    message on one line per content block, and a fork repeats its parent's messages."""
    seen = set()
    sums = collections.defaultdict(lambda: collections.Counter())
    times, skills = [], collections.Counter()
    for path in paths:
        with open(path) as f:
            for raw in f:
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                if d.get("type") != "assistant" or not keep(d):
                    continue
                m = d.get("message") or {}
                u = m.get("usage")
                model = m.get("model")
                if not u or not model or model == "<synthetic>":
                    continue
                key = m.get("id") or d.get("requestId") or d.get("uuid")
                if key in seen:
                    continue
                seen.add(key)
                cc = u.get("cache_creation") or {}
                total_cw = u.get("cache_creation_input_tokens") or 0
                cw1h = cc.get("ephemeral_1h_input_tokens") or 0
                s = sums[(model, d.get("effort") or "-")]
                s["input"] += u.get("input_tokens") or 0
                s["cache_write_1h"] += cw1h
                s["cache_write_5m"] += total_cw - cw1h
                s["cache_read"] += u.get("cache_read_input_tokens") or 0
                s["output"] += u.get("output_tokens") or 0
                s["thinking"] += (u.get("output_tokens_details") or {}).get("thinking_tokens") or 0
                s["messages"] += 1
                if d.get("timestamp"):
                    times.append(d["timestamp"])
                if d.get("attributionSkill"):
                    skills[d["attributionSkill"]] += 1
    return sums, (min(times) if times else None), (max(times) if times else None), skills


def git_project(cwd=None):
    try:
        url = subprocess.run(["git", "-C", cwd or os.getcwd(), "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        url = ""
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?$", url)
    return m.group(1) if m else os.path.basename(cwd or os.getcwd())


def norm_project(p):
    return (p or "").lower()


# ---------- commands ----------

def insert_usage(db, prices, run_id, sums):
    for (model, effort), s in sorted(sums.items()):
        u = {k: s[k] for k in ("input", "cache_write_5m", "cache_write_1h", "cache_read",
                               "output", "thinking", "messages")}
        db.execute("insert into usage(run_id, model, effort, input, cache_write_5m, cache_write_1h,"
                   " cache_read, output, thinking, messages, usd) values (?,?,?,?,?,?,?,?,?,?,?)",
                   (run_id, model, effort, *u.values(), cost(prices, model, u)))


def cmd_run_add(db, a):
    if not (a.agent or a.workflow or a.inline_skill):
        sys.exit("give --agent, --workflow and/or --inline-skill")
    sdir = session_dir(a.session)
    idx = agent_index(sdir)
    agents = agent_tree(idx, a.agent or [], a.workflow or [])
    paths = [idx[x][0] for x in agents]
    sums, started, finished, skills = sum_usage(paths)
    if a.inline_skill:
        main = sdir + ".jsonl"
        if not os.path.exists(main):
            sys.exit(f"no main transcript {main}")

        def keep(d):
            t = d.get("timestamp") or ""
            return (d.get("attributionSkill") == a.inline_skill
                    and (not a.since_time or t >= a.since_time) and (not a.until_time or t <= a.until_time))
        isums, ist, ifin, _ = sum_usage([main], keep)
        for k, v in isums.items():
            sums[k].update(v)
        started = min(x for x in (started, ist) if x) if (started or ist) else None
        finished = max(x for x in (finished, ifin) if x) if (finished or ifin) else None
    if not sums:
        sys.exit("no assistant messages found: nothing to record")
    reviewer = a.reviewer
    if not reviewer:
        meta = idx[a.agent[0]][1] if a.agent else {}
        reviewer = (meta.get("agentType") if meta.get("agentType") not in (None, "general-purpose", "fork")
                    else meta.get("name")) or a.inline_skill or (skills.most_common(1)[0][0] if skills else None)
        if not reviewer:
            sys.exit("cannot tell the reviewer: pass --reviewer")
    ext = "claude:%s:%s:%s:%s:%s" % (a.session, ",".join(sorted(a.agent or [])), ",".join(sorted(a.workflow or [])),
                                     a.inline_skill or "", a.since_time or "")
    if db.execute("select id from runs where external_id=?", (ext,)).fetchone():
        sys.exit("this run is already recorded")
    cur = db.execute(
        "insert into runs(project, pr, branch, commits, source, reviewer, level, started, finished,"
        " session, agents, workflow, inline_skill, external_id, note) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (a.project or git_project(), a.pr, a.branch, a.commits, "internal", reviewer, a.level, started,
         finished, a.session, ",".join(agents), ",".join(a.workflow or []) or None, a.inline_skill, ext, a.note))
    run_id = cur.lastrowid
    insert_usage(db, load_prices(), run_id, sums)
    db.commit()
    tokens = sum(s["input"] + s["cache_write_5m"] + s["cache_write_1h"] + s["cache_read"] + s["output"]
                 for s in sums.values())
    print(f"run {run_id}: {reviewer} {a.level or ''} {len(agents)} agent(s), {human(tokens)} tokens")
    return run_id


def cmd_run_extra(db, a):
    if not db.execute("select 1 from runs where id=?", (a.run,)).fetchone():
        sys.exit(f"no run {a.run}")
    db.execute("insert into charges(run_id, credits, usd, note) values (?,?,?,?)",
               (a.run, a.credits, a.usd, a.note))
    db.commit()
    print(f"run {a.run}: extra charge recorded")


def cmd_run_list(db, a):
    for r in db.execute("select * from runs order by started"):
        print(f"{r['id']:>4} {r['source']:<8} {r['reviewer']:<38} {r['level'] or '-':<8} pr={r['pr'] or '-'} "
              f"{r['branch'] or ''} {r['commits'] or ''} {(r['started'] or '')[:16]} {r['note'] or ''}")


def check_finding_args(db, a):
    if getattr(a, "verdict", None) and a.verdict not in VERDICTS:
        sys.exit(f"verdict must be one of {', '.join(VERDICTS)}")
    if getattr(a, "duplicate_of", None) and not db.execute(
            "select 1 from findings where id=?", (a.duplicate_of,)).fetchone():
        sys.exit(f"no finding {a.duplicate_of}")


def cmd_finding_add(db, a):
    check_finding_args(db, a)
    if not db.execute("select 1 from runs where id=?", (a.run,)).fetchone():
        sys.exit(f"no run {a.run}")
    cur = db.execute(
        "insert into findings(run_id, file, line, summary, severity_reported, severity, verdict,"
        " duplicate_of, fix, external_id) values (?,?,?,?,?,?,?,?,?,?)",
        (a.run, a.file, a.line, a.summary, a.reported, a.severity, a.verdict or "unverified",
         a.duplicate_of, a.fix, a.external_id))
    db.commit()
    print(f"finding {cur.lastrowid}")
    return cur.lastrowid


def cmd_finding_set(db, a):
    check_finding_args(db, a)
    sets = {k: v for k, v in (("verdict", a.verdict), ("severity", a.severity), ("duplicate_of", a.duplicate_of),
                              ("fix", a.fix), ("summary", a.summary)) if v is not None}
    if not sets:
        sys.exit("nothing to set")
    n = db.execute(f"update findings set {', '.join(k + '=?' for k in sets)} where id=?",
                   (*sets.values(), a.id)).rowcount
    db.commit()
    if not n:
        sys.exit(f"no finding {a.id}")
    print(f"finding {a.id} updated")


def cmd_finding_list(db, a):
    q, args = "select f.*, r.reviewer from findings f join runs r on r.id=f.run_id", ()
    if a.run:
        q, args = q + " where f.run_id=?", (a.run,)
    for f in db.execute(q + " order by f.id", args):
        print(f"{f['id']:>4} run={f['run_id']:<4} {f['verdict']:<13} {f['severity_reported'] or '-':<10} "
              f"{f['severity'] or '-':<3} {f['file'] or ''}:{f['line'] or ''} {f['summary']}"
              + (f" dup={f['duplicate_of']}" if f['duplicate_of'] else "") + (f" fix={f['fix']}" if f['fix'] else ""))


# ---------- Greptile ----------

def unwrap(obj):
    """Accept the MCP tool's raw JSON, its [{type:text,text:...}] wrapper, or a list of either."""
    if isinstance(obj, list):
        out = []
        for x in obj:
            if isinstance(x, dict) and x.get("type") == "text" and "text" in x:
                out += unwrap(json.loads(x["text"]))
            else:
                out += unwrap(x)
        return out
    return [obj]


def tier_of(body):
    m = re.search(r"Review tier:\s*([A-Za-z]+)", body or "")
    return m.group(1).lower() if m else None


def badge_of(body):
    m = re.search(r'alt="(P\d)"', body or "")
    return m.group(1) if m else None


def title_of(body):
    m = re.search(r"\*\*(.+?)\*\*", body or "")
    if m:
        return m.group(1).strip()
    text = re.sub(r"<[^>]+>", "", body or "").strip()
    return text.splitlines()[0][:120] if text else "(no title)"


def cmd_greptile_import(db, a):
    docs = []
    for path in a.files or ["-"]:
        if path == "-":
            raw = sys.stdin.read()
        else:
            with open(path) as f:
                raw = f.read()
        docs += unwrap(json.loads(raw))
    prices = load_prices()
    g = prices.get("greptile", {})
    per_credit = g.get("usd_per_credit", 1.0)
    reviews = [d["codeReview"] for d in docs if isinstance(d, dict) and "codeReview" in d]
    comments = [c for d in docs if isinstance(d, dict) and "comments" in d for c in d["comments"]]
    for r in reviews:
        if r.get("status") != "COMPLETED":
            print(f"skip review {r.get('id')}: status {r.get('status')}", file=sys.stderr)
            continue
        ext = f"greptile:{r['id']}"
        if db.execute("select 1 from runs where external_id=?", (ext,)).fetchone():
            print(f"review {r['id']} already recorded")
            continue
        tier = tier_of(r.get("body")) or a.tier
        if not tier or tier not in g:
            sys.exit(f"review {r['id']}: tier unknown (no 'Review tier' badge); pass --tier basic|plus|apex")
        mr = r.get("mergeRequest") or {}
        project = a.project or (mr.get("repository") or {}).get("name")
        cur = db.execute(
            "insert into runs(project, pr, branch, commits, source, reviewer, level, started, finished,"
            " external_id, note) values (?,?,?,?,?,?,?,?,?,?,?)",
            (project, a.pr or mr.get("prNumber"), None, (r.get("commitSha") or "")[:12] or None,
             "greptile", "greptile", tier, r.get("createdAt"), r.get("completedAt"), ext,
             f"strictness {(r.get('metadata') or {}).get('strictness')}"))
        db.execute("insert into charges(run_id, credits, usd, note) values (?,?,?,?)",
                   (cur.lastrowid, g[tier], g[tier] * per_credit, f"{tier} tier"))
        print(f"run {cur.lastrowid}: greptile {tier} review {r['id']} at {(r.get('commitSha') or '')[:8]}")
    # A review's comments are posted just before it is marked complete.
    runs = db.execute("select id, pr, started, finished from runs where source='greptile'").fetchall()
    added = 0
    for c in comments:
        if c.get("isGreptileComment") is False:
            continue
        sev = badge_of(c.get("body"))
        if not sev:
            continue
        ext = f"greptile-comment:{c['id']}"
        if db.execute("select 1 from findings where external_id=?", (ext,)).fetchone():
            continue
        t = c.get("createdAt") or ""
        pr = a.pr or c.get("prNumber")
        hits = [r for r in runs if r["started"] and r["started"] <= t <= _plus_minutes(r["finished"] or r["started"], 5)
                and (pr is None or r["pr"] in (None, pr))]
        if not hits:
            print(f"comment {c['id']} at {t}: no matching Greptile run; import its review first", file=sys.stderr)
            continue
        run = max(hits, key=lambda r: r["started"])
        line = c.get("lineStart")
        if line is not None and c.get("lineEnd") not in (None, line):
            line = f"{line}-{c['lineEnd']}"
        db.execute("insert into findings(run_id, file, line, summary, severity_reported, verdict, external_id)"
                   " values (?,?,?,?,?,?,?)",
                   (run["id"], c.get("filePath"), None if line is None else str(line), title_of(c.get("body")),
                    sev, "unverified", ext))
        added += 1
    db.commit()
    print(f"{added} finding(s) added")


def _plus_minutes(ts, minutes):
    from datetime import datetime, timedelta
    d = datetime.fromisoformat(ts.replace("Z", "+00:00")) + timedelta(minutes=minutes)
    return d.isoformat(timespec="milliseconds").replace("+00:00", "Z")


# ---------- report ----------

def human(n):
    if n is None:
        return "-"
    if n >= 1e6:
        return f"{n / 1e6:.2f}M"
    if n >= 1e3:
        return f"{n / 1e3:.0f}k"
    return f"{n:.0f}"


def money(x):
    return "-" if x is None else f"${x:,.2f}"


def report_rows(db, project=None, since=None):
    q, args = "select * from runs where 1=1", []
    if project:
        q += " and lower(project)=?"
        args.append(norm_project(project))
    if since:
        q += " and started >= ?"
        args.append(since)
    runs = {r["id"]: r for r in db.execute(q, args)}
    allf = {f["id"]: f for f in db.execute("select * from findings")}
    reviewer_of = {r["id"]: r["reviewer"] for r in db.execute("select id, reviewer from runs")}

    def real(f, depth=0):
        if f["verdict"] in REAL:
            return True
        if f["verdict"] == "duplicate" and f["duplicate_of"] in allf and depth < 20:
            return real(allf[f["duplicate_of"]], depth + 1)
        return False

    groups = collections.OrderedDict()
    for rid, r in sorted(runs.items(), key=lambda x: (x[1]["reviewer"], x[1]["level"] or "", x[0])):
        use = db.execute("select * from usage where run_id=?", (rid,)).fetchall()
        ch = db.execute("select coalesce(sum(credits),0) c, coalesce(sum(usd),0) u from charges where run_id=?",
                        (rid,)).fetchone()
        if r["source"] == "greptile" and not use:
            model, effort = "greptile", "-"
        else:
            model = "+".join(sorted({u["model"] for u in use})) or "-"
            effort = "+".join(sorted({u["effort"] for u in use})) or "-"
        g = groups.setdefault((r["reviewer"], r["level"] or "-", model, effort), collections.Counter())
        g["runs"] += 1
        g["tokens"] += sum(u["input"] + u["cache_write_5m"] + u["cache_write_1h"] + u["cache_read"] + u["output"]
                           for u in use)
        usd = [u["usd"] for u in use]
        if any(x is None for x in usd):
            g["unpriced"] += 1
        g["usd"] += sum(x for x in usd if x is not None) + ch["u"]
        g["credits"] += ch["c"]
        for f in (x for x in allf.values() if x["run_id"] == rid):
            g["findings"] += 1
            g["unverified"] += f["verdict"] == "unverified"
            if real(f):
                g["real"] += 1
                d = allf.get(f["duplicate_of"])
                if d is None or reviewer_of.get(d["run_id"]) == r["reviewer"]:
                    g["unique"] += 1
    return groups


def cmd_report(db, a):
    groups = report_rows(db, a.project, a.since)
    head = ["reviewer", "level", "model", "effort", "runs", "finds", "real", "unver", "prec", "uniq",
            "tokens", "usd", "credits", "tok/find", "usd/find", "tok/real", "usd/real"]
    rows = []
    tot = collections.Counter()
    for (rev, lvl, model, eff), g in groups.items():
        tot.update(g)
        rows.append([rev, lvl, model.replace("claude-", ""), eff] + stat_cells(g))
    rows.append(["TOTAL", "", "", ""] + stat_cells(tot))
    widths = [max(len(str(x)) for x in col) for col in zip(head, *rows)]
    for row in [head] + rows:
        print("  ".join(str(x).ljust(w) if i < 4 else str(x).rjust(w) for i, (x, w) in enumerate(zip(row, widths))))
    if tot["unpriced"]:
        print(f"note: {tot['unpriced']} run(s) used a model missing from prices.toml; their usd is understated")


def stat_cells(g):
    f, r = g["findings"], g["real"]
    per = lambda x, n: x / n if n else None
    return [g["runs"], f, r, g["unverified"], f"{r / f:.0%}" if f else "-", g["unique"], human(g["tokens"]),
            money(g["usd"]), f"{g['credits']:g}" if g["credits"] else "-",
            human(per(g["tokens"], f)) if g["tokens"] else "-", money(per(g["usd"], f)),
            human(per(g["tokens"], r)) if g["tokens"] else "-", money(per(g["usd"], r))]


# ---------- CLI ----------

def parser():
    p = argparse.ArgumentParser(prog="review-ledger", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run").add_subparsers(dest="sub", required=True)
    ra = run.add_parser("add", help="record an internal review; sums its tokens from the transcripts")
    ra.add_argument("--session", required=True)
    ra.add_argument("--agent", action="append", help="agent id (repeatable); its child agents are included")
    ra.add_argument("--workflow", action="append", help="workflow run id, e.g. wf_37a01975-050 (repeatable)")
    ra.add_argument("--inline-skill", help="sum main-transcript messages with this attributionSkill")
    ra.add_argument("--from", dest="since_time", help="with --inline-skill: only messages at or after this ISO time")
    ra.add_argument("--to", dest="until_time", help="with --inline-skill: only messages at or before this ISO time")
    ra.add_argument("--reviewer")
    ra.add_argument("--level")
    ra.add_argument("--pr", type=int)
    ra.add_argument("--branch")
    ra.add_argument("--commits")
    ra.add_argument("--project")
    ra.add_argument("--note")
    ra.set_defaults(fn=cmd_run_add)
    rx = run.add_parser("extra-charge", help="add a charge by hand (e.g. a Greptile security feature)")
    rx.add_argument("--run", type=int, required=True)
    rx.add_argument("--credits", type=float, default=0)
    rx.add_argument("--usd", type=float, default=0)
    rx.add_argument("--note")
    rx.set_defaults(fn=cmd_run_extra)
    run.add_parser("list").set_defaults(fn=cmd_run_list)

    fnd = sub.add_parser("finding").add_subparsers(dest="sub", required=True)
    fa = fnd.add_parser("add")
    fa.add_argument("--run", type=int, required=True)
    fa.add_argument("--summary", required=True, help="one plain line; no code, secrets or game content")
    fa.add_argument("--file")
    fa.add_argument("--line")
    fa.add_argument("--reported", help="what the reviewer said: must-fix/should-fix/nit or P0..P3")
    fa.add_argument("--severity", choices=("P0", "P1", "P2", "P3"))
    fa.add_argument("--verdict", choices=VERDICTS)
    fa.add_argument("--duplicate-of", type=int)
    fa.add_argument("--fix", help="commit or backlog task")
    fa.add_argument("--external-id")
    fa.set_defaults(fn=cmd_finding_add)
    fs = fnd.add_parser("set")
    fs.add_argument("id", type=int)
    fs.add_argument("--verdict", choices=VERDICTS)
    fs.add_argument("--severity", choices=("P0", "P1", "P2", "P3"))
    fs.add_argument("--duplicate-of", type=int)
    fs.add_argument("--fix")
    fs.add_argument("--summary")
    fs.set_defaults(fn=cmd_finding_set)
    fl = fnd.add_parser("list")
    fl.add_argument("--run", type=int)
    fl.set_defaults(fn=cmd_finding_list)

    gi = sub.add_parser("greptile").add_subparsers(dest="sub", required=True).add_parser(
        "import", help="import get_code_review / list_merge_request_comments JSON (files or stdin)")
    gi.add_argument("files", nargs="*")
    gi.add_argument("--tier", choices=("basic", "plus", "apex"), help="when the body has no tier badge")
    gi.add_argument("--project")
    gi.add_argument("--pr", type=int)
    gi.set_defaults(fn=cmd_greptile_import)

    rp = sub.add_parser("report")
    rp.add_argument("--project")
    rp.add_argument("--since", help="ISO date; runs started on or after it")
    rp.set_defaults(fn=cmd_report)
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    db = connect()
    try:
        return a.fn(db, a)
    finally:
        db.close()


if __name__ == "__main__":
    main()
