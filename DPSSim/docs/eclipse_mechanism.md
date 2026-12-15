# Eclipse 机制文档

## 概述

Eclipse（日月食）是德鲁伊平衡系的核心天赋机制，通过特定技能触发来获得伤害加成效果。

## 基本原则

**Eclipse 触发原则：触发的都是增加相反伤害的 buff**

- **星火术**（奥术伤害）→ 触发**日蚀**（增加奥术伤害）
- **愤怒术**（自然伤害）→ 触发**月蚀**（增加奥术伤害）

## 详细机制

### 1. 日蚀（Solar Eclipse）

**触发条件：**

- 技能：星火术（奥术伤害）
- 触发几率：50%
- 持续时间：15 秒

**效果：**

- 增加奥术伤害
- 同时获得**夜至（Nightfall）**debuff
- 夜至持续时间：30 秒
- 夜至期间无法再次触发日蚀

**Buff 名称：**

- 日蚀 buff：`"日蚀"`
- 夜至 debuff：`"夜至"`

### 2. 月蚀（Lunar Eclipse）

**触发条件：**

- 技能：愤怒术（自然伤害）
- 触发几率：30%
- 持续时间：15 秒

**效果：**

- 增加奥术伤害
- 同时获得**昼至（Dayfall）**debuff
- 昼至持续时间：30 秒
- 昼至期间无法再次触发月蚀

**Buff 名称：**

- 月蚀 buff：`"月蚀"`
- 昼至 debuff：`"昼至"`

## 互斥机制

### 冷却检查

在触发新的 Eclipse 之前，系统会检查以下条件：

**日蚀触发检查（星火术）：**

- 是否已有`"日蚀"`buff
- 是否已有`"月蚀"`buff
- 是否已有`"夜至"`debuff（阻止日蚀触发）

**月蚀触发检查（愤怒术）：**

- 是否已有`"日蚀"`buff
- 是否已有`"月蚀"`buff
- 是否已有`"昼至"`debuff（阻止月蚀触发）

如果以上任一条件为真，则无法触发对应的 Eclipse。

### 冷却逻辑

- 触发日蚀时，同时获得夜至 debuff，30 秒内无法再次触发日蚀
- 触发月蚀时，同时获得昼至 debuff，30 秒内无法再次触发月蚀
- 日蚀和月蚀本身是互斥的，不能同时存在
- **昼至期间可以触发日蚀，夜至期间可以触发月蚀**

## 伤害加成计算

**公式：**

```
伤害加成 = 10% + 60% × 法术暴击几率
```

**示例：**

- 基础加成：10%
- 如果法术暴击率为 5%，则总加成 = 10% + 60% × 0.05 = 13%

## 代码实现

### Buff 创建

```python
# 日蚀buff创建
solar_eclipse_buff = CommonBuffs.create_eclipse_buff("arcane", damage_bonus, 15.0)
night_cooldown_debuff = CommonBuffs.create_eclipse_cooldown_debuff("arcane", 30.0)

# 月蚀buff创建
lunar_eclipse_buff = CommonBuffs.create_eclipse_buff("arcane", damage_bonus, 15.0)
day_cooldown_debuff = CommonBuffs.create_eclipse_cooldown_debuff("nature", 30.0)
```

### 触发检查

```python
# 检查是否已有Eclipse效果或冷却debuff
if (player.buffs.has_buff("日蚀") or player.buffs.has_buff("月蚀") or
    player.buffs.has_buff("昼至") or player.buffs.has_buff("夜至")):
    return  # 无法触发新的Eclipse
```

## 策略影响

### 优先级调整

当玩家处于 Eclipse 状态时，策略应该：

1. 优先使用受益于当前 Eclipse 的技能
2. 在 Eclipse 即将结束时，准备触发相反的 Eclipse
3. 考虑冷却时间，避免在冷却期间浪费触发机会

### 技能选择

- **日蚀期间**：优先使用星火术（奥术伤害）
- **月蚀期间**：优先使用愤怒术（奥术伤害）
- **无 Eclipse 时**：根据当前 buff 状态选择技能

## 注意事项

1. **字面意思理解**：

   - 日蚀 = 太阳被遮挡 = 夜至（夜晚来临）
   - 月蚀 = 月亮被遮挡 = 昼至（白天来临）

2. **伤害类型**：

   - 虽然触发技能类型不同，但两种 Eclipse 都增加奥术伤害
   - 这是游戏设计的平衡机制

3. **冷却管理**：
   - 昼至和夜至是冷却 debuff，不是伤害 debuff
   - 它们的作用是防止 Eclipse 过于频繁触发

## 版本历史

- **v1.0** (2025-01-03): 初始实现，修复了 Eclipse 触发逻辑和 buff 名称匹配问题
- **v1.1** (2025-01-03): 修正了 Eclipse 机制理解，统一了伤害类型和冷却逻辑

---

**重要提醒：** 此文档记录了 Eclipse 机制的完整实现，请勿随意修改核心逻辑。如需调整，请先更新此文档。
