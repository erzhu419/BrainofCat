"""
DOT平衡循环策略配置 - 策略代码实现
"""

def get_strategy_config():
    """获取DOT平衡循环策略配置"""
    return {
        "strategy_name": "DOT平衡循环策略",
        "description": "维持虫群术和月火术DOT，根据万物平衡buff选择星火或愤怒",
        "strategy_type": "priority",
        "implementation": DotBalanceStrategy
    }

class DotBalanceStrategy:
    """DOT平衡循环策略实现"""
    
    def __init__(self):
        self.name = "DOT平衡循环策略"
    
    def decide_next_action(self, player, target, current_time):
        """决定下一个行动"""
        # 优先级1: 虫群术DOT维持（最高优先级）
        if self._should_cast_insect_swarm(target, current_time):
            if player.mana >= 160:  # 虫群术法力消耗
                return {"skill": "虫群术", "priority": 100}
        
        # 优先级2: 月火术DOT维持
        if self._should_cast_moonfire(target, current_time):
            if player.mana >= 375:  # 月火术法力消耗
                return {"skill": "月火术", "priority": 90}
        
        # 优先级3: 根据buff状态选择填充法术
        # 检查日月蚀buff状态
        has_solar_eclipse = self._has_eclipse_buff(player, "日蚀")  # 奥术伤害增加
        has_lunar_eclipse = self._has_eclipse_buff(player, "月蚀")  # 自然伤害增加
        has_balance_buff = self._has_balance_buff(player)  # 万物平衡buff
        
        if has_balance_buff:
            # 有万物平衡buff时优先星火术（减少施法时间）
            if player.mana >= 340:  # 星火术法力消耗
                return {"skill": "星火术", "priority": 85}
        
        if has_solar_eclipse:
            # 有日蚀buff时优先奥术法术（星火术、月火术）
            if player.mana >= 340:  # 星火术法力消耗
                return {"skill": "星火术", "priority": 82}
        
        if has_lunar_eclipse:
            # 有月蚀buff时优先自然法术（愤怒术）
            if player.mana >= 210:  # 愤怒术法力消耗
                return {"skill": "愤怒术", "priority": 82}
        
        # 没有特殊buff时的默认选择
        if player.mana >= 210:  # 愤怒术法力消耗
            return {"skill": "愤怒术", "priority": 70}
        
        return None
    
    def _should_cast_insect_swarm(self, target, current_time):
        """判断是否应该施放虫群术 - 只有目标没有虫群DOT时才施放"""
        if not target or not hasattr(target, 'debuffs'):
            return True  # 没有debuff系统时，先施放虫群
        
        # 检查虫群DOT状态
        insect_swarm_dot = target.debuffs.get_buff("虫群术DOT")
        if not insect_swarm_dot:
            return True  # 没有虫群DOT，需要立即施放
        
        # 如果目标已有虫群DOT，则不需要重新施放
        return False
    
    def _should_cast_moonfire(self, target, current_time):
        """判断是否应该施放月火术 - 只有目标没有月火DOT时才施放"""
        if not target or not hasattr(target, 'debuffs'):
            return True  # 没有debuff系统时，先施放月火
        
        # 检查月火DOT状态
        moonfire_dot = target.debuffs.get_buff("月火术DOT")
        if not moonfire_dot:
            return True  # 没有月火DOT，需要立即施放
        
        # 如果目标已有月火DOT，则不需要重新施放
        return False
    
    def _has_balance_buff(self, player):
        """检查玩家是否有万物平衡相关的buff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        # 检查是否有"万物平衡"buff（虫群术DOT产生的buff）
        balance_buff = player.buffs.get_buff("万物平衡")
        return balance_buff is not None
    
    def _has_eclipse_buff(self, player, eclipse_type):
        """检查玩家是否有指定的日月蚀buff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        # 检查是否有指定的日月蚀buff
        eclipse_buff = player.buffs.get_buff(eclipse_type)
        return eclipse_buff is not None
