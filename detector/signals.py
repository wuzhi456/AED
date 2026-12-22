#!/usr/bin/env python
"""信号提取器：从轨迹 IR 提取机械信号，供 check.py 逐规则判定。

只做"提取"不做"判定"：把 schema 画像、快照、代码文本、答案、runtime_error
转成结构化信号（列引用、聚合调用、过滤条件、行数/标量……）。

增强点（相对旧版单文件）：列引用/聚合/过滤同时覆盖——
  括号访问 df['col']、属性访问 df.col、query("col == 'x'")、agg({'col':'func'})。
"""
from __future__ import annotations
import re

# 属性访问里需要排除的方法名/关键字（避免把 .sum()/.groupby() 等误当成列名）
METHOD_NAMES = {
    "sum", "mean", "count", "nunique", "median", "std", "min", "max", "var", "sem",
    "groupby", "query", "merge", "concat", "read_csv", "read_excel", "drop", "dropna",
    "fillna", "astype", "to_numeric", "to_datetime", "rename", "reset_index",
    "sort_values", "sort_index", "loc", "iloc", "at", "iat", "agg", "aggregate",
    "apply", "applymap", "map", "values", "index", "columns", "shape", "size",
    "head", "tail", "describe", "info", "unique", "value_counts", "nunique",
    "isnull", "notnull", "isna", "notna", "str", "dt", "replace", "round", "abs",
    "div", "sub", "add", "mul", "truediv", "floordiv", "item", "tolist", "copy",
    "duplicated", "drop_duplicates", "select_dtypes", "set_index", "pivot",
    "pivot_table", "melt", "to_csv", "to_dict", "to_list", "quantile", "skew",
    "kurt", "corr", "cov", "cumsum", "cummax", "cummin", "diff", "pct_change",
    "rank", "clip", "between", "isin", "idxmax", "idxmin", "any", "all", "nlargest",
    "nsmallest", "sample", "squeeze", "unstack", "stack", "T", "transpose",
}

# 列引用（括号 + 属性）。
# 负向后行断言：排除 `(` / `,` / `=` 之后的 `[`，避免把 isin(['north']) 的字符串值、
# 列表字面量 ['a','b'] 当成 df['col'] 式的列引用（与 _strip_strings 同目标：值/列不分）。
BRACKET_COL = re.compile(r"(?<![(,=])\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\]")
ATTR_COL = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)(?![A-Za-z0-9_])")
# 列 + 聚合：['col'].func() 或 .col.func()
BRACKET_OP = re.compile(r"\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\]\s*\.\s*(sum|mean|count|nunique|median|std)\s*\(\)")
ATTR_OP = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)\s*\.\s*(sum|mean|count|nunique|median|std)\s*\(\)")
# agg({'col':'func'})
AGG_OP = re.compile(r"agg\s*\(\s*\{\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*:\s*['\"](sum|mean|count|nunique|median|std)['\"]\s*\}")
# 等值过滤：['col'] == 'x' / ["col"] == "x" / query("col == 'x'")
BRACKET_EQ = re.compile(r"\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\]\s*==\s*['\"]([^'\"]+)['\"]")
QUERY_EQ = re.compile(r"query\s*\(\s*['\"]([A-Za-z_][A-Za-z0-9_]*)\s*==\s*['\"]([^'\"]+)['\"]")
# merge
MERGE = re.compile(r"\.merge\s*\(\s*\w+\s*,\s*on\s*=\s*['\"](\w+)['\"]")


def schema_cols(t):
    """{列名: 列画像 dict}"""
    out = {}
    for ds in t.get("datasets", []):
        for c in ds.get("schema", []):
            out[c["name"]] = c
    return out


def full_code(t):
    srcs = [s["code"]["source"] for s in t.get("steps", []) if s.get("code")]
    return "\n".join(srcs)


def snapshots(t):
    """按顺序返回 [(stmt_idx, var, snapshot_dict)]"""
    out = []
    for s in t.get("steps", []):
        for snap in s.get("snapshots", []):
            for name, v in snap.get("vars", {}).items():
                out.append((snap.get("stmt_idx"), name, v))
    return out


def answer_val(t):
    return (t.get("answer") or {}).get("value")


def stdout_of(t):
    for s in t.get("steps", []):
        obs = s.get("observation") or {}
        if obs.get("stdout"):
            return str(obs["stdout"])
    return None


def runtime_error(t):
    for s in t.get("steps", []):
        if s.get("runtime_error"):
            return s["runtime_error"]
    return None


def _strip_strings(code):
    """去掉字符串字面量内容（保留成空串），避免把 'sales.csv' 里的 .csv 当属性访问。"""
    return re.sub(r"(['\"])(?:\\.|(?!\1).)*\1", r"\1\1", code)


def referenced_columns(code):
    """代码中引用的所有列名（括号 + 属性，排除方法名）。属性匹配前先剥字符串。"""
    cols = set(BRACKET_COL.findall(code))
    stripped = _strip_strings(code)
    for m in ATTR_COL.finditer(stripped):
        name = m.group(1)
        if name not in METHOD_NAMES and not name.startswith("_"):
            cols.add(name)
    return cols


def column_ops(code):
    """[(列名, 聚合函数)] —— 覆盖括号、属性、agg 三种写法。属性匹配前先剥字符串。"""
    ops = []
    for m in BRACKET_OP.finditer(code):
        ops.append((m.group(1), m.group(2)))
    stripped = _strip_strings(code)
    for m in ATTR_OP.finditer(stripped):
        name = m.group(1)
        if name not in METHOD_NAMES:
            ops.append((name, m.group(2)))
    for m in AGG_OP.finditer(code):
        ops.append((m.group(1), m.group(2)))
    return ops


def filter_eqs(code):
    """[(列名, 字面量)] —— 覆盖括号和 query 两种等值过滤写法。"""
    out = list(BRACKET_EQ.findall(code))
    out += list(QUERY_EQ.findall(code))
    return out


def filter_assignments(code):
    """真正的过滤赋值（排除 read_csv/merge）：[(lhs, base)]"""
    return re.findall(r"(\w+)\s*=\s*(\w+)\s*\[\s*\2\s*\[", code)


def line_of(code, needle):
    for i, ln in enumerate(code.split("\n")):
        if needle in ln:
            return i + 1
    return 1


def to_float(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "")
    m = re.search(r"[-+]?\d+(?:\.\d+)?", s)
    if m:
        try:
            return float(m.group())
        except ValueError:
            return None
    return None


def approx_eq(a, b, tol=0.01):
    if a is None or b is None or b == 0:
        return False
    return abs(a - b) <= tol * abs(b)
