#!/bin/bash
# 批量运行 trajectory-reviewer skill 审查 benchmark 中的全部 32 条轨迹。
# 前提：已登录 Claude Code CLI（claude -p 可用），且从项目根目录运行。
# 已存在且非空的结果文件会跳过（断点续跑）。
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p skill_results

PROMPT_TPL='请使用 trajectory-reviewer skill 审查轨迹文件 %s。严格遵守该 skill 的输出契约：只输出 JSON 本体，不要 Markdown 围栏、不要任何解释文字。'

n=0
for f in benchmark/trajectories/*.json; do
  tid=$(basename "$f" .json)
  out="skill_results/${tid}.json"
  if [ -s "$out" ]; then
    echo "skip $tid（已有结果）"
    continue
  fi
  echo "reviewing $tid ..."
  prompt=$(printf "$PROMPT_TPL" "$f")
  if ! claude -p --output-format json "$prompt" > "$out" 2>"skill_results/${tid}.err"; then
    echo "FAILED $tid（见 skill_results/${tid}.err）"
    rm -f "$out"
    n=$((n+1))
  fi
done

echo "完成。评分：python3 scripts/eval_skill.py"
exit $n
