#!/usr/bin/env python
"""执行求解器写的 solve_<id>.py，组装成 traj_<id>.json（自由格式轨迹）。

用法:
    python scripts/build_traj.py --ids data/dabench_hard_ids.json
    python scripts/build_traj.py --id 662
轨迹字段与 scripts/run_dabench.sh 的 build_traj 一致：
    id/question/file_name/code/stdout/answer_text/answer_value/runtime_error
"""
import argparse, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTIONS = os.path.join(ROOT, "benchmark", "dabench", "da-dev-questions.jsonl")
RUN = os.path.join(ROOT, "data", "dabench_run")


def load_questions():
    out = {}
    for l in open(QUESTIONS, encoding="utf-8"):
        q = json.loads(l)
        out[q["id"]] = q
    return out


def build_one(qid, qmap):
    py = os.path.join(RUN, f"solve_{qid}.py")
    if not os.path.exists(py):
        print(f"  !! 缺 solve_{qid}.py，跳过")
        return
    code = open(py, encoding="utf-8").read()
    try:
        r = subprocess.run(
            [sys.executable, py], cwd=ROOT, capture_output=True, text=True,
            timeout=120, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        r = None
        stdout, stderr, rc = "", "TIMEOUT", 1
    else:
        stdout, stderr, rc = r.stdout, r.stderr, r.returncode

    answer_text = stdout.strip().splitlines()[-1] if stdout.strip() else ""
    runtime_error = (stderr[-300:] if rc != 0 else None)
    q = qmap[qid]
    traj = {
        "id": qid,
        "question": q["question"],
        "file_name": q["file_name"],
        "code": code,
        "stdout": stdout,
        "answer_text": answer_text,
        "answer_value": None,
        "runtime_error": runtime_error,
    }
    out = os.path.join(RUN, f"traj_{qid}.json")
    json.dump(traj, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"  traj_{qid}: rc={rc}, answer_text={answer_text[:60]!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default=None, help="hard id 的 json 文件")
    ap.add_argument("--id", default=None, help="单个 id")
    args = ap.parse_args()

    qmap = load_questions()
    os.makedirs(RUN, exist_ok=True)

    if args.id is not None:
        ids = [int(args.id)]
    elif args.ids:
        ids = json.load(open(os.path.join(ROOT, args.ids), encoding="utf-8"))
    else:
        import glob
        ids = sorted(int(os.path.basename(f)[6:-3]) for f in glob.glob(os.path.join(RUN, "solve_*.py")))

    for qid in ids:
        build_one(qid, qmap)


if __name__ == "__main__":
    main()
