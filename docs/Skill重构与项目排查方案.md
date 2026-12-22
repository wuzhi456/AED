# 项目排查与 trajectory-reviewer Skill 重构方案

> 生成日期：2026-12-22  
> 依据：本工作区当前文件；FunctionWeaver 仓库 commit `17d4c5f`（`git@github.com:XimingZheng/FunctionWeaver.git`）。
> 本文是方案，不是已完成的改动；当前没有修改 Skill 源码。

## 0. 结论先行

1. **项目最有价值的资产已经成型**：22 条错误分类、规则规格、零模型 detector、合成基准生成器都在，detector 的 90 条合成基准复评也是可复现的（TP=66/FP=0/FN=0）。
2. **现在最大的问题不是缺功能，而是"不可信、不可复现、互相不一致"**：Skill 文本说 19 条、实际已有 22 条；旧规则代号、级联表、输出 schema、结果目录和报告数字多处对不上。
3. **Skill 评测的可信度是当前第一风险**：仓库里没有 `skill_results/`、`examples/`、wave1/wave2 或 DABench 原始轨迹；README 宣称 Skill 在 90 条上 1.000，但 [REPORT.md](../REPORT.md#L180) 自述同一清单重跑只有 F1=0.809。任何后续 Skill 优化都必须先修复这条证据链。
4. **当前评测存在标签泄漏**：基准轨迹的 `metadata.mutation` 和文件名（如 `S01_FIELD_001a`、`S14_METRIC_002a`）都编码了注入类型；README/报告只检查过 `metadata`，没有把文件名匿名化，Skill 也没有"盲检"纪律。
5. **FunctionWeaver 值得迁移的不是前端内容，而是它的工程方法**：单一事实源 + 逐条经验单元 + 结构校验脚本 + 证据/准入门槛 + 盲化双评 + 冻结实验协议。Router、四阶段注入和前端经验库本身不建议迁移。
6. **建议顺序**：先冻结基线与修复契约（P0），再做盲化评测与运行追踪（P0），然后才做单一事实源/规则卡和"好的规则"准入门槛（P1），最后才扩 18 类扩展错误（P2）。

---

## 1. 已确认的问题

### 1.1 P0：规则规格与契约漂移

| # | 问题 | 证据 | 影响 |
|---|---|---|---|
| 1 | Skill 说 19 条，实际 22 条 | [SKILL.md 第 3 行](../.claude/skills/trajectory-reviewer/SKILL.md#L3)、[第 54 行](../.claude/skills/trajectory-reviewer/SKILL.md#L54) 写 19 条；文件里实际有 22 个 `**R-...**` 规则标题；[detector/rules.py](../detector/rules.py) 也是 22 条 | 模型对任务范围的预期与真实规则清单不一致；读者/评审无法判断哪份是权威 |
| 2 | 旧代号残留 | [SKILL.md 第 30 行](../.claude/skills/trajectory-reviewer/SKILL.md#L30) 的 `F1/DT1/DT2`，[第 75 行](../.claude/skills/trajectory-reviewer/SKILL.md#L75) 的 `FL1/FL2`，[第 106 行](../.claude/skills/trajectory-reviewer/SKILL.md#L106) 的 `C1`，[第 142 行](../.claude/skills/trajectory-reviewer/SKILL.md#L142) 的 `AG2/C1/C4/ST2` | 旧代号在现行文件中没有定义；模型需要猜它们对应哪条规则 |
| 3 | 级联表少一条边 | Skill 第 43 行写"4 条因果边"；但 [rules.py 第 145–150 行](../detector/rules.py#L145-L150)、[README.md 第 87 行](../README.md#L87)、[detector/README.md 第 68 行](../detector/README.md#L68) 都是 5 条，多出 `R-FIELD-001 → R-EXEC-001` | primary/secondary 的判定会跟 detector 不一致 |
| 4 | 级联与规则守卫冲突 | Skill 的 R-FILTER-002 明文写"过滤前/后任一为 0（空结果）不报 FL2，由 FL1 负责"，但级联表/README 又声明 `R-FILTER-001 → R-FILTER-002`；detector 实际在 `res == 0` 时也不会产出 FL2 | 直接审阅该级联会得到互相矛盾的行为指令 |
| 5 | 步骤归属无约定 | [make_synthetic_benchmark.py 第 533 行](../scripts/make_synthetic_benchmark.py#L533) 为 4 个答案层规则生成了虚拟 `step_id=s002`，但 90 条轨迹本身全部只有 `s001`；Skill 从未说明 `s002` 是什么。[REPORT.md 第 180 行](../REPORT.md#L180) 也承认重跑时出现 2 处 step 归属错误 | 评测按 `(error_type, step_id)` 精确匹配；step 约定缺失会同时制造 FP 和 FN |
| 6 | `task.format` 未进 IR schema | Skill 的 R-CONSIST-005/006 依赖 `constraints/format`；但 [trajectory.schema.json](../schemas/trajectory.schema.json) 的 `task` 没有 `format` 字段，现有 90 条轨迹中有 6 条使用了自由扩展的 `task.format` | 输入契约不完整；同一字段在不同工具里可能被丢弃 |
| 7 | 输出契约无法机器校验 | [finding.schema.json](../schemas/finding.schema.json) 的必填项含 `schema_version`/`trajectory_id`，但 Skill 与 detector 的 findings 都不含这两项；仓库没有 result envelope 的 schema；`coverage` 只有示例，没有约束 | 格式错误只能靠"JSON 解析成功"发现；覆盖率、去重、级联正确性无法自动验证 |
| 8 | 重复编号和坏引用 | Skill 第 27、28 行都是 `3.`；第 142 行引用"按 §2.3 弃权"，但 Skill 没有 §2.3 | 指令可信度下降，模型可能跳过弃权项 |
| 9 | 规则边界未裁决 | [REPORT.md 第 192 行](../REPORT.md#L192) 已指出 R-FIELD-003 的"使用 `_x/_y` 后缀列是否算歧义"在 mechanical detector 与 LLM 之间结论相反 | 同一规则在不同执行器下产生不同标签；详见 §4.2 的"级联和优先级"与"规则示例" |

### 1.2 P0：评测可复现性、记录与泄漏

| # | 问题 | 证据 | 影响 |
|---|---|---|---|
| 1 | 核心结果缺少产物 | `skill_results/`、`examples/`、`skill_results_naive/` 不存在；`detector/results/` 只有 90 条 detector 结果；README/docs 中对此类路径有 14 处引用；[REPORT.md 第 209 行](../REPORT.md#L209) 明说 DABench 原始轨迹已丢失 | Skill/wave2/DABench 的结果无法复算；报告里的最强结论只能引用"存档报告" |
| 2 | 报告数字互相冲突 | [README.md 第 72 行](../README.md#L72) 的 Skill 合成基准 1.000 vs [REPORT.md 第 180 行](../REPORT.md#L180) 的重跑 F1=0.809 | 对外声明与自述发现不一致；评审会最先问这里 |
| 3 | Skill 没有版本 | Skill frontmatter 只有 `name/description`，没有 `version`、`changelog`；`run_skill_review.sh` 也没记录模型、温度、Skill 哈希 | 无法确认"1.000"和"0.809"是不是同一份提示词；迭代后无法回滚 |
| 4 | Runner 不做契约校验 | [run_skill_review.sh](../scripts/run_skill_review.sh) 只判断 `claude -p` 退出码并把输出落盘；Skill 输出是 JSON 文本，外层又可能包着 CLI 的 JSON wrapper；没有 schema 校验、没有重试、没有隔离/重跑策略 | 模型输出格式漂移时会被静默当成结果；无法区分坏输出和改进后的提示词 |
| 5 | 标签泄漏 | [make_synthetic_benchmark.py 第 99 行](../scripts/make_synthetic_benchmark.py#L99) 在轨迹里写入 `metadata.tags/mutation`；文件名和 `trajectory_id` 直接编码错误类型/序号；运行器原样把文件交给 Skill | 即便模型"没引用 metadata"，它仍可看到文件名与 ID；合成基准的 Skill 分数不能作为真实泛化证据 |
| 6 | 没有版本控制 | 工作区不是 git 仓库（`git status` 返回 not a repository），没有 `.gitignore`；[Skill方案.md](Skill方案.md) 写 `skill_results/` 已 gitignore，但实际不存在该文件 | 无法审计"改了什么"、无法回滚；文档声明与仓库事实不符 |

### 1.3 P1：评测方法本身

| # | 问题 | 说明 |
|---|---|---|
| 1 | 合成基准已饱和 | 90 条上 detector、Skill、朴素 LLM 都 1.000；[REPORT.md](../REPORT.md#L190) 和 [对比实验报告.md](对比实验报告.md) 已承认。需要保留的独立测试集，不能把 wave2 既当发现机制的证据又当迭代测试。 |
| 2 | 词汇表不对称 | DABench 的 Skill 是 22 条规则，朴素 LLM 只有 19 个 error_type 名，差别主要来自多出的 R-EXEC-001/CONSIST-005/006；这不是"同一批规则判得更准"。 |
| 3 | 指标覆盖太窄 | [eval_skill.py](../scripts/eval_skill.py) 只算 primary 的 `(error_type, step_id)` 精确匹配；没有 step 归属正确率、证据真实性、coverage 完整性、abstention 校准、格式合规率、跨次稳定性、成本。 |
| 4 | 重复与方差没有制度化 | 只对 3 条轨迹做过一次复跑；没有固定 repeats、一致性指标和记录。 |
| 5 | 缺少对 "Skill 规则清单本身" 的对照 | 需要区分"给同样的规则但无 Skill 纪律/契约"和"什么都不给"；否则无法量化 Skill 的工程价值。 |

### 1.4 P2：文档、交付与仓库卫生

- [README.md](../README.md) 引用的 `AED_项目交付包.zip`、`examples/` 不存在；[package.py](../package.py) 的打包列表还包含不存在的 `examples` 目录。
- [scripts/run_dabench.sh](../scripts/run_dabench.sh) 硬编码 `python3.13`，而 README 写 Python 3.10+；README 未声明 `claude` CLI、标签泄漏/匿名化要求。
- 没有 `requirements`、测试、CI 或"一条命令复现"的烟雾测试；[demo/app.py](../demo/app.py) 只读预设结果，不验证结果 schema。
- 旧文档（[Skill方案.md](Skill方案.md)、[公开基准接入方案.md](公开基准接入方案.md)）仍写 19 条规则，和现行 22 条不一致。
- 报告中的数字没有统一的 "claim → artifact → command" 台账，后续任何改动都可能让文档再次漂移。

---

## 2. 排查方案（工作包 W0–W5）

原则：

1. **先冻结，再修复**：没有基线就无法判断改动是修 bug 还是换标准答案。
2. **先 "主张 → 产物 → 命令" 可追溯，再谈提升**。
3. **规格、提示词、执行器、评测器分离**：任何一层都不能悄悄变成另一层的事实源。
4. **盲评 + 留出版本**：评测输入不携带标签/文件名语义；迭代集与留出集分开。
5. **宁可先少规则，不要带病扩展 18 类**。

| 阶段 | 工作包 | 解决什么 | 必须产出的东西 | 完成判据（DoD） |
|---|---|---|---|---|
| W0 | 基线冻结与主张台账 | 现在没有任何可信起点 | git baseline + `.gitignore`；基准/Skill/标签的 SHA-256；`docs/claims_audit.md`；结果归档规则 | 干净 checkout 可重算 detector 的 90 条结果；所有 README/REPORT 数字都在台账中并有状态（可复现/缺产物/混淆/过期） |
| W1 | 规格与契约一致性 | 规则、文本、schema、结果格式互相漂移 | `scripts/validate_skill_assets.py`；`schemas/review-result.schema.json`；修好的 Skill v2 文本；级联/步骤/覆盖率约定 | 校验器 exit 0；规则数/元数据/级联在所有资产中一致；对好/坏输出各有一组校验用例 |
| W2 | 盲化输入与运行追踪 | 标签泄漏、结果不可追溯 | `scripts/sanitize_benchmark.py`；带 manifest 的 runner；输出 schema 校验/重试/隔离；匿名映射 | 输入无标签语义；每次运行有 manifest；100% 输出通过 schema；无泄漏扫描命中 |
| W3 | 评测协议与统计 | 分数不可比较、不可复现 | `eval/PROTOCOL.md`（冻结）；dev/holdout 划分；匹配词汇的基线；repeats + 一致性指标；成本/延迟记录 | 预先冻结协议；基线结果归档；报告含不确定性、版本、模型与限制 |
| W4 | Skill 工程化 | 手工同步 22 条规则不可持续 | 单一事实源 + 生成脚本；规则卡；校验器；规则准入门槛（见 §4） | 生成幂等；规则卡全部过校验；新增/修改规则必须走门槛 |
| W5 | 文档与交付卫生 | 链接、打包、数字失效 | 修复 README/REPORT/PPT 引用；可重打包；演示与复现指南 | 文档引用都指向存在的文件；包可生成；复现步骤在干净环境跑通 |

### W0 — 基线冻结与主张台账（先做）

1. `git init`，添加 `.gitignore`，提交当前工作区并打 tag（例如 `audit-baseline-20261222`）。
2. 建立 `docs/claims_audit.md`，每位作者/每条对外数字一行：

   | claim_id | 声称 | 出处 | 证据产物 | 重跑命令 | 状态 | 备注 |
   |---|---|---|---|---|---|---|
   | D1 | detector 90 条 P/R/F1=1.000 | README | `detector/results/` + `benchmark/labels.json` | `python3 detector/check.py ...` | 可复现 | 已复算 |
   | S1 | Skill 90 条 F1=1.000 | README | — | — | **缺产物** | 与 REPORT 的 0.809 冲突 |
   | S2 | wave2 Skill 27/27 | README | — | — | **缺产物** | 需重跑或降级为历史记录 |

3. **修改结果归档政策**：当前"结果目录 gitignore"直接导致证据无法审计。建议把每次正式运行的紧凑产物（结果 JSON + manifest + 评分报告）提交到 `eval/runs/<run_id>/`，只忽略临时大文件/密钥。DABench 若受 CC BY-NC 或体积限制，至少归档匿名化后的派生输入与评分产物，并注明获取方式。
4. 记录输入哈希与版本：

   ```text
   skill_sha256      .claude/skills/trajectory-reviewer/SKILL.md
   benchmark_sha256  benchmark/trajectories + labels.json
   detector_sha256   detector/rules.py + signals.py + check.py
   ```

5. **不要把 90 条合成基准再用作唯一验收集**：它是开发集，而且已饱和。W3 建留出集之前，所有结论都标"合成开发集结果"。

### W1 — 规格与契约一致性（先修 Skill，同时让工具链跟上）

建议实现的最小校验器检查项：

1. 规则集合：`SKILL.md` 的规则标题、`detector/rules.py` 的 `RULES`、`docs/错误分类体系.md` 的核心规则表，三处 ID 集合相等、元数据（error_type/category/severity）一致、顺序一致（或显式声明顺序无意义）。
2. 级联图：Skill、`rules.py`、`detector/README.md`、`README.md` 中的边集合一致；无自环；检查每条边与子规则的 abstain/false_positive/guard 是否矛盾（例如 `FILTER-001 → FILTER-002`）。
3. 计数与旧代号：禁止正文出现未定义的 `F1/FL1/AG2/ST1/DT1/C1` 等别名（或集中映射为等价规则 ID）；"19 条"是静态检查项。
4. 契约：`review-result.schema.json` 校验每个结果文件；`coverage.rules_checked` 与 `coverage.rules_abstained` 不交且并集等于 22 条；`abstentions` 与 coverage 一致；`finding_id` 唯一；`caused_by` 必须指向同结果内的 primary；secondary 不允许没有 `caused_by`。
5. 文档引用：README/docs 中的相对链接与文件名必须存在；`skill_results` 等缺失路径不能在正文以"已存在"口吻出现。
6. Skill 版本：frontmatter 中的 `version` 与 `CHANGELOG.md` 最后一项一致；生成型文件带 `DO NOT EDIT` 标记。

**为什么这比直接改 SKILL 文本更值得做**：现在的 19/22、旧代号、级联缺失不是孤立笔误，而是"规则后补时只改了部分副本"的必然结果；没有校验器会再次发生。

### W2 — 盲化输入与运行追踪

1. **匿名化基准**：
   - 输入 ID 改为随机 `case_<hash>`，文件名不编码类型与步骤；删除 `metadata`、`source` 等非必要字段；
   - 保留标签与映射在独立文件（不进入模型可读目录）；评分时再映射回来；
   - 用 `grep`/关键词扫描确认输入中不存在 `mutation`、`injected`、`clean`、`error_type/rule_id/label` 语义。
2. **Skill 侧纪律**（必须写进提示词）：只使用任务正文、代码、stdout、快照、答案与错误信息；不得使用 trajectory_id、文件名、metadata、注入/clean 标记、标签或目录名。若输入中混入，忽略且不得引用。
3. **Runner**：用 Python 版替换/包裹 shell runner，产生 `manifest.json`：
   - run_id/时间；Skill 版本与 SHA-256；benchmark 版本与哈希；提示词模板哈希；模型/版本、温度/参数、宿主/CLI 版本；重复次数；输出路径；
   - 解析输出前先做 JSON schema 校验；不通过时重试 N 次并隔离"坏结果"，而不是写入后假装成功；
   - 保留原始 wrapper 输出（含 usage，若可得）与解析后的结果两份；
   - 失败、空输出、引用标签都要在报告中单列。
4. **评分器**先读 manifest，再评分；拒绝从不同版本混起来的目录评分。把现有 `eval_skill.py` 的"缺失/损坏"逻辑扩展为 schema 不合规、coverage 不完整、标签泄漏命中三类。

### W3 — 评测协议

最小可用的协议应包含：

- **数据划分**：所有当前 90 条 + wave1 + wave2 标为 dev（已经被用来设计规则）；W3 采集/构造新的 holdout（真实轨迹优先、多错误轨迹、合成变体次之），冻结后才开始迭代。holdout 只用于最终报告。
- **对照**：
  1. 朴素 LLM：给同样的 22 个 error_type **名称**，同输出契约与同等预算；
  2. Skill：22 条规则 + 纪律 + 契约；
  3. 可选 ablation：规则清单直接贴进 prompt 但去掉"逐条覆盖/弃权/自校验"纪律，用来量化"Skill 工程约束"的贡献；
  4. detector 与 answer-only 作为机械/结果基线。
- **重复与稳定性**：至少对 dev 中一部分轨迹重复 3 次；报告一致率/Jaccard（primary 集合）与方差。随机化运行顺序，避免模型/缓存状态偏置。
- **指标**：保留 micro/macro/trajectory P/R/F1（与旧口径兼容）；增加 schema 通过率、coverage 完整率、step 归属正确率、弃权校准（应弃权时是否弃权/不应弃权时是否乱弃）、证据抽查有效率和成本/时长。
- **证据质量**：按 FunctionWeaver 的 0–3 rubric 思路，用两名独立评审盲评；分歧阈值到达时第三人裁决。必须标注这是 LLM/Agent 辅助评审，不是人类专家评审。
- **报告**：同时报告 Skill 版本、模型、每条件样本数、置信区间或 bootstrap 区间、成本、失败/坏输出数量与限制。

### W4 — Skill 工程化与规则准入

见下一节的架构。关键点是先把 Skill 变成"可生成、可校验的制品"，再讨论它怎么变好。

### W5 — 文档与交付

- 在 W0–W3 完成后统一回写 README、REPORT、PPT、docs 中的数字；以 claim ledger 为唯一入口。
- 修复缺失路径/打包问题；生成一个新 zip 并验证。
- 用干净目录 + 文档命令做一次"从零复现"：至少 detector 结果、eval 报告、demo 启动。

---

## 3. FunctionWeaver 调研：哪些内容可以迁移

FunctionWeaver 的要点（commit `17d4c5f`）：它把"前端产品化经验"拆成 evidence → candidate → Gate B/E → Experience Unit（EU）→ 索引 → Skill 路由注入，并用 rubric、隔离实验、运行台账来评估效果。它和 AED 的共同结构是：

```text
可审计的知识单元（EU / 规则）
        ↓
提示词/Skill 资产（不是知识本身）
        ↓
受控执行与评测
```

**AED 最该借的正是这个链条，而不是前端知识或路由器。**

### 3.1 可迁移资产（按价值排序）

| FunctionWeaver 资产 | 它提供什么 | 迁移到 AED 后的落点 | 建议 |
|---|---|---|---|
| `frontend-productization/experiences/*.md` + `experience-index.json` | 结构化单元：触发条件、风险、实践/反模式、验证、证据、置信度 | **规则卡 + 规则索引**：每条规则一张卡，记录适用条件、误报边界、证据要求、真实/合成案例 | **高价值**；字段映射见 §3.2 |
| `scripts/validate_frontend_productization_skill.py` | 资产一致性校验（ID、文件、证据路径、逃逸检查） | `scripts/validate_skill_assets.py` | **直接迁移并加强**；加上 rules.py/SKILL/docs/schema 四方一致性 |
| `extract-experience/SKILL.md` + `evidence-schema.md` + `templates/evidence-checklist.md` | 证据可追溯、Gate B→E、强证据、冲突仲裁 | **规则准入门槛（Gate R1/R2）**与新规则/新错误类型的登记流程 | **高价值**；这是 18 类扩展规则的必要条件 |
| `rubric-v3.md` | 冻结的 0–3 分评分锚点、N/A 规则、双盲评审、分歧裁决 | Skill 输出的质量 rubric：契约/定位/证据真实性/边界纪律/覆盖与弃权/去重级联 | **高价值**；注意它明确不是人类专家评审 |
| `experiment-protocol-v3.md` | 冻结协议、组间隔离、随机化、run ledger、成本、端点定义 | AED 的 Skill 评测协议、manifest、重复运行与留出集 | **高价值** |
| `frontend-productization/SKILL.md`（含 mandatory workflow / exception handling / non-negotiables） | 提示词里写清"不许猜、先读什么、失败怎么办、什么不可违反" | Skill v2 的强制工作流、盲检纪律、证据不足即弃权、不得捏造 | **结构性迁移**；不要复制 router 语义 |
| `.cursor/skills/frontend-productization/SKILL.md` + 根目录 canonical spec | 宿主入口很薄，权威内容只有一份 | 若未来在 Cursor/Claude Code 等多宿主复用：薄入口 + canonical skill | **中价值**；单宿主可先用生成脚本解决重复 |
| `extract-experience/prompts/regenerate-eu-corpus.md` | 可复用的批量重建/审计流程、停止条件和验证命令 | "重建规则目录/重新审计规则"的批处理流程 | **中价值** |
| `scripts/route_experience_units.py`、`dense-index.json`、`router-rules.json` | 按任务/阶段选 3–5 条经验，节省上下文 | **可选的"规则适用性预扫描"**（哪些证据存在、哪些规则可判） | **低价值/暂不迁移**；AED 必须先保证 22 条全覆盖，不能靠 Top-K 选规则 |
| 前端产品化经验内容、Rubric 里的前端维度 | 领域知识 | — | **不迁移** |

> FunctionWeaver 的结果也支持"不要急着搬 router"：其最终报告称 experience-skill 与 full-prompt 在质量上同处高质量区间，成本优势依赖任务。AED 现在缺的不是上下文节省，而是契约、证据与评测纪律。

### 3.2 EU 字段 → AED 规则卡字段

| FunctionWeaver EU 字段 | AED 规则卡对应字段 | 备注 |
|---|---|---|
| `id` / `title` | `rule_id` / `title` | 稳定 ID，不随措辞变化 |
| `tags` / `risk_severity` | `category` / `severity` / `tags` | 与 `rules.py` 元数据同源 |
| `triggers` | `preconditions` / "何时可判" | 例如"有 schema 与 distinct_values" |
| `risks` | `failure_mode` / 影响 | 帮助模型理解为什么要查 |
| `mature_practices` | `procedure` / 判定信号 | 检查步骤，而非泛泛而谈 |
| `anti_patterns` | `false_positive_boundary` | 直接对应 AED 的误报边界 |
| `injection.plan/coding/test` | （不迁） | AED 是一次性审查，没有计划/编码/测试阶段 |
| `injection.review` | `review_check` | 可映射为"检查时的自问问题" |
| `verification` | `required_evidence` / 验收检查 | 缺证据时必须弃权 |
| `evidence` | `evidence_cases` | 链接到正例、干净反例、真实轨迹、分类体系章节 |
| `confidence` | `confidence` / 规则成熟度 | 规则自身的置信度；与 finding 置信度分开 |
| 无 | `step_attribution` | AED 特有：实际步骤 vs 答案层虚拟 `s002` |
| 无 | `cascade_children` | AED 特有：根因→次生 |
| `stage_fit` | （不迁） | 同上，不是分阶段任务 |

### 3.3 可迁移的"门槛"机制（为以后加规则）

FunctionWeaver 的 Gate B（证据/链接完整性）和 Gate E（至少 2 条证据，至少 1 条 strong 或 partial+high，weak 不能单独支撑）可以映射为 AED 的规则准入门槛：

- **Gate R1 — 证据完整**：规则必须有分类体系章节 + 至少一个正例轨迹 + 至少一个干净反例/误报边界案例；所有引用文件存在且版本可定位。
- **Gate R2 — 晋升**：规则在 dev 集上能稳定命中，且对误报边界案例不报；detector 与 Skill 的定义一致；其 `step_attribution` 与标签约定一致；通过结构校验器。
- 未通过只能标 `candidate`，不能进入 Skill 的 22 条主清单。
- 加规则时同时检查：同 error_type 是否已被别的规则覆盖；与现有规则是否存在"同一现象双报"；是否需要更新级联表、abstain、示例和标签映射。冲突仲裁可借用 FunctionWeaver 的优先级思路：证据强度、严重度、触发条件具体性、阶段适配。

这与 AED 过去的教训直接相关：后补 3 条规则时没有同步更新 19→22、级联表、文档和评测标签，导致 Skill 重跑出现"标签错位"和 step 错误。**规则是不可变单元，修改要有证据和回归测试。**

---

## 4. Skill 重构方案

### 4.1 目标：一个版本化、可生成、可校验的 Skill 制品

```text
skill-src/                          ← 唯一事实源（人工编辑）
  SKILL.template.md                 ← 固定章节（角色、流程、纪律、输出契约）
  rules/
    R-FIELD-001.md ...              ← 22 张规则卡（front matter + 正文）
    …（P2 才启动 18 类扩展）
  VERSION
  CHANGELOG.md
        │  build_skill.py（幂等）
        ├─→ .claude/skills/trajectory-reviewer/SKILL.md   ← 生成产物，不手改
        ├─→ rules-index.json                             ← 给校验器/未来 router
        └─→ detector 规则元数据（或保留 rules.py 但校验器强制对齐）

schemas/review-result.schema.json   ← Skill 输出的唯一契约（envelope + finding）
scripts/validate_skill_assets.py    ← 跨资产一致性校验
scripts/validate_results.py         ← 结果 schema + coverage/级联/ID 不变量
scripts/sanitize_benchmark.py       ← 匿名化输入
scripts/run_skill_review.py         ← 版本化 runner + manifest + 重试/隔离
eval/PROTOCOL.md、rubric.md         ← 冻结评测协议与评分 rubric
eval/runs/<run_id>/                 ← 结果 + manifest + 报告（归档）
```

不用一开始就做 "experience unit → 运行时按需加载" 的路由；AED 的 Skill 需要 22 条规则全部在场。这里把规则拆成卡片，是为了**维护和治理**，生成的 SKILL.md 仍然包含全部规则。

### 4.2 Skill v2 必须补上的内容

（这些是 §2 W1 的具体化；建议作为 `SKILL.template.md` 的固定章节。）

1. **版本与变更记录**：frontmatter 增加 `version`（如 `2.0.0`）与 `changelog` 摘要；`allowed-tools` 若宿主支持，限定为只读工具；`description` 的规则数由生成脚本填充。
2. **盲检纪律**：只依据任务正文、代码、stdout、快照、答案、runtime_error；忽略 trajectory_id、文件名、metadata/mutation/clean 标记、目录名。不得把这些内容写进 finding。
3. **强制工作流**（像 FunctionWeaver 的 Mandatory Execution Workflow）：
   - ① 读入并规范化输入；检查 schema/snapshots/format/answer 的可用性；
   - ② 按 22 条规则逐条建立"可判/证据不足"清单；
   - ③ 只对证据充分者做判定并写 evidence；无证据的规则进 abstentions；
   - ④ 进行根因去重与级联归类，区分 primary/secondary；
   - ⑤ 按 output schema 自校验后输出 JSON。
   这一步把当前"先通读全轨迹"的松散纪律变成可验收流程。
4. **步骤归属表**：明确每类规则归到哪个 step。当前合成标签约定：
   - 代码层规则 → 发生错误操作的步骤（当前为 `s001`）；
   - 答案层规则（R-METRIC-002、R-CONSIST-001、R-CONSIST-005、R-CONSIST-006）→ 现有标签的虚拟 `s002`；
   - R-EXEC-001 → runtime_error 所在步骤。
   注意：`s002` 是标签约定，不是轨迹里真实存在的步骤；如果未来有多步骤轨迹，`s002` 会与真实步骤冲突，应在 P1 把"答案层步骤"改为 IR 中的显式字段（如 `answer_step_id`），并同步改标签/生成器/评分器。**先文档化，再迁移，别两头都改。**
5. **覆盖率的闭式定义**：
   - 22 条规则必须全部落入 `rules_checked` 或 `rules_abstained` 之一，两者互斥；
   - "轨迹里没有对应操作"算 `checked`（未命中），不放进 abstained；
   - 每条 abstention 写具体缺少的证据（例如"无 snapshots，无法比较过滤前后行数"），不允许笼统的"证据不足"；
   - 输出用校验器强制 `union = 22`。
6. **级联和优先级**：
   - 以 canonical 5 条边为准，补齐 `R-FIELD-001 → R-EXEC-001`；
   - 明确 `R-FILTER-001 → R-FILTER-002` 与"空结果不报 FL2"的冲突：建议**删除该边**或把它标为"仅当非空守卫通过时"，不要同时写两条相反规则；detector 也要同步；
   - 明确"独立根因各报一个 primary；同一根因只报一次；被级联的下游必须是 secondary 且 `caused_by` 指向直接上游"；
   - 对 R-FIELD-003 这类边界，先在规则卡写可判例子（`rename` 后使用语义列名算解决；直接使用裸 `_x/_y` 算歧义？还是反之？）并让 detector/Skill/标签一致，再进入评测。
7. **输出契约**：以 `review-result.schema.json` 为准（envelope 级 `schema_version`、`trajectory_id`、`findings`、`abstentions`、`coverage`；finding 内只保留 finding 自己的字段）。`span` 仅在代码层规则要求；答案层 finding 改用 answer/output 的证据片段，不要硬造"第 1 行"。如果保留 `finding_id`，校验唯一性；更稳妥的是让 Runner 生成稳定 ID、模型只输出局部 ID（或 `caused_by` 用局部索引）。
8. **规则示例**：给容易分歧的规则加 2 个短例子（1 正例 + 1 干净反例），优先 R-FIELD-003、R-FILTER-003/FL1/FL2、R-METRIC-001/002、R-CONSIST-005/006、R-EXEC-001。**示例集必须与 holdout 分开，不能把测试轨迹原文写进 Skill。**
9. **置信度一致性**：把 `confidence_level` 的阈值固定下来（例如 ≥0.9 high、≥0.7 medium、否则 low），校验器检查二者一致；规则默认置信度只在规则卡定义，模型不得随意提高。
10. **异常/失败行为**：证据不足或输入不完整时要 abstain 并说明；输出无法自校验时宁可少报，不允许绕开契约；这与 FunctionWeaver 的 "do not fabricate" 一致。

### 4.3 单一事实源的选择

**推荐（P1）**：规则卡 front matter 作为单一事实源，生成 SKILL.md、规则索引和 detector 的元数据。

- 优点：规则正文与元数据一起改；生成器保证数量/顺序/级联不再漂移；文档可生成或校验。
- 代价：需要一次性把现有 22 条迁移到规则卡；需要生成器测试。
- 迁移顺序：先做"校验器"（W1），让当前资产稳定；再做"生成器"，避免边搬边改。

**轻量备选**：不做生成器，只做校验器；SKILL.md 与 rules.py 仍手工维护。适合马上要交报告、没时间搬 22 条的情况，但 P2 加 18 类扩展规则前应改回生成式。

### 4.4 规则卡建议格式（示例）

```yaml
---
rule_id: R-FILTER-003
error_type: FILTER_CASE_SPACE_MISMATCH
category: filter
severity: major
title: 过滤字面量与数据仅大小写/空格不同
preconditions: [schema.distinct_values 可用且 values_complete=true]
abstain_if: [无 distinct_values, 值枚举不完整]
step_attribution: code_step
procedure: 精确匹配不到，但 strip/lower 后命中唯一取值时报告
false_positive_boundary: 业务上确实区分大小写；两个规范化后取值碰撞
cascade_children: [R-FILTER-001]
finding_confidence: 0.95
evidence:
  - taxonomy#FL3
  - case: dev/...
examples:
  positive: |
    df[df["region"] == "north"]   # 数据为 "North"
  negative: |
    df[df["region"] == "North"]
verification:
  - 过滤字面量不在 distinct_values
  - 规范化后可匹配
status: active
---
正文：简短解释为什么这是错误、如何取证、与相邻规则的区别。
```

> 这张卡里没有 `injection.plan/coding/test`——那是 FunctionWeaver 场景的字段，不适用于一次性审查。`evidence` 的 `case:` 只引用 dev 示例，验证 holdout 不落入示例文件。

### 4.5 分阶段落地

| 阶段 | 内容 | 预估 | 退出条件 |
|---|---|---|---|
| **P0** | git baseline、claim ledger、修 Skill 文本（22/旧代号/级联/步骤/覆盖/盲检/版本）、结果 schema、校验器、匿名化 runner；对 90 条做一次匿名化 smoke run | 1–2 天 | 校验器通过；90/90 输出 schema 合法；无标签泄漏；README/REPORT 数字与台账一致或写明"缺产物" |
| **P1** | 单一事实源/生成器、规则卡（含正反例）、规则准入 Gate R1/R2、rubric + 双评、留出集与匹配词汇基线 | 3–5 天 | 生成幂等；22 卡片齐全；holdout 冻结；重复运行一致性报告 |
| **P2** | 扩 18 类扩展错误、更多真实轨迹、跨模型稳定性、成本优化、宿主适配（Claude/Cursor/DSH 等） | 按需 | 每条新规则过 Gate R1/R2；不污染 holdout |
| **暂不做** | Router/Top-K 注入、stage injection、前端经验内容 | — | 等 22+ 条规则的全量检查成为瓶颈再评估 |

### 4.6 我在 P0 会具体改哪些地方

- `.claude/skills/trajectory-reviewer/SKILL.md`：上面的 1–10 条；保留规则正文但统一编号、去掉旧别名、补级联、加工作流/盲检/步骤/覆盖；frontmatter 版本 + changelog。
- `schemas/`：新增 `review-result.schema.json`，并让 `finding.schema.json` 与 envelope 的字段职责不重叠；`trajectory.schema.json` 的 `task` 增加 `format`。
- `scripts/`：`validate_skill_assets.py`、`validate_results.py`、`sanitize_benchmark.py`、Python 版 runner（可先调用现有 shell 思路，但加 manifest）、必要时改 `detector/check.py` 以产出符合新 envelope 的结果。
- `docs/`：`claims_audit.md`、更新 `Skill方案.md`/README/REPORT/PPT 中的数字与引用。
- `.gitignore`、版本/tag。**不碰** `benchmark/` 的内容与标签，只做匿名化派生输入，以保证旧分数仍可对照。

---

## 5. Skill 评测协议与 rubric（建议稿）

### 5.1 条件

| 条件 | 输入 | 输出 | 目的 |
|---|---|---|---|
| Skill 22 + 纪律 | 22 条规则 + 工作流 + 契约 | findings JSON | 主方法 |
| 朴素 LLM（22 词表） | 22 个 error_type 名称 + 契约 | findings JSON | 同一词汇表下的下限/对照 |
| 规则直贴（可选） | 22 条规则 + 契约，无强制工作流/自校验 | findings JSON | 隔离"Skill 工程纪律"的贡献 |
| detector | 轨迹 IR | findings JSON | 零模型、确定性基线 |
| answer-only | 答案 vs clean 答案 | 对/错 | 只看结果的天花板/下界 |

所有输入先匿名化；所有条件使用同一批输入、同一输出 schema、同样的上下文预算（若模型有差异，记录）。每次运行要有 manifest。

### 5.2 指标

- 既有：micro/macro P/R/F1（只计 primary，按 `(error_type, step_id)` 一对一）；轨迹级召回；clean 误报；弃权次数。
- 新增：schema 通过率、coverage 完整率、step 归属正确率、abstention 校准、证据抽查有效率、primary 集合跨次一致率（Jaccard）、失败/坏输出率、平均 token 与延迟。
- 所有检出率给出样本量与区间（至少 Wilson 或 bootstrap）；不能只报一个点估计。
- 报告要分 dev/holdout，不能混在一起讲。

### 5.3 输出质量 rubric（借用 rubric-v3 的形式）

每项 0–3，独立评审；任何一项相差 ≥2 分或总分差 ≥15/100 时第三人裁决；评审只看匿名输入与输出。

| 维度 | 3 分锚点 | 0 分锚点 |
|---|---|---|
| 契约合规 | JSON 通过 schema，必需字段/枚举/coverage 全部合法 | 解析失败或大量缺字段 |
| 定位准确 | 错误类型、step、行/答案位置与真实根因一致 | 位置或类型系统性偏离 |
| 证据真实 | 每个 finding 的引用都能在输入中复核且支持规则条件 | 编造引用/证据与结论不匹配 |
| 边界纪律 | 不触发已知误报边界、不报风格/领域知识问题 | 系统性越界，clean 上频繁误报 |
| 覆盖与弃权 | 22 条全部落账，弃权理由具体且只在缺证据时用 | 漏记覆盖、笼统弃权或把不确定藏起来 |
| 去重与级联 | 每个根因一个 primary；secondary 的 caused_by 与级联正确 | 重复、错误链接或把根因标成次生 |

> FunctionWeaver 明确声明其 Endpoint B 不是人类专家评审；AED 的报告也必须同样写清评审者身份、盲法和分歧处理，不能把 LLM 评分当人工金标准。

---

## 6. 建议的下一步（按顺序执行）

1. **今天**：`git init` + 基线提交/tag；写 `claims_audit.md`；把缺失的 `skill_results`/wave1/wave2/DABench 状态标清；确定结果归档规则。
2. **下一步（P0）**：先加校验器并修 SKILL 文本与 schema；建匿名化输入和带 manifest 的 runner；对 5–10 条 smoke 验证 schema/盲检/覆盖率，再跑 90 条。
3. **同时**：把 README/REPORT 里 Skill 的 1.000 与 0.809 的关系写清楚；在未重跑前不要把 Skill 结果继续当"已复现"。
4. **然后（P1）**：做规则卡/单一事实源；给 22 条规则各找 1 个正例 + 1 个反例（来自 dev）；冻结 holdout；加匹配词汇的基线。
5. **最后（P2）**：再扩 18 类扩展规则。每加一条走 Gate R1/R2；不要先扩规则再补证据。

如果只允许做一个改动：**做单一事实源 + 校验器 + 盲化评测**。只改 Skill 文字不解决问题，因为下次规则更新还会再漂移。

---

## 7. 快速自检命令（当前状态）

```bash
# 1) 规则数与旧代号
grep -nE "19 条|19个" README.md docs/*.md .claude/skills/trajectory-reviewer/SKILL.md
grep -nE "\b(F[0-9]|FL[0-9]|AG[0-9]|ST[0-9]|DT[0-9]|C[0-9])\b" .claude/skills/trajectory-reviewer/SKILL.md

# 2) 复查 detector 与评分（当前可复现）
python3 detector/check.py --benchmark benchmark --out /tmp/aed_detector_results
python3 scripts/eval_skill.py --benchmark benchmark --results /tmp/aed_detector_results --out /tmp/aed_eval.md

# 3) 找出缺失的结果/示例引用
grep -rn "skill_results\|examples/" README.md REPORT.md docs/ | head -40

# 4) 标签泄漏检查（当前 benchmark 中 metadata 与文件名均含错误类型）
grep -rho '"mutation"\s*:\s*[^,}]*' benchmark/trajectories/*.json | sort | uniq -c | head
ls benchmark/trajectories | head
```

这些命令在 P0 完成后应变成脚本的一部分，而不是每次靠记忆执行。
