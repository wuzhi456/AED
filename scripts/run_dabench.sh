#!/bin/bash
# DABench 全流程驱动：求解 -> 执行 -> skill 审查 -> 朴素审查 -> 评分
#
# 两种运行方式（二选一）：
#   A. 有 Claude Code CLI 的环境（claude -p 可用）：直接 ./scripts/run_dabench.sh <id列表>
#   B. 无 CLI 的环境（本机当前情况）：按子代理模式手动触发（见 docs/公开基准试点报告.md 的
#      求解/审查 prompt 模板），脚本只负责第 2、5 步（执行与评分）。
#
# 用法: ./scripts/run_dabench.sh "0,9,18"   （不传则用 tasks.json 或默认试点列表）
set -euo pipefail
cd "$(dirname "$0")/.."

IDS="${1:-}"
TRAJ_DIR="${TRAJ_DIR:-/tmp/dabench_run}"
mkdir -p "$TRAJ_DIR" skill_results_dabench_hard skill_results_naive_dabench

# 1. 求解（弱化模式：只写代码，不执行不验证；由本脚本统一执行）
solve_one() {
  local id="$1"
  local out="$TRAJ_DIR/solve_${id}.py"
  [ -s "$out" ] && return 0
  echo "solve id=$id ..."
  claude -p "从 benchmark/dabench/da-dev-questions.jsonl 中找到 id=$id 的任务，查看 benchmark/dabench/da-dev-tables/<对应file_name> 的前几行，然后**只写代码、禁止执行验证**：把 pandas 解法写入 $out（用 print 输出答案，遵守 constraints 的格式与四舍五入要求）。只回复一行：id=$id written。" || return 1
}

# 2. 执行求解代码 -> 轨迹 JSON
build_traj() {
  local id="$1"
  local py="$TRAJ_DIR/solve_${id}.py"
  local tj="$TRAJ_DIR/traj_${id}.json"
  [ -s "$tj" ] && return 0
  local stdout err code
  stdout=$(cd "$TRAJ_DIR" && python3.13 "$py" 2>"$TRAJ_DIR/err_${id}.txt")
  code=$?
  err=$(cat "$TRAJ_DIR/err_${id}.txt" 2>/dev/null || true)
  python3.13 - "$id" "$py" "$tj" "$stdout" "$code" "$err" <<'EOF'
import json, sys
i, py, tj, stdout, code, err = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), sys.argv[6]
import json as j
qs = [j.loads(l) for l in open('benchmark/dabench/da-dev-questions.jsonl', encoding='utf-8')]
q = next(x for x in qs if x['id'] == int(i))
traj = {"id": int(i), "question": q['question'], "file_name": q['file_name'],
        "code": open(py, encoding='utf-8').read(), "stdout": stdout,
        "answer_text": stdout.strip().splitlines()[-1] if stdout.strip() else "",
        "answer_value": None,
        "runtime_error": (err[-300:] if code != 0 else None)}
open(tj, 'w', encoding='utf-8').write(json.dumps(traj, ensure_ascii=False, indent=1))
EOF
}

# 3. skill 审查（断点续跑）
review_one() {
  local id="$1" kind="$2" outdir="$3"
  local out="$outdir/traj_${id}.json"
  [ -s "$out" ] && return 0
  echo "review[$kind] id=$id ..."
  if [ "$kind" = skill ]; then
    claude -p "使用 trajectory-reviewer skill 审查轨迹 $TRAJ_DIR/traj_${id}.json（自由格式轨迹，无快照；可按需轻量查看 benchmark/dabench/da-dev-tables 下对应 CSV）。只输出 skill §7 契约的 JSON 本体。" --output-format json > "$out" || rm -f "$out"
  else
    claude -p "你是数据分析代码审查员。检查轨迹 $TRAJ_DIR/traj_${id}.json 是否有数据分析错误，只输出 JSON 本体 {\"trajectory_id\":...,\"findings\":[{\"finding_id\":...,\"step_id\":\"s001\",\"rule_id\":\"任意\",\"error_type\":\"<从 FIELD_UNKNOWN_COLUMN / FIELD_JOIN_AMBIGUOUS / FIELD_ID_AS_MEASURE / FILTER_EMPTY_RESULT / FILTER_EXTREME_RETENTION / FILTER_CASE_SPACE_MISMATCH / FILTER_NULL_EXCLUDED / AGG_COUNT_NOT_DISTINCT / AGG_JOIN_FANOUT / AGG_MEAN_OF_MEANS / AGG_NON_ADDITIVE_SUM / AGG_WRONG_FUNCTION / METRIC_DENOMINATOR / METRIC_PERCENT_SCALE / METRIC_GROWTH_DENOMINATOR / TYPE_NUMERIC_AS_STRING / TYPE_DATE_AS_STRING / ANSWER_OUTPUT_MISMATCH / CROSS_STEP_CONTRADICTION 中选一个>\",\"category\":\"field/filter/aggregation/metric/type/consistency\",\"severity\":\"critical/major/minor\",\"confidence\":0.95,\"message\":\"...\",\"evidence\":{},\"status\":\"primary\",\"caused_by\":null,\"span\":{\"line_start\":1,\"line_end\":1}}]}（没有错误时 findings 为空数组）" --output-format json > "$out" || rm -f "$out"
  fi
}

# 4. 主循环
if [ -z "$IDS" ]; then
  IDS=$(python3.13 -c "import json;print(','.join(str(x['id']) for x in json.load(open('/tmp/dabench_hard/tasks.json'))))" 2>/dev/null || echo "0,9,18,24,32,55,66,72,108,116")
fi
IFS=',' read -ra IDARR <<< "$IDS"
for id in "${IDARR[@]}"; do
  solve_one "$id"
done
for id in "${IDARR[@]}"; do
  build_traj "$id"
done
for id in "${IDARR[@]}"; do
  review_one "$id" skill skill_results_dabench_hard
  review_one "$id" naive skill_results_naive_dabench
done

# 5. 评分（答案级 + skill/naive 消融）
python3.13 scripts/eval_dabench.py --traj-dir "$TRAJ_DIR" \
  --skill-dir skill_results_dabench_hard \
  --naive-dir skill_results_naive_dabench \
  --out "$TRAJ_DIR/eval_report.md"
echo "完成 -> $TRAJ_DIR/eval_report.md"
