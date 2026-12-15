"""
玩家属性系统
包含基础属性、装备属性和临时增益
"""
from dataclasses import dataclass
from typing import Dict, List
from enum import Enum


class StatType(Enum):
    """属性类型枚举"""
    STRENGTH = "strength"           # 力量
    AGILITY = "agility"            # 敏捷
    STAMINA = "stamina"            # 耐力
    INTELLECT = "intellect"        # 智力
    SPIRIT = "spirit"              # 精神
    ATTACK_POWER = "attack_power"  # 攻击强度
    SPELL_POWER = "spell_power"    # 法术强度
    CRIT_CHANCE = "crit_chance"    # 暴击率
    SPELL_CRIT_CHANCE = "spell_crit_chance"  # 法术暴击率
    HIT_CHANCE = "hit_chance"      # 命中率
    SPELL_HIT_CHANCE = "spell_hit_chance"    # 法术命中率
    HASTE = "haste"                # 急速
    SPELL_HASTE = "spell_haste"    # 法术急速
    ARMOR = "armor"                # 护甲
    MANA_REGEN = "mana_regen"      # 法力回复


@dataclass
class BaseStats:
    """基础属性结构"""
    strength: int = 0
    agility: int = 0
    stamina: int = 0
    intellect: int = 0
    spirit: int = 0


@dataclass
class CombatStats:
    """战斗属性结构"""
    attack_power: int = 0
    spell_power: int = 0
    crit_chance: float = 0.0      # 百分比，5.0 = 5%
    spell_crit_chance: float = 0.0  # 法术暴击率
    hit_chance: float = 0.0       # 百分比
    spell_hit_chance: float = 0.0   # 法术命中率
    haste: float = 0.0            # 百分比
    spell_haste: float = 0.0      # 法术急速
    armor: int = 0
    mana_regen: float = 0.0       # 法力回复


class PlayerStats:
    """玩家属性管理器"""
    
    def __init__(self):
        self.base_stats = BaseStats()
        self.combat_stats = CombatStats()
        self.stat_modifiers: Dict[str, float] = {}  # 属性修正器
        self._direct_set_stats: set = set()  # 记录直接设置的属性
        
    def set_base_stats(self, strength: int = 0, agility: int = 0, stamina: int = 0,
                      intellect: int = 0, spirit: int = 0):
        """设置基础属性"""
        self.base_stats.strength = strength
        self.base_stats.agility = agility
        self.base_stats.stamina = stamina
        self.base_stats.intellect = intellect
        self.base_stats.spirit = spirit
        self._calculate_combat_stats()
    
    def add_stat_modifier(self, modifier_name: str, stat_type: StatType, value: float):
        """添加属性修正器（百分比或固定值）"""
        key = f"{modifier_name}_{stat_type.value}"
        self.stat_modifiers[key] = value
        self._calculate_combat_stats()
    
    def remove_stat_modifier(self, modifier_name: str, stat_type: StatType):
        """移除属性修正器"""
        key = f"{modifier_name}_{stat_type.value}"
        if key in self.stat_modifiers:
            del self.stat_modifiers[key]
            self._calculate_combat_stats()
    
    def _calculate_combat_stats(self):
        """计算最终战斗属性"""
        # 保存直接设置的基础属性值（不包括修正器）
        if not hasattr(self, '_base_values'):
            self._base_values = {}
        
        # 首次设置时保存基础值
        for stat_name in self._direct_set_stats:
            if stat_name not in self._base_values and hasattr(self.combat_stats, stat_name):
                self._base_values[stat_name] = getattr(self.combat_stats, stat_name)
        
        # 重置战斗属性为基础值
        self.combat_stats.attack_power = 0
        self.combat_stats.spell_power = 0
        self.combat_stats.crit_chance = 0
        self.combat_stats.spell_crit_chance = 0
        self.combat_stats.hit_chance = 0
        self.combat_stats.spell_hit_chance = 0
        self.combat_stats.haste = 0
        self.combat_stats.spell_haste = 0
        self.combat_stats.mana_regen = 0
        
        # 恢复基础属性值
        for stat_name, value in self._base_values.items():
            setattr(self.combat_stats, stat_name, value)
        
        # 应用修正器（来自buff等）
        for key, value in self.stat_modifiers.items():
            if "attack_power" in key:
                self.combat_stats.attack_power += value
            elif "spell_power" in key:
                self.combat_stats.spell_power += value
            elif "crit_chance" in key:
                self.combat_stats.crit_chance += value
            elif "spell_crit_chance" in key:
                self.combat_stats.spell_crit_chance += value
            elif "hit_chance" in key:
                self.combat_stats.hit_chance += value
            elif "spell_hit_chance" in key:
                self.combat_stats.spell_hit_chance += value
            elif "spell_haste" in key:  # 必须在"haste"之前检查
                self.combat_stats.spell_haste += value
            elif "haste" in key:
                self.combat_stats.haste += value
            elif "mana_regen" in key:
                self.combat_stats.mana_regen += value
        
        # 应用直接设置的属性（来自模板等）
        if hasattr(self, 'spell_crit_chance') and self.spell_crit_chance > 0:
            self.combat_stats.spell_crit_chance = self.spell_crit_chance
        
        # 注意：spell_power等属性现在直接在combat_stats中设置，不需要额外处理
        # 移除spell_haste的覆盖逻辑，因为这会覆盖修正器的效果
            
        # spell_hit_chance 由 Player 类设置，这里不需要检查
    
    def get_effective_stat(self, stat_type: StatType) -> float:
        """获取指定属性的最终值"""
        if stat_type == StatType.ATTACK_POWER:
            return self.combat_stats.attack_power
        elif stat_type == StatType.SPELL_POWER:
            return self.combat_stats.spell_power
        elif stat_type == StatType.CRIT_CHANCE:
            return self.combat_stats.crit_chance
        elif stat_type == StatType.SPELL_CRIT_CHANCE:
            return self.combat_stats.spell_crit_chance
        elif stat_type == StatType.HIT_CHANCE:
            return self.combat_stats.hit_chance
        elif stat_type == StatType.SPELL_HIT_CHANCE:
            return self.combat_stats.spell_hit_chance
        elif stat_type == StatType.HASTE:
            return self.combat_stats.haste
        elif stat_type == StatType.SPELL_HASTE:
            return self.combat_stats.spell_haste
        elif stat_type == StatType.MANA_REGEN:
            return self.combat_stats.mana_regen
        elif stat_type == StatType.STRENGTH:
            return self.base_stats.strength
        elif stat_type == StatType.AGILITY:
            return self.base_stats.agility
        elif stat_type == StatType.STAMINA:
            return self.base_stats.stamina
        elif stat_type == StatType.INTELLECT:
            return self.base_stats.intellect
        elif stat_type == StatType.SPIRIT:
            return self.base_stats.spirit
        else:
            return 0.0
    
    def get_stats_summary(self) -> Dict[str, float]:
        """获取属性总览"""
        return {
            "力量": self.base_stats.strength,
            "敏捷": self.base_stats.agility,
            "耐力": self.base_stats.stamina,
            "智力": self.base_stats.intellect,
            "精神": self.base_stats.spirit,
            "攻击强度": self.combat_stats.attack_power,
            "法术强度": self.combat_stats.spell_power,
            "物理暴击率": round(self.combat_stats.crit_chance, 2),
            "法术暴击率": round(self.combat_stats.spell_crit_chance, 2),
            "物理命中率": round(self.combat_stats.hit_chance, 2),
            "法术命中率": round(self.combat_stats.spell_hit_chance, 2),
            "物理极速": round(self.combat_stats.haste, 2),
            "法术极速": round(self.combat_stats.spell_haste, 2),
            "法力回复": round(self.combat_stats.mana_regen, 2)
        }

