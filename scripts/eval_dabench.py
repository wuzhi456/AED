#!/usr/bin/env python3
"""DABench 评测与消融对账（纯标准库）。

输入：
  --questions  benchmark/dabench/da-dev-questions.jsonl
  --labels     benchmark/dabench/da-dev-labels.jsonl
  --traj-dir   轨迹目录（traj_<id>.json：id/question/file_name/code/stdout/answer_text/answer_value/runtime_error）
  --skill-dir  trajectory-reviewer skill 的判定结果（traj_<id>.json，skill 输出契约）
  --naive-dir  朴素 LLM 裁判的判定结果（同契约；缺省则不对比）

输出 Markdown：
  1) 答案级：每条轨迹 vs gold 精确匹配 -> 正确/错误（求解者能力）
  2) 过程级（每个审查方法）：
     - 检出率：答案错的轨迹中被报 ≥1 条 primary 的比例
     - 疑似误报：答案对的轨迹中被报 ≥1 条 primary 的条数/比例
     - 弃权统计、finding 总数
  3) skill vs naive 对比表（消融结论）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def norm_value(v):
    """归一化：数值 -> 两位小数字符串；其他 -> 小写去空白字符串。"""
    if v is None:
        return ""
    s = str(v).strip()
    try:
        return f"{round(float(s.replace(',', '')), 2):.2f}"
    except ValueError:
        return s.lower()


def _nums(s: str):
    import re
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", s)]


def answer_correct(traj: dict, gold: list) -> bool:
    """DABench 口径：gold 的每个值须在轨迹输出中出现（精确字符串匹配，含极小数值兜底）。"""
    if traj.get("runtime_error") and not traj.get("stdout", "").strip():
        return False
    blob = " ".join(str(x) for x in (
        traj.get("answer_text", ""), traj.get("answer_value", ""),
        traj.get("stdout", ""))).lower()
    for _var, gv in gold:
        g = str(gv).strip()
        if not g:
            continue
        if g.lower() in blob:
            continue
        try:  # 数值形式差异兜底（如 1.0 vs 1；精确到 1e-6，不掩盖真实数值错误）
            f = float(g.replace(",", ""))
            if any(abs(n - f) <= 1e-6 for n in _nums(blob)):
                continue
        except ValueError:
            pass
        return False
    return True


def load_review(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if isinstance(d, dict) and isinstance(d.get("result"), str):
        try:
            d = json.loads(d["result"])
        except Exception:
            return {}
    return d if isinstance(d, dict) else {}


def review_stats(results_dir: Path, ids, correctness):
    n_wrong = sum(1 for i in ids if not correctness[i])
    n_correct = len(ids) - n_wrong
    flagged_wrong = flagged_correct = 0
    findings_total = abstain_total = missing = 0
    details = []
    for i in ids:
        f = results_dir / f"traj_{i}.json"
        if not f.exists():
            missing += 1
            continue
        r = load_review(f)
        primaries = [x for x in r.get("findings", [])
                     if x.get("status") == "primary"]
        findings_total += len(primaries)
        abstain_total += len(r.get("abstentions", []) or [])
        if correctness[i]:
            if primaries:
                flagged_correct += 1
                details.append((i, "FP?", [x.get("error_type") for x in primaries]))
        else:
            if primaries:
                flagged_wrong += 1
            else:
                details.append((i, "漏检", []))
    return dict(
        n_wrong=n_wrong, n_correct=n_correct,
        flagged_wrong=flagged_wrong,
        detection=round(flagged_wrong / n_wrong, 3) if n_wrong else None,
        flagged_correct=flagged_correct,
        fp_rate=round(flagged_correct / n_correct, 3) if n_correct else None,
        findings_total=findings_total, abstain_total=abstain_total,
        missing=missing, details=details)


def render(traj_dir, correctness, ids, skill, naive) -> str:
    L = ["# DABench 评测与消融报告", ""]
    L.append(f"- 轨迹：{len(ids)} 条（{traj_dir}）")
    n_ok = sum(1 for i in ids if correctness[i])
    L.append(f"- 答案级：求解者正确 **{n_ok}/{len(ids)}**（{n_ok/len(ids):.3f}）——错误 {len(ids)-n_ok} 条")
    L.append("")
    L.append("## 过程级：skill vs 朴素 LLM（同一批轨迹）")
    L.append("")
    L.append("| 指标 | trajectory-reviewer skill | 朴素 LLM（无清单） |")
    L.append("|------|--------------------------|---------------------|")

    def row(name, a, b):
        L.append(f"| {name} | {a} | {b} |")
    for name, key, fmt in [("检出率（答案错中被报）", "detection", "{:.3f}"),
                           ("疑似误报（答案对中被报）", "fp_rate", "{:.3f}")]:
        sa = "—" if skill[key] is None else fmt.format(skill[key])
        na = "—" if not naive or naive[key] is None else fmt.format(naive[key])
        row(name, sa, na)
    row("检出条数", f"{skill['flagged_wrong']}/{skill['n_wrong']}",
        f"{naive['flagged_wrong']}/{naive['n_wrong']}" if naive else "—")
    row("疑似误报条数", f"{skill['flagged_correct']}/{skill['n_correct']}",
        f"{naive['flagged_correct']}/{naive['n_correct']}" if naive else "—")
    row("primary findings 总数", skill["findings_total"],
        naive["findings_total"] if naive else "—")
    row("弃权总次数", skill["abstain_total"],
        naive["abstain_total"] if naive else "—")
    row("结果缺失", skill["missing"], naive["missing"] if naive else "—")
    L.append("")
    if skill["details"]:
        L.append("### skill 侧待核验明细（漏检 / 疑似误报）")
        L.append("")
        for i, tag, types in skill["details"]:
            L.append(f"- traj_{i}：{tag} {('（' + ', '.join(types) + '）') if types else ''}")
        L.append("")
    if naive and naive["details"]:
        L.append("### 朴素 LLM 侧待核验明细")
        L.append("")
        for i, tag, types in naive["details"]:
            L.append(f"- traj_{i}：{tag} {('（' + ', '.join(types) + '）') if types else ''}")
        L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="DABench 答案对账 + skill/naive 消融评分")
    ap.add_argument("--questions", default="benchmark/dabench/da-dev-questions.jsonl")
    ap.add_argument("--labels", default="benchmark/dabench/da-dev-labels.jsonl")
    ap.add_argument("--traj-dir", required=True)
    ap.add_argument("--skill-dir", required=True)
    ap.add_argument("--naive-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--ids", default=None, help="逗号分隔的 id 列表；缺省用轨迹目录里全部 traj_*.json")
    args = ap.parse_args(argv)

    labels = {json.loads(l)["id"]: json.loads(l)["common_answers"]
              for l in open(args.labels, encoding="utf-8")}
    traj_dir = Path(args.traj_dir)
    if args.ids:
        ids = [int(x) for x in args.ids.split(",")]
    else:
        ids = sorted(int(f.stem.split("_")[-1]) for f in traj_dir.glob("traj_*.json"))
    correctness = {}
    for i in ids:
        t = json.loads((traj_dir / f"traj_{i}.json").read_text(encoding="utf-8"))
        correctness[i] = answer_correct(t, labels.get(i, []))

    skill = review_stats(Path(args.skill_dir), ids, correctness)
    naive = review_stats(Path(args.naive_dir), ids, correctness) if args.naive_dir else None
    md = render(traj_dir, correctness, ids, skill, naive)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"报告 -> {args.out}")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
