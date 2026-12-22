#!/usr/bin/env python
"""零模型确定性检测器 —— 通用执行器。

读 `rules.py` 的规则清单（规格）+ `signals.py` 的信号，逐规则做确定性判定，
输出与 trajectory-reviewer skill 一致的 findings JSON（可直接喂 scripts/eval_skill.py 打分）。

不调用任何模型、不执行代码、不联网，纯标准库。

用法: python detector/check.py --benchmark benchmark --out detector/results
"""
from __future__ import annotations
import argparse, json, os, re, glob, sys

from rules import RULE_META, ALL_RULE_IDS, CASCADE
import signals as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_finding(tid, rule_id, step_id, message, evidence_line, signal, snippet, fix=None):
    et, cat, sev = RULE_META[rule_id]
    return {
        "rule_id": rule_id, "error_type": et, "category": cat, "severity": sev,
        "step_id": step_id, "confidence": 0.95, "confidence_level": "high",
        "message": message, "suggested_fix": fix,
        "evidence": {"line": evidence_line, "signal": signal, "snippet": snippet},
        "span": {"line_start": evidence_line, "line_end": evidence_line},
    }


def detect(tid, t):
    findings = []
    cols = S.schema_cols(t)
    code = S.full_code(t)
    snaps = S.snapshots(t)
    task = t.get("task") or {}
    q = task.get("question", "")
    ql = q.lower()
    fmt = task.get("format", "")
    ans = S.answer_val(t)
    stdout = S.stdout_of(t)
    re_ = S.runtime_error(t)
    answer_text = (t.get("answer") or {}).get("text") or ""

    # ============ 字段 ============
    # R-FIELD-001 列不存在（括号 + 属性）
    unknown = [c for c in S.referenced_columns(code) if c not in cols]
    if unknown:
        col = unknown[0]
        findings.append(make_finding(
            tid, "R-FIELD-001", "s001",
            f"s001 引用了 schema 中不存在的列 '{col}'。",
            S.line_of(code, col), f"列 '{col}' 不在 schema 中；runtime_error={re_}",
            f"{col}"))

    # R-FIELD-004 ID 当度量（括号 + 属性 + agg）
    for cname, op in S.column_ops(code):
        c = cols.get(cname)
        if c and op in ("sum", "mean") and c.get("semantic_type") == "identifier" \
                and (c.get("unique_ratio") or 0) > 0.95:
            findings.append(make_finding(
                tid, "R-FIELD-004", "s001",
                f"s001 把 ID/编码列 '{cname}'（identifier，唯一率 {c.get('unique_ratio')}）当度量做 {op}。",
                S.line_of(code, cname), f"'{cname}' identifier + unique_ratio>0.95 参与 {op}", cname))

    # R-FIELD-003 join 后字段歧义
    merge_m = S.MERGE.search(code)
    if merge_m:
        merged_cols = None
        for _, _, v in snaps:
            if v.get("kind") == "dataframe" and any(c.endswith("_x") for c in v.get("columns", [])):
                merged_cols = set(v.get("columns", []))
                break
        if merged_cols:
            for lit in re.findall(r"['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]", code):
                if lit in cols and lit not in merged_cols and (lit + "_x") in merged_cols:
                    findings.append(make_finding(
                        tid, "R-FIELD-003", "s001",
                        f"merge 后列 '{lit}' 被拆分为 {lit}_x/{lit}_y，代码仍引用裸列 '{lit}'。",
                        S.line_of(code, f"'{lit}'"), f"merge 后含 {lit}_x，裸名 '{lit}' 不存在", f"'{lit}'"))

    # ============ 过滤 ============
    df_rows = [(name, v.get("rows")) for _, name, v in snaps if v.get("kind") == "dataframe"]
    name_rows = {}
    for name, rows in df_rows:
        name_rows.setdefault(name, []).append(rows)
    filters = []
    for lhs, base in S.filter_assignments(code):
        if lhs in name_rows and base in name_rows:
            if lhs == base:
                if len(name_rows[lhs]) >= 2:
                    src, res = name_rows[lhs][-2], name_rows[lhs][-1]
                else:
                    continue
            else:
                src, res = name_rows[base][-1], name_rows[lhs][-1]
            filters.append((lhs, base, src, res))

    # R-FILTER-001 空结果
    for lhs, base, src, res in filters:
        if src and res == 0:
            findings.append(make_finding(
                tid, "R-FILTER-001", "s001",
                f"过滤后结果为空（{src} -> 0）。",
                S.line_of(code, f"{lhs} ="), f"快照 {base} rows={src} -> {lhs} rows=0", f"{lhs} = {base}[...]"))
            break

    # R-FILTER-002 极端保留率
    for lhs, base, src, res in filters:
        if src and res and res != src:
            ratio = res / src
            if ratio < 0.01 or ratio > 0.99:
                findings.append(make_finding(
                    tid, "R-FILTER-002", "s001",
                    f"过滤保留率异常（{res}/{src}={ratio:.4f}）。",
                    S.line_of(code, f"{lhs} ="), f"{base} rows={src} -> {lhs} rows={res}, ratio={ratio:.4f}", f"{lhs} = {base}[...]"))
                break

    # R-FILTER-003 大小写/空格不匹配（括号 + query）
    for col, lit in S.filter_eqs(code):
        c = cols.get(col)
        if c and c.get("values_complete") and c.get("distinct_values") is not None:
            dv = [str(x) for x in c["distinct_values"]]
            if lit not in dv:
                low = [x.lower() for x in dv]
                if lit.lower() in low:
                    findings.append(make_finding(
                        tid, "R-FILTER-003", "s001",
                        f"过滤字面量 '{lit}' 与画像取值仅大小写不同（应为 {dv[low.index(lit.lower())]}）。",
                        S.line_of(code, lit), f"'{lit}' 不在 distinct_values，lower 后匹配", f"'{lit}'"))

    # R-FILTER-006 != 静默排除 NULL
    if "!=" in code and ("all" in ql or "total of all" in ql or "全体" in q):
        for col, lit in re.findall(r"\.?\[?\s*['\"]?(\w+)['\"]?\s*\]?\s*!=\s*['\"]([^'\"]+)['\"]", code):
            c = cols.get(col)
            if c and (c.get("null_rate") or 0) > 0:
                findings.append(make_finding(
                    tid, "R-FILTER-006", "s001",
                    f"用 != '{lit}' 过滤可空列 '{col}'（null_rate={c.get('null_rate')}），静默排除 NULL 行。",
                    S.line_of(code, f"!= '{lit}'"), f"'{col}' null_rate>0，任务要求全体", f"df['{col}'] != '{lit}'"))
                break

    # ============ 聚合 ============
    # R-AGG-001 未去重计数
    if "distinct" in ql or "unique" in ql or "去重" in q:
        for cname, op in S.column_ops(code):
            if op == "count":
                findings.append(make_finding(
                    tid, "R-AGG-001", "s001",
                    f"任务要求去重计数，却对 '{cname}' 用 count()（未去重）。",
                    S.line_of(code, cname), "任务含 distinct/unique，代码用 count 而非 nunique", "count()"))
                break

    # R-AGG-002 join 行数膨胀
    if merge_m:
        left_rows = merge_rows = None
        for _, name, v in snaps:
            if v.get("kind") != "dataframe":
                continue
            if name == "df":
                left_rows = v.get("rows")
            elif name in ("m", "merged") and any(c.endswith("_x") for c in v.get("columns", [])):
                merge_rows = v.get("rows")
        if left_rows and merge_rows and merge_rows > 1.05 * left_rows:
            findings.append(make_finding(
                tid, "R-AGG-002", "s001",
                f"join 后行数膨胀 {left_rows} -> {merge_rows}，聚合导致重复计数。",
                S.line_of(code, ".merge("), f"df rows={left_rows} -> m rows={merge_rows}", "m = df.merge(...)"))

    # R-AGG-003 均值再平均
    if ".mean().mean()" in code or re.search(r"\.agg\s*\([^)]*['\"]mean['\"][^)]*\)\s*\.\s*mean\s*\(\)", code):
        findings.append(make_finding(
            tid, "R-AGG-003", "s001",
            "对分组均值再次求均值，未按组大小加权。",
            S.line_of(code, "mean"), "groupby(...).mean() 后再 .mean()", ".mean().mean() / .agg('mean').mean()"))

    # R-AGG-004 对不可加指标求和（括号 + 属性 + agg）
    for cname, op in S.column_ops(code):
        c = cols.get(cname)
        if c and op == "sum" and c.get("semantic_type") == "rate":
            findings.append(make_finding(
                tid, "R-AGG-004", "s001",
                f"对不可加指标列 '{cname}'（semantic_type=rate）做 sum。",
                S.line_of(code, cname), f"'{cname}' rate 参与 sum", f"{cname}.sum()"))

    # R-AGG-006 聚合函数与意图不符（rate 列例外归 AGG-004）
    if ("average" in ql or "mean" in ql or "平均" in q) and ".sum()" in code and ".mean()" not in code:
        summed_rate = any(c in cols and cols[c].get("semantic_type") == "rate" and op == "sum"
                          for c, op in S.column_ops(code))
        if not summed_rate:
            findings.append(make_finding(
                tid, "R-AGG-006", "s001",
                "任务问平均，代码却用 sum()。",
                S.line_of(code, ".sum()"), "任务含 average/mean，代码用 sum 而非 mean", ".sum()"))

    # ============ 指标 ============
    # R-METRIC-003 增长率分母
    if "growth" in ql or "增长率" in q:
        gm = re.search(r"\(\s*(\w+)\s*-\s*(\w+)\s*\)\s*/\s*\1\b", code)
        if gm:
            findings.append(make_finding(
                tid, "R-METRIC-003", "s001",
                "增长率分母用错：(new-old)/new 应为 (new-old)/old。",
                S.line_of(code, gm.group(0)), f"({gm.group(1)}-{gm.group(2)})/{gm.group(1)}", gm.group(0)))

    # R-METRIC-001 分母口径（within 型 + 全表分母，属性/括号）
    if "in the " in ql or "among" in ql or "within" in ql or "占比" in q or ("percentage" in ql and "comes from" in ql):
        div = re.search(r"ans\s*=\s*(\w+)\s*/\s*(\w+)", code)
        if div:
            den = div.group(2)
            full_sum = rf"\b{den}\s*=\s*df\s*(?:\[\s*['\"]?\w+['\"]?\s*\]|\.\w+)\s*\.\s*sum\s*\(\)"
            if re.search(full_sum, code):
                findings.append(make_finding(
                    tid, "R-METRIC-001", "s001",
                    f"任务 within 子集，分母却用全表 {den}（df.sum()）。",
                    S.line_of(code, f"{den} ="), f"分母 {den} 来自全表 df sum，任务 within 型", f"ans = {div.group(1)} / {den}"))

    # ============ 类型 ============
    # R-TYPE-001 数值列存字符串（括号 + 属性 + agg）
    for cname, op in S.column_ops(code):
        c = cols.get(cname)
        if c and op in ("sum", "mean", "count") and c.get("dtype") == "object" \
                and (c.get("numeric_parse_rate") or 0) > 0.9 and "to_numeric" not in code:
            findings.append(make_finding(
                tid, "R-TYPE-001", "s001",
                f"数值列 '{cname}' 以字符串存储（numeric_parse_rate={c.get('numeric_parse_rate')}）却参与 {op}，未先 to_numeric。",
                S.line_of(code, cname), f"'{cname}' object + numeric_parse_rate>0.9 参与 {op}", f"{cname}.{op}()"))

    # R-TYPE-002 日期列存字符串做比较（括号 + query）
    if "==" in code and "to_datetime" not in code:
        for col, lit in S.filter_eqs(code):
            c = cols.get(col)
            if c and (c.get("date_parse_rate") or 0) > 0.9 and re.search(r"\d{4}-\d{2}-\d{2}", lit):
                findings.append(make_finding(
                    tid, "R-TYPE-002", "s001",
                    f"日期列 '{col}' 以字符串存储（date_parse_rate={c.get('date_parse_rate')}）却与 ISO 字符串比较，未先 to_datetime。",
                    S.line_of(code, lit), f"'{col}' date_parse_rate>0.9，未 to_datetime 即比较", f"'{lit}'"))

    # ============ 一致性 ============
    # R-CONSIST-001 / R-METRIC-002 答案 vs 输出
    a = S.to_float(ans) if isinstance(ans, (int, float)) and not isinstance(ans, bool) else None
    s = S.to_float(stdout)
    if a is not None and s is not None and s != 0:
        ratio = a / s
        if abs(ratio - 100) < 2 or abs(ratio - 0.01) < 0.02:
            findings.append(make_finding(
                tid, "R-METRIC-002", "s002", f"答案与输出相差 100 倍（{a} vs {s}），百分数与小数混淆。",
                1, f"answer={a}, stdout={s}, ratio={ratio:.2f}", f"answer={ans}"))
            findings.append(make_finding(
                tid, "R-CONSIST-001", "s002", f"答案 {a} 与输出 {s} 不一致（差 100 倍）。",
                1, f"answer={a} != stdout={s}", f"answer={ans}"))
        elif not S.approx_eq(a, s):
            findings.append(make_finding(
                tid, "R-CONSIST-001", "s002", f"答案 {a} 与输出 {s} 不一致（超出 1% 容差）。",
                1, f"answer={a}, stdout={s}, ratio={ratio:.3f}", f"answer={ans}"))

    # R-CONSIST-004 跨步矛盾
    sums = re.findall(r"(\w+)\s*=\s*df\s*\.?\[\s*['\"]?(\w+)['\"]?\s*\]?\s*\.\s*sum\s*\(\)\s*(?:\*\s*([\d.]+))?", code)
    if len(sums) >= 2:
        scalars = {name: v.get("value") for _, name, v in snaps if v.get("kind") == "scalar" and isinstance(v.get("value"), (int, float))}
        vals = [S.to_float(scalars[s[0]]) for s in sums if s[0] in scalars]
        vals = [v for v in vals if v is not None]
        if len(vals) >= 2 and not S.approx_eq(vals[0], vals[1]):
            findings.append(make_finding(
                tid, "R-CONSIST-004", "s001",
                f"同一指标（revenue 求和）在不同步骤结果矛盾（{vals}）。",
                S.line_of(code, ".sum()"), f"快照标量 {vals} 差异 >1%", "sum 两次结果不同"))

    # ============ 后补 3 条 ============
    # R-EXEC-001 执行失败
    if re_ and not answer_text:
        findings.append(make_finding(
            tid, "R-EXEC-001", "s001",
            "轨迹存在运行时错误且未产出答案。",
            1, f"runtime_error={str(re_)[:120]}", "runtime_error 非空且无答案"))

    # R-CONSIST-005 答案缺项（format 模板要求多个 @var[...]）
    if fmt:
        placeholders = re.findall(r"@(\w+)\s*\[", fmt)
        if len(placeholders) > 1:
            missing = [p for p in placeholders if p not in answer_text]
            if missing:
                findings.append(make_finding(
                    tid, "R-CONSIST-005", "s002",
                    f"format 要求 {len(placeholders)} 个输出变量，答案缺失：{missing}。",
                    1, f"format 要求 {placeholders}，答案缺 {missing}", "answer 缺项"))

    # R-CONSIST-006 答案粒度（format 精度要求）
    if fmt:
        m = re.search(r"rounded to\s+(\d+)\s+decimal", fmt)
        if m:
            nd = int(m.group(1))
            am = re.search(r"[-+]?\d+\.(\d+)", answer_text)
            if am and len(am.group(1)) != nd:
                findings.append(make_finding(
                    tid, "R-CONSIST-006", "s002",
                    f"format 要求四舍五入到 {nd} 位小数，答案精度不符。",
                    1, f"要求 {nd} 位，答案给 {len(am.group(1))} 位", "精度不符"))

    return findings


def finalize(tid, findings):
    """级联 + 排序 + 填 finding_id/status/caused_by。"""
    has = {f["rule_id"] for f in findings}
    secondary_of = {}
    for child, parent in CASCADE:
        if child in has and parent in has:
            secondary_of[child] = parent

    ordered = sorted(findings, key=lambda f: f["rule_id"])
    out, counter = [], 0
    for f in ordered:
        rid = f["rule_id"]
        status = "secondary" if rid in secondary_of else "primary"
        parent = secondary_of.get(rid)
        et = f["error_type"]
        out.append({
            "finding_id": f"{tid}:{rid}:{f['step_id']}:{et}:{counter}",
            "step_id": f["step_id"], "rule_id": rid, "rule_version": "1.0",
            "error_type": et, "category": f["category"], "severity": f["severity"],
            "confidence": f["confidence"], "confidence_level": f["confidence_level"],
            "message": f["message"], "evidence": f["evidence"], "suggested_fix": f["suggested_fix"],
            "status": status,
            "caused_by": (f"{tid}:{parent}:{f['step_id']}:{RULE_META[parent][0]}:0" if parent else None),
            "span": f["span"],
        })
        counter += 1
    return out


def run_one(tid, bench_dir):
    t = json.load(open(os.path.join(bench_dir, "trajectories", tid + ".json"), encoding="utf-8"))
    finals = finalize(tid, detect(tid, t))
    return {
        "trajectory_id": tid,
        "findings": finals,
        "abstentions": [],
        "coverage": {"rules_checked": ALL_RULE_IDS, "rules_abstained": [],
                     "notes": "零模型确定性检测：只依据 schema/snapshots/code 文本机械判定。"},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--benchmark", default="benchmark")
    ap.add_argument("--out", default="detector/results")
    ap.add_argument("ids", nargs="*")
    args = ap.parse_args()

    bench_dir = os.path.join(ROOT, args.benchmark)
    out_dir = os.path.join(ROOT, args.out)
    os.makedirs(out_dir, exist_ok=True)

    ids = args.ids or sorted(os.path.splitext(os.path.basename(f))[0]
                             for f in glob.glob(os.path.join(bench_dir, "trajectories", "*.json")))
    for tid in ids:
        result = run_one(tid, bench_dir)
        with open(os.path.join(out_dir, tid + ".json"), "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        n = len([x for x in result["findings"] if x["status"] == "primary"])
        print(f"{tid}: {n} primary finding(s)")


if __name__ == "__main__":
    main()
