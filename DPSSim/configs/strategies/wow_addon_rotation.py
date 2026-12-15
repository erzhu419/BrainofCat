"""
WoW插件战斗策略配置 - 基于AutoCat CatBird.lua的BirdCombatFlow逻辑
参考真实游戏插件的战斗优先级和决策逻辑
"""

def get_strategy_config():
    """获取WoW插件战斗策略配置"""
    return {
        "strategy_name": "WoW插件战斗策略",
        "description": "基于AutoCat插件的真实战斗逻辑，智能处理Eclipse状态和buff优先级",
        "strategy_type": "priority",
        "implementation": WowAddonRotationStrategy
    }

class WowAddonRotationStrategy:
    """WoW插件战斗策略实现 - 基于CatBird.lua的BirdCombatFlow"""
    
    def __init__(self):
        self.name = "WoW插件战斗策略"
        self.execute_threshold = 20.0  # 斩杀阶段血量百分比阈值
    
    def decide_next_action(self, player, target, current_time):
        """决定下一个行动 - 基于AutoCat插件逻辑"""
        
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
        
        # 1. 斩杀阶段逻辑（目标血量 <= 20%）
        # 训练木桩是无限血量，跳过斩杀阶段
        if target.max_health == float('inf'):
            target_health_percent = 100.0
        else:
            target_health_percent = (target.health / target.max_health) * 100
        if target_health_percent <= self.execute_threshold:
            if self._has_balance_buff(player):
                # 有万物平衡，打星火术（愤怒有弹道时间）
                if player.mana >= 340:
                    return {"skill": "星火术", "priority": 100}
            else:
                # 斩杀阶段打愤怒
                if player.mana >= 210:
                    return {"skill": "愤怒术", "priority": 100}
        
        # 2. DOT维护（最高优先级）
        # 虫群没了补虫群
        if self._should_cast_insect_swarm(target, current_time):
            if player.mana >= 160:
                return {"skill": "虫群术", "priority": 100}
        
        # 月火没了补月火
        if self._should_cast_moonfire(target, current_time):
            if player.mana >= 140:
                return {"skill": "月火术", "priority": 99}
        
        # 3. Eclipse状态检查（第二优先级）
        has_solar_eclipse = self._has_eclipse_buff(player, "日蚀")
        has_lunar_eclipse = self._has_eclipse_buff(player, "月蚀")
        
        if has_solar_eclipse:
            # 日蚀期间：自然伤害增加，专注愤怒术
            # 在日蚀快结束时检查是否需要补充虫群术
            solar_time_left = self._get_buff_time_left(player, "日蚀", current_time)
            if solar_time_left and solar_time_left > 0:
                # 计算愤怒术实际施法时间（考虑天赋和buff减免）
                wrath_cast_time = 2.0  # 基础施法时间
                
                # 检查强化愤怒天赋（满级减少0.5秒）
                if hasattr(player, 'talent_manager') and player.talent_manager:
                    wrath_talent_reduction = player.talent_manager.get_wrath_cast_time_reduction()
                    wrath_cast_time -= wrath_talent_reduction
                
                # 检查自然恩典buff（减少0.5秒）
                if self._has_buff(player, "自然恩典"):
                    wrath_cast_time -= 0.5
                
                # 注意：愤怒术不看万物平衡buff
                
                # 如果日蚀剩余时间不够打愤怒术，强制补虫群术
                if solar_time_left < wrath_cast_time:
                    if player.mana >= 160:
                        return {"skill": "虫群术", "priority": 98}
            
            if player.mana >= 210:
                return {"skill": "愤怒术", "priority": 95}
        
        if has_lunar_eclipse:
            # 月蚀期间：奥术伤害增加，专注星火术
            # 在月蚀快结束时检查是否需要补充月火术
            lunar_time_left = self._get_buff_time_left(player, "月蚀", current_time)
            if lunar_time_left and lunar_time_left > 0:
                # 计算星火术实际施法时间（考虑天赋和buff减免）
                starfire_cast_time = 3.5  # 基础施法时间
                
                # 检查强化星火天赋（满级减少0.5秒）
                if hasattr(player, 'talent_manager') and player.talent_manager:
                    starfire_talent_reduction = player.talent_manager.get_starfire_cast_time_reduction()
                    starfire_cast_time -= starfire_talent_reduction
                
                # 检查自然恩典buff（减少0.5秒）
                if self._has_buff(player, "自然恩典"):
                    starfire_cast_time -= 0.5
                
                # 检查万物平衡buff（减少0.5秒）
                if self._has_balance_buff(player):
                    starfire_cast_time -= 0.5
                
                # 如果月蚀剩余时间不够打星火术，强制补月火术
                if lunar_time_left < starfire_cast_time:
                    if player.mana >= 140:
                        return {"skill": "月火术", "priority": 98}
            
            if player.mana >= 340:
                return {"skill": "星火术", "priority": 95}
        
        # 4. 检查昼至和夜至状态（根据剩余时间判断）
        has_dayfall = self._has_eclipse_cooldown_debuff(player, "昼至")
        has_nightfall = self._has_eclipse_cooldown_debuff(player, "夜至")
        
        
        # 获取剩余时间并判断是否有效
        dayfall_time_left = self._get_buff_time_left(player, "昼至", current_time) if has_dayfall else None
        nightfall_time_left = self._get_buff_time_left(player, "夜至", current_time) if has_nightfall else None
        
        # 昼至剩余2秒以下，不视为昼至状态
        if has_dayfall and dayfall_time_left and dayfall_time_left <= 2.0:
            has_dayfall = False
        
        # 夜至剩余1秒以下，不视为夜至状态  
        if has_nightfall and nightfall_time_left and nightfall_time_left <= 1.0:
            has_nightfall = False
        
        # 5. 昼至状态下打星火术（昼至=月蚀冷却中，星火术可以触发日蚀）
        if has_dayfall and not has_nightfall:
            if player.mana >= 340:
                return {"skill": "星火术", "priority": 85}
        
        # 6. 夜至状态下打愤怒术（夜至=日蚀冷却中，愤怒术可以触发月蚀）  
        if has_nightfall and not has_dayfall:
            if player.mana >= 210:
                return {"skill": "愤怒术", "priority": 85}
        
        # 7. 两个状态都有或者都没有的情况：根据buff状态决策
        if (has_dayfall and has_nightfall) or (not has_dayfall and not has_nightfall):
            has_nature_blessing = self._has_buff(player, "自然恩赐")
            has_balance = self._has_balance_buff(player)
            
            if has_nature_blessing and has_balance:
                # 都有：打星火（万物平衡减少施法时间）
                if player.mana >= 340:
                    return {"skill": "星火术", "priority": 82}
            elif has_nature_blessing and not has_balance:
                # 只有自然恩赐：打愤怒（减少法力消耗）
                if player.mana >= 210:
                    return {"skill": "愤怒术", "priority": 81}
            elif not has_nature_blessing and has_balance:
                # 只有万物平衡：打星火（减少施法时间）
                if player.mana >= 340:
                    return {"skill": "星火术", "priority": 80}
            else:
                # 都没有：打愤怒（基础填充技能）
                if player.mana >= 210:
                    return {"skill": "愤怒术", "priority": 79}
        
        # 8. 法力不足的情况
        return {"skill": "等待", "priority": 0}
    
    def _should_cast_insect_swarm(self, target, current_time):
        """检查是否应该释放虫群术"""
        if not target or not hasattr(target, 'debuffs'):
            return False
        
        # 检查虫群术DOT是否存在
        swarm_dot = target.debuffs.get_buff("虫群")
        return swarm_dot is None
    
    def _should_cast_moonfire(self, target, current_time):
        """检查是否应该释放月火术"""
        if not target or not hasattr(target, 'debuffs'):
            return False
        
        # 检查月火术DOT是否存在
        moonfire_dot = target.debuffs.get_buff("月火")
        return moonfire_dot is None
    
    def _has_eclipse_buff(self, player, eclipse_type):
        """检查玩家是否有指定的日月蚀buff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        eclipse_buff = player.buffs.get_buff(eclipse_type)
        return eclipse_buff is not None
    
    def _has_eclipse_cooldown_debuff(self, player, debuff_type):
        """检查玩家是否有日月蚀冷却debuff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        cooldown_debuff = player.buffs.get_buff(debuff_type)
        return cooldown_debuff is not None
    
    def _has_balance_buff(self, player):
        """检查玩家是否有万物平衡buff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        balance_buff = player.buffs.get_buff("万物平衡")
        return balance_buff is not None
    
    def _has_buff(self, player, buff_name):
        """检查玩家是否有指定buff"""
        if not player or not hasattr(player, 'buffs'):
            return False
        
        buff = player.buffs.get_buff(buff_name)
        return buff is not None
    
    def _get_buff_time_left(self, player, buff_name, current_time=None):
        """获取buff剩余时间（秒）"""
        if not player or not hasattr(player, 'buffs'):
            return None
        
        buff = player.buffs.get_buff(buff_name)
        if buff is None:
            return None
        
        # 计算剩余时间
        if hasattr(buff, 'remaining_time'):
            return max(0, buff.remaining_time)
        elif hasattr(buff, 'duration') and hasattr(buff, 'applied_time') and current_time is not None:
            elapsed_time = current_time - buff.applied_time
            remaining_time = buff.duration - elapsed_time
            return max(0, remaining_time)
        
        # 如果无法获取剩余时间，返回默认值（足够大，不影响决策）
        return 10.0
