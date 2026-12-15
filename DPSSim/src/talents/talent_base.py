"""
天赋基础系统
定义天赋的基本结构和接口
"""
from enum import Enum
from dataclasses import dataclass
from typing import Dict, List, Optional, Any


class TalentType(Enum):
    """天赋类型"""
    PASSIVE = "passive"  # 被动天赋
    ACTIVE = "active"    # 主动天赋


class TalentTree(Enum):
    """天赋树"""
    BALANCE = "balance"        # 平衡系
    FERAL_COMBAT = "feral"     # 野性战斗系
    RESTORATION = "restoration"  # 恢复系


@dataclass
class TalentEffect:
    """天赋效果"""
    name: str
    description: str
    value: float
    max_rank: int = 5
    current_rank: int = 0
    
    def get_effect_value(self) -> float:
        """获取当前等级的效果值"""
        if self.current_rank == 0:
            return 0.0
        return self.value * self.current_rank / self.max_rank


class Talent:
    """天赋基类"""
    
    def __init__(self, name: str, talent_type: TalentType, talent_tree: TalentTree,
                 max_rank: int = 5, talent_id: int = 0):
        self.name = name
        self.talent_type = talent_type
        self.talent_tree = talent_tree
        self.max_rank = max_rank
        self.current_rank = 0
        self.talent_id = talent_id
        self.effects: List[TalentEffect] = []
    
    def add_rank(self, ranks: int = 1) -> bool:
        """增加天赋点数"""
        if self.current_rank + ranks <= self.max_rank:
            self.current_rank += ranks
            return True
        return False
    
    def set_rank(self, rank: int) -> bool:
        """设置天赋等级"""
        if 0 <= rank <= self.max_rank:
            self.current_rank = rank
            return True
        return False
    
    def is_maxed(self) -> bool:
        """是否满级"""
        return self.current_rank >= self.max_rank
    
    def get_description(self) -> str:
        """获取天赋描述"""
        if not self.effects:
            return f"{self.name} ({self.current_rank}/{self.max_rank})"
        
        desc = f"{self.name} ({self.current_rank}/{self.max_rank})\n"
        for effect in self.effects:
            current_value = effect.get_effect_value()
            if current_value > 0:
                desc += f"{effect.description}: {current_value:.1f}%\n"
        return desc.strip()
    
    def apply_effect(self, player, target=None, skill=None) -> Dict[str, Any]:
        """应用天赋效果"""
        # 子类实现具体效果
        return {}


class TalentManager:
    """天赋管理器"""
    
    def __init__(self):
        self.talents: Dict[str, Talent] = {}
        self.total_points = 0
        self.tree_points: Dict[TalentTree, int] = {
            TalentTree.BALANCE: 0,
            TalentTree.FERAL_COMBAT: 0,
            TalentTree.RESTORATION: 0
        }
    
    def add_talent(self, talent: Talent):
        """添加天赋"""
        self.talents[talent.name] = talent
    
    def set_talent_rank(self, talent_name: str, rank: int) -> bool:
        """设置天赋等级"""
        if talent_name in self.talents:
            talent = self.talents[talent_name]
            old_rank = talent.current_rank
            if talent.set_rank(rank):
                # 更新点数统计
                diff = rank - old_rank
                self.total_points += diff
                self.tree_points[talent.talent_tree] += diff
                return True
        return False
    
    def get_talent(self, talent_name: str) -> Optional[Talent]:
        """获取天赋"""
        return self.talents.get(talent_name)
    
    def get_talents_by_tree(self, tree: TalentTree) -> List[Talent]:
        """获取指定天赋树的所有天赋"""
        return [talent for talent in self.talents.values() if talent.talent_tree == tree]
    
    def get_talent_effects(self, effect_type: str = None) -> Dict[str, float]:
        """获取所有天赋效果"""
        effects = {}
        for talent in self.talents.values():
            if talent.current_rank > 0:
                talent_effects = talent.apply_effect(None)
                effects.update(talent_effects)
        return effects
    
    def get_summary(self) -> str:
        """获取天赋摘要"""
        summary = f"天赋总点数: {self.total_points}\n"
        for tree, points in self.tree_points.items():
            if points > 0:
                summary += f"{tree.value}: {points}点\n"
        
        summary += "\n激活的天赋:\n"
        for talent in self.talents.values():
            if talent.current_rank > 0:
                summary += f"- {talent.get_description()}\n"
        
        return summary
