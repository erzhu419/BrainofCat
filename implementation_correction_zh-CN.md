# O2O-DPS：关键路径纠偏、Cat 差距诊断与下一轮执行单

审查日期：2026-09-13  
审查提交：`57c5cec514894f46fcb722ff3d5384ae02fa5bec`  
对应前版：`implementation_plan_zh-CN.md`（2026-09-12，基于 `8ea0564…`）

本文是实施补充，不覆盖原计划、历史数据、实验结果或冻结协议。新模块/产物名均为建议，除非注明已有。
本次读取 GitHub 的当前报告、候选/专家/更新器/严格历史 runner 等源码；没有访问用户服务器、
D: 盘、当前游戏客户端或实际 offline_data，没有运行 DPS 仿真。附带 Python 只验证两段 queue
公式的一个反例，不是完整策略验证。

## 1. 结论

最终架构仍符合原目标；实施关键路径发生了偏移：精确历史窗口重放和证据资格修复占据了
搜索之前的串行路径，而策略改进、整波开发表、跨波规划、蒸馏尚未形成可运行闭环。
不能据 8 个参数向量的负结果判定 expert-guided optimization 失败，也不能把一项 exact
历史任务的 0/9 推广为所有模型定义仿真都不可运行。

已落实的工作应复用：历史 build catalog、201 个开发支持 build 与 64 个代表、5 个历史行为
原型及决策-build 因果连接、有序 sink、因果 policy projection、动态目标/团队接口、更新器 v2
调用链、轻量实机 checkpoint。不要重复设计这些接口。

但真实历史精确性不是可改标签获得的。旧 9 行继续 partial；任何新开发域必须有独立的
场景定义、初始化、机制支持、终止规则和不确定性声明。

## 2. 四种资格必须分开

| 任务 | 必要条件 | 不应设为普遍前置条件 |
|---|---|---|
| 模型定义的开发搜索 | 自洽、完整、可重复的仿真初始化；范围内机制/动作可执行；非预知 policy；完整结算 | 同一次旧实战的精确 checkpoint、所有历史玩家 build、真实 superiority |
| 不确定性下仿真比较 | 多个有依据的参数/起点分支，同分支 matched comparison，独立验证 | 所有参数只有一个已知真值 |
| 指定历史窗口的精确重放 | 该窗口数据可识别、时钟与单位连接、足够 checkpoint、受支持的恢复语义 | 其他窗口的观测不能代替本窗口 |
| 部署与真实优越性 | 执行兼容、适用域校准、真实验证、回退与版本检查 | 开发比较通过本身不授权 |

建议新增一个独立开发入口，例 `development_wave_case_v1`，不修改严格历史 runner 的资格。
已有 `historical_fury_source_bound_prototype_smoke_runner_v3` 明确只接受 strict-prefix EXACT
HP，是精确历史任务的契约；不要强塞模型 HP 使其通过，也不要将它复用为所有训练的唯一入口。

### 开发 case 最小内容

```text
scope = MODEL_DEFINED_DEVELOPMENT | UNCERTAINTY_ENSEMBLE
source_wave_ref / source_build_ref
initial_state_mode = CONTROLLED_RESET | SIMULATED_PREFIX | MODEL_DISTRIBUTION
character / gear / talents / skills / inventory
initial rage / stance / timer / queue / aura-proc state
per-target max/current HP / armor / lifecycle / introduction
team-background rule / source ownership
execution-model version and common action opportunities
mechanics support and explicit hypothesis parameters
policy-observation projection
terminal predicate / watchdog / failure accounting
seed / scenario / code / model identities
historical_exact = false
real_superiority_authorized = false
deployment_authorized = false
```

完整的仿真初始状态是实验设计，不是历史观测。不能把不存在的精确历史数值填回原数据。
队友可以先用声明假设的外生时间过程与合法 retarget，再与响应式模型比较；不必先训练出
全队完整控制器。不同模型的排序不稳定时，升级校准优先级，不发布稳定优势结论。

## 3. 已确认的 Cat 候选表达差异

当前 `FuryCatGapControllerV1` 的保怒主要取 max；`CatFurySourceAdapter` 双手动态模式
会累加基础保留和即将就绪的技能费用。

在以下指定状态：双手、单目标、目标 50% 血、80 怒、尚无 queue，BT/WW 均就绪，
HS 费用 15，WW 费用 25，Cat 动态英勇与 WW 开启：

```text
Cat reserve = 15 + 15 + 30 + 25 = 85
Cat condition = rage > reserve -> 不新排英勇

candidate reserve = max(base, 30+15, 25+15)
base in {35,40,...,75}
candidate reserve in [45,75]
candidate condition = rage >= reserve -> 全部排英勇
```

附带脚本覆盖相关的 base × cancel-margin × reserve-window 共 378 个组合；因为没有
既有 queue 且两个 CD 都为零，后两个轴不改变结论，其他轴也不影响此 queue guard。
这证明候选参数空间在这个状态不包含 Cat 的决策；不能证明 Cat 在该状态价值更高，也不能
证明这个状态就是实测 -0.701% 的原因。需要实际访问频率和反事实价值诊断。

其他固定限制：`use_death_wish=False`；单/多目标 BT/WW 优先级只有固定二选一；queue
取消与斩杀切换规则有不可关闭的固定部分；部分费用仍写死；跨波物品/饰品/工兵/换装不在
该 13 维范围内。旧 8-arm 与未执行的新 13 维搜索不是同一实验，归因时不可混用。

### 零残差 Cat 作为必须保留的候选

新增 `cat_residual_policy_v1`（建议名），残差为零时直接执行同一个 Cat controller，
不重新手译一套“近似 Cat”。保留其完整内部记忆、sink 顺序、停止/等待语义。

验收：相同仿真输入、相同执行模型与随机流下，Cat 与零残差包装的命令序列、状态、有效
伤害和终止结果一致。零残差回退给出的是开发基准，不是新策略现实不劣的证明。

残差优先开放：加法保怒的偏移；queue/cancel 的可选规则；BT/WW 条件化顺序；猛击与双手
swing/主技能窗口；短波终点处资源价值；已支持主动效果。物理按键机会和 queue 窗口在所有
策略间固定，WAIT 是选择而不是给候选额外执行频率。

## 4. 先解释现有负结果，再投入更大搜索

建议 `value_gap_attribution_v1`（新产物）记录：

- 第一次语义决策分歧，不比较两条已经分叉轨迹上不相同的状态；
- 实际有效伤害、技能/白字次数、queue 接受/取消、资源过量、资源不足导致的等待；
- 主技能 ready-to-accepted 延迟、猛击造成的 swing 变化、终止时剩余资源；
- 在同一可复制仿真前缀上，替换一个决策后的完整剩余收益；
- 多未来随机分支，policy 不得读取 RNG 或隐藏未来；
- single-module replacements 及少量组合替换，报告交互，不强行把差额拆成可加因果贡献。

建议先复核原 20.001 秒域，随后增加多种预先定义时长/终止场景；不能为翻正结果挑时长。
既有 -0.701% 且不显著既不是超越，也不是等价；新 seeds 评估同一固定 policy 只改善估计，
不会改善 policy 本身。现有筛选到确认之间还有 scoring/horizon 变化，不能把符号反转全归于
seed 或全归于优化失败。

## 5. 第一张 Upper Kara 整波开发表

以用户当前陈述的 1,197 波为一个冻结来源 cohort；3,271 波是另一个口径，不相加。
精确包含哪些 raid/encounter/切波版本要由 manifest 写清。本次没有重算这些数量。

“整波”终止指该实验定义的 required hostile 全部结束/死亡，或真实的终止/失败规则触发；
不能固定跑 20 秒就叫完整波次。watchdog 截断必须单列，不把死锁或少算时间变成高 DPS。
不能为绕开机制缺口静默删掉波次中某只怪；该整波标为 unsupported，或另起明确降级场景。

建议表结构：

```text
source cohort / raid / wave / scenario branch / build / initial-state mode
policy / full-controller identity / execution model / seed
requested / started / completed / failed / censored
own effective damage / background damage / overkill
TTK / evaluation horizon / objective denominator
ending resources / cooldowns / buffs / inventory / equipment
paired differences vs each available baseline / CI
coverage / missing-lane reason / inference class / not-real-result labels
```

宽表可以展成 我们 / Cat / Contra / Contra_new 四列；没有成绩保留 NOT_RUN 或 FAILED，
绝不写 0 DPS。某 baseline 暂不完整不妨碍显示其余三个合格 lane 的开发数据，但绝不能
宣称四者完整排名。最终四方比较仍要求共同受支持域与完整结果。

第一步只跑一波四策略完整对局；通过后做小规模分层 panel（例 12 波 × 32 seeds，纯开发
建议，不是正式协议），随后扩展源 cohort 全部可支持的波。输出所有源波的 status，让覆盖
率可见。背景参数和初始状态对全部策略共享同一抽样，防止场景分配差异影响比较。

独立 reset 的逐波表不能直接相加为连续 raid。连续模式必须传递真实仿真产生的后继状态。

## 6. 把评价真的接回策略改善

已有 `fury_cat_gap_candidate_update_v1` 会保留一半 incumbent、生成一半单轴邻点，是进步。
但按当前64→16→4→2规则，新候选只有8+2个，一条完整链最多74个不同参数向量；最后只是
选2个。它不是覆盖海量状态的 beam teacher/DAgger，也不支持跨分支结构搜索。

复用已有 worker/reducer/transition，先跑通一次完整开发链，再升级：

```text
完整 expert 与零残差基线
  → baseline/candidate rollout 中实际访问的可观察状态
  → 分歧或高价值窗口
  → 多 seed、短分支 + 强完整 continuation
  → 保存 observation / proposals / values / uncertainty / selected action
  → 蒸馏少量 guard
  → 新 controller 访问的新状态
  → 再搜索、再评估
```

短波优先直接滚到波末，避免未训练 terminal value 主导排名；长 boss 可先用强 expert
continuation，训练终端价值后再缩短。克隆 simulator 不等于能预测真实 RNG；同一观测下
不可区分的隐藏状态应以分布评分，而非每个真实 seed 一个最优先知轨迹。

新组合至少包括有因果联系的双轴修改，如 queue 阈值×cancel、Slam窗口×主技能保留，
不能只有单轴邻点。种群规模按预算保持到足够探索后再缩减；参数相同但标签不同不算新策略。

策略指标除最佳收益外还要列出：独立候选数、结构种类、仿真访问状态数、teacher标签数、
更新轮次、state-conditioned优势与未支持域。更多 rollout 不是唯一进展指标。

## 7. 历史数据、校准与个性化不要重新串行化

先使用已有机制支持内的少量 build，保留当前削骨构筑以便纵向诊断。5 个历史原型在标准
build 上可作为“行为移植模型”，不得冒称原玩家真实同构筑；同时用已有 9 个 source build
segments 扩展同构筑开发测试。43 个 blocker 按受影响原型和动作价值排序补，不等全部清零。

离线数据承担四件事：环境/初始状态分布、build原型、行为候选、机制统计和验证。精确
checkpoint 只是新增的高质量验证层，不得让历史全集因缺 checkpoint 变成只能归档。

从训练 logs 的全程信息拟合环境参数并不自动是 policy 泄漏。要区分训练、验证和policy：
训练可以用完整轨迹估参数；同一轨迹拟合后再原样重放是 in-sample accounting，不是held-out
校准；policy 只看到当时可得的信息；验证日志的未来不能回流到拟合参数或被当输入。

F1式校准保留两路：观测条件化检查确定性事件/执行语义；新RNG检验随机预测分布。
按机制、执行、环境、观测四层分类误差。Shadow只观察未执行候选的建议，不直接给出候选
真实收益；真实策略优势仍需单独试验。采样按对动作排序的影响定优先级，不再只重复15秒
采集成功的测试。

## 8. 两波 SMDP 与产品目标

一旦波内控制可靠，用“两波+移动/换装间隔”的小例子检查长CD、共享物品CD、资源和buff
传递；可枚举小动作集给参考解。再扩多波，不要求先证明每一波独立严格胜出。

整本策略可以牺牲前一波个人伤害以提升后续或整体目标，所以“每波都严格赢、每seed都赢”
不是合理统一成功条件。预先定义总体优势与关键子域容忍退步，木桩、独立波、连续raid分别
报告。全本DPS用sum有效伤害/sum声明时间；通关时间目标另报，不能只看刷伤害。

默认产品仍是服务器学习的build-conditioned Lua策略包，Cat2执行、无本地搜索；可选EXE
只做导入/轻量精修。暂不启动全装备枚举、用户端大搜索、C++重写或增加其他职业。

## 9. 下一轮执行单（按交付物，不按新增文件数）

| 顺序 | 必须交付 | 不允许替代为 |
|---|---|---|
| A | 独立开发协议和1个完整自洽波次；原严格历史门禁原样保留 | 修改0/9标签、再增加一份总审计 |
| B | Cat零残差同构测试＋当前0.7%差距的轨迹/分支诊断 | 只增加原3候选的seeds |
| C | 一波完整四方结果，扩大为小panel逐波表 | 200HP烟雾测试、20秒截断冒充整波 |
| D | 至少一条实际执行的候选生成→评价→更新链 | PREPARED清单或固定8向量重复评估 |
| E | 第一批可观察状态的search-teacher＋蒸馏控制器 | 仅NLL/ECE改善或hash相等 |
| F | 多build小panel＋两波持续CD实验 | 全物品机制未完便禁止任何支持域搜索 |
| G | 实战轨迹诊断与针对性校准，随后独立确认 | Shadow建议与事实结果直接当配对收益 |

服务器任务不能突破未解决的致命执行错误、非法动作状态、double-counting、缺省null污染
或未来policy泄漏。应暂停的是这种无解释力的扩算；不应暂停的是已经自洽支持域中的开发
优化。正式 final-1000 继续保留为最终协议，不用来消耗开发阶段的候选筛选。

## 10. 本次依据

- 原始附件 `GPT_roadmap.md`，尤其 expert-guided search、DAgger/蒸馏与后来 checkpoint 的门禁表述。
- 本地前版 `o2o_personalization_2026-09-12/implementation_plan_zh-CN.md`，尤其第5、6、7、10节。
- 固定提交报告：
  https://github.com/erzhu419/o2o_dps_addon/blob/57c5cec514894f46fcb722ff3d5384ae02fa5bec/PROJECT_STATUS_2026-09-12.md
- 同提交源码：
  `o2o_dps/cat2new_fury_cat_gap_policy_v1.py`
  `o2o_dps/fury_expert_adapters.py`
  `o2o_dps/fury_policy_optimization_v1.py`
  `o2o_dps/fury_cat_gap_candidate_update_v1.py`
  `o2o_dps/historical_fury_source_bound_prototype_smoke_runner_v3.py`
- 最新提交差异：
  https://github.com/erzhu419/o2o_dps_addon/commit/57c5cec514894f46fcb722ff3d5384ae02fa5bec
