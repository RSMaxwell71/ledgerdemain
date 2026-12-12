"""Tests for review_ledger. Run: python3 -m unittest test_review_ledger (from this folder)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import review_ledger as rl  # noqa: E402

SESSION = "sess-1"


def msg(mid, model="claude-opus-5-5", effort="high", inp=0, cw5=0, cw1h=0, cr=0, out=0, ts="2026-12-12T10:00:00Z",
        skill=None, thinking=0):
    return {"type": "assistant", "requestId": "req-" + mid, "timestamp": ts, "effort": effort,
            "attributionSkill": skill,
            "message": {"id": mid, "model": model, "usage": {
                "input_tokens": inp, "cache_creation_input_tokens": cw5 + cw1h, "cache_read_input_tokens": cr,
                "output_tokens": out, "output_tokens_details": {"thinking_tokens": thinking},
                "cache_creation": {"ephemeral_5m_input_tokens": cw5, "ephemeral_1h_input_tokens": cw1h}}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.sdir = os.path.join(t, "projects", "-proj", SESSION)
        os.makedirs(os.path.join(self.sdir, "subagents", "workflows", "wf_1"))
        rl.PROJECTS = os.path.join(t, "projects")
        rl.DB = os.path.join(t, "ledger.db")
        self.db = rl.connect()

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def agent(self, aid, lines, parent=None, wf=None, agent_type="duskmoor-reviewer"):
        d = os.path.join(self.sdir, "subagents", *(("workflows", wf) if wf else ()))
        with open(os.path.join(d, f"agent-{aid}.jsonl"), "w") as f:
            f.write("".join(json.dumps(x) + "\n" for x in lines))
        meta = {"agentType": agent_type}
        if parent:
            meta["parentAgentId"] = parent
        with open(os.path.join(d, f"agent-{aid}.meta.json"), "w") as f:
            json.dump(meta, f)

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            a = rl.parser().parse_args(list(argv))
            res = a.fn(self.db, a)
        return res, out.getvalue()


class TestTokens(Base):
    def test_agent_tree_sums_children_and_dedupes(self):
        m1 = msg("m1", inp=10, cw5=100, cr=1000, out=50)
        # m1 repeated on a second streaming line; the fork child repeats its parent's message m1.
        self.agent("root", [m1, m1, msg("m2", out=5)], agent_type="general-purpose")
        self.agent("kid", [m1, msg("m3", cw1h=7, out=1, thinking=1)], parent="root")
        self.agent("grandkid", [msg("m4", model="claude-haiku-5-5", effort="low", out=2)], parent="kid")
        self.agent("other", [msg("m5", out=999)])
        rid, _ = self.run_cli("run", "add", "--session", SESSION, "--agent", "root", "--reviewer", "code-review",
                              "--level", "max", "--project", "o/p")
        rows = {(r["model"], r["effort"]): r for r in self.db.execute("select * from usage where run_id=?", (rid,))}
        opus = rows[("claude-opus-5-5", "high")]
        self.assertEqual((opus["input"], opus["cache_write_5m"], opus["cache_write_1h"], opus["cache_read"],
                          opus["output"], opus["thinking"], opus["messages"]), (10, 100, 7, 1000, 56, 1, 3))
        self.assertEqual(rows[("claude-haiku-5-5", "low")]["output"], 2)
        agents = self.db.execute("select agents from runs where id=?", (rid,)).fetchone()[0]
        self.assertEqual(agents, "grandkid,kid,root")

    def test_workflow_and_duplicate_run_refused(self):
        self.agent("w1", [msg("a", out=1)], wf="wf_1")
        self.agent("w2", [msg("b", out=2)], wf="wf_1")
        rid, _ = self.run_cli("run", "add", "--session", SESSION, "--workflow", "wf_1", "--reviewer", "r",
                              "--project", "o/p")
        self.assertEqual(self.db.execute("select sum(output) from usage where run_id=?", (rid,)).fetchone()[0], 3)
        with self.assertRaises(SystemExit):
            self.run_cli("run", "add", "--session", SESSION, "--workflow", "wf_1", "--reviewer", "r")

    def test_inline_skill_sums_main_transcript(self):
        with open(self.sdir + ".jsonl", "w") as f:
            for x in (msg("i1", out=4, skill="code-review", ts="2026-12-12T09:00:00Z"),
                      msg("i2", out=6, skill="code-review", ts="2026-12-12T11:00:00Z"),
                      msg("i3", out=100, skill=None)):
                f.write(json.dumps(x) + "\n")
        rid, _ = self.run_cli("run", "add", "--session", SESSION, "--inline-skill", "code-review",
                              "--from", "2026-12-12T10:00:00Z", "--project", "o/p")
        r = self.db.execute("select reviewer from runs where id=?", (rid,)).fetchone()[0]
        self.assertEqual(r, "code-review")
        self.assertEqual(self.db.execute("select sum(output) from usage where run_id=?", (rid,)).fetchone()[0], 6)


class TestPrices(Base):
    def test_price_math(self):
        prices = rl.load_prices(os.path.join(HERE, "prices.toml"))
        u = dict(input=1_000_000, cache_write_5m=1_000_000, cache_write_1h=1_000_000, cache_read=1_000_000,
                 output=1_000_000)
        self.assertAlmostEqual(rl.cost(prices, "claude-opus-5-5", u), 4 + 5 + 8 + 0.2 + 20)
        self.assertAlmostEqual(rl.cost(prices, "claude-opus-5-5-20261201", dict(u, input=0)), 33.2)
        self.assertIsNone(rl.cost(prices, "mystery-model", u))


GREPTILE_REVIEW = {"codeReview": {
    "id": "900", "status": "COMPLETED", "commitSha": "abcdef1234567890",
    "createdAt": "2026-12-12T18:43:56.981Z", "completedAt": "2026-12-12T18:49:51.983Z",
    "body": '<img alt="Review tier: plus" src="x">', "metadata": {"strictness": 1},
    "mergeRequest": {"prNumber": 84, "repository": {"name": "o/p"}}}}
GREPTILE_COMMENTS = {"comments": [
    {"id": "c1", "isGreptileComment": True, "filePath": "a.py", "lineStart": 5, "lineEnd": 7,
     "createdAt": "2026-12-12T18:49:47.254Z",
     "body": '<a href=""><img alt="P1" src="p1.svg"></a> **Keys are reused**\n\nlong text `code` here'},
    {"id": "c2", "isGreptileComment": True, "filePath": "b.py", "lineStart": 9, "lineEnd": 9,
     "createdAt": "2026-12-12T18:49:47.254Z", "body": '<img alt="P2" src="p2.svg"> **Empty notes missed**'},
    {"id": "c3", "isGreptileComment": True, "filePath": "c.py", "lineStart": 1,
     "createdAt": "2026-12-01T00:00:00Z", "body": '<img alt="P1"> **Too early**'}]}


class TestGreptile(Base):
    def test_import(self):
        p = os.path.join(self.tmp.name, "g.json")
        # MCP wrapper form for the review, raw form for the comments.
        with open(p, "w") as f:
            json.dump([{"type": "text", "text": json.dumps(GREPTILE_REVIEW)}, GREPTILE_COMMENTS], f)
        with contextlib.redirect_stderr(io.StringIO()):
            self.run_cli("greptile", "import", p)
            self.run_cli("greptile", "import", p)  # idempotent
        runs = self.db.execute("select * from runs").fetchall()
        self.assertEqual(len(runs), 1)
        self.assertEqual((runs[0]["level"], runs[0]["pr"], runs[0]["project"], runs[0]["commits"]),
                         ("plus", 84, "o/p", "abcdef123456"))
        self.assertEqual(self.db.execute("select credits, usd from charges").fetchone()[:], (3, 3))
        f = self.db.execute("select file, line, summary, severity_reported from findings order by id").fetchall()
        self.assertEqual([tuple(x) for x in f], [("a.py", "5-7", "Keys are reused", "P1"),
                                                ("b.py", "9", "Empty notes missed", "P2")])

    def test_missing_tier_needs_flag(self):
        review = json.loads(json.dumps(GREPTILE_REVIEW))
        review["codeReview"]["body"] = "no badge"
        p = os.path.join(self.tmp.name, "g.json")
        with open(p, "w") as f:
            json.dump(review, f)
        with self.assertRaises(SystemExit):
            self.run_cli("greptile", "import", p)
        self.run_cli("greptile", "import", p, "--tier", "apex")
        self.assertEqual(self.db.execute("select credits from charges").fetchone()[0], 10)


class TestReport(Base):
    def test_cost_per_finding(self):
        # 1.5M tokens, 5 findings, 3 real -> 300k a finding, 500k a real finding.
        self.agent("r", [msg("x", cr=1_500_000)])
        rid, _ = self.run_cli("run", "add", "--session", SESSION, "--agent", "r", "--project", "o/p")
        for v in ("real-fixed", "real-fixed", "real-deferred", "not-real", "unverified"):
            self.run_cli("finding", "add", "--run", str(rid), "--summary", "s", "--verdict", v)
        g = rl.report_rows(self.db)
        (key, row), = g.items()
        self.assertEqual(key, ("duskmoor-reviewer", "-", "claude-opus-5-5", "high"))
        cells = rl.stat_cells(row)
        self.assertEqual(cells[:6], [1, 5, 3, 1, "60%", 3])
        self.assertEqual(cells[6], "1.50M")
        self.assertEqual(cells[9], "300k")
        self.assertEqual(cells[11], "500k")
        self.assertEqual(cells[7], "$0.30")  # 1.5M cache reads at $0.20/M

    def test_unique_real_and_duplicates(self):
        self.agent("a", [msg("x", out=1)])
        self.agent("b", [msg("y", out=1)], agent_type="pr-review-toolkit:code-reviewer")
        r1, _ = self.run_cli("run", "add", "--session", SESSION, "--agent", "a", "--project", "o/p")
        r2, _ = self.run_cli("run", "add", "--session", SESSION, "--agent", "b", "--project", "o/p")
        f1, _ = self.run_cli("finding", "add", "--run", str(r1), "--summary", "bug", "--verdict", "real-fixed")
        self.run_cli("finding", "add", "--run", str(r2), "--summary", "same bug", "--verdict", "duplicate",
                     "--duplicate-of", str(f1))
        f3, _ = self.run_cli("finding", "add", "--run", str(r2), "--summary", "new bug")
        self.run_cli("finding", "set", str(f3), "--verdict", "real-deferred", "--fix", "TASK-1")
        g = rl.report_rows(self.db, project="O/P")
        b = g[("pr-review-toolkit:code-reviewer", "-", "claude-opus-5-5", "high")]
        self.assertEqual((b["findings"], b["real"], b["unique"]), (2, 2, 1))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rl.cmd_report(self.db, rl.parser().parse_args(["report", "--since", "2026-12-01"]))
        self.assertIn("TOTAL", out.getvalue())


if __name__ == "__main__":
    unittest.main()
