"""
德鲁伊策略定义
基于确认的德鲁伊技能的攻击策略
"""
from src.strategy.strategy_base import StrategyBase, StrategyAction, ActionType, StrategyType
from collections import defaultdict
import os
import datetime
from src.utils.logger import safe_print

class BalanceDruidDPSStrategy(StrategyBase):
    """平衡德鲁伊DPS策略 - 基于确认的4个技能"""
    
    def __init__(self):
        super().__init__("平衡德鲁伊DPS策略", StrategyType.PRIORITY)
        self._setup_actions()
    
    def _setup_actions(self):
        """设置行动优先级"""
        
        # 0. 萨菲隆精华（最高优先级，CD好了就开）
        sapphiron_essence_action = StrategyAction(
            action_type=ActionType.ACTIVATE_TRINKET,
            target_name="萨菲隆精华",
            priority=100,
            conditions={}
        )
        self.add_action(sapphiron_essence_action)
        
        # 1. 虫群术（DOT伤害，优先级高）
        insect_swarm_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="虫群术",
            priority=90,
            conditions={
                "min_mana": 160
                # 可以添加检查目标是否已有虫群术的逻辑
            }
        )
        self.add_action(insect_swarm_action)
        
        # 2. 月火术维持（DOT + 直接伤害）
        moonfire_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="月火术",
            priority=85,
            conditions={
                "min_mana": 375
                # 可以添加检查目标是否已有月火术的逻辑
            }
        )
        self.add_action(moonfire_action)
        
        # 3. 星火术（高伤害法术）
        starfire_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="星火术",
            priority=80,
            conditions={
                "min_mana": 340
            }
        )
        self.add_action(starfire_action)
        
        # 4. 愤怒术（填充技能）
        wrath_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="愤怒术",
            priority=70,
            conditions={
                "min_mana": 210
            }
        )
        self.add_action(wrath_action)
    
    def decide_next_action(self, player, target, current_time: float):
        """决定下一个行动"""
        best_action = None
        best_priority = -1
        
        for action in self.actions:
            if self.check_conditions(action, player, target, current_time):
                priority = self.evaluate_action(action, player, target, current_time)
                if priority > best_priority:
                    best_priority = priority
                    best_action = action
        
        return best_action
    
    def evaluate_action(self, action: StrategyAction, player, target, current_time: float) -> float:
        """评估行动的实际优先级"""
        base_priority = action.priority
        
        # 检查饰品是否可用
        if action.action_type == ActionType.ACTIVATE_TRINKET:
            if hasattr(player, 'equipment_manager'):
                # 使用装备模块检查饰品状态
                trinket_status = player.equipment_manager.get_trinket_status(current_time)
                if action.target_name in trinket_status:
                    status = trinket_status[action.target_name]
                    if not status.get("can_use", False):
                        if not self.quiet:
                            remaining = status.get("cooldown_remaining", 0)
                            safe_print(f"[{current_time:7.2f}s] 🔍 {action.target_name}冷却中，剩余{remaining:.1f}秒")
                        return -1  # 冷却中
                    
                    if status.get("is_active", False):
                        if not self.quiet:
                            remaining = status.get("duration_remaining", 0)
                            safe_print(f"[{current_time:7.2f}s] 🔍 {action.target_name}已激活，剩余{remaining:.1f}秒")
                        return -1  # 已经激活
                else:
                    return -1  # 饰品未装备
            else:
                return -1  # 没有装备管理器
        
        # 检查技能是否可用
        elif action.action_type == ActionType.CAST_SKILL:
            if hasattr(player, 'skill_manager'):
                skill = player.skill_manager.get_skill(action.target_name)
                if skill and not skill.can_use(player, current_time):
                    return -1  # 技能不可用
        
        # DOT维持逻辑
        if action.target_name in ["虫群术", "月火术"]:
            if target and hasattr(target, 'debuffs'):
                # 简单检查：如果目标已有对应debuff，降低优先级
                debuff_name = action.target_name + "DOT"
                if target.debuffs.has_buff(debuff_name):
                    base_priority *= 0.1  # 大幅降低优先级，避免重复施放
        
        return base_priority


class DruidDOTStrategy(StrategyBase):
    """德鲁伊DOT专精策略"""
    
    def __init__(self):
        super().__init__("德鲁伊DOT策略", StrategyType.PRIORITY)
        self._setup_actions()
    
    def _setup_actions(self):
        """设置专注DOT的行动"""
        
        # 高优先级维持DOT
        insect_swarm_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="虫群术",
            priority=95,
            conditions={"min_mana": 160}
        )
        self.add_action(insect_swarm_action)
        
        moonfire_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="月火术",
            priority=90,
            conditions={"min_mana": 375}
        )
        self.add_action(moonfire_action)
        
        # 填充技能
        wrath_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="愤怒术",
            priority=60,
            conditions={"min_mana": 210}
        )
        self.add_action(wrath_action)
    
    def decide_next_action(self, player, target, current_time: float):
        """决定下一个行动"""
        best_action = None
        best_priority = -1
        
        for action in self.actions:
            if self.check_conditions(action, player, target, current_time):
                if action.priority > best_priority:
                    best_priority = action.priority
                    best_action = action
        
        return best_action


class DruidBurstStrategy(StrategyBase):
    """德鲁伊爆发策略"""
    
    def __init__(self):
        super().__init__("德鲁伊爆发策略", StrategyType.PRIORITY)
        self._setup_actions()
    
    def _setup_actions(self):
        """设置爆发优先级"""
        
        # 星火术优先
        starfire_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="星火术",
            priority=95,
            conditions={"min_mana": 340}
        )
        self.add_action(starfire_action)
        
        # DOT维持
        insect_swarm_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="虫群术",
            priority=85,
            conditions={"min_mana": 160}
        )
        self.add_action(insect_swarm_action)
        
        moonfire_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="月火术",
            priority=80,
            conditions={"min_mana": 375}
        )
        self.add_action(moonfire_action)
        
        # 愤怒术填充
        wrath_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="愤怒术",
            priority=70,
            conditions={"min_mana": 210}
        )
        self.add_action(wrath_action)
    
    def decide_next_action(self, player, target, current_time: float):
        """决定下一个行动"""
        best_action = None
        best_priority = -1
        
        for action in self.actions:
            if self.check_conditions(action, player, target, current_time):
                if action.priority > best_priority:
                    best_priority = action.priority
                    best_action = action
        
        return best_action


class InfiniteWrathStrategy(StrategyBase):
    """无限愤怒策略 - 只使用愤怒术"""
    
    def __init__(self):
        super().__init__("无限愤怒策略", StrategyType.PRIORITY)
        
        # 只有一个技能：愤怒术
        wrath_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="愤怒术",
            priority=100,
            conditions={"min_mana": 1}  # 基本不限制法力
        )
        self.add_action(wrath_action)
    
    def decide_next_action(self, player, target, current_time: float):
        """决定下一个行动 - 永远是愤怒术"""
        wrath_action = self.actions[0]  # 只有一个技能
        
        # 检查法力（虽然是无限愤怒，但保持接口一致性）
        if player.mana >= wrath_action.conditions.get("min_mana", 0):
            return wrath_action
        
        return None


class MoonfireWrathStrategy(StrategyBase):
    """月火愤怒循环策略 - 维持月火DOT，其他时间释放愤怒术"""
    
    def __init__(self):
        super().__init__("月火愤怒循环策略", StrategyType.PRIORITY)
        self.moonfire_duration = 18.0  # 月火术持续时间
        self.moonfire_buffer = 0.5     # 提前刷新缓冲时间（只在最后0.5秒时才重新施放，避免覆盖）
        
        # 月火术行动
        moonfire_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="月火术",
            priority=100,
            conditions={"min_mana": 100}
        )
        
        # 愤怒术行动
        wrath_action = StrategyAction(
            action_type=ActionType.CAST_SKILL,
            target_name="愤怒术",
            priority=90,
            conditions={"min_mana": 50}
        )
        
        self.add_action(moonfire_action)
        self.add_action(wrath_action)
    
    def decide_next_action(self, player, target, current_time: float):
        """决定下一个行动"""
        # 检查目标是否有月火DOT
        if self._should_cast_moonfire(target, current_time):
            # 优先施放月火术
            moonfire_action = self.actions[0]  # 月火术是第一个
            if player.mana >= moonfire_action.conditions.get("min_mana", 0):
                return moonfire_action
        
        # 施放愤怒术
        wrath_action = self.actions[1]  # 愤怒术是第二个
        if player.mana >= wrath_action.conditions.get("min_mana", 0):
            return wrath_action
        
        return None
    
    def _should_cast_moonfire(self, target, current_time: float) -> bool:
        """判断是否应该施放月火术 - 只有目标没有月火DOT时才施放"""
        if not target or not hasattr(target, 'debuffs'):
            return True  # 没有debuff系统时，先施放月火
        
        # 检查月火DOT状态
        moonfire_dot = target.debuffs.get_buff("月火")
        if not moonfire_dot:
            return True  # 没有月火DOT，需要立即施放
        
        # 如果目标已有月火DOT，则不需要重新施放
        return False
    
    def _is_moonfire_missing(self, target) -> bool:
        """检查月火DOT是否缺失（用于紧急检查）"""
        if not target or not hasattr(target, 'debuffs'):
            return True
        moonfire_dot = target.debuffs.get_buff("月火")
        return moonfire_dot is None


class DruidStrategyManager:
    """德鲁伊策略管理器"""
    
    def __init__(self, test_id: int = None):
        self.test_id = test_id  # 保存测试ID
        self._setup_strategies()
        # 技能统计
        self.skill_casts = defaultdict(int)
        self.skill_damage = defaultdict(float)
        self.skill_mana_cost = defaultdict(float)
        
        # 详细统计数据
        self.skill_crits = defaultdict(int)           # 暴击次数
        self.skill_normal_hits = defaultdict(int)     # 普通命中次数
        self.skill_max_damage = defaultdict(float)    # 最大伤害
        self.skill_min_damage = defaultdict(float)    # 最小伤害
        self.skill_max_crit_damage = defaultdict(float)   # 最大暴击伤害
        self.skill_min_crit_damage = defaultdict(float)   # 最小暴击伤害
        self.skill_max_normal_damage = defaultdict(float) # 最大普通伤害
        self.skill_min_normal_damage = defaultdict(float) # 最小普通伤害
        self.skill_crit_damage_total = defaultdict(float) # 暴击伤害总和
        self.skill_normal_damage_total = defaultdict(float) # 普通伤害总和
        
        self.total_casts = 0
        self.total_damage = 0.0
        self.total_mana_used = 0.0
        self.quiet = False
        
        # 初始化log文件
        self._setup_log_file()
    
    def _setup_strategies(self):
        """设置德鲁伊策略"""
        self.strategies = {
            "平衡德鲁伊DPS": BalanceDruidDPSStrategy(),
            "德鲁伊DOT策略": DruidDOTStrategy(),
            "德鲁伊爆发策略": DruidBurstStrategy(),
            "无限愤怒": InfiniteWrathStrategy(),
            "月火愤怒循环": MoonfireWrathStrategy()
        }
        
        # 设置默认策略
        self.current_strategy = self.strategies["平衡德鲁伊DPS"]
    
    def get_available_strategies(self) -> list:
        """获取可用策略列表"""
        return list(self.strategies.keys())
    
    def set_strategy(self, strategy_name: str, current_time: float = 0.0) -> bool:
        """设置当前策略"""
        if strategy_name in self.strategies:
            self.current_strategy = self.strategies[strategy_name]
            return True
        return False
    
    def get_next_action(self, player, target, current_time: float):
        """获取下一个推荐行动"""
        if self.current_strategy:
            return self.current_strategy.decide_next_action(player, target, current_time)
        return None
    
    def update_strategy(self, player, target, current_time: float):
        """更新策略状态"""
        if self.current_strategy:
            self.current_strategy.update(player, target, current_time)
    
    def execute_strategy(self, player, target, skill_manager, current_time: float) -> bool:
        """执行策略：询问攻击逻辑 -> 检查技能准备 -> 计算并执行"""
        # 步骤0: 更新饰品状态
        if hasattr(player, 'equipment_manager'):
            # 使用装备模块更新饰品状态
            player.equipment_manager.update_trinkets(player, current_time)
        
        # 步骤1: 询问攻击逻辑现在应该释放哪个技能
        action = self.get_next_action(player, target, current_time)
        if not action:
            if not self.quiet and current_time % 5.0 < 0.1:  # 每5秒打印一次调试信息
                safe_print(f"[{current_time:7.2f}s] 🔍 策略调试: 没有选择到行动")
            return False
        
        # 处理饰品激活
        if action.action_type == ActionType.ACTIVATE_TRINKET:
            if hasattr(player, 'equipment_manager'):
                # 使用装备模块激活饰品
                result = player.equipment_manager.activate_trinket(action.target_name, player, current_time)
                if "error" in result:
                    if not self.quiet:
                        safe_print(f"[{current_time:7.2f}s] ❌ {action.target_name}: {result['error']}")
                    return False
                else:
                    if not self.quiet:
                        safe_print(f"[{current_time:7.2f}s] 💎 {action.target_name} 激活成功！")
                    return True
            else:
                if not self.quiet:
                    safe_print(f"[{current_time:7.2f}s] ❌ 没有装备管理器")
                return False
        
        # 处理技能释放
        if action.action_type != ActionType.CAST_SKILL:
            if not self.quiet and current_time % 5.0 < 0.1:
                safe_print(f"[{current_time:7.2f}s] 🔍 策略调试: 不支持的行动类型 {action.action_type}")
            return False
        
        # 步骤2: 询问技能模块这个技能是否准备好
        skill = skill_manager.get_skill(action.target_name)
        if not skill:
            return False
        
        # 检查技能是否准备好（冷却、法力、GCD等）
        if not skill.can_use(player, current_time):
            return False
        
        # 步骤3: 检查全局施法状态
        if player.is_casting:
            # 玩家正在施法，不能开始新的施法
            return False
        
        # 步骤4: 检查技能是否正在施法中（双重检查）
        if hasattr(skill, 'is_casting') and skill.is_casting:
            # 技能正在施法，不能开始新的施法
            return False
        
        # 步骤5: 开始施法
        player_mana_before = player.mana
        
        # 开始施法（消耗法力，开始读条）
        if not skill.start_cast(player, target, current_time):
            return False
        
        action.last_used = current_time
        
        # 记录施法开始状态
        player_mana_after = player.mana
        mana_cost = player_mana_before - player_mana_after
        
        # 简单记录技能开始日志
        skill_name = action.target_name
        if hasattr(skill, 'is_casting') and skill.is_casting:
            # 施法技能 - 开始读条
            log_message = f"[{current_time:7.2f}s] ⏳ {skill_name} 开始施法 (读条{skill.cast_time:.2f}s) | 法力: {player_mana_after:.0f} (-{mana_cost:.0f})"
            if not self.quiet:
                safe_print(log_message)
            self._write_log(log_message)
            
            # 记录法力消耗
            self.skill_mana_cost[skill_name] += mana_cost
            self.total_mana_used += mana_cost
        else:
            # 瞬发技能 - 统计由技能自身的回调处理，这里只记录法力消耗
            self.skill_mana_cost[skill_name] += mana_cost
            self.total_mana_used += mana_cost
        
        return True
    
    def get_strategy_stats(self) -> dict:
        """获取策略统计信息"""
        stats = {
            "当前策略": self.current_strategy.name if self.current_strategy else "无",
            "可用策略": list(self.strategies.keys()),
            "总释放次数": self.total_casts,
            "总伤害": self.total_damage,
            "总法力消耗": self.total_mana_used,
            "技能统计": {}
        }
        
        # 每个技能的详细统计
        for skill_name in self.skill_casts:
            crit_count = self.skill_crits[skill_name]
            normal_count = self.skill_normal_hits[skill_name]
            total_count = self.skill_casts[skill_name]
            crit_rate = (crit_count / total_count * 100) if total_count > 0 else 0
            
            stats["技能统计"][skill_name] = {
                "释放次数": total_count,
                "暴击次数": crit_count,
                "普通命中": normal_count,
                "暴击率": f"{crit_rate:.1f}%",
                "总伤害": self.skill_damage[skill_name],
                "平均伤害": self.skill_damage[skill_name] / total_count if total_count > 0 else 0,
                "最大伤害": self.skill_max_damage[skill_name] if skill_name in self.skill_max_damage else 0,
                "最小伤害": self.skill_min_damage[skill_name] if skill_name in self.skill_min_damage else 0,
                "总法力消耗": self.skill_mana_cost[skill_name],
                "平均法力消耗": self.skill_mana_cost[skill_name] / total_count if total_count > 0 else 0
            }
        
        return stats
    
    def set_quiet_mode(self, quiet: bool):
        """设置静默模式"""
        self.quiet = quiet
    
    @property
    def skill_statistics(self) -> dict:
        """为测试脚本提供技能统计数据"""
        stats = {}
        for skill_name in self.skill_casts:
            total_count = self.skill_casts[skill_name]
            if total_count > 0:
                # 计算平均暴击伤害和平均普通伤害
                avg_crit_damage = 0
                avg_normal_damage = 0
                if self.skill_crits[skill_name] > 0:
                    avg_crit_damage = self.skill_crit_damage_total[skill_name] / self.skill_crits[skill_name]
                if self.skill_normal_hits[skill_name] > 0:
                    avg_normal_damage = self.skill_normal_damage_total[skill_name] / self.skill_normal_hits[skill_name]
                
                # 获取抵抗统计
                resist_count = 0
                resist_rate = 0.0
                if hasattr(self, 'skill_manager') and self.skill_manager:
                    skill = self.skill_manager.get_skill(skill_name)
                    if skill and hasattr(skill, 'get_resist_stats'):
                        resist_stats = skill.get_resist_stats()
                        resist_count = resist_stats['被抵抗次数']
                        resist_rate = float(resist_stats['抵抗率'].replace('%', ''))
                
                stats[skill_name] = {
                    'total_damage': self.skill_damage[skill_name],
                    'cast_count': total_count,
                    'crit_count': self.skill_crits[skill_name],
                    'normal_count': self.skill_normal_hits[skill_name],
                    'resist_count': resist_count,
                    'resist_rate': resist_rate,
                    'min_damage': self.skill_min_damage[skill_name] if self.skill_min_damage[skill_name] > 0 else 0,
                    'max_damage': self.skill_max_damage[skill_name] if self.skill_max_damage[skill_name] > 0 else 0,
                    'min_crit_damage': self.skill_min_crit_damage[skill_name] if self.skill_min_crit_damage[skill_name] > 0 else 0,
                    'max_crit_damage': self.skill_max_crit_damage[skill_name] if self.skill_max_crit_damage[skill_name] > 0 else 0,
                    'avg_crit_damage': avg_crit_damage,
                    'avg_normal_damage': avg_normal_damage
                }
        return stats
    
    def _setup_log_file(self):
        """设置log文件"""
        # 创建logs目录
        log_dir = "logs"
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)
        
        # 生成时间戳文件名，如果有多线程测试ID则包含在文件名中
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        if self.test_id is not None:
            self.log_file = os.path.join(log_dir, f"skill_cast_{timestamp}_test{self.test_id:03d}.log")
        else:
            self.log_file = os.path.join(log_dir, f"skill_cast_{timestamp}.log")
        
        # 写入log文件头部
        with open(self.log_file, 'w', encoding='utf-8') as f:
            f.write(f"# 技能释放日志 - {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            if self.test_id is not None:
                f.write(f"# 测试ID: {self.test_id}\n")
            f.write(f"# 策略: {self.current_strategy.name if self.current_strategy else '未知'}\n")
            f.write("# 格式: [时间] 技能名称 -> 伤害 | 法力消耗\n")
            f.write("-" * 60 + "\n")
    
    def _write_log(self, log_message: str):
        """写入log文件"""
        try:
            with open(self.log_file, 'a', encoding='utf-8') as f:
                f.write(log_message + '\n')
        except Exception as e:
            safe_print(f"写入log文件失败: {e}")
    
    def close_log(self):
        """关闭log文件并写入统计摘要"""
        try:
            with open(self.log_file, 'a', encoding='utf-8') as f:
                f.write("\n" + "=" * 60 + "\n")
                f.write("# 模拟统计摘要\n")
                f.write(f"# 总释放次数: {self.total_casts}\n")
                f.write(f"# 总伤害: {self.total_damage:.0f}\n")
                f.write(f"# 总法力消耗: {self.total_mana_used:.0f}\n")
                
                if self.skill_casts:
                    f.write("\n# 技能详情:\n")
                    for skill_name in self.skill_casts:
                        avg_damage = self.skill_damage[skill_name] / self.skill_casts[skill_name] if self.skill_casts[skill_name] > 0 else 0
                        avg_mana = self.skill_mana_cost[skill_name] / self.skill_casts[skill_name] if self.skill_casts[skill_name] > 0 else 0
                        
                        # 获取抵抗统计（如果可用）
                        resist_info = ""
                        if hasattr(self, 'skill_manager') and self.skill_manager:
                            skill = self.skill_manager.get_skill(skill_name)
                            if skill and hasattr(skill, 'get_resist_stats'):
                                resist_stats = skill.get_resist_stats()
                                if resist_stats['总释放次数'] > 0:
                                    resist_info = f", 抵抗{resist_stats['被抵抗次数']}次({resist_stats['抵抗率']})"
                        
                        f.write(f"# {skill_name}: {self.skill_casts[skill_name]}次, 平均伤害: {avg_damage:.0f}, 平均法力: {avg_mana:.0f}{resist_info}\n")
                
            safe_print(f"✅ log文件已保存: {self.log_file}")
        except Exception as e:
            safe_print(f"关闭log文件失败: {e}")
    
    def _calculate_skill_damage(self, skill, player):
        """计算技能的预期伤害（用于统计）"""
        try:
            if not hasattr(skill, 'damage') or not skill.damage:
                return 0
            
            # 计算基础伤害（使用平均值）
            base_damage = (skill.damage.base_damage_min + skill.damage.base_damage_max) / 2
            
            # 法术强度加成
            spell_power = player.get_effective_stat_value("spell_power")
            total_damage = base_damage + (spell_power * skill.damage.spell_power_ratio)
            
            # 应用月怒天赋的法术伤害加成
            if hasattr(player, 'talent_manager') and player.talent_manager:
                spell_damage_multiplier = player.talent_manager.get_spell_damage_multiplier()
                total_damage *= spell_damage_multiplier
            
            # 考虑暴击率的平均伤害
            crit_chance = player.get_spell_crit_chance() / 100.0  # 转换为小数
            
            # 基础暴击倍数
            base_crit_multiplier = skill.damage.crit_multiplier  # 1.5
            crit_bonus = base_crit_multiplier - 1.0  # 0.5
            
            # 应用复仇天赋
            if hasattr(player, 'talent_manager') and player.talent_manager:
                vengeance_bonus = player.talent_manager.get_crit_damage_bonus()
                crit_bonus *= (1.0 + vengeance_bonus)
            
            final_crit_multiplier = 1.0 + crit_bonus
            
            # 平均伤害 = 非暴击伤害 * (1 - 暴击率) + 暴击伤害 * 暴击率
            average_damage = total_damage * (1 - crit_chance) + total_damage * final_crit_multiplier * crit_chance
            
            return average_damage
            
        except Exception as e:
            safe_print(f"计算技能伤害失败: {e}")
            return 0
    
    def _record_skill_damage(self, skill_name: str, damage_dealt: float, mana_cost: float, current_time: float, player_mana: float):
        """记录技能伤害统计"""
        self.skill_casts[skill_name] += 1
        self.skill_damage[skill_name] += damage_dealt
        self.skill_mana_cost[skill_name] += mana_cost
        self.total_casts += 1
        self.total_damage += damage_dealt
        self.total_mana_used += mana_cost
        
        # 输出技能完成日志
        log_message = f"[{current_time:6.1f}s] 🔥 {skill_name} -> 伤害: {damage_dealt:.0f} | 法力: {player_mana:.0f} (-{mana_cost:.0f})"
        if not self.quiet:
            safe_print(log_message)
        self._write_log(log_message)
    
    def on_skill_cast_finish(self, skill, player, target, current_time: float, result):
        """技能施法完成回调"""
        if result and isinstance(result, dict):
            skill_name = skill.name
            damage_dealt = result.get('damage', 0)
            is_crit = result.get('is_crit', False)
            
            # 显示暴击标记
            crit_mark = " ⚡暴击!" if is_crit else ""
            
            # 记录统计（法力已在开始施法时消耗）
            self.skill_casts[skill_name] += 1
            self.skill_damage[skill_name] += damage_dealt
            self.total_casts += 1
            self.total_damage += damage_dealt
            
            # 输出技能完成日志
            log_message = f"[{current_time:6.1f}s] 🔥 {skill_name} -> 伤害: {damage_dealt:.0f}{crit_mark} | 法力: {player.mana:.0f}"
            if not self.quiet:
                safe_print(log_message)
            self._write_log(log_message)
    
    def on_skill_finish(self, skill, result, current_time: float):
        """技能完成回调 - 记录伤害统计"""
        if result and isinstance(result, dict):
            skill_name = skill.name
            damage = result.get('damage', 0)
            is_crit = result.get('is_crit', False)
            
            # 记录伤害统计
            self.skill_casts[skill_name] += 1
            self.skill_damage[skill_name] += damage
            self.total_casts += 1
            self.total_damage += damage
            
            # 记录详细统计
            if is_crit:
                self.skill_crits[skill_name] += 1
                self.skill_crit_damage_total[skill_name] += damage
            else:
                self.skill_normal_hits[skill_name] += 1
                self.skill_normal_damage_total[skill_name] += damage
            
            # 更新最大/最小伤害
            if self.skill_max_damage[skill_name] == 0:  # 第一次记录
                self.skill_max_damage[skill_name] = damage
                self.skill_min_damage[skill_name] = damage
            else:
                self.skill_max_damage[skill_name] = max(self.skill_max_damage[skill_name], damage)
                self.skill_min_damage[skill_name] = min(self.skill_min_damage[skill_name], damage)
            
            # 更新暴击和普通伤害记录
            if is_crit:
                if self.skill_max_crit_damage[skill_name] == 0:  # 第一次暴击
                    self.skill_max_crit_damage[skill_name] = damage
                    self.skill_min_crit_damage[skill_name] = damage
                else:
                    self.skill_max_crit_damage[skill_name] = max(self.skill_max_crit_damage[skill_name], damage)
                    self.skill_min_crit_damage[skill_name] = min(self.skill_min_crit_damage[skill_name], damage)
            else:
                if self.skill_max_normal_damage[skill_name] == 0:  # 第一次普通命中
                    self.skill_max_normal_damage[skill_name] = damage
                    self.skill_min_normal_damage[skill_name] = damage
                else:
                    self.skill_max_normal_damage[skill_name] = max(self.skill_max_normal_damage[skill_name], damage)
                    self.skill_min_normal_damage[skill_name] = min(self.skill_min_normal_damage[skill_name], damage)
            
            # 显示暴击标记
            crit_mark = " ⚡暴击!" if is_crit else ""
            
        # 技能完成日志已由技能自身输出，这里只记录统计数据
        # (不重复输出技能完成日志)