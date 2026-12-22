#!/usr/bin/env python
"""从 DABench dev 集抽出 level=="hard" 的题目 id，写到 data/dabench_hard_ids.json。

用法: python scripts/extract_hard_ids.py
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTIONS = os.path.join(ROOT, "benchmark", "dabench", "da-dev-questions.jsonl")
OUT = os.path.join(ROOT, "data", "dabench_hard_ids.json")

def main():
    qs = [json.loads(l) for l in open(QUESTIONS, encoding="utf-8")]
    hard = [q["id"] for q in qs if q.get("level") == "hard"]
    hard.sort()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(hard, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"hard 题 {len(hard)} 个，已写入 {OUT}")

if __name__ == "__main__":
    main()
