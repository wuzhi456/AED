# DABench 评测与消融报告

- 轨迹：88 条（data\dabench_run）
- 答案级：求解者正确 **49/88**（0.557）——错误 39 条

## 过程级：skill vs 朴素 LLM（同一批轨迹）

| 指标 | trajectory-reviewer skill | 朴素 LLM（无清单） |
|------|--------------------------|---------------------|
| 检出率（答案错中被报） | 0.795 | 0.026 |
| 疑似误报（答案对中被报） | 0.531 | 0.122 |
| 检出条数 | 31/39 | 1/39 |
| 疑似误报条数 | 26/49 | 6/49 |
| primary findings 总数 | 57 | 7 |
| 弃权总次数 | 684 | 7 |
| 结果缺失 | 0 | 0 |

### skill 侧待核验明细（漏检 / 疑似误报）

- traj_7：漏检 
- traj_133：漏检 
- traj_144：漏检 
- traj_214：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_222：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_249：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_282：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_309：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_310：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_376：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_415：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_423：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_424：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_428：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_432：漏检 
- traj_495：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_496：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_521：漏检 
- traj_549：漏检 
- traj_550：漏检 
- traj_572：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_574：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_604：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_665：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_669：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_673：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_674：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_690：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_724：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_725：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_726：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_734：FP? （ANSWER_INCOMPLETE_FORMAT）
- traj_743：漏检 
- traj_759：FP? （ANSWER_OUTPUT_MISMATCH）

### 朴素 LLM 侧待核验明细

- traj_7：漏检 
- traj_39：FP? （ANSWER_OUTPUT_MISMATCH）
- traj_70：漏检 
- traj_77：漏检 
- traj_109：漏检 
- traj_111：漏检 
- traj_118：漏检 
- traj_124：漏检 
- traj_125：漏检 
- traj_133：漏检 
- traj_137：漏检 
- traj_142：漏检 
- traj_144：漏检 
- traj_177：漏检 
- traj_178：漏检 
- traj_210：漏检 
- traj_220：漏检 
- traj_224：漏检 
- traj_271：漏检 
- traj_273：漏检 
- traj_275：漏检 
- traj_297：漏检 
- traj_300：漏检 
- traj_308：漏检 
- traj_309：FP? （ANSWER_OUTPUT_MISMATCH）
- traj_363：漏检 
- traj_376：FP? （ANSWER_OUTPUT_MISMATCH）
- traj_431：漏检 
- traj_432：漏检 
- traj_495：FP? （ANSWER_OUTPUT_MISMATCH）
- traj_521：漏检 
- traj_523：漏检 
- traj_549：漏检 
- traj_550：漏检 
- traj_575：漏检 
- traj_619：漏检 
- traj_656：漏检 
- traj_662：漏检 
- traj_669：FP? （ANSWER_OUTPUT_MISMATCH）
- traj_722：漏检 
- traj_723：漏检 
- traj_725：FP? （ANSWER_OUTPUT_MISMATCH）
- traj_733：漏检 
- traj_743：漏检 
