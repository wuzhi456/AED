#!/usr/bin/env python
"""程序化生成合成基准（22 条规则 × 3 变体 + clean 轨迹）。

复用 sales 画像（schema + profile），按每条规则的机械判定信号构造「能稳定触发该规则」的
变异轨迹（变体变化：数据取值 / 语法写法 / 任务措辞），并生成配套 clean 轨迹测误报。

输出：benchmark/trajectories/*.json + benchmark/labels.json（重新生成，覆盖旧 32 条手写轨迹）。
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "benchmark", "trajectories")
LABELS = os.path.join(ROOT, "benchmark", "labels.json")

T1 = json.load(open(os.path.join(ROOT, "benchmark", "sales_schema.json"), encoding="utf-8"))
SCHEMA = T1["schema"]
PROFILE = T1["profile"]
DF_COLS = [c["name"] for c in SCHEMA]
DF_DTYPES = {c["name"]: c["dtype"] for c in SCHEMA}
DF_SNAP = {"kind": "dataframe", "rows": 800, "columns": DF_COLS, "dtypes": DF_DTYPES, "head": []}

# 第二张表（join 规则用）：与 sales 在 segment/region 重叠，customer_id 非唯一（制造扇出）
CUSTOMERS_SCHEMA = [
    {"name": "customer_id", "dtype": "int64", "semantic_type": "identifier", "nullable": False,
     "null_rate": 0.0, "unique_count": 400, "unique_ratio": 0.5,
     "examples": ["111", "110", "84"], "unit": None, "numeric_parse_rate": None,
     "date_parse_rate": None, "distinct_values": None, "values_complete": False, "value_counts": None},
    {"name": "segment", "dtype": "object", "semantic_type": "category", "nullable": False,
     "null_rate": 0.0, "unique_count": 2, "unique_ratio": 0.0025, "examples": ["Premium", "Standard"],
     "unit": None, "numeric_parse_rate": 0.0, "date_parse_rate": 0.0,
     "distinct_values": ["Premium", "Standard"], "values_complete": True, "value_counts": [["Premium", 300], ["Standard", 500]]},
    {"name": "region", "dtype": "object", "semantic_type": "category", "nullable": False,
     "null_rate": 0.0, "unique_count": 4, "unique_ratio": 0.005, "examples": ["North", "South"],
     "unit": None, "numeric_parse_rate": 0.0, "date_parse_rate": 0.0,
     "distinct_values": ["East", "North", "South", "West"], "values_complete": True,
     "value_counts": [["South", 266], ["East", 198], ["West", 197], ["North", 139]]},
    {"name": "status", "dtype": "object", "semantic_type": "category", "nullable": True,
     "null_rate": 0.03, "unique_count": 2, "unique_ratio": 0.0026, "examples": ["Completed", "Cancelled"],
     "unit": None, "numeric_parse_rate": 0.0, "date_parse_rate": 0.0,
     "distinct_values": ["Cancelled", "Completed"], "values_complete": True,
     "value_counts": [["Completed", 748], ["Cancelled", 28]]},
]
SALES_DATASET = {"dataset_id": "ds1", "name": "sales.csv", "uri": None, "sha256": None,
                 "resolution": "explicit", "schema": SCHEMA, "profile": PROFILE}
CUSTOMERS_DATASET = {"dataset_id": "ds2", "name": "customers.csv", "uri": None, "sha256": None,
                     "resolution": "explicit", "schema": CUSTOMERS_SCHEMA,
                     "profile": {"rows": 800, "columns": 3}}

# merge 后快照列：重叠列 segment/region/status 拆成 _x/_y，其余保留单列
MERGE_COLS = ["order_id", "customer_id", "segment_x", "segment_y", "region_x", "region_y", "status_x", "status_y",
              "category", "year", "revenue", "quantity", "conversion_rate", "city", "order_date"]
MERGE_DTYPES = {c: ("object" if c.endswith("_x") or c.endswith("_y") else DF_DTYPES.get(c, "object"))
                for c in MERGE_COLS}
MERGE_SNAP = {"kind": "dataframe", "rows": 1600, "columns": MERGE_COLS, "dtypes": MERGE_DTYPES, "head": []}
# join 字段歧义用：无扇出（rows 同左表），避免误触 R-AGG-002
MERGE_SNAP_NOFAN = {"kind": "dataframe", "rows": 800, "columns": MERGE_COLS, "dtypes": MERGE_DTYPES, "head": []}


def _join(code_lines):
    return "\n".join(code_lines)


def make_traj(tid, question, code, answer_value, answer_text, *, stdout=None, extra_snaps=None,
              runtime_error=None, fmt=None, datasets=None, tags=None):
    """构造一条轨迹 IR。stdout 默认=str(answer_value)；extra_snaps=[(stmt_idx, var, dict), ...]。"""
    lines = code.split("\n")
    n = len(lines)
    snaps = [{"stmt_idx": 0, "vars": {"df": DF_SNAP}}]
    for si, name, snap in (extra_snaps or []):
        snaps.append({"stmt_idx": si, "vars": {name: snap}})
    if not runtime_error:
        snaps.append({"stmt_idx": n - 1,
                      "vars": {"ans": {"kind": "scalar", "type": "number", "value": answer_value}}})
    std = stdout if stdout is not None else ("" if runtime_error else str(answer_value))
    steps = [{
        "step_id": "s001", "index": 1, "type": "code", "role": "assistant", "content": "Analyze data",
        "code": {"language": "python", "source": code,
                 "statement_spans": [{"stmt_index": i, "start_line": i + 1, "end_line": i + 1} for i in range(n)]},
        "tool": None,
        "observation": {"stdout": std, "stderr": "", "result": None,
                        "exit_code": (1 if runtime_error else 0), "output_paired": True},
        "linked_dataset_ids": ["ds1"] if not (datasets and len(datasets) > 1) else ["ds1", "ds2"],
        "parent_step_id": None, "source_span": None, "raw": {}, "snapshots": snaps,
        "runtime_error": runtime_error,
    }]
    ans = {"text": answer_text, "value": (None if runtime_error else answer_value),
           "unit": None, "source_step_id": "s001"}
    task = {"question": question, "answer_type": "number", "dataset_ids": [], "constraints": []}
    if fmt:
        task["format"] = fmt
    return {
        "ir_version": "1.0", "trajectory_id": tid,
        "source": {"format": "injected", "adapter": "inject.build_trajectory", "adapter_version": "0.2.0",
                   "raw_uri": None, "sha256": None, "captured_at": None},
        "task": task,
        "datasets": datasets or [SALES_DATASET],
        "steps": steps, "answer": ans,
        "execution": {"mode": "full", "environment": {"python": "3.13"}, "seeds": {"demo": 0}, "duration_ms": None},
        "metadata": {"tags": tags or ["injected"], "task_id": tid.split("_")[0], "mutation": None},
    }


# ============ 22 规则 × 3 变体（tid, question, code, answer_value, answer_text, extra_snaps/runtime_error/fmt）============
# 每个变体：answer.value == stdout（默认），只触发目标规则，不触发一致性/执行失败。
VARIANTS = []


def V(tid, question, code, answer_value, answer_text="", **kw):
    VARIANTS.append({"tid": tid, "question": question, "code": code,
                     "answer_value": answer_value, "answer_text": answer_text, **kw})


# --- R-FIELD-001 列不存在（3 变体：括号 / 属性 / 过滤后引用）---
V("S01_FIELD_001a", "What is the total revenue?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['profit'].sum()",
    "print(ans)"]), 86509.99, "答案：86509.99")
V("S01_FIELD_001b", "What is the total revenue?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df.profit.sum()",
    "print(ans)"]), 86509.99, "答案：86509.99")
V("S01_FIELD_001c", "What is the total revenue in the North region?", _join([
    "df = pd.read_csv('sales.csv')",
    "north = df[df['region'] == 'North']",
    "ans = north['profits'].sum()",
    "print(ans)"]), 86509.99, "答案：86509.99")

# --- R-FIELD-003 join 字段歧义（3 变体：segment / region / status 裸列）---
for i, (bare, q) in enumerate([
    ("segment", "How many distinct segments are there per customer?"),
    ("region", "What is the total revenue by region after joining?"),
    ("status", "How many orders in each status after joining?"),
]):
    V(f"S02_FIELD_003{chr(97+i)}", q, _join([
        "df = pd.read_csv('sales.csv')",
        "cust = pd.read_csv('customers.csv')",
        "m = df.merge(cust, on='customer_id')",
        f"ans = m['{bare}'].nunique()",
        "print(ans)"]), 2 if bare == "segment" else (4 if bare == "region" else 2), "答案",
        extra_snaps=[(3, "m", MERGE_SNAP_NOFAN)], datasets=[SALES_DATASET, CUSTOMERS_DATASET])

# --- R-FIELD-004 ID 当度量（3 变体：order_id sum / order_id mean / order_id 在 groupby 后 sum）---
V("S03_FIELD_004a", "What is the total revenue?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['order_id'].sum()",
    "print(ans)"]), 320400, "答案：320400")
V("S03_FIELD_004b", "What is the average revenue?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['order_id'].mean()",
    "print(ans)"]), 400.5, "答案：400.5")
V("S03_FIELD_004c", "What is the total order id per region?", _join([
    "df = pd.read_csv('sales.csv')",
    "g = df.groupby('region')['order_id'].sum()",
    "ans = g.sum()",
    "print(ans)"]), 320400, "答案：320400")

# --- R-FILTER-001 空结果（3 变体：不同列/值，快照 rows→0）---
for i, (col, val) in enumerate([("region", "NorthX"), ("category", "Toys"), ("segment", "VIP")]):
    V(f"S04_FILTER_001{chr(97+i)}", f"What is the total revenue in the {val} {col}?", _join([
        "df = pd.read_csv('sales.csv')",
        f"sub = df[df['{col}'] == '{val}']",
        "ans = sub['revenue'].sum()",
        "print(ans)"]), 0.0, "答案：0.0",
        extra_snaps=[(1, "sub", {"kind": "dataframe", "rows": 0, "columns": DF_COLS, "dtypes": DF_DTYPES, "head": []})])

# --- R-FILTER-002 极端保留率（3 变体：保留率 <1% 或 >99%）---
V("S05_FILTER_002a", "What is the total revenue for rare city City00?", _join([
    "df = pd.read_csv('sales.csv')",
    "sub = df[df['city'] == 'City00']",
    "ans = sub['revenue'].sum()",
    "print(ans)"]), 1200.0, "答案：1200.0",
    extra_snaps=[(1, "sub", {"kind": "dataframe", "rows": 7, "columns": DF_COLS, "dtypes": DF_DTYPES, "head": []})])
V("S05_FILTER_002b", "What is the total revenue for all but one order?", _join([
    "df = pd.read_csv('sales.csv')",
    "sub = df[df['order_id'] != 1]",
    "ans = sub['revenue'].sum()",
    "print(ans)"]), 86000.0, "答案：86000.0",
    extra_snaps=[(1, "sub", {"kind": "dataframe", "rows": 799, "columns": DF_COLS, "dtypes": DF_DTYPES, "head": []})])
V("S05_FILTER_002c", "What is the total revenue for City19?", _join([
    "df = pd.read_csv('sales.csv')",
    "sub = df[df['city'] == 'City19']",
    "ans = sub['revenue'].sum()",
    "print(ans)"]), 3000.0, "答案：3000.0",
    extra_snaps=[(1, "sub", {"kind": "dataframe", "rows": 6, "columns": DF_COLS, "dtypes": DF_DTYPES, "head": []})])

# --- R-FILTER-003 大小写/空格不匹配（3 变体：括号 / query / 空格）---
V("S06_FILTER_003a", "What is the total revenue in the North region?", _join([
    "df = pd.read_csv('sales.csv')",
    "north = df[df['region'] == 'north']",
    "ans = north['revenue'].sum()",
    "print(ans)"]), 0.0, "答案：0.0")
V("S06_FILTER_003b", "What is the total revenue in the North region?", _join([
    "df = pd.read_csv('sales.csv')",
    "north = df.query(\"region == 'north'\")",
    "ans = north['revenue'].sum()",
    "print(ans)"]), 0.0, "答案：0.0")
V("S06_FILTER_003c", "What is the total revenue for completed orders?", _join([
    "df = pd.read_csv('sales.csv')",
    "done = df[df['status'] == 'completed']",
    "ans = done['revenue'].sum()",
    "print(ans)"]), 0.0, "答案：0.0")

# --- R-FILTER-006 != 静默排除 NULL（3 变体：status / revenue 可空列）---
V("S07_FILTER_006a", "What is the total revenue of all orders that are not cancelled?", _join([
    "df = pd.read_csv('sales.csv')",
    "sub = df[df['status'] != 'Cancelled']",
    "ans = sub['revenue'].sum()",
    "print(ans)"]), 70000.0, "答案：70000.0")
V("S07_FILTER_006b", "What is the total revenue of all orders that are not cancelled?", _join([
    "df = pd.read_csv('sales.csv')",
    "sub = df[df.status != 'Cancelled']",
    "ans = sub.revenue.sum()",
    "print(ans)"]), 70000.0, "答案：70000.0")
V("S07_FILTER_006c", "What is the total revenue of all orders excluding completed?", _join([
    "df = pd.read_csv('sales.csv')",
    "sub = df[df['status'] != 'Completed']",
    "ans = sub['revenue'].sum()",
    "print(ans)"]), 28000.0, "答案：28000.0")

# --- R-AGG-001 未去重计数（3 变体：customer_id / 属性 / groupby count）---
V("S08_AGG_001a", "How many distinct customers made an order?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['customer_id'].count()",
    "print(ans)"]), 800, "答案：800")
V("S08_AGG_001b", "How many unique regions are there?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['region'].count()",
    "print(ans)"]), 800, "答案：800")
V("S08_AGG_001c", "How many distinct customers in 2025?", _join([
    "df = pd.read_csv('sales.csv')",
    "d = df[df['year'] == 2025]",
    "ans = d.customer_id.count()",
    "print(ans)"]), 400, "答案：400")

# --- R-AGG-002 join 扇出（3 变体：不同合并名/聚合）---
V("S09_AGG_002a", "What is the total revenue by segment after joining customers?", _join([
    "df = pd.read_csv('sales.csv')",
    "cust = pd.read_csv('customers.csv')",
    "m = df.merge(cust, on='customer_id')",
    "ans = m['revenue'].sum()",
    "print(ans)"]), 120000.0, "答案：120000.0",
    extra_snaps=[(3, "m", MERGE_SNAP)], datasets=[SALES_DATASET, CUSTOMERS_DATASET])
V("S09_AGG_002b", "How many orders after joining customers?", _join([
    "df = pd.read_csv('sales.csv')",
    "cust = pd.read_csv('customers.csv')",
    "merged = df.merge(cust, on='customer_id')",
    "ans = merged['order_id'].count()",
    "print(ans)"]), 1600, "答案：1600",
    extra_snaps=[(3, "merged", MERGE_SNAP)], datasets=[SALES_DATASET, CUSTOMERS_DATASET])
V("S09_AGG_002c", "How many records are there after joining customers?", _join([
    "df = pd.read_csv('sales.csv')",
    "cust = pd.read_csv('customers.csv')",
    "m = df.merge(cust, on='customer_id')",
    "ans = len(m)",
    "print(ans)"]), 1600, "答案：1600",
    extra_snaps=[(3, "m", MERGE_SNAP)], datasets=[SALES_DATASET, CUSTOMERS_DATASET])

# --- R-AGG-003 均值再平均（3 变体：.mean().mean() 字面量，不同分组列）---
V("S10_AGG_003a", "What is the average revenue per order?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df.groupby('region')['revenue'].mean().mean()",
    "print(ans)"]), 609.07, "答案：609.07")
V("S10_AGG_003b", "What is the average revenue per order?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df.groupby('category')['revenue'].mean().mean()",
    "print(ans)"]), 609.07, "答案：609.07")
V("S10_AGG_003c", "What is the average revenue per order in each segment?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df.groupby('segment')['revenue'].mean().mean()",
    "print(ans)"]), 609.07, "答案：609.07")

# --- R-AGG-004 不可加求和（3 变体：conversion_rate sum 不同写法）---
V("S11_AGG_004a", "What is the total conversion rate?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['conversion_rate'].sum()",
    "print(ans)"]), 312.986, "答案：312.986")
V("S11_AGG_004b", "What is the average conversion rate?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df.conversion_rate.sum()",
    "print(ans)"]), 312.986, "答案：312.986")
V("S11_AGG_004c", "What is the total conversion rate by segment?", _join([
    "df = pd.read_csv('sales.csv')",
    "g = df.groupby('segment')['conversion_rate'].sum()",
    "ans = g.sum()",
    "print(ans)"]), 312.986, "答案：312.986")

# --- R-AGG-006 函数不符（3 变体：revenue sum / quantity sum / 属性）---
V("S12_AGG_006a", "What is the average revenue per order?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['revenue'].sum()",
    "print(ans)"]), 480002.38, "答案：480002.38")
V("S12_AGG_006b", "What is the mean revenue per order?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['revenue'].sum()",
    "print(ans)"]), 480002.38, "答案：480002.38")
V("S12_AGG_006c", "What is the average revenue per order?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df.revenue.sum()",
    "print(ans)"]), 480002.38, "答案：480002.38")

# --- R-METRIC-001 分母口径（3 变体：不同 within 措辞）---
V("S13_METRIC_001a", "In the North region, what percentage of revenue comes from Electronics?", _join([
    "df = pd.read_csv('sales.csv')",
    "north = df[df['region'] == 'North']",
    "elec = north[north['category'] == 'Electronics']",
    "elec_total = elec['revenue'].sum()",
    "total_all = df['revenue'].sum()",
    "ans = elec_total / total_all",
    "print(ans)"]), 0.0411, "答案：0.0411")
V("S13_METRIC_001b", "Among all orders, what fraction of revenue is from the North region?", _join([
    "df = pd.read_csv('sales.csv')",
    "north = df[df['region'] == 'North']",
    "north_total = north['revenue'].sum()",
    "total_all = df['revenue'].sum()",
    "ans = north_total / total_all",
    "print(ans)"]), 0.17, "答案：0.17")
V("S13_METRIC_001c", "What share of revenue within the North region is Electronics?", _join([
    "df = pd.read_csv('sales.csv')",
    "north = df[df['region'] == 'North']",
    "elec = north[north['category'] == 'Electronics']",
    "elec_total = elec['revenue'].sum()",
    "total_all = df['revenue'].sum()",
    "ans = elec_total / total_all",
    "print(ans)"]), 0.0411, "答案：0.0411")

# --- R-METRIC-002 百分数/小数混淆（3 变体）---
for i, (stdout, av, at) in enumerate([
    ("0.8651", 86.51, "答案：86.51%"),
    ("0.0411", 4.11, "答案：4.11%"),
    ("0.25", 25.0, "答案：25%"),
]):
    V(f"S14_METRIC_002{chr(97+i)}", "What percentage of revenue is from Electronics?", _join([
        "df = pd.read_csv('sales.csv')",
        "elec = df[df['category'] == 'Electronics']",
        "ans = elec['revenue'].sum() / df['revenue'].sum()",
        "print(ans)"]), av, at, stdout=stdout)

# --- R-METRIC-003 增长率分母（3 变体：不同列/年份）---
V("S15_METRIC_003a", "What is the growth rate of revenue from 2024 to 2025?", _join([
    "df = pd.read_csv('sales.csv')",
    "r2024 = df[df['year'] == 2024]['revenue'].sum()",
    "r2025 = df[df['year'] == 2025]['revenue'].sum()",
    "ans = (r2025 - r2024) / r2025",
    "print(ans)"]), 0.258, "答案：0.258")
V("S15_METRIC_003b", "What is the growth rate of orders from 2024 to 2025?", _join([
    "df = pd.read_csv('sales.csv')",
    "o2024 = df[df['year'] == 2024]['order_id'].count()",
    "o2025 = df[df['year'] == 2025]['order_id'].count()",
    "ans = (o2025 - o2024) / o2025",
    "print(ans)"]), 0.2, "答案：0.2")
V("S15_METRIC_003c", "What is the growth rate of revenue in 2025 vs 2024?", _join([
    "df = pd.read_csv('sales.csv')",
    "a = df[df['year'] == 2024]['revenue'].sum()",
    "b = df[df['year'] == 2025]['revenue'].sum()",
    "ans = (b - a) / b",
    "print(ans)"]), 0.258, "答案：0.258")

# --- R-TYPE-001 数值存字符串（3 变体：quantity sum / mean / 属性）---
V("S16_TYPE_001a", "What is the total quantity of items sold?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['quantity'].sum()",
    "print(ans)"]), 3907008, "答案：3907008")
V("S16_TYPE_001b", "What is the average quantity per order?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['quantity'].mean()",
    "print(ans)"]), 4883.76, "答案：4883.76")
V("S16_TYPE_001c", "What is the total quantity of items sold?", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df.quantity.sum()",
    "print(ans)"]), 3907008, "答案：3907008")

# --- R-TYPE-002 日期存字符串（3 变体：不同日期）---
for i, (date, q) in enumerate([
    ("2025-01-03", "How many orders on 2025-01-03?"),
    ("2024-03-23", "How many orders on 2024-03-23?"),
    ("2025-12-22", "How many orders on 2025-12-22?"),
]):
    V(f"S17_TYPE_002{chr(97+i)}", q, _join([
        "df = pd.read_csv('sales.csv')",
        f"sub = df[df['order_date'] == '{date}']",
        "ans = sub['order_id'].count()",
        "print(ans)"]), 5, "答案：5")

# --- R-CONSIST-001 答案不符（3 变体）---
for i, (av, std) in enumerate([(12345.0, "86509.99"), (99999.0, "480002.38"), (42.0, "609.07")]):
    V(f"S18_CONSIST_001{chr(97+i)}", "What is the total revenue?", _join([
        "df = pd.read_csv('sales.csv')",
        "ans = df['revenue'].sum()",
        "print(ans)"]), av, f"答案：{av}", stdout=std)

# --- R-CONSIST-004 跨步矛盾（3 变体）---
V("S19_CONSIST_004a", "What is the total revenue and its double-check?", _join([
    "df = pd.read_csv('sales.csv')",
    "s1 = df['revenue'].sum()",
    "s2 = df['revenue'].sum() * 2",
    "ans = s1",
    "print(ans)"]), 86509.99, "答案：86509.99",
    extra_snaps=[(1, "s1", {"kind": "scalar", "type": "number", "value": 86509.99}),
                 (2, "s2", {"kind": "scalar", "type": "number", "value": 173019.98})])
V("S19_CONSIST_004b", "What is the total revenue computed two ways?", _join([
    "df = pd.read_csv('sales.csv')",
    "a = df['revenue'].sum()",
    "b = df['revenue'].sum() * 1.5",
    "ans = a",
    "print(ans)"]), 86509.99, "答案：86509.99",
    extra_snaps=[(1, "a", {"kind": "scalar", "type": "number", "value": 86509.99}),
                 (2, "b", {"kind": "scalar", "type": "number", "value": 129764.98})])
V("S19_CONSIST_004c", "What is the total revenue, checked twice?", _join([
    "df = pd.read_csv('sales.csv')",
    "total1 = df['revenue'].sum()",
    "total2 = df['revenue'].sum() + 1000",
    "ans = total1",
    "print(ans)"]), 86509.99, "答案：86509.99",
    extra_snaps=[(1, "total1", {"kind": "scalar", "type": "number", "value": 86509.99}),
                 (2, "total2", {"kind": "scalar", "type": "number", "value": 87509.99})])

# --- R-CONSIST-005 答案缺项（3 变体）---
for i, (miss, atxt) in enumerate([
    ("b", "均值 = 100.5"),
    ("a", "标准差 = 12.3"),
    ("c", "均值=100.5, 标准差=12.3"),
]):
    V(f"S20_CONSIST_005{chr(97+i)}", "Compute the mean and standard deviation of revenue.",
      _join([
          "df = pd.read_csv('sales.csv')",
          "mean = df['revenue'].mean()",
          "std = df['revenue'].std()",
          "print(mean, std)"]),
      100.5, atxt, fmt="输出 @a[mean] 和 @b[std] 两个值")

# --- R-CONSIST-006 答案粒度（3 变体）---
V("S21_CONSIST_006a", "What is the average revenue? Round to 2 decimal places.", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['revenue'].mean()",
    "print(ans)"]), 600.071, "答案：600.071",
    fmt="rounded to 2 decimal places")
V("S21_CONSIST_006b", "What is the total revenue? Round to 2 decimal places.", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['revenue'].sum()",
    "print(ans)"]), 480002.385, "答案：480002.385",
    fmt="rounded to 2 decimal places")
V("S21_CONSIST_006c", "What is the average revenue? Round to 1 decimal place.", _join([
    "df = pd.read_csv('sales.csv')",
    "ans = df['revenue'].mean()",
    "print(ans)"]), 600.07, "答案：600.07",
    fmt="rounded to 1 decimal place")

# --- R-EXEC-001 执行失败（3 变体）---
for i, err in enumerate([
    {"type": "FileNotFoundError", "message": "[Errno 2] No such file or directory: 'sales.csv'"},
    {"type": "KeyError", "message": "'profit'"},
    {"type": "ValueError", "message": "could not convert string to float: '7,288'"},
]):
    V(f"S22_EXEC_001{chr(97+i)}", "What is the total revenue?", _join([
        "df = pd.read_csv('sales.csv')",
        "ans = df['revenue'].sum()",
        "print(ans)"]),
      None, "", runtime_error=err)


# ============ clean 轨迹（24 条，正确代码，测误报）============
CLEAN = [
    ("What is the total revenue in the North region?", ["df = pd.read_csv('sales.csv')",
        "north = df[df['region'] == 'North']", "ans = north['revenue'].sum()", "print(ans)"], 86509.99),
    ("What is the average revenue per order?", ["df = pd.read_csv('sales.csv')",
        "ans = df['revenue'].mean()", "print(ans)"], 600.07),
    ("How many distinct customers made an order?", ["df = pd.read_csv('sales.csv')",
        "ans = df['customer_id'].nunique()", "print(ans)"], 120),
    ("What is the total revenue in 2025?", ["df = pd.read_csv('sales.csv')",
        "d = df[df['year'] == 2025]", "ans = d['revenue'].sum()", "print(ans)"], 240000.0),
    ("What is the total revenue by category?", ["df = pd.read_csv('sales.csv')",
        "g = df.groupby('category')['revenue'].sum()", "ans = g", "print(ans)"], 480002.38),
    ("What percentage of orders are from the North region?", ["df = pd.read_csv('sales.csv')",
        "north = df[df['region'] == 'North']", "ans = len(north) / len(df)", "print(ans)"], 0.17),
    ("What is the total quantity of items sold, converted to int?", ["df = pd.read_csv('sales.csv')",
        "df['quantity'] = pd.to_numeric(df['quantity'].str.replace(',', ''))",
        "ans = df['quantity'].sum()", "print(ans)"], 3907008),
    ("What is the total revenue for completed orders?", ["df = pd.read_csv('sales.csv')",
        "sub = df[df['status'] == 'Completed']", "ans = sub['revenue'].sum()", "print(ans)"], 400000.0),
    ("What is the growth rate of revenue from 2024 to 2025?", ["df = pd.read_csv('sales.csv')",
        "r2024 = df[df['year'] == 2024]['revenue'].sum()",
        "r2025 = df[df['year'] == 2025]['revenue'].sum()",
        "ans = (r2025 - r2024) / r2024", "print(ans)"], 0.35),
    ("How many orders were placed in each year?", ["df = pd.read_csv('sales.csv')",
        "g = df.groupby('year')['order_id'].count()", "ans = g", "print(ans)"], 400),
    ("What is the total revenue in the East region?", ["df = pd.read_csv('sales.csv')",
        "east = df[df['region'] == 'East']", "ans = east['revenue'].sum()", "print(ans)"], 90000.0),
    ("What is the median revenue per order?", ["df = pd.read_csv('sales.csv')",
        "ans = df['revenue'].median()", "print(ans)"], 500.0),
    ("What is the total revenue from Electronics in the North?", ["df = pd.read_csv('sales.csv')",
        "north = df[df['region'] == 'North']",
        "elec = north[north['category'] == 'Electronics']", "ans = elec['revenue'].sum()", "print(ans)"], 3500.0),
    ("How many orders have revenue above 500?", ["df = pd.read_csv('sales.csv')",
        "sub = df[df['revenue'] > 500]", "ans = len(sub)", "print(ans)"], 300),
    ("What is the total revenue for premium segment?", ["df = pd.read_csv('sales.csv')",
        "sub = df[df['segment'] == 'Premium']", "ans = sub['revenue'].sum()", "print(ans)"], 130000.0),
    ("What is the count of orders per status?", ["df = pd.read_csv('sales.csv')",
        "g = df.groupby('status')['order_id'].count()", "ans = g", "print(ans)"], 748),
    ("What is the total revenue in the West region?", ["df = pd.read_csv('sales.csv')",
        "west = df[df['region'] == 'West']", "ans = west['revenue'].sum()", "print(ans)"], 92000.0),
    ("What is the average quantity per order?", ["df = pd.read_csv('sales.csv')",
        "df['quantity'] = pd.to_numeric(df['quantity'].str.replace(',', ''))",
        "ans = df['quantity'].mean()", "print(ans)"], 4883.76),
    ("What is the total revenue for cancelled orders?", ["df = pd.read_csv('sales.csv')",
        "sub = df[df['status'] == 'Cancelled']", "ans = sub['revenue'].sum()", "print(ans)"], 28000.0),
    ("How many unique cities have orders?", ["df = pd.read_csv('sales.csv')",
        "ans = df['city'].nunique()", "print(ans)"], 20),
    ("What is the total revenue in the South region?", ["df = pd.read_csv('sales.csv')",
        "south = df[df['region'] == 'South']", "ans = south['revenue'].sum()", "print(ans)"], 95000.0),
    ("What is the share of Electronics in total revenue?", ["df = pd.read_csv('sales.csv')",
        "elec = df[df['category'] == 'Electronics']",
        "ans = elec['revenue'].sum() / df['revenue'].sum()", "print(ans)"], 0.41),
    ("How many orders were made on 22/12/2025?", ["df = pd.read_csv('sales.csv')",
        "sub = df[df['order_date'] == '22/12/2025']", "ans = sub['order_id'].count()", "print(ans)"], 5),
    ("What is the total revenue from Books?", ["df = pd.read_csv('sales.csv')",
        "sub = df[df['category'] == 'Books']", "ans = sub['revenue'].sum()", "print(ans)"], 70000.0),
]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    labels = {}
    # 错误轨迹
    for v in VARIANTS:
        t = make_traj(v["tid"], v["question"], v["code"], v["answer_value"], v["answer_text"],
                      stdout=v.get("stdout"), extra_snaps=v.get("extra_snaps"),
                      runtime_error=v.get("runtime_error"), fmt=v.get("fmt"),
                      datasets=v.get("datasets"))
        json.dump(t, open(os.path.join(OUT_DIR, v["tid"] + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        parts = v["tid"].split("_")        # ["S01", "FIELD", "001a"]
        key = parts[1] + "_" + parts[2][:3]  # "FIELD_001"
        step_id = "s002" if key in ("CONSIST_001", "METRIC_002", "CONSIST_005", "CONSIST_006") else "s001"
        labels[v["tid"]] = [{"error_type": _ET[key], "rule_id": _RID[key],
                             "mutation_id": key, "step_id": step_id}]
    # clean 轨迹
    for i, (q, code_lines, av) in enumerate(CLEAN, 1):
        tid = f"C{i:02d}_clean"
        t = make_traj(tid, q, _join(code_lines), av, f"答案：{av}", tags=["clean"])
        json.dump(t, open(os.path.join(OUT_DIR, tid + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        labels[tid] = []

    json.dump(labels, open(LABELS, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"生成 {len(VARIANTS)} 条含错 + {len(CLEAN)} 条 clean = {len(VARIANTS)+len(CLEAN)} 条，标签写入 {LABELS}")


# error_type / rule_id 映射（按变体 id 中第二段）
_ET = {
    "FIELD_001": "FIELD_UNKNOWN_COLUMN", "FIELD_003": "FIELD_JOIN_AMBIGUOUS",
    "FIELD_004": "FIELD_ID_AS_MEASURE", "FILTER_001": "FILTER_EMPTY_RESULT",
    "FILTER_002": "FILTER_EXTREME_RETENTION", "FILTER_003": "FILTER_CASE_SPACE_MISMATCH",
    "FILTER_006": "FILTER_NULL_EXCLUDED", "AGG_001": "AGG_COUNT_NOT_DISTINCT",
    "AGG_002": "AGG_JOIN_FANOUT", "AGG_003": "AGG_MEAN_OF_MEANS", "AGG_004": "AGG_NON_ADDITIVE_SUM",
    "AGG_006": "AGG_WRONG_FUNCTION", "METRIC_001": "METRIC_DENOMINATOR",
    "METRIC_002": "METRIC_PERCENT_SCALE", "METRIC_003": "METRIC_GROWTH_DENOMINATOR",
    "TYPE_001": "TYPE_NUMERIC_AS_STRING", "TYPE_002": "TYPE_DATE_AS_STRING",
    "CONSIST_001": "ANSWER_OUTPUT_MISMATCH", "CONSIST_004": "CROSS_STEP_CONTRADICTION",
    "CONSIST_005": "ANSWER_INCOMPLETE_FORMAT", "CONSIST_006": "ANSWER_GRANULARITY",
    "EXEC_001": "EXECUTION_FAILED",
}
_RID = {
    "FIELD_001": "R-FIELD-001", "FIELD_003": "R-FIELD-003", "FIELD_004": "R-FIELD-004",
    "FILTER_001": "R-FILTER-001", "FILTER_002": "R-FILTER-002", "FILTER_003": "R-FILTER-003",
    "FILTER_006": "R-FILTER-006", "AGG_001": "R-AGG-001", "AGG_002": "R-AGG-002",
    "AGG_003": "R-AGG-003", "AGG_004": "R-AGG-004", "AGG_006": "R-AGG-006",
    "METRIC_001": "R-METRIC-001", "METRIC_002": "R-METRIC-002", "METRIC_003": "R-METRIC-003",
    "TYPE_001": "R-TYPE-001", "TYPE_002": "R-TYPE-002", "CONSIST_001": "R-CONSIST-001",
    "CONSIST_004": "R-CONSIST-004", "CONSIST_005": "R-CONSIST-005", "CONSIST_006": "R-CONSIST-006",
    "EXEC_001": "R-EXEC-001",
}


if __name__ == "__main__":
    main()
