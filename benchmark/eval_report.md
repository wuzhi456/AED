# Skill 评测报告（trajectory-reviewer）

- 已评测轨迹：90/90
- 微平均：P=1.000  R=1.000  F1=1.000（TP=66 FP=0 FN=0）
- 宏平均：P=1.000  R=1.000  F1=1.000
- 轨迹级：66/66 条含错轨迹被检出（recall 1.000）；clean 轨迹误报 0 条

## 分错误类型

| 错误类型 | TP | FP | FN | P | R | F1 | support |
|----------|----|----|----|---|---|----|---------|
| `AGG_COUNT_NOT_DISTINCT` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `AGG_JOIN_FANOUT` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `AGG_MEAN_OF_MEANS` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `AGG_NON_ADDITIVE_SUM` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `AGG_WRONG_FUNCTION` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `ANSWER_GRANULARITY` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `ANSWER_INCOMPLETE_FORMAT` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `ANSWER_OUTPUT_MISMATCH` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `CROSS_STEP_CONTRADICTION` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `EXECUTION_FAILED` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `FIELD_ID_AS_MEASURE` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `FIELD_JOIN_AMBIGUOUS` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `FIELD_UNKNOWN_COLUMN` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `FILTER_CASE_SPACE_MISMATCH` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `FILTER_EMPTY_RESULT` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `FILTER_EXTREME_RETENTION` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `FILTER_NULL_EXCLUDED` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `METRIC_DENOMINATOR` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `METRIC_GROWTH_DENOMINATOR` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `METRIC_PERCENT_SCALE` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `TYPE_DATE_AS_STRING` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
| `TYPE_NUMERIC_AS_STRING` | 3 | 0 | 0 | 1.000 | 1.000 | 1.000 | 3 |
