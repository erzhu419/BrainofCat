# BrainOfCat / O2O-DPS 项目说明（Project Overview）

- **GitHub 仓库**：`https://github.com/erzhu419/BrainofCat`
- **更新日期**：`2026-12-15`
- **作者**：Yifan Zhang (`erzhu419`)
- **最新系统重构计划**：[docs/SYSTEMATIC_OPTIMIZATION_PLAN_2026-12-15.md](SYSTEMATIC_OPTIMIZATION_PLAN_2026-12-15.md)

---

## 1. 项目目标与最终形态

**BrainOfCat / O2O-DPS** 是一个面向 **Turtle WoW（乌龟服，1.12 魔兽世界定制版）** 的 **Offline Data + Calibrated Simulator + Online Deployment（离线数据 + 标定仿真 + 实机部署）** 闭环策略优化项目，首发聚焦 **战士 DPS（狂暴 / 双手邪修狂暴）**，目标是在实战（Upper Tower of Karazhan 上层卡拉赞小怪与 Boss 全流程）与木桩场景中，于**同等装备、天赋、团队条件下稳定超越现有顶尖一键宏插件（Cat、Cat2、Contra / Contra_new）以及榜单顶尖人类玩家**。

最终交付物是一个**零运行时搜索、单次按键耗时 `< 0.5 ms` 的原生 WoW Lua 插件（`BrainOfCat`）**，通过 Cat2 公开卡片接口注册为外部 `PolicyBrain`（见 [addon/O2OPolicyBrainCard.lua](../addon/O2OPolicyBrainCard.lua)），支持 `Shadow Mode` 对比录制、`Live Mode` 实时输出及域外安全回退。

---

## 2. 外部输入与底座（大文件与数据未入库，本地/远程集群存放）

1. **离线顶尖玩家数据源（Chronicle External API）**：
   - 来源：`https://capy.chronicleclassic.com/api/external/v1`（全 19 类 gzip protobuf 事件流：`combatant_info`, `damage`, `spell_start`, `spell_go`, `spell_fail`, `aura`, `resource_change`, `extra_attack`, `consume`, `slain` 等）。
   - 截至 `2026-12-15` 已入库：前期旧 50 场 + 9 月清洁批次 + **最新 2026-09-23 ~ 2026-12-12 共 10 场顶尖速通/高分 Upper Kara 副本（含 2026-12-12 世界第一 32 分钟速通场，同场 8 名榜单战士，最高小怪 `1,709 DPS`、Boss `Rupturan` `2,707 DPS`）**。
2. **物理仿真引擎（`wowsims-turtle` + 自定义 `o2obridge`）**：
   - 基于 `wowsims-turtle` 改造的持久化 JSONL 交互式仿真桥接（完整补丁位于 [o2o-dps/simulator_patches/](../o2o-dps/simulator_patches/)），已支持：
     - 精确暴露每个动作的 `legal`、`ready_in_ms`、`triggers_gcd`、`cooldown_duration_ms`（见 [o2o-dps/o2o_dps/sim_bridge.py](../o2o-dps/o2o_dps/sim_bridge.py)）；
     - 显式 `cancel_queue()` 命令与原生双持 HS/Cleave 队列取消机制（`DisableDWMissPenalty` 副手黄字命中表红利）；
     - 多目标动态血量、团队背景 DPS 响应模型（含实时破甲/减甲对队友物理伤害的重算）与跨波资源/冷却延续。
3. **三大基线插件对照**：
   - **Cat**（`Cat/WarriorFury.lua`、`Cat/WarriorEvil.lua`）：偏向木桩与常规循环的连续状态机（对应源码翻译适配器见 [o2o-dps/o2o_dps/cat_fury_full_policy_readiness_v4.py](../o2o-dps/o2o_dps/cat_fury_full_policy_readiness_v4.py)）；
   - **Contra / Contra_new**（魂斗罗公会针对毕业满团 Buff 装备调优的宏，含双持 `SCKBZ` 与双手邪修 `XXKBZ` 逻辑，对应适配器见 [o2o-dps/o2o_dps/contra260817_fury_full_policy_v3.py](../o2o-dps/o2o_dps/contra260817_fury_full_policy_v3.py)）；
   - **Cat2**：目标挂载宿主框架（`BrainOfCat` 作为其外部 `PolicyBrain` 卡片运行）。
4. **并行算力**：6 台 CPU 计算节点（`node001–node006`，共 576 核，通过调度器运行高并发 Go 仿真进程）。

---

## 3. 仓库目录导航

| 路径 | 内容说明 |
|---|---|
| [docs/SYSTEMATIC_OPTIMIZATION_PLAN_2026-12-15.md](SYSTEMATIC_OPTIMIZATION_PLAN_2026-12-15.md) | **核心审查文档**：复盘 6 周实验为何未稳赢 Cat、最新 2026 年 12 月数据实证发现、统一闭环策略空间 `PCL-PQM`、三层解耦优化与 7 道防错门禁总计划 |
| [addon/](../addon/) | WoW 实机 Lua 插件源码（`PolicyBrain` 卡片、Shadow 录制、实机标定与零配置 Cat2 桥接） |
| [BrainOfCat.toc](../BrainOfCat.toc) | WoW 插件清单 |
| [o2o-dps/o2o_dps/](../o2o-dps/o2o_dps/) | Python 核心库：Chronicle API 抓取与 protobuf 解码、仿真桥接客户端、团队响应模型、Cat/Contra 源码适配器、历史 D1–D15 搜索与评估代码 |
| [o2o-dps/scripts/](../o2o-dps/scripts/) | HPC 分布式仿真运行、回归与实验脚本 |
| [o2o-dps/simulator_patches/](../o2o-dps/simulator_patches/) | 对 `wowsims-turtle` 做的全部自定义 Go 补丁（交互式桥接、动态多目标、队列取消、冷却元数据等） |
| [o2o-dps/configs/](../o2o-dps/configs/) | 仿真请求模板、实验评估协议、基线配置（不含本机私密拓扑） |
| [o2o-dps/tests/](../o2o-dps/tests/) | 完整单元测试与回归套件 |
| [o2o-dps/CURRENT_STATUS.md](../o2o-dps/CURRENT_STATUS.md) | 截至 `2026-10-11`（D14 结束前）的阶段性实验台账 |
| [o2o-dps/UPPER_KARA_CAUSAL_V8_2026-09-20.md](../o2o-dps/UPPER_KARA_CAUSAL_V8_2026-09-20.md) | V8 两波单步残差实验报告 |
| [GPT_roadmap.md](../GPT_roadmap.md) | 项目最初的总体技术路线设计文档 |

> 注：原始副本数据（`o2o-dps/offline_data/`，约 51 GB）、编译产物（`bin/`）、大体积仿真明细（`results/`、`.hpc-local/`）、第三方上游插件完整目录及本机隐私配置均已通过 `.gitignore` 过滤，未提交至代码仓库。

---

## 4. 截至 `2026-12-15` 的现状速览

- **已完成并可复用的基础设施**：Chronicle API 增量抓取 + 19 流 protobuf 解码、Go `o2obridge` 交互式仿真桥接、响应式团队与减甲模型、6 节点 576 核并行评估、WoW 实机 Shadow/标定插件均已跑通。
- **核心痛点（为何需要本次系统重构）**：
  1. 过去 V8 / D4 / D5 / 初版 D12 账面上的“赢 Cat”经源码审计均来自爆发/饰品不对齐（Cat 适配器默认 `upper_trinket_supported=False`）；补齐 Cat 真实饰品后，D12 变为 **−3.13%**、D13 为 **−2.41%**、D14 在 512 对种子里 **451 对平局**（仅靠 3 个 GCD 后硬等斩杀拿到 +1.72% 且出现清波退化未晋级）；
  2. 2026 年 12 月最新榜单数据解码显示：**81.6%（62/76）顶尖战士实际采用 `21/30/0` 双手邪修狂暴**（横扫 + 猛击 + 旋风 + 顺劈 + 14 套饰品按波轮换 + Boss 阶段爆发堆叠 + 全套风怒/团本 Buff），双持嗜血输出为 0%；
  3. 此前用半开环顺序块 `FeedbackFragmentV1`（缺少连续剩余 CD、主手挥击窗口、乱舞、`cancel_queue`、TTD）在空 Buff 6 秒单目标 `wave70` 上做随机 2-opt 片段拼接，从表示能力、环境物理、搜索杠杆到防过拟合上都偏离了真正能稳定碾压 Cat/Contra 的突破口。
- **下一步**：评审并敲定 [docs/SYSTEMATIC_OPTIMIZATION_PLAN_2026-12-15.md](SYSTEMATIC_OPTIMIZATION_PLAN_2026-12-15.md) 后，按 Phase 0 → Phase 4 推进重构与 6 节点实证。
