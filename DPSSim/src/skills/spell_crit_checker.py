"""
统一的法术暴击检查工具
所有法术都使用相同的暴击检查逻辑
"""
import random
from typing import Dict, Any, Optional
from src.utils.logger import safe_print

class SpellCritChecker:
    """
    提供统一的法术暴击检查方法，遵循WoW 1.12版本规则。
    """
    
    @staticmethod
    def check_spell_crit(player, skill_name: str, crit_bonus: float = 0.0, 
                        current_time: float = None, log_callback=None) -> Dict[str, Any]:
        """检查法术暴击
        
        暴击规则：
        - 使用玩家的基础暴击率
        - 可以添加额外的暴击率加成
        - 返回暴击结果和相关信息
        
        Args:
            player: 玩家对象
            skill_name: 技能名称
            crit_bonus: 额外的暴击率加成（百分比）
            current_time: 当前时间（用于日志）
            log_callback: 日志回调函数
            
        Returns:
            Dict[str, Any]: 包含暴击结果的字典
        """
        
        # 获取玩家基础暴击率
        base_crit_chance = 0.0
        if hasattr(player, 'get_spell_crit_chance'):
            base_crit_chance = player.get_spell_crit_chance()
        else:
            # 备用方案
            base_crit_chance = getattr(player.stats, 'spell_crit_chance', 35.0)
        
        # 应用额外暴击率加成
        final_crit_chance = base_crit_chance + crit_bonus
        
        # 生成随机数进行暴击检查
        crit_roll = random.random() * 100
        is_crit = crit_roll < final_crit_chance
        
        # 调试信息 - 为每个技能单独计数
        debug_key = f'_crit_debug_count_{skill_name}'
        if not hasattr(player, debug_key):
            setattr(player, debug_key, 0)
        debug_count = getattr(player, debug_key)
        
        # 生成日志消息
        crit_text = "✓暴击!" if is_crit else "普通命中"
        log_msg = f"[{current_time:7.2f}s] 🎯 {skill_name}暴击检定: {crit_roll:.1f} vs {final_crit_chance:.1f}% {crit_text}"
        
        # 输出日志
        if debug_count < 3:  # 只打印前3次，避免日志过多
            safe_print(log_msg)
            setattr(player, debug_key, debug_count + 1)
        
        # 调用日志回调
        if log_callback:
            log_callback(log_msg)
        
        return {
            "is_crit": is_crit,
            "crit_roll": crit_roll,
            "crit_chance": final_crit_chance,
            "base_crit_chance": base_crit_chance,
            "crit_bonus": crit_bonus,
            "log_message": log_msg
        }
    
    @staticmethod
    def calculate_crit_damage_multiplier(player, base_crit_multiplier: float = 1.5) -> float:
        """计算暴击伤害倍数
        
        Args:
            player: 玩家对象
            base_crit_multiplier: 基础暴击倍数（默认1.5）
            
        Returns:
            float: 最终暴击伤害倍数
        """
        # 计算暴击伤害加成
        crit_bonus = base_crit_multiplier - 1.0  # 0.5 (增加的部分)
        
        # 检查复仇天赋加成
        if hasattr(player, 'talent_manager') and player.talent_manager:
            vengeance_talent = player.talent_manager.get_talent("复仇")
            if vengeance_talent and vengeance_talent.current_rank > 0:
                vengeance_bonus = vengeance_talent.get_crit_damage_bonus()
                # 复仇天赋让增加的部分翻倍：0.5 * (1 + 1.0) = 1.0
                crit_bonus *= (1.0 + vengeance_bonus)
        
        # 计算最终暴击倍数
        final_crit_multiplier = 1.0 + crit_bonus  # 1.0 + 1.0 = 2.0 (有复仇天赋时)
        
        return final_crit_multiplier
