#!/usr/bin/env python3
"""Skill 评测：对 trajectory-reviewer skill 的输出打分。

口径与 src/aed/eval.py 完全一致（docs/03）：
- 只计 status == "primary" 的 finding；
- finding 与标签按 (error_type, step_id) 一对一匹配，每个标签只消费一次；
- clean 轨迹上任何 primary 都是误报。

用法:
    python3 scripts/eval_skill.py [--benchmark benchmark] [--results skill_results] [--out report.md]

结果文件约定: skill_results/<trajectory_id>.json
- 内容可以是 skill 输出的 JSON 本体，或 Claude Code `claude -p --output-format json`
  的包装对象（含 "result" 字段，值为 JSON 字符串）。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


def load_skill_result(path: Path) -> dict | None:
    """读取一条 skill 输出；无法解析返回 None（在报告中列为缺失/损坏）。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return {"_error": f"JSON 解析失败: {e}"}
    if not isinstance(data, dict):
        return {"_error": f"结果不是 JSON 对象（实际为 {type(data).__name__}）"}
    # claude -p --output-format json 的包装: {"result": "<json string>", ...}
    if isinstance(data, dict) and isinstance(data.get("result"), str):
        try:
            data = json.loads(data["result"])
        except Exception as e:
            return {"_error": f"result 字段解析失败: {e}"}
        if not isinstance(data, dict):
            return {"_error": "result 字段不是 JSON 对象"}
    return data


def evaluate(benchmark_dir: Path, results_dir: Path):
    labels_all = json.loads((benchmark_dir / "labels.json").read_text(encoding="utf-8"))

    tp_by_type = defaultdict(int)
    fp_by_type = defaultdict(int)
    fn_by_type = defaultdict(int)
    n_traj_with_error = 0
    n_detected = 0
    fp_traj = 0
    clean_fp = []
    missing = []
    malformed = []
    abstentions = defaultdict(int)
    details = []

    for tid, labels in sorted(labels_all.items()):
        f = results_dir / f"{tid}.json"
        if not f.exists():
            missing.append(tid)
            continue
        res = load_skill_result(f)
        if res is None or "_error" in res:
            malformed.append((tid, (res or {}).get("_error", "未知错误")))
            continue
        res = res or {}
        primaries = [x for x in res.get("findings", [])
                     if x.get("status") == "primary"]
        for a in res.get("abstentions", []) or []:
            abstentions[a.get("rule_id", "?")] += 1

        consumed = set()
        for find in primaries:
            hit = [i for i, l in enumerate(labels)
                   if i not in consumed
                   and l.get("error_type") == find.get("error_type")
                   and l.get("step_id") == find.get("step_id")]
            if hit:
                tp_by_type[find.get("error_type", "?")] += 1
                consumed.add(hit[0])
            else:
                fp_by_type[find.get("error_type", "?")] += 1
                if not labels:
                    clean_fp.append((tid, find.get("rule_id", "?"),
                                     find.get("error_type", "?"),
                                     find.get("message", "")))
        for i, l in enumerate(labels):
            if i not in consumed:
                fn_by_type[l["error_type"]] += 1
        if labels:
            n_traj_with_error += 1
            if consumed:
                n_detected += 1
        elif primaries:
            fp_traj += 1
        details.append({"trajectory_id": tid, "primary": len(primaries),
                        "labels": len(labels)})

    all_types = sorted(set(tp_by_type) | set(fp_by_type) | set(fn_by_type))
    per_type = {}
    for t in all_types:
        tp, fp, fn = tp_by_type[t], fp_by_type[t], fn_by_type[t]
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        per_type[t] = {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 4),
                       "recall": round(r, 4),
                       "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
                       "support": tp + fn}
    tp = sum(v["tp"] for v in per_type.values())
    fp = sum(v["fp"] for v in per_type.values())
    fn = sum(v["fn"] for v in per_type.values())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    micro = {"precision": round(p, 4), "recall": round(r, 4),
             "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
             "tp": tp, "fp": fp, "fn": fn}
    macro = {}
    if per_type:
        mp = sum(v["precision"] for v in per_type.values()) / len(per_type)
        mr = sum(v["recall"] for v in per_type.values()) / len(per_type)
        macro = {"precision": round(mp, 4), "recall": round(mr, 4),
                 "f1": round(2 * mp * mr / (mp + mr), 4) if mp + mr else 0.0}
    trajectory_level = {
        "trajectories_with_error": n_traj_with_error,
        "detected": n_detected,
        "recall": round(n_detected / n_traj_with_error, 4) if n_traj_with_error else 0.0,
        "clean_trajectories_with_fp": fp_traj,
        "evaluated": len(labels_all) - len(missing),
        "total": len(labels_all),
    }
    return dict(per_type=per_type, micro=micro, macro=macro,
                trajectory_level=trajectory_level, clean_fp=clean_fp,
                missing=missing, malformed=malformed,
                abstentions=dict(abstentions), details=details)


def render(res: dict) -> str:
    L = ["# Skill 评测报告（trajectory-reviewer）", ""]
    m, tl = res["micro"], res["trajectory_level"]
    L.append(f"- 已评测轨迹：{tl['evaluated']}/{tl['total']}"
             + (f"；缺失结果 {len(res['missing'])} 条: {', '.join(res['missing'])}" if res["missing"] else "")
             + (f"；损坏 {len(res['malformed'])} 条" if res["malformed"] else ""))
    L.append(f"- 微平均：P={m['precision']:.3f}  R={m['recall']:.3f}  "
             f"F1={m['f1']:.3f}（TP={m['tp']} FP={m['fp']} FN={m['fn']}）")
    if res["macro"]:
        L.append(f"- 宏平均：P={res['macro']['precision']:.3f}  "
                 f"R={res['macro']['recall']:.3f}  F1={res['macro']['f1']:.3f}")
    L.append(f"- 轨迹级：{tl['detected']}/{tl['trajectories_with_error']} 条含错轨迹被检出"
             f"（recall {tl['recall']:.3f}）；clean 轨迹误报 {tl['clean_trajectories_with_fp']} 条")
    L += ["", "## 分错误类型", "",
          "| 错误类型 | TP | FP | FN | P | R | F1 | support |",
          "|----------|----|----|----|---|---|----|---------|"]
    for t, v in sorted(res["per_type"].items()):
        L.append(f"| `{t}` | {v['tp']} | {v['fp']} | {v['fn']} | {v['precision']:.3f} "
                 f"| {v['recall']:.3f} | {v['f1']:.3f} | {v['support']} |")
    L.append("")
    if res["clean_fp"]:
        L += ["## clean 轨迹误报明细", ""]
        for tid, rid, etype, msg in res["clean_fp"]:
            L.append(f"- `{tid}`：`{rid}` {etype} — {msg}")
        L.append("")
    if res["abstentions"]:
        L += ["## 弃权统计（跨全部轨迹）", ""]
        for rid, n in sorted(res["abstentions"].items()):
            L.append(f"- `{rid}`：{n} 次")
        L.append("")
    if res["malformed"]:
        L += ["## 损坏的结果文件", ""]
        for tid, err in res["malformed"]:
            L.append(f"- `{tid}`：{err}")
        L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="对 skill 输出按 eval.py 口径打分")
    ap.add_argument("--benchmark", default="benchmark")
    ap.add_argument("--results", default="skill_results")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    res = evaluate(Path(args.benchmark), Path(args.results))
    md = render(res)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"报告 -> {args.out}")
    print(md)
    # 质量门：有标签但缺结果的轨迹会漏计，明确退出码
    return 1 if (res["missing"] or res["malformed"]) else 0


if __name__ == "__main__":
    sys.exit(main())
