"""A lesson's quiz: five questions on the problem, answered before building, without Claude Code.

The quiz lives in lessons/quizzes/<lesson>.toml. Each wrong option names the misunderstanding it
reveals. A trainee sees which questions were wrong and where to look again, never the right option,
until they get every question right. Every attempt is kept in progress.json for the mentor.
"""
import random
import tomllib
from pathlib import Path

from checks import progress

DIR = Path(__file__).resolve().parents[1] / "lessons" / "quizzes"


def exists(lesson: str) -> bool:
    return (DIR / f"{lesson}.toml").exists()


def load(lesson: str) -> dict:
    data = tomllib.loads((DIR / f"{lesson}.toml").read_text())
    for i, q in enumerate(data["question"]):
        q["id"] = i + 1
        for j, o in enumerate(q["option"]):
            o["id"] = j + 1
    return data


def public(lesson: str, shuffle_seed=None) -> list:
    """The questions as the trainee sees them: no right answers, options in a fresh order each time."""
    rng = random.Random(shuffle_seed)
    out = []
    for q in load(lesson)["question"]:
        opts = [{"id": o["id"], "text": o["text"]} for o in q["option"]]
        rng.shuffle(opts)
        out.append({"id": q["id"], "text": q["text"], "options": opts})
    return out


def passed(lesson: str, project=".") -> bool:
    return bool(progress.load(project)["lessons"].get(lesson, {}).get("quiz", {}).get("passed_at"))


def grade(lesson: str, answers: dict, project=".") -> dict:
    """answers: {question id: option id}. Records the attempt and returns what the trainee may see."""
    qs = load(lesson)["question"]
    wrong, missed, mentor = [], [], []
    for q in qs:
        pick = answers.get(q["id"], answers.get(str(q["id"])))
        opt = next((o for o in q["option"] if str(o["id"]) == str(pick)), None)
        if opt is None:
            missed.append(q["id"])
        elif not opt.get("correct"):
            wrong.append({"question": q["id"], "revisit": q.get("revisit", "")})
            mentor.append({"question": q["id"], "picked": opt["text"], "misunderstanding": opt.get("misunderstanding", "")})
    if missed:
        return {"ok": False, "error": f"Answer every question first (missing: {', '.join(map(str, missed))})."}
    score = len(qs) - len(wrong)
    data = progress.load(project)
    quiz = data["lessons"].setdefault(lesson, {}).setdefault("quiz", {})
    quiz.setdefault("attempts", []).append({"at": progress.now(), "score": score, "wrong": mentor})
    all_right = score == len(qs)
    if all_right and not quiz.get("passed_at"):
        quiz["passed_at"] = progress.now()
    progress.save(data, project)
    out = {"ok": True, "score": score, "out_of": len(qs), "passed": all_right,
           "attempt": len(quiz["attempts"]), "wrong": wrong}
    if all_right:
        out["explanations"] = [{"question": q["id"], "text": q["text"], "explain": q.get("explain", "")} for q in qs]
    return out


def run_in_terminal(lesson: str, project=".") -> int:
    """`check quiz a01`: the same quiz, in the terminal."""
    if not exists(lesson):
        print(f"{lesson.upper()} has no quiz.")
        return 2
    print(f"{lesson.upper()} quiz: {len(load(lesson)['question'])} questions on the problem. Close Claude Code first.\n")
    answers = {}
    for q in public(lesson):
        print(f"{q['id']}. {q['text']}")
        letters = "abcdefgh"[:len(q["options"])]
        for letter, o in zip(letters, q["options"]):
            print(f"   {letter}) {o['text']}")
        while True:
            a = input("   your answer: ").strip().lower()
            if a in letters and a:
                answers[q["id"]] = q["options"][letters.index(a)]["id"]
                break
            print(f"   one of: {', '.join(letters)}")
        print()
    r = grade(lesson, answers, project)
    print(f"{r['score']} of {r['out_of']} right (attempt {r['attempt']}).")
    if r["passed"]:
        print("Quiz passed. The build is open: go on to step 2 of the lesson.\n")
        for e in r["explanations"]:
            print(f"{e['question']}. {e['explain']}")
        print("\nCommit progress.json.")
        return 0
    for w in r["wrong"]:
        print(f"  ✘ question {w['question']}: look again at: {w['revisit']}")
    print("\nGo back to the problem (with Claude Code if you like), then take the quiz again.")
    return 1


def explanations(lesson: str) -> list:
    return [{"question": q["id"], "text": q["text"], "explain": q.get("explain", "")} for q in load(lesson)["question"]]


def summary(entry: dict) -> dict:
    """What a mentor sees of a lesson's quiz: attempts, when passed, and every misunderstanding hit on the way."""
    q = entry.get("quiz", {})
    return {"attempts": len(q.get("attempts", [])), "passed_at": q.get("passed_at"),
            "misunderstandings": [w["misunderstanding"] for a in q.get("attempts", []) for w in a.get("wrong", [])]}
