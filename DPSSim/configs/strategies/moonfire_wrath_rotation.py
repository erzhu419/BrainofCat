"""
月火愤怒循环策略配置 - 策略代码实现
"""

def get_strategy_config():
    """获取月火愤怒循环策略配置"""
    return {
        "strategy_name": "月火愤怒循环策略",
        "description": "如果目标没有月火DOT就打月火，否则打愤怒",
        "strategy_type": "priority",
        "implementation": MoonfireWrathStrategy
    }

class MoonfireWrathStrategy:
    """月火愤怒循环策略实现"""
    
    def __init__(self):
        self.name = "月火愤怒循环策略"
    
    def decide_next_action(self, player, target, current_time):
        """决定下一个行动"""
        # 检查目标是否有月火DOT
        if self._should_cast_moonfire(target, current_time):
            # 优先施放月火术
            if player.mana >= 100:
                return {"skill": "月火术", "priority": 100}
        
        # 施放愤怒术
        if player.mana >= 50:
            return {"skill": "愤怒术", "priority": 90}
        
        return None
    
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
