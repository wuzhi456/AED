# 规则驱动的 Agent 分析错误检测器（AED）

**一句话**：把 22 类常见且判断标准明确的数据分析错误（选错列、过滤错、聚合错、分母口径错、类型错、答案对不上……）写成可执行的规则清单，扫描 Agent 的解题轨迹，输出"哪一步可疑、触发哪条规则、证据是什么"。**不训练任何模型，规则驱动，输出可解释。**

项目按**两步递进**组织：

1. **零模型检测器（主交付物）**——`detector/` 三文件包（`rules.py` 规则规格 + `signals.py` 机械信号 + `check.py` 执行器），纯标准库、不调模型、不执行代码、不联网、逐字节可复现。
2. **LLM 引入升级**——同一份 22 条规则清单换成 LLM 执行（`.claude/skills/trajectory-reviewer/SKILL.md`），靠语义理解覆盖机械信号枚举不到的写法。

核心结论：**规则清单是"规格"，执行器可替换**。确定性代码执行器是"不依赖模型"的检测器本体；LLM 执行器覆盖更宽、能识别本次测试的未枚举写法。两者的分界在"枚举信号 vs 语义理解"，由 wave1/wave2 两个对照基准量化。完整报告见 [REPORT.md](REPORT.md)。

## 答辩与演示

[答辩幻灯片](AED.pptx) · [结题报告](REPORT.docx) · [完整交付包](AED_项目交付包.zip)

交付包已含 90 份检测结果。直接运行 `python demo/app.py 8001`，打开 http://127.0.0.1:8001/ ，依次选择 C01_clean 和 S01_FIELD_001a。源码克隆后须先按下方命令生成 detector/results。页面展示已有检测结果。

## 目录结构

```text
├── detector/                     # ★ 零模型检测器（主交付物）
│   ├── rules.py                  #   22 条规则的规格（error_type/severity/判定信号/误报边界/弃权）+ 级联表
│   ├── signals.py                #   从轨迹 IR 提取机械信号（列引用/聚合/过滤/快照/答案）
│   ├── check.py                  #   通用执行器：读规则 → 调信号 → findings
│   └── README.md                 #   22 条规则能力矩阵 + 覆盖边界
├── .claude/skills/trajectory-reviewer/
│   └── SKILL.md                  # LLM 执行同一份 22 条规则清单
├── docs/
│   ├── 错误分类体系.md           # 22 类核心 + 18 类扩展错误的定义
│   ├── references.md             # 8 条参考文献（arXiv 已核实）
│   ├── 对比实验报告.md           # 三执行器对比
│   └── 公开基准*.md              # DABench 试点/消融/全量报告
├── schemas/
│   ├── trajectory.schema.json    # 轨迹输入格式（IR）
│   └── finding.schema.json       # finding 输出格式
├── scripts/
│   ├── eval_skill.py             # 评分器（P/R/F1、轨迹级、clean 误报、弃权统计）
│   ├── make_synthetic_benchmark.py  # 生成合成基准（90 条）
│   ├── make_hard_variants.py     # 生成 wave1（复杂已枚举写法，10 条）
│   └── make_hard_variants2.py    # 生成 wave2（未枚举写法，27 条）
├── benchmark/
│   ├── trajectories/*.json       # 合成基准：66 变异 + 24 clean（90 条）
│   ├── hard_variants/            # wave1（10 条）
│   ├── hard_variants2/           # wave2（27 条）
│   └── labels.json               # 标签随错误注入自动生成，零人工标注
├── demo/                         # 可运行演示（断网可跑）
└── REPORT.md / REPORT.docx       # 结题报告（两步叙事）
```

## 快速开始

```bash
# 1. 零模型检测器跑合成基准（90 条，纯标准库、离线）
python detector/check.py --benchmark benchmark --out detector/results
python scripts/eval_skill.py --benchmark benchmark --results detector/results

# 2. 生成三个基准（确定性、离线）
python scripts/make_synthetic_benchmark.py   # 合成 90 条
python scripts/make_hard_variants.py         # wave1 10 条
python scripts/make_hard_variants2.py        # wave2 27 条

# 3. 可运行演示
python demo/app.py    # 打开 http://127.0.0.1:8000
```

评分器仅用标准库（Python 3.10+），无任何依赖。

## 实验结果

| 基准 | 零模型 detector | skill（LLM 执行） |
|---|---|---|
| 合成基准（90 条，22 规则全覆盖） | **1.000**（66/66） | 1.000 |
| wave1（复杂**已枚举**写法） | **10/10** | 10/10 |
| wave2（**未枚举**写法） | **0/27** | **27/27** |
| DABench hard 88（真实数据） | — | 错答检出率 31/39，朴素 LLM 为 1/39（规则数量不同） |

- **合成基准 1.000** 证明零模型检测器对 22 类错误稳定检出、零误报；
- **wave1 10/10** 证明增强后的机械信号覆盖了常见复杂写法（属性/`query()`/`agg()`）；
- **wave2 0/27 → 27/27** 是"LLM 升级"的核心证据：同一类错误换成未枚举的等价写法（`.isin()`/`np.sum()`/`pivot_table`/`.loc[:,'col']` 等），机械信号全部失手，LLM 靠语义理解全命中。

**注意**：合成/wave1/wave2 是变异注入的合成基准（开发集），只证明流水线与规则正确，不代表真实轨迹精度；真实数据结论以 DABench 为准。

## 核心概念速览

- **轨迹（Trajectory）**：Agent 解题的完整笔录——任务问题 + 每步代码 + 每步输出 + 逐语句快照 + 最终答案。
- **规则清单**：22 条规则按 6 个维度组织（字段/过滤/聚合/指标/类型/一致性），每条含判定信号、误报边界、弃权条件、严重度。完整定义见 `detector/rules.py` 与 [docs/错误分类体系.md](docs/错误分类体系.md)。
- **检查纪律**（写进规则清单，高于一切）：宁漏报不误报；每条 finding 必须带证据；证据不足弃权并记账（绝不假装"没问题"）；一个根因只报一次（级联表 5 条因果边）；不报风格/效率/需领域知识的问题。
- **覆盖边界**：零模型 detector 每条规则靠**正则枚举有限种写法**；同一类错误换未枚举写法就失手，这正是引入 LLM 的动机（见 `detector/README.md`）。

## 背景与路线

本项目要解决的问题：LLM Agent 自动做数据分析时会犯错，而"只看最终答案"说不清错在哪一步。做法是把常见错误写成可执行规则，扫描 Agent 的完整轨迹做**过程检查**，建立简单、透明、可解释、可复现的检测基线，并与 LLM 方法对比准确率和覆盖率。

路线沿革：v0.1 先用纯代码引擎（AST + 沙箱）实现规则；随后确立"规则清单 + 可替换执行器"框架——确定性代码是零模型本体，skill（LLM）用于覆盖语义边界。合成基准从手写 32 条扩到程序化生成的 90 条，并新增 wave1/wave2 两个对照基准量化"枚举信号 vs 语义理解"的分界。

## 下一步

1. 给朴素 LLM 补上同词汇（执行失败/答案缺项等）后做公平的 DABench 消融；
2. 真实轨迹采集与人工标注；
3. 扩展 18 类第二批错误（见 [docs/错误分类体系.md](docs/错误分类体系.md) §5）；
4. 奖励模型（PRM）对比（见 [docs/references.md](docs/references.md) [6][7]）。
