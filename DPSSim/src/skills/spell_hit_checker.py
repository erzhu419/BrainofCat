"""
统一的法术命中检查工具
所有法术都使用相同的命中检查逻辑
"""

import random
from src.player.player_stats import StatType
from src.utils.logger import safe_print

class SpellHitChecker:
    """统一的法术命中检查器"""
    
    @staticmethod
    def check_spell_hit(player, skill_name: str) -> bool:
        """统一的法术命中检查方法
        
        命中规则：
        - 16点命中为满命中，1%抵抗率
        - 15点命中为2%抵抗率
        - 超过16点不会消除1%抵抗率
        
        Args:
            player: 玩家对象
            skill_name: 技能名称
            
        Returns:
            bool: True表示命中，False表示抵抗
        """
        # 获取玩家法术命中等级
        hit_rating = 0
        if hasattr(player, 'stats'):
            hit_rating = player.stats.get_effective_stat(StatType.SPELL_HIT_CHANCE)
        
        # 计算抵抗率（WoW 1.12版本规则）
        # 63级boss基础抵抗率17%，每点命中等级减少1%抵抗率
        base_resist = 17.0  # 63级boss基础抵抗率
        resist_chance = max(1.0, base_resist - hit_rating)  # 最低1%抵抗率
        
        # 随机检查是否命中
        roll = random.uniform(0, 100)
        is_hit = roll >= resist_chance
        
        # 调试信息 - 为每个技能单独计数
        debug_key = f'_hit_debug_count_{skill_name}'
        if not hasattr(player, debug_key):
            setattr(player, debug_key, 0)
        debug_count = getattr(player, debug_key)
        if debug_count < 3:
            safe_print(f"[DEBUG] {skill_name} 命中检查: 命中等级={hit_rating}, 抵抗率={resist_chance:.1f}%, 随机数={roll:.1f}, 结果={'命中' if is_hit else '抵抗'}")
            setattr(player, debug_key, debug_count + 1)
        
        return is_hit
