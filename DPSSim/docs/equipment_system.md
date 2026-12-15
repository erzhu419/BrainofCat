# 装备系统文档

## 概述

装备系统为德鲁伊模拟器提供了装备效果支持，包括神像和套装效果。系统设计灵活，易于扩展新的装备和效果。

## 装备类型

### 1. 神像 (Idols)

神像是德鲁伊特有的装备类型，提供特定的技能增强效果。

#### 月亮神像

- **效果**: 月火术伤害增加 17%（包括 dot）
- **适用场景**: PvE 平衡德鲁伊，月火术为主要输出技能时

#### 潮汐神像

- **效果**: 星火术施法时间减少 0.2 秒
- **适用场景**: PvE 星火术专精，减少施法时间提高 DPS

### 2. T3 套装效果

T3 套装提供多层次的套装奖励：

#### 4 件套效果

- 月火术持续时间增加 3 秒
- 虫群持续时间增加 2 秒

#### 6 件套效果

- 月火术在产生伤害时有 8%的几率使目标受到的自然伤害增加 3%
- 虫群在产生伤害时有 8%的几率使目标受到的奥术伤害增加 3%

#### 8 件套效果

- 进入日月蚀时，极速加 10%，持续 8 秒

## 使用方法

### 基本装备操作

```python
from src.player.druid import DruidPlayer

# 创建德鲁伊玩家
druid = DruidPlayer("我的德鲁伊")

# 装备月亮神像
result = druid.equip_item("月亮神像")
print(f"装备结果: {result}")

# 检查月火术伤害修正
damage_modifier = druid.get_skill_damage_modifier("月火术")
print(f"月火术伤害修正: {damage_modifier:.2f}")

# 卸下装备
unequip_result = druid.unequip_item("idol")
print(f"卸下结果: {unequip_result}")
```

### 检查装备效果

```python
# 获取当前装备效果
effects = druid.get_equipment_effects()
print(f"当前激活效果: {effects}")

# 检查特定技能的修正
moonfire_damage = druid.get_skill_damage_modifier("月火术")
starfire_cast_time = druid.get_skill_cast_time_modifier("星火术")
moonfire_duration = druid.get_skill_duration_modifier("月火术")

print(f"月火术伤害修正: {moonfire_damage:.2f}")
print(f"星火术施法时间修正: {starfire_cast_time:.2f}秒")
print(f"月火术持续时间修正: {moonfire_duration:.1f}秒")
```

### 获取装备摘要

```python
# 获取完整的德鲁伊状态摘要（包含装备信息）
summary = druid.get_druid_summary()
print(f"装备信息: {summary['装备信息']}")
```

## 系统架构

### 核心类

1. **EquipmentEffect**: 装备效果基类

   - `StatModifierEffect`: 属性修改效果
   - `SkillModifierEffect`: 技能修改效果

2. **Equipment**: 装备类

   - 管理单个装备的属性和效果

3. **EquipmentSet**: 套装类

   - 管理套装部件和套装奖励

4. **DruidEquipmentManager**: 德鲁伊装备管理器
   - 管理所有可用装备和套装

### 效果类型

1. **伤害修正效果**: 修改技能伤害倍数
2. **施法时间修正效果**: 修改技能施法时间
3. **持续时间修正效果**: 修改技能持续时间
4. **易伤效果**: 为目标添加伤害易伤
5. **极速效果**: 在特定条件下提供极速加成

## 扩展指南

### 添加新装备

1. 在 `src/equipment/druid_equipment.py` 中创建新的效果类
2. 创建装备实例
3. 在 `DruidEquipmentManager` 中注册新装备

### 添加新效果类型

1. 继承 `EquipmentEffect` 基类
2. 实现 `apply_effect` 和 `remove_effect` 方法
3. 在德鲁伊玩家类中添加相应的效果检查方法

## 配置文件

装备配置位于 `configs/equipment/druid_equipment_config.py`，包含：

- 可用装备列表
- 套装效果定义
- 推荐配置方案

## 测试

系统包含完整的测试覆盖，验证：

- 装备的装备和卸下
- 效果的正确应用和移除
- 套装奖励的触发
- 推荐配置的有效性

## 注意事项

1. 装备效果在技能使用时动态计算，不会永久修改玩家属性
2. 同一槽位只能装备一件装备
3. 套装效果需要达到指定件数才能激活
4. 效果叠加遵循游戏规则，相同类型的效果会正确叠加
