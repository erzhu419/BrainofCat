# BrainOfCat / O2O-DPS 系统性重构与超越 Cat/Contra/顶尖高手总计划

- **日期**：`2026-12-15`
- **基线依据**：
  - 完整历史对话复盘：[规划_Cat2_Offline_Sim_项目_完整对话记录.md](codex_history/规划_Cat2_Offline_Sim_项目_完整对话记录.md)（233 轮用户消息 / 3,604 条助手消息，`2026-08-28 ~ 2026-10-11`）
  - 核心问答脉络：[规划_Cat2_Offline_Sim_项目_核心问答版.md](codex_history/规划_Cat2_Offline_Sim_项目_核心问答版.md)
  - 本次最新抓取的 Chronicle External API 数据（截至 `2026-12-15`）：
    - 全量排行榜 / 9 Boss 分榜 / 30 速通榜快照：[snapshots_20261215/](../o2o-dps/offline_data/chronicle_raw/external_api/v1/snapshots_20261215/)
    - 10 场最新高分 / 世界纪录速通副本（`2026-09-23 ~ 2026-12-12`，全 19 类 gzip protobuf 事件流，共 211 个不可变原始对象、`78.75 MB`）正式入库 Manifest：[562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716.json](../o2o-dps/offline_data/chronicle_raw/external_api/v1/manifests/562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716.json)

---

## 一、先从最新数据看真相：2026 年 10–12 月顶尖高手到底怎么打的？

过去 6 周的大量实验建立在 9 月初旧样本和“双持嗜血狂暴战 + 空外部 Buff + 6 秒单目标”的假设上。本次直接从 Chronicle API 拉取截至 `2026-12-15` 的最新 Upper Tower of Karazhan（上层卡拉赞）榜单与 10 场顶尖速通/高分日志并解码后，暴露了 **4 个颠覆性实证事实**：

### 1.1 最新入库的 10 场顶尖副本概览（全部为 `2026-09-03` 清洁分界线之后）

| Instance ID | 日期 | 战斗波次数（含 Boss） | 19 流体积 | 场内最高小怪 DPS | 场内最高 Boss DPS |
|---|---|---:|---:|---|---|
| `5e4996ee`（世界第一速通 32m09s，时光探索者） | 2026-12-12 | 39（9 Boss） | 7.4 MB | 牛肉：1635 | 阿强赶快送 @ Rupturan：**2701** |
| `b4947bbb`（时光探索者） | 2026-12-05 | 34（10 Boss） | 7.8 MB | 牛肉：1575 | 阿强赶快送 @ Rupturan：2266 |
| `05276bfc`（世界第二速通 35m05s，南北） | 2026-12-02 | 40（9 Boss） | 7.4 MB | 姬塔狂暴战：1642 | 暖阳如你 @ Incantagos：2010 |
| `877d0a73`（直到世界的尽头） | 2026-11-22 | 51（10 Boss） | 9.4 MB | 有容猛：1578 | 星爆气流斩丶 @ Rupturan：1998 |
| `49f6f4b6`（时光探索者） | 2026-11-14 | 41（9 Boss） | 7.8 MB | 牛肉：1653 | Narcissly @ Rupturan：**2595** |
| `a9f18a5f`（时光探索者） | 2026-11-07 | 49（10 Boss） | 8.8 MB | 姬塔满怒斩：**1680** | Narcissly @ Rupturan：2238 |
| `e54c888d`（McDonalds） | 2026-10-28 | 42（10 Boss） | 7.2 MB | 姬塔狂暴战：1552 | 小母牛霸天斩 @ Rupturan：2356 |
| `30e05b1d`（巅峰） | 2026-10-23 | 63（9 Boss） | 8.3 MB | 直到黎明：1649 | 直到黎明 @ Echo of Medivh：**2452** |
| `f35f7848`（红鲤鱼与绿鲤鱼与驴） | 2026-10-14 | 44（9 Boss） | 6.9 MB | 阿花赶快冲：**1709** | Narcissly @ Echo of Medivh：2209 |
| `d803f022`（红鲤鱼与绿鲤鱼与驴） | 2026-09-23 | 47（9 Boss） | 7.7 MB | Narcissly：1636 | Narcissly @ Anomalus：**2363** |

### 1.2 实证发现一：当前乌龟服顶尖“狂暴战” 81.6% 都在玩 `21/30/0` 双手邪修狂暴，双持嗜血输出为 0%！

解码上述 10 场副本全部 `86` 人次战士的 `combatant_info`（精确天赋树与武器槽位）后：

| 天赋与武器流派 | 人次 | 占 DPS 战士比例 | 小怪平均 / 最高 DPS | Boss 平均 / 最高 DPS | 说明 |
|---|---:|---:|---:|---:|---|
| **`21/30/0`（双手，邪修狂暴）** | **62** | **81.6%** | 1418.3 / **1709.4** | 1420.0 / **2700.7** | 横扫攻击 + 死亡之愿 + 乱舞 + 猛击 + 旋风斩 + 顺劈/英勇 + 斩杀（**无嗜血**） |
| `31/20/0`（双手武器） | 8 | 10.5% | 1472.7 / 1653.2 | 1495.4 / 2171.4 | 致死/压制/横扫双手武器战 |
| `36/15/0` / `33/18/0`（双手武器） | 4 | 5.3% | 1266–1307 | 1278–1372 | 武器系变体 |
| `20/31/0`（双手狂暴） | 2 | 2.6% | 901.9 | 1075.8 | 少量变体 |
| `17/2/32` / `2/21/28`（双持） | 10 | —（防战/狂暴坦） | 204–355 | 457–460 | **无一名双持嗜血纯输出战士进入这 10 场顶尖场次** |

> **关键警示**：我们过去 6 周把 95% 的算力都押在“双持嗜血狂暴战”，并且试图从榜单高手的日志里抽取片段去教双持嗜血——**连主战场的天赋/武器形态都已经和当前 2026 年底顶尖 Meta 错位了！**（当然，架构设计必须同时支持 **Track A：`21/30/0` 双手邪修** 与 **Track B：`17/34/0` 双持嗜血** 两套构筑，因为很多普通玩家或木桩测试仍使用双持。）

### 1.3 实证发现二：顶尖高手的伤害结构与操作自由度，远超 Cat 的写死循环

解码 `SR#01`（`5e4996ee`，2026-12-12，时光探索者 32 分钟速通）中 5 名顶尖 `21/30/0` 战士（`Narcissly`, `阿强赶快送`, `姬塔满怒斩`, `挥剑断情`, `Wasiesi`）：

1. **小怪伤害构成（总计 2,928,399）**：
   - `旋风斩 22.48%` > `平砍 21.40%` > **`横扫攻击（Sweeping Strikes）17.02%`** > `顺劈斩 12.50%` > `斩杀 11.42%` > `猛击 7.25%` > `英勇打击 3.22%` > `重伤 3.13%` > `地精工兵炸药 0.58%`。
   - 开怪第一动作分布：`横扫攻击 (30)` > `旋风斩 (28)` > `破甲 (18)` > `拦截 (13)` > `冲锋 (12)` > `猛击 (10)` > `战斗怒吼 (9)`。
   - **断筋 = 0 次**！
2. **Boss 伤害构成（总计 6,786,209）**：
   - `平砍 25.35%` > **`猛击（Slam）21.65%`（770 次命中）** > `旋风斩 13.13%` > `英勇打击 13.09%` > `斩杀 8.61%` > **`横扫攻击 6.80%`**（切战斗姿态开横扫再切狂暴姿态：全本战斗姿态 `99` 次 / 狂暴姿态 `108` 次） > `顺劈斩 5.41%` > `重伤 3.96%`。
3. **跨波/分阶段的饰品轮换 + 爆发堆叠（这是拉开 15%–30% 差距的真正大头！）**：
   - 仅 `Narcissly` 一人在这 32 分钟内就根据波次/Boss 轮换了 **14 种饰品组合**（`21670` 虫群卫士徽章、`22954` 蜘蛛之吻、`23041` 屠龙者纹章、`23570` 沙虫之毒、`23206` 勇士印记、`10725` 侏儒作战小鸡、`55131`/`61194` 乌龟新饰品）。
   - **绝不无脑开场 3 秒交爆发**，而是精确对齐 Boss 易伤/斩杀窗口与多怪大波次：
     - 例如 `Rupturan`：`Narcissly` 忍到 `34.5s` 开虫群徽章 → `39.3s` 死亡之愿 → `45.8s` 蜘蛛之吻 → `47.9s` 鲁莽；`阿强赶快送` 忍到 `50.1s` 连开虫群徽章 + 死亡之愿 + 强效怒气 + 魂能之速，打出 **2,707 DPS**；
     - `Mephistroth`：`Narcissly` 将虫群徽章 + 死亡之愿 + 魂能之速留到 **`92.8s` 斩杀阶段**；`阿强赶快送` 开场 `0.2s` 吃强效怒气+魂能之速，死亡之愿留到 `87.5s`，`130.7s` 再吃第二轮强效怒气+魂能之速；
     - 小怪关键多目标波（如 `Shadowclaw Rager`、`Manascale Dragon Guard`）果断交 `地精工兵炸药 + 虫群徽章 + 死亡之愿/蜘蛛之吻`。
4. **真实团本物理环境（与我们过去“空 Buff 饥饿仿真”天壤之别）**：
   - `风怒图腾`（全本 5 人触发 **644 次**额外攻击）、火舌图腾、强效敏捷/猫鼬/巨人/蛮力/冬泉火酒/魂能之速/强效怒气、圣骑士王者/力量/光明/拯救祝福、德鲁伊爪子、`护盾撕裂护符 Shieldrender Talisman`（触发 **1,055 次**无视护甲）、全团 5 破/碎甲。
   - **直接后果**：在这种高怒气环境里，**Contra（魂斗罗为满 Buff 毕业装备调优）的阈值才真正成立**；而在过去 `D1–D14` 空 Buff 低怒仿真里，Contra 的高怒阈值根本触发不了，才显得 Cat（为无 Buff 木桩调优）反杀 Contra +10%～+37%！

---

## 二、理论与实证结合：为什么“有高手离线数据 + 仿真优化”却连 Cat 都打不过？

从 Offline Optimization / Policy Improvement 的数学视角看，**“只要在包含基线与高手的策略集上优化，最优解 $\pi^\star$ 必然满足 $J(\pi^\star) \ge \max(J(\pi_{\text{Cat}}),\, J(\pi_{\text{Contra}}),\, J(\pi_{\text{Expert}}))$”** 是一条有 **5 个严格数学前提** 的定理。过去 6 周之所以反复输给 Cat，是因为 **这 5 个前提同时被打破了**：

### 定理失效清单（5 大前提 × 历史违背证据）

| # | 离线优化保底定理的数学前提 | 过去 6 周如何被违背（代码/数据实证） | 直接恶果 |
|---|---|---|---|
| **1** | **表示包含性（Policy Class Inclusion）**：$\pi_{\text{Cat}}, \pi_{\text{Contra}}, \pi_{\text{Expert}} \in \Pi$ | `FeedbackFragmentV1` + `ObservableCausalGuardV1`（[causal_guard_v1.py](../o2o-dps/o2o_dps/causal_guard_v1.py#L67-L95)）**没有** `cd_remaining_ms`（主技能剩余 CD）、**没有**动态余怒公式、**没有** `ST/SS/SD` 主手挥击窗口与 `slamCastTime`/`SpellStopCasting`、**没有** `Flurry` 状态、**没有** `cancel_queue`（尽管 Go bridge [sim_bridge.py](../o2o-dps/o2o_dps/sim_bridge.py#L129) 与 [heroic_strike_cleave.go](../wowsims-turtle/sim/warrior/heroic_strike_cleave.go#L108) 全都暴露了！），且等待轮询粗达 `100ms`。它本质上是**半开环顺序块脚本**，而 Cat 和 Contra 是**每帧读连续变量的闭环反馈机**。 | 策略族 $\Pi$ 自身天花板就低于 Cat；D10/D14 候选动辄在手里 45 怒、BT/WW 全亮时死等斩杀 `0.5~3.2s`，一遇躲闪血亏 1,030 伤害并清波失败。 |
| **2** | **环境与分布一致性（Environment Parity）**：$P_{\text{sim}} \approx P_{\text{real}}$ 且同一构筑、同一 Buff 与公平装备权限 | ① **Cat 长期被错误阉割**：`CatFurySimulatorInputsV5` 默认 `upper_trinket_supported=False`、物品绑定为空，导致 D4/D5（候选开蜘蛛之吻而 Cat 无饰品）和初版 D12（候选开纹章而 Cat 无饰品）制造出 `+38.85%` / `+5.10%` 假赢；D12 接通纹章后 Cat 暴涨 +8.50%，候选瞬间变 **−3.13%**。V8 的 `+13.62%` 也只是候选开了死亡之愿而原始 Cat 默认不开。<br>② **空 Buff 饥饿环境 + 构筑错位**：把满 Buff/风怒/双手邪修的高手动作硬塞进“空 Buff、0 起怒、无风怒、6.1 秒单目标双持”的饥饿仿真里，物理规律完全不同。 | 离线高手动作在饥饿环境里水土不服；Contra 在空 Buff 下彻底失能；早期胜利全在补齐公平对照后坍塌。 |
| **3** | **可观测性与逆向重建（Identifiability）**：不能把残缺服务端日志直接当闭环控制器 | Chronicle 服务端日志看不到客户端的实时怒气、主手挥击剩余时间、英勇/顺劈排队与取消意图。D12–D14 把 **仅 1 场 raid、1 名玩家**的 17 个波次切成 1–4 步静态 `GO` 碎片，丢掉上下文硬拼手工尾规则，称之为“独立离线打法”。 | 残缺碎片脱离了原状态上下文，在随机种子上必然打不过读实时状态的 Cat，导致 D14 第 3 代独立离线分支数量从 `34 → 17 → 0` 全部灭绝。 |
| **4** | **主战场存在足够优化空间（Headroom & Leverage）**：搜索自由度必须对准高收益杠杆 | D6–D14 连续 9 轮大实验死磕同一个 **`wave70`（单目标、6.109 秒、总共 4 个 GCD、开场还要花 1 个 GCD 补战斗怒吼）**，同时把大 CD、跨波前驱、饰品、药水、多目标转火、团队减甲全锁死。在 3 个有效输出 GCD 里，Cat 本就贴近理论上限。 | 算了数万次仿真，D14 冠军 512 对里 **451 对与 Cat 完全平局**，只抠出 1 个“赌不赌等 0.5 秒斩杀”的边角补丁，毫无泛化意义。 |
| **5** | **低方差、无坍塌的优化与防过拟合（Optimization & Generalization）** | ① **表型坍塌**：D12 三代 129 个候选实际行为反而退化为 `100 → 60 → 53`（8 强里 6 个等价）；D14 `replace_two` 因枚举顺序 bug 全把两个位置换成同一 donor，从未探索混合组合。<br>② **小样本赢家诅咒**：6 秒战斗暴击/躲闪方差极大，32~128 seed 从 128~256 个候选里挑 Top-1 严重过拟合（D13 复排 `+3.35%` → 512 确认变 **`−2.41%`**）。<br>③ **工程契约漏洞反复中断**：D15 刚跑完 33,536 路又因旋风斩跨目标归因 bug（1,237 路失效）与狂暴之怒 off-GCD 误标（352 路失效）被迫重跑。 | 80% 算力和时间耗在无效重复与修 bug 上，搜索既没打开新空间，又被随机噪声骗过初筛。 |

---

## 三、核心洞察：Cat 和 Contra 的真实短板在哪？（我们凭什么必赢？）

通过直接审计 [Cat/WarriorFury.lua](../Cat/WarriorFury.lua)、[Cat/WarriorEvil.lua](../Cat/WarriorEvil.lua)、[Contra_new/Contra_Scrip_Warrior.lua](../Contra_new/Contra_Scrip_Warrior.lua)、[wowsims-turtle/sim/warrior/heroic_strike_cleave.go](../wowsims-turtle/sim/warrior/heroic_strike_cleave.go) 以及最新 Dec 2026 高手数据，我们锁定了 **6 个实打实的高杠杆收益来源**——每一项都在物理机制上严格优于 Cat/Contra 的硬编码规则：

| 收益维度 | Cat 的硬编码缺陷 | Contra 的硬编码缺陷 | 我们的策略空间如何严格超越 | 预期收益量级 |
|---|---|---|---|---:|
| **1. 跨波/分阶段大 CD + 饰品轮换 + 药水/预吃药 + 迟到重调度** | 固定进战 3s 后盲开饰品；小怪默认不开死亡之愿/鲁莽；无工兵/强效怒气/魂能规划；无波尾保怒 | 爆发完全交玩家手动，无自动跨波最优化调度，无迟到自动保 CD 重排 | **宏观规划层（DP/MILP）** 依据全本波次血量/目标数/Boss 阶段曲线，统一求解死亡之愿、鲁莽、双饰品、强效怒气、魂能之速、工兵炸药及 Pre-Pot 分配，带血量/迟到 `Reschedule` 阈值 | **+10% ~ +25%**（整本/多波） |
| **2. 波尾 TTD 感知与跨波保怒（End-of-Wave Pooling）** | 怪剩 2 秒死仍补 1.5s GCD 战斗怒吼、仍打低伤害断筋、仍把怒气泄光进下波 | 仅按固定 `maxhp` 分 3 档，无实时动态 TTD 估算，不主动为下一波留怒 | 接入因果实时 `estimated_ttd_ms`（仅用决策前团队平均 DPS 与当前血量）：`TTD < τ_shout` 禁补怒吼；`TTD < τ_pool` 停泄怒、保 50–80 怒带入下波 | **+4% ~ +12%**（连续多波） |
| **3. 多目标 AoE 优先级与斩杀期旋风斩（双持 & 双手）** | 双持 `MPFuryDouble` 在 2–4 怪下**仍然嗜血优先于旋风斩**；且 `<20%` 斩杀期**完全禁用了旋风斩**（第 611 行被注释！） | 有独立 AoE 宏但需玩家手动切键，阈值固定写死 | 单一闭环策略按实时 `attackable_target_count` 与多目标血量分布自动切换：`n >= 2` 时旋风斩/顺劈/横扫优先级与斩杀阈值联合寻优 | **+8% ~ +20%**（多目标波次） |
| **4. 双持 HS/Cleave Queue-Cancel（副手黄字命中红利）** | `MPWarriorCancelHeroic()` 在源码第 363 行被直接注释掉，永不取消排队 | 无主动取消排队逻辑 | `wowsims-turtle` 与 `o2obridge` 已原生实现 `DisableDWMissPenalty` 与 `cancel_queue()`！主手挥击前低怒取消排队，零怒气白嫖副手 +19% 命中与怒气 | **+3% ~ +7%**（双持单体/多目标） |
| **5. 双手邪修（`21/30/0`）精密猛击窗口 + 断条 + 切姿态横扫** | 猛击只用粗略 `slam_timing_s` 与 `2.0s` 两档；横扫切换条件单一 | 手工按 3 档 `maxhp` 写死 `ST > 0.5/0.7/0.8` 与怒气门槛，未随攻速/乱舞/装备自适应 | 参数化连续条件直接以 `(ST, SS, SD, slamCastTime, CD(WW), Flurry, rage, TTD)` 为输入，联合优化猛击施放/打断窗口、姿态切横扫怒气上限与英勇/顺劈余怒公式 | **+3% ~ +10%**（双手邪修单体+多目标） |
| **6. 装备/构筑条件化自适应 + 团队破甲协同** | 同一套阈值打遍所有装备与团队 | 只针对魂斗罗毕业满 Buff 装备手工调参，低怒/无风怒环境断崖下跌 | 策略参数条件化于 `(AP, Crit, Haste, MH_Speed, Buff_Regime, Target_Armor)`，并通过团队减甲响应模型联合优化破甲收益 | **跨装备/跨团稳健优势** |

---

## 四、总体架构设计：从根上杜绝“为什么还会输给 Cat”

整个系统重构为 **“数据底座 + 物理仿真与公平底座 + 三层解耦优化 + 7 道强制防错门禁 + Lua 零搜索部署”**，复用仓库里所有已验证的优秀资产（Go `o2obridge`、Chronicle protobuf 解码器、响应式团队模型、6 节点 576 核 HPC 调度、Cat2 `PolicyBrain` Lua 卡片），**彻底替换掉低表达力的 `FeedbackFragmentV1` 与盲目随机 2-opt 枚举器**。

```mermaid
flowchart TD
    D["Chronicle API 最新数据 (2026-10~12, 10+ 顶尖副本)"] --> E1["L1 宏观轨迹提取 (CD/饰品轮换/药水/工兵/波次结构)"]
    D --> E2["L2 物理环境与团本 Buff/减甲/团队 TTD 分布重建"]
    D --> E3["L3 仿真引导隐藏状态重建 (专家闭环行为先验 pi_Expert)"]

    E2 --> SIM["校准后 wowsims-turtle + o2obridge (含公平基线对齐门禁)"]
    CAT["精确 Cat / Contra 闭环内核 (参数化嵌入统一策略族)"] --> PI["统一闭环策略族 Pi_unified (严格包含 Cat / Contra / Expert)"]
    E3 --> PI

    E1 --> MACRO["Layer 1: 宏观跨波规划器 (DP/MILP 求解全本 CD/饰品/药水 + 迟到重调度)"]
    PI --> MICRO["Layer 2: 波次原型闭环微操优化器 (多起点 CMA-ES/结构规则搜索 + 多保真淘汰)"]
    SIM --> MICRO
    MACRO <--> MICRO

    MICRO --> GATE["严格独立确认门禁 (512 独立 Seed × 8 原型波次 + 连续多波路线)"]
    GATE --> LUA["Layer 3: 零搜索编译为 Cat2 Lua PolicyBrain (Shadow -> 局部接管 -> 实战校准回流)"]
```

### 核心设计原则一：策略空间 $\Pi_{\text{unified}}$ 必须“严格超集”于 Cat 与 Contra

**不再用“外挂盲等块去覆盖 Cat”！** 而是定义一个统一、紧凑、可完全编译为 `< 0.5 ms` Lua 代码的 **状态-条件优先级规则机（Parameterized Closed-Loop Priority & Queue Machine, `PCL-PQM`）**：

每个决策点读取的**标准因果观测向量 $s_t$**（全部已由 `o2obridge` 与 WoW 客户端 `Nampower/SuperWoW` 实机支持，零未来信息泄露）：
- **资源与计时**：`rage`、`gcd_rem_ms`、`mh_rem_ms (ST)`、`mh_elapsed_ms (SS)`、`mh_speed_ms (SD)`、`oh_rem_ms`、`slam_cast_ms`、`is_casting_slam`、`slam_rem_ms`、`queue_state (NONE/HS/CLEAVE)`
- **技能剩余冷却（连续值，非布尔！）**：`cd_rem_ms[BT, WW, Execute, Overpower, Sweeping, Bloodrage, BerserkerRage, Sunder, Charge, Intercept, DeathWish, Recklessness, Trinket13, Trinket14, Potion, Sapper]`
- **自身与目标状态**：`stance`、`flurry_active`、`flurry_stacks`、`battle_shout_rem_ms`、`enrage_active`、`attackable_targets_in_melee (n_tgt)`、`target_hp_pct`、`target_sunder_stacks`、`target_is_boss`、`in_combat_ms`
- **因果 TTD 估计（严禁使用未来真实死亡时间！）**：`est_target_ttd_ms` 与 `est_wave_ttd_ms`，完全由决策前已观测的团队窗口 DPS 与目标当前血量计算，并带有到达延迟估计。

**策略结构（4 个可独立优化且可与宏观规划协同的通道）**：
1. **Off-GCD & Burst 通道**（由 Layer 1 宏观计划下发本波授权列表 + 实时守卫）：
   - `Death Wish` / `Recklessness` / `Trinket13` / `Trinket14` / `Mighty Rage Potion` / `Juju Flurry` / `Goblin Sapper Charge` / `Bloodrage`（按 `est_wave_ttd_ms >= ttd_min_burst`、`in_combat_ms >= t_offset`、`target_hp_pct <= hp_trigger` 触发；若迟到导致 `est_wave_ttd_ms < ttd_min_burst` 则自动 **Reschedule 保留给下一波**！）。
2. **Next-Swing Queue & Cancel 通道**（动态余怒 + 取消排队）：
   - 排队条件：`rage >= r_base + w_bt * I(cd_bt <= t_bt) + w_ww * I(cd_ww <= t_ww) + w_exec * I(hp < 20)` 且 `est_wave_ttd_ms >= t_pool_stop`；
   - **主动取消条件（双持专属高收益杠杆）**：当已排队且 `mh_rem_ms <= t_cancel_window` 且 `rage < r_keep_threshold` 时发出 `cancel_queue()`，白嫖副手命中表而不花怒气！
   - `n_tgt >= 2` 自动切顺劈（或按参数选择英勇/顺劈阈值）。
3. **Stance & Interrupt-Cast 通道**（`21/30/0` 双手邪修核心）：
   - `Sweeping Strikes` 切姿态条件：`n_tgt >= 2`（或 Boss 召唤阶段）、`cd_sweeping == 0`、`rage_min <= rage <= rage_cap_stance`、`est_wave_ttd_ms >= t_ss_min`；
   - `SpellStopCasting()` 猛击断条条件：`hp <= hp_stop_slam`（或 `cd_ww == 0 and n_tgt >= 2`）且 `slam_rem_ms >= t_stop_min`。
4. **GCD 优先级决策表（含条件分支与波次原型槽位）**：
   - 动作集合按当前构筑自动锁定合法技能（Track A `21/30/0`：`WW, Slam, Execute, Sunder, Overpower, BattleShout, Sweeping, Hamstring, Intercept, Sapper`；Track B `17/34/0`：`BT, WW, Execute, Hamstring, Sunder, Overpower, BattleShout, BerserkerRage`）；
   - 每条规则拥有精确的连续守卫条件（如 `cd_bt_rem_ms > τ`、`mh_rem_ms > slam_cast_ms + δ`、`est_wave_ttd_ms > τ_shout`、`rage >= r_min`、`n_tgt >= k`），**支持规则重排、条件增删、以及在特定波次原型下的规则替换**。

> **数学保底检验（硬门禁 Gate 2）**：编写显式构造映射 $\theta_{\text{Cat}}, \theta_{\text{Contra-ST}}, \theta_{\text{Contra-AoE}}$，使得在 16 个随机种子上验证：
> $$\text{Rollout}\big(\pi(\theta_{\text{Cat}})\big) \equiv \text{Rollout}(\text{Cat}), \quad \text{Rollout}\big(\pi(\theta_{\text{Contra}})\big) \equiv \text{Rollout}(\text{Contra\_new})$$
> 只要映射误差为 `0.00%` 且每轮优化强制保留精英保底，**从数学上彻底消灭“优化完反而比 Cat 低”的可能！**

---

### 核心设计原则二：如何真正用好离线顶尖高手数据？（告别“残缺碎片硬拼”）

彻底摒弃“把缺失怒气的 1–4 步 GO 碎片当独立控制器”的错误用法，将 2026 年 10–12 月最新顶尖高手数据（首批 10 场 `78.75 MB` + 后续 HPC 扩展到 40–60 场清洁高分场）拆解为 **4 种严格符合信息可观测性的用途**：

1. **用途 A — 真实团本物理环境与场景分布提取（100% 可观测）**：
   - 从 `combatant_info`、`aura`、`consume`、`damage`、`slain` 中提取真实的 **上层卡拉赞全本 39+ 波次目录**（每波怪物种类、数量、血量、护甲/破甲速度、团队背景 DPS 曲线、玩家入场延迟分布、Boss 阶段时间线、团队 Buff 组合：风怒/火舌/爪子/祝福/破甲/护盾撕裂等）。
   - 用真实数据构建 **8 大标准波次原型基准集（Benchmark Suite v2）**，彻底走出 `wave70` 6 秒单目标死胡同：
     1. `S1`：短单目标小怪（6–10s，检验 TTD 截断与波尾保怒）
     2. `S2`：中长单目标精英小怪（15–25s，检验破甲与循环衔接）
     3. `S3`：短多目标小怪（2–4 怪，8–15s，检验横扫/旋风/顺劈/工兵）
     4. `S4`：中长多目标大波次（3–5 怪，20–35s，检验多目标旋风+斩杀+转火）
     5. `S5`：纯单体木桩型 Boss（60–90s，如 `Ley-Watcher Incantagos` / `Anomalus`）
     6. `S6`：带阶段易伤/爆发窗口 Boss（80–140s，如 `Rupturan the Broken` / `Mephistroth`）
     7. `S7`：Boss + 必须优先击杀 Add 切换战（检验团长战术约束与转火）
     8. `R1`：连续 4–6 波“小怪 → 小怪 → Boss → 小怪”真实连贯路线（检验跨波保怒 + 大 CD/饰品/药水重调度！）
2. **用途 B — 宏观大 CD / 饰品轮换 / 药水 / 预吃药先验（100% 可观测）**：
   - 直接从 `Narcissly`、`阿强赶快送`、`姬塔满怒斩`、`直到黎明` 等顶尖玩家的 `spell_go` + `combatant_info` 提取全本 39 波的 **饰品配置矩阵与大 CD 投放热力图**，作为 Layer 1 宏观规划器的热启动解与对照基线！
3. **用途 C — 仿真引导的隐藏状态逆向重建（Simulator-Guided Inverse Filtering）→ 闭环专家先验 $\pi_{\text{Expert}}$**：
   - 将高手的真实配装、天赋、团本 Buff 载入 `wowsims-turtle`，按日志时间轴注入其观测到的 `spell_go` 与目标血量轨迹，利用仿真器前向推演补全隐藏状态 `(rage, mh_rem_ms, cd_rem_ms, flurry)` 的后验轨迹；
   - 在重建后的 `(s_t, a_t)` 数据上拟合 **低复杂度、可解释的条件规则树/参数向量 $\theta_{\text{Expert}}$**（而非死记时间表！），使之成为 $\Pi_{\text{unified}}$ 中真正能跨种子独立运行的高手初始点！
4. **用途 D — 团长战术与安全约束自动挖掘（但区分“物理禁令”与“个人习惯”）**：
   - 从全团 40 人跨场次共性统计提取硬性战术规则（例如 2 号 Boss 先杀小怪、不可破控目标、强制转火 Add），并对 Cat、Contra、高手先验和我们的搜索策略**一视同仁执行**。

---

### 核心设计原则三：三层解耦优化算法（彻底治愈表型坍塌与赢家诅咒）

不再用无结构的盲目片段拼接，改用 **数学收敛性明确、方差受控的三层求解器**：

#### Layer 1：全本大 CD / 饰品轮换 / 药水 / 预吃药的宏观规划器（DP / MILP）
- **决策变量**：对于路线中每一波 $w \in \{1, \dots, W\}$，决定：
  - 脱战饰品槽位装配 $(T_{13}(w), T_{14}(w))$（受真实 30s 换装 CD 与脱战间隙约束）；
  - 本波是否授权投放 $c \in \{\text{Death Wish (3m)}, \text{Recklessness (30m)}, \text{Trinket13}, \text{Trinket14}, \text{Mighty Rage / Quickness Potion (2m, 含 Pre-Pot)}, \text{Juju Flurry (1m)}, \text{Goblin Sapper (5m)}\}$ 及投放窗口（开场 / 中段易伤 / 斩杀期）；
  - **在线重调度门槛** $\tau_{\text{resched}}(w, c)$：如果玩家因跑位/卡顿迟到，入场时 `est_wave_ttd_ms < τ`，放弃本波投放，将 CD 无损保留至后续最优波次！
- **求解方法**：先在每波上用当前最优微操策略快速标定各爆发组合的边际有效伤害与清波提速矩阵 $\Delta V(w, \text{burst\_set})$（并行 6 节点几分钟算完），再用 **精确动态规划 / MILP** 在秒级内求出全局最优整本爆发排期，并直接对比 `Narcissly` 等顶尖玩家的真实排期与 Cat 的无脑 3 秒排期！

#### Layer 2：波次原型闭环微操优化器（结构规则 + 连续参数联合优化）
- **为什么过去 2-opt 失败**：因为既有离散结构（优先级顺序、有无某条规则、是否开断条/取消排队），又有连续参数（余怒公式系数、猛击挥击窗口 `ST` 阈值、斩杀切换怒气阈值、波尾保怒 `TTD` 阈值），只做离散随机块替换极易表型坍塌。
- **新优化流程（双轨交替，严格保底）**：
  1. **多起点保底初始化**：初始精英池强制放入 `{θ_Cat, θ_Contra_ST, θ_Contra_AoE, θ_Expert_BC}` + 若干领域启发式变体（如开启 `Queue-Cancel`、开启多目标 `WW > BT`、开启 `TTD` 保怒）。
  2. **仿真前表型去重（Zero-Cost Pre-Sim Phenotype Filter）**：准备一组固定 500 状态探针网格（覆盖不同怒气/CD/挥击/血量/目标数），任何新生成候选先在本地 Python 毫秒级算出其 500 维动作签名；**若签名与已有候选重合率 > 98%，直接淘汰，绝不浪费 1 秒 HPC 仿真！**
  3. **交替结构 + 连续寻优**：
     - **连续参数层（CMA-ES / 坐标自适应演化）**：在固定规则骨架上高效优化连续阈值向量（余怒系数、CD 前瞻时间、猛击窗口、断条阈值、TTD 保怒截断、排队取消窗口），收敛速度比随机枚举快 1–2 个数量级；
     - **离散结构层（定向规则编辑）**：仅针对归因诊断暴露出的瓶颈状态（如高怒斩杀期、2+ 目标斩杀期、低怒断筋期、猛击卡平砍期）做定向规则插/删/换序（类似真正的结构化 2-opt，但作用在**闭环状态规则**而非开环碎片上！）。
  4. **方差缩减与多保真淘汰（Successive Halving / Racing）**：
     - 严格隔离三套不可重叠的随机种子集：**训练集（32→64→128 逐级淘汰）**、**复排验证集（256 seeds）**、**永久冻结的独立确认集（512 seeds，选优阶段绝对不可见！）**；
     - 所有配对评价采用统一起始种子与共同团队背景序列（最大化配对相关性、压缩差值方差）；
     - 晋级门禁同时要求：**独立确认集 512 seeds 上平均有效 DPS 配对差值 95% Bootstrap CI 下界 > 0**，且**清波率与团队总击杀时间不退化**，且同时列出对 `Cat`、`Contra_new`、`Expert-BC` 三者配对结果。

#### Layer 3：跨装备条件化泛化 + 零搜索 Lua 编译 + 实战闭环
- **不给亿万套装备各跑一次搜索**：在 3–5 套代表性构筑（如 T2.5 过渡 / Naxx 毕业 / 上层卡拉赞毕业，覆盖双持与双手邪修）上求得最优策略后，拟合轻量级 **属性条件化映射 $\theta = f(\text{AP}, \text{Crit}, \text{Haste}, \text{MH\_Speed}, \text{WeaponMode}, \text{BuffRegime})$**（公式级/分段线性，无需神经网络，可在 Lua 里 O(1) 实时计算！）。
- **编译到 Cat2 Lua 插件**：直接输出到已有接口 [O2OPolicyBrainCard.lua](../addon/O2OPolicyBrainCard.lua)，单次按键决策耗时 `< 0.5 ms`，保留 `Shadow Mode` 对比录制与域外一键回退至 Cat/Contra。
- **F1 式靶向实机校准**：只在“机制误差真的会改变最优动作排序”时才触发木桩/实战采集，不再陷入无休止的全面标定黑洞。

---

## 五、防错核心：7 道强制自动化“防自欺”门禁（Gate 0 – Gate 6）

你担心“简单 4 步还会出错”完全是对的——过去 6 周踩过的几乎每一个坑（Cat 没接饰品、Cat 错认永久怒吼、旋风斩伤害记错目标、off-GCD 误标、基因型重复空转、单波 4-GCD 死胡同、小样本过拟合）都是因为**缺少运行前的自动化硬门禁**。

接下来**任何大规模 HPC 搜索启动前，必须 100% 通过以下 7 道程序化检查（全部自动跑完 `< 60 秒`，任何一项红灯直接阻断提交）**：

| 门禁 | 检查内容 | 防止重演的历史大坑 |
|---|---|---|
| **Gate 0：物理与通道契约门禁** | 校验 `o2obridge` 零 HP 对账偏差（修复 D15 旋风斩跨目标归因 bug）、零通道错配（修复狂暴之怒 `triggers_gcd` 误标）、Turtle WoW 猛击/横扫/HS 取消/团队减甲响应单元测试全绿。 | 杜绝 D15 跑完 33,536 路才发现 1,589 路技术失效被迫作废重跑。 |
| **Gate 1：基线绝对公平审计门禁** | 自动断言 `Cat`、`Contra_new`、`Expert-BC`、`Ours` 在同一测试集下拥有完全一致的装备/天赋/种族/Buff/Debuff/初始状态/饰品绑定（`upper/lower_trinket_supported`）与声明的爆发预算；任何字段不一致直接 `raise FairnessViolationError`。 | 彻底杜绝 D4/D5/D12“把 Cat 饰品关了再宣称暴打 Cat”的虚假胜利。 |
| **Gate 2：策略族精确包含证明门禁** | 自动验证 `π(θ_Cat) ≡ Cat` 且 `π(θ_Contra) ≡ Contra_new`（16 个配对种子上每一步动作与伤害误差均为 `0.00%`）。 | 从数学上锁死下界：$J(\pi^\star) \ge \max(J(\text{Cat}), J(\text{Contra}))$。 |
| **Gate 3：预仿真表型多样性门禁** | 提交 HPC 前，用 500 状态探针网格对所有候选做去重；若有效独立行为占比 `< 70%` 直接阻断并报错。 | 彻底杜绝 D9/D12/D14 一半以上算力空转在等价程序上。 |
| **Gate 4：天花板探针门禁（Headroom Check）** | 在对任何新波次/场景砸上万次模拟前，先跑 10 个 seed 的轻量上界探针（含理想 Queue-Cancel / AoE 优先 / TTD 截断 / CD 对齐）；若某单波理论可提升空间 `< 2%`，自动标记为“低杠杆场景”不单独分配大预算。 | 彻底杜绝再花 9 轮大实验死磕 6 秒单目标 `wave70`。 |
| **Gate 5：多原型 + 冻结独立集防过拟合门禁** | 禁止单波晋级；强制在 8 大波次原型 + 连续多波路线上联合评估，且 512 个 Confirmation Seed 哈希封存、选优代码物理不可读取。 | 彻底杜绝 D13 `+3.35% → -2.41%` 的赢家诅咒。 |
| **Gate 6：Python ↔ Lua 动作等价性门禁** | 导出 Lua `PolicyBrain` 后，在 1,000 条真实客户端快照上逐条比对 Python 策略与 Lua 引擎输出动作，要求 `100.0%` 一致才允许进入游戏 Shadow/Live 测试。 | 杜绝离线仿真强、实机插件跑偏。 |

---

## 六、分阶段可执行路线图（先出确定性大胜，再逐步扩全本）

为避免“一口吃成胖子再次卡死在基础设施里”，按 **5 个短周期、每期必出硬交付物与硬指标** 的 Phase 推进：

### Phase 0：止血与底座体检（预计 1–2 天）
- **核心任务**：
  1. 确认并合入 D15 末尾中断的 2 处物理修复（旋风斩命中未登场副目标的 HP 对账修复 + `triggers_gcd` 通道强制校准），补齐单元测试通过 **Gate 0**；
  2. 将本次刚入库的 **10 场 Oct–Dec 2026 顶尖副本（`562738d3...json`）** 跑通解码管线，生成结构化统计表（全本波次目录、顶尖 `21/30/0` 与双持构筑档案、真实满团 Buff/减甲配置、顶尖玩家宏观 CD/饰品轮换表）；
  3. 核查 `wowsims-turtle` 对 **`21/30/0` 双手邪修核心机制**（乌龟服 `Slam` 随攻速加速且不重置/如何交互平砍、`Sweeping Strikes` 伤害复制、切姿态保怒 `Tactical Mastery`、`Shieldrender Talisman`、`Badge of the Swarmguard`）的支持与标定缺口，列出清单。
- **阶段交付**：`Gate 0` 全绿 + 10 场最新顶尖副本解码报告 + 确定双轨（Track A `21/30/0` 双手邪修 / Track B `17/34/0` 双持嗜血）优先级。

### Phase 1：构建真实团本 8 原型基准集 + 公平四基线同场摸底（预计 2–3 天）
- **核心任务**：
  1. 基于 Dec 2026 真实数据构建 **Benchmark Suite v2**（8 大波次原型 `S1–S7` + 连续多波路线 `R1`，每个原型提供 **满团 Buff/风怒/5破** 与 **无 Buff 木桩** 两套对照物理环境）；
  2. 接入 **完整公平的 Cat（含 `WarriorFury` + `WarriorEvil`）、Contra_new（含 `SCKBZ` + `XXKBZ`）**，全数通过 **Gate 1（公平审计）**；
  3. 跑完 **8 原型 × 公平基线摸底表** + **Gate 4 天花板探针**，首次拿到干净、无水分的“Cat vs Contra_new 逐波成绩单”与每个波次上的明确可提升天花板。
- **阶段验收**：输出无任何阉割项的基准成绩表；验证“木桩 Cat 强、满 Buff 实战 Contra 强”的真实游戏现象在仿真中准确复现！（如果仿真连这个已知事实都复现不了，立刻先校准环境，绝不盲目开搜！）

### Phase 2：上线统一闭环策略引擎 `PCL-PQM` + 首次稳定大胜 Cat/Contra（预计 3–4 天）
- **核心任务**：
  1. 实现 `PCL-PQM` 统一闭环策略引擎（包含全部连续 CD、主手挥击计时、动态余怒、HS/Cleave `cancel_queue`、TTD 截断与保怒、AoE 旋风优先、双手猛击窗口与断条、切姿态横扫）；
  2. 通过 **Gate 2**（`π(θ_Cat) ≡ Cat`、`π(θ_Contra) ≡ Contra_new` 零误差验证）；
  3. 用仿真引导逆向重建从 Dec 2026 顶尖副本提取闭环高手先验 `θ_Expert_BC`；
  4. 在 6 节点 HPC 上运行 **Layer 2 交替优化（CMA-ES 连续阈值 + 定向规则结构编辑 + Gate 3 预去重 + 32→128→256→512 多保真淘汰）**；
  5. 先在 **高杠杆微操场景（多目标 `S3/S4`、长单体/Boss `S5/S6`、双持 Queue-Cancel、双手猛击+横扫）** 与 **连续波次保怒 `R1`** 上完成 **512 独立 Confirmation Seed** 冻结验收！
- **硬性里程碑标准**：
  - 同装备、同 Buff、同饰品/爆发权限下，在 **512 独立确认种子** 上对 **完整 Cat** 与 **完整 Contra_new** 在多目标与长战斗原型上实现 **统计显著的全面领先（目标：微操循环净胜 +3% ~ +12%，且单波零显著退化）**。

### Phase 3：Layer 1 宏观全本爆发/饰品/药水/迟到重调度联合优化（预计 2–3 天）
- **核心任务**：
  1. 标定各波次/Boss 阶段的边际爆发收益矩阵 $\Delta V(w, \text{burst\_set})$（含死亡之愿、鲁莽、双饰品、强效怒气、Pre-Pot、魂能之速、工兵炸药、脱战换饰品）；
  2. 用精确 DP / MILP 求解连续多波乃至全上层卡拉赞路线的最优爆发排期，并联合优化 **迟到/低血量在线重调度阈值 $\tau_{\text{resched}}$**；
  3. 在完整连续路线（含随机入场延迟扰动）上做 512 独立种子端到端对比：`Our Full (Macro + Micro)` vs `Cat` vs `Contra_new` vs `Expert-Observed Schedule + Micro`。
- **硬性里程碑标准**：连续多波/全本路线相对完整 Cat 实现 **+10% ~ +25% 有效 DPS 提升**，且迟到场景下稳健优于固定时间表。

### Phase 4：全上层卡拉赞泛化、装备条件化与实机 Cat2 插件闭环（预计 3–5 天）
- **核心任务**：
  1. 若需更大规模数据覆盖，直接在远程 HPC 节点上通过 Chronicle External API 增量拉取 Top-50 清洁上层卡拉赞副本（遵守大数据集远程拉取规范，不占本机空间），检验跨公会/跨团队泛化；
  2. 在 3–5 套代表性装备/天赋上拟合轻量级条件化映射 $\theta = f(\text{stats}, \text{weapon\_mode}, \text{buff\_regime})$；
  3. 编译零搜索 Lua 策略文件接入 [O2OPolicyBrainCard.lua](../addon/O2OPolicyBrainCard.lua)，通过 **Gate 6（1,000 快照 Python ↔ Lua 100% 动作一致）**；
  4. 游戏内开启 **Shadow Mode 对比日志** → 实机木桩配对验证 → Upper Kara 实战回流校准。

---

## 七、现有资产复用清单（避免推倒重来）

| 现有模块 | 结论 | 处置方式 |
|---|---|---|
| `wowsims-turtle` + `o2obridge`（含 `ready_in_ms`、`cancel_queue`） | **核心底座，完全保留** | 复用；仅核对补齐 `21/30/0` 双手猛击/横扫/乌龟新饰品机制 |
| `chronicle_external_api_ingest_v1.py` + protobuf 解码器 | **优秀资产，完全保留** | 本次已成功拉取最新 10 场 Oct–Dec 2026 副本，后续无缝扩展 |
| `responsive_team_bridge_adapter_v1.py` + 团队减甲响应 | **保留并修复** | 合并 D15 旋风斩多目标归因修复，接入 Gate 0 |
| 6 节点 HPC 调度（`node001–node006`, 576 核） | **完全保留** | 复用；叠加 Gate 3 表型预去重与多保真淘汰后，有效算力利用率预计提升 5–10 倍 |
| `Cat` / `Contra_new` 适配器 | **保留并补全** | 补齐 `WarriorEvil` / `XXKBZ` 双手邪修适配器，纳入 Gate 1 公平审计 |
| `addon/O2OPolicyBrainCard.lua` + Shadow 录制管线 | **完全保留** | 最终零搜索 Lua 策略的直接部署出口 |
| `FeedbackFragmentV1` + 随机 2-opt 片段枚举器（D10–D15） | **归档停用，不再作为主策略空间** | 仅保留历史结果可复现；新优化全部迁移至 `PCL-PQM` + 三层求解器 |

---

## 八、建议的第一步行动（等待你拍板确认）

开始动手写代码前，只需要你确认 **2 个边界决策**（其余全部按本计划推进）：

1. **主攻构筑优先级**：最新 Dec 2026 数据显示 Upper Kara 顶尖战士 **81.6% 是 `21/30/0` 双手邪修狂暴**，几乎没人打双持嗜血；但你实机测试号如果目前是双持（或双手都有），你希望我们：
   - **选项 A（推荐）**：架构双轨兼容，**优先同时打通 Track A（`21/30/0` 双手邪修，对标最新 1600–2700 DPS 顶尖日志）与 Track B（`17/34/0` 双持嗜血，方便无缝对比现有 Cat/Contra 历史结果与实机号）**；
   - **选项 B**：先全力打穿其中某一个专精拿到压倒性胜果，再切另一个。
2. **远程算力与批量数据拉取**：是否授权我们在进入 Phase 1/2 时，直接在远程节点（`jtl110gpu2` / `node001–node006`）上使用已有调度器运行基准摸底与搜索，并按需在远程节点补充拉取更多 Oct–Dec 2026 清洁副本（本机仅保留小摘要与代表性 10 场）？
