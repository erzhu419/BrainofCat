# O2O-DPS 最新诊断与执行计划

审查日期：2026-09-21。固定仓库提交：`cde48da22c774ddb3e020531e8a47f9c1229852e`。

## 证据边界与核心结论

本次读取 GitHub 最新报告和源码；未取得服务器原始逐 seed 产物，未重新运行 native bridge/HPC，未执行游戏内实验。本文的实验数值来自仓库报告；代码结论来自所列函数；实施建议不是已经完成的工作。随附 JSON 仅为报告数值算术与下一轮实验提案。

不能继续概括为“仍然不如 Cat/Contra/Contra_new”。2026-09-20 的 V8 报告首次给出了固定模型内的非零、独立 held-out 正结果：两波 `multi_two -> single_long`、`live_bonereaver`、选定 Rage Potion loadout 下，候选平均有效伤害 19,376.12，Cat 17,052.97，部署 Contra 13,268.21，Contra260817 13,593.44。候选相对 Cat +2,323.15（+13.62%），报告的配对正态 95% CI 为 [1,859.26, 2,787.03]；四策略 1,024/1,024 lanes 完整。

这不是完整 Upper Kara、跨装备或游戏实战优势；也不是已经识别出短 CD 循环本身的收益。V8 使用未独立重新优化爆发规划的原始基线，必须进一步分解。

## 1. 最新结果谱系

- 旧 September 13 八臂/Horizon：受限场景，未超过 Cat。不能继续作为所有新版本的当前结论。
- V6：309 个候选，训练最好相对 Cat +637.54，独立 selection +142.73，区间 [-219.69, 505.16]；冻结 exact Cat。冻结策略超过 Contra 的部分不能归给已被拒绝的新候选。
- V7：每个 loadout 一个 Cat 零点加 36 个非零程序；所有非零候选在 proposal 数据上都差，最终与 Cat 逐 seed 相同。
- V8：真实 Cat 访问状态上的有序 ActionPlan 分支，经提案、selection、held-out 分离后，得到一个非零正结果。
- V9：已存在 frozen-parent append contract/teacher/distiller/selection 源码。本次没有看到可替代 V8 结论的已发布 V9 运行结果，不能以文件存在宣称执行完成。

来源：`UPPER_KARA_CAUSAL_V5_V6_2026-09-19.md`、`UPPER_KARA_CAUSAL_V7_2026-09-20.md`、`UPPER_KARA_CAUSAL_V8_2026-09-20.md`、`upper_kara_cat_action_plan_append_contract_v9.py`。

## 2. V7 为什么失败，而 V8 为什么是方法上的进步

V7 不是开放序列搜索：每波强制 BT/WW/Slam 各一次；两波排列为 6×6；固定目标顺序；第一波固定 Cleave、第二波固定 HS；不能省略、重复、自由调整长度；不可用时保持 cursor 并等待。报告明确指出 expert/offline guide 当时主要提供 provenance IDs，实际动作没有参与生成。因此其失败不能被解释为原始 expert-guided improvement 方法已经充分尝试且失败。

V8 的获选策略只有一步：第一波两个活目标，Death Wish 已就绪，Cat 当前建议 Battle Shout(25289) 时，将 GCD 改成 Death Wish(12328)，queue 改成 Cleave(20569, tag 1)，其他决策继续同一 Cat session。它保持 exact Cat 零点，不要求执行一段固定循环。这是首次清晰体现“保留 expert、只改值得改的地方”。

不要将最新活动管线的诊断退回旧 13D 参数类。旧 13D 的表达缺口仍可用于历史解释，但不足以解释 V8 当前运行。

## 3. 下一轮首先做收益归因，而不是追加同一结果到显著

统一 build、inventory、初始 Buff/资源、环境和执行模型，冻结下列 arms：

| Arm | 改动 |
|---|---|
| A0 | exact Cat |
| A1 | V8 同一个可观察触发条件，仅替换 Death Wish，保留 Cat 原 queue |
| A2 | 同触发条件，仅修改 Cleave queue，保留 Cat 原 GCD |
| A3 | 冻结 V8 完整组合，必须与原程序一致 |
| A4 | Cat 加同等可观察爆发/queue 规划，不增加其他循环改动 |
| A5/A6 | 两个 Contra 的短 CD 控制器，加相同资源与爆发规划作补充对照 |

主比较仍保留原始三套 expert；补充对照用于解释来源，不是把原基线换掉。A2 的组合必须在真实有序执行下验证，不能因为两个动作单独 legal 就假定同时执行合法。

交互项：`I = J(A3) - J(A1) - J(A2) + J(A0)`。

保留 DW 的使用时间与有效覆盖、战斗怒吼的使用/覆盖、Cleave 请求/接受/激活/实际主手结算、怒气、白字、各波伤害与时长。测试起始已有 Battle Shout、队友提供相关 Buff、DW 不可用、不同目标存活期等情况。它们可能决定该 guard 是否有机会触发。

所有新结果应来自新冻结实验；已经公开并用于设计的 V8 held-out 不再充当新策略的 untouched confirmation。选择一次性固定预算，或预先设计有效的序贯统计，不采用“追加直到 p<阈值”。

## 4. 三个源码级契约风险

### 4.1 exact Cat 是适配器同构，不是原插件 Lua 的完整客户端复现

`upper_kara_imported_incumbent_program_v1.py` 复用 Python state mapper、source adapter、preflight、ordered-sink resolver，再投影为 ProgramDecisionV1。它不是直接执行原始 Lua VM。文件明确省略仅记录为 sidecar 的 Cat Slam CVar 调用，无法表达的其他路径拒绝。

应分开记录：same-parent adapter identity、simulator action semantics、原始 Lua API shim parity、真实客户端 acceptance/outcome parity。前一项通过不自动证明后一项。

### 4.2 当前 V8 回放是 needs_input 驱动，不能当作已验证外生按键时钟

`NativeDynamicV3ActionProgramReplayV1.replay` 通过 load_dynamic_v3/load_dynamic_v3_precombat 加载，依赖 `_advance_to_input`、GCD 消耗决策和 `bridge.wait` 前进。当前所读执行路径没有调用统一外生 press-clock 配置/finish-press。`upper_kara_imported_incumbent_program_v1.py` 另有 100ms source reentry proxy。

同一 replay interface 是有效的模型控制，不等于相同物理按键机会。保留 E0 原模型用于复现；增加 E1 外生按键网格/实测抖动模型，测试排序是否保持。E0 正结果不因此自动作废，但不能直接授权 E1/实战声明。

### 4.3 残差 latch 在返回决策前已写入 executed

`DevelopmentTwoWaveCatResidualSequenceSessionV1.__call__` 检查动作静态 legal/ready 后即执行 `_executed.add(key)`，然后才把计划返回给外部 executor。冻结契约却描述为 once-after-execution。

当前 full replay 会把执行失败记作 INVALID，且报告称 held-out 无失败，所以该发现本身不证明 V8 统计错误。但是一旦移植到允许拒绝、延迟 queue 或重试的客户端，这个状态机会把“选中了”误当“执行了”。

修复：PROPOSED → SUBMITTED → ACCEPTED/PENDING → CONFIRMED/REJECTED。针对完整计划定义 commit point，记录每个 sink；部分成功不能盲目重发，失败也不能盲目永久跳过。不得把队列请求 accepted 当成已经造成伤害；也不应把正常 miss 当作没有执行。

来源：`causal_action_program_v1.py`、`upper_kara_imported_incumbent_program_v1.py`、`development_two_wave_cat_residual_sequence_v1.py`。

## 5. 当前两波环境的具体边界

`upper_kara_heterogeneous_two_wave_case_v1.py` 明确由不同 raid 的 multi_two 与 single_long 拼成；它不声称历史相邻。

第二波开放时间由第一波模型 `idle_advance_horizon_ms` 决定，字段标注 `FIRST_WAVE_FROZEN_MODEL_HORIZON`，而不是实际 first-wave completion + travel。因此现有结果展示的是一个持续状态、固定开放日程的两波模型，不是一般事件驱动副本路线。不能假设提前清掉第一波会提前进入下一波。

背景伤害来自固定/remapped schedule。迟到前的队友伤害被汇总为 arrival 时的 catch-up；visible-but-out-of-range 分支受全局 attackability bit 限制。学习的队友响应模型与白字预测头不能被自动视为已用于本次 V8 结果。

下一版应分别建模：目标自身免疫/存活、每个行动者的攻击资格、玩家可观察性；以及 route-driven start = predecessor completed + travel/preparation。保留 scheduled encounter 模式，因为固定日程也可能是某类合法环境，但必须说明。

校准注意：候选自身 Sunder、削骨、队友外生减甲分开，避免重复计算。个人有效伤害提升不能单独证明团队清怪时间改善；需报告每波/整段真实模拟完成时刻。

## 6. V9 应怎样接着做

复用已有 V9 fixed-parent append 代码：冻结 V8 build/loadout/parent，在父策略实际访问的状态上搜索追加步骤，所有改进相对父策略评价，同时继续报告相对原 Cat/Contra 的结果。

第一轮只增加一个经过独立 selection 的步骤。追加子代不能仅因为在自己的 proposal 数据上优于 Cat 就淘汰更好的 V8 父策略。

需要检查 append-only 的局限：若前置步骤永远不满足，后续步骤可能一直不被考虑；要区分严格顺序依赖与彼此独立的机会规则。不能把“第一步等不到”设计成“全部后续优化失效”。

V8 distiller 当前只接纳具有 Cat GCD 的 teacher 标签。这适合作为第一版，但限制了 Cat WAIT 状态下的 queue/off-GCD/短等待探索。扩展时遵守相同物理按键与合法性，不制造额外决策机会。

不要强求每一个新增规则都显著；开发集合可用于探索与留优，但最终评价必须使用新样本，并限制反复利用同一验证集。不要将一次随机 continuation 的正返回值当作真实 Q 优势，保留方差与跨起点信息。

## 7. 泛化和计算计划

分四类独立报告：
1. 新 RNG seeds、相同两波/同构筑；
2. 新来源波次/新 raid、同构筑；
3. 新构筑和装备机制；
4. 新执行条件及实机。

256 seeds 只支持第一层，不是 256 个独立真实 raid。六个预定到达点是离散敏感性面板，不自动涵盖任意迟到和移动行为。

先按单/双/多目标、短/中/长、护甲/团队强度选择一个有限开发 panel，再扩完整来源登记。已支持波次实际运行；其余保留 NOT_RUN/UNSUPPORTED/FAILED，不能伪造零分、丢行，亦不能要求历史 exact checkpoint 作为所有模型内搜索的前提。

计算上保留已完成的分片与 compact-v2 优化。V6 报告训练 621.4 秒说明“完全未用服务器搜索”的旧诊断已失效。优先缓存完整请求/执行模型/随机化身份匹配的 baseline，减少重复序列化，记录 CPU-seconds per valid rollout。不要用满核率替代有效实验吞吐，也不要此时重写 Go。

跨 potion 的 derived seed 依赖 request identity；它们目前不是严格共用事件随机流的比较。不应由此次 winner 断言 Rage Potion 优于其他 potion。后续将随机化 block 与处理条件身份分离，并明确随机流耦合方式。

## 8. 下一轮交付顺序

1. 建立 CURRENT_STATUS：把旧状态页、V6/V7 的零残差、V8 正结果和未运行 V9 分开，链接到唯一权威版本。
2. 固定并复现 V8 原模型的结果和零残差；保留必要的逐 seed 指标/程序/环境/执行器身份。
3. 运行 A0–A6 归因与补充强对照；输出效果来自哪里，不先扩大到所有装备。
4. 验证共同按键模型与 latch commit 契约；报告与 E0 的区别，不覆盖旧结果。
5. 复用 V9 搜索单步增量，并开展新波次 panel；父策略和 Cat 均保留。
6. 将 fixed-calendar 与 event-driven route 分开，再扩多构筑/全本。
7. 有明确待验证机制时做小范围实机测试；Shadow 只评价状态与执行差异，不把未执行候选的建议当作真实收益。

## 源码与报告索引

均固定到上述 commit，仓库内路径如下：
- UPPER_KARA_CAUSAL_V5_V6_2026-09-19.md
- UPPER_KARA_CAUSAL_V7_2026-09-20.md
- UPPER_KARA_CAUSAL_V8_2026-09-20.md
- DEVELOPMENT_CORRECTION_PROGRESS_2026-09-13.md
- o2o_dps/upper_kara_cat_action_plan_teacher_v8.py
- o2o_dps/upper_kara_cat_action_plan_distiller_v8.py
- o2o_dps/upper_kara_cat_action_plan_remote_worker_v8.py
- o2o_dps/upper_kara_cat_residual_paired_eval_v8.py
- o2o_dps/upper_kara_cat_action_plan_append_contract_v9.py
- o2o_dps/upper_kara_imported_incumbent_program_v1.py
- o2o_dps/causal_action_program_v1.py
- o2o_dps/development_two_wave_cat_residual_sequence_v1.py
- o2o_dps/upper_kara_heterogeneous_two_wave_case_v1.py
- o2o_dps/upper_kara_heterogeneous_two_wave_remote_v7.py
