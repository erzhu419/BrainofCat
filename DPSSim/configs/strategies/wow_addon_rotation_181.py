"""
WoW插件战斗策略（1.8.1）配置（正式版）
核心逻辑：
- 打星火前先检查月火，缺失先补月火
- 打愤怒前先检查虫群，缺失先补虫群
- 保留昼至/夜至和第7段无条件优先星火
"""


def get_strategy_config():
    """获取WoW插件战斗策略（1.8.1）配置"""
    return {
        "strategy_name": "WoW插件战斗策略(181)",
        "description": "181正式策略：星火前补月火，愤怒前补虫群",
        "strategy_type": "priority",
        "implementation": WowAddonRotation181Strategy
    }


class WowAddonRotation181Strategy:
    """WoW插件战斗策略实现（1.8.1，正式版）"""

    def __init__(self):
        self.name = "WoW插件战斗策略(181)"
        self.execute_threshold = 20.0

    def decide_next_action(self, player, target, current_time):
        """决定下一个行动"""
        # 0. 饰品激活（沿用旧逻辑）
        trinket_action = self._decide_trinket_action(player, current_time)
        if trinket_action:
            return trinket_action

        # 1. 斩杀阶段逻辑（与181一致）
        if self._is_execute_phase(target):
            if self._has_balance_buff(player):
                if player.mana >= 340:
                    return {"skill": "星火术", "priority": 100}
            else:
                action = self._decide_wrath_with_swarm_check(player, target, 100)
                if action:
                    return action

        # 2. Eclipse状态（基于181）
        has_solar_eclipse = self._has_eclipse_buff(player, "日蚀")
        has_lunar_eclipse = self._has_eclipse_buff(player, "月蚀")

        if has_solar_eclipse:
            action = self._decide_wrath_with_swarm_check(player, target, 95)
            if action:
                return action

        if has_lunar_eclipse:
            return self._decide_starfire_with_moonfire_check(player, target, 95)

        # 3. 检查昼至和夜至状态（与181一致）
        has_dayfall = self._has_eclipse_cooldown_debuff(player, "昼至")
        has_nightfall = self._has_eclipse_cooldown_debuff(player, "夜至")

        dayfall_time_left = self._get_buff_time_left(player, "昼至", current_time) if has_dayfall else None
        nightfall_time_left = self._get_buff_time_left(player, "夜至", current_time) if has_nightfall else None

        if has_dayfall and dayfall_time_left and dayfall_time_left <= 2.0:
            has_dayfall = False
        if has_nightfall and nightfall_time_left and nightfall_time_left <= 1.0:
            has_nightfall = False

        # 4. 昼至状态下打星火
        if has_dayfall and not has_nightfall:
            return self._decide_starfire_with_moonfire_check(player, target, 85)

        # 5. 夜至状态下打愤怒
        if has_nightfall and not has_dayfall:
            action = self._decide_wrath_with_swarm_check(player, target, 85)
            if action:
                return action

        # 6. 两个状态都有或都没有：无条件优先星火（181调整）
        if (has_dayfall and has_nightfall) or (not has_dayfall and not has_nightfall):
            action = self._decide_starfire_with_moonfire_check(player, target, 82)
            if action:
                return action
            action = self._decide_wrath_with_swarm_check(player, target, 79)
            if action:
                return action

        # 7. 法力不足兜底
        return {"skill": "等待", "priority": 0}

    def _decide_trinket_action(self, player, current_time):
        """饰品激活决策"""
        if not hasattr(player, "equipment_manager"):
            return None

        trinket_status = player.equipment_manager.get_trinket_status(current_time)
        if "萨菲隆精华" in trinket_status:
            status = trinket_status["萨菲隆精华"]
            if status.get("can_use", False) and not status.get("is_active", False):
                return {"trinket": "萨菲隆精华", "priority": 1000}

        if "短暂能量护符" in trinket_status:
            status = trinket_status["短暂能量护符"]
            if status.get("can_use", False) and not status.get("is_active", False):
                return {"trinket": "短暂能量护符", "priority": 999}

        return None

    def _is_execute_phase(self, target):
        """是否处于斩杀阶段"""
        if target.max_health == float("inf"):
            return False
        target_health_percent = (target.health / target.max_health) * 100
        return target_health_percent <= self.execute_threshold

    def _should_cast_moonfire(self, target):
        """月火术是否缺失"""
        if not target or not hasattr(target, "debuffs"):
            return False
        return target.debuffs.get_buff("月火") is None

    def _should_cast_insect_swarm(self, target):
        """虫群术是否缺失"""
        if not target or not hasattr(target, "debuffs"):
            return False
        return target.debuffs.get_buff("虫群") is None

    def _decide_starfire_with_moonfire_check(self, player, target, starfire_priority):
        """星火术决策：打星火前先检查月火，缺失先补月火"""
        if self._should_cast_moonfire(target):
            if player.mana >= 140:
                return {"skill": "月火术", "priority": starfire_priority + 1}

        if player.mana >= 340:
            return {"skill": "星火术", "priority": starfire_priority}
        return None

    def _decide_wrath_with_swarm_check(self, player, target, wrath_priority):
        """愤怒术决策：打愤怒前先检查虫群，缺失先补虫群"""
        if self._should_cast_insect_swarm(target):
            if player.mana >= 160:
                return {"skill": "虫群术", "priority": wrath_priority + 1}

        if player.mana >= 210:
            return {"skill": "愤怒术", "priority": wrath_priority}
        return None

    def _has_eclipse_buff(self, player, eclipse_type):
        """检查玩家是否有指定的日月蚀buff"""
        return self._has_buff(player, eclipse_type)

    def _has_eclipse_cooldown_debuff(self, player, debuff_type):
        """检查玩家是否有日月蚀冷却debuff"""
        return self._has_buff(player, debuff_type)

    def _has_balance_buff(self, player):
        """检查玩家是否有万物平衡buff"""
        return self._has_buff(player, "万物平衡")

    def _has_buff(self, player, buff_name):
        """检查玩家buff"""
        if not player or not hasattr(player, "buffs"):
            return False
        return player.buffs.get_buff(buff_name) is not None

    def _get_buff_time_left(self, player, buff_name, current_time=None):
        """获取buff剩余时间（秒）"""
        if not player or not hasattr(player, "buffs"):
            return None

        buff = player.buffs.get_buff(buff_name)
        if buff is None:
            return None

        if hasattr(buff, "remaining_time"):
            return max(0.0, buff.remaining_time)
        if hasattr(buff, "duration") and hasattr(buff, "applied_time") and current_time is not None:
            elapsed_time = current_time - buff.applied_time
            return max(0.0, buff.duration - elapsed_time)

        return 10.0
