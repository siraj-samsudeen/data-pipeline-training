"""`check`: does your pipeline do what the lesson asks?

  check a01          check one lesson
  check a            every lesson in phase A, in order, stopping at the first that fails
  check --list       the lessons that have automatic checks
  check quiz a01     the lesson's quiz on the problem; its check opens once you get every question right
  check progress     what you have passed and what a mentor has signed off
  check signoff a01 --by NAME
                     a mentor records that you explained the lesson back without AI

A pass is recorded in progress.json in your project. Commit it.

Run it from your project folder (the one with training.toml).
"""
import importlib
import sys
import traceback


PHASES = ["a", "b", "c", "x"]  # c.py holds phases C, D and E; x is the capstone


def all_lessons():
    out = {}
    for ph in PHASES:
        try:
            out.update(importlib.import_module(f"checks.lessons.{ph}").LESSONS)
        except ModuleNotFoundError:
            pass
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    from checks import harness
    lessons = all_lessons()
    if argv[0] == "--list":
        print(" ".join(sorted(lessons))); return 0
    from checks import progress
    if argv[0] == "progress":
        data = progress.load()
        for k, e in sorted(data["lessons"].items()):
            print(f"{k:5} passed {e.get('passed_at', '-'):20} signed off {e.get('signed_off_by', '-')} {e.get('signed_off_at', '')}")
        return 0
    if argv[0] == "quiz":
        from checks import quiz
        if len(argv) < 2:
            print("check quiz <lesson>"); return 2
        return quiz.run_in_terminal(argv[1].lower())
    if argv[0] == "signoff":
        if len(argv) < 4 or argv[2] != "--by":
            print("check signoff <lesson> --by <mentor name>"); return 2
        progress.update(argv[1].lower(), signed_off_by=" ".join(argv[3:]), signed_off_at=progress.now())
        print(f"{argv[1].upper()} signed off by {' '.join(argv[3:])}. Commit progress.json.")
        return 0
    key = argv[0].lower()
    todo = sorted(k for k in lessons if k == key or (len(key) == 1 and k.startswith(key)))
    if not todo:
        print(f"No automatic check for {key!r}. Lessons with checks: {' '.join(sorted(lessons))}")
        return 2
    from checks import quiz
    failed = 0
    for k in todo:
        if quiz.exists(k) and not quiz.passed(k):
            print(f"\n{k.upper()} LOCKED")
            print(f"  Take the {k.upper()} quiz first: the Quiz tab in the academy, or `check quiz {k}`.")
            print("  Understand the problem before you build.")
            failed = 1
            break
        w = harness.World()
        print(f"\n{k.upper()} ", end="", flush=True)
        try:
            notes = lessons[k](w)
            print("PASS")
            progress.update(k, passed_at=progress.now(), passed_notes=notes)
            for n in notes:
                print(f"  ✔ {n}")
        except harness.Fail as e:
            print("NOT YET")
            print("  ✘ " + str(e).replace("\n", "\n    "))
            failed = 1
        except Exception:
            print("CHECKER ERROR (tell your mentor)")
            traceback.print_exc()
            failed = 1
        finally:
            w.close()
            import shutil
            shutil.rmtree(harness.WORK / "warehouse.duckdb", ignore_errors=True)
            shutil.rmtree(harness.WORK / "landing", ignore_errors=True)
            for f in [harness.WORK / "warehouse.duckdb", harness.WORK / "control.db"]:
                f.unlink(missing_ok=True)
        if failed:
            break
    return failed


if __name__ == "__main__":
    sys.exit(main())
