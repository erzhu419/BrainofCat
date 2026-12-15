# O2O-DPS：多装备个性化、算力分配与实战校准实施方案

审查日期：2026-09-12  
审查 HEAD：`8ea0564d77a409236c9ee4d5e615baafe3bf4d09`  
主要依据：`PROJECT_STATUS_2026-09-12.md` 与该提交下的相关源码。

## 证据边界

本文中的现有数据量、HPC 耗时和实验结果来自项目状态报告；本次没有取得服务器完整
`offline_data`、最新修改后的 simulator、部署插件与真实运行环境，也没有重跑这些实验。
下文的架构、模块和验收建议是新方案，不是已经完成的实现。附带预算 JSON 是按源码中的
阶段设计计算的作业数量，不是运行时 benchmark。

核心选择：服务器训练条件化反馈策略，用户默认不运行搜索；可选便携 companion 只做
导入、少量候选的个性化确认和日志传输。不要在“每人从头搜索”和“穷举全装备 key-value 表”
之间二选一。

## 1. 当前事实应怎样解读

| 问题 | 已有证据 | 不能据此推出 |
|---|---|---|
| 历史装备/天赋 | 84 个 UTK 实例、290,533 条 CombatantInfo 全部 gear 非空；289,139 条 talents 非空，1,394 条缺失 | 290,533 个独立玩家，或每个槽位、每个 rank、每个决策时点均完整 |
| 当前用户数据 | 当前已装备物品、已学天赋、技能书、技能线、背包 0–4 等已采集 | 银行、邮件、其他角色库存已经采集 |
| 模拟器导入 | 已有 `wowsims_profile.py`，17 槽映射、种族/职业、天赋语义映射、Ravager 独立选项 | 所有 Buff、临时附魔、消耗品、装备特效自动变成可靠的历史请求 |
| 当前大规模训练 | 68 分区的队友响应模型训练完成 | 最优战士控制策略已完成训练，或已经超过 expert |
| 最新策略确认 | 20.001 秒合成场景的 Horizon-v2，三个候选均未取得对 Cat 的确认优势 | 全副本、全部装备和玩家已通过比较 |
| 即将开展的搜索 | 固定天赋、17076/1900 双手装备的 13 维、64 候选逐轮淘汰计划 | 全装备、全天赋或全副本冷却调度已经实现 |
| 实战反馈 | 有机制标定、轨迹重建、v4 即时观测、环境与队友模型 | 完整 raid 后自动校准—验证—发布已闭环 |

最新源码已有 ordered-sink executors、dynamic-v5、Cat2_new action plan/feedback 等。
应复用这些实现，不再把“新建 ordered action 接口”当成从零任务。仍需要补强的是原始
Lua/客户端接受/服务器结果的忠实性，以及跨装备和完整副本的适用域。

## 2. 数据产品：先把“有条目”变成“能可靠模拟”

### 2.1 新增 HistoricalBuildCatalog

建议记录粒度为 `(server, realm, player_guid, instance_id, build_segment)`，不要按
CombatantInfo 消息频率给玩家加权。重复消息做可追溯合并；换装或天赋变化生成新片段。

每个片段至少包含：

```text
identity:
  server / realm / player_guid / instance_id
  build_segment_id / observed_at / valid_from / valid_until_or_unknown

version:
  game_flavor / patch / client_build / talent_tree_dataset / item_dataset

equipment:
  explicit slot → item_id / permanent_enchant / temporary_enchant / gem_ids
  random_suffix_if_available
  slot_status = OBSERVED_EQUIPPED | OBSERVED_EMPTY | MISSING | AMBIGUOUS

talents:
  original summary / original tree-rank strings
  semantic talent_id → rank
  translation_version / translation_status

context:
  race / level / weapon skill evidence
  static buffs vs time-varying auras, with provenance

coverage:
  item_definition_known / effect_implemented / calibrated_scope
  runtime_executable / uncertainty
```

应发布统计：唯一玩家数、唯一装备签名数、唯一天赋签名数、每槽完整率、合法空副手率、
未知 item/enchant/talent IDs、跨实例覆盖、每种机制的覆盖、严格前缀 join 率。
目前报告没有这些完整统计，不能自行用消息数量替代。

历史特征只使用决策前能知道的信息。完整轨迹可用于离线识别和拟合，但不能把未来出现的
INFO、最终死亡时间、之后的装备状态回填为当时已观察的 policy input。初始状态未知时，
保留 missing 或显式推断/信念分布，不能用当前意踟蹰的状态填补别人。

### 2.2 SimImportAudit：只更换装备不等于完成个性化

现有 `wowsims_profile.py` 明确保留模板的 encounter、raid/party buffs、debuffs、
consumes、rotation 和多数 Warrior options。这里应增加独立的版本化 request composer，
把“角色”“团队”“环境”“执行模型”“优化目标”五部分分开。

已经存在的正确处理应保留：WoW 1–19 映射为 simulator 17 槽；Ravager 不应被当作
旧版 Improved Slam；未知天赋语义不能静默丢弃。

需要逐项核查：

1. 装备槽位是缺失还是确实为空；双手武器空副手不能算数据损坏，缺记录也不能当裸体。
2. 永久附魔、临时附魔、消耗品选项是否重复生效。
3. 天赋字符串绑定的是哪个树版本；只按 index 拼接风险很高。
4. Item ID 在数据库存在，但是否进入可模拟清单、是否注册 proc/套装实现。
5. 同装备、同天赋、同外部 Buff 下，客户端和 simulator 的静态属性/已知技能/CD 是否一致。
6. 新用户导入后，有无遗留意踟蹰的技能、武器、天赋选项、消耗品或团队配置。

静态导入验收和随机机制验收分开：前者比较已知属性、动作合法性、CD、费用等；
后者比较条件化事件分布与触发机制。不能仅看总 DPS 接近。

### 2.3 OwnedInventory 与 CarriedInventory

银行功能建议在用户打开银行时抓取，保存时间戳与完整性状态。银行没有打开时读取上次
缓存并标记 stale/unknown，不声称已观察全部库存。

- OwnedInventory：做 raid 前配装建议。
- CarriedInventory：该次 raid 中能实际换装、使用的集合。
- AvailableAtWave：进一步应用职业/技能/数量/冷却/战斗状态约束。

规划器不能建议用户在两波之间装备仍放在银行的物品。物品在数据库存在，与用户拥有
是两项独立约束。

## 3. 从 build 原型到条件化策略，而不是超级大表

推荐输出对象：

```text
PolicyPackage
  supported_mechanics_and_versions
  build_archetype_router
  conditional_rotation_controller
  cooldown_route_controller
  confidence_or_regret_model
  verified_fallback
  item_effect_coverage_manifest
```

核心为：

`action_plan = π(observation_history, exact_build_features, route_context, remaining_cooldowns)`

装备/天赋影响机制特征：武器模式、速度与伤害范围、武器技能、技能是否学会、实际费用、
实际 CD/cast time、套装阈值、主动效果、proc 规则。在线策略看这些特征，不看未来 RNG 或
仿真器内部隐藏状态。

“邪修/双手/双持”作为作者经验标签有价值，但不保证是互斥且完备的分类。建议将武器模式、
关键天赋和主要资源/技能打法分别编码，再聚类为若干可解释原型。每个原型保存完整合法
天赋和真实装备 medoid，而不是平均出一套不存在的装备。

常见 build 是候选分布先验，不是最优标签。统计应按玩家、版本、团本和团队条件分层；
别让一个玩家重复上传的几十条日志主导“最常见”。

服务器先对少量代表 build 搜索，再围绕敏感维度扰动。加密采样：
- 命中/武器技能或技能可用性边界；
- 套装件数跃迁；
- 攻速/施法窗口改变；
- 新 proc 机制；
- 候选与 expert 价值接近、模型意见不一致的地方。

对策略不变的平滑区域减少搜索。20 AP 分桶可以作为近邻缓存，但最终评估使用精确属性，
合并桶的依据应是策略损失界限，不是预先假定所有 20 AP 差异都不重要。

## 4. 外层配装/天赋搜索

### 4.1 不应采用的硬裁剪

最高物品等级不等于最高目标收益；使用频率不等于最优；
“1 命中与 1 暴击”两件其他属性相同的手套一般是互不支配，而不是能直接删掉一个。

套装、武器速度、独特触发、职业/唯一装备限制等，会让逐槽属性支配失效。
只有在效应和约束等价且保留的效用维度逐项不差时，才使用可证明的 dominance pruning。
其余裁剪标明是启发式，保留多样化候选与回查。

### 4.2 可执行的分层搜索

1. 生成候选：用户库存、历史 medoid、可信套装/武器组合、职业机制已支持物品。
2. 静态约束：槽位、双手/副手、唯一物品、技能/职业、库存数量。
3. 代理评分：条件化 surrogate 估计收益和不确定性；选高预测和高不确定性样本。
4. 局部搜索：单槽替换、双槽替换、武器对、套装整组替换、若干合法天赋分支。
5. simulator 确认：不同 RNG、代表场景；不只评价当前策略，还允许少量策略适应。
6. 更新 surrogate 与代表集合，重复直到预算或收益停止条件满足。

外层应优化 `max_policy J(gear, talents, policy)` 的近似，而不是只用为削骨训练的策略
给其他装备打分。否则会错误地把“这个策略不会用该装备”当成装备差。

整本天赋固定。天赋搜索从完整合法原型和关键机制分支开始，再在少量确有收益潜力的点数
附近细化；保留 rank 和前置约束，不用原型标签覆盖实际 rank。

## 5. 内层怎样超越 Cat/Contra/历史高手

### 5.1 先修“表达能力”，再扩候选数

现有 Cat-gap 控制器的 13 个轴主要覆盖 queue 阈值、保怒窗口、主技能顺序、断筋、猛击、
斩杀和 wait；其中 `use_death_wish` 为 false，该参数空间不包含完整物品/爆发/跨波计划。
因此它的失败是这个受限空间与测试环境中的失败，不是所有 expert-guided optimization
不可行。

现有代码还在部分 guard 中写死 30/15 等费用。固定配置里可作为冻结假设保留，但多天赋/
多装备版本应从 mechanics-derived action spec 获取费用、CD 与合法性，不静默扩适用域。

### 5.2 推荐 residual policy improvement

把完整强 expert 放入候选集合，不只把 expert 首动作拿来配弱 continuation。
新控制器只在有收益证据的条件下偏离，否则运行已验证基线。

```text
eligible baseline controllers
       ↓
rollout real baseline state distribution
       ↓
disagreement / timing / rage / proc / target-death windows
       ↓
short-horizon candidate ActionPlan search
       ↓
longer continuation / downstream cooldown value
       ↓
independent-seed confirmation
       ↓
build-conditioned tree / finite-state controller
```

必须保留原 controller 的内部状态；切换后不能错误重置其 timers 或对上一次动作的记忆。
跨 lane 动作要有顺序、前置条件和真实接受/排队语义，不能合并成“最后一个技能”。

搜索时不能利用固定 seed 提前知道将来何时暴击、proc 或何时死亡。RNG state 可以用于
仿真分叉，但不能进入 policy observation；动作选择应对未来随机分布评分，最终在新 seeds
下验证。队友和环境的未来也同理。

### 5.3 历史高手不能由 top-1 预测分数代替

当前历史模型不是合格的同装备闭环 baseline；旧 V2 runner 仍明确是受限诊断接线。
后续应建立多个条件化行为原型，而不是把所有高手平均成一个弱策略。

- 只把可控动作作为标签；proc/被动 GO 不是按键动作。
- START、实际 GO、queue intent、target-switch intent 分开。
- 未观察 queue/资源/timer 时保留不确定性，定义并报告补全假设。
- 不同装备/怒气下重放历史时间表会有非法动作；不能静默跳过后把它当公平 baseline。
- 对装备、团队、目标和版本做 matched comparison；重复表现、随机性和极值偏差单独处理。
- 日志行为模型的 NLL/ECE 改善不等于 DPS 改善；必须接入 full-policy rollout。

若不能唯一恢复高手策略，只能声称优于“声明假设下的历史行为重建模型”，不能称已超越
真实高手完整策略。

## 6. 木桩、波次与整本副本环境

三个评价层级分开：

| 层级 | 主问题 | 建议主要输出 |
|---|---|---|
| 木桩 | 同装备/天赋/外部条件下的控制效率 | 固定时长有效伤害、技能等待、资源与 swing 损失 |
| 波次 | 动态目标存亡、护甲、不可攻击、团队支援下的控制 | 各目标伤害、TTK、危险目标处理、失败率 |
| 整本 | 长 CD、物品、换装、赶路相互约束 | 总时间、有效伤害/时间、消耗、死亡风险与结束状态 |

不要平均每波 DPS 当全本 DPS。完整 raid 比率用总有效伤害 / 声明的总时长；
追求个人榜单 DPS 与团队最快通关不总是同一目标，应作为不同模式或明确约束。

项目已实现逐目标 HP、死亡移除、retarget、dynamic armor/attackable schedule、LOO
背景伤害等接线。现在不要再写一个新环境壳；应验证 source-bound 的实际环境参数和
kill-clock 行为，并把已训练的队友模型与原始事件对照。

严格区分：
- 外部团队效果：其他人带来的 Buff/debuff、背景伤害；
- 被替代玩家产生的效果：自己的伤害、破甲、削骨 proc、物品与技能效果。

模拟新策略时，先从历史背景移除被替代玩家的贡献，再让新策略内生生成自己的效果。
否则容易双计数或保留本不再发生的历史减甲。

日志不能保证所有位置/正面/图腾覆盖与初始 aura 都完整。缺失空间条件应列为推断场景或
鲁棒性范围；不能把“某次没看到 aura”自动当作“绝对没有”。

### 波次间 SMDP 状态

```text
route_progress
current_time / estimated_travel_time
current_equipment / available_carried_items
talents_fixed_for_raid
skill_cooldowns / item_shared_cooldowns / item_individual_cooldowns
resource / ongoing_buffs / supported_proc_internal_state
consumable_counts
next-wave belief / target-risk constraints
```

每个波次 option 输出本波 reward、duration 和完整后继状态，而不是只输出一个 DPS。
高层先用“两波 + 中间换装/赶路”的可枚举小例子验证 greedy 与全局计划的差异，再扩全本。
短 CD 如旋风斩仍在波内精确计时；长 CD/工兵/药水/饰品在高层做价值分配，但共用同一时钟。
脱战、换装都不是免费重置。

## 7. F1 式实战—仿真校准闭环

推荐自动化的是“采集、对齐、诊断、拟合候选、验证”，而不是每打一场就自动改全局机制。

### 7.1 必要 telemetry

记录 raid 生命周期和连续时钟，含版本/装备/天赋/外部 Buff 快照；请求动作、客户端接受、
queue 替换/取消、server GO/result、白字、资源、aura、目标状态、换装、脱战、CD；
失败、WAIT、被拒绝的动作不能全部过滤。

现在的 v4 12 条即时样本证明一部分归因链，不是这个完整 episode。
导出日志采用事件增量 + 周期 checkpoint，限制性能开销并记录丢失/截断率。
服务器只处理经用户同意导出的数据。

### 7.2 两种回放必须分开

A. 观测条件化诊断：固定实际请求和可观察的 hit/crit/proc 结果，检查对应确定性转移。
用于隔离费用、swing、stack、CD 与执行时序错误，不用来估计另一种策略的收益。

B. 自由随机预测：使用相同已知初始条件和可观察的外部环境，采样新的 RNG 运行；
检验伤害、资源、触发等待、目标死亡的分布/预测区间。
不能要求每次随机 proc 都和真局发生在同一时刻。

对齐依据 causal token、单位、spell、事件种类与有界时差，不做跨动作的无约束最近邻配对。
先消除采样时钟和 observation delay 的偏差，再拟合物理机制。

### 7.3 参数分层

- 全局机制参数：伤害系数、概率、触发资格、CD、ICD、stack 与重置。
- 玩家执行参数：按键频率、latency、queue 支持/设置。
- 团队与环境参数：目标 armor/HP、队友响应、位移/不可攻击/图腾覆盖。
- 观测参数：漏事件、采样频率、时间量化、记录延迟。

不要用降低伤害系数来补偿未建模移动，也不要用增大 proc 概率补偿少导入的装备。
缺乏可辨识证据的参数维持未知/区间，设计下一次针对性观测。

### 7.4 模型晋升

```text
新 raid → immutable raw → 数据质量与版本检查
→ 条件化 replay / 随机预测 → discrepancy 分类
→ 只拟合可识别、受支持的参数
→ 生成候选 mechanics/environment version
→ 留出玩家/装备/raid 的事件级与轨迹级验证
→ 重点动作价值排序的稳健性验证
→ 小范围 Shadow → 通过后发布新版本
```

最终确认集不得边训练边继续宣称 untouched。模型更新后，相应策略包要重新验证，
不能让新 physics 继续使用旧 superiority 证书。

## 8. 算力预算与实际瓶颈

报告的两个不同工作负载不可混用：

- 68 分区队友模型：68.2 峰值 CPU cores，不是最终 policy search。
- Horizon-v2：3072 attempted rollouts，生成 30.215 s，analysis 1764.628 s。
  其中部署 Contra 的不完整 lane 不能算合格完成任务。

应采集每个 job 的 user+system CPU seconds、子进程 CPU、wall time、RSS、
simulated combat seconds、事件数、状态交互次数、JSON/压缩字节、schema/hash/merge 时间。
用完整真实波次和 raid benchmark，而不只测20秒合成场景。

原计划的阶段数量：

| 阶段 | 候选 | 场景 | seeds | 候选 rollouts | 两个基线各只跑一次 |
|---|---:|---:|---:|---:|---:|
| 第一轮 | 64 | 42 | 16 | 43,008 | 1,344 |
| 第二轮 | 16 | 112 | 32 | 57,344 | 7,168 |
| 第三轮 | 4 | 343 | 64 | 87,808 | 43,904 |
| selection | 2 | 343 | 256 | 175,616 | 175,616 |
| 合计 | | | | 363,776 | 228,032 |

总计 591,808 次；这是两个 baseline 可在相同 request/seed 下跨候选复用的预算。
最终1000-seed新raid确认不在其中。64套代表 build 若机械地复制整份预算为37,875,712次；
可通过共享策略、主动采样减少，但不能未运行就声称减少多少。

容量公式：

`T_wall ≈ sum(完整任务CPU seconds) / measured_effective_cores + serial/IO overhead`

若仅作假设：1152配置核、50%有效利用率，64个build的上述工作量，平均每个完整rollout
1 CPU秒，则纯计算约18.27小时；10 CPU秒则约7.61天。两项都不是测量，
不包括全副本最终确认、校准、重跑、序列化/分析与机制实现工作，也不等于穷举全部装备。

优化优先级：

1. 不同候选共享完全相同条件下的 baseline 结果；严格键包括所有语义输入和seed。
2. worker 内批量运行与紧凑统计；轨迹明细只对诊断子样本保留，关键逐raid/seed结果仍保留。
3. 并行分片分析、确定性合并；schema/hash验证按内容身份缓存，不反复解析不变输入。
4. 分层筛选分配seeds；边界候选增加样本，明显差候选提前淘汰。
5. 每节点本地scratch与有界批文件，避免海量小文件。
6. profile Python/IPC/Go kernel 各自开销，再决定是否迁移热点。
7. GPU不使用不是问题；当前事件模拟和计数/回退模型并不天然是GPU工作负载。

## 9. 发布与用户计算边界

### 默认：零搜索

服务器产出条件化Lua策略包；用户装备/天赋变化时自动更新机制特征和路由。
不需要用户安装Python、Go、Torch、容器或启动服务器。缺乏支持的机制明确告知并fallback，
不能显示没有依据的“该套装最优”。

### 可选：便携式 companion

一份Windows EXE及版本化资源包，导入当前角色和库存；只比较少量替换/策略参数候选，
设CPU/时间/内存预算，支持取消、断点恢复。普通用户没有这个程序仍能用默认策略。

纯Go可构建Windows可执行程序，但现有bridge只覆盖模拟部分，不自动打包Python策略、
外层搜索和数据转换。真正便携版要移植必要的轻量执行器和导入器，或明确打包运行时。
不要把“发一个已有EXE”称为完整本地优化产品。

游戏端不依赖调用OS子进程。用户在外部启动companion；通过SavedVariables/受支持导出文件/
策略数据导入通信。已有Nampower文件接口可做可选实时导出，但功能探测和回退必须保留。
不要执行任意导入脚本；使用固定schema的数据协议与版本检查，原子发布配置。
游戏决策仍由轻量Lua完成，不等待网络或外部搜索。

### 语言选择

保留Go离散事件核心与已校准规则；Python承担ETL、聚类、代理模型和HPC编排。
只有profile证明具体热点占主导且有明显可验证收益，才将该热点移到C++。
不同实现必须通过事件语义和统计/配对等价测试。换语言不能替代补机制与baseline忠实性。

## 10. 建议执行工单

以下新模块名仅是建议，不表示仓库已存在。

| 工单 | 复用现有模块 | 新交付与关键验收 |
|---|---|---|
| P0 数据画像 | external state normalizer/admission、CombatantInfo sidecar | `historical_build_catalog_v1`；唯一身份与build统计、前缀join、槽位/rank缺失分开 |
| P0 导入审计 | `wowsims_profile.py`、机制库 | `build_request_composer_v1`；角色/团队/环境解耦，多build无模板残留，特效覆盖 |
| P0 吞吐画像 | HPC worker/reducer、paired runner | `optimization_throughput_profile_v1`；完整有效任务CPU/IO明细与baseline缓存预算 |
| P1 最强基线 | Cat/Contra ordered/full-policy executors | 完整controller、原始入口证据、接受/queue/GO分层；不完整lane不计胜负 |
| P1 历史高手 | historical policy v4、diagnostic runner | 可控标签、多个行为原型、缺失queue边界；接入同装备完整rollout |
| P1 小规模多build | Cat-gap policy/search plan | 先覆盖主要武器/关键天赋/套装机制原型；独立seeds；不拿单个削骨场景替代generalization |
| P2 条件化改进 | Cat2_new action plan/feedback/compiler | residual tree +build routing；原expert可回退；policy不可读未来RNG/最终死亡时间 |
| P2 两波连续环境 | dynamic-v5、LOO背景、队友模型 | 从可枚举两波例子起步；CD/物品/换装/旅行时间连续；完整后继状态 |
| P2 raid校准 | logger/importer/既有mechanics标定 | `raid_discrepancy_calibration_v1`；两种回放、参数分层、候选模型留出验证 |
| P3 产品发布 | Lua policy compiler/Cat2 runner | 默认零搜索包，optional便携companion；配置兼容与范围内real validation |
| P3 最终确认 | multiseed protocol v3 | 保留既有50新raid/20新component/1000seed约束；多build扩大声明须另版协议 |

P0 数据、导入、性能工作可并行。P1 支持域内开发搜索不必等待全世界所有物品被验证；
但不能在未覆盖域宣称 superiority。原冻结输入与负结果保留，新增泛化协议/策略另起版本。

## 11. 成功声明应分开

1. 同装备同天赋的policy-only增益。
2. 同库存和消耗预算下，配装/天赋/跨波规划的system增益。
3. simulator中的受支持域优势。
4. 实际游戏中的配对优势。

更多seeds降低同一仿真环境的Monte Carlo误差，不增加真实raid数量，也不消除错误armor/
HP/queue语义偏差。正式统计按raid与guild/player依赖结构分层；不要把一次raid的1000seeds
当1000次独立实战。

目标应是“在声明支持域内优于最强合格基线，关键子域不劣并有不确定性边界”，而不是
未经证明的“每个用户、每种装备、每个随机实现都严格更高”。

## 参考来源

固定提交的项目文档与代码：
- https://github.com/erzhu419/o2o_dps_addon/blob/8ea0564d77a409236c9ee4d5e615baafe3bf4d09/PROJECT_STATUS_2026-09-12.md
- https://github.com/erzhu419/o2o_dps_addon/blob/8ea0564d77a409236c9ee4d5e615baafe3bf4d09/o2o_dps/wowsims_profile.py
- https://github.com/erzhu419/o2o_dps_addon/blob/8ea0564d77a409236c9ee4d5e615baafe3bf4d09/o2o_dps/cat2new_fury_cat_gap_policy_v1.py
- https://github.com/erzhu419/o2o_dps_addon/blob/8ea0564d77a409236c9ee4d5e615baafe3bf4d09/o2o_dps/fury_cat_gap_search_plan_v1.py
- https://github.com/erzhu419/o2o_dps_addon/blob/8ea0564d77a409236c9ee4d5e615baafe3bf4d09/o2o_dps/chronicle_external_historical_fury_simulator_runner_v2.py
- https://github.com/erzhu419/o2o_dps_addon/blob/8ea0564d77a409236c9ee4d5e615baafe3bf4d09/o2o_dps/cat2new_fury_horizon_analysis_v2.py

外部主来源（只支持构建、性能诊断、文件接口相关事实，不支持项目已实现声明）：
- https://go.dev/wiki/WindowsCrossCompiling
- https://go.dev/doc/diagnostics
- https://pkg.go.dev/cmd/cgo
- https://github.com/brues-code/nampower/blob/2c7f51cd436e9b0ce88271e84ce5a77c19f2c23b/SCRIPTS.md
