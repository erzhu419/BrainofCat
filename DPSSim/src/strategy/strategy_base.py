"""
攻击策略基础系统
定义攻击策略的基本结构和决策逻辑
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple
from enum import Enum
import time


class StrategyType(Enum):
    """策略类型"""
    PRIORITY = "priority"      # 优先级策略
    ROTATION = "rotation"      # 循环策略
    REACTIVE = "reactive"      # 反应性策略
    CUSTOM = "custom"          # 自定义策略


class ActionType(Enum):
    """行动类型"""
    CAST_SKILL = "cast_skill"        # 释放技能
    WAIT = "wait"                    # 等待
    AUTO_ATTACK = "auto_attack"      # 自动攻击
    BUFF_MAINTAIN = "buff_maintain"  # 维持Buff
    RESOURCE_MANAGE = "resource_manage"  # 资源管理
    ACTIVATE_TRINKET = "activate_trinket"  # 激活饰品


class StrategyAction:
    """策略行动"""
    
    def __init__(self, action_type: ActionType, target_name: str = "", 
                 priority: int = 100, conditions: Dict = None):
        self.action_type = action_type
        self.target_name = target_name  # 技能名称或目标名称
        self.priority = priority        # 优先级（数字越小优先级越高）
        self.conditions = conditions or {}  # 执行条件
        self.cooldown = 0.0            # 行动冷却
        self.last_used = 0.0           # 上次使用时间


class StrategyBase(ABC):
    """策略基类"""
    
    def __init__(self, name: str, strategy_type: StrategyType):
        self.name = name
        self.strategy_type = strategy_type
        self.is_active = True
        self.actions: List[StrategyAction] = []
        
        # 统计信息
        self.actions_executed = 0
        self.total_time = 0.0
        self.start_time = 0.0
    
    @abstractmethod
    def decide_next_action(self, player, target, current_time: float) -> Optional[StrategyAction]:
        """决定下一个行动"""
        pass
    
    def add_action(self, action: StrategyAction):
        """添加行动到策略"""
        self.actions.append(action)
    
    def remove_action(self, action_index: int):
        """移除行动"""
        if 0 <= action_index < len(self.actions):
            del self.actions[action_index]
    
    def check_conditions(self, action: StrategyAction, player, target, 
                        current_time: float) -> bool:
        """检查行动执行条件"""
        conditions = action.conditions
        
        # 检查冷却时间
        if current_time - action.last_used < action.cooldown:
            return False
        
        # 检查玩家生命值百分比
        if "min_health_percent" in conditions:
            player_hp_percent = (player.health / player.max_health) * 100
            if player_hp_percent < conditions["min_health_percent"]:
                return False
        
        # 检查玩家法力值
        if "min_mana" in conditions:
            if player.mana < conditions["min_mana"]:
                return False
        
        # 检查玩家怒气值
        if "min_rage" in conditions:
            if player.rage < conditions["min_rage"]:
                return False
        
        # 检查目标生命值百分比
        if "target_health_percent" in conditions:
            target_hp_percent = target.get_health_percentage()
            min_hp, max_hp = conditions["target_health_percent"]
            if not (min_hp <= target_hp_percent <= max_hp):
                return False
        
        # 检查Buff状态
        if "required_buffs" in conditions:
            for buff_name in conditions["required_buffs"]:
                if not player.buffs.has_buff(buff_name):
                    return False
        
        # 检查Debuff状态
        if "required_debuffs" in conditions:
            for debuff_name in conditions["required_debuffs"]:
                if not target.debuffs.has_buff(debuff_name):
                    return False
        
        # 检查不能有的Buff
        if "forbidden_buffs" in conditions:
            for buff_name in conditions["forbidden_buffs"]:
                if player.buffs.has_buff(buff_name):
                    return False
        
        return True
    
    def execute_action(self, action: StrategyAction, player, target, 
                      skill_manager, current_time: float) -> bool:
        """执行行动"""
        if action.action_type == ActionType.CAST_SKILL:
            skill = skill_manager.get_skill(action.target_name)
            if skill and skill.can_use(player, current_time):
                success = skill.start_cast(player, target, current_time)
                if success:
                    action.last_used = current_time
                    self.actions_executed += 1
                    return True
        
        elif action.action_type == ActionType.AUTO_ATTACK:
            # 实现自动攻击逻辑
            if player.can_use_ability():
                # 简单的自动攻击伤害计算
                auto_attack_damage = player.get_effective_attack_power() / 14
                from src.skills.skill_base import DamageType
                target.take_damage(auto_attack_damage, 
                                 DamageType.PHYSICAL,
                                 skill_name="自动攻击")
                player.trigger_gcd(1.5)  # 自动攻击也有GCD
                action.last_used = current_time
                self.actions_executed += 1
                return True
        
        elif action.action_type == ActionType.WAIT:
            # 等待指定时间
            wait_time = action.conditions.get("wait_time", 0.1)
            if current_time - action.last_used >= wait_time:
                action.last_used = current_time
                return True
        
        elif action.action_type == ActionType.ACTIVATE_TRINKET:
            # 激活饰品
            trinket_name = action.target_name
            if hasattr(player, 'equipment_manager'):
                result = player.equipment_manager.activate_trinket(trinket_name, player, current_time)
                if "error" not in result:
                    action.last_used = current_time
                    self.actions_executed += 1
                    return True
        
        return False
    
    def start_strategy(self, current_time: float):
        """开始策略"""
        self.start_time = current_time
        self.is_active = True
    
    def stop_strategy(self, current_time: float):
        """停止策略"""
        self.is_active = False
        self.total_time += current_time - self.start_time
    
    def get_strategy_stats(self) -> Dict:
        """获取策略统计"""
        return {
            "策略名称": self.name,
            "策略类型": self.strategy_type.value,
            "执行状态": "激活" if self.is_active else "停止",
            "执行次数": self.actions_executed,
            "总运行时间": f"{self.total_time:.1f}秒"
        }


class PriorityStrategy(StrategyBase):
    """优先级策略"""
    
    def __init__(self, name: str):
        super().__init__(name, StrategyType.PRIORITY)
    
    def decide_next_action(self, player, target, current_time: float) -> Optional[StrategyAction]:
        """根据优先级决定下一个行动"""
        # 按优先级排序（数字越小优先级越高）
        sorted_actions = sorted(self.actions, key=lambda x: x.priority)
        
        for action in sorted_actions:
            if self.check_conditions(action, player, target, current_time):
                return action
        
        return None


class RotationStrategy(StrategyBase):
    """循环策略"""
    
    def __init__(self, name: str):
        super().__init__(name, StrategyType.ROTATION)
        self.current_index = 0
        self.loop_count = 0
    
    def decide_next_action(self, player, target, current_time: float) -> Optional[StrategyAction]:
        """按循环顺序决定下一个行动"""
        if not self.actions:
            return None
        
        # 从当前位置开始查找可执行的行动
        original_index = self.current_index
        
        while True:
            action = self.actions[self.current_index]
            
            if self.check_conditions(action, player, target, current_time):
                # 找到可执行的行动，更新索引
                self.current_index = (self.current_index + 1) % len(self.actions)
                if self.current_index == 0:
                    self.loop_count += 1
                return action
            
            # 移动到下一个行动
            self.current_index = (self.current_index + 1) % len(self.actions)
            
            # 如果回到起始位置，说明没有可执行的行动
            if self.current_index == original_index:
                break
        
        return None


class ReactiveStrategy(StrategyBase):
    """反应性策略"""
    
    def __init__(self, name: str):
        super().__init__(name, StrategyType.REACTIVE)
        self.state_history: List[Dict] = []
        self.max_history = 10  # 保留最近10个状态
    
    def decide_next_action(self, player, target, current_time: float) -> Optional[StrategyAction]:
        """根据当前状态和历史做出反应"""
        # 记录当前状态
        current_state = {
            "time": current_time,
            "player_health_percent": (player.health / player.max_health) * 100,
            "player_mana": player.mana,
            "player_rage": player.rage,
            "target_health_percent": target.get_health_percentage(),
            "player_buffs": list(player.buffs.active_buffs.keys()),
            "target_debuffs": list(target.debuffs.active_buffs.keys())
        }
        
        self.state_history.append(current_state)
        if len(self.state_history) > self.max_history:
            self.state_history.pop(0)
        
        # 根据状态变化做出反应
        best_action = None
        highest_priority = float('inf')
        
        for action in self.actions:
            if self.check_conditions(action, player, target, current_time):
                # 计算反应性优先级
                reactive_priority = self._calculate_reactive_priority(
                    action, current_state, player, target)
                
                if reactive_priority < highest_priority:
                    highest_priority = reactive_priority
                    best_action = action
        
        return best_action
    
    def _calculate_reactive_priority(self, action: StrategyAction, current_state: Dict,
                                   player, target) -> float:
        """计算反应性优先级"""
        priority = action.priority
        
        # 根据生命值调整优先级
        if action.action_type == ActionType.CAST_SKILL:
            player_hp_percent = current_state["player_health_percent"]
            target_hp_percent = current_state["target_health_percent"]
            
            # 生命值低时提高治疗技能优先级
            if "治疗" in action.target_name and player_hp_percent < 50:
                priority -= 50
            
            # 目标生命值低时提高爆发技能优先级
            if target_hp_percent < 20 and "斩杀" in action.target_name:
                priority -= 100
            
            # 资源充足时提高消耗技能优先级
            if player.rage > 80 and "消耗怒气" in action.conditions:
                priority -= 30
        
        return priority
