# WoW 1.12 DPS 模拟器 (DPSSim)

一个基于 Python 的魔兽世界 1.12 版本 DPS 模拟器，专业化的平衡德鲁伊（鸟德）技能轮换和伤害计算系统。支持 Turtle WoW 增强机制。

**版本**: v1.1  
**最后更新**: 2025 年 10 月 4 日  
**新增**: 萨菲隆精华、短暂能量护符饰品系统、法术命中/抵抗机制、多次测试统计优化

## 功能特性

### 核心系统

- ✅ 完整的玩家属性系统（法术强度、暴击、极速、法力等）
- ✅ 高精度 Buff/Debuff 管理系统
- ✅ DOT 伤害计算和管理
- ✅ 日月蚀机制完整实现
- ✅ 0.01 秒精度的高精度时间系统
- ✅ 法术命中/抵抗机制（WoW 1.12 规则）
- ✅ 主动饰品系统（萨菲隆精华、短暂能量护符）

### 德鲁伊技能系统

- ✅ 完整的平衡德鲁伊技能集（愤怒术、星火术、月火术、虫群术）
- ✅ 枭兽形态和天赋树支持
- ✅ 法术强度系数精确计算
- ✅ Turtle WoW 增强机制
- ✅ 瞬发法术不消耗自然恩典机制
- ✅ 精确的法术命中检查（63 级 boss 17%基础抵抗率）

### 智能策略系统

- ✅ 多种高级攻击策略（日月蚀优化、DOT 平衡、月火愤怒）
- ✅ 动态优先级调整
- ✅ 资源管理优化
- ✅ 主动饰品自动激活（CD 好了就开）
- ✅ 基于 WoW 插件逻辑的轮换策略

### 数据分析

- ✅ 实时 DPS 追踪和统计
- ✅ 详细技能伤害分解
- ✅ 多次测试统计分析（支持 200+次测试）
- ✅ 中文报告生成系统
- ✅ 性能指标监控
- ✅ 完整静默模式支持
- ✅ 抵抗率统计和验证
- ✅ Buff/Debuff 覆盖率分析

### 系统架构

- ✅ 统一日志管理系统
- ✅ 模块化配置文件支持
- ✅ 高性能时间轮询引擎
- ✅ 可扩展的策略框架

## 项目结构

```
DPSSim/
├── src/                    # 核心模拟器代码
│   ├── player/            # 玩家系统
│   │   ├── player.py         # 玩家主类
│   │   ├── player_stats.py   # 属性计算
│   │   ├── buff_system.py    # Buff/Debuff 管理
│   │   └── druid.py          # 德鲁伊特化实现
│   ├── skills/            # 技能系统
│   │   ├── skill_base.py     # 技能基类
│   │   └── druid_skills.py   # 德鲁伊技能实现
│   ├── talents/           # 天赋系统
│   │   ├── talent_base.py    # 天赋基类
│   │   └── druid_talents.py  # 德鲁伊天赋树
│   ├── strategy/          # 策略系统
│   │   ├── strategy_base.py  # 策略基类
│   │   └── druid_strategies.py # 德鲁伊策略
│   ├── target/            # 目标系统
│   │   └── target.py         # 目标和木桩
│   ├── time_system/       # 时间模拟
│   │   └── simulation_engine.py # 模拟引擎
│   ├── utils/             # 工具模块
│   │   └── logger.py         # 统一日志管理
│   └── main.py           # 主程序入口
├── configs/              # 配置文件系统
│   ├── players/          # 玩家配置
│   ├── strategies/       # 策略配置
│   └── talents/          # 天赋配置
├── docs/                 # 文档系统
│   └── druid_skills_reference.md # 技能详细说明
├── test_results/         # 测试结果目录（Markdown格式中文报告）
├── logs/                 # 模拟日志
├── run_simulator.py      # 单次模拟启动脚本
├── run_multiple_tests.py # 多次测试脚本
├── requirements.txt      # Python 依赖
└── README.md
```

## 安装和运行

### 环境要求

- Python 3.8+
- 推荐使用虚拟环境

### 安装步骤

```bash
# 克隆项目
cd DPSSim

# 安装依赖
pip install -r requirements.txt
```

### 运行方式

#### 1. 单次 DPS 模拟

```bash
# 基本用法
python run_simulator.py [时长] [选项]

# 基本示例
python run_simulator.py           # 交互模式
python run_simulator.py 60        # 60秒模拟
python run_simulator.py 300       # 300秒模拟

# 完整参数列表
# 时长                          模拟时长（秒），可选，默认交互模式
# --player-config               玩家配置文件名
# --strategy-config             策略配置文件名
# --talent-config               天赋配置文件名
# --list-configs                列出所有可用配置文件
# --class                       指定职业（目前支持 druid）
# --700sp                       使用700法伤预设配置
# --infinite-wrath              使用无限愤怒配置

# 高级用法示例
python run_simulator.py 120 --strategy-config dot_balance_rotation
python run_simulator.py 60 --player-config custom_druid --talent-config custom_talents
python run_simulator.py --list-configs      # 查看所有配置
python run_simulator.py 300 --700sp         # 使用700法伤预设

# 饰品配置示例
python run_simulator.py 300 --player-config druid_sapphiron_essence --strategy-config wow_addon_rotation --talent-config druid_balance_spec
python run_simulator.py 300 --player-config druid_dual_trinkets --strategy-config wow_addon_rotation --talent-config druid_balance_spec
```

#### 2. 多次测试统计（推荐）

```bash
# 推荐用法：静默模式运行（只显示最终结果）
python run_multiple_tests.py 60 -n 10 -q   # 10次 60秒测试，静默输出
python run_multiple_tests.py 120 -n 20 -q  # 20次 120秒测试，静默输出

# 详细模式：显示完整测试过程
python run_multiple_tests.py 60 -n 5   # 5次 60秒测试，详细输出
python run_multiple_tests.py 120 -n 10 # 10次 120秒测试，详细输出

# 高级用法示例
python run_multiple_tests.py 300 -n 3 -s dot_balance_rotation -q  # 使用DOT平衡策略

# 完整参数列表
python run_multiple_tests.py [时长] [选项]

# 参数说明：
# 时长                          模拟时长（秒），必需参数
# -n, --num-tests              测试次数，默认 10 次
# -p, --player-config          玩家配置文件名，默认 druid_player
# -s, --strategy-config        策略配置文件名，默认 eclipse_optimization_rotation
# -t, --talent-config          天赋配置文件名，默认 druid_balance_spec
# -o, --save                   保存结果到指定文件
# -q, --quiet                  静默模式，只显示最终统计结果（推荐）
# -h, --help                   显示帮助信息

# 更多高级用法示例
python run_multiple_tests.py 60 -n 20 -s dot_balance_rotation -q  # DOT平衡策略，静默
python run_multiple_tests.py 120 -q -o my_test.md                 # 保存到指定文件
python run_multiple_tests.py 300 -n 5 -p custom_druid -t custom_talents -q  # 自定义配置

# 饰品测试示例
python run_multiple_tests.py 300 -n 10 -p druid_sapphiron_essence -s wow_addon_rotation -t druid_balance_spec -q
python run_multiple_tests.py 300 -n 10 -p druid_dual_trinkets -s wow_addon_rotation -t druid_balance_spec -q

# 查看完整帮助
python run_multiple_tests.py -h
```

#### 3. 自定义配置模拟

```bash
# 使用不同配置文件
# 修改 configs/ 目录下的配置文件
# 然后运行模拟
```

## 使用指南

### 核心配置系统

模拟器采用模块化配置设计，所有配置都在 `configs/` 目录下：

- **玩家配置** (`configs/players/`): 属性、装备、等级等
- **策略配置** (`configs/strategies/`): 技能轮换逻辑
- **天赋配置** (`configs/talents/`): 天赋点和天赋效果

### 可用策略

#### 德鲁伊策略

1. **日月蚀优化轮换** (`eclipse_optimization_rotation`)

   - 智能的日月蚀管理
   - 动态 DOT 维持
   - 法力优化

2. **DOT 平衡轮换** (`dot_balance_rotation`)

   - 专注持续伤害最大化
   - 简化操作逻辑

3. **月火愤怒轮换** (`moonfire_wrath_rotation`)

   - 基础策略，适合初学者
   - 低复杂度高稳定性

4. **WoW 插件轮换** (`wow_addon_rotation`)
   - 基于 AutoCat 插件的智能轮换
   - 自动饰品激活（CD 好了就开）
   - 支持萨菲隆精华和短暂能量护符
   - 完整的斩杀阶段逻辑

### 数据分析功能

#### 实时统计

- 实时 DPS 追踪
- 法力管理监控
- Buff/Debuff 状态显示
- 技能冷却时间追踪

#### 详细报告

- 中文格式的测试报告
- 技能伤害统计（最大、最小、暴击等）
- 多次测试对比分析
- 性能指标（执行时间、模拟速度）

### 目标类型

- **训练木桩** - 无限血量，标准护甲
- **团队 Boss** - 高血量，高护甲，挑战性目标

## 饰品系统

### 主动饰品

#### 萨菲隆精华

- **效果**: 使用后增加 130 法术强度，持续 20 秒
- **冷却时间**: 2 分钟
- **激活策略**: CD 好了就开（最高优先级）
- **配置**: `druid_sapphiron_essence`

#### 短暂能量护符

- **效果**: 使用后增加 175 法术强度，持续 15 秒
- **冷却时间**: 2 分钟
- **激活策略**: CD 好了就开（第二优先级）
- **配置**: `druid_dual_trinkets`

### 饰品机制

- 自动激活：策略系统会在 CD 好了时自动使用饰品
- Buff 追踪：饰品效果会显示在 Buff 统计中
- 冷却管理：由装备系统统一管理，策略系统只负责激活时机

## 技能系统

### 德鲁伊核心技能

#### 基础法术

- **愤怒术** - 基础自然法术，1.5 秒施法，210 法力
  - 法术强度系数: 62.1% (2/3.5+0.05)
  - 可触发日蚀效果
- **星火术** - 高伤害奥术法术，3.2 秒施法，275 法力
  - 法术强度系数: 100%
  - 可触发月蚀效果

#### DOT 法术

- **月火术** - 瞬发，直接伤害 + 18 秒 DOT，375 法力
  - 直接伤害: 195-228
  - DOT 伤害: 96/跳 × 6 跳 = 576 总伤害
  - DOT 法强系数: 77.7%
- **虫群术** - 瞬发，纯 DOT，18 秒持续，160 法力
  - DOT 伤害: 54/跳 × 9 跳 = 486 总伤害
  - DOT 法强系数: 142.1%

### 法术命中/抵抗机制

#### 命中规则（WoW 1.12）

- **63 级 boss 基础抵抗率**: 17%
- **命中等级效果**: 每点命中等级减少 1%抵抗率
- **最低抵抗率**: 1%（无法完全消除）
- **满命中**: 16 点命中等级 = 1%抵抗率

#### 抵抗统计

- 所有法术都会进行命中检查
- 瞬发法术和读条法术使用相同的命中规则
- 抵抗统计会显示在测试报告中
- 支持多次测试的抵抗率分析

#### 增益技能

- **枭兽形态** - 形态技能，法术暴击+3%，法力消耗-20%

### Turtle WoW 增强机制

#### 日月蚀系统

- **日蚀**: 愤怒术 30% 几率触发，奥术伤害增加（10% + 60% × 法术暴击率），15 秒持续
- **月蚀**: 星火术 50% 几率触发，自然伤害增加（10% + 60% × 法术暴击率），15 秒持续
- 互斥机制：同时只能有一种蚀效果
- 冷却机制：触发后 30 秒内无法再次触发同类型日月蚀

#### 万物平衡系统

- DOT 跳跃有机会获得 Buff
- 施法时间减少或法力消耗减少
- 增加战斗的动态性和变化

## 示例输出

### 单次模拟结果

```
模拟开始 - 时间: 0.0秒
玩家: 测试德鲁伊 (等级 60)
目标: 训练木桩 (等级 63)
策略: 日月蚀优化循环策略
--------------------------------------------------
[   5.28s] ✨ 星火术暴击伤害: 2702 -> 训练木桩
[  11.11s] ⚡ 愤怒术暴击: 1626 ☀ 触发日蚀!
[  13.02s] ✨ 星火术暴击伤害: 3439 (日蚀增强)

============================================================
最终结果
============================================================
模拟时间: 60.0 秒
总伤害: 45,234
平均DPS: 753.9

技能伤害分解:
------------------------------------------------------------
技能名称            总伤害          次数       平均伤害       暴击率
------------------------------------------------------------
星火术             24,156       15       1,610      20.0    %
愤怒术             12,408       18       689        16.7    %
虫群术DOT          4,860        27       180        0.0     %
月火术DOT          2,580        12       215        0.0     %
月火术             1,230        3        410        33.3    %
```

### 多次测试报告示例

```markdown
# DPS 模拟测试报告

## 测试基本信息

- 测试次数: 10 次
- 成功测试: 10 次
- 单次测试时长: 60.0 秒
- 总测试时长: 600.0 秒

## 玩家属性

- 法术强度: 700
- 法术暴击: 20.0%
- 法术极速: 10.0%

## DPS 统计结果

- 平均 DPS: 753.9
- 最高 DPS: 812.4
- 最低 DPS: 695.2
- 标准差: 32.1

## 技能使用统计

| 技能名称 | 平均伤害 | 使用次数 | 暴击率 | 最小伤害 | 最大伤害 | 最小暴击 | 最大暴击 |
|星火术 | 24156 | 15.2 | 19.8% | 1380 | 1820 | 2760 | 3640 |
|愤怒术 | 12408 | 17.8 | 16.9% | 650 | 950 | 1300 | 1900 |
```

## 扩展开发

### 模块化设计

模拟器采用高度模块化的架构，支持灵活扩展：

#### 添加新技能

```python
# 在 src/skills/druid_skills.py 中添加
class NewSpell(Skill):
    def __init__(self):
        super().__init__("new_spell", 技能类型.SPELL)
        # 定义技能属性
```

#### 添加新策略

```python
# 在 src/strategy/druid_strategies.py 中添加
class CustomStrategy(StrategyBase):
    def execute_action(self, player, target, current_time):
        # 实现策略逻辑
        pass
```

#### 配置文件系统

- **玩家配置**: JSON 格式，定义属性、装备、等级
- **策略配置**: 基于优先级的技能选择系统
- **天赋配置**: 天赋点数和效果定义

### 技术特点

#### 核心技术

- **高精度时间系统**: 0.01 秒 tick，精确模拟游戏机制
- **事件驱动架构**: 高效的模拟执行引擎
- **统一日志管理**: `src/utils/logger.py` 集中控制所有输出
- **完整静默模式**: 支持大规模测试的纯结果输出
- **内存优化**: 高效的数据结构和算法

#### 游戏机制还原

- **完整的平衡德鲁伊实现**: 所有技能和天赋
- **Turtle WoW 增强**: 日月蚀、万物平衡等独特机制
- **精确的伤害计算**: 法术强度系数、暴击机制等

#### 数据分析

- **实时监控**: 在线性能分析和调优
- **统计学分析**: 多次测试的统计分析
- **可视化报告**: 中文化的详细报告系统

## 贡献指南

欢迎向项目贡献！请遵循以下指导原则：

1. **代码质量**: 遵循 PEP 8 编码规范
2. **文档完善**: 所有新功能均需要配备中文文档
3. **测试覆盖**: 新增功能需要通过测试验证
4. **兼容性**: 保持与现有配置系统的兼容性

---

_最后更新: 2025-09-29_  
_版本: 2.1 (统一日志系统版)_
