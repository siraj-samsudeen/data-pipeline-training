"""The quiz: it grades without giving answers away, records every attempt for the mentor,
and keeps a lesson's check locked until it is passed."""
import json
import subprocess
import sys
from pathlib import Path

from checks import quiz

ROOT = Path(__file__).resolve().parents[1]


def right_answers(lesson):
    return {q["id"]: next(o["id"] for o in q["option"] if o.get("correct")) for q in quiz.load(lesson)["question"]}


def wrong_on(lesson, qid):
    a = right_answers(lesson)
    q = quiz.load(lesson)["question"][qid - 1]
    a[qid] = next(o["id"] for o in q["option"] if not o.get("correct"))
    return a, next(o for o in q["option"] if o["id"] == a[qid])


def test_every_question_has_one_right_answer_and_every_wrong_one_names_a_misunderstanding():
    for f in quiz.DIR.glob("*.toml"):
        for q in quiz.load(f.stem)["question"]:
            assert sum(bool(o.get("correct")) for o in q["option"]) == 1, (f.stem, q["text"])
            assert all(o.get("misunderstanding") for o in q["option"] if not o.get("correct")), (f.stem, q["text"])
            assert q.get("revisit") and q.get("explain"), (f.stem, q["text"])


def test_the_trainee_never_sees_the_answers():
    shown = json.dumps(quiz.public("a01"))
    assert "correct" not in shown and "misunderstanding" not in shown and "explain" not in shown


def test_a_wrong_answer_says_where_to_look_not_what_is_right(tmp_path):
    answers, picked = wrong_on("a01", 4)
    r = quiz.grade("a01", answers, tmp_path)
    assert r["ok"] and not r["passed"] and r["score"] == 4
    assert [w["question"] for w in r["wrong"]] == [4] and r["wrong"][0]["revisit"]
    assert "explanations" not in r and "correct" not in json.dumps(r)
    saved = json.loads((tmp_path / "progress.json").read_text())["lessons"]["a01"]["quiz"]
    assert "passed_at" not in saved
    assert saved["attempts"][0]["wrong"] == [{"question": 4, "picked": picked["text"], "misunderstanding": picked["misunderstanding"]}]


def test_all_right_passes_and_explains(tmp_path):
    quiz.grade("a01", wrong_on("a01", 2)[0], tmp_path)
    r = quiz.grade("a01", right_answers("a01"), tmp_path)
    assert r["passed"] and r["attempt"] == 2 and len(r["explanations"]) == 5
    assert quiz.passed("a01", tmp_path)
    s = quiz.summary(json.loads((tmp_path / "progress.json").read_text())["lessons"]["a01"])
    assert s["attempts"] == 2 and s["passed_at"] and len(s["misunderstandings"]) == 1


def test_unanswered_questions_are_not_graded(tmp_path):
    a = right_answers("a01"); del a[3]
    r = quiz.grade("a01", a, tmp_path)
    assert not r["ok"] and "3" in r["error"] and not (tmp_path / "progress.json").exists()


def check(cwd, *args, stdin=None):
    p = subprocess.run([sys.executable, "-m", "checks.cli", *args], cwd=cwd, input=stdin,
                       capture_output=True, text=True, timeout=120, env={"PYTHONPATH": str(ROOT), "PATH": ""})
    return p.returncode, p.stdout + p.stderr


def test_the_check_is_locked_until_the_quiz_is_passed(tmp_path):
    code, out = check(tmp_path, "a01")
    assert code == 1 and "A01 LOCKED" in out and "check quiz a01" in out


def test_the_quiz_in_the_terminal(tmp_path):
    # the options are shuffled, so answer by reading which letter carries the right text
    right = {q["id"]: next(o["text"] for o in q["option"] if o.get("correct")) for q in quiz.load("a01")["question"]}
    p = subprocess.Popen([sys.executable, "-m", "checks.cli", "quiz", "a01"], cwd=tmp_path, text=True,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env={"PYTHONPATH": str(ROOT), "PATH": ""})
    out, qid, options = "", 0, {}
    while line := p.stdout.readline():
        out += line
        s = line.strip()
        if s[:2] in {f"{i}." for i in range(1, 10)}:
            qid, options = int(s[0]), {}
        elif s[1:3] == ") ":
            options[s[3:]] = s[0]
            if len(options) == len(quiz.load("a01")["question"][qid - 1]["option"]):
                p.stdin.write(options[right[qid]] + "\n"); p.stdin.flush()
    p.wait(30)
    assert p.returncode == 0 and "5 of 5 right" in out, out
    assert quiz.passed("a01", tmp_path)
