#!/usr/bin/env python
"""规则清单（规格）：22 条数据分析错误的声明式定义。

这是检测器的"规格"本体，与 `.claude/skills/trajectory-reviewer/SKILL.md` 的 22 条规则一一对应：
- 代码执行器（check.py + signals.py）读这份清单做确定性判定；
- LLM 执行器（skill）读 SKILL.md 做语义判定。
两者共用同一个 error_type / rule_id / severity 命名空间。

每条规则含：rule_id / error_type / category / severity / description（定义）/
signal（可执行判定信号）/ false_positive（误报边界）/ abstain（弃权条件）。
"""
from __future__ import annotations

RULES = [
    # ---------- 字段选择 ----------
    {"rule_id": "R-FIELD-001", "error_type": "FIELD_UNKNOWN_COLUMN", "category": "field", "severity": "critical",
     "description": "代码引用了 schema 中不存在的列。",
     "signal": "列引用（括号/属性）不在任何 dataset schema 中。",
     "false_positive": "派生列、重命名列、别名未登记到符号表。",
     "abstain": "schema 缺失。"},
    {"rule_id": "R-FIELD-003", "error_type": "FIELD_JOIN_AMBIGUOUS", "category": "field", "severity": "major",
     "description": "merge/join 后两表有重叠列（除 join 键），代码直接使用被拆成 _x/_y 的裸列而未显式 rename。",
     "signal": "merge 后快照含 _x/_y 列，代码仍引用裸列名。",
     "false_positive": "显式使用 _x 后缀列（已消歧）。",
     "abstain": "无 join 或无 schema。"},
    {"rule_id": "R-FIELD-004", "error_type": "FIELD_ID_AS_MEASURE", "category": "field", "severity": "major",
     "description": "把 ID/编码列当度量做 sum/mean。",
     "signal": "semantic_type=identifier 且 unique_ratio>0.95 的列参与 sum/mean。",
     "false_positive": "ID 本身是数值且任务确实要求汇总（少见）。",
     "abstain": "无画像。"},

    # ---------- 过滤条件 ----------
    {"rule_id": "R-FILTER-001", "error_type": "FILTER_EMPTY_RESULT", "category": "filter", "severity": "major",
     "description": "过滤后结果为空。",
     "signal": "快照中过滤前 rows>0、过滤后 rows=0。",
     "false_positive": "任务本身要求'无匹配则返回空'。",
     "abstain": "无快照。"},
    {"rule_id": "R-FILTER-002", "error_type": "FILTER_EXTREME_RETENTION", "category": "filter", "severity": "minor",
     "description": "过滤保留率异常低或异常高。",
     "signal": "保留率 <1% 或 >99%，且非全表/空条件。",
     "false_positive": "合法稀有子群；阈值型过滤天然保留率低。",
     "abstain": "无快照。"},
    {"rule_id": "R-FILTER-003", "error_type": "FILTER_CASE_SPACE_MISMATCH", "category": "filter", "severity": "major",
     "description": "过滤字面量与数据仅大小写/空格不同。",
     "signal": "等值过滤字面量不在 distinct_values，但 strip/lower 后能匹配。",
     "false_positive": "业务上确实区分大小写。",
     "abstain": "无 distinct_values。"},
    {"rule_id": "R-FILTER-006", "error_type": "FILTER_NULL_EXCLUDED", "category": "filter", "severity": "minor",
     "description": "比较/!= 过滤静默排除了 NULL 行，而任务要求全体。",
     "signal": "任务含'全体/all'；被过滤列 null_rate>0；代码用比较/!= 过滤。",
     "false_positive": "任务明确要求排除缺失值。",
     "abstain": "无画像或无任务文本。"},

    # ---------- 聚合方式 ----------
    {"rule_id": "R-AGG-001", "error_type": "AGG_COUNT_NOT_DISTINCT", "category": "aggregation", "severity": "major",
     "description": "统计实体数量时未去重。",
     "signal": "任务含'多少/数量/unique/distinct/去重'，代码对含重复的列用 count（非 nunique）。",
     "false_positive": "任务问的是记录行数而非实体数。",
     "abstain": "无任务文本或无画像。"},
    {"rule_id": "R-AGG-002", "error_type": "AGG_JOIN_FANOUT", "category": "aggregation", "severity": "critical",
     "description": "join 行数膨胀后再聚合导致重复计数。",
     "signal": "右表 join 键不唯一，join 后 rows > 1.05×左表。",
     "false_positive": "故意一对多展开；聚合前已去重。",
     "abstain": "无快照。"},
    {"rule_id": "R-AGG-003", "error_type": "AGG_MEAN_OF_MEANS", "category": "aggregation", "severity": "major",
     "description": "对分组均值再次求均值，未按组大小加权。",
     "signal": "groupby(...).mean() 结果再 .mean()（或 .agg('mean').mean()），且组大小差异 >20%。",
     "false_positive": "组大小相等时等价于加权均值。",
     "abstain": "无组大小信息。"},
    {"rule_id": "R-AGG-004", "error_type": "AGG_NON_ADDITIVE_SUM", "category": "aggregation", "severity": "major",
     "description": "对不可加指标（rate/ratio/pct）求和。",
     "signal": "semantic_type=rate 或列名含 rate/ratio/pct/percent 的列参与 sum。",
     "false_positive": "某些份额/得分在特定口径下可加。",
     "abstain": "无画像。"},
    {"rule_id": "R-AGG-006", "error_type": "AGG_WRONG_FUNCTION", "category": "aggregation", "severity": "major",
     "description": "聚合函数与问题意图不符。",
     "signal": "任务含'平均'但代码 sum；或任务含'总'但代码 mean。",
     "false_positive": "rate 列跳过（归 R-AGG-004）；一句话多意图。",
     "abstain": "无任务文本。"},

    # ---------- 统计指标 ----------
    {"rule_id": "R-METRIC-001", "error_type": "METRIC_DENOMINATOR", "category": "metric", "severity": "critical",
     "description": "占比/率的分母口径与任务不一致。",
     "signal": "任务 within 型（in the/among/占比），分母却来自全表 sum。",
     "false_positive": "任务本身要求不同分母。",
     "abstain": "无法还原分母过滤链。"},
    {"rule_id": "R-METRIC-002", "error_type": "METRIC_PERCENT_SCALE", "category": "metric", "severity": "major",
     "description": "百分数与小数混淆。",
     "signal": "答案与输出相差 100 倍。",
     "false_positive": "指标天然以 0-1 表示。",
     "abstain": "答案或输出缺失。"},
    {"rule_id": "R-METRIC-003", "error_type": "METRIC_GROWTH_DENOMINATOR", "category": "metric", "severity": "major",
     "description": "增长率分母用错。",
     "signal": "代码形如 (new-old)/new（应为 /old）。",
     "false_positive": "任务对'增长率'定义不同（少见）。",
     "abstain": "无法识别分子分母结构。"},

    # ---------- 数据类型 ----------
    {"rule_id": "R-TYPE-001", "error_type": "TYPE_NUMERIC_AS_STRING", "category": "type", "severity": "major",
     "description": "数值列以字符串存储并参与运算。",
     "signal": "object 列 numeric_parse_rate>0.9 参与算术/聚合，且未先 to_numeric。",
     "false_positive": "分类编码本身是数字字符串且仅做相等匹配。",
     "abstain": "无画像。"},
    {"rule_id": "R-TYPE-002", "error_type": "TYPE_DATE_AS_STRING", "category": "type", "severity": "major",
     "description": "日期列以字符串存储并做比较/日期运算。",
     "signal": "object 列 date_parse_rate>0.9 参与比较，且未先 to_datetime。",
     "false_positive": "ISO 字符串按字典序比较恰好正确。",
     "abstain": "无画像。"},

    # ---------- 答案一致性 ----------
    {"rule_id": "R-CONSIST-001", "error_type": "ANSWER_OUTPUT_MISMATCH", "category": "consistency", "severity": "critical",
     "description": "最终答案与工具输出不一致。",
     "signal": "答案数字在输出/快照标量中找不到匹配（相对容差 1%）。",
     "false_positive": "答案是合理派生值（四舍五入、简单换算）。",
     "abstain": "输出未完整记录。"},
    {"rule_id": "R-CONSIST-004", "error_type": "CROSS_STEP_CONTRADICTION", "category": "consistency", "severity": "major",
     "description": "同一指标在不同步骤计算结果矛盾。",
     "signal": "同一指标签名两次结果差异 >1%。",
     "false_positive": "签名未捕获过滤条件变化；浮点误差。",
     "abstain": "无法确认两次口径相同。"},

    # ---------- 后补 3 条（与 SKILL.md 22 条对齐）----------
    {"rule_id": "R-CONSIST-005", "error_type": "ANSWER_INCOMPLETE_FORMAT", "category": "consistency", "severity": "major",
     "description": "任务的 format 模板要求多个输出变量，答案缺失其一。",
     "signal": "解析 format 中全部 @var[...] 输出变量，答案文本缺其中任一。",
     "false_positive": "format 模板本身歧义。",
     "abstain": "无 format 模板。"},
    {"rule_id": "R-CONSIST-006", "error_type": "ANSWER_GRANULARITY", "category": "consistency", "severity": "minor",
     "description": "答案与任务要求的粒度/格式不符。",
     "signal": "format 要求'四舍五入到 N 位小数'而答案给出不同精度。",
     "false_positive": "任务未明确格式要求。",
     "abstain": "无 format 精度要求。"},
    {"rule_id": "R-EXEC-001", "error_type": "EXECUTION_FAILED", "category": "consistency", "severity": "critical",
     "description": "轨迹存在运行时错误且未产出答案。",
     "signal": "runtime_error 非空且无有效答案。",
     "false_positive": "错误后已成功重试并给出答案。",
     "abstain": "错误与重试信息不完整。"},
]

RULE_META = {r["rule_id"]: (r["error_type"], r["category"], r["severity"]) for r in RULES}
ALL_RULE_IDS = [r["rule_id"] for r in RULES]

# 级联表：根因 -> 次生（一个根因只报一次）
CASCADE = [
    ("R-FILTER-001", "R-FILTER-003"),   # 大小写漏匹配 -> 过滤后为空
    ("R-FILTER-002", "R-FILTER-001"),   # 空结果 -> 极端保留率（守卫）
    ("R-FILTER-001", "R-FIELD-001"),    # 列不存在 -> 过滤后为空
    ("R-CONSIST-001", "R-METRIC-002"),  # 百分数混淆 -> 答案不一致
    ("R-EXEC-001", "R-FIELD-001"),      # 列不存在 -> 崩溃（崩溃是症状，列不存在是根因）
]
