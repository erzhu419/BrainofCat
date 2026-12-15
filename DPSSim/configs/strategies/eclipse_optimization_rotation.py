"""
日月蚀优化循环策略配置 - 策略代码实现
根据日月蚀buff和冷却debuff智能选择技能
"""

def get_strategy_config():
    """获取日月蚀优化循环策略配置"""
    return {
        "strategy_name": "日月蚀优化循环策略",
        "description": "根据日月蚀buff和冷却debuff智能选择技能，最大化伤害输出",
        "strategy_type": "priority",
        "implementation": EclipseOptimizationStrategy
    }

class EclipseOptimizationStrategy:
    """日月蚀优化循环策略实现"""
    
    def __init__(self):
        self.name = "日月蚀优化循环策略"
    
    def decide_next_action(self, player, target, current_time):
        """决定下一个行动"""

        # 0. 萨菲隆精华激活（最高优先级，CD好了就开）
        if hasattr(player, 'equipment_manager'):
            trinket_status = player.equipment_manager.get_trinket_status(current_time)
            if "萨菲隆精华" in trinket_status:
                status = trinket_status["萨菲隆精华"]
                if status.get("can_use", False) and not status.get("is_active", False):
                    return {"trinket": "萨菲隆精华", "priority": 1000}
            
            # 0.1. 短暂能量护符激活（第二优先级，CD好了就开）
            if "短暂能量护符" in trinket_status:
                status = trinket_status["短暂能量护符"]
                if status.get("can_use", False) and not status.get("is_active", False):
                    return {"trinket": "短暂能量护符", "priority": 999}

        # 优先级1: DOT维持（最高优先级）
        if self._should_cast_insect_swarm(target, current_time):
            if player.mana >= 160:  # 虫群术法力消耗
                return {"skill": "虫群术", "priority": 100}
        
        if self._should_cast_moonfire(target, current_time):
            if player.mana >= 140:  # 月火术法力消耗
                return {"skill": "月火术", "priority": 95}
        
        # 优先级2: 检查日月蚀buff状态
        has_solar_eclipse = self._has_eclipse_buff(player, "日蚀")  # 自然伤害增加
        has_lunar_eclipse = self._has_eclipse_buff(player, "月蚀")  # 奥术伤害增加
        
        if has_solar_eclipse:
            # 有日蚀buff时优先自然法术（愤怒术）
            if player.mana >= 210:
                return {"skill": "愤怒术", "priority": 90}
        
        if has_lunar_eclipse:
            # 有月蚀buff时优先奥术法术（星火术）
            if player.mana >= 340:
                return {"skill": "星火术", "priority": 90}
        
        # 优先级3: 检查冷却debuff状态来优化触发几率
        has_night_debuff = self._has_eclipse_debuff(player, "夜至")  # 无法触发日蚀
        has_day_debuff = self._has_eclipse_debuff(player, "昼至")   # 无法触发月蚀
        
        if has_night_debuff and not has_day_debuff:
            # 有夜至debuff（无法触发日蚀），用愤怒术触发月蚀
            if player.mana >= 210:
                return {"skill": "愤怒术", "priority": 85}
        
        if has_day_debuff and not has_night_debuff:
            # 有昼至debuff（无法触发月蚀），用星火术触发日蚀
            if player.mana >= 340:
                return {"skill": "星火术", "priority": 85}
        
        # 优先级4: 两个debuff都有或都没有时，按万物平衡buff决策
        has_balance_buff = self._has_balance_buff(player)
        
        if has_balance_buff:
            # 有万物平衡buff时优先星火术（减少施法时间）
            if player.mana >= 340:
                return {"skill": "星火术", "priority": 80}
        
        # 优先级5: 默认选择愤怒术
        if player.mana >= 210:
            return {"skill": "愤怒术", "priority": 70}
        
        return None
    
    def _should_cast_insect_swarm(self, target, current_time):
        """判断是否应该施放虫群术 - 只有目标没有虫群DOT时才施放"""
        if not target or not hasattr(target, 'debuffs'):
            return True
        
        insect_swarm_dot = target.debuffs.get_buff("虫群")
        return insect_swarm_dot is None
    
    def _should_cast_moonfire(self, target, current_time):
        """判断是否应该施放月火术 - 只有目标没有月火DOT时才施放"""
        if not target or not hasattr(target, 'debuffs'):
            return True
        
        moonfire_dot = target.debuffs.get_buff("月火")
        return moonfire_dot is None
    
    def _has_eclipse_buff(self, player, eclipse_type):
        """检查玩家是否有指定的日月蚀buff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        eclipse_buff = player.buffs.get_buff(eclipse_type)
        return eclipse_buff is not None
    
    def _has_eclipse_debuff(self, player, debuff_type):
        """检查玩家是否有指定的日月蚀冷却debuff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        eclipse_debuff = player.buffs.get_buff(debuff_type)
        return eclipse_debuff is not None
    
    def _has_balance_buff(self, player):
        """检查玩家是否有万物平衡buff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        balance_buff = player.buffs.get_buff("万物平衡")
        return balance_buff is not None
