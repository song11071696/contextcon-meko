"""Independent grader: judges a reply BODY against eval/rubric.json (required key facts per issue).

It never looks at the pipeline's fix label, route or retrieval score, so a reply that carries the right
fix label but the wrong content FAILS (see tests/test_unit.py::TestGrader).
The pipeline (app/) never imports this module or reads eval/.
"""
import json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
RUBRIC = json.load(open(os.path.join(HERE, "rubric.json")))["issues"]
GROUND_TRUTH = json.load(open(os.path.join(HERE, "ground_truth.json")))["ticket_issue"]
ORACLE = json.load(open(os.path.join(HERE, "oracle_engineer.json")))["issues"]


def facts_found(issue, reply):
    """Per required fact: True/False, from the reply text only."""
    body = (reply or "").lower()
    return [{"fact": f["fact"], "ok": any(re.search(p, body) for p in f["any"])} for f in RUBRIC[issue]["facts"]]


def grade(issue, reply):
    """True only if every required fact for this issue is present in the reply body."""
    if issue not in RUBRIC:
        return None
    return all(f["ok"] for f in facts_found(issue, reply))


def issue_of(ticket_id):
    return GROUND_TRUTH.get(ticket_id)
