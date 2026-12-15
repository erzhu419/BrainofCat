# 装备系统使用指南

## 概述

装备系统现在已经完全集成到 DPS 模拟器中，支持通过配置文件指定装备，并进行多次测试对比。

## 可用的装备配置

### 1. 基础配置

- **文件**: `configs/players/druid_player.py`
- **装备**: 月亮神像
- **描述**: 默认配置，月火术伤害增加 17%

### 2. 月亮神像配置

- **文件**: `configs/players/druid_moon_idol.py`
- **装备**: 月亮神像
- **效果**: 月火术伤害增加 17%（包括 DOT）
- **适用**: 以月火术为主要输出技能的平衡德鲁伊

### 3. 潮汐神像配置

- **文件**: `configs/players/druid_tidal_idol.py`
- **装备**: 潮汐神像
- **效果**: 星火术施法时间减少 0.2 秒
- **适用**: 以星火术为主要输出技能的平衡德鲁伊

### 4. T3 套装配置

- **文件**: `configs/players/druid_t3_8piece.py`
- **装备**: 月亮神像 + T3 8 件套
- **效果**:
  - 月火术伤害增加 17%
  - 月火术持续时间增加 3 秒
  - 虫群持续时间增加 2 秒
  - 月火术和虫群有 8%几率使目标受到的自然/奥术伤害增加 3%
  - 进入日月蚀时极速加 10%，持续 8 秒

## 使用方法

### 单次测试

```bash
# 使用月亮神像配置
python run_simulator.py 60 -p druid_moon_idol -s eclipse_optimization_rotation -t druid_balance_spec

# 使用潮汐神像配置
python run_simulator.py 60 -p druid_tidal_idol -s eclipse_optimization_rotation -t druid_balance_spec

# 使用T3套装配置
python run_simulator.py 60 -p druid_t3_8piece -s eclipse_optimization_rotation -t druid_balance_spec
```

### 多次测试对比

```bash
# 对比月亮神像和潮汐神像的DPS
python run_multiple_tests.py 60 -p druid_moon_idol -s eclipse_optimization_rotation -t druid_balance_spec -n 10
python run_multiple_tests.py 60 -p druid_tidal_idol -s eclipse_optimization_rotation -t druid_balance_spec -n 10

# 对比T3套装效果
python run_multiple_tests.py 60 -p druid_t3_8piece -s eclipse_optimization_rotation -t druid_balance_spec -n 10
```

### 静默模式测试

```bash
# 静默模式，只显示最终结果
python run_multiple_tests.py 60 -p druid_moon_idol -s eclipse_optimization_rotation -t druid_balance_spec -n 10 -q
```

## 测试结果分析

### 月亮神像 vs 潮汐神像对比

根据测试结果：

**月亮神像配置**:

- 平均 DPS: 644.7
- 月火术伤害修正: 1.17 倍
- 适合月火术为主的输出循环

**潮汐神像配置**:

- 平均 DPS: 539.4
- 星火术施法时间减少: 0.2 秒
- 适合星火术为主的输出循环

**结论**: 在当前测试条件下，月亮神像配置的 DPS 更高，说明月火术的伤害加成效果比星火术的施法时间减少更有效。

## 创建自定义装备配置

### 1. 创建新的配置文件

```python
# configs/players/druid_custom.py
def get_player_config():
    return {
        "player_type": "druid",
        "name": "自定义德鲁伊",
        "level": 60,
        "race": "暗夜精灵",
        "stats": {
            # 你的属性配置
        },
        "equipment": {
            "idol": "月亮神像",  # 或 "潮汐神像"
            "t3_pieces": 4,      # 0-8件套
            "weapon": "橙杖",
            "armor_set": "套装"
        },
        "description": "自定义装备配置"
    }
```

### 2. 使用自定义配置

```bash
python run_multiple_tests.py 60 -p druid_custom -s eclipse_optimization_rotation -t druid_balance_spec -n 10
```

## 装备效果说明

### 神像效果

- **月亮神像**: 月火术伤害增加 17%（包括 DOT）
- **潮汐神像**: 星火术施法时间减少 0.2 秒

### T3 套装效果

- **4 件套**: 月火术持续时间增加 3 秒，虫群持续时间增加 2 秒
- **6 件套**: 月火术和虫群有 8%几率使目标受到的自然/奥术伤害增加 3%
- **8 件套**: 进入日月蚀时极速加 10%，持续 8 秒

## 注意事项

1. 装备效果在技能使用时动态计算，不会永久修改玩家属性
2. 同一槽位只能装备一件装备
3. 套装效果需要达到指定件数才能激活
4. 效果叠加遵循游戏规则，相同类型的效果会正确叠加
5. 测试结果会因随机性而有所差异，建议进行多次测试取平均值

## 扩展装备

如需添加新的装备，请参考 `src/equipment/druid_equipment.py` 中的实现方式，创建新的装备效果类并在装备管理器中注册。
