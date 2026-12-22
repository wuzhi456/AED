#!/usr/bin/env python
"""CLI 演示：在终端里打印单条轨迹的检测结果（供录屏/命令行演示）。

用法: python demo/render_one.py <trajectory_id> [--results detector/results]
"""
import json, os, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tid")
    ap.add_argument("--results", default="detector/results")
    args = ap.parse_args()

    bench = os.path.join(ROOT, "benchmark", "trajectories", args.tid + ".json")
    res = os.path.join(ROOT, args.results, args.tid + ".json")

    t = json.load(open(bench, encoding="utf-8"))
    d = json.load(open(res, encoding="utf-8"))

    print("=" * 70)
    print(f"轨迹：{args.tid}")
    print(f"问题：{(t.get('task') or {}).get('question')}")
    print()
    for s in t.get("steps", []):
        if s.get("code"):
            print(f"[{s['step_id']}] 代码：")
            print(s["code"]["source"])
            obs = s.get("observation") or {}
            if obs.get("stdout"):
                print(f"    stdout: {obs['stdout']}")
    print(f"最终答案：{(t.get('answer') or {}).get('text')}")
    print()

    fs = d.get("findings", [])
    print(f"检测结果：{len(fs)} 条 finding")
    if not fs:
        print("  ✓ 未发现错误（clean 轨迹）")
    for f in fs:
        tag = "P" if f.get("status") == "primary" else "S"
        print(f"  [{tag}] {f['error_type']} ({f['rule_id']})  {f['severity']}  置信 {f['confidence']}")
        print(f"      {f['message']}")
        ev = f.get("evidence") or {}
        if ev.get("signal"):
            print(f"      证据：{ev['signal']}")
    ab = d.get("abstentions", [])
    if ab:
        print(f"弃权 {len(ab)} 条：" + "; ".join(a["rule_id"] for a in ab))

if __name__ == "__main__":
    main()
