# 我：
之前让5.6给我做了一个用离线数据+已有的一键输出插件(Cat 2026-08-22.zip)或者Contra或Contra260817作为expert policy，然后以Cat2 作为动作执行的出口的一个输出插件，具体当时要求的细节在GPT_roadmap.md里，项目目前推送到了https://github.com/erzhu419/o2o_dps_addon。
结合目前项目情况，以及希望做出的一些调整：
I'll look to add leaderboard.  The DPS full board emits player's best performances. So 1  log per player.  I imagine you want multiple logs for the same player?
I added a rate limit to the external api. Lmk if it's too restrictive.  Eventually I'll increase limits for some users. As I build this out, I noticed more people are using this endpoint

这是在我请求api的帖子里 [https://discord.com/channels/1466099237669306380/1542764432268992572](https://discord.com/channels/1466099237669306380/1542764432268992572) 管理员最后回复我的，你可以看看他所说的新增的api是否实现了，也就是以后的新日志不再需要和之前一样从网页端抓pdf然后确定日志号的方式来获取数据了。
但是有一点，就是 [https://capy.chronicleclassic.com/leaderboards?instance=Upper%20Tower%20of%20Karazhan&tab=leaderboard](https://capy.chronicleclassic.com/leaderboards?instance=Upper%20Tower%20of%20Karazhan&tab=leaderboard) 这里本来是Upper Tower of Karazhan这个副本的dps排行，现在看不到了，不确定是后台的bug还是只是网页的bug，先针对你关于他新增的接口的效果，以及是否有bug还是只是网站UI有问题，回复一个信息给管理员，报告下这个问题。  
然后就是如果能正确抓到后台数据（即，只是网页UI问题），以及从wow游戏端（我下线了，需要在线才能抓取你就告诉我）是否能正确抓取到某个职业的所有天赋以及所有装备（因为有些装备我的角色没有，但是用户可能有）极其效果。我觉得一个优于contra/cat1(这两者目前对任何装备任都是一个循环，contra_new对不同天赋还有技能循环的调整）的做法就是，根据不同的装备，搜索出最优天赋（同一个副本内假设天赋不改变）并且针对每一波怪物（应该从UUID能看出来，如果不行，就去从ContraMark里应该对每一波怪，也就是几个怪物的uuid之间，进行了相同的分组，去确定到底哪些怪是同一波同一组）建模并放到sim里搜索出每一波怪物最优的输出策略。这会建立一个巨大的表，key可能是不同的命中/暴击/急速/攻击强度（我猜ap差异较大，每20ap一个等级即可，所有的装备除去套装或者武器饰品特效，就是一个不同数据组合的结果）/怪物组数boss类别，value就是不同的输出策略。 
然后核心任务就是，找到这个在不同key下作为value的策略，并且确定其效果优于contra/contra_new/cat等expert policy 以及由于网站目前最新最优玩家打出的离线dps记录，通过在仿真里模拟的方式。 
这是个很复杂的offline learning + simulator + expert guide policy的最优化任务，一步步来。里面可能很多细节，仍然需要参考contra/cat 对swing time 和 其他GCD关于如何不被吞平砍的技巧设定。 
参考之前roadmap，充分利用所有资源，包括离线数据/expert policy找最优。最终找到一个在木桩还是怪物建模情况下，同天赋同装备情况下都优于cat/contra/contra_new的策略，这可能需要你对离线数据的所有feature都加以利用，并且充分探索cat/contra/contra_new，可能最终需要的是一个：哪一波小怪之后，换什么武器装备，用什么技能饰品，用什么爆发药水/物品（要考虑药水/物品CD的问题），选定目标是哪个怪，以及使用什么技能的完整策略问题。虽然每一波小怪是独立的（假设打完后会脱离战斗给出换装时间），但是技能/物品/适配/药水CD会让它们变成一个类似RL的连续决策问题。 
哦对，cat2的作者更新了，我放在cat2_new里了，新增/调整的卡片也许对搜索新策略有帮助，你看着整合一下cat2里卡片的新特性。

看看路线是否需要做改变，以及后续如何开展

# GPT:
**路线需要调整，但不需要推翻。** 应当保留原来的“离线数据＋expert＋校准 simulator＋搜索＋Cat2 执行”，把优化对象从“某套装备下的技能循环”升级为：

> **副本开始前选择固定天赋；波次之间规划装备、物品和冷却；每波战斗中动态决定目标、技能、姿态与 next-swing queue。**

不过，目前最重要的下一步还不是生成巨大的装备—策略表，而是**修好强 expert 的完整执行基线，先获得一个可信、可重复的同装备同天赋策略提升实验**。

我核对了仓库和附件。下面先处理 API 与管理员回复，再谈项目现状、Cat2 新能力和具体实施路线。**你暂时不需要上线 WoW。**

---

## 一、Chronicle 新 API：源码上已有关键能力，但本次不能确认线上部署状态

### 1. 新日志发现已经有了不依赖 PDF 的接口设计

Chronicle 当前公开源码确实注册了以下 external API，统一前缀为 `/api/external/v1`：

| 接口                                                   | 对你的用途                    | 需要区分的边界         |
| ---------------------------------------------------- | ------------------------ | --------------- |
| `/raidlogs/recent`                                   | 分页发现新日志，支持按副本、上传时间等筛选    | 不是个人 DPS 排行榜    |
| `/characters/{server}/{realm}/{character}/instances` | 获取同一个角色参加过的多次副本记录        | 不只保留这个人的最佳一次    |
| `/raidlogs/instances/{instance_id}`                  | 获取副本、encounter、玩家和敌方活动信息 | 不是完整客户端状态       |
| `/raidlogs/instances/{instance_id}/ranking-records`  | 获取该日志中每个玩家的已存排名记录        | 不是跨全部日志的全服榜     |
| `/raidlogs/instances/{instance_id}/events/{type}`    | 下载压缩的 protobuf 事件流       | 不意味着每类历史事件都一定存在 |
| `/leaderboards/speedruns`                            | 获取团队速通榜                  | **不是个人 DPS 榜**  |

这些都能在当前路由注册源码中找到。**但我没有在这份 external 路由表中找到个人全局 DPS leaderboard 接口。** 因而不能把“新增了 speedrun leaderboard”理解为管理员承诺的个人 DPS 榜已经完成。

对你最有价值的，实际上是前两个接口：

```text
近期上传 / 某角色历史
          ↓
   instance ID / slug
          ↓
实例信息 + 排名记录 + 各类事件流
```

**只要这些接口已经部署并能正常返回，就可以不再通过网页/PDF提取新日志 ID。** 是否有个人 DPS 榜，并不决定能否发现新日志；排行榜可以退回它应该承担的角色——筛选值得研究的玩家和表现。

此外，`recent` 同时支持：

* `after_date`：按实际活动开始时间筛选。
* `upload_after`：按日志上传时间筛选。

对于持续抓取，**`upload_after` 很重要**：有人今天上传上周的战斗，只按战斗时间增量扫描就可能漏掉。当前响应也包含日志 ID、slug、上传时间、开始/结束时间等字段。

### 2. 限流确实已经写入源码

当前实现是 **每进程、每 IP 的 token bucket：补充速率 60 次/分钟，burst 20**，并返回 `RateLimit-Limit`、`RateLimit-Remaining`；超过限制时返回 429 和 `Retry-After`。这不是每个 worker 都各有 60 次额度，也不是已经实现了按用户分级的配额。

我建议抓取器先采用跨 worker 共享的限流器，保守配置在每分钟 40–48 次左右，结合缓存、断点恢复和 429 退避。这是建议的客户端设置，不是我已经实测过的吞吐保证。

### 3. Upper Tower 空榜：现在不能认定是“只是 UI”

本次环境没有成功取得 Capy 的有效线上 JSON：页面请求受抓取限制，API 请求也未能完成。**这些是本次访问环境的限制，不能当成网站后台实际报错，更不能据此诊断网站宕机。**

不过，我核对前端源码后可以排除一个很容易误判的方向：

> **你提供的 `tab=leaderboard` 在当前源码里是有效用法，不应直接改成“URL 参数写错了”。**

外层页面将它落到 DPS 视图，内层 `InstanceView` 再把它识别为 leaderboard 子页。

真正需要对照的是浏览器发出的请求：

```text
/api/v1/rankings/encounters?instance_name=Upper...
/api/v1/rankings/leaderboard?instance_names=Upper...
```

注意前者是单数 `instance_name`，后者是复数 `instance_names`；还要对照 boss-only、未知专精过滤、时间和难度等条件。

判断标准应该是：

**同样筛选条件的 leaderboard JSON 有记录，页面没显示**，才进一步怀疑 UI 解析、过滤或缓存。**单场日志存在，但 leaderboard JSON 本身为空**，仍然可能是后台排名聚合、资格筛选、索引或缓存问题——不能据此宣布只是网页显示故障。

---

## 二、给管理员的英文回复

以下可以直接发到原帖；**我没有在 Discord 代发**。

> Thanks! Yes, multiple runs per player would be very useful. The best-performance DPS board is useful for discovering players, but I also need their other runs to compare rotations across different gear, talent builds, encounter lengths, and cooldown usage—not just each player’s single best result.
>
> I checked the current public source and found the recent-raid, character-instance-history, per-instance ranking-records, and event-stream routes. Those look like the right way to discover and download new logs without manually extracting IDs from the website. I haven’t confirmed all of those routes against the live deployment yet. Is the individual DPS leaderboard also available under the external API now? I only found the speedrun leaderboard in the external route registrations.
>
> Also, the Upper Tower of Karazhan DPS leaderboard that previously showed results is now empty for me:
>
> [https://capy.chronicleclassic.com/leaderboards?instance=Upper%20Tower%20of%20Karazhan&tab=leaderboard](https://capy.chronicleclassic.com/leaderboards?instance=Upper%20Tower%20of%20Karazhan&tab=leaderboard)
>
> Could you check whether its encounter list and leaderboard query are returning the expected records? I’m not yet sure whether this is a frontend/filter issue or a rankings aggregation, eligibility, or cache issue. The presence of individual raid logs alone would not distinguish those cases.
>
> I’ll pace requests, cache downloaded streams, and honor 429/Retry-After. I haven’t run a sustained batch against the new limits yet, so I can’t assess whether they’re restrictive. Thanks for making the API available!

我另外写了一个只读诊断脚本，可以在你的 Windows 上检查这些线上请求、保存响应和限流头。它不需要游戏在线，也不会自动把“有原始日志、没排行榜”判成 UI bug。下载在文末。

---

## 三、项目当前的位置：已经有不少基础，但尚未建立“超过强 expert”的结论

公开仓库是 **source-only**，明确排除了 `offline_data`、编译后二进制、原始 expert 插件树和本地 simulator 等输入。因此，下面的实验数字来自你上传的 roadmap 和仓库 README，**不是我本次重新跑出的结果**。

### 最重要的不是旧的正结果，而是最新结果暴露的问题

最新 checkpoint 8 中，修正绝对 seed 后的 pooled DPS 是：

| 策略                     | 报告的 pooled DPS |
| ---------------------- | -------------: |
| Candidate              |     597.735135 |
| Cat                    |     593.061237 |
| 当前 source-derived Cat2 |     538.181211 |
| Contra                 |     458.230568 |

但**单目标反转了**：

```text
Cat        571.343624
Candidate  556.436114
```

因此，现在最准确的判断是：

> **候选在某些多目标场景有潜力，但尚未证明在单目标与多目标上都优于 Cat。**

这些结果还受 source-derived adapter、机制假设与执行时序代理的限制，不能直接解释成真实插件强弱。

更大的问题是装备/护甲 canary：

```text
Cat omission       1,049
Contra omission   22,648
```

尤其 Contra 的两手武器分支在这些非 boss 场景里未被完整覆盖。**这时不能因为 candidate 能正常执行，而 Contra adapter 大量漏动作，就认为优化器已经打赢 Contra。** 当前项目把这些格子判成 `FAIL_CLOSED` 是正确的。

仓库已经存在 `fury_expert_adapter_coverage_gate_v2.py`，明确在处理 Cat 低怒非 boss 斩杀、Cat2 冷却重试、Contra 两手非 boss 分支缺输入等问题。下一步应推进这个已有版本，而不是另起一套同样有缺口的比较器。

### 这批已有数据仍然很有价值

roadmap 中的 50 个 raid、3,149 个波次、65,979 个历史 capture，以及 12 条通过 v4 因果绑定的实际动作结果，分别可用于环境分布、机制验证、行为观察与采集契约验证。

但目前还不能把它们统称为完整 offline-RL 数据集。特别是那 12 条记录，仅覆盖旋风斩、英勇打击和血性狂暴的有限状态；它们证明采集链可用，不证明候选策略好，也不覆盖新版 Cat2 的所有行为。

---

## 四、所有天赋、装备和特效能不能收齐？必须分成四个层次

**可以建立远大于你当前角色库存的内容库，而且现在离线就能开始。** 但“收齐物品名称与 tooltip”和“准确模拟所有物品效果”是两项不同工作。

我实际检查了附件中的 `wowsims-turtle-master/assets/database/db.json`，其中有：

```text
11,000 items
206 enchants
171 consumables
27,917 spells
359 itemSets
```

同时，`npcs` 和 `zones` 数组为空，encounter 条目只有 3 个。**这证明已有可利用的目录，不证明它是当前 Turtle 版本完整、正确、可模拟的数据库。** 具体文件哈希及统计在[本次附件源码审计](sandbox:/mnt/data/O2O_DPS_review_2026-09-10/source_audit.md)。

建议每个天赋、物品、套装效果都区分：

| 状态                    | 具体含义                        |
| --------------------- | --------------------------- |
| `CATALOG_KNOWN`       | 知道 ID、名字、描述、装备限制、天赋树位置与前置条件 |
| `MODEL_IMPLEMENTED`   | 已实现静态数值、触发机制、持续时间、共享 CD 等   |
| `CALIBRATED_IN_SCOPE` | 对指定版本和使用范围有实际观测验证           |
| `RUNTIME_EXECUTABLE`  | 当前用户拥有、能装备，并能通过执行端正确使用      |

比如一件你没有的饰品，完全可能已经知道 ID 和描述，也已有人写了模拟逻辑，但它的触发概率、ICD 或触发白名单仍未被验证。

### 什么时候才需要你上线？

**现在不用上线**：源码审查、静态内容库、API 迁移、专家适配器和仿真搜索，都可以继续。

需要登录客户端的是：读取当前实际天赋树/技能书/装备与背包状态、动态 tooltip/cache，验证新版卡片执行，以及采集具体机制实验。读取你已经导出的日志或 SavedVariables 不需要在线，但本会话没有自动挂载你本机的那些文件。

对于未拥有装备，**上线不等于就能测出其实际效果**。即使能查询 tooltip，也不能由此确认隐藏 ICD、额外攻击连锁、proc 是否影响另一只手、换装后 buff 是否保留。这些要靠拥有者数据、可用历史事件或定向合作采样补上。

最终给其他玩家使用时，应该是：

```text
通用内容库：支持尽可能多的装备
实际规划器：只从该玩家真正拥有且可装备的集合中选择
```

不能把“数据库里有这件装备”当成“当前用户可以使用”。

---

## 五、你提出的大表方向有道理，但 key 和 value 都需要升级

### 1. AP、命中、暴击、急速不足以唯一决定策略

你的想法抓住了“很多装备最终体现为属性组合”，但这里不能压缩得过早。

例如两套装备 AP、暴击、命中相同，仍可能有不同的：

**主副手攻速与伤害范围、武器类型/技能、天赋等级、套装阈值、武器 proc、附魔、饰品效果、目标护甲、团队增益和攻击资格。**

这些变量会改变怒气获得、平砍时序、猛击机会成本和英勇/顺劈选择。因此，正确的“装备等价”应当接近：

> **两套装备导出的战斗机制状态等价，而不是只有几项面板属性相同。**

同样，value 不宜是固定序列：

```text
嗜血 → 旋风斩 → 猛击 → 英勇……
```

而应当是**根据战斗状态继续决策的控制器**：

```text
policy(
    rage,
    GCD,
    MH/OH remaining,
    queue,
    cooldowns,
    buffs,
    live targets,
    target HP,
    encounter context
) → ordered action plan
```

暴击、未命中、proc、目标提前死亡都会改变后续动作；固定循环表无法充分表达这些变化。

### 2. “每 20 AP 一个档”可以保留，但应当后置为压缩策略

建议先按精确属性做仿真搜索，再判断能否合并：

```text
精确属性搜索
      ↓
比较相邻属性点的策略与损失
      ↓
允许损失内合并为一个桶
      ↓
分界附近自动细分
```

20 AP 是一个可测试的初始分桶建议，不是天然正确的步长。对于套装件数、命中阈值、武器技能等可能出现策略转折的变量，应保留离散边界。

最后的客户端产物可以是**稀疏策略库＋小型决策树**。离线缓存很大没有关系，但不必把完整笛卡尔积装进 Lua。

### 3. 真正需要增加的是三层决策，而不是一张更长的技能表

**副本级：固定天赋。**

$$
\tau^*
=
\arg\max_{\tau}
\mathbb E[J_{\text{whole dungeon}}\mid \tau,\text{inventory}]
$$

这里不能每波挑一个最优天赋再平均；必须对整段副本固定同一个 \(\tau\)。

**波间级：装备与冷却规划。**

状态包括当前装配、剩余技能 CD、共享药水/物品 CD、物品数量、持续 buff、资源，以及预计赶路与换装时间。

**波内级：战斗控制。**

决定目标、姿态、GCD 技能、next-swing queue、取消 queue、爆发物品和有意等待。

三个层级相连：

```text
固定天赋与库存
      ↓
下一波的装备 / 爆发预算
      ↓
波内动态动作策略
      ↓
实际结束时间、剩余CD、资源、buff
      ↓
下一波重新规划
```

**脱战只改变一部分可执行动作，不意味着环境状态重置。** 这就是你指出的跨波连续决策问题。

另外，factorized action 不等于各 lane 完全独立。切姿态、物品、queue 和技能之间仍可能共享资源或互相影响，最终应输出**有顺序、前置条件和互斥约束的 `ActionPlan`**。

---

## 六、怪物分组不能直接依赖 UUID；环境模型也不能只有“几个目标”

这里要区分四种身份：

```text
instance UUID
encounter UUID
NPC GUID
creature entry
```

它们分别对应副本记录、战斗片段、具体单位和生物类型。**不能默认一个 GUID 自带“它属于第几波”的语义，也不能把相同 entry 当作同一只怪或同一波。**

你已有的 hostile activity、时间重叠、死亡事件、co-hit 等重建工作应该继续利用，但升级为：

> **波次模板＋这次实际拉怪结果＋分组置信度。**

例如一组默认怪物，实战可能被拆拉、控制、连拉，或有额外怪加入。历史上没被同一个 AoE 命中，并不能直接证明两只怪不在同一波。

本次附件中没有完整 ContraMark。我检查到新版 Contra 的 `Contra_Guids.lua` 主要是 GUID 收集与时效维护，**不能据此宣布已经找到了固定怪群数据库**。这个边界也记录在[源码审计](sandbox:/mnt/data/O2O_DPS_review_2026-09-10/source_audit.md)。

### 模拟器需要逐目标死亡，而不只是固定 target count

至少要把这些内容放进目标模型：

```text
怪物类型与角色
存活状态
HP 或 HP 分布
等级、护甲与减益
技能攻击资格
控制 / 免疫 / 移动窗口
危险目标优先级
```

尤其需要修正之前已经暴露的一个问题：

> **团队日志里的 kill-budget proxy，不能直接当成单玩家独自打这只怪的精确生命值。**

应当让玩家伤害与背景团队伤害共同推进目标死亡，并在死亡后移除目标。否则优化器可能一直在模拟多目标顺劈，但真实第二目标早已死亡；也可能把整个团队的血量预算交给一个玩家，导致 TTK 完全失真。你的 roadmap 已经明确识别过这个缺口。

还要分清两种实验：

**固定历史时长/目标存活窗口重放**，可以测试给定环境中的输出效率；**会改变击杀时间的全副本规划**，则需要内生 HP 和死亡动态。不能一边声称策略改变了清怪速度，一边把历史死亡时间固定不动。

---

## 七、新版 Cat2 值得利用，但必须按真实执行语义整合

我已解包检查新版 Cat2。以下是**当前版本确认具备的能力**；由于没有完整旧部署 Cat2 源码，不把它们全部认定为“这次更新新增”。

| 当前卡片/能力                   | 对搜索的价值                   | 需要注意的源码行为                    |
| ------------------------- | ------------------------ | ---------------------------- |
| `SlamAfterMainSkills`     | 搜索主技能 CD 阈值、怒气阈值、MH 剩余窗口 | 根据实际学会的 BT/MS/WW 检查，不是固定一种天赋 |
| `SlamFlurry`              | 搜索 Flurry、怒气和猛击窗口交互      | 依赖可信的 aura 与 swing 模型        |
| `OverpowerAfterMainSkill` | 搜索压制与姿态切换机会成本            | 不同分支的怒气条件不完全一致，应按源码执行        |
| `CleaveFrontOnly`         | 区分附近目标与真正合格的顺劈目标         | 依赖 UnitXP 等支持；缺信息不能硬补正面目标数   |
| `WhirlwindGroup`          | 群体 WW、装备减耗与阈值搜索          | 实际条件是附近至少 3 个敌人，并有兄弟会三件减耗分支  |
| `ExecuteNearbyTarget`     | 多目标斩杀选择                  | 可遍历多个目标提交请求，最后返回 `false`     |
| 药水与上下饰品卡                  | 爆发、怒气和跨波 CD 调度           | 仍受具体卡条件、饰品白名单与执行契约限制         |

这些发现及行号见[附件源码审计](sandbox:/mnt/data/O2O_DPS_review_2026-09-10/source_audit.md)。

### 两个语义问题尤其重要

**第一，`return true/false` 不是施法成功/失败。**

`HeroicStrike` 调用 Cast 后没有返回 true，允许后面的卡继续运行；`ExecuteNearbyTarget` 甚至可能提交多个目标施法请求后仍返回 false。因此，适配器必须观察实际 sink 和后续客户端/服务器结果，而不是只读卡返回值。

**第二，新增目标选择不能简化成“多了一个 Execute 动作”。**

`ExecuteNearbyTarget` 使用 `pairs` 扫描列表，这不是一个显式定义的最优目标优先级。新策略应该明确选择哪只怪，再输出相应执行计划，不能把扫描顺序当成搜索得到的策略。

现有 `cat2_saved_profile_adapter_v1.py` 对卡片顺序、配置字段和源码身份有严格约束。新版本应建立独立的 v2 profile/source contract，不能替换文件后继续沿用旧结果。

### 建议怎样集成

保留 Cat2 公共 runner，通过扩展层增加统一的动作契约：

```text
需要哪些状态字段
动作 lane
合法条件
可能产生哪些 API 请求
是否阻止后续卡
是否有意等待
是否取消或保持 queue
是否切换并恢复目标
是否改变装配
```

特别要处理：

> **策略决定 WAIT 时，后面的 fallback 不能立即补一个技能，把等待决策抵消。**

同样，换装之后必须让依赖装备的运行数据重新刷新，并确认实际装备状态；不能只修改规划器里的一组数值。

### Contra260817 还有一个输入完整性问题

该 RAR 已成功解包，但其 TOC 引用的两个文件不在附件里：

```text
Contra_Debuff.lua
Contra_UI_DB.lua
```

这不证明你本机安装损坏，可能那些文件已经存在于本地。不过，**当前附件还不能作为完整封存的 expert baseline**。

另外，旧 `Contra.zip` 的实际加载入口是 `Contra_ALL.lua`，不是旁边的 `Contra.lua`。这些差异直接影响“我们到底在和哪套原始策略比较”，应先处理，而不是把它们当成无关打包细节。[源码审计](sandbox:/mnt/data/O2O_DPS_review_2026-09-10/source_audit.md)

---

## 八、我建议对原 roadmap 做一个重要修正：不要让“精确历史状态恢复”阻塞所有优化

原 roadmap 很重视证据边界，这是必要的。但接下来应该区分四件事：

| 能力                          | 是否一定需要精确恢复历史玩家的隐藏状态？     |
| --------------------------- | ------------------------ |
| 从仿真初始状态运行完整 expert policy   | 不需要                      |
| 对仿真生成状态做搜索并训练仿真 teacher     | 不需要                      |
| 声称对某条历史记录进行了精确 midstate 反事实 | 需要更强的状态可辨识证据，很多字段可能只能建分布 |
| 声称现实全面优于 expert 并部署         | 需要额外机制验证和真实评估            |

**不能把真实服务器 RNG、完整历史 queue intent 等不可直接观察的内容，设成所有研究继续开展的统一前置条件。**

### 1. 现在就能继续的路径

现有 time-zero prefix replay 已经验证过一部分可重复性。虽然它不是高效 snapshot，但可以先采用：

```text
固定初始配置与 seed
        ↓
重新播放同一段完整 prefix
        ↓
在分歧点注入不同动作
        ↓
相同评估 horizon 比较
```

这样可以继续建立仿真 teacher，只需把来源明确标成 `SIMULATED`，不要冒充历史玩家 exact midstate。现有 prefix gate 的确只证明从时间零点重放，不证明通用 restore。

更简单的第一步甚至不需要逐状态分叉：

> **直接优化完整控制器参数，每次从头跑完整 encounter。**

例如搜索怒气预算、queue/cancel 边界、猛击窗口、主技能保留时间和爆发等待参数。先用坐标搜索、CEM、进化搜索或序贯淘汰获得一个可信提升，再发展更细的 beam search。

### 2. Snapshot 仍值得做，但理由是正确性与效率

后续高效 snapshot 要覆盖的不只是面板状态，还包括：

**RNG、pending-event scheduler、同时间事件顺序、accepted-but-not-active queue、全部 aura/proc/ICD、各目标状态，以及 expert 自身的内部状态。**

“导出怒气、GCD 和几个 CD”不等于能恢复整个 simulator。

验证标准应是：连续运行与 checkpoint restore 后运行，在同一后续动作流下逐事件一致。再分别测试目标死亡、Flurry 边界、换武器和 queue 替换。

### 3. 历史数据仍可以很有用，不必强行变成完整 RL 状态

它可以提供：

**场景分布、装备/天赋分布、行为候选、目标生命周期、团队背景输出、机制参数证据。**

不确定的状态保留缺失或 belief 分布，搜索在合理的不确定性范围内评估，而不是填一个假精确值。

还有一点需要纠正：**RL 的区间奖励，不要求每一点伤害都能独占归因给前一个技能。** 真正重要的是正确的决策时刻、动作/queue 语义、时间间隔、终止和观测过程。当然，这并不意味着现有 12 条动作碎片已经足够训练完整策略；它们仍缺完整 episode 等条件。

---

## 九、后续按这个顺序开展，最有机会真正得到更强策略

### 阶段 1：闭合输入，修好强 baseline

首先封存实际加载的 Cat、Contra、完整 Contra260817 和新版 Cat2：源码、TOC、间接依赖、配置、入口、按键节奏与扩展 API 版本。

推进已有 coverage V2，解决两手非 boss 分支、低怒斩杀、WW 冷却重试、queue 替换和一次多 sink。

**验收不是“把 omission 归类完就算通过”，而是所有参与比较的强 expert，在该测试域里的实际行为都被正确模拟。** 原插件真实失败可以如实保留；adapter 缺输入不能冒充真实失败。

### 阶段 2：先完成一个同装备、同天赋的策略提升实验

先针对当前已暴露的**单目标落后 Cat**做优化，不急着靠 AoE 平均分把它掩盖。

在已支持的固定装备、天赋、机制域内，优化：

```text
主技能怒气保留
HS / Cleave 的 queue、cancel 与替换
Slam 与 MH/OH、GCD 的相对窗口
Execute 阶段切换
爆发与等待
```

比较必须是完整 policy、完整 encounter、相同执行模型。保留 Cat/Contra 原始可执行基线，不让新策略享有零延迟，而专家使用固定 100 ms 重试代理。

最终用独立 seed 和 held-out 场景评估，报告相对**最强有效 expert**的配对差值和置信区间。单目标、多目标分开；搜索阶段用过的 seed 不再充当最终证明。

### 阶段 3：API-first 数据迁移与内容库并行

你的仓库已经有 `chronicle_combatant_sidecar.py`，它使用官方 external API 下载并解析 CombatantInfo，但当前 decoder 仅实现该类消息和相应 framing。**应复用它的下载、缓存与 framing 部分，逐类扩展，而不是误认为全部事件 decoder 已经写完。**

先选 3–5 个能和现有官方导出对照的 raid，检查事件数量、ID、时间、伤害聚合、装备/天赋和 consume provenance，再扩大抓取。

增量使用 `upload_after`、重叠回扫和去重；保存每类 stream 的 available/empty/unavailable/decode-error。分页过程中仍有新上传时，要处理页漂移，不能仅看到 `has_more=false` 就宣布历史全集无遗漏。

内容库先覆盖你拥有、日志高频、或明显会改变动作选择的装备效果，不必等全部一万多件物品都标定完成。

### 阶段 4：先做“两波连续战斗”，再做全副本

最小例子：

```text
小怪 A
  ↓
脱战、移动、换装
  ↓
Boss B
```

整段固定天赋，技能/饰品/药水 CD 不重置，物品数量连续，换装时间计入。

这能直接检验你最关心的问题：

> A 波现在开爆发多打一点，是否导致 B 波损失更多？
> 换武器的收益，是否抵得过换装与冷却代价？

先用小规模动作集合精确枚举一个参考最优解，检查规划器是否正确，再扩展到更大的 DP/beam/MPC。**不要把每波独立最优拼在一起，就称为全副本最优。**

### 阶段 5：固定天赋外层搜索、装备策略与 Lua 蒸馏

有了连续环境，再搜索全副本固定天赋。初期可以从若干合法完整天赋候选开始，随后在合法树约束内做邻域搜索，而不是一开始枚举所有点数组合。

输出应是：

```text
副本固定天赋建议
        +
按实际库存约束的波间装备/CD规划
        +
波内动态控制器
        ↓
紧凑 Lua / Cat2 ActionPlan
```

蒸馏后还要比较它与搜索 teacher 的差距，尤其是有意等待、切目标和多动作顺序，不能只计算技能分类准确率。

### 阶段 6：最后才做有针对性的实机验证

现在不建议再让你重复做一轮“12 次动作写盘成功”的相同 smoke。

下一轮实机应该针对**新增的不确定机制或运行语义**：Slam/平砍时序、queue/cancel、特定武器与套装、共享 CD、换装后效果保留，以及新版多目标卡的 sink 顺序。

这些实验的选择原则应该是：

> **优先测最可能改变最佳动作排序的未知项，而不是平均地把所有字段再采一遍。**

新版 Cat2 的接线需要新版本测试，但旧采集链通过的部分不应无意义重做。

---

## 十、最终“超过 expert 和榜一”的验收，要拆成两个独立结论

**第一类：同装备、同天赋的策略提升。**

控制装备、天赋、团队背景、目标环境和执行条件，比较完整策略。这里才回答“我们的控制器是否比 Cat/Contra/Contra260817 更强”。

**第二类：允许天赋选择与波间换装的系统提升。**

这里可以加入更优固定天赋、物品调度、换装和目标选择。但不能把新增装备/天赋收益拿来证明第一类结论。

对于网站榜一，还要额外避免一个陷阱：

> **一条历史最高 DPS，是特定装备、团队、击杀时间和 RNG 下的观测，不是该玩家策略的期望值。**

可以比较匹配环境中的历史行为 policy、可执行轨迹重放或行为模型；但不能把新装备下无法执行的历史技能时间表硬塞进 sim，再宣布击败榜一。历史最大值和可部署策略的平均收益也应分开报告。

你提出的最终目标可以保留，但当前科学主线应该收敛为：

> **先证明一个受支持环境域内，同装备同天赋的完整策略确实超过最强有效 expert；然后证明跨波规划有额外收益；最后扩到天赋、装备和完整副本，而不是一次性用一个大表覆盖所有尚未可信建模的内容。**

---

### 本次交付

[完整修订路线与实施计划](sandbox:/mnt/data/O2O_DPS_review_2026-09-10/revised_roadmap.md) 包含分层状态设计、现有模块衔接、各阶段验收和研究/训练/部署权限分离。

[审查与诊断完整包 ZIP](sandbox:/mnt/data/O2O_DPS_review_2026-09-10.zip) 包含英文管理员回复、附件源码审计、文件哈希清单，以及低频只读 API 诊断脚本。

脚本在 Windows 上的运行方式是：

```powershell
py -3 .\chronicle_probe.py --out .\probe-upper-kara
```

本包脚本通过了 **14 项离线合成测试**，但没有获得本环境的线上 API 验证；它不会修改网站、插件或你的仓库。**当前可以继续离线开发，下一次上线应服务于具体机制或新版执行契约验证，不必为了继续推进项目先重新采一批相同的基础数据。**


**路线需要调整，但不是推倒重来。** 保留“离线数据＋expert＋校准仿真＋搜索＋Cat2 执行”的主干，把优化对象从“某个状态下选哪个技能”，升级为：

> **固定整本副本的天赋，在装备可用性和跨波次冷却约束下，联合优化换装、爆发、消耗品、目标选择与波次内输出策略。**

同时，当前最优先的工作不是直接扩大搜索规模，而是补齐 **API 数据入口、expert 的真实执行语义，以及能够正确传递状态的副本仿真环境**。

我核对了仓库 `71283b0…`、roadmap 和附件。需要先说明一个审查边界：公开仓库明确排除了实际 `offline_data`、编译后的 bridge、修改后的 simulator，以及 BrainOfCat/Cat2 等运行目录。因此下面对历史实验结果的判断，依据的是项目记录和可见实现，不是我重新运行了那批完整仿真。

---

## 一、Chronicle 新接口：源码已经有实质进展，但还不能宣布“生产接口正常、只是 UI 问题”

### 1. 新日志发现和事件下载，已经不必在设计上依赖 PDF

我检查到 Chronicle 当前正式 External API 已注册这些路由，前缀是 `/api/external/v1`：

| 接口                                                   | 已实现的源码能力                                     | 对项目的意义               |
| ---------------------------------------------------- | -------------------------------------------- | -------------------- |
| `/raidlogs/recent`                                   | 按副本、活动时间、上传时间等过滤，分页返回最近实例                    | 新日志发现可以替代 PDF 索引     |
| `/characters/{server}/{realm}/{character}/instances` | 返回同一角色参加过的多个实例                               | 不局限于一个玩家的最好成绩        |
| `/raidlogs/instances/{instance_id}`                  | 实例、encounter、敌对单位活动区间、玩家等元数据                 | 可以直接取得波次重建所需的一部分信息   |
| `.../ranking-records`                                | 实例内逐玩家、逐 encounter 的伤害、时长、DPS/HPS、已有 parse 等 | 可以自行分层选取高手和重复表现      |
| `.../events/{type}`                                  | gzip 压缩的 protobuf 事件流                        | 部署可用后，可以替代网页 CSV 主流程 |
| `/leaderboards/speedruns`                            | 速度榜                                          | **不是个人 DPS 总榜**      |

**在我检查的路由注册文件中，还没有看到独立的个人 DPS 总榜接口。** 因此管理员所说的“加 leaderboard”不能概括为已经全部完成；但 `recent＋ranking-records＋events` 对你的项目其实比只提供一个“每人最好一次”的榜单更有用。

也就是说，新流程可以改成：

```text
recent / 角色历史
        ↓
instance UUID 去重
        ↓
metadata + ranking-records
        ↓
需要的 event streams
        ↓
原始数据留存 → 解码 → 状态/波次重建
```

你仓库现有导出文档仍写着“External API 只能查询已知角色历史，没有实例事件导出接口”。**这部分文档和接入代码需要升级，但旧的 50-instance 数据及其选择记录不要覆盖。** 新 API 数据应该作为新的数据版本进入项目。

还有两个具体细节需要修正。

第一，当前事件文档列出的是 **19 个 stream 名，其中 `cast` 已弃用**，不是此前 roadmap 中笼统说的“20 个全部可用”。第二，`EventMeta.index` 是 encounter 内跨 stream 的排序辅助字段；还需要保留 `is_synthetic`，不能把接口返回的一切都标为直接观测。

### 2. 排行榜为什么消失：目前不能负责任地认定根因

我尝试访问生产站的 health、OpenAPI 和你提供的排行榜页面，但请求被当前访问环境阻断，**没有得到可以据此判断站点行为的真实 HTTP 返回**。

所以目前能确认的是“源码有这些能力”，不能确认：

> 生产环境已经部署成功；Upper Karazhan 的数据能正常返回；只是网页没显示。

不过，我查到了一个可以排除的简单解释：**你的 `tab=leaderboard` 并不是明显过时的参数。**

外层 `LeaderboardsPage` 会进入 DPS 页面，内层 `InstanceView` 仍然明确识别 `tab=leaderboard`。因此不应该直接让你把它改成 `tab=dps`，然后声称问题解决——那可能只是切回另一种展示。

此外，即便 `recent` 和实例的 `ranking-records` 返回正常，也只能说明相应日志、指标仍可访问，**不能单凭这一点判定全站排行榜服务正常**。排行榜聚合、资格过滤、缓存与前端渲染仍然是不同环节。

### 3. 给管理员的英文回复

下面这段可直接贴到帖子里；**本次没有代发 Discord 消息**。

> Thanks for adding the external API endpoints and the rate limiting!
>
> Yes, multiple logs for the same player would be useful, rather than only their personal best. I’m comparing rotations across different gear, talents, fight lengths and trash packs, so retaining repeated performances matters. A best-per-player DPS board would still be useful for discovery, while recent instances and character history can provide the additional runs.
>
> From the current public source, I can see the recent-instance, instance metadata, ranking-records and binary event-stream routes. These look like they could replace my previous PDF-based log discovery and browser CSV-export workflow. I haven’t yet verified successful responses from the live deployment, so I don’t want to overstate that. Is the standalone DPS leaderboard endpoint available yet, or is it still planned?
>
> I also noticed that the Upper Tower of Karazhan DPS leaderboard is no longer showing the rankings I could see previously:
>
> `https://capy.chronicleclassic.com/leaderboards?instance=Upper%20Tower%20of%20Karazhan&tab=leaderboard`
>
> Could you check whether this is a UI/filter issue or a rankings-service/data issue? The public frontend still appears to support `tab=leaderboard`, so I’m not assuming the URL is obsolete. Knowing whether the underlying ranking records remain available would help me avoid treating an empty page as an empty dataset.
>
> I’ll use conservative pacing and respect the RateLimit headers and Retry-After. I haven’t measured enough live traffic to say whether the current limit is restrictive, and I’ll report actual request counts/statuses before asking for an increase. Thanks again!

源码里的默认限流是 **每 IP、每进程 60 requests/minute，burst 20**，并返回 `RateLimit-Limit`、`RateLimit-Remaining`，超限时有 `Retry-After`。客户端应以生产响应为准，而不是把这个源码默认值写死。

我已经附上一个只读探针，检查这些接口，无需登录 WoW。它不会抓全站，也不会绕过限流；后面给出下载和运行方式。

---

## 二、当前项目真正的位置：已经有基础，但还没有证明优于最强 expert

最新结果不能继续沿用较早的“候选明显超过 Cat”的表述。

修正 absolute seed 后，项目记录的总体加权 DPS 是：

| 策略             | 最新记录中的 pooled DPS |
| -------------- | ----------------: |
| Candidate      |        597.735135 |
| Cat 源码适配策略     |        593.061237 |
| 当前 Cat2 源码适配策略 |        538.181211 |
| Contra 源码适配策略  |        458.230568 |

但单目标已经反转为：

**Cat 571.343624 ＞ Candidate 556.436114。**

同时，这批数值仍受固定仿真假设、source-derived expert、重试时序等限制。它不是新候选对最强 expert 的完整可信胜出证明，更不是现实游戏优势。

另一个更重要的发现是：**仓库已经有 `fury_expert_adapter_coverage_gate_v2.py`。** 它针对两手武器 canary 中的 Cat、Cat2、Contra 异常路径做分类，而且明确说明：固定重试节奏的 no-op 不应直接用于 DPS 排名，缺少源码分支前置状态时应保留 `NOT_COVERED`，不能删掉这个 expert。

所以当前最有效的推进不是再写一个相似的审计报告，而是：

> **修复已有 coverage gate 指出的输入和执行缺口，让最强 expert 能在同一个环境中完整、忠实地运行。**

另外，v4 的 12 条实机样本已经证明因果采集链和即时结果归因可用，这是有价值的工程成果；但它们仍不是完整 episode，更不证明 candidate 优越。这个边界应该保留，不需要为了获得更多“PASS”反复重采同样的 smoke。

---

## 三、装备和天赋可以扩展到“你没有的装备”，但必须分清四种完整性

你提出“我的角色没有，但其他用户可能有”的需求是对的。**装备目录不能等于你的背包快照。**

我建议把下面四个集合彻底分开：

| 集合     | 表示什么                  |
| ------ | --------------------- |
| 条目目录   | 某装备、天赋、技能及其描述存在       |
| 用户可用集合 | 这个用户实际拥有、允许使用的装备和物品   |
| 仿真实现集合 | 对应效果已经在 simulator 中实现 |
| 实测验证集合 | 对应效果已通过足够的机制验证        |

目录有一件武器，不代表用户拥有；sim 有代码，不代表效果已被正确标定。

### 能从客户端读取什么？

Nampower 的文档提供了 `GetItemStats(itemId, copy)`、`GetSpellRec(spellId, copy)` 等接口。其中 `GetItemStats` 是按 itemID 读取可找到或可加载的条目，不是只读取当前装备。因此，**不拥有该物品，并不自动意味着无法获取其定义。** 但接口也明确允许返回 `nil`，并不承诺“一次枚举全服务器所有物品”。

合理流程是：

```text
版本化 itemID / talent / spellID 清单
          ↓
数据库或客户端条目
          ↓
装备静态属性 + 关联效果 spell
          ↓
机制注册表
          ↓
仿真实现与验证状态
```

其中天赋需要保留完整树结构、前置依赖、每级 rank 和关联 spell；装备需要保留套装、附魔、武器速度、伤害区间、使用效果与触发效果，而不是只压成最终 AP/暴击。

**读取描述和证明服务器效果，是两件事。** 例如条目里的 procChance、cooldown、effect 字段可以作为机制来源，但不能直接替代对实际触发条件、ICD、连锁触发、换装后状态保留的验证。

还有一个值得立即检查的采集细节：Nampower 的很多返回表和嵌套数组会复用。保存日志时应使用复制参数或立即深复制，否则后一次查询可能覆盖前一个 snapshot 的内容。

### 现在需要你上线吗？

**当前不需要。** API 检查、源码提取、catalogue 结构、expert harness 和仿真搜索都可以先离线推进。

后续只有在需要当前角色完整状态、未缓存条目查询，或具体机制实验时才需要登录客户端。并且当前会话没有接入你的本地 WoW 运行环境，**仅仅上线并不会自动让我读取你的客户端**；需要由本地采集插件导出数据。

不应为了“所有装备都标定过”而要求你逐件获取。未拥有装备的机制，应结合可用定义、其他玩家日志和针对性验证，并保留未验证标记。

---

## 四、核心设计要从“巨大的查表循环”改成“条件化反馈策略＋整本规划”

你的巨表想法可以作为**缓存设计**，但不能直接成为完整策略定义。

### 为什么 `命中/暴击/急速/AP/怪物数 → 循环` 不够？

即便这些数值完全一样，以下差异仍可能要求不同策略：

武器速度与伤害区间、双持或两手武器、武器技能、套装阈值、特效和附魔、当前怒气、主副手剩余 swing、英勇是否已排队、主技能冷却、目标护甲和减甲、怪物剩余血量及可实际命中的目标集合。

因此，同一组静态属性并不对应唯一的固定技能序列。

**“每 20 AP 一档”可以先用于检索附近的候选策略，但最终评估仍应使用精确属性。** 后续根据策略变化和损失敏感性自适应细分，而不是预先假定 20 AP 在所有状态下都可忽略。

我建议最终形式是：

```text
配置层：
    固定整本副本的天赋
    用户实际可用装备
    消耗品预算与使用限制

波次间规划层：
    是否换装 / 换哪套
    是否预先使用物品
    哪些爆发现在用，哪些留给后面

波次内反馈层：
    目标选择
    GCD 技能
    next-swing queue
    off-GCD / 饰品 / 药水
    姿态与读条控制

部署层：
    小型决策树 / 有限状态策略 / 稀疏缓存
    → Cat2 执行
```

从数学上，可以把研究对象写为：

$$
(T^*,\pi_{\text{波次间}}^*,\pi_{\text{波次内}}^*)
=
\arg\max \mathbb E[J(\tau)]
$$

约束包括：整本天赋固定、只能使用用户拥有的装备、动作合法、共享冷却和物品数量满足限制。

**这里最值得搜索的不是几百万套“固定循环”，而是几类策略的组合及其条件边界。** 例如：

> 当前装备下，这波应该用哪种怒气管理策略？
> 下一波预计是高价值多目标战斗，这次是否应保留某个长 CD？
> 当前怪进入斩杀阶段后，转火收益是否大于继续维持其他目标的效果？

这才是你希望超越手工 expert 的主要空间。

---

## 五、小怪波次不是 UUID 查表问题，整本副本也不能拆成彼此独立的最高 DPS

### 1. GUID、entry 和波次要分开

日志 UUID、encounter UUID、游戏 NPC GUID、NPC entry，分别是不同层级的身份。**不能一般性地从一个 GUID 推导它属于哪一波，也不能把同 entry 当成同一只怪。**

当前 Chronicle External metadata 已包含敌对单位的活动区间，可以与已有的 hostile-wave 重建结合，而不是重新从零做。

建议保留两层：

**实际 pull：** 这次日志里真正一起打的敌人集合。

**可复用场景类型：** 用于跨日志匹配的怪物组合、技能与空间条件。

这样可以处理合拉、分拉、巡逻怪加入，以及同一种怪在不同位置重复出现的情况。

你提到的 ContraMark 可以作为辅助分组来源，但本次附件中没有发现它，**所以我没有验证到它确实保存了你所说的组间映射**。即便后续有，也应把它视为地图或拉怪先验，与实际战斗活动交叉验证，而不是覆盖实际 pull。

### 2. 怪物模型必须允许死亡时间被策略改变

现有 roadmap 已发现：whole-raid kill budget 不能直接当成单玩家打的精确 NPC HP。这个问题必须解决，否则得到的最优策略会针对错误环境。

下一版至少需要：

```text
每个目标：
    生命与护甲的估计及不确定性
    当前 debuff
    活动/可攻击状态
    背景团队伤害

个人策略：
    改变对各目标的伤害

环境：
    目标死亡后移除
    AoE 有效目标数随之变化
    进入下一波的时间随之变化
```

固定历史时长的 replay 仍然可以保留，但它回答的是“在给定时长条件下怎样输出”，不是“换策略后这场战斗会怎样结束”。

### 3. 每波局部最优，通常不是整本最优

你已经抓到了关键：脱战不等于状态重置。

波次之间至少要传递冷却、剩余 aura、可能的 proc/ICD、资源、物品数量、当前装备，以及真正经过的时间。换装本身是否改变 swing、引入装备冷却或移除效果，都应按实际 Turtle 行为建模，而不是默认免费。

因此，一波搜索的输出不能只有：

```text
本波 DPS = X
```

还应包括：

```text
本波伤害 / 时长
结束时资源
各技能和物品剩余 CD
剩余 buff / proc 状态
消耗品剩余数量
下一波可用动作条件
```

高层规划器再决定是否接受这种“本波收益＋结束状态”。

**起步用动态规划或 beam search 就可以，不必先上完整 offline RL。** 在已知或有限候选路线下，把每波策略视为一个 option，比较它对后续路线的价值；路线不确定时再做滚动重规划。

---

## 六、Cat/Contra 的利用要更忠实；Cat2 新包最重要的是执行语义，而不只是新卡片

### 1. 不能把 expert 简化成“最后一个建议技能”

当前 adapter 的 `_DecisionBuilder.emit_gcd()` 明确记录多个 raw sinks，但归一化 GCD lane 保留最后一个 sink。这可以作为有边界的 proposal 摘要，**却不足以代表客户端最终接受的动作**。

一次按宏可能发生：

```text
尝试技能 A
    → 被接受，或排入队列

尝试技能 B
    → 被拒绝，或替换队列，或等待

尝试技能 C
    → 没有产生实际动作
```

“最后调用 C”和“实际执行 C”不是一回事。

下一版应保留完整有序命令，并交给共同的执行模型处理：

$$
\text{sink sequence}
\rightarrow
\text{client acceptance / queue}
\rightarrow
\text{server result}
$$

这比再调几个怒气阈值重要得多。

此外，旧 Contra 真正加载的入口是 `Contra_ALL.lua`；同目录的其他实现不能随意拿来替代。Contra260817 则需要覆盖其实际武器、天赋和配置分支。TOC、辅助函数、SavedVariables、Nampower 设置、目标状态都应纳入 source identity。

### 2. “所有 expert 完全不看装备”这个判断需要收窄

至少你提供的新版 Cat2 `Whirlwind.lua` 就明确检查兄弟会套装，并在达到条件后降低怒气消耗。Cat/Contra 也并非完全固定、不看状态的循环。

因此，新系统的优势不应定义成：

> 旧插件不看装备，我们看装备，所以会赢。

更准确的是：

> **把装备、天赋、瞬时战斗状态与整本冷却机会成本进行联合搜索，而不是只靠作者手写有限分支。**

这仍然是很大的潜在优势，但需要通过比较证明。

### 3. 新 Cat2 包中，值得纳入搜索的能力

我已检查新包。它包含 570 个 Cards Lua 文件，其中 Warrior 55 个；但这不代表有 570 个独立动作。由于没有旧 Cat2 的完整源树，下面是**新包中已核实的能力**，不是声称它们全部都是这次新增。

| 能力                                        | 可以怎么用于优化                 |
| ----------------------------------------- | ------------------------ |
| `Slam`、`SlamAfterMainSkills`、`SlamFlurry` | 联合搜索 swing 窗口、主技能让位和怒气阈值 |
| `HeroicStrikeAlt`                         | 在同一 queue 通道下选择英勇或顺劈     |
| `ExecuteNearbyTarget`                     | 搜索斩杀目标和转火条件              |
| `OverpowerAfterMainSkill`                 | 把姿态、低怒状态与主技能机会成本联合考虑     |
| `CleaveFrontOnly`                         | 把“附近敌人数”进一步限制为可合法命中的目标   |
| 读条中断监控                                    | 把取消读条、目标失效与其他动作排序纳入执行模型  |

最容易踩坑的是卡片返回值：

**英勇/顺劈卡可能提交动作后不返回 `true`；附近目标斩杀卡可能尝试多个目标后返回 `false`；`FlowTerminate` 则返回 `true` 但根本不施法。**

另外，`CardCooldown` 是显示层，会过滤部分短冷却；它的 `nil` 不能作为统一的“技能已经可用”。这些本地源码路径和哈希已整理进[审计说明](sandbox:/mnt/data/o2o_review_20260910/README.md)。

所以整合方式应是增加一个明确的 **Cat2 capability manifest 和动作路由适配层**，而不是让搜索器直接根据 `Execute()` 的布尔值判断动作完成。

**本次没有改动你运行中的 Cat2，也没有把候选上线。** 新版后端应该另立版本，旧的 source capture 和冻结实验继续保留。

---

## 七、研究流程还有一个必须调整的地方：不要把所有训练都锁在“历史状态完全恢复”之后

这是我对原 roadmap 最重要的修改之一。

### 仿真搜索不必等待真实历史 RNG 被恢复

真实服务器的隐藏随机状态并不在日志里。你不能把“恢复出真实历史中每一个隐藏状态”设为任何策略搜索的前提。

当前已经通过的 **time-zero prefix replay**，足以作为一个较慢但有效的搜索起点：

```text
同一已定义初始状态
    → 重放相同前缀
    → 分支不同动作/策略
    → 比较共同 horizon
```

完整 snapshot/restore 很有价值，但它首先是加速和一致性能力，**不是所有优化实验的绝对前置条件**。roadmap 也已经明确目前通过的是 prefix replay，而不是任意历史 midstate 的精确恢复。

我建议把资格拆成三个独立层级：

**仿真 teacher：** 在明确机制和初始条件下产生的搜索标签，可以用于仿真策略学习，标记为 synthetic。

**历史数据：** 可以用于部分可观测行为先验、机制统计、场景分布、参数约束；缺失字段保留缺失。

**真人部署：** 要求更强的机制、执行和实战验证，继续由独立 gate 控制。

不能因为真人部署为 false，就让所有合格的仿真策略改进也永久为 false。

### Reward 也不必把每点伤害归给最后一次按键

RL 的区间 reward 可以包含白字和 proc，而不要求每点伤害都能因果归属到前一个按钮。

真正需要的是清晰的时间窗、动作语义、后续观测以及与部分可观测程度相匹配的模型。**这不意味着现有 12 条片段已经足够训练 RL**，而是说下一步应补完整轨迹，而不是追求一个不必要的“每点伤害唯一属于某次按键”的条件。

### Offline 数据要通过实际增益证明价值

现有记录中，部分 Chronicle prior 和 Cat2 proposal 只增加了 provenance，没有增加独有候选；更复杂的 L2 prior 还出现了负结果。不能把“接了离线数据”自动等同于“充分利用离线数据”。

后续应分别比较：

```text
只有 expert
expert + 搜索
expert + 搜索 + 历史行为先验
再加历史场景与机制约束
再加整本副本规划
```

这样才能知道数据真正帮助了候选生成、价值估计、场景建模，还是仅增加了系统复杂度。

---

## 八、怎样证明优于 Cat/Contra/Contra_new，以及历史高手？

这里必须拆开两个主要问题。

**第一类：固定天赋、固定装备，比较输出策略。**
所有方法使用相同装备、Buff、目标条件、按键/延迟模型和物品权限。这回答你最核心的“同条件是否优于 expert”。

**第二类：相同可用装备集合，比较完整优化系统。**
允许各方法选择自己的天赋、装备和换装方案，但资源和消耗品预算一致。这回答“自动配装＋策略规划整体是否更好”。

不能把第二类的装备收益，包装成第一类的技能策略收益。

对于历史高手还需要进一步限定：排行榜最好一次是一个具体实现值，带有团队条件和随机性。合理的模拟比较是：

> 在相同且可支持的条件下，比较新策略与该玩家行为策略的期望表现；再估计超过某条历史成绩的概率。

这和“仿真数字超过网页 DPS，因此真实插件已经超过榜一”不同。

评估上我会要求：

* **保留最强 expert 的完整策略作为候选与基线。** 不能仅让它贡献首动作，后续用弱 continuation。
* **使用新的未参与调整的数据作最终测试。** 旧 49 个 held-out instance 一旦被用于指导修改，就不再是完全 untouched 的最终测试集。
* **保留逐 rollout 的可加统计。** 有效伤害、时长、TTK、配对身份、结束状态都应留存，不再依靠 aggregate float 反推结果。

相同 seed 可以降噪，但策略改变后随机数的消耗路径也可能改变。需要明确随机流如何耦合，不能把“seed 相同”自动写成“每个对应 proc 都使用相同随机事件”。

最终目标建议写成：**在预先定义的装备和场景域内，对最强基线取得具有置信区间支持的改善，并在重要子域没有不可接受的退步。** 当前单目标输 Cat，恰好说明不能只盯总体 pooled 值。

---

## 九、后续怎么开展：按交付物推进，而不是再扩一份更长的路线图

| 顺序 | 工作                  | 应交付什么                                                                     |
| -- | ------------------- | ------------------------------------------------------------------------- |
| 1  | **API 接入升级**        | 生产探测结果、分页发现器、共享限流器、严格事件解码、逐 stream 可用性记录                                  |
| 2  | **修复 expert 执行与覆盖** | 在现有 coverage gate v2 上补输入，建立有序 sink 的 acceptance/queue 模型；覆盖 Contra260817 |
| 3  | **接入新版 Cat2**       | source/profile 锁定、capability manifest、多 sink/返回值/中断顺序的契约测试                |
| 4  | **先做一个可信的固定配置策略改进** | 同天赋同装备、完整时长、最强 expert 对照、可重复的 full-policy 搜索结果                            |
| 5  | **补整本副本环境**         | 动态目标死亡、背景团队模型、波次间冷却/资源/装备状态传递                                             |
| 6  | **加入天赋与装备外层搜索**     | raid 内固定天赋、合法换装序列、消耗品预算；与纯策略收益分开报告                                        |
| 7  | **蒸馏与实机验证**         | 轻量反馈策略、独立部署 gate、针对性采集、真实对照与 fallback                                     |

其中第 4 步可以先利用已有 clean profile 和 time-zero replay 开始，**不用等待所有物品、所有天赋、所有职业完全标定**。但接口从现在就要保留整本副本需要的状态，避免以后推倒重做。

我会把下一阶段的明确目标定为：

> **先让原始 Cat、Contra 和 Contra260817 在同一个可信执行模型中完整运行；在一个固定天赋装备域内，搜索出对最强 expert 有可重复优势的反馈策略。随后把这个波次策略作为 option，接入跨波次冷却、换装和天赋外层规划。**

这比直接生成一个覆盖全装备空间的巨表，更容易找出真正有效的提升，也更容易定位失败究竟来自策略、expert 翻译还是 simulator。

### 本次交付

[完整审计、开发清单和只读探针下载](sandbox:/mnt/data/O2O_DPS_review_20260910.zip)

也可单独查看[审计与下一阶段执行说明](sandbox:/mnt/data/o2o_review_20260910/README.md)、[管理员英文消息](sandbox:/mnt/data/o2o_review_20260910/admin_message.txt)和[API 探针](sandbox:/mnt/data/o2o_review_20260910/chronicle_api_probe.py)。

探针在 Windows 上运行：

```powershell
py -3 .\chronicle_api_probe.py --event-type spell_go
```

它会测试目标副本和对照副本、读取一条目标日志的 metadata/ranking-records，并检查一个事件流的 gzip 与消息边界。**8 项本地合成格式测试已通过；生产 API 尚未由本次环境验证，protobuf 字段完整性也不是这个探针已经完成的工作。**

**当前无需你重新上线。首先值得解决的是数据入口和真实 expert 执行模型；等这两层清楚以后，再把有限的游戏采样用在真正会改变策略优劣判断的机制上。**
