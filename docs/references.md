# 参考文献

> 按 GB/T 7714 顺序编码制整理。所有条目的题名、作者、年份均已通过 arXiv 页面核实（2026-12-19）。
> 会议/期刊收录信息以正式出版为准；标注 "arXiv 预印本" 的条目尚未（或未确认）正式发表。

[1] LIGHTMAN H, KOSARAJU V, BURDA Y, et al. Let's verify step by step[EB/OL]. arXiv:2305.20050, 2023.

[2] ZHENG L, CHIANG W L, SHENG Y, et al. Judging LLM-as-a-judge with MT-Bench and Chatbot Arena[EB/OL]. arXiv:2306.05685, 2023. (NeurIPS 2023 Datasets and Benchmarks Track)

[3] HU X, ZHAO Z, WEI S, et al. InfiAgent-DABench: Evaluating agents on data analysis tasks[EB/OL]. arXiv:2401.05507, 2024. (ICML 2024)

[4] CHRISTIANO P, LEIKE J, BROWN T B, et al. Deep reinforcement learning from human preferences[EB/OL]. arXiv:1706.03741, 2017. (NeurIPS 2017)

[5] OUYANG L, WU J, JIANG X, et al. Training language models to follow instructions with human feedback[EB/OL]. arXiv:2203.02155, 2022. (NeurIPS 2022)

[6] UESATO J, KUSHMAN N, KUMAR R, et al. Solving math word problems with process- and outcome-based feedback[EB/OL]. arXiv:2211.14275, 2022.

[7] WANG P, LI L, SHAO Z, et al. Math-Shepherd: Verify and reinforce LLMs step-by-step without human annotations[EB/OL]. arXiv:2312.08935, 2024.

[8] CHEN X, LIN M, SCHÄRLI N, et al. Teaching large language models to self-debug[EB/OL]. arXiv:2304.05128, 2024. (ICLR 2024)

---

## 引用位置对照（写报告时使用）

| 编号 | 用途 |
|---|---|
| [1] | 背景/动机：过程监督优于结果监督（"过程检查 > 只看答案"的理论锚点） |
| [2] | 方法：LLM-as-a-judge（skill 的 LLM 执行器 + 朴素 LLM 基线的方法学依据） |
| [3] | 实验：DABench 公开基准数据与评估口径 |
| [4][5] | 讨论/未来工作：奖励模型与 RLHF 的出处（兑现立项"奖励模型对比"承诺的定位） |
| [6][7] | 未来工作：过程奖励模型（PRM），作为"规则驱动（无训练） vs 奖励模型（有训练）"的对照对象 |
| [8] | 相关工作：LLM 检测并修复代码错误的谱系（`suggested_fix` 的定位） |
