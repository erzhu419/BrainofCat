# 我：
Contra/cat/cat2 是3个turtle wow的输出插件，DPSSim是个turtle wow的鸟德（不确定还有没有其他dps职业/天赋，也不确定是否标定过）的仿真。contra的战士模块做的很好，反馈说比cat的实际dps更高。https://capy.chronicleclassic.com/ 是所有的战斗日志记录网站。
现在想做一个结合offline2online与策略优化的插件，历史数据在https://capy.chronicleclassic.com/ ，Contra和cat2/cat 作为expert policy，DPSSim作为仿真，外加我还可以实际在游戏里交互进行新的数据采集与标定。
帮我设计一套全新的dps宏或者插件的逻辑，结合offline2online与expert policy based optimization，用RL也行，用搜索也行，什么都行，可以从https://capy.chronicleclassic.com/ 里扒每个副本每个职业每个天赋dps第一名输出技能循环是什么，都爬下来然后当作offline data。
whatever，总之就输出职业把dps推到最高，比现在contra/cat2/cat都好，输出形式可以是宏，或者你自己创造，或者用cat2中的卡片形式，都可以，设计个方案

# GPT:
我看完你给的 **Cat、Cat2、DPSSim** 的核心结构，也查了 Chronicle/Capy 当前的站点和源码结构。我的结论是：**不要做“另一个更复杂的 Cat 优先级表”，也不要直接上 PPO。最有希望真正超过 Contra/Cat2/Cat 的方案，是做一个 `Expert-Guided Policy Compiler`：训练端很重，游戏内执行端很轻。**

我暂时叫它 **Cat3 / O2O-DPS**。

### 核心形态

训练端：

**Chronicle 顶级日志 + Contra/Cat/Cat2 expert → 校准后的 simulator → expert-guided search / offline RL → policy distillation**

游戏内：

**Cat2 Card 执行器 + 一个 Learned Policy Brain + fallback expert**

换句话说，不让 RL 模型直接塞进 WoW，而是让训练系统最后**编译出一个很小的 Lua 决策树/策略表**。

---

## 我从你现有代码里看到的最重要的东西

Cat2 其实已经是非常好的“执行后端”。

它现在是：

`PlayerInformation snapshot → passive cards → 从上往下遍历 Card → 第一个返回 true 的动作终止`

这意味着我们不需要推翻 Cat2，只需要把“**Card 的排列顺序是谁决定的**”换掉。

更关键的是，我看了 Warrior Card，有个非常值得利用的细节：

`HeroicStrike.lua` 施放英勇打击之后**没有 `return true`**。

也就是说 Cat2 已经隐式把：

**英勇/顺劈的 next-swing queue**

和

**嗜血/旋风斩/猛击/斩杀等 GCD action**

分成了两个可以在同一次按键中并行处理的控制通道。

这比把所有技能看成一个 categorical action 的普通 RL 设计高级得多。

所以新模型不应该是：

$$
a_t \in \{\text{嗜血, 旋风斩, 英勇, 猛击...}\}
$$

而应该是 factorized action：

$$
a_t=
(a_{\text{GCD}},
a_{\text{swing queue}},
a_{\text{offGCD}},
a_{\text{stance}},
a_{\text{target}})
$$

例如同时输出：

> queue = 英勇打击
> GCD = 嗜血
> offGCD = 死亡之愿
> stance = keep berserker

这本身就可能比传统“一条 if-else priority list”拥有更好的策略表达能力。

而 Cat 的 `WarriorEvil.lua` 则已经是一个相当不错的 expert controller：它不是简单的技能优先级，而是在做**动态怒气预算、主手 swing timing、猛击窗口、WW/CD reserve、斩杀、姿态切换、HS 阈值动态计算**。所以它非常适合作为 expert prior。

DPSSim 这边我也核过实际源码。README 某些地方提过 Warrior，但**现在真正实现的代码基本就是 Balance Druid**：`DruidPlayer + DruidSkillManager + DruidStrategyManager`，没有完整 Warrior simulator。因此第一版最好把它认定为**鸟德数字孪生的雏形**，不要假定它已经是一个通用 WoW simulator。

---

# 我建议的完整方案

1. **Chronicle 不抓“DPS 第一名”，而是抓 top K 完整 trajectory。**
   每个 `instance × boss × class × spec` 不取第一名，而取 Top 20～100，再取一部分中位数样本。Chronicle 本身支持 encounter、damage、gear、player、leaderboard 等分析，而且 Capy 当前存在 `/leaderboards` 路由；Chronicle 的公开说明也明确说 guild pages 会公开 raid history、character names、performance metrics。([capy.chronicleclassic.com][1])

   真正的数据单位应该是：

   `state_t → action_t → combat events → state_t+1`

   而不是：

   `玩家A DPS=1500，技能顺序=XXXX`

   因为 raw DPS 的 confounding 太严重。先拟合：

   $$
   \widehat{DPS}
   =
   f(
   gear,\ talents,\ buffs,\ raid\ debuffs,\ killtime,\ boss,\ targetcount
   )
   $$

   然后计算：

   $$
   execution\_residual
   =
   DPS_{actual}-\widehat{DPS}
   $$

   **真正值得模仿的是 residual 特别高的玩家，而不是 raw DPS 第一名。**

   这会自动排除很多“装备碾压/世界 Buff/超短击杀导致的榜一”。

2. **建立统一 State，不要让每个 expert 使用自己的世界观。**
   核心公共状态我会定义成：

   `boss/phase, combat_time, estimated_remaining_time, targetHP, target_count, rage/mana/energy, GCD, casting, MH/OH swing timer, skill CDs, buffs duration/stacks, target debuffs, stance/form, queued swing attack, behind/range, recent actions`

   再加静态 context：

   `gear, talents, stats, raid buffs/debuffs, player latency/key-spam interval`

   一个特别重要的点是：**绝不能把真实 fight remaining time 从日志喂给 policy**，这是未来信息泄露。

   在线应计算：

   $$
   \hat T_{remaining}
   =
   \frac{\text{Boss remaining HP}}
   {\text{recent raid DPS}}
   $$

   再给一个 uncertainty。

   这样模型才能学会诸如：

   > 饰品还有 70 秒 CD，Boss 大概 45 秒死，是现在全开还是等下一轮？

3. **把 Contra、Cat、Cat2 都变成 callable expert policy。**
   不是读取它们输出的 DPS，而是做 adapter：

   `π_contra(s)`
   `π_cat(s)`
   `π_cat2(s)`
   `π_log(s)`

   给它一个统一 state，让它返回“此刻想做什么”。

   Contra 可以先当 black-box expert。Cat/Cat2 则非常容易改：把 `CastSpellByName()` 替换成 `EmitAction()`，就可以离线 replay。

   Chronicle 上的高手日志再训练一个 Behavior Cloning policy：

   $$
   \pi_{log}(a|s)
   $$

   最后每个 state 都有四个老师投票。

   我不建议简单 majority voting，而是训练一个 **expert gating network**：

   $$
   w_e(s)=P(expert=e\mid s)
   $$

   比如某些 warrior swing/rage 状态 Contra 更可靠，某些 Boss 爆发窗口排行榜玩家更可靠，某些罕见状态 Cat 更完整。

4. **DPSSim 不作为真理，而作为需要标定的 world model。**
   你现在真实游戏交互数据的最大价值就在这里。

   每次你实战运行插件，都额外记录：

   `state / requested action / actual cast / cast latency / damage result / proc / resource / swing event`

   然后让 DPSSim 在完全相同 initial state 下 replay。

   调：

   `latency、server timing、proc probability、damage distribution、swing reset、DoT tick timing、buff interaction……`

   目标不是：

   > simulator DPS 和日志平均 DPS 一样

   而是：

   > simulator 对 **action difference** 的预测正确。

   即真实世界：

   $$
   D(s,a_1)-D(s,a_2)
   $$

   simulator 也应该保持相同方向。

   **policy optimization 最重要的是 counterfactual ordering，而不是绝对 DPS。**

5. **核心优化器我不会先用 RL，而会用 Expert-Guided Search。**
   这是我认为整套方案里最可能真正超越 Contra 的部分。

   在一个真实 state：

   Contra 建议 `嗜血`；
   Cat2 建议 `旋风斩`；
   高手 BC 建议 `猛击`。

   不选择其中一个。

   全部放进 simulator：

   $$
   a^*
   =
   \arg\max_a
   E[
   Damage_{t:t+H}
   +V(s_{t+H})
   ]
   $$

   然后向后搜索未来 8～15 秒。

   我会首选 **beam search**，而不是 MCTS/PPO。

   比如：

   `beam width = 16`
   `horizon = 10 sec`
   `RNG seeds = 32`

   expert policy 负责 proposal，所以不是暴力枚举所有 action。

   Contra/Cat/Cat2 都没考虑过的 action 也允许少量 exploration。

   于是：

   **expert 提供搜索空间 → simulator 做反事实判断 → search 产生比 expert 更好的 teacher action。**

   这本质上很接近 AlphaZero 的 policy improvement，但特别适合 WoW 这种动作数量小、游戏规则大量已知的问题。

6. **RL 放在 Search 后面，而不是前面。**
   Offline logs 的问题是严重的 out-of-distribution action。

   所以如果加 RL，我会采用：

   **IQL / CQL + Behavior Cloning regularization**

   而不是 PPO。

   Offline critic 学：

   $$
   Q(s,a)
   $$

   然后同时让 search 使用它作为 terminal value。

   最终就是：

   **known mechanics simulator + learned Q + expert prior**

   三者互补。

   对于现在没有 simulator 的职业，可以先用 IQL/CQL；等对应职业 simulator 做出来，再换成 search teacher。

7. **最终不要部署 neural network，做 Policy Distillation。**
   Search 在 Python 里面跑十万、百万个 state。

   得到：

   `(s, a*)`

   再训练一个很小的：

   `LightGBM / XGBoost / shallow decision tree`

   然后自动编译：

   `Policy_Warrior_Fury_Ragnaros.lua`

   游戏里就是类似：

   ```lua
   if targetHP < 20 and rage >= 23 then
       return EXECUTE
   elseif BT_CD < 0.8 and rage < 52 then
       return WAIT
   elseif swingLeft < 0.31 and rage > 61 then
       queue = HEROIC_STRIKE
   ...
   end
   ```

   但这些 threshold **不是人手设计的，而是 search/RL 学出来的**。

   所以运行成本几乎跟 Contra 一样。

8. **实际插件就建立在 Cat2 上，但增加一个 PolicyBrain。**
   我会把 Cat2 Card API 稍微重构：

   `card.CanExecute(context)`
   `card.Execute(context)`

   现在很多 Card 是把 legality 和 decision 混在 `Execute()` 里面。

   Learned policy 需要先获取：

   $$
   ActionMask(s)
   $$

   然后只给合法 action 评分。

   整个一次按键流程变成：

   ```text
   Snapshot
      ↓
   ActionMask
      ↓
   BurstPlanner
      ↓
   QueuePolicy ─── Heroic / Cleave / none
      ↓
   OffGCDPolicy ── trinket / racial / Death Wish...
      ↓
   GCDPolicy ───── BT / WW / Slam / Execute...
      ↓
   Confidence Gate
      ↓
   Execute
   ```

   `Confidence Gate` 很重要。

   如果：

   `state OOD` 或 `Q gap 很小` 或 `sim uncertainty 高`

   就：

   **fallback → Contra/Cat2**

   所以新 policy 初期不会因为一个奇怪状态直接把整个 raid 搞崩。

9. **在线阶段不做“现场 PPO 探索”，而做 Safe Offline-to-Online。**
   真实 raid 样本极其昂贵。

   最适合 online learning 的其实是几个连续参数：

   `HS rage threshold`
   `Slam swing cutoff`
   `DoT refresh threshold`
   `CD hold time`
   `WW reserve`
   `Execute rage policy`

   对这些用：

   **Bayesian Optimization / Thompson Sampling**

   比在线 RL 高效很多。

   每个 Boss 一次 pull 相当于一个 experiment。

   例如系统发现：

   `HS threshold ∈ [47,63]`

   simulator 给 55，Contra 相当于 58。

   实战逐步测：

   `55 → 52 → 50 → 53`

   并控制 gear/buff/killtime 后观察 residual DPS。

   最后这些真实结果再反向校准 simulator。

   于是形成真正的：

   **Offline → Sim → Search → Online → Recalibrate → Search**

   闭环。

---

# 最终成品我会做成什么

不是“一个宏”。

而是一个 **Policy Card Engine**。

Cat2 UI 里出现一张特殊 Card：

**「O2O DPS Brain」**

下面显示：

> 当前策略：Fury Warrior / Ragnaros v17
> GCD：Bloodthirst
> Queue：Heroic Strike
> OffGCD：none
> Confidence：94%
> Baseline：Contra → Bloodthirst
> Policy advantage：+0.8% expected damage

用户仍然只按一个键。

但 Card 顺序不再决定输出逻辑。

**Policy 决定 Card。**

---

## 为什么我觉得这套真的有机会超过 Contra/Cat2

Contra/Cat 当前最大的上限不是“作者不会写优先级”。

实际上从你 Cat 的 Warrior 逻辑看，作者已经写得相当细。

它们真正的限制是：

**所有 threshold 与 conditional interaction 都是人脑手工搜索出来的。**

例如：

> Rage 53 时该不该 queue HS？
> 如果 BT 0.7 秒后好呢？
> 如果 swing 0.28 秒后落下呢？
> 如果 WW 2.1 秒后好呢？
> Boss 18% HP 呢？
> Flurry 还有两层呢？

人的 if-else 很快组合爆炸。

但 simulator + search 恰好特别擅长这种东西。

所以新系统最大的优势不是“AI”。

而是：

> **把原本几百个手工 threshold 的联合优化问题，变成机器可以自动做几百万次 counterfactual experiment 的问题。**

---

### 第一版我建议只做两个 spec

**Fury/邪修 Warrior + Balance Druid。**

Warrior 用 Contra/Cat/Cat2 + Chronicle logs 做 expert ensemble，再补一个 Warrior simulator；鸟德直接利用你现在 DPSSim，先把它标定。

Warrior 是验证：

**能不能超过强 expert。**

鸟德是验证：

**sim → search → distill → real calibration 这条闭环是否成立。**

这两个一旦跑通，再扩其他职业就主要是**Simulator Adapter + Action Space** 的工程问题，而不再是研究问题。

另外，Chronicle 当前代码仓库虽然可以公开查看，但它的 LICENSE 明确写的是 **source-available、仅允许个人非商业研究/运行，不允许把源码用于竞争产品或衍生部署**。所以个人研究可以参考；如果以后把这个东西商业化，Chronicle 数据抓取层最好完全自己实现，也不要直接复制其 backend/parser 代码。([GitHub][2]) Chronicle 本身的隐私说明则明确把 guild pages、raid history、character names 和 performance metrics 设计为公开内容。([capy.chronicleclassic.com][3])

还有一个说明：**Cat、Cat2、DPSSim 我已经实际解包看了代码；Contra 是 RAR5，我这里能看到文件目录但当前环境没有可用的 RAR5 解压器，因此上面没有假装分析 Contra 内部具体实现，而是把它作为你已经验证过表现很强的 black-box expert。**

**如果只让我选一个技术路线，我会选：`Expert ensemble → calibrated simulator → beam-search policy improvement → tree distillation → Cat2 PolicyBrain → shadow mode → Bayesian online tuning`。这比直接搞 PPO，我认为成功率高很多。**

[1]: https://capy.chronicleclassic.com/leaderboards?encounters=Baron+Geddon%2CBasalthar+%26+Smoldaris%2CGarr%2CGolemagg+the+Incinerator%2CIncindis%2CLucifron%2CMagmadar%2CMajordomo+Executus%2CRagnaros%2CShazzrah%2CSorcerer-Thane+Thaurissan%2CSulfuron+Harbinger&instance=Molten+Core&tab=leaderboard&utm_source=chatgpt.com "Capybara by Chronicle"
[2]: https://github.com/Emyrk/chronicle?utm_source=chatgpt.com "GitHub - Emyrk/chronicle · GitHub"
[3]: https://capy.chronicleclassic.com/privacy?utm_source=chatgpt.com "Capybara by Chronicle"

# 我：
这是contra全代码，以及确认下Chronicle 上能看到具体的每个人每个技能的顺序，以及buff/debuff与否

# GPT：
确认，而且这次信息比我上一轮假设的更好。

**第一，Contra 这次确实可以不再当 black-box。** 我已经能定位到它真正的战士输出决策。例如源码里直接存在这种状态条件：嗜血存在时，怒气 `>41`，或者嗜血 CD 与攻击窗口满足条件且怒气 `>29` 时 queue 英勇；旋风斩需要更高怒气阈值；猛击会看 `ST > 1.5`；进入 20% 后切斩杀逻辑。 

所以 Contra 可以直接拆成：

$$
\pi_{\text{Contra}}(s)\rightarrow a
$$

而且它的 `s` 已经包含不少我们需要的东西：怒气、目标 HP、主手攻击计时、技能 CD、Buff、近战距离、目标数量等。这非常适合做 **expert-policy extraction**，而不是简单把它拿来跑 DPS 比较。

---

**第二，Chronicle 的确可以恢复“具体某个人的技能施放顺序”。**

我进一步看了 Chronicle 自己的 parser。它明确解析这种带毫秒时间戳的记录：

`19:08:30.447 CAST: Doyd begins to cast Throw(...) on ...`

内部结构直接是：

`Caster + Action + Target + Spell`

而且区分 `casts / begins to cast / channels / fails casting`。所以给定某个玩家，按 timestamp 排序，就是：

$$
a_1,t_1;\ a_2,t_2;\ a_3,t_3;...
$$

不是只能看到“这个技能用了 17 次”。([GitHub][1])

Chronicle 官方自己也明确支持按 **ability、source、target** 过滤事件，以及按 timeline 时间范围筛选，并提供 Live Playback。([GitHub][2])

因此像：

> 0.000 死亡之愿
> 0.013 饰品
> 0.241 嗜血
> 1.782 英勇打击
> 3.314 旋风斩
> 4.866 嗜血……

这种**个人 action trajectory 是能够重建的**。

---

**第三，Buff/Debuff 也不仅仅是“这场战斗有没有”。**

Chronicle 官方 Companion 明确说会把玩家的 **buff information 写入 combat log**。([GitHub][3])

更重要的是它支持的 combat-event 模型里面明确包含：

`AURA_APPLIED`
`AURA_REMOVED`
`AURA_APPLIED_DOSE`
`AURA_REMOVED_DOSE`
`AURA_REFRESH`
`AURA_BROKEN`

并且 Aura Type 明确区分：

`BUFF / DEBUFF`。([GitHub][4])

所以理论上我们可以重建：

$$
BuffSet_t
$$

和

$$
DebuffSet_t
$$

即**在每次玩家按技能的那个时间点，当时身上/目标上到底有哪些 aura**。

例如：

```text
t=12.413

Player:
  Rage = ?
  Death Wish = ON
  Recklessness = ON
  Flurry = 2 stacks
  Crusader proc = ON

Target:
  Sunder = 5 stacks
  Faerie Fire = ON
  Curse of Recklessness = ON

Previous:
  Bloodthirst @ 10.91
  Heroic Strike @ 11.72

Action:
  Whirlwind
```

这种形式就是非常标准的 offline RL / imitation learning 样本。

---

不过有一个**重要区别**：

**“Chronicle 网页 UI 当前是不是有一个按钮能直接导出每个 timestamp 的完整 state snapshot”**，我现在不能说已经确认。

我确认的是更基础、也更重要的东西：

> **Chronicle 底层日志/解析体系具有足够的信息，可以自行重建 trajectory。**

所以即便网页目前只把它显示成 damage panel / buff uptime / debuff panel，我们也不需要被 UI 限制。

我们的 crawler/parser 最终要生成的不是：

```text
Player A
DPS 1734
BT 30%
WW 20%
HS 35%
```

而是：

$$
D=\{(s_t,a_t,s_{t+1},r_t)\}_{t=1}^{T}
$$

其中 `s_t` 应该尽可能包含：

```text
boss
fight_time
boss_hp
player_hp

rage/mana/energy

GCD
MH swing timer
OH swing timer

BT cooldown
WW cooldown
Slam...
Execute available

player buffs + stacks
target debuffs + stacks

previous action
previous 3~10 actions

target count

gear
talents
raid buffs
kill duration
```

然后：

```text
action = 本次真实施放技能
```

---

这使我对前一个方案有一个**重要升级**：

之前我说 Chronicle 是“辅助 expert”。

现在看下来，我会把 Chronicle 提升为：

> **最大的 Offline Demonstration Dataset。**

整个结构可以变成：

```text
                    Chronicle
               millions of states
                      │
                      ▼
              Top-player trajectories
                      │
       ┌──────────────┴──────────────┐
       ▼                             ▼
Contra/Cat/Cat2                Behavior Policy
hand-coded expert             π_topplayer(a|s)
       │                             │
       └──────────────┬──────────────┘
                      ▼
               Expert Ensemble
                      │
                      ▼
                 Simulator
                      │
                      ▼
           Search / Offline RL
                      │
                  improve
                      ▼
                  π*
                      │
                 Distillation
                      ▼
             Cat3 / O2O DPS
```

而且**不要只抓榜一**。我现在反而建议：

**每个 `Boss × Class × Spec` 抓 Top 50～200 个 kill 的完整 trajectory。**

然后对 gear、buff、kill time 等做 conditioning。

这样模型会自己发现：

> 为什么 Contra 在这个 state 用英勇，榜一玩家却没有用；

> 为什么某些榜一在 45 rage 就泄怒，Contra 要 41/64 这样的固定阈值；

> 哪些差异实际上来自装备/团队配置；

> 哪些是真正的 policy improvement。

这个数据条件已经足够把项目从“自动调优宏”升级成一个相当正规的 **offline-to-online sequential decision optimization problem**。

[1]: https://github.com/Emyrk/chronicle/blob/main/combatlog/parser/types/castv2/cast.go "chronicle/combatlog/parser/types/castv2/cast.go at main · Emyrk/chronicle · GitHub"
[2]: https://github.com/Emyrk/chronicle "GitHub - Emyrk/chronicle · GitHub"
[3]: https://github.com/Emyrk/ChronicleCompanion "GitHub - Emyrk/ChronicleCompanion: Offical addon for ChronicleClassic · GitHub"
[4]: https://github.com/Emyrk/ChronicleCompanion/blob/main/advancedlogging/reference.md "ChronicleCompanion/advancedlogging/reference.md at main · Emyrk/ChronicleCompanion · GitHub"

# 我：
所以这个计划，也包含了前期DPSSim标定对吧（毕竟在真实游戏里跑数据太慢了），但是wow的伤害/能量等数值消耗，除了伤害与特殊效果是固定概率的随机性，其他都是确定性的，所以需要一个标定过程
# GPT：
对，而且我会把 **DPSSim 标定放在整个项目的 Phase 0/Phase 1，甚至早于 offline RL / search**。你的判断基本正确：WoW 这类战斗系统很适合 simulation-based optimization，恰恰因为它不是复杂连续物理世界，而更接近一个**已知规则 + 少量随机变量的离散事件系统**。

更准确地说：

$$
s_{t+1}=F(s_t,a_t,\xi_t;\theta)
$$

其中绝大多数 `F` 是确定性的；真正随机的是 \(\xi_t\)，例如暴击、命中/未命中、特殊 proc、伤害 roll 等。我们真正要做的不是“用 AI 猜 WoW 规则”，而是把参数 \(\theta\) 和 Turtle WoW 的实际实现标定准确。

### 我会把标定分成三层

**第一层：确定性机制标定，要求接近 100% 一致。**

比如：

* 技能消耗多少怒气/蓝/能量
* CD
* GCD
* cast time
* 武器 swing timer
* haste 后 swing timer 怎样变化
* 姿态切换
* rage cap
* energy tick
* DoT tick interval
* buff/debuff duration
* stack
* 技能能否同时 queue
* Heroic Strike/Cleave 如何替换 next swing
* Slam 是否影响 swing
* 某个技能用了以后哪些 timer 重置
* talent 对这些数字如何修改

这些东西**不应该通过统计拟合**。

直接做：

> 游戏实测 → 写 unit test → DPSSim 必须逐状态完全复现。

例如：

```text
真实：
t=10.000 rage=63
Cast Bloodthirst
t=10.001 rage=33
GCD ends=11.500

Sim：
t=10.000 rage=63
Cast Bloodthirst
t=10.001 rage=33
GCD ends=11.500
```

不一致就说明 simulator 有 bug。

---

**第二层：随机机制标定。**

这才需要统计。

例如某攻击：

$$
Damage
=
f(AP,weapon,armor,\ldots)
\times X
$$

其中：

$$
X\sim P_\theta
$$

需要标：

* base damage range
* weapon damage roll
* crit multiplier
* hit
* miss
* dodge
* glancing
* resistance
* proc probability
* PPM
* ICD
* proc 是否依赖 main hand/offhand
* proc 是否能 proc 另一个 proc
* 特殊 Turtle WoW 天赋/装备效果

这里 Chronicle 非常有价值。

因为可能一次战斗不够，但我们可以抓：

> 同职业 + 同技能 + 数万次事件

然后估：

$$
P(\text{crit}),P(\text{proc}),P(Damage|state)
$$

很多概率甚至不用拟合模型，只需要反推出游戏公式。

---

**第三层其实最重要：服务器/玩家交互时序标定。**

这个最容易被传统 DPS simulator 忽略。

例如：

```text
按键时间
↓
客户端发出
↓
server receive
↓
spell queue
↓
GCD结束
↓
CAST event
↓
伤害发生
```

这里会出现：

* latency
* spell queue window
* client/server tick
* 按键 spam frequency
* combat log timestamp granularity
* melee swing 和技能同时发生的先后顺序

所以即使：

```text
Bloodthirst = 30 rage
CD = 6 sec
```

完全写对，

simulator 仍可能比真实玩家高 3～5% DPS，因为它：

> **每一个 GCD 都在数学上的 0 ms 精确释放。**

因此应该专门有：

$$
ExecutionModel
$$

例如：

$$
delay_t
\sim
D(\text{latency, queue, spam})
$$

而你自己的实战插件正好可以记录这个。

---

# 所以整个研究路线应该改成这样

```text
              Turtle WoW真实机制
                      │
          ┌───────────┴───────────┐
          │                       │
       Chronicle             自己游戏采样
   大量历史combat log       高精度state logger
          │                       │
          └───────────┬───────────┘
                      ▼
                DPSSim Calibration
                      │
          deterministic mechanics
          stochastic mechanics
          execution/timing model
                      │
                      ▼
             Calibrated Simulator
                      │
       ┌──────────────┼──────────────┐
       ▼              ▼              ▼
    Contra           Cat2        Top players
    expert           expert        offline data
       └──────────────┼──────────────┘
                      ▼
              Expert-guided Search
               / Offline RL / BO
                      │
                      ▼
                     π*
                      │
               游戏 shadow test
                      │
              sim ↔ real discrepancy
                      │
                      ▼
              再标定 simulator
```

所以**不是先训 policy，然后拿真实游戏看看行不行**。

应该是：

> **先把 simulator 做成数字孪生，再让机器在里面疯狂试错。**

因为真实游戏一晚上可能只有几十次 Boss encounter，而 simulator 一晚上可以跑：

$$
10^6\sim10^8
$$

条 trajectory。

---

## 而且我认为你这个项目有一个特别好的性质

很多 offline-to-online RL 问题最难的是：

> simulator dynamics 根本不知道。

机器人、自动驾驶之类都面对这个问题。

但 WoW 这里实际上：

$$
95\%+\text{ dynamics}
$$

都是**游戏设计规则**。

因此这不是传统意义上“学习 world model”。

而更像：

> **reverse-engineer 一个 deterministic event simulator，再给少数随机过程做 distribution fitting。**

这比纯 model-based RL 简单很多。

---

### 标定时也不要拿“最终 DPS”做唯一指标

这是非常重要的一点。

假设：

```text
真实 DPS = 1637
Sim DPS = 1639
```

不代表 simulator 正确。

完全可能：

```text
BT 高估 +5%
WW 低估 -5%
```

最后恰好抵消。

正确的 validation 是三层。

**Transition-level：**

$$
\hat s_{t+1}\stackrel{?}{=}s_{t+1}
$$

怒气/CD/swing/buff 等确定性状态要求逐事件正确。

**Event-level distribution：**

$$
P_{sim}(damage|s,a)
\approx
P_{real}(damage|s,a)
$$

以及 crit/proc/miss 等。

**Trajectory-level：**

相同：

```text
gear
talent
buff
boss
action sequence
```

喂进 simulator，看：

```text
damage timeline
rage timeline
proc timeline distribution
DPS distribution
```

是否跟 Chronicle 相符。

---

甚至我认为还能做一个更强的最终指标：

### Counterfactual calibration

我们真正关心的不是：

$$
DPS_{sim}\approx DPS_{real}
$$

而是：

$$
Q_{sim}(s,a_1)>Q_{sim}(s,a_2)
$$

的时候，真实游戏最好也满足：

$$
Q_{real}(s,a_1)>Q_{real}(s,a_2)
$$

因为我们的目标最终是**选动作**，而不是做一个漂亮的 DPS calculator。

例如：

> 52 rage、BT 还有 0.8 秒、主手 0.25 秒后 swing，这次究竟 queue HS 还是保怒？

只要 simulator 对这种 action ranking 非常准，哪怕最终整场 DPS 有 1% systematic bias，**policy optimization 依然可能非常好用。**

---

所以我现在甚至会把整个项目定义得更明确：

> **Contra/Cat2/Chronicle 解决“哪里值得搜索”；DPSSim 解决“如果换一个动作会发生什么”；真实游戏负责纠正 Sim-to-Real gap。**

而第一阶段投入最大的地方，确实应该是你说的 **DPSSim 标定**。在这个项目里，**simulator 的价值甚至高于 RL 算法本身**：只要 simulator 足够准，最后很可能 Beam Search / Dynamic Programming / Bayesian Optimization 就已经能把 Contra 的手工阈值打掉，未必需要 PPO。

# 我：
所以把前面所说的这些整合一下，给我一个完整的方案，包括游戏里打木桩进行一些确定的turtle wow 1.18.1（实际用的classic wow 1.12的客户端）的天赋效果/物品效果/等等公式待确定参数的标定，再到完整离线数据抓取（不漏掉每个数据，包括每个boss/小怪 开战开始的带时间的技能顺序，消费能量，buff/debuff，使用物品，等等），然后是关于cat/cat2/contra这3个expert policy如何利用/蒸馏的，最后就是如何利用cat2的卡片作为决策顺序输出，来个完美的方案总结

# GPT：
对。把前面所有讨论合起来后，我认为最合理的最终形态不是“训练一个 RL 模型替代 Cat”，而是做一套完整的 **Turtle WoW DPS Policy Optimization Stack**。

我暂时把它叫做 **O2O-DPS / Cat3**。

它的核心目标只有一个：

> **利用 Turtle 1.18.1 的可标定战斗机制 + Chronicle 全量历史轨迹 + Cat/Cat2/Contra 三套 expert policy + 大规模仿真搜索，产生一个在相同装备、Buff、Boss 条件下，期望 DPS 高于现有三套 expert 的新策略；最后重新编译成 Cat2 Card 可以执行的 Lua policy。**

不是让游戏里跑神经网络，也不是现场 PPO。

---

# 一、整个系统最终长这样

```text
                 ┌─────────────────────────┐
                 │ Turtle WoW 1.18.1       │
                 │ WoW 1.12 Client         │
                 └────────────┬────────────┘
                              │
                    木桩/实战精确采样
                              │
                              ▼
                 ┌─────────────────────────┐
                 │ O2O Calibration Logger  │
                 │ 状态 + cast + queue     │
                 │ aura + item + damage    │
                 │ resource + swing        │
                 └────────────┬────────────┘
                              │
                              ▼
┌───────────────┐      ┌─────────────────────────┐
│ Turtle资料/DBC│ ───→ │ Mechanics Registry      │
│ tooltip/源码  │      │ 每个公式/参数+置信度     │
└───────────────┘      └────────────┬────────────┘
                                   │
                                   ▼
                        ┌──────────────────────┐
                        │ Calibrated DPSSim    │
                        │ Digital Twin         │
                        │ 离散事件模拟器       │
                        └──────────┬───────────┘
                                   │
              ┌────────────────────┼─────────────────────┐
              │                    │                     │
              ▼                    ▼                     ▼
       Chronicle Dataset          Cat                  Cat2
       玩家真实轨迹               Expert               Expert
              │                    │                     │
              │                    └──────────┬──────────┘
              │                               │
              │                             Contra
              │                             Expert
              │                               │
              └──────────────────┬────────────┘
                                 ▼
                         Expert Candidate Policy
                                 │
                                 ▼
                     Beam Search / Offline RL
                                 │
                        Simulator反事实优化
                                 ▼
                          Improved Teacher π*
                                 │
                       DAgger / Distillation
                                 ▼
                       Compact Learned Policy
                                 │
                       compile → Lua/tree
                                 ▼
                        Cat2 PolicyBrain
                                 │
                  动态决定每类 Card 的顺序
                                 │
                     Shadow → 实战 A/B Test
                                 │
                                 ▼
                    新数据 → 再标定 → 再训练
```

这个结构里：

**DPSSim 是世界模型。**

**Chronicle 是 offline experience。**

**Contra/Cat/Cat2 是 expert priors。**

**Search/Offline-RL 是 policy improvement。**

**Cat2 是最终 runtime。**

这是我认为最关键的分工。

---

# 二、Phase 0：先建立“机制真值库”，不要直接训练

最大的问题不是 RL，而是：

> **Turtle WoW 1.18.1 到底是怎样算的？**

虽然客户端是 1.12，但不能因此假设 Vanilla 1.12 的所有服务器公式仍然成立。

Turtle 改过大量天赋、技能、装备、武器技能、职业机制。因此 Vanilla 公式最多是 **prior**，不能是 ground truth。

甚至 Turtle 自己过去的改动就涉及武器技能公式等底层机制，所以 version pin 很重要。([Turtle WoW Forum][1])

建立一个：

```text
MechanicsRegistry
```

每一个参数不是简单写：

```text
Bloodthirst.cost = 30
```

而是：

```text
parameter:
    id: warrior.bloodthirst.rage_cost
    patch: turtle_1.18.1
    client: wow_1.12
    value: 30

    source:
        tooltip
        dbc
        dummy_test
        raid_log

    status:
        DECLARED
        VERIFIED_DETERMINISTIC
        FIT_STOCHASTIC
        INFERRED
        UNKNOWN

    n_samples:
    confidence_interval:
    last_verified:
```

这样以后 1.18.2 改一个技能，只重标这部分。

---

# 三、Phase 1：写一个专门的 O2O Calibration Logger

这不是最终 DPS 插件。

而是一个**实验仪器插件**。

你的 1.12 客户端环境反而很适合这么做，因为目前 Nampower 已经提供大量非常低层的事件：

* `SPELL_QUEUE_EVENT`
* `SPELL_CAST_EVENT`
* server-side `SPELL_START_*`
* `SPELL_GO_*`
* `SPELL_DAMAGE_EVENT_*`
* Buff/Debuff add/remove/update
* `AURA_CAST_*`
* `AUTO_ATTACK_*`
* `SPELL_ENERGIZE_*`
* `UNIT_DIED`
* 甚至 `KEY_DOWN / KEY_UP`

同时提供技能/CD、Aura duration、文件读写等 Lua helper。([GitHub][2])

这意味着我们能记录一条非常接近：

```text
玩家按键
→ client决定cast
→ 进入queue
→ server接受
→ spell go
→ damage
→ resource变化
```

的完整时间链。

这对于 DPS simulator 的 timing calibration 极其珍贵。

---

# 四、木桩标定到底测什么

我会分成四级。

## A. 确定性状态转移

这些必须做到接近 **exact reproduction**。

例如：

| 类型          | 要标定                                  |
| ----------- | ------------------------------------ |
| 技能          | resource cost、CD、GCD、cast time       |
| Resource    | rage/mana/energy cap、消耗、返还           |
| Swing       | MH/OH attack speed、重置、延后             |
| Queue       | Heroic Strike/Cleave 等 next-swing 行为 |
| Aura        | duration、stack、refresh               |
| Talent      | cost/CD/cast/damage modifier         |
| Item        | use CD/shared CD/duration            |
| Form/Stance | resource 保留、技能 legality              |
| DoT         | tick interval、snapshot/dynamic       |
| AoE         | target cap、距离、目标筛选                   |

例如战士测试：

```text
initial:
rage = 75
MH remaining = 1.783

action:
Bloodthirst

real:
rage -> 45
GCD -> 1.5
BT CD -> 6.0
MH remaining unchanged
```

DPSSim 必须逐字段一致。

不是：

> “最终 DPS 差不多。”

而是：

$$
\hat{s}_{t+1}=s_{t+1}
$$

---

# 五、战士尤其需要标的机制

因为第一批我最建议用战士突破 Contra。

至少完整测：

### Rage

* MH normal hit rage
* OH rage
* crit rage
* glancing rage
* damage taken rage
* miss/dodge/parry 是否产生
* HS/Cleave replacement 后 rage
* stance switching retention
* Bloodrage
* potion
* talent modifiers

也就是说重建：

$$
\Delta Rage =
f(
damage,
weaponSpeed,
hand,
attackType,
talents,
result
)
$$

而不是假设 Vanilla 公式。

---

### Swing

重点：

```text
MH/OH independent timer

haste proc时：
剩余 swing 是比例缩放？
还是重新计算？

Slam：
是否 reset？
何时 reset？
cast start 还是 cast success？

Heroic Strike:
何时 queue？
何时 dequeue？
miss 时如何？
是否影响 OH？
```

Contra 本身已经非常依赖 swing timing。

比如其狂暴战逻辑会同时看 `mp`、嗜血 CD、`ST/SS/SD`、Range、Boss、HP，再决定英勇、嗜血、旋风斩和猛击；不同方案甚至使用不同怒气阈值。 

所以这不是 simulator 可以粗略处理的细节。

---

# 六、天赋怎么标

采用**单变量 A/B 实验**。

比如某天赋声称：

> 猛击施法时间减少 X。

那么：

```text
Build A:
0/5

Build B:
1/5
```

装备、Buff、目标完全相同。

测：

```text
cast_start
server_start
server_go
MH timer
damage
rage
GCD
```

然后：

```text
1/5 → 2/5
2/5 → 3/5
...
```

不要：

> 一套完整 31 点天赋打一遍，然后拟合所有参数。

那不可辨识。

---

# 七、装备/饰品/套装效果怎么标

同理拆成：

### Static

```text
STR
AGI
AP
SP
hit
crit
haste
weapon skill
armor penetration
```

### On-use

```text
activation
duration
CD
shared CD
GCD?
non-GCD?
stack?
refresh?
```

### Proc

例如：

```text
trigger:
    MH hit?
    OH hit?
    crit?
    spell hit?
    periodic?

probability:
    fixed %
    PPM
    RPPM-like?
    
ICD:
    yes/no

proc-chain:
    can proc from proc?
```

然后大量自动木桩。

确定性参数可能几十次实验就够了。

随机 proc 则可以：

$$
N=2,000\sim20,000
$$

次 attack，根据置信区间自动停止。

---

# 八、伤害公式不是逐件装备暴力测，而是做实验设计

比如假设技能：

$$
D=B+c_{AP} AP+c_W W
$$

设计几个装备组合：

```text
AP = 700
AP = 900
AP = 1100
AP = 1300
```

控制 weapon 不变。

然后回归出：

$$
c_{AP}
$$

再换武器攻击力/速度确定：

$$
c_W
$$

然后分别加：

```text
talent
buff
debuff
armor
```

检查 modifier 是 additive 还是 multiplicative。

最后得：

```text
damage_formula.py
```

不是经验拟合黑箱网络。

---

# 九、随机部分单独建模

真正随机的主要是：

```text
damage roll
hit
miss
crit
dodge
parry
block
glancing
resistance
proc
```

因此 simulator 可以写成：

$$
s_{t+1}=F(s_t,a_t,\xi_t;\theta)
$$

其中：

**F 基本确定。**

\(\xi_t\) 才是随机变量。

这正是为什么这个问题非常适合 simulation optimization。

---

# 十、ExecutionModel 也必须标

这是很多 DPS sim 最大的误差来源。

Nampower 自身甚至明确有 spell queue window、normal/non-GCD/on-hit 三条 queue，并讨论 server processing/buffer 对施法的影响。([GitHub][3])

所以另建：

```text
ExecutionModel
```

记录：

```text
KEY_DOWN
    ↓
policy invoke
    ↓
SPELL_CAST_EVENT
    ↓
SPELL_QUEUE_EVENT
    ↓
server START
    ↓
server GO
```

从真实数据拟合：

```text
player reaction/spam interval
client processing
latency
queue window
server processing jitter
non-GCD spacing
```

Simulator 以后既可以运行：

### Oracle mode

```text
0 ms execution error
```

测理论极限。

也可以：

### Realistic mode

```text
my actual execution distribution
```

预测真实 DPS。

---

# 十一、当前 DPSSim 要做一次结构性改造

你现在给我的 DPSSim **不能直接作为 ground truth**。

我检查到目前核心 engine 是：

```python
tick_rate = 0.01
while simulation_time ...
    player.update()
    target.update()
    skills.update()
    strategy.execute()
```

而且基础 Player 里目前还有明显的泛化/占位机制，例如战斗中 mana regen `×0.3`，甚至 general rage regen 有 `2 rage/s` 这种假设。

所以第一件事不是调这些数字。

而是把 DPSSim 重构成：

# Discrete Event Simulator

时间直接跳：

```text
next MH swing
next OH swing
GCD ready
cast complete
DoT tick
buff expire
cooldown ready
proc event
boss event
```

例如：

```text
t=14.321 MH_SWING
↓
t=14.553 GCD_READY
↓
t=14.553 BLOODTHIRST_CAST
↓
t=16.821 OH_SWING
```

而不是：

```text
14.32
14.33
14.34
14.35
...
```

这样一晚上跑百万条 trajectory 才现实。

---

# 十二、DPSSim 最终必须具备四个关键能力

### 1. State clone

```python
s2 = sim.clone()
```

才能从同一个状态尝试不同技能。

### 2. Exact action injection

```python
sim.step(action)
```

policy 和 simulator 完全分离。

### 3. RNG seed

```python
sim(seed=123)
```

候选动作使用相同随机数。

这叫 **Common Random Numbers**。

比如：

```text
State S

HS:
seed 1..32

wait:
同样 seed 1..32
```

能大幅降低随机噪声。

### 4. Replay

给一条 Chronicle trajectory：

```text
BT
HS
WW
HS
Slam
...
```

DPSSim 原样 replay。

然后逐事件比较。

---

# 十三、什么时候算“标定完成”

不能看：

```text
Real DPS = 1800
Sim DPS = 1795
```

然后宣布成功。

必须过四关：

### Level 1 — deterministic transition

明确建模的确定性状态变化必须一致。

### Level 2 — event distribution

例如：

$$
P_{sim}(crit|s,a)\approx P_{real}(crit|s,a)
$$

以及 damage distribution。

### Level 3 — trajectory replay

相同：

```text
gear
talent
buff
boss
action sequence
```

比较：

```text
rage timeline
damage timeline
buff timeline
swing timeline
DPS distribution
```

### Level 4 — action ranking

真正最重要：

$$
Q_{sim}(s,HS)>Q_{sim}(s,wait)
$$

那么现实 A/B 最好也表现出同方向。

因为我们的最终任务是**选动作**，不是做 DPS meter。

---

# 十四、Phase 2：Chronicle 做全量 Offline Dataset

这里我的建议和之前有一点升级：

> **不要只爬 Top 1，也不要只爬 Boss。把可访问的 public raid event data 全抓下来。**

Chronicle 本身定位就是把 raid logs 转成“发生了什么”的互动回放；支持 Live Playback、source/target/ability/hit type filter、任意时间范围、装备和 debuff tracking。([GitHub][4])

ChronicleCompanion 又明确为 WoW 1.12 client 编写，并把 GUID、unit metadata 和 buff information 写进日志。([GitHub][5])

所以我们不要爬网页上的 DPS 数字。

我们要建一个 **Chronicle ETL**。

---

# 十五、Chronicle 数据库分 5 层

## L0 — Raw Immutable

任何抓到的数据原样存。

绝对不修改。

```text
raw/
  raid_id/
    metadata.json
    raw_events.jsonl
```

以后 parser 写错了可以重跑。

---

## L1 — Normalized Events

统一成：

```text
timestamp
raid_id
instance
encounter_id

source_guid
source_name
source_class

target_guid
target_name

event_type

spell_id
spell_name
spell_rank

item_id

amount

crit
miss
dodge
parry
block
glancing
resist

aura_id
aura_stack

...
```

---

# 十六、Boss 与小怪全部保留

Boss 很简单，使用 encounter 边界。

Trash 不要丢。

自己做：

```text
TrashCombatSegmenter
```

例如：

```text
first hostile event
       ↓
建立参与敌人 GUID graph
       ↓
时间有 overlap 的敌人归同一 pack
       ↓
全部死亡 / 脱战 + gap
       ↓
pack end
```

形成：

```text
MC/
  TrashPack_001
  TrashPack_002
  Lucifron
  TrashPack_003
  ...
```

每个都从：

$$
t=0
$$

重新对齐。

---

# 十七、每场战斗绝不能只保存技能顺序

例如真正的一条事件流：

```text
00.000 COMBAT_START

00.000 STATE
rage=0
buff=[...]
target_debuff=[...]
gear=...
talent=...

00.143 ITEM_USE
Mighty Rage Potion

00.151 RESOURCE
rage 0 -> 45

00.203 CAST
Death Wish

00.272 AURA_APPLIED
Death Wish

00.393 CAST
Bloodthirst

00.394 RESOURCE
rage 45 -> 15

00.413 DAMAGE
Bloodthirst 1234 crit

01.873 QUEUE
Heroic Strike

02.118 MH_SWING
Heroic Strike
damage=1430

...
```

一直到：

```text
BOSS_DEATH
COMBAT_END
```

---

# 十八、但是历史 Chronicle 数据一定要分“观测”和“重建”

这是非常重要的科学问题。

Chronicle 能看到技能、伤害、Aura、gear、source/target 和时间线，并不意味着：

> 每个历史玩家在每个 10 ms 时刻的真实 rage 都直接存在日志里。

所以每个字段额外保存：

```text
provenance
```

四种：

```text
OBSERVED
RECONSTRUCTED
INFERRED
MISSING
```

例如：

```text
Bloodthirst cast:
OBSERVED

Damage:
OBSERVED

Death Wish aura:
OBSERVED

rage_before:
RECONSTRUCTED

target distance:
MISSING

talent:
INFERRED / OBSERVED
```

绝不把推测值冒充 observation。

---

# 十九、资源怎么补出来

这就是为什么前面的 simulator calibration 必须先做。

假设：

```text
rage@t0 = 0
```

之后观察到：

```text
MH 840
OH 320
BT
HS
crit
```

根据已经标定好的 deterministic mechanics：

$$
R_{t+1}=F_R(R_t,event_t)
$$

就能把 rage timeline reconstruct 出来。

而你自己的 Logger 数据则直接记录：

```lua
UnitMana("player")
```

作为 ground truth，用来检验 reconstruction。

---

# 二十、L2：重建 State Timeline

最后对每一个动作产生：

$$
s_t
$$

统一 State Schema：

```text
combat
----------------
fight_time
boss/mob
phase
target_count

player
----------------
HP
resource
resource_max
stance/form
moving

timing
----------------
GCD remaining
cast remaining
MH swing remaining
OH swing remaining

skills
----------------
CD1
CD2
...
availability mask

auras
----------------
player buffs
player debuffs
target buffs
target debuffs
stacks
remaining duration

target
----------------
HP
HP%
level
armor if known
range
boss
classification

history
----------------
previous action
last 4/8/16 actions

context
----------------
gear
talents
stats
consumables
raid composition
raid buffs
```

---

# 二十一、严禁未来信息泄露

比如真实日志告诉我们：

```text
Boss最终 37.2 秒死亡
```

绝不能把：

```text
remaining_time = 12.5s
```

直接作为历史 state。

真实玩家当时不知道。

应该训练：

```text
RemainingFightEstimator
```

输入只能是：

```text
target HP
recent raid DPS
boss phase
adds
historical boss model
```

得到：

$$
\hat T_{remaining}
$$

Policy 只能看到这个预测。

---

# 二十二、L3：真正 Offline RL 数据

转换成：

$$
(s_t,a_t,r_t,s_{t+1})
$$

其中 reward 不建议只：

```text
damage_this_cast
```

应该是：

```text
boss effective damage
+ important add damage
- wasted resource
- downtime
- death/encounter failure penalty
```

具体还可以有：

```text
parse-DPS objective
speedrun objective
boss-only objective
```

供不同 policy 优化。

---

# 二十三、L4：高手 Expert Dataset

这里才选 Top player。

但：

**不是 Top DPS = 最优 policy。**

因为：

```text
gear
world buffs
raid debuffs
kill time
RNG
raid composition
```

都严重影响 parse。

所以先拟合：

$$
E[DPS|gear,buffs,boss,killtime,raid,\ldots]
$$

然后：

$$
ExecutionScore =
DPS_{actual}
-
E[DPS|context]
$$

真正值得 imitation 的，是：

> **在相同条件下明显 outperform expectation 的 trajectory。**

每个：

```text
Boss × Class × Spec
```

取：

```text
Top residual 50~200
```

作为 high-quality demonstration。

但原始全量数据全部保留。

---

# 二十四、Phase 3：Contra / Cat / Cat2 怎么成为 Expert Policy

不做：

> 跑三套 addon，各打一遍木桩，谁 DPS 高谁就是 expert。

而是把它们全部变成函数：

$$
\pi_e(s)\rightarrow a
$$

---

# 二十五、统一 ExpertAdapter

接口：

```python
decision = expert.evaluate(state)
```

返回：

```text
action
target
queue_action
off_gcd_action

reason
internal thresholds

valid
```

三套 expert 都接受**同一 State**。

---

# 二十六、Contra 怎么做

现在已经有完整代码，所以非常适合。

把 WoW API shim 掉：

```lua
UnitMana()
UnitHealth()
UnitBuff()
GetSpellCooldown()
UnitAttackSpeed()
...
```

全部从 simulator state 返回。

然后：

```lua
CastSpellByName()
ContraZSCast()
Use()
```

不真的 cast。

改成：

```text
EmitAction()
```

这样 Contra 就成为：

```text
state → exact Contra decision
```

而不是需要 WoW 才能跑。

Contra 当前自身已经把 HP、怒气、swing timing、Boss、range、技能 CD 等组合起来，并存在不同方案的复杂怒气阈值；还包含死亡之愿、鲁莽、怒气药水、种族技能、13/14 饰品等爆发配置。 

所以它是一个相当强的 teacher。

---

# 二十七、Cat 怎么做

同样：

```text
MPGetMainHandLeft()
NQ
CD
Buff
...
```

映射到统一 state。

Cat 尤其有价值的是：

它很多 threshold 不是固定的。

例如 Warrior Fury 会根据：

```text
Bloodthirst soon ready
Whirlwind soon ready
Heroic Strike cost
```

动态改变：

```text
YYNQ
```

也就是 rage reserve。

所以 Cat 是另一个“手工 value approximation”。

---

# 二十八、Cat2 怎么做

Cat2 最容易。

因为它实际上已经把动作空间原子化成 Card 了。

当前 Runner 明确是：

```text
refresh PlayerInformation
↓
passive Apply
↓
passive Validate
↓
profile.steps
    Card.Execute()
    Card.Execute()
    ...
↓
第一个 true 停止
```

而且你的当前 Heroic Strike Card 很有意思：

它 cast Heroic 后**没有 `return true`**。

Bloodthirst 成功后则 `return true`。

也就是说现有 Cat2 已经隐式表达了：

```text
On-swing queue
+
GCD action
```

可以同一轮处理。

这个结构非常适合升级。

---

# 二十九、三个 expert 不做简单投票

不要：

```text
Contra = BT
Cat = BT
Cat2 = WW

→ BT 2票
```

这太弱。

应该：

$$
A_{candidate}(s)
=
A_{Contra}
\cup
A_{Cat}
\cup
A_{Cat2}
\cup
A_{TopPlayers}
\cup
A_{explore}
$$

expert 的意义是：

> **告诉搜索器哪里值得看。**

不是告诉它最终答案。

---

# 三十、先蒸馏三个 expert，作为 Policy Prior

分别训练：

$$
\hat{\pi}_{Contra}
$$

$$
\hat{\pi}_{Cat}
$$

$$
\hat{\pi}_{Cat2}
$$

作用不是最终部署。

而是得到：

```text
P(action | state, expert)
```

然后再训练 expert reliability：

$$
w_e(s)
$$

例如模型可能发现：

```text
execute phase → Contra更强

Slam window → Cat更强

AOE → Cat2某配置更稳

Boss X burst → Top player更强
```

---

# 三十一、Phase 4：真正超越 Expert 的地方——Search

这里我仍然认为：

> **Beam Search > PPO 作为第一方案。**

因为 WoW dynamics 大部分已知。

---

# 三十二、决策分三个 horizon

## ① BurstPlanner

长时间：

```text
30~120 sec
```

管：

```text
Death Wish
Recklessness
racial
trinket
potion
long cooldown
```

考虑：

$$
\hat T_{remaining}
$$

比如：

> Trinket 等 45 秒能再开一次，但 Boss 预计 32 秒死。

机器应该自己决定现在开。

---

## ② RotationPlanner

短 horizon：

```text
8~15 sec
```

搜索：

```text
Bloodthirst
Whirlwind
Slam
Execute
wait
...
```

例如：

```text
beam_width = 32
horizon = 12 sec
rng_seeds = 32
```

---

## ③ QueuePlanner

专管：

```text
Heroic Strike
Cleave
none
```

因为它和 GCD 是不同控制通道。

最终一个 action 应该是：

$$
a_t=
(a_{GCD},
a_{queue},
a_{offGCD},
a_{target})
$$

而不是：

$$
a_t=\text{某一个spell}
$$

---

# 三十三、为什么能超过 Contra

例如状态：

```text
rage = 53

BT CD = 0.82
WW CD = 2.11

MH = 0.27
OH = 1.36

Flurry = 2 stack

Boss HP = 37%
estimated remaining = 42 sec
```

Contra：

```text
Heroic Strike
```

Cat：

```text
wait
```

Cat2：

```text
HS threshold not reached
```

Top-player BC：

```text
Heroic Strike 61%
wait 31%
```

我们的 Search：

```text
state clone × candidates × 32 RNG seeds
```

分别向后滚 12 秒。

得到：

```text
wait       +13,492 dmg
HS         +13,801
Cleave     invalid
```

于是：

```text
teacher action = HS
```

如果 Contra 本来就对：

我们继承 Contra。

如果 Contra 错：

我们可以超过 Contra。

这就是核心。

---

# 三十四、再加 Offline RL，但作为辅助

Chronicle 数据非常适合：

```text
IQL
CQL
AWBC
```

不推荐一开始 PPO。

Offline RL 主要负责学：

$$
Q(s,a)
$$

然后 Search 可以：

```text
短 horizon simulation
+
Q terminal value
```

不用每次模拟几十秒。

对于暂时没有精确 simulator 的职业：

> Offline RL 可以先产生 v0。

有精确 simulator 后：

> Search 再进行 policy improvement。

---

# 三十五、使用 DAgger 防止只学 expert 数据

第一次搜索产生：

```text
π1
```

然后让 π1 在 simulator 自己运行。

它会进入 Contra/Cat 从没去过的新 state。

这些状态再次 Search：

```text
π1 state
→ full search
→ corrected action
```

加入 dataset。

反复：

```text
expert states
↓
search
↓
π1
↓
π1 states
↓
search
↓
π2
...
```

这就是 simulation DAgger。

最终才能真正离开 expert distribution。

---

# 三十六、Phase 5：不要把 Search 部署进游戏

Search 太重。

把：

```text
(state → optimal action)
```

产生几百万样本。

然后 Distill。

我更建议：

```text
LightGBM / XGBoost
↓
small decision trees
↓
compile to Lua
```

而不是 neural network。

例如机器最终可能学出：

```text
if rage > 57
and mh_remaining < 0.31
and bt_cd > 0.64
then
    queue_hs
end
```

这些 57 / 0.31 / 0.64：

**不是作者拍脑袋。**

而是几十万次 simulation + historical data 后得到。

---

# 三十七、最终 Cat2 不再是“静态卡片顺序”

这是整个项目 UI/运行层最漂亮的地方。

把 Card API 改成：

```lua
Card.CanExecute(context)
Card.Execute(context)

Card.lane =
    "gcd"
    "queue"
    "offgcd"
    "target"
    "utility"
```

再定义：

```lua
Card.blocksLane = true / false
```

---

# 三十八、Cat2 一次按键变成这样

```text
PlayerInformation Snapshot
            ↓
Passive Cards
            ↓
Action Mask
            ↓
PolicyBrain
            ↓
┌───────────────────────────────┐
│ Queue lane                    │
│ HS      score +0.72           │
│ Cleave  score -0.13           │
│ none                          │
├───────────────────────────────┤
│ OffGCD lane                   │
│ Death Wish +1.42              │
│ Trinket13  +1.18              │
├───────────────────────────────┤
│ GCD lane                      │
│ Bloodthirst +2.31             │
│ Whirlwind   +1.87             │
│ Slam        +0.31             │
│ Execute     invalid           │
└───────────────────────────────┘
```

最终执行：

```text
queue Heroic Strike

queue Death Wish / trinket if allowed

cast Bloodthirst
```

这比：

```text
Card1
Card2
Card3
Card4
```

强很多。

---

# 三十九、但是 UI 仍然可以表现成“Cat2 Card”

用户完全不用看到模型。

比如画面：

```text
O2O Brain — Fury Warrior

① Heroic Strike       [Queue]
   advantage +0.72

② Death Wish          [OffGCD]
   advantage +1.42

③ Bloodthirst         [GCD]
   advantage +2.31

④ Whirlwind
⑤ Slam
```

下一次按键可能变成：

```text
① No HS
② Bloodthirst
③ Whirlwind
④ Slam
```

所以实际上：

> **Card UI 不变，Card ordering 从静态配置升级为 Learned Dynamic Ordering。**

---

# 四十、PolicyBrain 的实际运行结构

最终插件我会做：

```text
Cat2
│
├── SnapshotBuilder
│
├── Cards
│
├── ActionMask
│
├── PolicyBrain
│    ├── GeneralPolicy
│    ├── BossPolicy
│    ├── BurstPlanner
│    └── ConfidenceModel
│
├── CardRouter
│
├── ExpertFallback
│
└── O2OLogger
```

游戏里面没有：

```text
Python
PyTorch
RL
Simulator
```

只有：

```text
Lua decision tree
```

所以性能开销很低。

---

# 四十一、保留 Expert Fallback

千万不要第一天就：

```text
100% AI control
```

PolicyBrain 输出：

```text
action
confidence
OOD score
advantage margin
```

例如：

```text
BT score = 1.21
WW score = 1.20
```

几乎一样。

或者这个 state 根本没在训练分布出现过。

则：

```text
fallback → Contra
```

因为已经知道 Contra 战士很强。

规则：

```text
confidence high
    learned policy

confidence low
    Contra/Cat2 fallback
```

---

# 四十二、上线第一阶段：Shadow Mode

非常重要。

O2O Brain：

```text
只计算，不执行。
```

Contra 正常执行。

记录：

```text
state
Contra_action
O2O_action
difference
O2O_predicted_advantage
actual outcome
```

例如 10 个 raid 后：

```text
90% action相同
10% disagreement
```

我们的真实研究重点就是这 10%。

---

# 四十三、第二阶段：Selective Takeover

只有：

$$
Q_{new}(s,a_{new})-
Q_{expert}(s,a_{expert})
>\delta
$$

而且 confidence 足够高：

才覆盖 expert。

否则继续 Contra。

因此一开始可能：

```text
95% Contra
5% O2O
```

然后逐步：

```text
70 / 30
40 / 60
10 / 90
```

不是暴力替换。

---

# 四十四、第三阶段：在线优化，但不要现场 RL

真实 Boss 太贵。

所以 online 阶段主要优化几个 residual parameter：

```text
HS threshold adjustment
Slam timing adjustment
CD hold
queue margin
estimated fight duration bias
execution latency
```

使用：

```text
Bayesian Optimization
Thompson Sampling
```

而不是 PPO。

每次 Raid 是一个真实 experiment。

---

# 四十五、真实 Raid 的结果再次反馈 Simulator

闭环：

```text
Sim predicted:
new policy +2.1%

Real:
+0.7%
```

然后不要直接说 policy 错。

分析：

```text
damage model?
rage model?
execution delay?
boss uptime?
movement?
debuff timing?
```

更新：

$$
\theta_{sim}
$$

重新 Search。

这才是真正的：

# Offline → Online

而不是简单“offline RL + online fine-tune”。

---

# 四十六、数据项目最终建议目录

```text
o2o-dps/
│
├── mechanics/
│   ├── registry/
│   ├── warrior/
│   ├── druid/
│   ├── items/
│   ├── talents/
│   └── tests/
│
├── calibration/
│   ├── O2OLogger/
│   ├── experiments/
│   └── fitting/
│
├── simulator/
│   ├── engine/
│   ├── events/
│   ├── combat_table/
│   ├── execution_model/
│   └── rng/
│
├── offline_data/
│   ├── chronicle_raw/
│   ├── normalized/
│   ├── reconstructed/
│   └── trajectories/
│
├── experts/
│   ├── contra/
│   ├── cat/
│   ├── cat2/
│   └── top_players/
│
├── optimization/
│   ├── beam_search/
│   ├── offline_rl/
│   ├── dagger/
│   └── evaluation/
│
├── distillation/
│   ├── tree/
│   └── lua_compiler/
│
└── Cat3/
    ├── Cards/
    ├── PolicyBrain/
    ├── CardRouter/
    ├── Fallback/
    └── Logger/
```

---

# 四十七、开发顺序，我会严格这么排

| 阶段     | 工作                      | 完成标准                        |
| ------ | ----------------------- | --------------------------- |
| **0**  | O2O Logger              | 能捕获完整时间链/state              |
| **1**  | Mechanics Registry      | 所有参数有 provenance            |
| **2**  | DPSSim 重构               | 离散事件 + clone + replay       |
| **3**  | 木桩标定                    | deterministic transition 对齐 |
| **4**  | stochastic 标定           | damage/proc 分布对齐            |
| **5**  | Chronicle ETL           | Boss+Trash 全量 timeline      |
| **6**  | state reconstruction    | 生成统一 trajectories           |
| **7**  | Cat/Cat2/Contra Adapter | 三套都能离线输入 state 输出 action    |
| **8**  | Expert baseline         | simulator 中复现三者             |
| **9**  | Beam Search improvement | 同 state 超过 best expert      |
| **10** | Offline RL/value        | 给 Search 提供 terminal Q      |
| **11** | DAgger                  | 覆盖新 policy state            |
| **12** | Distillation            | search → Lua tree           |
| **13** | Cat2 PolicyBrain        | 动态 Card routing             |
| **14** | Shadow mode             | 与 Contra 实战比较               |
| **15** | Selective takeover      | 高置信状态覆盖                     |
| **16** | Online calibration      | Real → Sim 闭环               |

---

# 四十八、第一批不要同时做所有职业

我仍然强烈建议两个：

## Balance Druid

用途：

> 验证 **Simulator Calibration → Search → Distillation**。

因为你已经有 DPSSim 鸟德框架。

---

## Fury / 邪修 Warrior

用途：

> 验证 **能不能打败强 Expert**。

因为：

```text
Contra
Cat
Cat2
```

都有比较成熟的战士逻辑。

这两个证明成功以后，再扩：

```text
Rogue
Mage
Hunter
Warlock
Shaman
Paladin
...
```

就主要变成 mechanics implementation，而不是重新研究方法。

---

# 四十九、真正的验收标准

最后不要拿：

> “木桩 3 分钟 DPS 高了 5%。”

作为成功。

至少四个 benchmark：

### Simulator correctness

明确建模的 deterministic transitions 无系统性误差。

### Matched simulation benchmark

完全相同：

```text
gear
talent
buff
boss
RNG seeds
execution model
```

比较：

```text
Contra
Cat
Cat2
O2O
```

而不是各跑不同 RNG。

### Historical counterfactual benchmark

在 Chronicle state 上：

```text
real player's action
Contra
Cat
Cat2
O2O
```

做 simulator counterfactual。

### Real paired benchmark

真实 Raid 中控制：

```text
gear
buff
boss
raid
kill time
```

比较 execution-adjusted residual DPS。

最终只有这一步可以证明：

> **O2O 确实比 Contra/Cat/Cat2 好。**

不能提前保证结果，但这套架构是目前我认为最有可能真正实现“超越 expert”而不是做一个更复杂宏的路线。

---

## 最后把整个项目压缩成一句话

不是：

> **用 Chronicle 训练一个 AI 模仿榜一。**

而是：

> **用木桩和自己的高精度 Logger 把 Turtle WoW 1.18.1 反向工程成一个可信数字孪生；用 Chronicle 全量日志恢复真实玩家行为分布；用 Contra/Cat/Cat2 和顶尖玩家告诉搜索器“好策略大概在哪里”；让 simulator 中的大规模反事实 Search 找到比这些 expert 更优的动作；再把这个 improved policy 蒸馏成 Lua 决策树，并通过 Cat2 的 Card/Queue/GCD/Off-GCD 多通道执行；真实 Raid 只负责 shadow validation、少量在线优化和持续修正 sim-to-real gap。**

我认为这里真正构成壁垒的最终不是 RL 算法，而是三个东西：

**① Turtle 1.18.1 高可信 Mechanics Registry + calibrated simulator；② Chronicle 全量 state/action trajectory dataset；③ Expert-guided policy-improvement 数据集。**

算法以后从 Beam Search 换 MCTS、IQL、Transformer、Decision Transformer 都可以。

**这三个资产才是整个 Cat3 / O2O-DPS 项目的核心。**

另外有一个工程边界最好从第一天就处理好：Chronicle 仓库现在是 **source-available、仅允许个人非商业研究，明确禁止用其源码构建/部署竞争产品**。([GitHub][6]) 所以可以研究它的数据格式和公开行为，但你的 ETL/crawler 最好 clean-room 自己写；如果以后商业化，优先使用公开数据接口/你自己收集的 raw logs，避免把 Chronicle 源码直接揉进产品。

[1]: https://forum.turtle-wow.org/viewtopic.php?p=105279&utm_source=chatgpt.com "1.17.2 Final Itemization Changelog - Turtle WoW"
[2]: https://github.com/brues-code/nampower "GitHub - brues-code/nampower: 4.6.1 mirror · GitHub"
[3]: https://github.com/logger945/WOW-nampower?utm_source=chatgpt.com "GitHub - logger945/WOW-nampower: Dramatically increase cast efficiency on the 1.12.1 client! · GitHub"
[4]: https://github.com/Emyrk/chronicle "GitHub - Emyrk/chronicle · GitHub"
[5]: https://github.com/Emyrk/ChronicleCompanion?utm_source=chatgpt.com "GitHub - Emyrk/ChronicleCompanion: Offical addon for ChronicleClassic · GitHub"
[6]: https://github.com/Emyrk/chronicle/blob/main/LICENSE "chronicle/LICENSE at main · Emyrk/chronicle · GitHub"

# 我：
[wowsims-turtle](https://github.com/isfir/wowsims-turtle)这个项目和DPSSim比，会不会更好一点

# GPT：
**会，而且我现在倾向于：把 `wowsims-turtle` 作为新的 simulator 底座，DPSSim 不再继续扩充成通用引擎。**
但有一个非常重要的限定：

> **用它的 engine，不直接相信它现在的 Turtle 职业数值。**

### 为什么它作为底座明显强于 DPSSim

你现在的 DPSSim 本质上还是一个 Python prototype：

* `tick_rate = 0.01`
* 每 10ms 更新 player / target / skill / strategy
* 鸟德为主
* skill、talent、equipment 有不少 Turtle 自定义实现
* 但没有成熟的通用 melee/rage/energy/raid/event engine
* 没有现成的 arbitrary state snapshot/branch search 系统
* RNG、技能事件、资源、swing 等模块仍比较松散

而 `wowsims-turtle` 是从成熟的 **WoWSims Classic** fork 出来的完整模拟框架，本身就有：

`mana / rage / energy / GCD / aura / DOT / cooldown / item effects / consumes / movement / auto attack / MH/OH / target / raid / RNG / APL / bulk sim / tests`

而且它本身就是**离散事件模拟器**。核心 `PendingAction` 明确区分 GCD、regen、auto attack、DOT 等事件优先级，而不是每 0.01 秒轮询一次。([GitHub][1])

这跟我上一轮说“DPSSim 最终应该重构成什么”，实际上高度重合。

---

## 一个特别重要的例子：战士怒气

DPSSim 如果扩战士，我们得自己从零写：

```text
白字伤害
→ rage formula
→ dodge/parry
→ OH
→ talent multiplier
→ resource metrics
→ 触发下一决策
```

WoWSims core 已经完整建了 rage subsystem。

例如它目前有：

```text
GetRageConversion(level)
damage dealt → rage
damage taken → rage
MH/OH auto
dodge/parry 使用 pre-outcome damage
rage multiplier
rage spend
rage refund
rage cap
```

甚至代码里已经明确处理“dodge/parry 仍按照本来会造成的伤害产生怒气”。([GitHub][2])

当然：

> **这些目前是不是 Turtle 1.18.1 的真实公式，还必须由我们的木桩实验重新验证。**

但“框架”已经有了。

这会省掉大量基础工程。

---

# 更关键：它其实已经非常接近我们需要的 RL/Search interface

这个我刚才看代码之后觉得很有意思。

它的 `Simulation` 自己已经有：

```text
random seed
pendingActions
CurrentTime
NeedsInput
```

而 `SimOptions` 甚至原生有：

```text
random_seed
interactive
```

也就是说 WoWSims 本身已经设计过 **interactive simulation mode**。([GitHub][3])

所以我们完全可以把它改造成：

```python
state = env.advance_until_decision()

action_mask = env.legal_actions()

env.apply(action)

state2 = env.advance_until_decision()
```

而不用像 DPSSim 一样先把整个 timing engine 推倒重做。

---

# 但是有一个“看起来比实际好”的地方

仓库目录里确实有：

```text
warrior/
druid/
hunter/
rogue/
mage/
warlock/
shaman/
paladin/
...
```

例如 Warrior 下面已经存在：

```text
bloodthirst.go
execute.go
heroic_strike_cleave.go
slam.go
whirlwind.go
stances.go
talents.go
items.go
...
```

([GitHub][4])

Druid 也已经有：

```text
balance
feral
starfire
wrath
moonfire
insect swarm
talents
items
...
```

([GitHub][5])

**但不要因此以为 Turtle Warrior / Boomkin 已经完成。**

它当前公开模拟器首页明确写：

* Balance Druid — **Not yet supported**
* Feral — **Not yet supported**
* Warrior DPS — **Not yet supported**
* Warrior Tank — **Not yet supported**
* 目前只有 Mage 是 **Alpha**

([Isfir][6])

所以这些目录很多是 **WoWSims Classic inherited implementation**，而不是已经通过 Turtle 1.18.1 theorycraft/标定的成品。

这点非常重要。

---

# 因此我会修改我们的总体方案

原来是：

```text
DPSSim
↓
大量重构
↓
Calibrated Simulator
```

现在我建议改成：

```text
                 WoWSims Classic Engine
                         │
                         ▼
                  wowsims-turtle
                         │
                 fork 成 O2OSim
                         │
          ┌──────────────┴──────────────┐
          │                             │
   保留成熟 Core                   删除“不可信假设”
          │                             │
          ▼                             ▼
 event scheduler                 Turtle 1.18.1
 rage/energy/mana                Mechanics Registry
 aura/dot/cd                     木桩标定
 swing/items                     Chronicle验证
 RNG/raid/APL                           │
          └──────────────┬──────────────┘
                         ▼
                 O2O Calibrated Sim
```

而 **DPSSim 不扔掉**。

它变成：

> **鸟德机制参考实现 + 已经收集的 Turtle 特殊技能/天赋/装备知识库。**

把里面像：

* Turtle 日月食
* 艾露恩之镰
* T3/T3.5
* 自然恩赐
* Turtle talent modifications
* 鸟德策略实验

逐项 port 到 WoWSims core。

---

# 我会怎样处理两个项目

| 能力              | DPSSim     | wowsims-turtle | 最终选择          |
| --------------- | ---------- | -------------- | ------------- |
| 时间系统            | 0.01s tick | Event-driven   | **WoWSims**   |
| MH/OH           | 需大量补       | 成熟             | **WoWSims**   |
| Rage            | 基本没有       | 成熟 subsystem   | **WoWSims**   |
| Energy          | 基本没有       | 成熟 subsystem   | **WoWSims**   |
| Mana            | 自己实现       | 成熟             | **WoWSims**   |
| Aura/DOT        | 有但偏鸟德      | 通用             | **WoWSims**   |
| Items           | 鸟德定制较多     | 通用系统完整         | **合并**        |
| Raid            | 很弱         | 原生 raid sim    | **WoWSims**   |
| RNG seed        | 不完善        | 原生支持           | **WoWSims**   |
| Bulk simulation | 自己写        | 原生支持           | **WoWSims**   |
| Tests           | 少量         | 大量 core tests  | **WoWSims**   |
| Turtle 鸟德细节     | **已经写很多**  | 当前未正式支持        | **DPSSim移植**  |
| Python/RL 接入    | 容易         | Go 需要 wrapper  | DPSSim略优      |
| 性能              | Python     | Go             | **WoWSims**   |
| License         | 自己的        | MIT            | **WoWSims很好** |

---

# 但 WoWSims 仍然需要我们改 5 个关键地方

这是不能避免的。

### ① `ExternalPolicy`

现在它主要是：

```text
APL / internal rotation
→ simulator
```

我们改成：

```text
Simulator
→ NeedsDecision
→ O2O policy
→ Action
→ Simulator
```

这样 Contra/Cat/Cat2/Search 都能控制同一个世界。

---

### ② `StateExporter`

建立统一：

```text
O2OState {
    time

    hp
    resource

    gcd_remaining

    mh_remaining
    oh_remaining

    cooldowns

    buffs
    debuffs

    target_hp

    target_count

    stance

    previous_actions
}
```

这就是 Chronicle / Contra / Cat2 / simulator 的公共语言。

---

### ③ `ApplyAction`

比如：

```text
CAST(Bloodthirst)
QUEUE(HeroicStrike)
CANCEL_QUEUE
USE_ITEM(13)
CAST_OFFGCD(DeathWish)
WAIT
```

特别注意：

仍然必须是 factorized：

```text
queue lane
GCD lane
off-GCD lane
target lane
```

---

### ④ Snapshot / Restore

这是 WoWSims 目前**并没有直接给我们准备好的核心能力**。

Search 要：

```text
        state S
       /   |   \
     BT    WW   WAIT
```

所以最终需要：

```go
snapshot := sim.ExportState()

simA.ImportState(snapshot)
simB.ImportState(snapshot)
simC.ImportState(snapshot)
```

这是使用 WoWSims 后我们最大的工程改造点。

它内部有很多：

```text
pointer
Aura
PendingAction
closure
timer
```

所以不能简单 Go `copy()`。

我会专门设计一个**可序列化 canonical battle state**，再由它重新构造 simulator。

---

### ⑤ Calibration override

不要直接修改：

```go
rage.go
```

然后所有公式散落进去。

增加：

```text
mechanics/turtle_1_18_1/
```

例如：

```text
rage.yaml
combat_table.yaml
warrior.yaml
druid_balance.yaml
items.yaml
sets.yaml
bosses.yaml
```

每个参数：

```text
value
source
status
sample_count
confidence
```

也就是前面说的 Mechanics Registry。

---

# 一个额外的巨大收益

WoWSims 本身已经支持：

```text
random_seed
```

而且 Simulation 自身持有 RNG state。([GitHub][3])

这对我们的 Search 特别重要。

可以直接实现：

### Common Random Numbers

同一个状态：

```text
Seed 1:
BT
WW
WAIT

Seed 2:
BT
WW
WAIT

...

Seed 64
```

而不是：

```text
BT 抽到暴击
WW 正好 miss
```

然后误认为 BT policy 更好。

这点对于“超越 Contra”实际上非常关键。

---

# 因此我现在会改变之前的技术选择

之前我建议：

> DPSSim → 重构成 discrete-event simulator。

**现在不值得。**

因为 WoWSims 已经把这个轮子造得远比我们从 DPSSim 重写成熟。

我现在会做：

```text
                 wowsims-turtle
                       │
                       │ fork
                       ▼
                    O2OSim
                       │
       ┌───────────────┼────────────────┐
       ▼               ▼                ▼
 Mechanics         Policy API       Chronicle
 Calibration       State/Action      Replay
       │               │                │
       └───────────────┼────────────────┘
                       ▼
                Search environment
                       │
          Contra / Cat / Cat2 expert
                       │
                       ▼
                  Improved π*
                       │
                    distill
                       ▼
                Cat2 PolicyBrain
```

DPSSim 则：

```text
DPSSim
   │
   ├─ 已实现的鸟德天赋
   ├─ Turtle物品
   ├─ Turtle set bonus
   ├─ 测试结果
   └─ 策略知识
          │
          ▼
      migrate into O2OSim
```

---

## 最终判断

如果问：

> **“DPSSim 和 wowsims-turtle 二选一，哪个更适合作为我们这个 Offline-to-Online + Expert Policy + Search 项目的长期 simulator？”**

我会选：

# **wowsims-turtle，大约 80/20。**

但不是因为它现在模拟结果一定比 DPSSim 准。

恰恰相反——**现在的鸟德方面，DPSSim 可能包含更多你们已经专门针对 Turtle 写进去的规则，而 wowsims-turtle 官方页面甚至还没宣称 Balance 可用。**

真正原因是：

> **wowsims-turtle 给了我们一个成熟的“物理引擎”；我们只需要重新标定 Turtle 1.18.1 的“物理常数”。**

而 DPSSim 当前相当于：

> **鸟德物理常数已经写了一些，但物理引擎本身还需要继续造。**

对于我们前面规划的最终项目，**前者明显更值钱。**

所以我会把之前方案中的 **“重构 DPSSim”正式替换为“fork wowsims-turtle → O2OSim；把 DPSSim 作为 Turtle 鸟德知识与回归测试来源移植过去”**。这会让整个项目少走非常大一段弯路。

[1]: https://github.com/isfir/wowsims-turtle/blob/master/sim/core/pending_action.go "wowsims-turtle/sim/core/pending_action.go at master · isfir/wowsims-turtle · GitHub"
[2]: https://github.com/isfir/wowsims-turtle/blob/master/sim/core/rage.go "wowsims-turtle/sim/core/rage.go at master · isfir/wowsims-turtle · GitHub"
[3]: https://github.com/isfir/wowsims-turtle/blob/master/sim/core/sim.go "wowsims-turtle/sim/core/sim.go at master · isfir/wowsims-turtle · GitHub"
[4]: https://github.com/isfir/wowsims-turtle/tree/master/sim/warrior "wowsims-turtle/sim/warrior at master · isfir/wowsims-turtle · GitHub"
[5]: https://github.com/isfir/wowsims-turtle/tree/master/sim/druid "wowsims-turtle/sim/druid at master · isfir/wowsims-turtle · GitHub"
[6]: https://isfir.github.io/wowsims-turtle/ "WoWSims - Turtle WoW"

# 我：
https://capy.chronicleclassic.com/ 以及在确认下 这个网站上能不能爬下来所有我们计划里要用的细节数据

# GPT：
可以，而且我重新查了 Chronicle **当前的前端取数代码、protobuf schema、parser 和 ChronicleCompanion** 后，结论比之前更乐观：

> **对于“已经上传且公开可访问的 Chronicle raid”，我们计划做 Offline Dataset 所需的绝大多数战斗轨迹信息都能拿到。**
>
> 而且不应该爬网页 HTML；应该直接复用 Chronicle 前端自己调用的 **instance event stream API**，下载 gzip + protobuf 事件流。

但不能说“100% 所有 state 都能从历史 Chronicle 得到”。**服务器可观测的战斗事件非常完整；客户端内部状态、精确按键、隐藏 timer/位置等仍然需要我们自己的 O2O Logger + 木桩标定。**

---

# 1. 最大的发现：Chronicle 实际上有一套接近 raw dataset 的接口

当前前端明确调用：

```text
/api/v1/raidlogs/instances/{instanceId}/events/{type}
```

并且返回的不是网页数据，而是可以解压、解析的二进制事件流。每个 payload 包含：

```text
encounterID
firstTimestamp
event count
protobuf data
```

事件自身还有毫秒级 `offsetMilli` 和全局 `index`。所以我们可以把不同类型事件重新 merge 成**严格按时间排序的完整战斗轨迹**。([GitHub][1])

当前代码列出的 stream 类型已经达到：

```text
damage
extra_attack
heal
resource_change
slain
ressurection
cast
aura
spell_go
aura_cast
spell_start
spell_fail
unit_classification
combatant_info
dispel
interrupt
absorbed
companion_stats
consume
```

([GitHub][2])

这意味着它已经非常接近我们想要的 Offline RL event dataset。

---

# 2. “某个玩家从开怪开始每个技能的准确顺序”——可以

Chronicle 现在甚至已经有官方的 **Rotations panel**。

它直接把：

```text
spell_go
spell_start
spell_fail
```

三个 stream 合起来，对每个 player GUID 生成：

```text
CastEntry {
    offsetMilli
    spellId
    spellName
    target
    eventType
    castTimeMilli
    channelTimeMilli
}
```

而且源码明确叫：

> `sourceGuid → time-ordered casts`

所以：

```text
00.214 Death Wish
00.426 Bloodthirst
01.772 Heroic Strike
03.143 Whirlwind
04.621 Bloodthirst
...
```

完全可以恢复。([GitHub][3])

并且不仅成功施法：

* 开始施法
* channel
* 成功
* fail
* target
* cast time
* channel time

都可以区分。

---

# 3. 使用物品 / 饰品 / 药水 —— 比我原来预计的还完整

Proto 里的 `SpellStart` 和 `SpellGo` 都直接有：

```text
optional itemID
```

所以某些物品使用可以直接识别。([GitHub][4])

更重要的是，现在 Chronicle 专门新增了：

```text
Consume
```

它记录：

```text
player
itemId
candidateItemIds
spellData

consumedAtUnixMilli
observedAtUnixMilli

amount
resourceType

itemName
```

还特别记录**这个“使用了物品”的判断是怎么得出的**：

```text
DirectItem
Cast
Aura
Heal
Resource
Damage
ActiveAtPull
Cooldown
```

以及置信度：

```text
Direct
EffectDerived
Ambiguous
Inferred
```

([GitHub][4])

这个设计非常适合我们。

比如：

```text
00.120 Mighty Rage Potion
source = ResourceChange
confidence = EffectDerived

00.125 rage +45
```

我们甚至不需要自己胡猜。

---

# 4. Buff / Debuff —— 可以恢复 timeline，而不只是 uptime

Aura protobuf 直接有：

```text
target
spellName
currentAmount
application
state
spellData
isBuff
```

其中：

```text
application:
    gains
    fades
    removed

state:
    added
    removed
    modified
```

([GitHub][4])

还有更底层的 `AuraCast`：

```text
caster
target
effect
amplitude
durationMS
capStatus
effectAuraName
```

([GitHub][4])

因此可以恢复：

```text
t=12.000

Player:
Death Wish         ON  18.3s
Recklessness       ON   8.2s
Flurry             2 stacks

Boss:
Sunder Armor       5 stacks
Faerie Fire        ON
Curse Recklessness ON
```

然后在：

```text
t=12.143 Bloodthirst
```

这个 action 时刻生成：

$$
BuffSet_{12.143}
$$

和

$$
DebuffSet_{12.143}
$$

也就是说我们真正需要的：

$$
(s_t,a_t)
$$

是能构造出来的。

另外 ChronicleCompanion 官方明确说它为 **WoW 1.12 client** 编写，并专门向 combat log 追加 GUID、等级、owner、**buff information** 等数据。([GitHub][5])

---

# 5. Rage / Mana / Energy —— 我之前的判断需要修正

这里比我之前说的还好。

Chronicle 已经直接有：

```text
ResourceChange
```

字段包括：

```text
target
amount
resourceType

caster
sourceName
direction
spellData

overResource
```

([GitHub][4])

Parser 文档明确说：

> ResourceChange = Mana/rage/energy gains/losses. ([GitHub][6])

所以例如：

```text
01.203 Rage +14   ← MH hit
01.771 Rage -15   ← Heroic Strike
02.313 Rage +7
02.402 Rage -30   ← Bloodthirst
```

可以直接拿。

### 但仍有一个区别

它是：

> **resource delta**

不是：

> **每 10ms 一份 absolute rage snapshot。**

因此：

```text
rage@Bloodthirst = 53
```

通常需要：

$$
R_t=R_0+\sum_{i<t}\Delta R_i
$$

重建。

如果：

* 初始 resource 已知；
* 所有 resource event 都存在；

那重建基本是确定性的。

但为了科研严谨，仍然写：

```text
rage_delta = OBSERVED
rage_absolute = RECONSTRUCTED
```

而你自己 O2O Logger：

```text
rage_absolute = OBSERVED
```

这就是前面说的 provenance system 的意义。

---

# 6. 每次伤害到底发生了什么 —— 非常完整

`Damage` 事件当前直接记录：

```text
caster
sourceName
target

hitType
amount
school

tailers

spellData

overkill
```

([GitHub][4])

而 parser 本身支持：

* melee
* spell
* periodic
* environmental damage

以及：

* crit
* miss
* dodge
* parry
* resist
* absorb 等

Parser 文档也明确把 Damage、ExtraAttack、Absorbed 单独建模。([GitHub][6])

因此我们以后标：

```text
crit probability
glancing
rage generation
proc
weapon damage roll
armor
```

都可以拿大量历史样本来 validation。

---

# 7. 装备甚至不是只给 item ID

现在的：

```text
CombatantInfo
```

包含：

```text
GUID
name
class
race
gender
guild

gear
talents
```

([GitHub][4])

其中每个装备格：

```text
itemId
enchantId
temporaryEnchantId
gemEnchantIds
```

天赋则有：

```text
summary = 每棵树多少点
trees   = 完整 rank digit string
```

([GitHub][4])

所以我们可以条件化：

$$
\pi(a|s,\ gear,\ talents)
$$

而不是简单：

> “这是一个狂暴战。”

这个对 Top-player imitation 特别重要。

---

# 8. Pet / Minion / Extra attacks 等也有

还有：

```text
unit_classification
```

包含：

```text
unitType
affiliation
owner
controller
spellId
```

因此：

```text
player
pet
guardian
summon
```

能够关联。([GitHub][4])

另外还有独立的：

```text
extra_attack
interrupt
dispel
absorbed
slain
resurrection
```

所以：

* Windfury / extra attack
* interrupt
* dispel
* absorb
* death
* resurrection

都不需要混在 damage 文本里重新猜。

---

# 9. Boss / 小怪：不要从 leaderboard 开始爬

这一点我会改变抓取策略。

不要：

```text
排行榜
→ Ragnaros
→ Top 100
→ 每个人日志
```

作为底层数据源。

排行榜只用于：

> **筛 expert trajectory。**

真正原始数据抓取应是：

```text
public instance
       ↓
instanceId
       ↓
全部 20 类 event streams
       ↓
按 encounterID 拆分
       ↓
merge by EventMeta.index
```

因为 event payload 本身已经按：

```text
encounterID
```

组织，并且 event metadata 还有 activity：

```text
GUID
start
end
slain
bump
```

Chronicle parser 的 `Affects()` 也是专门服务于 encounter/activity detection。([GitHub][4])

因此我们应该**保留整个 raid instance**：

```text
MC raid #xxxx

Trash fight
Trash fight
Lucifron
Trash fight
Magmadar
...
Ragnaros
```

而不是只保存 Boss。

不过这里我保留一个工程验证项：

> **必须实际拿几个 public instance 验证 Chronicle 当前 deployment 对 trash encounter 的切分粒度。**

它的底层 architecture 支持 hostile activity/trash，但我不会现在就保证“所有零散小怪 pull 必然都被网站作为独立 encounter 命名”。

如果没独立切好，也不是什么问题。

我们拿完整事件流以后自己重新：

```text
hostile activity + combat gap
```

做 `TrashCombatSegmenter` 即可。

---

# 10. 最终能直接从 Chronicle 获得什么

我会这样定数据字典：

| 数据                 | Chronicle      | O2O用途        |
| ------------------ | -------------- | ------------ |
| Boss/战斗            | ✅ OBSERVED     | context      |
| 毫秒时间               | ✅ OBSERVED     | trajectory   |
| caster             | ✅              | state/action |
| target             | ✅              | state/action |
| spell ID/name      | ✅              | action       |
| cast start         | ✅              | timing       |
| cast complete      | ✅              | timing       |
| cast fail          | ✅              | timing       |
| cast/channel time  | ✅              | timing       |
| damage             | ✅              | reward       |
| crit/miss/etc      | ✅              | RNG model    |
| heal/overheal      | ✅              | events       |
| extra attack       | ✅              | proc         |
| resource gain/loss | ✅              | resource     |
| Buff               | ✅              | state        |
| Debuff             | ✅              | state        |
| stack              | ✅              | state        |
| aura duration      | ✅/视事件          | state        |
| dispel             | ✅              | events       |
| interrupt          | ✅              | events       |
| death              | ✅              | terminal     |
| resurrection       | ✅              | events       |
| item use           | ✅              | action       |
| potion/consume     | ✅ + confidence | action       |
| gear               | ✅              | context      |
| enchant            | ✅              | context      |
| temporary enchant  | ✅              | context      |
| gems               | ✅              | context      |
| talents            | ✅              | context      |
| pet owner          | ✅              | context      |
| 小怪活动               | ✅ 底层有          | trajectory   |

这部分已经覆盖了我们 offline dataset 的**主体**。

---

# 11. 哪些不能指望 Chronicle 历史数据直接提供

这才是真正剩下的缺口。

### A. 精确的按键时刻

我们真正想区分：

```text
player key down
↓ 22ms
addon chooses BT
↓
spell queued
↓
server accepts
↓
spell starts
```

Chronicle 最多看到后半段。

看不到可靠的：

```text
KEY_DOWN
```

所以必须：

**O2O Logger。**

---

### B. “玩家当时想 queue HS”但最后被取消

如果：

```text
queue HS
↓
取消 HS
↓
白字出去
```

没有产生对应服务器-visible spell event，那么历史 Chronicle 未必知道。

我们的 Logger 能知道。

---

### C. 精确 MH/OH remaining timer

从白字 attack event 可以**重建 swing history**。

例如：

```text
MH @ 2.3
MH @ 5.1
```

但：

> t=3.721 时内部 swing timer 究竟剩 1.379s

这是模型重建值，不是 Chronicle 直接 snapshot。

所以：

```text
MH remaining = RECONSTRUCTED
```

---

### D. GCD remaining

同理。

Chronicle 给 cast event。

但：

```text
GCD remaining = 0.237
```

通常由已标定 mechanics 推出来。

---

### E. 玩家坐标 / Facing / 精确 Range

当前 protobuf schema 没有：

```text
x
y
z
facing
distance
```

所以历史日志不能可靠恢复。

而 Contra 实际会使用 `UnitXP(distanceBetween)` 等空间信息，这种变量必须：

* O2O Logger 收集；
* 或在 historical dataset 标 MISSING；
* 或用“能否攻击 / downtime”等 proxy。

---

### F. 精确 movement state

同样：

```text
moving=true
```

没有看到明确的 historical event stream。

自己的 Logger 记录。

---

### G. 隐藏 server RNG state

当然不可能。

我们只学习：

$$
P(\xi)
$$

---

# 12. 所以完整的数据架构现在应该变成双数据源

而且非常漂亮：

```text
             Chronicle
        海量、广覆盖历史数据
                 │
                 ▼
       Observable Event Dataset
                 │
   ┌─────────────┴─────────────┐
   │                           │
OBSERVED                 RECONSTRUCTED
cast                     absolute rage
damage                   GCD remaining
resource delta           swing remaining
aura                     CD remaining
gear                     derived stats
talent
item
                +
                │
                │
         自己 O2O Logger
         少量但超高精度
                │
                ▼
        Full State Ground Truth
                │
         keypress
         position
         range
         movement
         exact resource
         queue
         timers
         latency
                │
                ▼
        Simulator Calibration
```

这比要求 Chronicle 一家把所有东西都提供更合理。

---

# 13. 实际 crawler 我甚至不叫 crawler

应该叫：

# `Chronicle ETL`

第一步只是找到所有**公开可访问的 instance ID**。

之后不爬 DOM。

直接：

```text
for instance in public_instances:

    GET /events/damage
    GET /events/resource_change
    GET /events/aura
    GET /events/spell_go
    GET /events/spell_start
    GET /events/spell_fail
    GET /events/combatant_info
    GET /events/consume
    ...
```

一共当前 20 个 stream。([GitHub][2])

保存：

```text
raw/
  {instanceId}/
      damage.pb.gz
      aura.pb.gz
      resource_change.pb.gz
      spell_go.pb.gz
      ...
```

**原始流永久不改。**

然后 decode protobuf。

再：

```text
timestamp =
firstTimestamp
+
offsetMilli
```

merge：

```text
sort by EventMeta.index
```

得到：

```text
events.parquet
```

最后生成：

```text
trajectories.parquet
```

---

# 14. 有一个必须特别注意的数据质量问题

当前 Chronicle 前端源码自己就写了：

如果请求某 stream 返回 `404`：

> 可能是旧 instance 在新增该 stream 之前就已经解析过。

它会把这种 stream 当成 empty。([GitHub][1])

因此不能假设：

> 2024 的日志和 2026 新日志拥有相同字段。

每个 instance 必须保存：

```text
stream_availability = {
    damage: true
    aura: true
    resource_change: true
    spell_go: true
    combatant_info: false
    consume: false
    ...
}
```

然后计算：

```text
DataQualityScore
```

比如：

### Grade A

```text
spell_go
spell_start
resource
aura
combatant_info
consume
unit_classification
```

全部有。

→ 可以用于 full-state imitation/offline RL。

### Grade B

缺 talents/consume。

→ 可以用于 rotation BC。

### Grade C

只有 damage/cast。

→ 只用于机制统计，不用于主训练集。

这是必须做的。

---

# 15. 还有一个范围限制：“所有日志”≠ Turtle 服务器全部玩家

Chronicle 的隐私政策明确：

* log 是 guild/uploader 主动上传；
* guild pages 公开；
* 上传者决定哪些日志放到 Chronicle；
* Chronicle **不会自动从游戏服务器拉所有 raid**。([Chronicle][7])

所以我们能获得的是：

> **Chronicle 上公开上传的数据全集**

而不是：

> **Turtle WoW 全服务器所有玩家的战斗全集。**

另外“是否能从一个入口无遗漏地枚举历史上每一个公开 instance ID”，我目前还没有足够证据保证 Chronicle 提供了一个无限分页的公开 dump API。

这是 ETL 开发的第一个 spike：

```text
Recent uploads
Guild pages
Leaderboards
Search/API
        ↓
instance ID discovery
        ↓
去重
```

事件**内容**本身我现在相当有信心；真正还需要实际验证的主要是：

> **公开 instance 的完整枚举能力和站点的 rate-limit。**

---

# 最终结论

如果把我们计划的数据分成 100 分：

**我现在预计 Chronicle 本身大概能解决 80～90 分的历史 Offline Dataset。**

而且最关键的数据——

> **谁、什么时候、对谁、用了什么技能/物品；成功/失败；造成什么伤害；Buff/Debuff 怎样变化；怒气/能量/法力怎样增减；装备/附魔/天赋是什么**

——**当前数据模型都有明确支持。** ([GitHub][2])

剩下那 10～20 分恰恰是：

> **按键、queue intent、精确 resource snapshot、swing/GCD hidden timer、距离/位置/移动、latency。**

这些不是靠历史网站解决，而是我们自己的 **O2O Logger + 木桩标定 + calibrated wowsims-turtle** 来补。

所以目前看，**数据条件已经足够支撑前面设计的整个 O2O-DPS 项目，不需要因为 Chronicle 缺关键历史 trajectory 而改变路线。** 真正下一步值得做的已经不是继续讨论“有没有数据”，而是先写一个小型 Chronicle ETL probe，随便抓 3～5 个公开 raid instance，把这 20 个 stream 的实际 availability 和 protobuf 内容逐项验出来。

[1]: https://github.com/Emyrk/chronicle/blob/main/frontend/chronicle/src/hooks/instanceEvents/InstanceEventsContext.tsx "chronicle/frontend/chronicle/src/hooks/instanceEvents/InstanceEventsContext.tsx at main · Emyrk/chronicle · GitHub"
[2]: https://github.com/Emyrk/chronicle/blob/main/frontend/chronicle/src/hooks/instanceEvents/types.ts "chronicle/frontend/chronicle/src/hooks/instanceEvents/types.ts at main · Emyrk/chronicle · GitHub"
[3]: https://github.com/Emyrk/chronicle/blob/main/.agents/skills/rotations-panel/SKILL.md "chronicle/.agents/skills/rotations-panel/SKILL.md at main · Emyrk/chronicle · GitHub"
[4]: https://github.com/Emyrk/chronicle/blob/main/api/chronicleproto/chronicle.proto "chronicle/api/chronicleproto/chronicle.proto at main · Emyrk/chronicle · GitHub"
[5]: https://github.com/Emyrk/ChronicleCompanion "GitHub - Emyrk/ChronicleCompanion: Offical addon for ChronicleClassic · GitHub"
[6]: https://github.com/Emyrk/chronicle/blob/main/.mux/skills/combat-log-parsing/SKILL.md "chronicle/.mux/skills/combat-log-parsing/SKILL.md at main · Emyrk/chronicle · GitHub"
[7]: https://capy.chronicleclassic.com/privacy?utm_source=chatgpt.com "Capybara by Chronicle"

---

# 2026-09-01 实施 checkpoint

本 checkpoint 不改原计划主体，只记录当前真正落地到哪一步。

- **统一 Fury expert 接口：已完成第一版。** Cat 与当前部署的 Contra 作为
  `SOURCE_DERIVED` 提案源；这表示根据源码复现其决策，不等于已经取得精确 Lua
  运行轨迹。当前 Cat2 SavedVariables 没有可用 Fury profile，因此 live Cat2 明确为
  `unavailable`。`contra_new` 与人工整理的 Cat2 card stack 仅用于扩大候选集，不计作
  独立 expert vote。
- **Chronicle offline data：已接入 partial prior。** 当前 compact Fury 数据与
  Markov/backoff 模型只提供部分可观测的动作排序；不把缺失的 queue intent、绝对怒气、
  timers、因果 reward 或完整状态补成假标签，因此 offline RL 仍未开放。
- **Simulator/search：已打通可复现的纵向切片。** 新增无武器 proc 的 clean dual
  profile，并完成一次 32 seeds × 13 candidates = 416 trials 的 6 秒同一初始状态族
  first-decision prefix benchmark；candidate-evaluation JSONL 共 430 行，明确
  `training_eligible=false`，不是 `(state, action*, next_state)` teacher。所有 seed 的候选
  是全局 union，`proposed_by` 只代表该来源至少在一个 seed 提过，另存逐来源 seed IDs/counts。
  Chronicle 在这组 time-zero root 上缺 recent-action context，只能走 global fallback，最终
  没有增加唯一候选，所以当前作用仅是 provenance，不是实际 search guidance。该结果只验证统一提案、
  legal mask、queue/cancel/wait 与固定前缀评分链路，产物保持
  `deployment_allowed=false`，不能称为超过 Cat/Contra。本 checkpoint 的完整 Windows
  回归为 522 项测试全部通过。DPSSim 当前没有 Warrior 技能实现，且
  `player.py:216-218` 对战士使用“每秒 2 怒气”的通用近似，所以本阶段只把它作为鸟德与
  架构参考；Fury dynamics 与反事实评分唯一使用 wowsims-turtle clean profile，不融合
  两套 simulator 结果。
- **当前 phase 状态。** offline 数据整理与 partial behavior prior 已达到可用基线；
  expert adapter、clean simulator profile 和固定前缀搜索已形成第一条端到端验证链；
  online/full-state 训练、完整策略评估、部署门禁尚未达成。
- **剩余阻塞。** 仍需 Cat/Cat2/Contra 的 exact Lua blackbox traces 来校验源码适配器；
  simulator 仍缺 Chronicle 无法提供的完整 rage/timer/queue/target 状态，并有白字怒气、
  Whirlwind 目标资格、受击怒气、双持 miss、haste/extra-attack/parry-haste、换目标与物品
  proc 等机制缺口；最终还需 full-policy、完整 encounter、真实游戏回放的配对评估，之后
  才能判断是否允许编译给 Cat2 执行。

---

# 2026-09-01 实施 checkpoint 2：Chronicle 波次重建、held-out 策略门禁与 Cat2 Shadow

本 checkpoint 取代上一 checkpoint 的“当前状态”，但保留上一段作为实施过程记录。

- **50 个 Chronicle raid 已完成紧凑特征化。** 50/50 instance 为 `COMPLETED`，输入共
  36,463,985 行、3,119 encounters；重建出 3,149 hostile waves、28,383 target
  observations 与 18,347 simulator scenarios。波次目标数、同批近战/顺劈 co-hit 连通分量、
  death-through incoming-damage kill-budget proxy、护甲 aura transition 可以作为有边界的
  `OBSERVED/INFERRED` 特征。不能从 Chronicle 伪造精确坐标、初始单怪 HP、减甲后的数值护甲、
  tank ownership，也不能判定某个玩家实际使用了 Cat、Contra 或其他插件。已排除已知玩家控制的
  Felguard entry 17252；86 个同-entry、至少两次完整击杀样本只发布 median/IQR health proxy。
- **Cat/Contra 与 wowsims-turtle 已接成完整时长策略比较。** Cat 与部署中的 Contra 仍是
  `SOURCE_DERIVED` 的有界源码翻译，不冒充 exact Lua replay；`contra_new` 只用于状态/规则发现和
  候选构造。候选仅用 instance `043b4d65-9c58-4643-b601-62f1684af04a` 调参，其余 49 个
  instance 全部 held out，交集为 0。门禁抽取 392 个场景族、16 个 matched seeds、18,816
  rollouts，覆盖 target-count 1/2/3-4/5+ 与 short/medium/long；三条 lane 均为 zero omission、
  complete horizon。候选加权 DPS 为 610.338909，Cat 为 586.167895，Contra 为
  464.059068；相对 Cat 为 +24.171014 DPS，相对 Contra 为 +146.279841 DPS。候选在四个
  target-count 档都同时具有正加权差值且 wins 多于 losses，因此 duration held-out gate 通过。
  这证明的是固定 armor=1721、level=60 假设下的 Chronicle 波次/时长重放，不是现实游戏优势；
  重复 simulator seeds 也不是新增真实 raid。
- **健康代理只作敏感性检查，当前为负结果。** 新的 singleton-health runner 只接受原始
  `target_count=1` wave，并用同-entry q1/median/q3 kill-budget proxy；完成条件为模拟伤害实际
  达到 health budget，TTK 是主指标。entry 62603 的 9/9 smoke 均完整耗尽且无 omission，
  但 paired TTK 为 Cat 1.74 s、候选 2.42 s、Contra 2.58 s，候选输给 Cat，辅助 gate 为
  false。代表性 8-family plan 的最大 q3 为 493,642.5，按 smoke 吞吐需要约 503--872 s，超过
  120 s watchdog，因此没有浪费磁盘和算力启动 144 个必然截断的 rollout，也没有据此过拟合候选。
  whole-raid kill budget 不能当成单玩家精确 NPC HP；下一版若使用它，必须显式加入背景 raid DPS
  和逐目标死亡/移除，而不是延长 watchdog。
- **Chronicle L2 只产生了可审计的负结果。** 23 个压缩 partition 进行 76,257/76,257 精确
  lockstep join，eligible records 为 40,175，未重读 raw CSV/normalized JSONL。只使用决策时刻
  之前可得的 target bucket、positive co-hit、wave elapsed 与最近成功动作，不泄漏最终时长、
  kill budget、HP 或未来动作；5-fold source-instance split 的 overlap 为 0。legacy Markov2
  top-1/log-loss 为 0.5363/1.4329，L2+suffix2 为 0.4899/1.5195，因此结论是
  `KEEP_LEGACY_PRIOR`，不把更差的 L2 prior 接入部署。该实验预测行为，不是比较 DPS。
- **候选已编译为不执行的真实游戏 Shadow。** `fury_combined_candidate_shadow_v1` 与 active
  action、真实 expert/Cat2 action、observed outcome 共用一个 snapshot 和持久化 decisionId；
  schema-v2 importer 同时接受旧 v1，并拒绝任何 `candidateShadow.executed=true`。Nampower queue
  code 1 只表示 next-swing action 已 pop，仍等待同一 action 的 GO/result，不再误当取消；只有
  typed 版本支持且技能、白字所需的 cast/outcome event 都实际注册成功才宣称 telemetry available。always-on
  observer 不要求 `/boclog start`、不改 CVar、最多保留 12 条紧凑 outcome evidence。
- **Cat2 零配置角色已有一键执行入口，但候选仍未上线。** 只有在 Warrior 的
  `Cat2CharacterDB.configurations` 字段不存在、runtime 仍是唯一空“配置1”时，BrainOfCat 才通过
  Cat2 公共 importer/serializer 创建可见的 `BrainOfCat Shadow`。顺序严格为 Brain Shadow、
  自动攻击、狂暴姿态、血性狂暴（低于 30 怒）、斩杀、嗜血、旋风斩、自动英勇/顺劈（50 怒；
  7 码内至少 2 个敌人顺劈）。`/boc run` 只调用 `Cat2.ExecuteConfiguration`；任何已有配置均不
  覆盖、不追加、不修复。Candidate 始终 `executed=false`，实际动作仍由后续 Cat2 卡执行。
- **当前验收状态。** Windows 原生完整回归为 639/639 Python tests 通过，Go simulator/core、
  warrior、balance、o2o 与 bridge commands 全部通过，TOC 和部署 Cat2 契约也通过；已构建的
  `o2o-dps/bin/o2obridge.exe` 晚于本轮 Go 源码。主 duration sim gate 通过，但 health sensitivity
  未通过且真实 Shadow 尚无配对样本，所以 `deployment_allowed=false`。下一道唯一有效门禁是
  游戏内一次 `/reload` 后，用同一个 Cat2 宏采集 active actual 与 candidate Shadow 的配对结果；
  只有真实门禁通过后，才允许把候选从 Shadow 编译为 Cat2 live policy。
- **Shadow 实机门禁已改为实际动作确认，而不是按键计数。** 游戏顶部常驻面板显示 1/3 建宏、
  2/3 的 `已确认实际动作 X/60`、3/3 停止并最终 `/reload`。宏调用、Cat2 返回、sink 调用、queue
  接受或失败施法均不计数；连续空按只保留最新 pending snapshot。只有 typed telemetry 将技能
  GO/已知结果或真实主副手白字归因到该 decisionId 后才首次 +1，同一 GO/result 链不重复计数。
  旧 `shadowSmokeV1` 的按键进度会归零为 v2，旧未确认 target-policy rows 被丢弃。Windows watcher
  在同一次稳定文件解析中，只将 `shadowSample.status=confirmed`、`materialized=true` 且
  `counted=true` 的配对按规范化角色源路径与 decisionId 的复合身份增量写入
  `offline_data/online_decisions/brainofcat_shadow_pairs_v2.jsonl` 与小型 manifest，不复制约 74 MB
  SavedVariables，也不改变既有 campaign/timer 状态。2026-09-01 本次用户 reload 写出的文件仍为
  0/60、没有 `BrainOfCatCharacterDB.entries`，因此当前事实是“尚未开始宏采集”，不是 watcher 漏导。
- **首次 60/60 的写盘失败已定位并修复，但样本必须重采。** 21:04 的 `/reload` 确实更新了 Cat2
  与其他插件，唯独 BrainOfCat 仍停在旧的 74,218,234-byte 文件；该文件顶层只有一个已导出的
  15,000/15,000 calibration ring、很小的 campaign 与 schemaVersion，Shadow schema-v2 为 0，故
  这 60 条只存在于 reload 前内存且已经丢失。对应 15,000 条已完整导入 52,951,467-byte JSONL，
  watcher state 也有精确 campaign receipt。Runtime 现在仅在 `exported_reload_seen=true`、run id
  非空、ring 完整满载且序号边界有效时，于下一次 PLAYER_LOGIN 清空旧 entries/count，保留
  nextSequence、campaign、Shadow entries 与 smoke state。Watcher 在 compact 后无 terminal marker
  时保留最新历史 profile/Phase 5–12/timer receipt。下一次加载后可直接重采 0/60；再做最终
  `/reload` 才是新的真实写盘门禁。

# 2026-09-01 实施 checkpoint 3：首轮 60/60 分层验收与因果采集修正

- **首轮传输/动作接线门禁通过。** Nampower CustomData 中为 1 条 session start 加 60 条
  `shadow_pair`；compact journal 与 manifest 各有 60 个完全相同的唯一身份，非法行与 watcher
  错误均为 0。415 次宏求值被合并为 60 个服务器确认动作，因此进度不是按键计数。实际分布为
  白字 34、嗜血 13、旋风斩 9、英勇打击 2、血性狂暴 2。
- **因果 state-action 与 reward 门禁未通过，候选继续保持 Shadow。** 60/60 都来自
  `server_observed_interval_lower_confidence`，没有与同一次 Cat2 调用绑定的 exact sink/trace；其中
  4 个技能 GO 已能证明绑定到了技能提交后的下一张快照。两个 typed damage/miss CVar 也均未开启，
  因而 60/60 outcome 为 `telemetry_unavailable`。这批证据保留为接线 smoke，不进入监督训练或
  reward，不支持优于 Cat/Contra，也不改变 `deployment_allowed=false`。
- **新增可重复的分层验收。** `shadow_pair_acceptance_v1` 只读取约 313 KB compact journal 与小型
  manifest，分别输出 transport、causal state-action、outcome reward 与 deployment 四个结论；当前
  报告为 PASS/FAIL/FAIL/false，不重新读取大型 SavedVariables。Windows watcher 会在最新 Shadow
  export session 完成时按该 session 的动态 target 自动重建报告；旧 60/60 与后续短会话共存时不会
  串用旧会话的 target/completed，watcher 重启且 compact journal 已去重时也会补审。
- **下一次收集已改成完整因果链。** 待采集 Shadow 会话会自动、临时启用
  `NP_EnableSpellDamageEvents` 与 `NP_EnableSpellMissEvents`，达到动态 target、初始化失败或 logout
  时恢复原值；已完成会话不改 CVar、不写空 session，也不启动 15,000 条完整 Logger。Bridge 在
  调用 Cat2 前自动开启精确 ExpertTrace，空宏仍可合并；只有 concrete sink 才声明 executed。一次
  按键若同时提交 off-GCD/queue/GCD，会等所有动作终止后才写一条完整配对，避免首个 GO 提前冻结
  后续结果。
- **修复首轮发现的策略合法性缺口。** Runtime 现在导出 Bloodrage cooldown 及 known 位；源 JSON
  策略只在冷却已知且为 0、怒气低于 30 时提案，并通过正式 compiler 重新生成 Lua。Candidate 仍
  `activate=false`、`executed=false`。下一次正常 `/reload` 会把旧 schema-v2 的 60/60 迁移为
  schema-v3 的 0/12 精确因果/完整结果短验收；原 60 条仍保留在 compact journal，不要求重测。
  空按和白字本身不会增加这 12 条，只有 exact Cat2 sink、服务器确认且 typed outcome 完整的动作才
  计数。Windows Python 完整回归为 658/658 OK；以上 Lua 改动仍需该次 `/reload` 做客户端语法与
  真实 typed-event 验证。

# 2026-09-10 实施 checkpoint 4：Nampower 4.6 typed-event 激活契约修正

- 本机 `nampower.dll` 已更新为 4.6.2。新 0/12 会话在写入 `session_start` 前失败，当前仍为干净的
  0/12；旧 60 条 compact journal 未受影响，也没有 CVar 被改动。
- `NP_EnableSpellDamageEvents` 与 `NP_EnableSpellMissEvents` 并不是 Nampower CVar。Nampower 4.5+
  在 frame 注册 typed event 时直接激活事件；因此 Shadow readiness 在 4.5+ 只依赖 Nampower 版本、
  `PLAYER_LOGIN` 与全部事件注册成功，不再读取或写入任何 CVar。
- 为保留 2.39–4.4 的实用兼容，旧版本分支只临时管理确实存在的
  `NP_EnableAutoAttackEvents` 与 `NP_EnableSpellGoEvents`，结束时恢复原值。完整 Logger 的 CVar
  清单也移除了两个不存在的名称。

# 2026-09-10 实施 checkpoint 5：schema-v3 12/12 复核与因果契约升级

本 checkpoint 取代 checkpoint 4 的“当前状态”；此前“完整因果链”描述保留为实施过程记录，
不再视为已验收事实。

- **schema-v3 的 12/12 只通过传输层。** 最新 Shadow 会话已写出 12 条有效记录，原始导出、compact
  journal 与 manifest 均保留。严格事后复核发现，这 12 条都没有与具体 sink 绑定的成功
  `SPELL_CAST_EVENT` 客户端回执；连续按宏时，英勇打击的排队/替换以及血性狂暴的重复调用还会形成
  同族重叠，使后到的 GO/result 可能被归给错误 decision。保守结论修正为 `transport=PASS`、
  `causal=FAIL`、`outcome=FAIL`、`deployment_allowed=false`；本批可进入训练或 reward 的记录为 0/12。
- **这是 schema-v3 归因器的缺陷，不是玩家操作错误。** 后一次失败、空操作或排队请求不应取得前一次
  已被客户端接受、仍在等待服务器结果的动作；旧 12 条只保留为传输/诊断证据，不删除，也不冒充
  精确 state-action-next-state 样本。
- **因果采集已升级为 schema-v4。** 在实际调用 CastSpell/QueueSpell 前先建立 decision/sink token，
  记录 `actionDecisionId`、`sinkSeq`、`generation` 与单调 `causalOrdinal`；按 Nampower 的 client-cast、
  queue、GO、result 顺序分别处理普通/非 GCD 即时与排队、next-swing 当前动作与候选队列及替换。
  只有同一 generation 上完整的客户端成功回执到服务器结果链才计数；按键、C0、歧义重叠、跨代结果
  与无可靠 C1 锚点的 6603 白字都不计数。compact event 上限由 12 提高到 32，避免多 sink 时截掉最早
  的 C/Q 锚点；离线验收器与 watcher 启动补审同步采用该契约。
- **当前离线回归通过，客户端仍待实机验证。** Windows Python 全回归为 672/672 OK；watcher 已用新
  验收器重启并把旧会话报告更正为 PASS/FAIL/FAIL/false。Lua 静态契约测试不能替代 Turtle WoW
  客户端编译与真实 Nampower 事件顺序，因此下一道门禁仍是一次 `/reload` 后用同一“BoC Brain”宏
  采集新的 schema-v4 0/12。
- **部署边界不变。** Candidate 继续 `activate=false`、`executed=false`，实际动作仍由现有 Cat2/专家
  路径执行，`deployment_allowed=false`。新的严格 causal 与 outcome 门禁同时通过，仅能让样本成为
  可审计的 behavior label 与即时 observed outcome；标量 reward、完整 transition 与训练资格仍需
  simulator seed/restore、共同反事实 horizon 和完整 next state 等后续门禁。这一步本身仍不证明候选
  优于 Cat/Contra。

# 2026-09-10 实施 checkpoint 6：schema-v4 实机 12/12 因果采集验收通过

本 checkpoint 取代 checkpoint 5 的“客户端仍待实机验证”状态；checkpoint 5 的 v3 负结果仍保留
为归因契约升级的审计记录。

- **v4 实机采集与传输已通过。** 最新会话
  `shadow-20260910T021630-530619569-Basin_of_Stars/_________` 在 Nampower CustomData 中完整结束为
  12/12；compact journal 与 manifest 从 72 增至 84 个唯一身份，非法行 0。12 条全部保持
  `candidateShadow.executed=false`，没有让候选接管动作。
- **causal state-action 与 typed immediate outcome 门禁同时通过。** 12/12 均有 exact decision-linked sink、
  completed expert trace、成功客户端 C1 回执和完整 v4 event token；因果歧义、重复物理事件与未解决
  overlap 均为 0。12/12 typed telemetry 与 terminal immediate outcome 都完整，正式报告为
  `transport=PASS`、`causal=PASS`、`outcome=PASS`。这里的 `outcome` 只表示动作后实际观测到的即时结果；
  数据没有预注册的标量 reward、active/candidate 反事实 reward 或完整 next state，不能把该 PASS 改写成
  reward、TD transition 或 offline-RL episode 已可用。
- **修复的是离线兼容遗漏，不需要重采。** 原始 12 条一度被 importer 的
  `contractVersion == 2` 旧门禁全部拒绝；验收器又把同一毫秒的相邻 queue callback 只按时间而非
  `causalOrdinal` 排序，并只接受旧的 `all_actions_terminal` 完成原因。导入器现显式兼容契约
  2/3/4、拒绝未知版本；v4 优先使用单调 causal ordinal，并接受因果完成原因
  `all_actions_terminal_causal`。重放现有原始文件即可恢复全部 12 条，Windows 全回归为 675/675。
- **覆盖边界仍需保留。** 本轮动作是旋风斩 7、英勇打击 3、血性狂暴 2，覆盖普通 GCD、off-GCD、
  立即 next-swing 与 queued next-swing；没有覆盖嗜血、白字、斩杀、猛击、顺劈、miss/failed/cancel
  或多目标，状态也只覆盖单目标、目标血量 51--100% 与怒气 0--59。它证明 v4 采集链和即时 observed
  outcome 归因可用，不是 scalar reward、full-policy 覆盖或候选优越性证据。journal ordinal 是完成/导出顺序；后续构造轨迹
  必须按 `capturedAt`/因果序号重排，不能把 JSONL 行号当环境时间。
- **部署边界仍不改变。** `deployment_allowed=false`。这 12 条可作为 behavior label 与实际动作的即时
  observed outcome，但还缺 simulator 的 canonical mid-encounter seed/restore、连续 command prefix、
  RNG 与 pending-event scheduler 状态、共同反事实 horizon、预注册标量 reward、完整 post-action state，
  也缺 capture-bound loadout/aura/proc/armor、sealed Cat2 capture、exact Lua replay 与 full-policy 覆盖。
  Candidate 仍为 inactive，Shadow 数据也不证明 candidate superiority；不能因为本次 smoke PASS 直接
  编译成 Cat2 live policy。

# 2026-09-10 实施 checkpoint 7：Cat2 接线、全量补充回放与超短 horizon 复核

本 checkpoint 延续 checkpoint 6 的严格因果样本，但纠正“观测结果等于 reward”的旧表述；历史
Cat/Contra 三策略 gate、其输入选择和结论均未被修改或重新解释。

- **12 条 v4 记录已进入受限 transition 数据层，而不是 offline-RL 训练集。** 数据按 `capturedAt` 与
  因果序号重排，实际动作分布为旋风斩 7、英勇打击 3、血性狂暴 2；behavior label 与动作后 typed
  immediate observed outcome 可用。它没有预注册标量 reward、active/candidate counterfactual reward、
  完整 next state 或 episode，因此 `td_transition_eligible=false`、`offline_rl_episode_eligible=false`、
  `deployment_allowed=false`。数据集 SHA 为
  `07627f1248cc79935149151d407c55483cd4ffc10366a3e5553800aac658fabe`。
- **当前部署 Cat2 已接入同一诊断链，但没有被冒充为 exact Lua 或独立 expert。** `BrainOfCat Shadow`
  SavedVariables/profile snapshot 的文件 SHA 为
  `e5c17c343a46f14565a413920e635e455ad161654fb3c9aab6d9db8efff8875a`；它固定 16 个直接 runtime
  dependency identity，但没有 transitive closure，且 capture 仍是 `CURRENT_UNSEALED_SOURCE_PROFILE`。
  严格 conformance 因每行都缺少 Cat2 决策所需的前置字段而为 0/12 `NOT_EVALUABLE`；明确列出八项
  假设的 positive-branch replay 为 12/12 PASS，但不能写成 full-policy/runtime conformance。seedability
  为 `EXACT=0`、`APPROX_ONLY=12`、`REJECT=0`；缺口包括 canonical mid-encounter seed/restore、连续
  command prefix、RNG/pending-event scheduler state、共同 counterfactual horizon、预注册 reward、完整
  post-action state 与 sealed Cat2 capture。
- **当前 Cat2 也已接入 expert-guided proposal 路径，但只作 provenance。** 更新后的 32 个 Cat2
  proposal rows 只有 1 个 distinct candidate，且已存在于 global union，exclusive candidate 为 0；它
  不提供 ranking weight 或独立 vote。对应 32 seeds × 13 candidates = 416 trial 的 scalar 也不是逐状态
  teacher transition，继续 `training_eligible=false`。报告 SHA 为
  `62131790fcd84e750f9e8bd80a8c58246e83355bfd57a38ef213afbff33655c0`。
- **content-addressed 四策略 supplemental full replay 已实际完成。** 输入锁固定 66 个文件 identity、
  392 个当前重建 canonical request、horizon 与 sampling weight；它只声称历史 metadata selection 精确
  重建，不声称这些 request bytes 等于 2026-09-01 未保存的历史 request bytes。input-lock SHA 为
  `60a77786b0e6e6fa73dbcb00e622a3a9e515d5b2ad14ebf2485173214d867ec7`。392 families ×
  16 matched seeds × 4 policies = 25,088/25,088 rollouts，四策略各 6,272，omission 与 incomplete
  horizon 均为 0。full SHA 为
  `0336e3183ade86f860cfbe21c57f026c078551b75123128f3fa392fb41571fcc`，receipt SHA 为
  `65129722218bf154922c2b5d7584b0f0b84ec21a8291d8dd3923c8e77be75e83`。
- **full 的 pooled 数字仅是冻结 simulator estimator 下的描述结果。** sampling+duration pooled DPS 为
  candidate 610.338909、Cat 586.167895、当前 source-derived Cat2 523.703164、Contra 464.059068。
  Cat2 相对 candidate/Cat 的加权差为 -86.635745/-62.464732，并在四个 target-count 档都更低；相对
  Contra 的 overall 为 +59.644096，但单目标是 -27.249363，只有 2+ 目标档为正，因此不能概括成
  “Cat2 优于 Contra”。Cat2 的 19,429 个 `source_api_noop_unknown_blocker_proxy` 与各策略终点 wait-cap
  使 `diagnostic_quality_passed=false`；这些结果不参与 expert vote，也不证明 exact Lua 或真实游戏优势。
- **超短 horizon 病理已定位并做了独立复算。** 392 个 family 中有 8 个 `<10 ms`、11 个 `<100 ms`；
  `<1000 ms` 仍是同一批 11 个，全部单目标，其中两个只有 1 ms。704 条四策略 matched short replay
  复现了 1 ms 的 `959579.37` paired 最大极值与 6 ms 的负向极值，证明 full 的 unweighted DPS 和
  paired mean/min/max 不能用于结论。排除 `<100 ms` 后的 pooled DPS 为 candidate 610.133782、Cat
  586.054828、Cat2 522.355382、Contra 463.534629，排序未变；Cat2 的剩余 margin 分别为
  -87.778400、-63.699446、+58.820752。
- **敏感性数值仍保留计算边界。** full 没有保留原始 additive numerator 或 rollout rows，补集 pooled
  值来自 reported binary64 mean 与确定 exposure denominator 的代数反算，再减去直接短跑的 sufficient
  statistics；产物明确写为 `DERIVED_FROM_REPORTED_AGGREGATE_FLOAT`、
  `exact_additive_subtraction=false` 并给出 binary64 error bound。补集 paired extrema 为
  `NOT_DERIVABLE_WITHOUT_RETAINED_FULL_ROWS`。敏感性 artifact SHA 为
  `b323067ee6b1db2b2417756c7339ef2158ecae5e253026bf6510611d9c4966e5`，receipt SHA 为
  `e3cb329dda3bb97ceebda79492c1ed6eea3d6d8cddbcb0123037d5fa7657b5b2`。
- **当前验收状态。** Windows 全回归为 759/759 PASS；full/receipt/input-lock/file bundle/request bundle
  全链复核一致，66 个锁定输入在敏感性短跑前后逐 SHA 无漂移。历史 gate 文件仍为原 SHA
  `d70b58829eabe2846af70a3b1cf219f610ec871dfdeb050d62b2fd1f6d08b0ba`。watcher 仍在运行且 stdout/
  stderr 为空。本 checkpoint 不需要新的游戏内采集或 `/reload`。
- **下一道工程门禁。** 先消除或可验证地分类 Cat2 的 unknown-blocker no-op proxy，并为 simulator 增加
  capture-bound loadout/aura/proc/armor、canonical mid-encounter seed/restore、RNG 与 pending-event
  state、完整 post-action state、共同 counterfactual horizon 与预注册标量 reward；随后才能形成真正
  可比较的 paired counterfactual transitions。sealed Cat2 capture、exact Cat/Cat2/Contra Lua replay、
  full-policy coverage 与真实 raid 配对验证仍未完成；在这些条件前，所有 training/voting/deployment/
  real-game-superiority gate 均保持 false，candidate 继续 inactive Shadow。

# 2026-09-10 实施 checkpoint 8：绝对 seed 复核、历史状态目录与装备/护甲负 canary

本 checkpoint 取代 checkpoint 7 的“当前状态”，但不覆盖、改名或重新解释 checkpoint 7、旧三策略
gate 及其冻结产物。旧数据继续用于重放其生成时的问题；新的绝对-seed 证据另起 input lock、artifact
和 receipt。

- **已纠正 simulator 的 seed 语义，并保留旧 binary。** 旧 bridge 在 `NewSim(seed)` 后又把同一个值
  作为 iteration offset 传给 `Reseed`，所以非零 reported seed 的实际 RNG seed 是
  `2 × reported_seed`。旧比较中的各策略仍共享同一实际随机流，因此旧 paired comparison 没有被该
  缺陷打散，但旧结果不能再称为 literal/absolute-seed provenance。旧 `o2obridge.exe` 保持 SHA
  `7055b9a44e8296a5888b1122a4193130e6b5c99e49f99101f3982d5d7ba26065`；修复后的
  `o2obridge.seedfix-v1.exe` SHA 为
  `3f455eada0cf962f10294cc0a0db1f5e698d9211cffe5a6b715028be6ed53a9d`。诊断报告/receipt SHA 为
  `fb4a0d0432073152bbc3bf430109473c63e6b9bda3f0216fa3befe0d12554450` /
  `6aeee2607b7f54f8fa0feeb448c3d4e9696286588a9d4ebf574891f7ea7a6a1a`；其中“新 full 尚未完成”的
  字段只是报告生成时状态，已被下面的完成产物取代。
- **绝对-seed 四策略 full 已另链完成。** 新 input lock SHA 为
  `c740facfd5c276227c07f308473ed7207edf622a586779a1fdc21096dd017442`，固定 66 个文件，file bundle
  `7694612f19461035918965512267e066d6ef9a107c98c26eb13b6d3b6d9aebb6`，request bundle
  `6ec213d5e700eda39fc8b279a83750270005ecbc0506a65072b8d033ab502c1a`。392 families × 16 literal seeds ×
  4 policies = 25,088/25,088，omission=0、incomplete horizon=0；full/receipt SHA 为
  `3d9696ebea2c6f4d8a17c5f241ae5edd5b87395b54f32fb91e60fb78baacc8e6` /
  `1cb52466855b53cdca2fe4c7f4184564dbf0b73863f02f615f66b9fcc9c5aa3d`。
- **absolute full 的排序只能作描述，且暴露了单目标反转。** 加权 DPS 为 candidate 597.735135、
  Cat 593.061237、当前 source-derived Cat2 538.181211、Contra 458.230568；candidate-Cat pooled 只剩
  +4.673897。单目标却是 Cat 571.343624 > candidate 556.436114，差 -14.907511；2 目标、3–4 目标、
  5+ 目标才仍是 candidate > Cat。新 full 内的 paired statistics 以 Cat2 为 focal，不是新的
  candidate-vs-Cat paired gate，所以不能据 pooled 均值声称“已经超过 Cat”。旧三策略 gate 自身仍是
  原 SHA `d70b58829eabe2846af70a3b1cf219f610ec871dfdeb050d62b2fd1f6d08b0ba`，其 simulator gate PASS 与
  `deployment_allowed=false` 均未修改；新 supplemental 的 false 只表示它不继承旧 gate。
- **超短时长和 no-op 都已有绝对-seed sidecar，但质量边界未被包装成通过。** 11 个 `<100 ms`
  family 的 704/704 重跑后，补集 pooled DPS 为 candidate 597.600213、Cat 592.925328、Cat2
  536.253110、Contra 457.066475；补集仍由 upstream binary64 aggregate 代数重建，
  `exact_additive_subtraction=false`，paired extrema 不可恢复。当前 short artifact/receipt SHA 为
  `81037e5b7556cbcd0de205ea2206fbaa8ba1116edcb0e9762d525c2c5e18ad0d` /
  `a43684fed915cac0ff785024747856faf240cc4f4dbfbc2a880e85cfc3ca31d6`，分析 module/test 已加入运行前后
  fail-closed 身份锁，source bundle 为
  `441343c61cb4fbae23df431485388f6baf1a0de415d4d16f5db2c1ca5c319514`；旧未锁自身代码的版本保留为
  superseded 文件。absolute full 的 20,348/20,348 个 Cat2 no-op 均可由 Whirlwind spell cooldown
  sufficient proxy 重现，unknown=0、violation=0；artifact/receipt SHA 为
  `424e12c7da29060e406e958455e40b3c51b12a8686f55e99206bf2b01798d6e8` /
  `65dc4a5db64b0e1f23d687fff9c52a77ab4b04a5ab81e2017175456edd43b343`。但全部仍使用固定 100 ms
  retry timing proxy，没有 exact Lua/client rejection code，因此 diagnostic quality 继续为 false。
- **65,979 个历史标定 capture 已变成严格同帧 state catalog。** 15 个 calibration JSONL 与 14 个
  summary 生成 65,979 行、65,979 个唯一 capture ID；没有 carry-forward/backward、nearest-row、
  cross-task 或 Shadow join/backfill。覆盖包括 AP 63,877、target GUID 64,891、equipment/talents/aura
  4,761、observed target armor 4,705、skills+spellbook 28；requested core 同帧交集 4,699，连 skills
  交集 11。另有 56 行只声明 armor source 但同帧无 target，明确标成 unavailable，不能算 observed。
  dataset/manifest/report SHA 为
  `54d3ac7d10ad354230e4b7c27a34889d56e344b52092d80b09579581ae63caf0` /
  `d24ccbe19d13b7edb3e61adc722e145222472c632ad19b3144d732d0d1699061` /
  `913033890562fe817533a850ca438d6806e00b86e72e9905d4c8b4b17a62ac53`。manifest 已给输入与输出明确
  `manifest_parent` 相对根，29 个输入和两个输出都能只凭 manifest 路径+SHA 定位。用途严格为
  `HISTORICAL_PRIOR_ONLY`，不制造 exact midstate、reward、TD transition、expert vote 或部署许可。
- **time-zero prefix reconstruction 已通过，但不是 snapshot/restore。** prefix artifact/receipt SHA 为
  `71dbbf56791dbbd9ff3d33f4f2acfd13ac964b2a04baa66e8a919660efd12d28` /
  `de13ee7f47cb98a57ba346f045d2362e21facde0d2ad6a7a5f38bd05a4e50caa`。queue/wait/advance/cancel、
  stance→Bloodrage→Bloodthirst→swing、三目标 set-target→Cleave queue→Whirlwind→queued MH swing 三条
  lane 上，18/18 fresh-process episode 完成，12/12 replay hash 一致，mismatch=0。PASS 只代表
  `REPLAY_FROM_TIME_ZERO / SIMULATED_PREFIX_ONLY`；accepted-but-not-active queue pending state 仍未导出，
  也没有 RNG/pending-event export、historical midstate seed、Shadow backfill 或 canonical restore。
- **capture-bound loadout × starting-armor canary 给出了可重复的负结果。** 预注册 12 个
  target-count×duration cell，排除但保留 11 个 `<100 ms` family；交叉两个同 capture 的两手武器装备束
  （21679/无附魔与 17076/1900）、4211/3761/2861/1961 四档起始护甲和四个策略。384 个 reference +
  384 个新 bridge process repeat 共 768 episode，384/384 canonical result hash 相等、mismatch=0、
  incomplete=0。plan/contract/artifact/receipt SHA 分别为
  `e56cf279a6dfddfdae763673c2af7411104b18925a4d83575e47bac37abff48b` /
  `e2336c0e85ef0496e7e246d198b9c172ec41f1818172fee2c77a9aa1f17fa423` /
  `c0768bc61c2ed3512e5b4a57c58180b12fffb7263f68af75ca4baea670801fa8` /
  `b33af65501dec5598741366303c6428c4bdeae3b498be60676fe053981b92903`。
- **canary 必须是 `FAIL_CLOSED`，其 DPS cell 不能排名。** reference 384 中 candidate/Cat2 omission=0，
  Cat 有 1,049 次 omission、涉及 47/96 episode；Contra 有 22,648 次、涉及 96/96 episode。Contra 的
  原因正是当前两手武器 source adapter 只声明覆盖 boss/training-dummy 分支，而抽到的 Chronicle cell
  没有该分类。Cat2 另有 344 次已分类 cooldown proxy。Bonereaver aura 在 177 个 episode、Crusader MH
  aura 在 133 个 episode 被观测，但两者随同一历史装备束一起变化，不能拆成各自因果效应；Kalimdor
  direct proc 也没有 bridge 直接事件流。repeat 完全复现同一缺口，所以两遍合计 omission=47,394。
  这证明环境/装备接线是确定的，同时也证明当前 expert adapter coverage 不足；不能删掉 omission 后
  宣称 candidate 在这些格子胜出。
- **复现入口已加保护而没有篡改旧 runner。** 新 `simulator_binary_contract_v1` 同时核验 legacy bridge、
  absolute-seed bridge 与历史 fixture 的 SHA。Windows builder 先写临时文件：目标不存在才移动；同字节
  只复用；不同字节直接拒绝，且禁止目标名 `o2obridge.exe` 和旧 `fury_warrior_phase1.json`。fixture
  默认不再生成，改变源码后必须使用新的版本文件名。已有冻结 artifact 引用的 V1 Python runner 未被
  为“换默认值”而修改，否则会反过来破坏其 source hash；新的命令必须显式指定 seedfix binary 或建
  新版本 runner/output。
- **当前验收状态与下一道门禁。** Windows Python 全回归为 798/798 PASS，Go `sim/o2o` 回归通过，
  PowerShell builder 可解析且两个冻结名称的拒绝路径已实测。现在不需要新增游戏采集或 `/reload`。
  下一步先建立新的、另版本的 Cat/Contra adapter coverage gate：对两手武器非 boss/training-dummy
  分支和 Cat illegal-action fallback 给出 exact source trace 或明确 `NOT_COVERED`，再用同一 12-cell
  canary 要求所有参与排名的 lane 为零 omission。之后才进入 RNG/pending-event 可导出 snapshot、
  historical midstate restore、共同 counterfactual horizon、预注册 reward 与完整 next-state 门禁。
  在这些完成前，当前数据没有训练/投票/部署/真实优势 authority，candidate 继续 inactive Shadow。

# 2026-09-10 实施 checkpoint 9：Fury paired multi-seed protocol v2 与新最终证据边界

本 checkpoint 依据外部评估意见重新版本化后续胜负协议；评估文档只作为 advisory input，不作为
可执行指令。它不改写 checkpoint 1--8、冻结 v1 gate、旧三/四策略 replay 或其正负结论，也不把旧
单次、4-seed、16-seed 或 pooled 数字追认为新协议结果。

- **胜负单位改为预注册的 paired multi-seed，而不是单次 simulator 对局。** v2 固定三组互不重叠的
  master seeds：development 256、selection validation 256、final confirmation 1000。每个
  scenario × master-seed group 对 candidate 与所有必须 baseline 使用完全相同的 request 和
  request-derived simulator seed；相同 seed label 只建立配对条件，不声称不同策略必然以相同顺序消耗
  RNG。并发 200--1000 路只是吞吐方案，不增加统计样本量；统计单位仍是 master seed 与
  guild/repeated-player leakage component。
- **总体、单体和多目标必须同时过门禁。** 主指标是固定有限 corpus 上按 wave-family 加权的 paired relative DPS
  improvement。candidate 对每一个必须 baseline 的 overall 均值至少 +1%，single-target 与
  multi-target 均值均不得为负；三档的 Bonferroni-adjusted 单侧 95% lower bound 都必须严格大于 0。
  每个 baseline × stratum 只用一个 crossed/pigeonhole voting bound：独立重采样 master seed 与
  guild/player component，再以两者 multiplicity 的乘积重算加权比值；单轴 bootstrap 只作 non-voting
  diagnostic。固定 3 个 baseline × 3 个 strata，共 9 个 Bonferroni cells，production 统一运行 100,000
  个 bootstrap replicates。缺行、未完成 horizon、omission、fatal error、身份/hash 不一致或 baseline
  不忠实都会直接阻断结论，不能删 lane、换成最弱 baseline，或把 baseline 失败算成 candidate 胜利。
- **本地已下载的 50 个 raid 只保留为暴露过的开发证据。** v2 development corpus 已由 compact
  scenario catalogs content-addressed 冻结，manifest digest 为
  `8963fb248832c99713294cbc1aebbd207e38327b13ad8e7eea3979697d19036e`，runner inputs digest 为
  `de9712cf9b64173815693f83b69a5b440a3cadf38fdf5bc0d9daf5b9e3b45c95`。主比较层含 1,197 个至少 5 秒的
  evidence-bounded family，其中单体 618、多目标 positive co-hit 579；另有 1,631 个 unknown-layout
  family 只进入 stacked/separated sensitivity，短波次只作累计伤害与 action-legality 诊断。50 个 raid
  已经影响过项目决策，即使以后做 27 个 guild/player component 的 grouped folds，也仍属于开发过程，
  不能重新命名成 untouched final holdout。
- **30 GB 左右的 raw/normalized 数据保留在 Windows 本地，不作为服务器输入。** compact capsule 将 50 个
  source bundle 压成 1,197 个 wave、3,269 个 target；每个 target 保留观察到的伤害/活动窗口、8,435 个
  armor-debuff transition，以及 health/base-armor、attackability、tactic-delay、classification 和
  stacked/separated layout 的显式假设分支。逐波、逐怪和 boss 模型可以据此估计血量预算、护甲、可攻击
  时段和站位，但不能把玩家可见伤害当作 exact UnitHealthMax，也不能仅凭无伤害区分 boss immunity 与
  战术停手；破甲、鲁莽诅咒、精灵火等必须作为时变减甲轨迹执行。compiler 在 Windows 上只把 raw CSV
  与 normalized JSONL 当作 opaque bytes 计算 SHA-256，不解析、不复制、不嵌入且不上传。嵌入 capsule 的
  50-entry source-instance provenance ledger SHA 为
  `490f008d7db97f0ecfd9cd1e995088e8b2bcda3a4f10fa23ca973fb96540b287`，逐实例绑定 source bundle、
  raw/normalized bytes、raw provenance、catalog 与 reconstruction feature。包含它后的 development
  corpus-binding SHA 为 `39e626520bafc4a6d3ee2442a4bd53eb0de08b91c610e7c944d304f62bf63e0a`。
- **当前 static capsule binding 只允许诊断，不能参与胜负。** 2,474,060-byte gzip 的 content/file SHA 为
  `ef04daec02d56ff1687122eefdaa5ca9af13f40321546550d89189ab1157ca86` /
  `4442e9bf6fa5e3968b8d8abcb0d70e76f25272113d823f3f1947286a68dec3de`。它已内容寻址完整 target context 和
  dynamic-semantics receipt，但 bridge 仍只执行 fixed observed horizon、全程可攻击、固定 base-armor
  sensitivity 且关闭 health termination；尚不能执行动态护甲/可攻击时段/战术延迟、player-conditioned
  team damage 或 endogenous TTK。因此 development binding 明确为 `comparison_eligible=false`，仅接受
  `DIAGNOSTIC_NONVOTING`，comparison plan 必须在启动 worker 前拒绝。该门禁核对 bridge 实际收到的
  request 与执行 receipt，不接受字符串自报：把同一 static request 改名为
  `EXACT_BOUND_VERSIONED_SCHEDULE` 仍会被拒绝；只有实现并验证 versioned schedule interpreter 及 bridge
  consumption 后才可能进入比较。
- **development、selection 和 final 的候选/证据冻结相互分离。** development batch 首先冻结完整 candidate
  registry（source/adapter/profile）；selection seeds 使用前冻结完整 shortlist、metric、rule、tie-break
  与一次性 nonce，随后只接受覆盖所有 shortlist candidate、3 baselines × 3 strata 的 typed analysis
  artifact，生成 content-addressed evidence bundle 和一次性 selection receipt。候选只有在该 receipt 被
  独立、out-of-band allowlist 信任的 external anchor 加时间戳后才算冻结。sealed selection 以后每次
  materialize/load/analyze 还必须由调用方逐候选提供物理 replay package，现场读取 shortlist-stage protocol、
  runner plan、全部 shard manifest 及其 rollout/full-policy artifact、persisted reduction 与 analysis，重新
  reduce 和计算 9-cell statistics，并要求与 sealed evidence bundle 全等；嵌入的 analysis 或自洽 receipt
  不能自行晋级。目前这些 artifact 均未生成。
- **最终确认只能使用冻结候选之后新到的 raid。** 当前合同固定取恰好 50 个不在旧 50-instance digest
  内、完整包含 Upper Tower 九个 boss 与 All Activity 的新实例，并覆盖至少 20 个 guild/player
  leakage components。Chronicle 当前 `recent` API 没有 server-side upload-time 上界，并按 `started_at DESC,
  instance_id DESC` 返回；因此在本地 cutoff 结束后必须保留到 `has_more=false` 的全部物理 response page，
  验证 provider 顺序，再按 `uploaded_at <= cutoff` 本地过滤并以 `uploaded_at`、instance ID 升序取最早 50 个，
  禁止按 leaderboard/DPS 挑样本。sealed final receipt 每次加载都必须重新读取该 physical capture；metadata、
  ranking 与 All Activity bytes 现场重算 SHA，九 boss coverage 交叉核对，guild/player component 从 metadata
  派生，不能接受调用者自报 record/hash。该 manifest 必须由 out-of-band
  `--final-discovery-capture-manifest` 提供，并在 materialize/load/analyze 重新回放；final-enabled protocol
  缺它即失败，development-only protocol 也不得提前消费它。最终 corpus identity 必须绑定这套逐实例 provenance。
  candidate 与协议必须在摄入第一条 final raid 前冻结，1000 final seeds 不得用于调参或 optional
  stopping。Chronicle external API 有助于未来增量自动化，但不是当前依赖：本地开发 corpus 已具备，
  未来 final 数据也允许通过手动或增量 local export 摄入。
- **Cat、已部署 Contra 与 Contra260817 都是必须 baseline，当前三个都被 fidelity gate 阻断，而不是
  被丢弃。** Cat 的实际 AddOns 目录与 100-member TOC closure 已固定，但还缺精确
  `MPWarriorFurySaved` profile 1、角色天赋/装备、可选扩展身份、ordered sink/client acceptance/server
  outcome trace 和完整 simulator adapter。已部署 Contra 的 v2 adapter 已改为强制输入真实
  health percent、`UnitHealthMax`、`UnitClassification` 与装备推导的 Brotherhood-set 状态，但现有
  corpus/runtime 尚未闭合这些输入、entry timing 与 full-policy fidelity。Contra260817 即
  `Contra_new` 已固定源码身份，但 TOC 引用了两个缺失 Lua，另有两个空 Lua；还缺实际 ContraDB、
  load proof、ordered runtime trace 和完整适配器。任一 baseline 未闭合，v2 都不能宣布胜利。当前 readiness
  receipt 只属于 `SELF_REPORTED_DIGEST_INDEX/NONPROMOTING`：production 不允许它把任一 baseline 标成
  comparison-ready；单元测试专用通道仍永久 non-promoting、禁止 dispatch/胜利结论。
- **Cat2 2026-09-10 即 `Cat2_new` 的角色是候选生成与最终动作执行能力，不是第四个独立 expert
  baseline。** 提取源码树、Warrior capability manifest 与 `cat2_action_plan/v1` 已固定 traversal 和
  ordered multi-sink 语义；当前仍是 `PLAN_ONLY_NOT_DISTILLED`，没有已部署 profile、exact Lua runtime
  或独立 vote。后续蒸馏也必须继续区分 intent、sink attempt、client acceptance、server GO/result，
  不能把 card return true 或一次宏按键当成动作成功。
- **v2 的 runner 与统计器按 content-addressed 完整笛卡尔积接线。** 每行固定 protocol、corpus、
  source-instance provenance、scenario/catalog/source、scenario-model/target-context、`plan_intent`、request、
  policy source、bridge、master/simulator seed、`contract_complete`、end state 与 row hash；
  reducer 只接受完整 phase × instance × scenario × seed × policy 覆盖。每个 worker 独占一个 bridge，
  resume 冲突或不同内容的重复 key 必须拒绝。该接线只把未来结果变得可审计，不代表 production
  executor、baseline 或 candidate 已经准备完成。
- **六台 CPU 节点尚未 dispatch。** `node001`--`node006` 与用户报告的 1,152 logical cores 只记录为
  潜在容量。真正提交前必须构建并固定 Linux bridge，证明其 absolute-seed、request、动作/结束状态与
  当前固定 Windows bridge 等价，再从每节点 32 worker pilot 测内存和吞吐，之后才能决定是否扩到
  更高并发。30 GB 左右 raw/normalized offline corpus 固定留在 Windows；远端只允许接收 source-only
  repo、content-addressed Linux bridge、protocol/locked manifests，以及通过 executable dynamic-semantics
  gate 的 compact scenario/target/debuff/attackability/tactic artifact。当前 static binding 即便传输也只能
  作 diagnostic，不能作为 comparison input。
- **当前状态严格是“协议/开发 corpus/plan 已准备，实验未开始”。** v2 protocol 仍为
  `DRAFT_BLOCKED_ON_REQUIRED_BASELINE_CLOSURE_AND_FUTURE_FINAL_CORPUS`；selection folds 未冻结，
  development registry/selection shortlist/typed evidence/external anchor/candidate 均未冻结，三个必须
  baseline 仍是 0/3 comparison-ready，future final corpus 尚不存在，HPC 也未派发。没有完成
  256/256/1000 multi-seed 运行，没有新的 simulator gate PASS，更没有优于 Cat/Contra、训练可用、
  Cat2 live deployment 或真实 WoW DPS superiority 的主张。下一步先闭合三个 baseline 的 exact
  profile/full-policy fidelity 和 production runner，再冻结 selection protocol/candidate；最后才允许
  摄入新 raid 并执行一次不可回看的 1000-seed final confirmation。

# 2026-09-11 实施 checkpoint 10：六节点 HPC 基础设施 bootstrap 与零实验边界

本 checkpoint 只取代 checkpoint 9 中“六台 CPU 节点尚未实际探测、Linux bridge 尚未远端验证”的
基础设施状态，不改写其 paired multi-seed 协议、baseline fidelity 缺口、selection/final 冻结顺序或
任何统计门禁。环境 READY 只表示可安全进入后续 pilot 准备，不表示 baseline/candidate 已可比较，
也不表示训练或胜负实验已经开始。

- **正确远端入口已经固化为 WSL 控制与 scheduler 双跳 transport，而不是裸 `ssh nodeNNN`。** Windows
  侧由 Ubuntu-22.04 WSL 承担控制；`jtl110gpu2` 只作 staging/control plane，计算节点则优先复用现有
  scheduler 的 node inventory 和 route selection，经已配置的 `jtl110gpu`/`jtl110gpu2` 跳板别名再进入
  node-specific 内部 SSH。仓库 site example 只保存别名、节点逻辑名与用户目录相对路径，不保存地址、
  用户名、私钥、口令或 ProxyCommand；真实 topology/credential 继续由外部 scheduler transport 管理。
  裸 DNS、普通 `ProxyJump` 和跳板内直接解析 `node001`--`node006` 并不是本环境的有效入口。
- **`node001`--`node006` 已逐台实际探测为 6/6 READY。** 每台为 x86-64 CentOS 7 / Linux 3.10，
  96 个物理核、192 个逻辑核和约 188 GiB RAM；合计 576 个物理核、1,152 个逻辑核。六台对工作目录
  报告同一共享 NFS device identity，`sha256sum`、`base64`、`rsync` 与 `tar` 均可用。节点系统 PATH
  没有 `python3`，但共享环境中的 Python 3.10.14 已在六台逐一执行通过；控制面 `jtl110gpu2` 使用
  Python 3.12.3。静态 bridge 本身不依赖节点 Python 或远端 Go，不能因共享 Python 可用而扩大其
  执行声明。
- **content-addressed Linux bridge 已实际安装并跨六节点执行验证。** 本地先验证它是无 `PT_INTERP`
  的静态 ELF64/x86-64 文件，再把 SHA-256
  `b5b3e4123feba0f3eea55ed147b7edb04b81d7d35d27b65c3e407601ed64d187` 的 17,604,743-byte bridge
  写入共享用户目录的 `releases/bridge/<sha256>/`；只有远端 SHA 校验通过才用临时 symlink 加原子
  `mv` 更新 `current-bridge`。`node001`--`node006` 各自重新核验相同 SHA、ELF machine 62，并真实启动
  bridge 输入一条 `{"command":"close"}` JSONL；6/6 均以 rc=0 返回
  `{"ok":true,"command":"close"}`。这证明该二进制能在六台当前节点启动并完成最小协议闭环，不证明
  full-policy、长时间稳定性、吞吐、内存上限或 Windows/HPC 科学等价。
- **环境脚本默认 dry-run、失败关闭且把控制面/共享 release/逐节点 health 分开记账。** 第一次 apply
  在错误的 rsync home 展开处产生 `BRIDGE_COPY_FAILED`，没有安装 release 或更新 current；该次随机
  incoming 在核对唯一文件 SHA 后以精确 `rm` 文件加 `rmdir` 目录清理。修复为先由 scheduler 在计算
  节点解析并严格验证真实 home，再向绝对共享路径传输；第二次 apply 为
  `ENVIRONMENT_READY_NO_EXPERIMENT`。成功 receipt 位于本地忽略目录
  `.hpc-local/receipts/hpc-environment-20260910T180426Z-7c7e824df8413ec5.json`，文件 SHA-256 为
  `6588480271a742c34aea37c7b287c5d3fe8e8431ea9acc23428896f7bd7d390f`；它明确记录
  `scheduler_task_submitted=false`、`scientific_experiment_started=false`。专项单元测试为 9/9 PASS，
  local site config 与 receipts 均由 `.gitignore` 排除。
- **约 30 GB raw/normalized Chronicle 数据继续只驻留 Windows。** HPC transfer allowlist 硬限制为恰好
  四个角色：最终 protocol、content-addressed static bridge、compact scenario capsule 与 compact
  execution binding；单文件和整包还有紧凑尺寸上限，其他路径、symlink、raw CSV、normalized JSONL
  均在 SSH 前拒绝。四件套 control-plane release 必须等当前 protocol/capsule/binding 的最终 SHA 全部
  冻结后再 materialize，并以 SHA256SUMS、content-addressed release 目录和原子 `current` 指针安装；
  本 checkpoint 没有为即将变化的 protocol 提前制造 release。当前 static binding 即使随后传输，
  在 dynamic-semantics gate 通过前仍只是 diagnostic non-voting input。
- **当前科学状态仍是 0 个作业、0 次实验、baseline readiness 0/3。** 六节点没有收到 scheduler task，
  32 workers/node 只保留为后续 pilot 起点，尚未测量内存或吞吐，也未扩展到更高并发。Cat、已部署
  Contra 与 Contra260817 三个必须 baseline 仍全部缺少可晋级的 exact profile/full-policy fidelity，
  candidate/selection/final 也未冻结。因此不能把 576/1,152 核的可访问性、6/6 bridge smoke 或环境
  receipt 写成 multi-seed evaluation 已运行，更不能宣称 candidate/Cat2 已优于任何 baseline、可训练、
  可部署或在真实 WoW 中具有 DPS 优势。下一步仍先闭合三个 baseline 与 executable dynamic semantics，
  再冻结完整四件套并做 32 workers/node 的非胜负吞吐 pilot；只有这些前置门禁通过后才允许正式 dispatch。

# 2026-09-11 设计 checkpoint 11：团队击杀时钟与历史玩家策略基线

本 checkpoint 吸收新的场景要求：副本小怪的存活时间由整个团队共同决定，不能把数万至十几万的
目标交给一个被测战士单刷，也不能继续把固定木桩时长当成会随策略改变的真实 TTK。它扩展场景和
baseline 契约，但尚未把历史玩家策略声明为 comparison-ready，也不改写 checkpoint 10 的零实验状态。

- **Chronicle live External API 已在 2026-09-11 实测上线。** 开发者页公开的 OpenAPI 现在包含个人
  `/leaderboards`、支持 `upload_after` 的 `/raidlogs/recent`、实例 metadata、逐实例
  `ranking-records` 与 gzip/protobuf event-stream 路由；`upload_after` 和 Upper Tower of Karazhan
  leaderboard 均已返回真实数据。event stream 可提供 damage、spell_go、spell_start、spell_fail、
  aura、resource_change、slain、unit_classification、combatant_info、raid_group 等逐事件证据；跨 stream
  的同 timestamp 顺序用 `EventMeta.index` 固定。API 原始响应、OpenAPI 快照、请求参数、分页顺序、
  HTTP/rate-limit 状态与 byte SHA 必须先本地物理留存，之后才允许生成 compact sidecar。网页榜单或
  单次解析后的对象不能替代这些可重放输入。
- **新增 per-wave、per-target、per-player 的团队轨迹 sidecar。** 每一波保留完整目标集合、观测死亡
  anchor、逐目标 incoming damage、逐玩家和其 owner-linked pet/totem 的 damage/action 时间线、职业、
  天赋树、装备、guild 与事件来源。对任一被替换的战士槽位 `p`，背景伤害必须按
  `raid damage - p - owned units(p)` 重新形成，而不是使用把该战士自己也包含在内的总 DPS。所有策略
  在同一个 roster、同一个背景轨迹 draw 和同一个目标假设上配对；背景团队事件也属于 seed/accounting
  身份，worker 并发不能制造额外样本。
- **目标死亡成为环境事件。** candidate/Cat/Contra/Contra260817/历史玩家策略造成的伤害与同一 draw
  的背景团队伤害共同推进每只目标；达到该分支的 health budget 后立即移除目标，取消其后已排定但
  尚未发生的命中，并按预注册的 retarget 模型处理仍存活玩家。这样 AoE/顺劈有效目标数、斩杀窗口、
  怒气、下一波开始时间与跨波 cooldown 都能随策略改变。当前 kill-budget 仍不是精确 max health，
  因此 health、团队反应和 retarget 都必须是显式 hypothesis family；固定历史窗口 replay 继续保留为
  control，但不能支持“改变清怪速度”的结论。
- **团队模型先保留真实 actor，再决定是否聚合。** 第一版用 leave-one-player-out 的完整历史事件轨迹
  bootstrap，按整个 player-wave/raid component 重采样，以保留爆发同步、目标选择和职业间相关性；
  缺少 actor/owner 归属时才进入单列的 aggregate/unattributed 分支。后续生成模型应分别拟合每个队员的
  prefix-causal action/target/damage process，而不是只拟合一个恒定 raid DPS。实时 Brain 只能用当前
  及过去事件形成 rolling team-DPS/TTK 估计，禁止把历史真实死亡时间或未来队友动作作为当前决策特征。
- **增加历史战士行为策略这一独立 baseline lane。** 它不能只是回放排行榜的一次实现值；应按玩家、
  公会/重复 roster component 和 raid instance 分组切分，用多个历史 run 拟合只读当前状态的完整动作与
  target policy，再在未参与拟合的场景上运行同一 simulator。原始 exact trace 只作为 descriptive/oracle
  diagnostic；可投票 baseline 必须能在新 seed 下闭环地产生动作、通过 legality/acceptance/result 与
  full-policy fidelity gate。最终协议冻结前将 required baseline family 从当前三条扩展为四条；在该
  lane 仍未实现时仍报告 0/3，而不能只增加一个字符串后误报 0/4 已就绪。
- **Fury 与 Arms 不混同。** 托尼牛和桃姬儿当前高榜记录均为 Arms；它们可作为 Arms 专用策略、共同
  动作子空间和 target/短 TTK 决策的 cross-spec negative control，不能冒充 Fury voting baseline。
  Fury 主比较仍需由合格 Fury 玩家样本建立。榜单最好一次还包含特定装备、团队、战术和 RNG，必须
  通过 character history 扩展为同玩家多次 run，并在报告中与 best-run discovery 分开。
- **36 码旧 bug 使用外部已知的污染分层，不从 Chronicle 猜距离。** 经后续第一手信息纠正，bug 于
  2026-09-03 上午修复，9 月 3 日晚间 raid 已干净。判定仍只用 `guild=南北` + raid `started_at`：小于
  `2026-09-03T00:00:00+08:00` 为 suspect；位于
  `[2026-09-03T00:00:00+08:00, 2026-09-03T12:00:00+08:00)` 为 boundary uncertain/nontraining；大于等于
  `2026-09-03T12:00:00+08:00` 才是 post-fix clean。12:00 是对“上午修复”的保守 safe floor，不宣称是
  精确修补时刻。其他 guild 为 `NO_KNOWN_RULE_MATCH`，缺 guild/time
  为 `UNKNOWN_NONVOTING`。桃姬儿、围观群众三爷只是已知用过该 bug 的例子，不是按名字放行/封禁的
  规则；即使大部分玩家可能不知道该 bug，也不改变 raid-level provenance。判定不用 `uploaded_at`，
  并永久保存 rule version、timezone、guild/time evidence 与来源。2026-09-02 的实例不能作为 post-fix
  样本；Chronicle 的 All Activity 没有精确 range/position，命中记录也不能反推 5 码或 36 码。
- **数据仍先在 Windows 本地压缩。** 约 30 GB normalized/raw 只在本机按 instance 流式扫描，生成带
  source byte hash 的 team-trajectory/player-policy compact artifacts；远端只接收冻结且通过 schema、
  content-address 和动态语义门禁的紧凑产物。下一实现顺序为：可重放 API capture -> actor/owner 与
  leave-one-out team trajectory -> 动态 background damage/death/retarget bridge -> spec-separated
  historical policy -> 把四条 baseline 和 12 个 baseline/stratum cells 冻结进新的 paired multi-seed
  协议；在此之前不运行胜负 batch，也不宣称优于历史高手。

# 2026-09-11 实施 checkpoint 12：old50 团队轨迹、背景 bootstrap 与 External v2

本 checkpoint 将 checkpoint 11 中已经真正落盘并通过结构/内容地址检查的部分更新为“已完成”，但不
扩大其科学结论。结构验证通过不等于 fidelity、runtime 或 comparison gate 通过；checkpoint 10--11 的
零实验边界、三个既有 baseline 门禁和 future final corpus 要求继续有效。

- **old50 `chronicle_team_wave_timeline/v1` 的 v1.2 实现已经稳定完成。** 50 个 raid 被逐 instance 编译为
  1,197 个 wave、2,566,481 个严格排序事件。canonical prefix damage 只取可解析的 numeric `DMG`；
  `DEAD` 只作终止/死亡 marker，即使旧行带 numeric value 也只留在 exact/diagnostic trace，不能再次计入
  学习 damage lane。`CLASS`、owner/controller 归属只使用当前事件 order 之前或同 order 的显式证据，
  `future_classification_backfill_count=0`，不以后见到的分类回填过去。
- **`chronicle_team_wave_model/v1` v1.2 已真实完成并核验。** 50/50 partitions 均存在且 size/SHA 闭合，
  总压缩字节为 626,513,772；生成 39,015 个 player-wave episode，其中 Fury 885、Arms 571，exact
  trace 与 prefix transition 均为 2,566,481。manifest content SHA-256 为
  `c5a1dcd39aea40ebe1cd11bbed37fe6aa489394b7d2b259c9c3566d70ae2dc25`，manifest 文件 SHA-256 为
  `ae4adfe7acf5a663216cd07b7cca136230a2a4dc68419d66d54999e21cbfe195`。
- **leave-one-player-out 的语义已固定为 direct + owned 一起剔除。** 每个 focal player 的背景轨迹同时
  删除其 `DIRECT_PLAYER` 和显式 `OWNED_ENTITY` damage；不能归属的事件保留为独立 `UNATTRIBUTED`
  分支，不猜给任一玩家。原始 exact historical trace 永久是 `DESCRIPTIVE_NONVOTING`，最终 wave 总量、
  真实 death clock 和当前 label/outcome 不进入严格 prefix 决策特征。
- **南北 36 码污染按 raid `started_at`，绝不按玩家名。** 经后续第一手信息纠正：小于
  `2026-09-03T00:00:00+08:00` 的南北 raid 是 `SUSPECT_36YD_RANGE_BUG`；9 月 3 日 00:00 至 12:00
  （左闭右开，`+08:00`）为 boundary uncertain/nontraining；大于等于 12:00 是 post-fix clean。12:00
  只是“上午修复”的保守 safe floor，不是精确 patch timestamp。其他 guild/大多数其他战士不会因名字被这条 rule
  污染，进入 `NO_KNOWN_RULE_MATCH` 时也只表示“该已知规则未命中”，不是泛化的 verified clean；
  guild/time 缺失仍是 `UNKNOWN_NONVOTING`。已知人物只作 provenance 例子，不参与分类。
- **External API 的 no-auth 增量 capture -> normalizer -> admission 已形成可重放链。** client 不发送
  Authorization/Cookie/API key，按 `uploaded_at` watermark 做 inclusive-boundary 去重；raw objects、
  normalizer manifest 和 admission manifest 都先验 size/SHA 并 manifest-last。官方 Chronicle
  `UnitClassification` 语义已固定为 temporal ordinal unit type/affiliation，而不是 bit flags；owner 与
  controller 只按官方时间语义和 exact full GUID 解析，metadata roster 不能覆盖当时 affiliation。
- **2026-09-02 的南北 raid 曾被旧 cutoff 误标 clean，现已撤销资格。** instance
  `a26a041a-6b7a-4c26-a1cd-5464e59dee7c` 的 315,699 normalized rows 与 50 encounters 仍是 raw
  reconstruction 事实；但旧 admission 的 `POSTFIX_KNOWN_CLEAN` 标签，以及由它生成的 52-wave External
  v2 artifact（content SHA-256
  `331d83fdf6e4f5a5c1e886ddef72fea9f50c6beeb8ff226b3996d191861e6992`，文件 SHA-256
  `6d8e956c29d679ddf36613b253f125bd085029cf278ef53bca88471498ab7085`）均因 cutoff 纠正而失去
  eligibility/training 资格，必须按新规则重建。旧 artifact 只为审计保留，不能投票。
- **历史战士策略已有稳定 model/evaluation，但负结果必须保留。** content-addressed model
  `b859daa30cd78c817db9208311ba411ac58e5a44bab35fca4f6e52f171b920ed` 与 evaluation
  `80d9ed74c7e3f219664dbb944344d6df82e13e640d08bb9abc6de31b3edf102b` 均已生成并通过结构 validator；
  但 4 个 split component 中只有 1 个合格，Fury gate 为 `INTERNAL_HELDOUT_FIDELITY_FAIL`，runtime
  admission 也未验证。因此它仍是 `NOT_COMPARISON_READY`，不能成为第四条 voting baseline。
- **团队背景 bootstrap 也已在 manifest-last 后生成并结构验证完成。** 当前稳定产物包含 1,197 个
  whole-wave blocks、4 个 leakage components、579 个 training-eligible blocks 和 0 个 voting blocks；
  manifest content SHA-256 为
  `77b3a7780ae57e461a7ed61193c3d211c1941f892f2833313178ca18f3128929`，文件 SHA-256 为
  `33602c36ae0fc95f07af25553370b4de47c225a55d6c603d8ac0d70e4e3f6172`。其角色仍是
  `BOOTSTRAP_TRAINING_DIAGNOSTIC_NONVOTING`；learned team response、learned retarget 和 dynamic
  simulator bridge admission 均不存在，不能把历史时钟直接当成策略改变后的环境反应。
- **readiness 仍为 0/3，且没有新的胜负证据。** 本 checkpoint 没有执行 simulator-based candidate
  training、baseline comparison 或 superiority evaluation，也没有主张超过 Cat/Contra/Contra260817、
  历史高手或真实 WoW DPS。历史 baseline 必须同时通过 held-out fidelity 与 simulator runtime admission
  才能投票；团队背景还必须补上可学习反应/retarget 与动态 bridge。完成这些门禁前不得 dispatch 正式
  multi-seed comparison，更不能把结构 PASS 或 local artifact generation 写成科学验证通过。

# 2026-09-11 实施 checkpoint 13：人物/DPS 本地迁移与污染规则重建完成

本 checkpoint 只把 character history、instance inventory 与 exact DPS index 从“等待重建”更新为已经
完成严格审计的 current-contract 产物。它不覆盖 checkpoint 12 的历史策略负结果，也不声称下游
External timeline/team-wave model 的重型重建已经完成；这些 derived artifact 仍是 pending/superseded，
不能用于训练、投票、策略比较、部署或 superiority 结论。

- **人物全历史 DPS 仍是多接口 exact-GUID join，不是单一 person-all-DPS endpoint。** 无认证的官方
  External API 先分页读取 character instances，以其中真实 UUID 请求逐 instance `ranking-records`，再
  只按 exact player GUID 连接。character performance percentile 不是 DPS，玩家名和 leaderboard 零 UUID
  都不能替代身份连接。recent 的准确参数仍为 `upload_after`，不存在本管线使用的 `uploaded_after`。
- **36 码规则已按第一手信息版本化并落实到 raid `started_at`。** 托尼牛确认 bug 于 2026-09-03 上午
  修复且当日晚间 raid 干净。`guild=南北` 且小于 `2026-09-03T00:00:00+08:00` 为
  `SUSPECT_36YD_RANGE_BUG`；半开区间
  `[2026-09-03T00:00:00+08:00, 2026-09-03T12:00:00+08:00)` 为
  `RANGE_BUG_BOUNDARY_UNCERTAIN_NONVOTING`；大于等于 12:00 才是 `POSTFIX_KNOWN_CLEAN`。12:00 只是
  对“上午修复”的保守 safe floor，不宣称精确 patch 时刻。桃姬儿、围观群众三爷只是 provenance 例子，
  不是姓名黑白名单。
- **迁移完全复用本地物理证据，未重新请求 Chronicle。** 7 个 legacy raw-ingest manifest 通过 verified
  raw-object replay 迁移到 current parser contract，network request 为 0；2 个 character-history manifest
  也迁移到 current contract，且没有复制 immutable raw response object。unsupported legacy manifest
  `f45eddaf3a85a5183ab4fc8f87c7d944de3f44d7bee75a3429a5b0f5f1114e0` 被 fail-closed 拒绝，没有静默
  收养。293 人权威 history content SHA-256 为
  `ce85de50671caf1739216f5d91248a2fd73bd2fc0174ee551faef3adc4d89a31`；托尼牛/桃姬儿两人 current
  history 为 `a70cabd299c21d69a61dde629b653bf03d0d2ed5d4d2de4b0582e6bc80019426`。
- **此前两批网络抓取的物理对象已无损接入 current contract。** 55-instance ranking gap batch 的 110 个
  GET 仍对应 55 个 metadata + 55 个 ranking object，且没有请求 event；legacy manifest
  `be4e97e745aa2184eeaecf1b20276dac851327f122ae2654aa1baed08a444b13` 本地 replay 为 current manifest
  `94cbf63b6176783d964db7a205bfa19be29ddc8153a2fb420c9884078b59edfd`。36-instance stream batch 保留
  36 个 metadata 与 684/684 个 `AVAILABLE` typed stream，没有 404；legacy manifest
  `d5e2a786ce6e08a6998beb9d0de1d58ecf6035b95bb55b8768e978a84e5b6504` 本地 replay 为 current manifest
  `2c06855e541842384fef01b47b77bad54ed85792300066030de33f068b89666c`。当前全部 68 个 training-candidate
  unique raid 的 required/action streams 都完整；这里不宣称 nontraining stream 也全部补齐。
- **current inventory v1.4 已严格重放闭合。** 710 条 UTK character-instance membership 对应 105 个
  唯一 raid，`missing_instance_count=0`，ranking 和 training-eligible stream 的 fetch gap 均为 0。manifest
  content SHA-256 为
  `c5c2b690adcd0ebc6bc49c49ceac68236e0ef55b6a3ab59b6bc35c763a5d7a8a`；物理文件大小 5,829,968 bytes，
  file SHA-256 为
  `fbde28eb91d4128570bf9ab8612589963a2b788051613e8deb84852da9b653f0`。
- **新污染计数与训练候选范围已经确定。** membership 层分别为：`NO_KNOWN_RULE_MATCH=438`、
  `POSTFIX_KNOWN_CLEAN=28`、`SUSPECT_36YD_RANGE_BUG=63`、`UNKNOWN_NONVOTING=181`、boundary uncertain=0；
  unique-raid 层依次为 65/3/8/29/0。inventory 阶段的 training candidate 为 466 memberships、68 unique
  raids。2026-09-02 instance `a26a041a-6b7a-4c26-a1cd-5464e59dee7c` 的 12 条 membership 已全部翻转为
  suspect；2026-09-03 instance `1d67b220-cb60-49f9-9ab3-ab3c12439510` 的本地 started time 为
  20:48:06，继续 clean。
- **exact DPS index 在新资格标签下完成严格源重放。** 总计仍为 6,629 exact ranking rows、707 exact
  memberships 与 3 条 endpoint-captured exact-GUID-absent censored membership；后者对应 `大吉爸`、
  `傲笑紅尘`、`瞎还听不着`，绝不写成 0 DPS，也不以 performance parse 替代。707 条 exact membership
  中 463 条 training-eligible，244 条只保留为 descriptive nontraining evidence。manifest content SHA-256
  为 `4e506cbba15d51809fad8636a9b440ee14497b874b8c79665ba74e69d749ee9e`；5,085-byte 物理 manifest 的
  file SHA-256 为
  `ce8a07f9e0e028a0d1538676618d046ee04e00f14c4168c84a000bc194049822`。393,157-byte zstd partition 的
  compressed SHA-256 为
  `2ec582030dfe9fc870036db3a7c95325613b61b4adb18a14fd716652c029d055`；解压后 4,497,103 logical bytes，
  logical SHA-256 为
  `cd88a132239fc08d57fc68657114f9499f0f611cb72ad9ac4df02c2dbaeadaf5`。最终状态为
  `PASS_STRICT_HASH_AND_SOURCE_REPLAY`。
- **两名 Arms 参考玩家的数据量保留，但资格随 raid 改变。** 托尼牛仍为 5 个 UTK raid/50 条 exact
  ranking record，桃姬儿仍为 4 个 UTK raid/40 条 exact record；两人的 9 月 2 日共同 raid 现为 suspect，
  9 月 9 日共同 raid 为 clean。以 `upload_after=2026-09-10T15:03:37.108769Z` 查询 recent 并进行
  inclusive-boundary 去重后，仍没有 cursor 之后严格更新的 UTK instance。
- **旧产物不可删除，但已明确 superseded。** 旧 September-1-cutoff inventory
  `b4758e0a3f40969ae8715f0fae17ecafd9a936735b3d4b26ddd54ee924928d18`、旧 DPS manifest
  `55b54d194558ad15c66620f711a1df764e12caf8cc5df1be7b394dd1d52dd8cd` 及其 logical partition
  `cd233dde638f04e46b921726de2e42862edab876558b4b04b340555530d89f01` 只保留为 immutable audit
  provenance，current consumer 必须拒绝。旧 Sep2 External timeline/model 衍生物同样继续 superseded，
  必须等待自己的 current-contract 重型 rebuild 与 strict validation；本 checkpoint 没有偷换成已完成。
- **科学边界没有因迁移 PASS 而扩大。** `PASS_STRICT_HASH_AND_SOURCE_REPLAY` 只说明 identity、hash、源
  inventory 和 partition rows 可重复闭合，不说明 historical-policy fidelity、dynamic team response、
  baseline comparison 或 real-WoW superiority。当前仍没有新训练、胜负 batch 或部署授权。
- **dynamic-v4 HPC 结果仍仅是基础设施证据。** 隔离的 Linux bridge 已在 `node001`--`node006` 完成
  6/6 real dynamic smoke，并完成每节点 32 workers、合计 192/192 exit-zero 且 schema-validated 的有界
  round-trip pilot。receipt 为
  `52d97a0517bd79dd173c36a54b6dae5a3b31903969f331676a059c4c2e0bc843`，明确记录
  `offline_data_uploaded=false`、`training_started=false`、`policy_comparison_started=false`、
  `scientific_experiment_started=false`。它不是 1,152-core 科学运行，也没有产生 policy result。current
  External ingest/history/sync/inventory/DPS-index 聚焦测试为 67/67 PASS。

# 2026-09-11 实施 checkpoint 14：raw union/cohort 冻结与 full External V2 重建入口

本 checkpoint 在 checkpoint 13 的 current inventory/exact DPS index 之上，增加确定性的 raw-manifest
union 与 cohort binding；不改写 checkpoint 13 的污染规则，也不把数据选择闭合误写成训练、策略比较或
superiority 已通过。

- **union/cohort 工具已经落盘并在本地 current evidence 上运行。**
  `o2o_dps.chronicle_external_api_manifest_union_v1` 只接收能够离线 fixed-point replay 的 current raw
  manifest，先发布 immutable raw union，再发布独立 content-addressed cohort receipt；inventory 仍是
  training cohort 的唯一 authority，raw contamination label 不能自行扩大 training 集合。构建与审计的
  network request 均为 0。
- **84/68/16 已冻结为三个互斥用途。** 两个 current source raw manifest 合并后为 84 个 distinct
  instance、0 个 duplicate instance row；全部 84 个保留为 descriptive evidence，其中 68 个是
  training-candidate，另外 16 个只允许 descriptive nontraining。1,042,820-byte raw union 的 file/content
  SHA-256 为 `fcd5388de131ac0cd784b23cb31bc565e3368cdc150129338fc5fbc16a645f99`；独立 cohort
  receipt 的 content SHA-256 为
  `06ae246713a0e6976302ec8e9ae6709b605ad7b8f1a2db5ae982f9b088bcdc0d`。
- **68-instance training mask 与 exact DPS 证据精确绑定。** 其中共有 466 条 candidate membership：
  463 条 exact training-eligible membership、3 条 endpoint 已捕获但 exact GUID 缺失的 censored
  membership，以及 4,237 条 selected exact DPS row。censored 三条仍不得写成 0 DPS，也不得用
  performance percentile 代替。
- **`3febcdb7-4503-4815-a73b-8af7024f2b89` 明确保留但不进入训练。** 它存在于 84-instance raw
  union，却不在 bound inventory，因此 fail-closed 理由为
  `ABSENT_FROM_BOUND_INVENTORY_DEFAULT_DESCRIPTIVE_NONTRAINING`；它已有的旧 core/timeline/model
  重型衍生物不能反向覆盖 current cohort mask。
- **9 月 3 日的保守边界不变。** 南北 raid 按 `started_at` 分类：9 月 3 日 00:00 前为 suspect，当日
  `[00:00, 12:00)` 为 boundary-uncertain/nonvoting，12:00 后为 clean。该规则落实“上午修复、晚间
  raid 干净”的第一手信息，同时不虚构精确 patch 时间。
- **strict audit 已完成。** receipt 对两个 source manifest、raw union、bound inventory、exact DPS
  index、cohort IDs 与全部计数进行完整源重放，结果为 `PASS_STRICT_FULL_SOURCE_REPLAY`。
- **科学边界继续锁死。** receipt 明确为 `training_or_comparison_authorized=false`；当前没有启动新的
  candidate training、Cat/Contra baseline comparison、multi-seed 胜负 batch 或部署，也没有超过
  Cat/Contra/历史高手/真实 WoW DPS 的证据。
- **下一受控步骤是重建 full External V2。** 以 84-instance descriptive raw union 为完整可审计输入，
  全程保留冻结的 68-instance training mask，依次重建 current-contract External V2 衍生链并进行独立
  strict validation。只有该重型重建通过且后续阶段另行授权后，才允许开始训练或策略比较。
