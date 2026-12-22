#!/usr/bin/env python
"""把项目打包成可直接提交的 zip。

包含：源代码（scripts/detector/demo/schemas/.claude-skill/examples）、
     报告（REPORT.md/docx、docs/）、答辩 PPT、合成基准和自动生成的 Demo 结果。
排除：各 skill_results* 结果目录（可再生成）、benchmark/dabench（CC BY-NC 下载数据）、
     __pycache__/.pyc、.env 等密钥与缓存。

用法: python package.py [输出 zip 路径，默认 AED_项目交付包.zip]
"""
import os, sys, zipfile, tempfile, subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(ROOT, "AED_项目交付包.zip")
TOP = "AED_项目"  # zip 内顶层目录名

def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUT)
    folders = ("benchmark", "demo", "detector", "docs", "schemas", "scripts", "examples")
    files = ["REPORT.md", "REPORT.docx", "README.md", "AED.pptx", "package.py",
             ".claude/skills/trajectory-reviewer/SKILL.md",
             "data/dabench_hard88_report.md", "data/dabench_hard_ids.json"]
    for folder in folders:
        for base, dirs, names in os.walk(os.path.join(ROOT, folder)):
            dirs[:] = sorted(d for d in dirs if not d.startswith((".", "results", "dabench", "__")))
            for name in sorted(names):
                if not name.startswith((".", "~$")) and name.endswith((".py", ".json", ".md", ".sh", ".csv", ".html")):
                    files.append(os.path.relpath(os.path.join(base, name), ROOT))
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run([sys.executable, "detector/check.py", "--benchmark", "benchmark",
                        "--out", temp], cwd=ROOT, check=True)
        with zipfile.ZipFile(out + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
            for rel in files:
                z.write(os.path.join(ROOT, rel), os.path.join(TOP, rel))
            for name in sorted(os.listdir(temp)):
                if name.endswith(".json"):
                    z.write(os.path.join(temp, name), TOP + "/detector/results/" + name)
    os.replace(out + ".tmp", out)
    print(out)


if __name__ == "__main__":
    main()
