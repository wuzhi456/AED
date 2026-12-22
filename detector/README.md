# 零模型确定性检测器（规则引擎 v2）

把 `trajectory-reviewer` 的 **22 条规则**用机械信号实现为**确定性代码**——只读轨迹 IR 的
schema（列画像）、snapshots（快照）、code.source（代码文本）、answer（答案）与 runtime_error，
**不调用任何模型、不执行代码、不联网**，纯 Python 标准库。

它回答两个问题：
1. 立项承诺的"**不依赖模型**"——提供一个真正零模型、可复现的规则执行器；
2. "规则驱动"到底是不是只是"写提示词"——同一份规则清单，这里是**代码**执行，不是 LLM 执行。

## 结构（规则第一公民）

| 文件 | 职责 |
|---|---|
| `rules.py` | 22 条规则的**规格**：error_type / rule_id / category / severity / 判定信号 / 误报边界 / 弃权条件 + 级联表 |
| `signals.py` | 从轨迹 IR 提取**机械信号**（列引用、聚合、过滤、快照、答案、runtime_error、schema 画像） |
| `check.py` | 通用执行器：读规则 → 调信号 → 产出 findings，规则与逻辑解耦 |

规则清单是唯一事实源；`signals.py` 只"提取"不"判定"，`check.py` 逐规则做确定性判定。

## 用法

```bash
# 对合成基准 90 条轨迹跑一遍，结果写入 detector/results/
python detector/check.py --benchmark benchmark --out detector/results

# 用与 skill 完全相同的口径打分
python scripts/eval_skill.py --benchmark benchmark --results detector/results --out detector/eval_report.md
```

## 结果（三个基准，同口径）

| 基准 | 零模型 detector | skill（LLM 执行） |
|---|---|---|
| 合成基准（90 条：22 规则 × 3 变异 + 24 clean） | **1.000**（66/66） | 1.000 |
| 复杂写法注入 wave1（已枚举语法：属性/`query()`/`agg()`） | **10/10** | 10/10 |
| 未枚举写法注入 wave2（`.isin()`/`.agg('sum')`/`pivot_table`/`.loc[:,'col']`/`.div()`/`np.sum()`/`df[['col']]`） | **0/27** | 27/27 |

wave1 是"复杂**但已枚举**的写法"，本地 detector 靠增强后的 `signals.py` 全覆盖；wave2 是"**未枚举**的写法"，本地 detector 的机械信号全部失手——这是"枚举信号 vs 语义理解"的分界（见下）。

## 每条规则的机械信号

| 规则 | 信号来源 |
|---|---|
| R-FIELD-001 列不存在 | 代码引用的列名不在 schema（括号 + 属性） |
| R-FIELD-003 join 字段歧义 | merge 后代码引用被拆成 `_x/_y` 的裸列 |
| R-FIELD-004 ID 当度量 | identifier + unique_ratio>0.95 参与 sum/mean |
| R-FILTER-001 空结果 | 过滤快照行数 → 0 |
| R-FILTER-002 极端保留率 | 过滤保留率 <1% 或 >99% |
| R-FILTER-003 大小写不匹配 | 过滤字面量不在 distinct_values 但 lower 后命中 |
| R-FILTER-006 NULL 排除 | `!=` 过滤可空列 + 任务要求"全体" |
| R-AGG-001 未去重计数 | 任务"distinct" + count() 非 nunique() |
| R-AGG-002 join 扇出 | merge 后行数 > 1.05×左表 |
| R-AGG-003 均值再平均 | `.mean().mean()` 模式 |
| R-AGG-004 不可加求和 | semantic_type=rate 参与 sum |
| R-AGG-006 函数不符 | 任务"平均"却 sum（rate 列例外） |
| R-METRIC-001 分母口径 | 任务 within 子集，分母用全表 df sum |
| R-METRIC-002 百分数混淆 | 答案与输出差 100 倍 |
| R-METRIC-003 增长率分母 | `(new-old)/new` 模式 |
| R-TYPE-001 数值存字符串 | object + numeric_parse_rate>0.9 参与运算且未 to_numeric |
| R-TYPE-002 日期存字符串 | object + date_parse_rate>0.9 比较且未 to_datetime |
| R-CONSIST-001 答案不符 | answer.value 与 stdout 差异 >1% |
| R-CONSIST-004 跨步矛盾 | 同一 sum 两次结果不同 |
| R-CONSIST-005 答案缺项 | format 模板要求多个 `@var[...]`，答案缺失其一 |
| R-CONSIST-006 答案粒度 | format 要求"四舍五入到 N 位小数"，答案精度不符 |
| R-EXEC-001 执行失败 | runtime_error 非空且无有效答案 |

级联表（primary/secondary）与 skill 一致：R-FILTER-003→R-FILTER-001、R-FILTER-002→R-FILTER-001、R-FIELD-001→R-FILTER-001、R-METRIC-002→R-CONSIST-001、R-FIELD-001→R-EXEC-001。

## 覆盖边界：枚举信号 vs 语义理解

本地 detector 每条规则靠**正则枚举有限种写法**（见 `signals.py` 的 `BRACKET_COL`/`ATTR_COL`/`AGG_OP`/`QUERY_EQ` 等）。同一类错误，只要换一种未枚举的等价写法就失手：

- `df['col']` / `df.col` 已枚举，`.loc[:, 'col']` / `pivot_table(...)` 未枚举；
- `df['col'] == 'x'` / `query("col == 'x'")` 已枚举，`.isin(['x'])` 未枚举；
- `.count()` / `.sum()` 已枚举，`.agg('sum')` / `.value_counts().sum()` / `.aggregate('sum')` 未枚举。

这是**本质边界**，不是可以无限补正则补完的：每新增一种写法就要手写一条正则（维护成本 + 覆盖滞后），而 skill 靠语义理解对任意写法零成本鲁棒。wave2 基准（本地 0/27、skill 27/27）正是这一分界的量化证据。

## 诚实边界

- 只覆盖 22 条**机械可判**的核心规则；18 类扩展错误、以及需要语义推理的规则未实现。
- 机械信号在"轨迹干净、错误是注入的"条件下有效；对真实脏轨迹的鲁棒性未验证（这正是 skill 的强项，见 `docs/对比实验报告.md`）。
- 与 skill 的对比结论：**同一份规则清单，代码执行器确定性、零成本、零方差，但只覆盖枚举的信号；LLM 执行器覆盖更宽、对任意写法与真实噪声鲁棒，但有方差与成本。**
