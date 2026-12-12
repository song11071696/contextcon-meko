"""Keyword rubric grader: judges a reply BODY against eval/rubric.json (required key facts per issue).

What it is: a KEYWORD rubric. Each required fact is a set of alternative regexes; a fact counts as present when one of
them matches the reply text. It never looks at the pipeline's fix label, route or retrieval score, so a reply that
carries the right fix label but the wrong content FAILS (see tests/test_unit.py::TestGrader).

Scope: it is meant for extraction mode, where reply text is copied verbatim from documents or from an engineer note,
so the presence of the key facts is a fair check. It is NOT a semantic grader and makes no claim about model-written
(LLM-mode) replies.

Negation guard (fix round 3, fail-closed): a keyword occurrence does not count when it is negated, i.e. directly preceded by
"not"/"never"/"isn't" (optionally with an article or a causal connector in between: "not a 203 dpi problem"), or
followed within a few words by a dismissal ("label_dpi has no effect", "IOSS is irrelevant", "VAT is not the cause").
If ANY occurrence of a fact's keywords is negated, the fact fails, so a reply that asserts a fix and also its negation
(a self-contradiction) fails. This is still a keyword heuristic: it catches these simple forms only.

Who imports this: the evaluation harness and metrics (eval/), tests, and two after-the-run export tools
(app/export_web.py reads the oracle titles for the replay; app/judge_trace.py reads the graded "truth" field of a
recorded run). The live pipeline (app/nevertwice.py, app/server.py) never imports it or reads eval/.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
RUBRIC = json.load(open(os.path.join(HERE, "rubric.json"), encoding="utf-8"))["issues"]
GROUND_TRUTH = json.load(open(os.path.join(HERE, "ground_truth.json"), encoding="utf-8"))["ticket_issue"]
ORACLE = json.load(open(os.path.join(HERE, "oracle_engineer.json"), encoding="utf-8"))["issues"]

# "not"/"never" directly before the keyword, or with only an article or a causal connector in between
# ("not a 203 dpi problem", "not due to IOSS"). Plain "no X were sent" or "do not deliver to P.O. boxes" are causal
# statements in correct replies and are deliberately NOT treated as negation (checked against every oracle note).
NEG_BEFORE = re.compile(r"\b(?:not|never|isn'?t|aren'?t|wasn'?t|weren'?t)\s+(?:(?:a|an|the|about|due\s+to|because\s+of|caused\s+by|related\s+to)\s+)?$")
NEG_AFTER = re.compile(r"^\W*(?:[\w.=/-]+\W+){0,3}?(?:(?:is|are|was|were)\s+(?:irrelevant|not\s+(?:the\s+)?(?:cause|problem|issue|needed|required|relevant|it))"
                       r"|(?:has|have|had)\s+no\s+effect|makes?\s+no\s+difference|does\s*n[o']t\s+(?:matter|help|apply)|do\s*n[o']t\s+(?:matter|help|apply)"
                       r"|has\s+nothing\s+to\s+do\s+with|have\s+nothing\s+to\s+do\s+with|won'?t\s+help|will\s+not\s+help|is\s+unrelated|are\s+unrelated)")


def _negated(body, m):
    before = body[max(0, m.start() - 40):m.start()]
    after = body[m.end():m.end() + 60]
    return bool(NEG_BEFORE.search(before) or NEG_AFTER.search(after))


def fact_status(f, body):
    """'ok' (asserted, never negated), 'negated' (some occurrence negated) or 'missing'."""
    hits = [m for p in f["any"] for m in re.finditer(p, body)]
    if not hits:
        return "missing"
    return "negated" if any(_negated(body, m) for m in hits) else "ok"


def facts_found(issue, reply):
    """Per required fact: True/False (and why), from the reply text only."""
    body = (reply or "").lower()
    out = []
    for f in RUBRIC[issue]["facts"]:
        st = fact_status(f, body)
        out.append({"fact": f["fact"], "ok": st == "ok", **({"status": st} if st != "ok" else {})})
    return out


def grade(issue, reply):
    """True only if every required fact for this issue is present in the reply body and none is negated."""
    if issue not in RUBRIC:
        return None
    return all(f["ok"] for f in facts_found(issue, reply))


def grade_keyword_only(issue, reply):
    """The fix-round-2 grader (no negation guard), kept to report before/after on frozen replies."""
    if issue not in RUBRIC:
        return None
    body = (reply or "").lower()
    return all(any(re.search(p, body) for p in f["any"]) for f in RUBRIC[issue]["facts"])


def issue_of(ticket_id):
    return GROUND_TRUTH.get(ticket_id)
