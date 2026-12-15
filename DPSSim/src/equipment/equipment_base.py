"""
装备系统基础类
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from enum import Enum

class EquipmentType(Enum):
    """装备类型枚举"""
    WEAPON = "weapon"
    ARMOR = "armor"
    ACCESSORY = "accessory"
    SET_BONUS = "set_bonus"

class EquipmentSlot(Enum):
    """装备槽位枚举"""
    MAIN_HAND = "main_hand"
    OFF_HAND = "off_hand"
    HEAD = "head"
    NECK = "neck"
    SHOULDER = "shoulder"
    CHEST = "chest"
    WAIST = "waist"
    LEGS = "legs"
    FEET = "feet"
    WRIST = "wrist"
    HANDS = "hands"
    FINGER_1 = "finger_1"
    FINGER_2 = "finger_2"
    TRINKET_1 = "trinket_1"
    TRINKET_2 = "trinket_2"
    BACK = "back"
    IDOL = "idol"  # 德鲁伊神像

class EquipmentEffect(ABC):
    """装备效果基类"""
    
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description
    
    @abstractmethod
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用装备效果"""
        pass
    
    @abstractmethod
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除装备效果"""
        pass

class StatModifierEffect(EquipmentEffect):
    """属性修改效果"""
    
    def __init__(self, name: str, description: str, stat_modifiers: Dict[str, float]):
        super().__init__(name, description)
        self.stat_modifiers = stat_modifiers
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用属性修改效果"""
        effects = {}
        for stat_name, modifier in self.stat_modifiers.items():
            if hasattr(player.stats, stat_name):
                old_value = getattr(player.stats, stat_name)
                new_value = old_value + modifier
                setattr(player.stats, stat_name, new_value)
                effects[stat_name] = {
                    "old_value": old_value,
                    "new_value": new_value,
                    "modifier": modifier
                }
        return effects
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除属性修改效果"""
        effects = {}
        for stat_name, modifier in self.stat_modifiers.items():
            if hasattr(player.stats, stat_name):
                old_value = getattr(player.stats, stat_name)
                new_value = old_value - modifier
                setattr(player.stats, stat_name, new_value)
                effects[stat_name] = {
                    "old_value": old_value,
                    "new_value": new_value,
                    "modifier": -modifier
                }
        return effects

class SkillModifierEffect(EquipmentEffect):
    """技能修改效果"""
    
    def __init__(self, name: str, description: str, skill_name: str, modifiers: Dict[str, Any]):
        super().__init__(name, description)
        self.skill_name = skill_name
        self.modifiers = modifiers
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用技能修改效果"""
        # 这个效果会在技能使用时动态计算
        return {"skill_modifier": self.skill_name, "modifiers": self.modifiers}
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除技能修改效果"""
        return {"skill_modifier": self.skill_name, "modifiers": {}}

class Equipment:
    """装备类"""
    
    def __init__(self, 
                 name: str, 
                 equipment_type: EquipmentType, 
                 slot: EquipmentSlot,
                 level: int = 60,
                 effects: List[EquipmentEffect] = None):
        self.name = name
        self.equipment_type = equipment_type
        self.slot = slot
        self.level = level
        self.effects = effects or []
        self.is_equipped = False
    
    def equip(self, player) -> Dict[str, Any]:
        """装备物品"""
        if self.is_equipped:
            return {"error": "物品已经装备"}
        
        applied_effects = {}
        for effect in self.effects:
            effect_result = effect.apply_effect(player)
            applied_effects[effect.name] = effect_result
        
        self.is_equipped = True
        return {"equipped": self.name, "effects": applied_effects}
    
    def unequip(self, player) -> Dict[str, Any]:
        """卸下物品"""
        if not self.is_equipped:
            return {"error": "物品未装备"}
        
        removed_effects = {}
        for effect in self.effects:
            effect_result = effect.remove_effect(player)
            removed_effects[effect.name] = effect_result
        
        self.is_equipped = False
        return {"unequipped": self.name, "effects": removed_effects}
    
    def get_description(self) -> str:
        """获取装备描述"""
        desc = f"{self.name} (等级 {self.level})\n"
        desc += f"类型: {self.equipment_type.value}\n"
        desc += f"槽位: {self.slot.value}\n"
        desc += "效果:\n"
        for effect in self.effects:
            desc += f"  - {effect.description}\n"
        return desc

class EquipmentSet:
    """套装类"""
    
    def __init__(self, name: str, pieces: List[Equipment], set_bonuses: Dict[int, List[EquipmentEffect]]):
        self.name = name
        self.pieces = pieces
        self.set_bonuses = set_bonuses  # {piece_count: [effects]}
        self.equipped_pieces = []
    
    def add_piece(self, piece: Equipment):
        """添加套装部件"""
        if piece in self.pieces and piece not in self.equipped_pieces:
            self.equipped_pieces.append(piece)
            return self._check_set_bonuses()
        return {}
    
    def remove_piece(self, piece: Equipment):
        """移除套装部件"""
        if piece in self.equipped_pieces:
            self.equipped_pieces.remove(piece)
            return self._check_set_bonuses()
        return {}
    
    def _check_set_bonuses(self) -> Dict[str, Any]:
        """检查套装奖励"""
        piece_count = len(self.equipped_pieces)
        bonuses = {}
        
        for required_pieces, effects in self.set_bonuses.items():
            if piece_count >= required_pieces:
                bonuses[f"{required_pieces}件套"] = [effect.description for effect in effects]
        
        return bonuses
