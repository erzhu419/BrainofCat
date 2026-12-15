"""
技能基础系统
定义技能的基本结构和行为
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Callable, Any
from enum import Enum
import time


class SkillType(Enum):
    """技能类型"""
    INSTANT = "instant"        # 瞬发技能
    CAST_TIME = "cast_time"    # 施法时间技能
    CHANNEL = "channel"        # 引导技能
    PASSIVE = "passive"        # 被动技能


class DamageType(Enum):
    """伤害类型"""
    PHYSICAL = "physical"      # 物理伤害
    MAGIC = "magic"           # 法术伤害
    FIRE = "fire"             # 火焰伤害
    FROST = "frost"           # 冰霜伤害
    NATURE = "nature"         # 自然伤害
    SHADOW = "shadow"         # 暗影伤害
    HOLY = "holy"             # 神圣伤害
    ARCANE = "arcane"         # 奥术伤害


class ResourceType(Enum):
    """资源类型"""
    MANA = "mana"             # 法力
    RAGE = "rage"             # 怒气
    ENERGY = "energy"         # 能量
    NONE = "none"             # 无消耗


@dataclass
class SkillCost:
    """技能消耗"""
    resource_type: ResourceType
    amount: int
    
    
@dataclass
class SkillDamage:
    """技能伤害"""
    damage_type: DamageType
    base_damage_min: float      # 最小基础伤害
    base_damage_max: float      # 最大基础伤害
    weapon_damage_percent: float = 0.0  # 武器伤害百分比
    attack_power_ratio: float = 0.0     # 攻击强度系数
    spell_power_ratio: float = 0.0      # 法术强度系数
    crit_multiplier: float = 2.0        # 暴击倍数
    
    # 向后兼容的属性
    @property
    def base_damage(self) -> float:
        """获取基础伤害中值（向后兼容）"""
        return (self.base_damage_min + self.base_damage_max) / 2


class Skill:
    """技能基类"""
    
    def __init__(self, name: str, skill_type: SkillType):
        self.name = name
        self.skill_type = skill_type
        self.level = 1
        self.max_level = 1
        
        # 基础属性
        self.cooldown = 0.0           # 冷却时间（秒）
        self.cast_time = 0.0          # 施法时间（秒）
        self.channel_duration = 0.0   # 引导持续时间（秒）
        self.channel_ticks = 0        # 引导跳跃次数
        self.global_cooldown = True   # 是否触发公共冷却
        
        # 消耗和伤害
        self.cost: Optional[SkillCost] = None
        self.damage: Optional[SkillDamage] = None
        
        # 状态追踪
        self.last_used = -9999.0  # 设置为很早的时间，确保技能在游戏开始时可用
        self.is_casting = False
        self.cast_start_time = 0.0
        self.is_channeling = False
        self.channel_start_time = 0.0
        self.channel_current_tick = 0
        
        # 抵抗统计
        self.total_casts = 0      # 总释放次数
        self.resisted_casts = 0   # 被抵抗次数
        
        # 回调函数
        self.on_cast_start: Optional[Callable] = None
        self.on_cast_finish: Optional[Callable] = None
        self.on_channel_tick: Optional[Callable] = None
        self.on_cooldown_ready: Optional[Callable] = None
    
    def can_use(self, player, current_time: float) -> bool:
        """检查技能是否可以使用 - 根据天赋、人物属性、目标状态综合判断"""
        # 检查1: 技能冷却时间
        remaining_cooldown = self.cooldown - (current_time - self.last_used)
        if remaining_cooldown > 0:
            return False
        
        # 检查2: 全局冷却时间（GCD）
        if player.global_cooldown > 0 and self.global_cooldown:
            return False
        
        # 检查3: 全局施法状态 - 如果玩家正在施法，不能开始新的施法
        if player.is_casting:
            return False
        
        # 检查4: 资源消耗（考虑天赋影响）
        if self.cost:
            actual_cost = self.cost.amount
            
            # 如果是法力消耗，考虑天赋减少效果
            if self.cost.resource_type == ResourceType.MANA:
                if hasattr(player, 'talent_manager') and player.talent_manager:
                    mana_multiplier = player.talent_manager.get_mana_cost_multiplier()
                    actual_cost = int(actual_cost * mana_multiplier)
                
                if player.mana < actual_cost:
                    return False
                    
            elif self.cost.resource_type == ResourceType.RAGE:
                if player.rage < actual_cost:
                    return False
        
        # 检查5: 玩家状态（如果需要的话）
        if not player.is_alive:
            return False
        
        return True
    
    def apply_haste_to_cast_time(self, base_cast_time: float, player) -> float:
        """应用极速效果到施法时间
        
        Args:
            base_cast_time: 基础施法时间
            player: 玩家对象
            
        Returns:
            应用极速后的施法时间
        """
        if base_cast_time <= 0:
            return base_cast_time
        
        # 获取法术极速百分比
        spell_haste = 0.0
        if hasattr(player, 'get_spell_haste_rating'):
            spell_haste = player.get_spell_haste_rating()
        
        # 极速公式：新施法时间 = 原施法时间 / (1 + 极速百分比/100)
        # 例如：10%极速 = 原时间 / 1.1
        if spell_haste > 0:
            haste_multiplier = 1.0 + (spell_haste / 100.0)
            return base_cast_time / haste_multiplier
        
        return base_cast_time
    
    def start_cast(self, player, target, current_time: float) -> bool:
        """开始施法"""
        if not self.can_use(player, current_time):
            return False
        
        # 消耗资源
        if self.cost:
            if self.cost.resource_type == ResourceType.MANA:
                player.spend_mana(self.cost.amount)
            elif self.cost.resource_type == ResourceType.RAGE:
                player.spend_rage(self.cost.amount)
        
        # 根据技能类型处理
        if self.skill_type == SkillType.INSTANT:
            # 瞬发技能立即生效
            self._execute_effect(player, target, current_time)
            self.last_used = current_time
            if self.global_cooldown:
                player.trigger_gcd()
        
        elif self.skill_type == SkillType.CAST_TIME:
            # 开始施法 - 使用玩家的全局施法状态
            if not player.start_casting(self.name, self.cast_time, current_time):
                return False  # 无法开始施法（可能已经在施法状态）
            
            # 同时设置技能自身的施法状态（用于兼容性）
            self.is_casting = True
            self.cast_start_time = current_time
            
            # 施法技能在开始施法时触发GCD
            if self.global_cooldown:
                player.trigger_gcd()
            
            if self.on_cast_start:
                self.on_cast_start(self, player, target)
        
        elif self.skill_type == SkillType.CHANNEL:
            # 开始引导
            self.is_channeling = True
            self.channel_start_time = current_time
            self.channel_current_tick = 0
            if self.global_cooldown:
                player.trigger_gcd()
        
        return True
    
    def update(self, player, target, current_time: float):
        """更新技能状态"""
        # 处理施法
        if self.is_casting:
            if current_time - self.cast_start_time >= self.cast_time:
                self._finish_cast(player, target, current_time)
        
        # 处理引导
        if self.is_channeling:
            self._update_channel(player, target, current_time)
    
    def _finish_cast(self, player, target, current_time: float):
        """完成施法"""
        # 同步玩家的施法状态
        player.finish_casting()
        
        # 设置技能自身的施法状态
        self.is_casting = False
        result = self._execute_effect(player, target, current_time)
        self.last_used = current_time
        
        # GCD已在开始施法时触发，这里不再重复触发
        
        # 通知策略管理器技能完成
        if hasattr(player, 'strategy_manager') and result:
            player.strategy_manager.on_skill_finish(self, result, current_time)
        
        if self.on_cast_finish:
            self.on_cast_finish(self, player, target)
        
        return result
    
    def _update_channel(self, player, target, current_time: float):
        """更新引导技能"""
        if not self.is_channeling:
            return
        
        channel_elapsed = current_time - self.channel_start_time
        
        # 检查引导是否结束
        if channel_elapsed >= self.channel_duration:
            self.is_channeling = False
            self.last_used = current_time
            return
        
        # 计算当前应该在第几跳
        if self.channel_ticks > 0:
            tick_interval = self.channel_duration / self.channel_ticks
            expected_tick = int(channel_elapsed / tick_interval)
            
            if expected_tick > self.channel_current_tick:
                self.channel_current_tick = expected_tick
                self._execute_effect(player, target, current_time)
                
                if self.on_channel_tick:
                    self.on_channel_tick(self, player, target, self.channel_current_tick)
    
    def _execute_effect(self, player, target, current_time: float):
        """执行技能效果（需要子类重写）"""
        pass
    
    def interrupt(self):
        """打断技能"""
        self.is_casting = False
        self.is_channeling = False
    
    def get_remaining_cooldown(self, current_time: float) -> float:
        """获取剩余冷却时间"""
        remaining = self.cooldown - (current_time - self.last_used)
        return max(0, remaining)
    
    def is_on_cooldown(self, current_time: float) -> bool:
        """检查是否在冷却中"""
        return self.get_remaining_cooldown(current_time) > 0
    
    def get_skill_info(self, current_time: float) -> Dict[str, Any]:
        """获取技能信息"""
        info = {
            "名称": self.name,
            "类型": self.skill_type.value,
            "等级": self.level,
            "冷却时间": f"{self.cooldown}秒",
            "剩余冷却": f"{self.get_remaining_cooldown(current_time):.1f}秒"
        }
        
        if self.cast_time > 0:
            info["施法时间"] = f"{self.cast_time}秒"
        
        if self.cost:
            info["消耗"] = f"{self.cost.amount} {self.cost.resource_type.value}"
        
        if self.damage:
            info["伤害类型"] = self.damage.damage_type.value
            info["基础伤害"] = self.damage.base_damage
        
        return info
    
    def get_resist_stats(self) -> Dict[str, Any]:
        """获取抵抗统计信息"""
        resist_rate = (self.resisted_casts / self.total_casts * 100) if self.total_casts > 0 else 0.0
        return {
            "总释放次数": self.total_casts,
            "被抵抗次数": self.resisted_casts,
            "抵抗率": f"{resist_rate:.1f}%"
        }
