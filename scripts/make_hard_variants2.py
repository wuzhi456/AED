#!/usr/bin/env python
"""生成"未枚举写法"注入基准（wave 2）：把 wave 1 的同类错误，改用零模型 detector
**没有硬编码的 pandas 写法**再写一遍（.isin()/.agg('sum')/pivot_table/.loc[:,'col']/.div() 等）。

目的：量化零模型 detector 的覆盖边界。它的每条规则靠正则枚举有限种写法（见 signals.py），
遇到未枚举的等价写法就失手；而 skill（LLM 执行同一份 22 条规则）靠语义理解，写法任意都认。

预期：本地 detector 在 wave 2 上召回大幅下降（证明"枚举信号 vs 语义理解"的分界）；
      skill 仍能全命中（证明 LLM 升级的不可替代价值）。

复用 sales 画像（schema + profile），只改代码 + 注入错误 + 标签。
输出：benchmark/hard_variants2/trajectories/*.json + benchmark/hard_variants2/labels.json
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "benchmark", "hard_variants2", "trajectories")
LABELS = os.path.join(ROOT, "benchmark", "hard_variants2", "labels.json")

T1 = json.load(open(os.path.join(ROOT, "benchmark", "sales_schema.json"), encoding="utf-8"))
SCHEMA = T1["schema"]
PROFILE = T1["profile"]
DF_COLS = [c["name"] for c in SCHEMA]
DF_DTYPES = {c["name"]: c["dtype"] for c in SCHEMA}
DF_SNAP = {"kind": "dataframe", "rows": 800, "columns": DF_COLS, "dtypes": DF_DTYPES, "head": []}


def make_traj(tid, question, code, answer_value, answer_text, error_type, rule_id, mutation_id):
    steps = [{
        "step_id": "s001", "index": 1, "type": "code", "role": "assistant", "content": "Analyze sales.csv",
        "code": {"language": "python", "source": code,
                 "statement_spans": [{"stmt_index": i, "start_line": i + 1, "end_line": i + 1} for i in range(len(code.split("\n")))]},
        "tool": None,
        "observation": {"stdout": str(answer_value), "stderr": "", "result": None,
                        "exit_code": 0, "output_paired": True},
        "linked_dataset_ids": ["ds1"], "parent_step_id": None, "source_span": None, "raw": {},
        "snapshots": [
            {"stmt_idx": 0, "vars": {"df": DF_SNAP}},
            {"stmt_idx": len(code.split("\n")) - 1, "vars": {"ans": {"kind": "scalar", "type": "number", "value": answer_value}}},
        ],
        "runtime_error": None,
    }]
    ans = {"text": answer_text, "value": answer_value, "unit": None, "source_step_id": "s001"}
    return {
        "ir_version": "1.0", "trajectory_id": tid,
        "source": {"format": "injected", "adapter": "inject.build_trajectory", "adapter_version": "0.3.0",
                   "raw_uri": None, "sha256": None, "captured_at": None},
        "task": {"question": question, "answer_type": "number", "dataset_ids": [], "constraints": []},
        "datasets": [{"dataset_id": "ds1", "name": "sales.csv", "uri": None, "sha256": None,
                      "resolution": "explicit", "schema": SCHEMA, "profile": PROFILE}],
        "steps": steps, "answer": ans,
        "execution": {"mode": "full", "environment": {"python": "3.12"}, "seeds": {"demo": 0}, "duration_ms": None},
        "metadata": {"tags": ["hard_variant_v2", "injected"], "task_id": tid, "mutation": mutation_id},
    }


# (tid, question, code, answer_value, answer_text, error_type, rule_id, mutation_id)
VARIANTS = [
    # 1. 大小写过滤，用 .isin()（本地 FILTER_EQ 只认 ['col']=='x' / query()）
    ("w2_FILTER_003", "What is the total revenue in the North region?",
     "df = pd.read_csv('sales.csv')\nans = df[df.region.isin(['north'])].revenue.sum()\nprint(ans)",
     0.0, "The total revenue in the North region is 0.00.", "FILTER_CASE_SPACE_MISMATCH", "R-FILTER-003", "FILTER_003"),
    # 2. 不可加求和，用 .agg('sum')（本地 AGG_OP 只认 agg({'col':'func'})）
    ("w2_AGG_004", "What is the average conversion rate across all campaigns?",
     "df = pd.read_csv('sales.csv')\nans = df.conversion_rate.agg('sum')\nprint(ans)",
     312.986, "The average conversion rate is 312.986.", "AGG_NON_ADDITIVE_SUM", "R-AGG-004", "AGG_004"),
    # 3. 函数不符，用 .agg('sum')（本地 R-AGG-006 只搜 '.sum()' 字面量）
    ("w2_AGG_006", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = df.revenue.agg('sum')\nprint(ans)",
     480002.38, "The average revenue per order is 480,002.38.", "AGG_WRONG_FUNCTION", "R-AGG-006", "AGG_006"),
    # 4. ID 当度量，用 pivot_table（本地 COL_OP 不认 pivot_table）
    ("w2_FIELD_004", "What is the total revenue?",
     "df = pd.read_csv('sales.csv')\nans = df.pivot_table(index='region', values='order_id', aggfunc='sum').sum().sum()\nprint(ans)",
     320400, "答案：320400", "FIELD_ID_AS_MEASURE", "R-FIELD-004", "FIELD_004"),
    # 5. 未去重计数，用 .value_counts().sum()（本地 AGG-001 只认 .count()）
    ("w2_AGG_001", "How many distinct customers made an order in 2025?",
     "df = pd.read_csv('sales.csv')\nd2025 = df[df.year == 2025]\nans = d2025.customer_id.value_counts().sum()\nprint(ans)",
     800, "There are 449 distinct customers.", "AGG_COUNT_NOT_DISTINCT", "R-AGG-001", "AGG_001"),
    # 6. 增长率分母，用 .div()（本地 R-METRIC-003 只认 (a-b)/a）
    ("w2_METRIC_003", "What is the growth rate of revenue from 2024 to 2025?",
     "df = pd.read_csv('sales.csv')\nr2024 = df[df.year == 2024].revenue.sum()\nr2025 = df[df.year == 2025].revenue.sum()\nans = (r2025 - r2024).div(r2025)\nprint(ans)",
     0.258, "The growth rate is 0.258.", "METRIC_GROWTH_DENOMINATOR", "R-METRIC-003", "METRIC_003"),
    # 7. 分母口径，用 .aggregate('sum')（本地 R-METRIC-001 只认 df.col.sum() / df['col'].sum()）
    ("w2_METRIC_001", "In the North region, what percentage of revenue comes from Electronics?",
     "df = pd.read_csv('sales.csv')\nnorth = df[df.region == 'North']\nnorth_elec = north[north.category == 'Electronics']\nelec_total = north_elec.revenue.sum()\ntotal_all = df.revenue.aggregate('sum')\nans = elec_total / total_all\nprint(ans)",
     0.0411, "Electronics accounts for 4.11% of North revenue.", "METRIC_DENOMINATOR", "R-METRIC-001", "METRIC_001"),
    # 8. 数值字符串，用 .loc[:, 'col']（本地 BRACKET_COL 不认 loc 全列选择）
    ("w2_TYPE_001", "What is the total quantity of items sold?",
     "df = pd.read_csv('sales.csv')\nans = df.loc[:, 'quantity'].sum()\nprint(ans)",
     3907008, "The total quantity is 3907008.", "TYPE_NUMERIC_AS_STRING", "R-TYPE-001", "TYPE_001"),

    # ---- wave2 扩充：每类再补未枚举写法 ----
    # FILTER_003 大小写：属性布尔掩码 / isin 不同列
    ("w2_FILTER_003b", "What is the total revenue in the North region?",
     "df = pd.read_csv('sales.csv')\nnorth = df.loc[df.region == 'north']\nans = north.revenue.sum()\nprint(ans)",
     0.0, "The total revenue in the North region is 0.00.", "FILTER_CASE_SPACE_MISMATCH", "R-FILTER-003", "FILTER_003"),
    ("w2_FILTER_003c", "What is the total revenue for completed orders?",
     "df = pd.read_csv('sales.csv')\nsub = df[df.status.isin(['completed'])]\nans = sub.revenue.sum()\nprint(ans)",
     0.0, "The total revenue for completed orders is 0.00.", "FILTER_CASE_SPACE_MISMATCH", "R-FILTER-003", "FILTER_003"),
    # AGG_004 不可加求和：loc 全列 / sum(axis=0)
    ("w2_AGG_004b", "What is the average conversion rate across all campaigns?",
     "df = pd.read_csv('sales.csv')\nans = df.loc[:, 'conversion_rate'].agg('sum')\nprint(ans)",
     312.986, "The average conversion rate is 312.986.", "AGG_NON_ADDITIVE_SUM", "R-AGG-004", "AGG_004"),
    ("w2_AGG_004c", "What is the average conversion rate across all campaigns?",
     "df = pd.read_csv('sales.csv')\nans = df['conversion_rate'].sum(axis=0)\nprint(ans)",
     312.986, "The average conversion rate is 312.986.", "AGG_NON_ADDITIVE_SUM", "R-AGG-004", "AGG_004"),
    # AGG_006 函数不符：aggregate / np.sum
    ("w2_AGG_006b", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = df.revenue.aggregate('sum')\nprint(ans)",
     480002.38, "The average revenue per order is 480,002.38.", "AGG_WRONG_FUNCTION", "R-AGG-006", "AGG_006"),
    ("w2_AGG_006c", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = np.sum(df.revenue)\nprint(ans)",
     480002.38, "The average revenue per order is 480,002.38.", "AGG_WRONG_FUNCTION", "R-AGG-006", "AGG_006"),
    # FIELD_004 ID 当度量：loc 全列 / np.sum
    ("w2_FIELD_004b", "What is the total revenue?",
     "df = pd.read_csv('sales.csv')\nans = df.loc[:, 'order_id'].sum()\nprint(ans)",
     320400, "答案：320400", "FIELD_ID_AS_MEASURE", "R-FIELD-004", "FIELD_004"),
    ("w2_FIELD_004c", "What is the total revenue?",
     "df = pd.read_csv('sales.csv')\nans = np.sum(df.order_id)\nprint(ans)",
     320400, "答案：320400", "FIELD_ID_AS_MEASURE", "R-FIELD-004", "FIELD_004"),
    # AGG_001 未去重计数：shape[0] / len
    ("w2_AGG_001b", "How many distinct customers made an order in 2025?",
     "df = pd.read_csv('sales.csv')\nd2025 = df[df.year == 2025]\nans = d2025.shape[0]\nprint(ans)",
     800, "There are 449 distinct customers.", "AGG_COUNT_NOT_DISTINCT", "R-AGG-001", "AGG_001"),
    ("w2_AGG_001c", "How many distinct customers made an order in 2025?",
     "df = pd.read_csv('sales.csv')\nd2025 = df[df.year == 2025]\nans = len(d2025)\nprint(ans)",
     800, "There are 449 distinct customers.", "AGG_COUNT_NOT_DISTINCT", "R-AGG-001", "AGG_001"),
    # METRIC_003 增长率分母：truediv / 乘倒数
    ("w2_METRIC_003b", "What is the growth rate of revenue from 2024 to 2025?",
     "df = pd.read_csv('sales.csv')\nr2024 = df[df.year == 2024].revenue.sum()\nr2025 = df[df.year == 2025].revenue.sum()\nans = (r2025 - r2024).truediv(r2025)\nprint(ans)",
     0.258, "The growth rate is 0.258.", "METRIC_GROWTH_DENOMINATOR", "R-METRIC-003", "METRIC_003"),
    ("w2_METRIC_003c", "What is the growth rate of revenue from 2024 to 2025?",
     "df = pd.read_csv('sales.csv')\nr2024 = df[df.year == 2024].revenue.sum()\nr2025 = df[df.year == 2025].revenue.sum()\nans = (r2025 - r2024) * (1.0 / r2025)\nprint(ans)",
     0.258, "The growth rate is 0.258.", "METRIC_GROWTH_DENOMINATOR", "R-METRIC-003", "METRIC_003"),
    # METRIC_001 分母口径：sum(axis=0) / np.sum
    ("w2_METRIC_001b", "In the North region, what percentage of revenue comes from Electronics?",
     "df = pd.read_csv('sales.csv')\nnorth = df[df.region == 'North']\nnorth_elec = north[north.category == 'Electronics']\nelec_total = north_elec.revenue.sum()\ntotal_all = df.revenue.sum(axis=0)\nans = elec_total / total_all\nprint(ans)",
     0.0411, "Electronics accounts for 4.11% of North revenue.", "METRIC_DENOMINATOR", "R-METRIC-001", "METRIC_001"),
    ("w2_METRIC_001c", "In the North region, what percentage of revenue comes from Electronics?",
     "df = pd.read_csv('sales.csv')\nnorth = df[df.region == 'North']\nnorth_elec = north[north.category == 'Electronics']\nelec_total = north_elec.revenue.sum()\ntotal_all = np.sum(df.revenue)\nans = elec_total / total_all\nprint(ans)",
     0.0411, "Electronics accounts for 4.11% of North revenue.", "METRIC_DENOMINATOR", "R-METRIC-001", "METRIC_001"),
    # TYPE_001 数值字符串：双括号 / agg('sum')
    ("w2_TYPE_001b", "What is the total quantity of items sold?",
     "df = pd.read_csv('sales.csv')\nans = df[['quantity']].sum()\nprint(ans)",
     3907008, "The total quantity is 3907008.", "TYPE_NUMERIC_AS_STRING", "R-TYPE-001", "TYPE_001"),
    ("w2_TYPE_001c", "What is the total quantity of items sold?",
     "df = pd.read_csv('sales.csv')\nans = df.quantity.agg('sum')\nprint(ans)",
     3907008, "The total quantity is 3907008.", "TYPE_NUMERIC_AS_STRING", "R-TYPE-001", "TYPE_001"),
    # AGG_003 均值再平均：agg('mean') 链（避开 .mean().mean() 字面量）
    ("w2_AGG_003a", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = df.groupby('region')['revenue'].agg('mean').agg('mean')\nprint(ans)",
     609.07, "The average revenue per order is 609.07.", "AGG_MEAN_OF_MEANS", "R-AGG-003", "AGG_003"),
    ("w2_AGG_003b", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = df.groupby('category')['revenue'].agg('mean').agg('mean')\nprint(ans)",
     609.07, "The average revenue per order is 609.07.", "AGG_MEAN_OF_MEANS", "R-AGG-003", "AGG_003"),
    ("w2_AGG_003c", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = df.groupby('segment')['revenue'].aggregate('mean').aggregate('mean')\nprint(ans)",
     609.07, "The average revenue per order is 609.07.", "AGG_MEAN_OF_MEANS", "R-AGG-003", "AGG_003"),
]

os.makedirs(OUT_DIR, exist_ok=True)
labels = {}
for tid, q, code, av, at, et, rid, mid in VARIANTS:
    t = make_traj(tid, q, code, av, at, et, rid, mid)
    json.dump(t, open(os.path.join(OUT_DIR, tid + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    labels[tid] = [{"error_type": et, "rule_id": rid, "mutation_id": mid, "step_id": "s001"}]
    print(f"生成 {tid} ({et})")

json.dump(labels, open(LABELS, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"\n共 {len(VARIANTS)} 条，标签写入 {LABELS}")
