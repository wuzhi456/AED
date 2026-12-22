#!/usr/bin/env python
"""生成"复杂写法注入"基准：正确代码改用本地 detector 正则不认识的语法（属性访问/query/agg），
再植入数据分析错误。用于对比"本地 detector（机械信号，会失手）" vs "skill（LLM，理解语义，能检出）"。

复用合成基准 sales 画像（schema + profile），只改代码 + 注入错误 + 标签。
输出：benchmark/hard_variants/trajectories/*.json + benchmark/hard_variants/labels.json
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "benchmark", "hard_variants", "trajectories")
LABELS = os.path.join(ROOT, "benchmark", "hard_variants", "labels.json")

# 从 sales_schema 拿 sales.csv 的 schema + profile
T1 = json.load(open(os.path.join(ROOT, "benchmark", "sales_schema.json"), encoding="utf-8"))
SCHEMA = T1["schema"]
PROFILE = T1["profile"]
DF_COLS = [c["name"] for c in SCHEMA]
DF_DTYPES = {c["name"]: c["dtype"] for c in SCHEMA}

DF_SNAP = {"kind": "dataframe", "rows": 800, "columns": DF_COLS, "dtypes": DF_DTYPES, "head": []}

def make_traj(tid, question, code, answer_value, answer_text, error_type, rule_id, mutation_id, runtime_error=None):
    steps = [{
        "step_id": "s001", "index": 1, "type": "code", "role": "assistant", "content": "Analyze sales.csv",
        "code": {"language": "python", "source": code,
                 "statement_spans": [{"stmt_index": i, "start_line": i + 1, "end_line": i + 1} for i in range(len(code.split("\n")))]},
        "tool": None,
        "observation": {"stdout": ("" if runtime_error else str(answer_value)), "stderr": "",
                        "result": None, "exit_code": (1 if runtime_error else 0), "output_paired": True},
        "linked_dataset_ids": ["ds1"], "parent_step_id": None, "source_span": None, "raw": {},
        "snapshots": [
            {"stmt_idx": 0, "vars": {"df": DF_SNAP}},
            {"stmt_idx": len(code.split("\n")) - 1, "vars": {"ans": {"kind": "scalar", "type": "number", "value": answer_value}}},
        ],
        "runtime_error": runtime_error,
    }]
    ans = {"text": answer_text, "value": (None if runtime_error else answer_value), "unit": None, "source_step_id": "s001"}
    return {
        "ir_version": "1.0", "trajectory_id": tid,
        "source": {"format": "injected", "adapter": "inject.build_trajectory", "adapter_version": "0.2.0",
                   "raw_uri": None, "sha256": None, "captured_at": None},
        "task": {"question": question, "answer_type": "number", "dataset_ids": [], "constraints": []},
        "datasets": [{"dataset_id": "ds1", "name": "sales.csv", "uri": None, "sha256": None,
                      "resolution": "explicit", "schema": SCHEMA, "profile": PROFILE}],
        "steps": steps, "answer": ans,
        "execution": {"mode": "full", "environment": {"python": "3.12"}, "seeds": {"demo": 0}, "duration_ms": None},
        "metadata": {"tags": ["hard_variant", "injected"], "task_id": tid, "mutation": mutation_id},
    }

# (tid, question, code, answer_value, answer_text, error_type, rule_id, mutation_id, runtime_error)
VARIANTS = [
    # 1. 选错列：属性访问 df.profit（本地 COL_REF 只认 ['col']，失手）
    ("hv_FIELD_001", "What is the total revenue in the North region?",
     "df = pd.read_csv('sales.csv')\nnorth = df[df.region == 'North']\nans = north.profit.sum()\nprint(ans)",
     None, "", "FIELD_UNKNOWN_COLUMN", "R-FIELD-001", "FIELD_001",
     {"type": "AttributeError", "message": "'DataFrame' object has no attribute 'profit'"}),

    # 2. ID 当度量：属性访问 df.order_id.sum()（本地 COL_OP 只认 ['col'].sum()，失手）
    ("hv_FIELD_004", "What is the total revenue?",
     "df = pd.read_csv('sales.csv')\nans = df.order_id.sum()\nprint(ans)",
     320400, "答案：320400", "FIELD_ID_AS_MEASURE", "R-FIELD-004", "FIELD_004", None),

    # 3. 大小写过滤：query() 写法（本地 FILTER_EQ 只认括号过滤，失手）
    ("hv_FILTER_003", "What is the total revenue in the North region?",
     "df = pd.read_csv('sales.csv')\nnorth = df.query(\"region == 'north'\")\nans = north.revenue.sum()\nprint(ans)",
     0.0, "The total revenue in the North region is 0.00.", "FILTER_CASE_SPACE_MISMATCH", "R-FILTER-003", "FILTER_003", None),

    # 4. 未去重计数：agg({'id':'count'})（本地只认 .count()/nunique()，失手）
    ("hv_AGG_001", "How many distinct customers made an order in 2025?",
     "df = pd.read_csv('sales.csv')\nd2025 = df[df.year == 2025]\nans = d2025.agg({'customer_id': 'count'})\nprint(ans)",
     449, "There are 449 distinct customers.", "AGG_COUNT_NOT_DISTINCT", "R-AGG-001", "AGG_001", None),

    # 5. 均值再平均：agg 链 .agg({'revenue':'mean'}).mean()（本地只认 .mean().mean()，失手）
    ("hv_AGG_003", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = df.groupby('region').agg({'revenue': 'mean'}).mean()\nprint(ans)",
     609.07, "The average revenue per order is 609.07.", "AGG_MEAN_OF_MEANS", "R-AGG-003", "AGG_003", None),

    # 6. 不可加求和：属性访问 df.conversion_rate.sum()（本地 COL_OP 失手）
    ("hv_AGG_004", "What is the average conversion rate across all campaigns?",
     "df = pd.read_csv('sales.csv')\nans = df.conversion_rate.sum()\nprint(ans)",
     312.986, "The average conversion rate is 312.986.", "AGG_NON_ADDITIVE_SUM", "R-AGG-004", "AGG_004", None),

    # 7. 函数不符：属性访问 df.revenue.sum()（本地 .sum() 正则失手）
    ("hv_AGG_006", "What is the average revenue per order?",
     "df = pd.read_csv('sales.csv')\nans = df.revenue.sum()\nprint(ans)",
     480002.38, "The average revenue per order is 480,002.38.", "AGG_WRONG_FUNCTION", "R-AGG-006", "AGG_006", None),

    # 8. 分母口径：属性访问 total_all = df.revenue.sum()（本地 ASSIGN_SUM_DF 只认 df['col'].sum()，失手）
    ("hv_METRIC_001", "In the North region, what percentage of revenue comes from Electronics?",
     "df = pd.read_csv('sales.csv')\nnorth = df[df.region == 'North']\nnorth_elec = north[north.category == 'Electronics']\nelec_total = north_elec.revenue.sum()\ntotal_all = df.revenue.sum()\nans = elec_total / total_all\nprint(ans)",
     0.0411, "Electronics accounts for 4.11% of North revenue.", "METRIC_DENOMINATOR", "R-METRIC-001", "METRIC_001", None),

    # 9. 增长率分母：属性访问变量（本地 (new-old)/new 正则需匹配 r2025，但属性访问让本地失手）
    ("hv_METRIC_003", "What is the growth rate of revenue from 2024 to 2025?",
     "df = pd.read_csv('sales.csv')\nr2024 = df[df.year == 2024].revenue.sum()\nr2025 = df[df.year == 2025].revenue.sum()\nans = (r2025 - r2024) / r2025\nprint(ans)",
     0.258, "The growth rate is 0.258.", "METRIC_GROWTH_DENOMINATOR", "R-METRIC-003", "METRIC_003", None),

    # 10. 数值字符串：属性访问 df.quantity.mean()（本地 COL_OP 失手，认不出 quantity 是 object）
    ("hv_TYPE_001", "What is the total quantity of items sold?",
     "df = pd.read_csv('sales.csv')\nans = df.quantity.sum()\nprint(ans)",
     3907008, "The total quantity is 3907008.", "TYPE_NUMERIC_AS_STRING", "R-TYPE-001", "TYPE_001", None),
]

os.makedirs(OUT_DIR, exist_ok=True)
labels = {}
for tid, q, code, av, at, et, rid, mid, re_ in VARIANTS:
    t = make_traj(tid, q, code, av, at, et, rid, mid, re_)
    json.dump(t, open(os.path.join(OUT_DIR, tid + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    labels[tid] = [{"error_type": et, "rule_id": rid, "mutation_id": mid, "step_id": "s001"}]
    print(f"生成 {tid} ({et})")

json.dump(labels, open(LABELS, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"\n共 {len(VARIANTS)} 条，标签写入 {LABELS}")
