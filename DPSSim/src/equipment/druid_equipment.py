"""
德鲁伊装备定义
包含神像和T3套装效果
"""
from typing import Dict, Any, List
from src.equipment.equipment_base import (
    Equipment, EquipmentType, EquipmentSlot, 
    EquipmentEffect, StatModifierEffect, SkillModifierEffect,
    EquipmentSet
)
from src.player.player_stats import StatType

class MoonfireDamageEffect(EquipmentEffect):
    """月火术伤害增加效果"""
    
    def __init__(self, damage_bonus: float = 0.17):
        super().__init__(
            "月火术伤害加成",
            f"月火术伤害增加{damage_bonus*100:.0f}%（包括dot）"
        )
        self.damage_bonus = damage_bonus
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用月火术伤害加成"""
        # 这个效果会在技能计算时动态应用
        return {
            "skill": "月火术",
            "damage_multiplier": 1.0 + self.damage_bonus,
            "affects_dot": True
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除月火术伤害加成"""
        return {
            "skill": "月火术", 
            "damage_multiplier": 1.0,
            "affects_dot": True
        }

class StarfireCastTimeEffect(EquipmentEffect):
    """星火术施法时间减少效果"""
    
    def __init__(self, cast_time_reduction: float = 0.2):
        super().__init__(
            "星火术施法时间减少",
            f"星火术施法时间减少{cast_time_reduction}秒"
        )
        self.cast_time_reduction = cast_time_reduction
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用星火术施法时间减少"""
        return {
            "skill": "星火术",
            "cast_time_reduction": self.cast_time_reduction
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除星火术施法时间减少"""
        return {
            "skill": "星火术",
            "cast_time_reduction": 0.0
        }

class DurationIncreaseEffect(EquipmentEffect):
    """持续时间增加效果"""
    
    def __init__(self, skill_name: str, duration_increase: float):
        super().__init__(
            f"{skill_name}持续时间增加",
            f"{skill_name}持续时间增加{duration_increase}秒"
        )
        self.skill_name = skill_name
        self.duration_increase = duration_increase
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用持续时间增加"""
        return {
            "skill": self.skill_name,
            "duration_increase": self.duration_increase
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除持续时间增加"""
        return {
            "skill": self.skill_name,
            "duration_increase": 0.0
        }

class DamageVulnerabilityEffect(EquipmentEffect):
    """伤害易伤效果"""
    
    def __init__(self, trigger_skill: str, damage_type: str, vulnerability_bonus: float = 0.03, trigger_chance: float = 0.08):
        super().__init__(
            f"{trigger_skill}易伤效果",
            f"{trigger_skill}在产生伤害时有{trigger_chance*100:.0f}%的几率使目标受到的{damage_type}伤害增加{vulnerability_bonus*100:.0f}%"
        )
        self.trigger_skill = trigger_skill
        self.damage_type = damage_type
        self.vulnerability_bonus = vulnerability_bonus
        self.trigger_chance = trigger_chance
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用伤害易伤效果"""
        return {
            "trigger_skill": self.trigger_skill,
            "damage_type": self.damage_type,
            "vulnerability_bonus": self.vulnerability_bonus,
            "trigger_chance": self.trigger_chance
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除伤害易伤效果"""
        return {
            "trigger_skill": self.trigger_skill,
            "damage_type": self.damage_type,
            "vulnerability_bonus": 0.0,
            "trigger_chance": 0.0
        }

class EclipseHasteEffect(EquipmentEffect):
    """日月蚀极速效果"""
    
    def __init__(self, haste_bonus: float = 0.10, duration: float = 8.0):
        super().__init__(
            "日月蚀极速加成",
            f"进入日月蚀时，极速加{haste_bonus*100:.0f}%，持续{duration}秒"
        )
        self.haste_bonus = haste_bonus
        self.duration = duration
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用日月蚀极速效果"""
        return {
            "trigger": "eclipse_enter",
            "stat": "spell_haste",
            "bonus": self.haste_bonus,
            "duration": self.duration
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除日月蚀极速效果"""
        return {
            "trigger": "eclipse_enter",
            "stat": "spell_haste", 
            "bonus": 0.0,
            "duration": 0.0
        }

class TrinketCooldownEffect(EquipmentEffect):
    """饰品冷却效果基类"""
    
    def __init__(self, name: str, description: str, cooldown: float):
        super().__init__(name, description)
        self.cooldown = cooldown
        self.last_used = 0.0
        self.is_on_cooldown = False
    
    def can_use(self, current_time: float) -> bool:
        """检查饰品是否可以使用"""
        if not self.is_on_cooldown:
            return True
        return current_time - self.last_used >= self.cooldown
    
    def use(self, current_time: float) -> bool:
        """使用饰品"""
        if self.can_use(current_time):
            self.last_used = current_time
            self.is_on_cooldown = True
            return True
        return False
    
    def reset_cooldown(self):
        """重置冷却"""
        self.is_on_cooldown = False
        self.last_used = 0.0

class SapphironEssenceEffect(TrinketCooldownEffect):
    """萨菲隆精华效果"""
    
    def __init__(self, spell_power_bonus: float = 130.0, duration: float = 20.0, cooldown: float = 120.0):
        super().__init__(
            "萨菲隆精华",
            f"使用后增加{spell_power_bonus}法术强度，持续{duration}秒，冷却{cooldown}秒",
            cooldown
        )
        self.spell_power_bonus = spell_power_bonus
        self.duration = duration
        self.is_active = False
        self.activation_time = 0.0
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用萨菲隆精华效果（装备时）"""
        return {
            "trinket_type": "sapphiron_essence",
            "spell_power_bonus": self.spell_power_bonus,
            "duration": self.duration,
            "cooldown": self.cooldown
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除萨菲隆精华效果（卸下时）"""
        return {
            "trinket_type": "sapphiron_essence",
            "spell_power_bonus": 0.0,
            "duration": 0.0,
            "cooldown": 0.0
        }
    
    def activate(self, player, current_time: float) -> Dict[str, Any]:
        """激活饰品效果"""
        if not self.can_use(current_time):
            return {"error": "饰品冷却中"}
        
        if self.use(current_time):
            self.is_active = True
            self.activation_time = current_time
            
            # 通过buff系统添加萨菲隆精华buff（会自动应用属性加成）
            if hasattr(player, 'buffs'):
                from src.player.buff_system import BuffEffect, BuffType
                buff_effect = BuffEffect(
                    name="萨菲隆精华",
                    buff_type=BuffType.STAT_BOOST,
                    value=self.spell_power_bonus,
                    duration=self.duration,
                    on_remove=lambda buff: player.stats.remove_stat_modifier(buff.name, StatType.SPELL_POWER)
                )
                player.apply_buff(buff_effect, current_time)
            
            # 记录激活日志
            from src.utils.logger import safe_print
            safe_print(f"[{current_time:8.2f}s] 💎 萨菲隆精华 激活! 法术强度+{self.spell_power_bonus}")
            
            return {
                "activated": True,
                "spell_power_bonus": self.spell_power_bonus,
                "duration": self.duration,
                "expires_at": current_time + self.duration
            }
        
        return {"error": "无法激活饰品"}
    
    def deactivate(self, player, current_time: float) -> Dict[str, Any]:
        """停用饰品效果"""
        if self.is_active:
            self.is_active = False
            
            # 通过buff系统移除萨菲隆精华buff（会自动移除属性加成）
            if hasattr(player, 'buffs'):
                player.remove_buff("萨菲隆精华", current_time)
            
            # 记录消失日志
            from src.utils.logger import safe_print
            safe_print(f"[{current_time:8.2f}s] ❌ 萨菲隆精华 消失! 法术强度-{self.spell_power_bonus}")
            
            return {
                "deactivated": True,
                "spell_power_bonus": -self.spell_power_bonus
            }
        
        return {"error": "饰品未激活"}
    
    def update(self, player, current_time: float) -> Dict[str, Any]:
        """更新饰品状态（检查是否过期）"""
        if self.is_active and current_time - self.activation_time >= self.duration:
            return self.deactivate(player, current_time)
        
        return {"status": "active" if self.is_active else "inactive"}
    
    def get_remaining_cooldown(self, current_time: float) -> float:
        """获取剩余冷却时间"""
        if not self.is_on_cooldown:
            return 0.0
        return max(0.0, self.cooldown - (current_time - self.last_used))
    
    def get_remaining_duration(self, current_time: float) -> float:
        """获取剩余持续时间"""
        if not self.is_active:
            return 0.0
        return max(0.0, self.duration - (current_time - self.activation_time))

# 创建具体装备
def create_moon_idol() -> Equipment:
    """创建月亮神像"""
    return Equipment(
        name="月亮神像",
        equipment_type=EquipmentType.ACCESSORY,
        slot=EquipmentSlot.IDOL,
        level=60,
        effects=[
            MoonfireDamageEffect(damage_bonus=0.17)
        ]
    )

def create_tidal_idol() -> Equipment:
    """创建潮汐神像"""
    return Equipment(
        name="潮汐神像", 
        equipment_type=EquipmentType.ACCESSORY,
        slot=EquipmentSlot.IDOL,
        level=60,
        effects=[
            StarfireCastTimeEffect(cast_time_reduction=0.2)
        ]
    )

def create_sapphiron_essence() -> Equipment:
    """创建萨菲隆精华"""
    return Equipment(
        name="萨菲隆精华",
        equipment_type=EquipmentType.ACCESSORY,
        slot=EquipmentSlot.TRINKET_1,
        level=60,
        effects=[
            SapphironEssenceEffect(spell_power_bonus=130.0, duration=20.0, cooldown=120.0)
        ]
    )

def create_brief_power() -> Equipment:
    """创建短暂能量护符"""
    return Equipment(
        name="短暂能量护符",
        equipment_type=EquipmentType.ACCESSORY,
        slot=EquipmentSlot.TRINKET_2,
        level=60,
        effects=[
            BriefPowerEffect(spell_power_bonus=175.0, duration=15.0, cooldown=90.0)
        ]
    )

def create_bloodstone_dagger() -> Equipment:
    """创建华丽血石匕首"""
    return Equipment(
        name="华丽血石匕首",
        equipment_type=EquipmentType.ACCESSORY,
        slot=EquipmentSlot.TRINKET_1,
        level=60,
        effects=[
            BloodstoneDaggerEffect(trigger_chance=0.17, base_damage=250.0, spell_power_ratio=0.42)
        ]
    )

def create_elune_scythe() -> Equipment:
    """创建艾露恩之镰"""
    return Equipment(
        name="艾露恩之镰",
        equipment_type=EquipmentType.WEAPON,
        slot=EquipmentSlot.MAIN_HAND,
        level=60,
        effects=[
            EluneScytheEffect(trigger_chance=0.05)
        ]
    )

def create_t3_4piece_bonus() -> List[EquipmentEffect]:
    """创建4T3套装效果"""
    return [
        DurationIncreaseEffect("月火术", 3.0),
        DurationIncreaseEffect("虫群术", 2.0)
    ]

def create_t3_6piece_bonus() -> List[EquipmentEffect]:
    """创建6T3套装效果"""
    return [
        DamageVulnerabilityEffect("月火术", "自然", 0.03, 0.08),
        DamageVulnerabilityEffect("虫群术", "奥术", 0.03, 0.08)
    ]

def create_t3_8piece_bonus() -> List[EquipmentEffect]:
    """创建8T3套装效果"""
    return [
        EclipseHasteEffect(haste_bonus=0.10, duration=8.0)
    ]

def create_t3_set() -> EquipmentSet:
    """创建T3套装"""
    # 创建8件T3装备，每件提供基础属性
    t3_pieces = []
    for i in range(8):
        piece = Equipment(
            name=f"T3装备部件{i+1}",
            equipment_type=EquipmentType.ARMOR,
            slot=EquipmentSlot.HEAD,  # 这里应该根据实际槽位设置
            level=60,
            effects=[]  # T3装备本身不提供属性加成，只有套装效果
        )
        t3_pieces.append(piece)
    
    # 创建套装奖励（每个都是独立的词条）
    set_bonuses = {
        4: create_t3_4piece_bonus(),  # 4T3：持续时间增加
        6: create_t3_6piece_bonus(),  # 6T3：易伤效果
        8: create_t3_8piece_bonus()   # 8T3：日月蚀极速
    }
    
    return EquipmentSet(
        name="T3套装",
        pieces=t3_pieces,
        set_bonuses=set_bonuses
    )

class EluneScytheEffect(EquipmentEffect):
    """艾露恩之镰效果"""
    
    def __init__(self, trigger_chance: float = 0.05):
        super().__init__(
            "艾露恩之镰",
            f"直接伤害法术有{trigger_chance*100:.0f}%几率触发艾露恩的恩赐/赐福效果"
        )
        self.trigger_chance = trigger_chance
        
        # 艾露恩的灌注统计
        self.infusion_total_casts = 0
        self.infusion_resisted_casts = 0
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用艾露恩之镰效果（装备时）"""
        return {
            "weapon_type": "elune_scythe",
            "trigger_chance": self.trigger_chance,
            "description": "艾露恩之镰特效已激活"
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除艾露恩之镰效果（卸下时）"""
        return {
            "weapon_type": "elune_scythe",
            "trigger_chance": 0.0,
            "description": "艾露恩之镰特效已移除"
        }
    
    def check_trigger(self, player, target, current_time: float, skill_name: str, damage_type: str) -> Dict[str, Any]:
        """检查艾露恩之镰触发"""
        import random
        from src.utils.logger import safe_print
        
        # 生成随机数并记录日志
        random_roll = random.random()
        log_message = f"[{current_time:7.2f}s] 🎲 艾露恩之镰触发检查: {random_roll:.3f} vs {self.trigger_chance:.3f}"
        safe_print(log_message)
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(log_message)
        
        # 检查触发几率
        if random_roll < self.trigger_chance:
            # 根据伤害类型决定debuff名称和效果
            if damage_type == "arcane":  # 奥术伤害
                debuff_name = "艾露恩的恩赐"
                damage_bonus = 0.08  # 8%奥术伤害加成
                has_extra_trigger = False  # 不再直接触发灌注，而是给玩家buff
            else:  # 自然伤害 (nature)
                debuff_name = "艾露恩的赐福"
                damage_bonus = 0.08  # 8%自然伤害加成
                has_extra_trigger = False
            
            # 应用debuff到目标
            if hasattr(target, 'apply_elune_debuff'):
                target.apply_elune_debuff(debuff_name, damage_bonus, damage_type, 10.0, current_time, has_extra_trigger)
            
            # 如果是奥术伤害，给玩家添加艾露恩的震怒buff
            if damage_type == "arcane":
                self._apply_elune_wrath_buff(player, current_time)
            
            # 触发艾露恩的灌注伤害（立即触发）
            infusion_damage = self._calculate_infusion_damage(player)
            infusion_result = self._apply_infusion_damage(player, target, current_time, infusion_damage)
            
            # 记录触发成功的详细日志
            log_message = f"[{current_time:7.2f}s] ✅ 艾露恩之镰触发成功! {skill_name}({damage_type}) -> {debuff_name} (持续10秒)"
            safe_print(log_message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
            
            return {
                "triggered": True,
                "debuff_name": debuff_name,
                "damage_type": damage_type,
                "damage_bonus": damage_bonus,
                "duration": 10.0,
                "has_extra_trigger": has_extra_trigger,
                "infusion_damage": infusion_damage,
                "infusion_result": infusion_result
            }
        
        # 记录触发失败的日志（但只在调试模式下显示，避免日志过多）
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, 'debug_mode'):
            log_message = f"[{current_time:7.2f}s] ❌ 艾露恩之镰触发失败: {skill_name}({damage_type}) 随机数={random_roll:.3f} >= {self.trigger_chance:.3f}"
            safe_print(log_message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
        
        return {"triggered": False}
    
    def _apply_elune_wrath_buff(self, player, current_time: float):
        """给玩家应用艾露恩的震怒buff"""
        from src.utils.logger import safe_print
        from src.player.buff_system import BuffEffect, BuffType
        
        # 检查是否已经有艾露恩的震怒buff
        if hasattr(player, 'buffs'):
            existing_buff = player.buffs.get_buff("艾露恩的震怒")
            if existing_buff:
                # 如果已经有buff，不重复添加
                log_message = f"[{current_time:7.2f}s] ⚡ 艾露恩的震怒已在冷却中，跳过"
                safe_print(log_message)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_message)
                return
        
        # 创建艾露恩的震怒buff
        elune_wrath_buff = BuffEffect(
            name="艾露恩的震怒",
            buff_type=BuffType.SPECIAL_EFFECT,
            value=1,  # 标记有震怒效果
            duration=15.0  # 15秒冷却
        )
        
        # 应用buff到玩家
        if hasattr(player, 'buffs'):
            success = player.buffs.apply_buff(elune_wrath_buff, current_time)
            if success:
                log_message = f"[{current_time:7.2f}s] ⚡ 获得艾露恩的震怒! 下次伤害法术将附带艾露恩的灌注 (冷却15秒)"
                safe_print(log_message)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_message)
    
    def check_elune_wrath_trigger(self, player, target, current_time: float) -> bool:
        """检查艾露恩的震怒是否应该触发"""
        if not hasattr(player, 'buffs'):
            return False
        
        # 检查是否有艾露恩的震怒buff
        wrath_buff = player.buffs.get_buff("艾露恩的震怒")
        if not wrath_buff:
            return False
        
        # 触发艾露恩的灌注
        infusion_damage = self._calculate_infusion_damage(player)
        infusion_result = self._apply_infusion_damage(player, target, current_time, infusion_damage)
        
        # 移除艾露恩的震怒buff（一次性效果）
        player.buffs.remove_buff("艾露恩的震怒", current_time, player)
        
        # 记录日志
        from src.utils.logger import safe_print
        log_message = f"[{current_time:7.2f}s] ⚡ 艾露恩的震怒触发! 艾露恩的灌注造成{infusion_result.get('damage', 0):.0f}点奥术伤害"
        safe_print(log_message)
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(log_message)
        
        return True
    
    def _calculate_infusion_damage(self, player) -> float:
        """计算艾露恩的灌注伤害"""
        import random
        
        # 基础伤害375-500
        base_damage = random.uniform(375, 500)
        
        # 25%法伤加成
        spell_power = getattr(player.stats, 'spell_power', 0)
        spell_power_bonus = spell_power * 0.25
        
        total_damage = base_damage + spell_power_bonus
        return total_damage
    
    def _apply_infusion_damage(self, player, target, current_time: float, damage: float) -> Dict[str, Any]:
        """应用艾露恩的灌注伤害"""
        from src.utils.logger import safe_print
        from src.skills.skill_base import DamageType
        import random
        
        # 更新艾露恩的灌注统计
        self.infusion_total_casts += 1
        
        # 使用统一的命中检查方法
        from src.skills.spell_hit_checker import SpellHitChecker
        is_hit = SpellHitChecker.check_spell_hit(player, "艾露恩的灌注")
        
        if not is_hit:
            # 抵抗
            self.infusion_resisted_casts += 1
            log_message = f"[{current_time:7.2f}s] ❌ 艾露恩的灌注被抵抗!"
            safe_print(log_message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
            
            return {
                "damage": 0,
                "is_crit": False,
                "is_resisted": True,
                "damage_type": "奥术"
            }
        
        # 计算最终伤害
        final_damage = damage
        
        # 检查日月蚀效果对艾露恩的灌注的影响
        if hasattr(player, 'buffs'):
            # 检查是否有月蚀buff（奥术伤害加成）
            lunar_eclipse_buff = player.buffs.get_buff("月蚀")
            if lunar_eclipse_buff:
                eclipse_multiplier = 1.0 + (lunar_eclipse_buff.value / 100.0)
                damage_before_eclipse = final_damage
                final_damage *= eclipse_multiplier
                log_message = f"[{current_time:7.2f}s] 🌙 月蚀影响艾露恩的灌注: {damage_before_eclipse:.0f} × {eclipse_multiplier:.2f} = {final_damage:.0f}"
                safe_print(log_message)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_message)
        
        # 使用统一的暴击检查方法
        from src.skills.spell_crit_checker import SpellCritChecker
        
        def log_callback(msg):
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(msg)
        
        crit_result = SpellCritChecker.check_spell_crit(
            player, "艾露恩的灌注", 
            crit_bonus=0.0,  # 艾露恩的灌注没有额外暴击率加成
            current_time=current_time,
            log_callback=log_callback
        )
        
        is_crit = crit_result["is_crit"]
        
        if is_crit:
            # 使用统一的暴击伤害计算
            final_crit_multiplier = SpellCritChecker.calculate_crit_damage_multiplier(player, 1.5)
            
            # 记录复仇天赋影响
            if hasattr(player, 'talent_manager') and player.talent_manager:
                vengeance_talent = player.talent_manager.get_talent("复仇")
                if vengeance_talent and vengeance_talent.current_rank > 0:
                    vengeance_bonus = vengeance_talent.get_crit_damage_bonus()
                    log_message = f"[{current_time:7.2f}s] 🗡️ 复仇天赋影响艾露恩的灌注暴击: 倍率 +{vengeance_bonus:.0%}"
                    safe_print(log_message)
                    if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                        player.strategy_manager._write_log(log_message)
            
            # 应用暴击倍数
            damage_before_crit = final_damage
            final_damage *= final_crit_multiplier
        
        # 对目标造成伤害
        if hasattr(target, 'take_damage'):
            target.take_damage(final_damage, DamageType.ARCANE, is_crit, "艾露恩的灌注", current_time)
        
        # 记录日志
        crit_text = " (暴击!)" if is_crit else ""
        log_message = f"[{current_time:7.2f}s] ⚡ 艾露恩的灌注造成{final_damage:.0f}点奥术伤害{crit_text}"
        safe_print(log_message)
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(log_message)
        
        return {
            "damage": final_damage,
            "is_crit": is_crit,
            "is_resisted": False,
            "damage_type": "奥术"
        }
    
    def get_infusion_resist_stats(self) -> Dict[str, Any]:
        """获取艾露恩的灌注抵抗统计信息"""
        resist_rate = (self.infusion_resisted_casts / self.infusion_total_casts * 100) if self.infusion_total_casts > 0 else 0.0
        return {
            "总释放次数": self.infusion_total_casts,
            "被抵抗次数": self.infusion_resisted_casts,
            "抵抗率": f"{resist_rate:.1f}%"
        }

class BloodstoneDaggerEffect(EquipmentEffect):
    """华丽血石匕首效果"""
    
    def __init__(self, trigger_chance: float = 0.17, base_damage: float = 250.0, spell_power_ratio: float = 0.42):
        super().__init__(
            "华丽血石匕首",
            f"法术命中时有{trigger_chance*100:.0f}%几率造成{base_damage:.0f}+{spell_power_ratio*100:.0f}%法伤的法术伤害"
        )
        self.trigger_chance = trigger_chance
        self.base_damage = base_damage
        self.spell_power_ratio = spell_power_ratio
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用华丽血石匕首效果（装备时）"""
        return {
            "weapon_type": "bloodstone_dagger",
            "trigger_chance": self.trigger_chance,
            "description": "华丽血石匕首特效已激活"
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除华丽血石匕首效果（卸下时）"""
        return {
            "weapon_type": "bloodstone_dagger",
            "trigger_chance": 0.0,
            "description": "华丽血石匕首特效已移除"
        }
    
    def check_trigger(self, player, target, current_time: float, skill_name: str) -> Dict[str, Any]:
        """检查华丽血石匕首触发"""
        import random
        from src.utils.logger import safe_print
        from src.skills.skill_base import DamageType
        from src.skills.spell_crit_checker import SpellCritChecker
        from src.skills.spell_hit_checker import SpellHitChecker
        
        # 生成随机数并记录日志
        random_roll = random.random() * 100
        log_message = f"[{current_time:7.2f}s] 🎲 华丽血石匕首触发检查: {random_roll:.1f} vs {self.trigger_chance*100:.1f}%"
        safe_print(log_message)
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(log_message)
        
        # 检查触发几率
        if random_roll < self.trigger_chance * 100:
            # 计算伤害：250 + 42%法伤
            spell_power = player.get_effective_stat_value("spell_power")
            spell_power_bonus = spell_power * self.spell_power_ratio
            total_damage = self.base_damage + spell_power_bonus
            
            # 使用统一的命中检查方法
            is_hit = SpellHitChecker.check_spell_hit(player, "华丽血石匕首")
            
            if not is_hit:
                # 抵抗
                log_message = f"[{current_time:7.2f}s] ❌ 华丽血石匕首伤害被抵抗!"
                safe_print(log_message)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_message)
                
                return {
                    "triggered": True,
                    "damage": 0,
                    "is_crit": False,
                    "is_resisted": True
                }
            
            # 计算最终伤害（火系伤害，不受日月蚀影响）
            final_damage = total_damage
            
            # 使用统一的暴击检查方法
            def log_callback(msg):
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(msg)
            
            crit_result = SpellCritChecker.check_spell_crit(
                player, "华丽血石匕首", 
                crit_bonus=0.0,
                current_time=current_time,
                log_callback=log_callback
            )
            
            is_crit = crit_result["is_crit"]
            
            if is_crit:
                # 使用统一的暴击伤害计算
                final_crit_multiplier = SpellCritChecker.calculate_crit_damage_multiplier(player, 1.5)
                
                # 应用暴击倍数
                damage_before_crit = final_damage
                final_damage *= final_crit_multiplier
            
            # 对目标造成伤害（火系伤害）
            if hasattr(target, 'take_damage'):
                target.take_damage(final_damage, DamageType.FIRE, is_crit, "华丽血石匕首", current_time)
            
            # 记录日志
            crit_text = " (暴击!)" if is_crit else ""
            log_message = f"[{current_time:7.2f}s] ⚡ 华丽血石匕首造成{final_damage:.0f}点火焰伤害{crit_text}"
            safe_print(log_message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
            
            return {
                "triggered": True,
                "damage": final_damage,
                "is_crit": is_crit,
                "is_resisted": False
            }
        
        return {"triggered": False}

class BriefPowerEffect(TrinketCooldownEffect):
    """短暂能量护符效果"""
    
    def __init__(self, spell_power_bonus: float = 175.0, duration: float = 15.0, cooldown: float = 90.0):
        super().__init__(
            "短暂能量护符",
            f"使用后增加{spell_power_bonus}法术强度，持续{duration}秒，冷却{cooldown}秒",
            cooldown
        )
        self.spell_power_bonus = spell_power_bonus
        self.duration = duration
        self.is_active = False
        self.activation_time = 0.0
    
    def apply_effect(self, player, **kwargs) -> Dict[str, Any]:
        """应用短暂能量护符效果（装备时）"""
        return {
            "trinket_type": "brief_power",
            "spell_power_bonus": self.spell_power_bonus,
            "duration": self.duration,
            "cooldown": self.cooldown
        }
    
    def remove_effect(self, player, **kwargs) -> Dict[str, Any]:
        """移除短暂能量护符效果（卸下时）"""
        return {
            "trinket_type": "brief_power",
            "spell_power_bonus": 0.0,
            "duration": 0.0,
            "cooldown": 0.0
        }
    
    def activate(self, player, current_time: float) -> Dict[str, Any]:
        """激活饰品效果"""
        if not self.can_use(current_time):
            return {"error": "饰品冷却中"}
        
        if self.use(current_time):
            self.is_active = True
            self.activation_time = current_time
            
            # 通过buff系统添加短暂能量buff（会自动应用属性加成）
            if hasattr(player, 'buffs'):
                from src.player.buff_system import BuffEffect, BuffType
                buff_effect = BuffEffect(
                    name="短暂能量",
                    buff_type=BuffType.STAT_BOOST,
                    value=self.spell_power_bonus,
                    duration=self.duration,
                    on_remove=lambda buff: player.stats.remove_stat_modifier(buff.name, StatType.SPELL_POWER)
                )
                player.apply_buff(buff_effect, current_time)
            
            # 记录激活日志
            from src.utils.logger import safe_print
            safe_print(f"[{current_time:8.2f}s] ⚡ 短暂能量 激活! 法术强度+{self.spell_power_bonus}")
            
            return {
                "activated": True,
                "spell_power_bonus": self.spell_power_bonus,
                "duration": self.duration,
                "expires_at": current_time + self.duration
            }
        
        return {"error": "无法激活饰品"}
    
    def deactivate(self, player, current_time: float) -> Dict[str, Any]:
        """停用饰品效果"""
        if self.is_active:
            self.is_active = False
            
            # 通过buff系统移除短暂能量buff（会自动移除属性加成）
            if hasattr(player, 'buffs'):
                player.remove_buff("短暂能量", current_time)
            
            # 记录消失日志
            from src.utils.logger import safe_print
            safe_print(f"[{current_time:8.2f}s] ❌ 短暂能量 消失! 法术强度-{self.spell_power_bonus}")
            
            return {
                "deactivated": True,
                "spell_power_bonus": -self.spell_power_bonus
            }
        
        return {"error": "饰品未激活"}
    
    def update(self, player, current_time: float) -> Dict[str, Any]:
        """更新饰品状态（检查是否过期）"""
        if self.is_active and current_time - self.activation_time >= self.duration:
            return self.deactivate(player, current_time)
        
        return {"status": "active" if self.is_active else "inactive"}
    
    def get_remaining_cooldown(self, current_time: float) -> float:
        """获取剩余冷却时间"""
        if not self.is_on_cooldown:
            return 0.0
        return max(0.0, self.cooldown - (current_time - self.last_used))
    
    def get_remaining_duration(self, current_time: float) -> float:
        """获取剩余持续时间"""
        if not self.is_active:
            return 0.0
        return max(0.0, self.duration - (current_time - self.activation_time))


# 装备管理器
class DruidEquipmentManager:
    """德鲁伊装备管理器"""
    
    def __init__(self):
        self.equipped_items = {}
        self.equipment_sets = {}
        self.active_effects = {}
        
        # 初始化可用装备
        self.available_equipment = {
            "月亮神像": create_moon_idol(),
            "潮汐神像": create_tidal_idol(),
            "萨菲隆精华": create_sapphiron_essence(),
            "短暂能量护符": create_brief_power(),
            "艾露恩之镰": create_elune_scythe(),
            "华丽血石匕首": create_bloodstone_dagger(),
        }
        
        # 初始化套装
        self.equipment_sets["T3套装"] = create_t3_set()
    
    def equip_item(self, item_name: str, player) -> Dict[str, Any]:
        """装备物品"""
        if item_name not in self.available_equipment:
            return {"error": f"未找到装备: {item_name}"}
        
        item = self.available_equipment[item_name]
        
        # 检查槽位是否已被占用
        if item.slot in self.equipped_items:
            # 先卸下当前装备
            self.unequip_item(item.slot, player)
        
        # 装备新物品
        result = item.equip(player)
        if "error" not in result:
            self.equipped_items[item.slot] = item
            self.active_effects[item_name] = result["effects"]
        
        return result
    
    def unequip_item(self, slot: EquipmentSlot, player) -> Dict[str, Any]:
        """卸下物品"""
        if slot not in self.equipped_items:
            return {"error": f"槽位 {slot.value} 没有装备物品"}
        
        item = self.equipped_items[slot]
        result = item.unequip(player)
        
        if "error" not in result:
            del self.equipped_items[slot]
            if item.name in self.active_effects:
                del self.active_effects[item.name]
        
        return result
    
    def get_equipped_items(self) -> Dict[str, str]:
        """获取已装备的物品"""
        return {slot.value: item.name for slot, item in self.equipped_items.items()}
    
    def get_active_effects(self) -> Dict[str, Any]:
        """获取当前激活的效果"""
        return self.active_effects
    
    def get_equipment_summary(self) -> Dict[str, Any]:
        """获取装备摘要"""
        return {
            "已装备物品": self.get_equipped_items(),
            "激活效果": self.get_active_effects(),
            "可用装备": list(self.available_equipment.keys()),
            "套装": list(self.equipment_sets.keys())
        }
    
    def activate_trinket(self, trinket_name: str, player, current_time: float) -> Dict[str, Any]:
        """激活饰品"""
        if trinket_name not in self.available_equipment:
            return {"error": f"未找到饰品: {trinket_name}"}
        
        item = self.available_equipment[trinket_name]
        if not item.is_equipped:
            return {"error": f"饰品 {trinket_name} 未装备"}
        
        # 查找饰品效果
        for effect in item.effects:
            if hasattr(effect, 'activate'):
                return effect.activate(player, current_time)
        
        return {"error": f"饰品 {trinket_name} 没有激活功能"}
    
    def update_trinkets(self, player, current_time: float) -> Dict[str, Any]:
        """更新所有饰品状态"""
        updates = {}
        for slot, item in self.equipped_items.items():
            if item.slot in [EquipmentSlot.TRINKET_1, EquipmentSlot.TRINKET_2]:
                for effect in item.effects:
                    if hasattr(effect, 'update'):
                        result = effect.update(player, current_time)
                        if result:
                            updates[item.name] = result
        
        return updates
    
    def get_trinket_status(self, current_time: float) -> Dict[str, Any]:
        """获取饰品状态"""
        status = {}
        for slot, item in self.equipped_items.items():
            if item.slot in [EquipmentSlot.TRINKET_1, EquipmentSlot.TRINKET_2]:
                for effect in item.effects:
                    if hasattr(effect, 'get_remaining_cooldown'):
                        status[item.name] = {
                            "cooldown_remaining": effect.get_remaining_cooldown(current_time),
                            "can_use": effect.can_use(current_time),
                            "is_active": getattr(effect, 'is_active', False),
                            "duration_remaining": getattr(effect, 'get_remaining_duration', lambda x: 0)(current_time)
                        }
        
        return status
    
    def can_use_trinket(self, trinket_name: str, current_time: float) -> bool:
        """检查饰品是否可以使用"""
        if trinket_name not in self.available_equipment:
            return False
        
        item = self.available_equipment[trinket_name]
        if not item.is_equipped:
            return False
        
        # 查找饰品效果
        for effect in item.effects:
            if hasattr(effect, 'can_use'):
                return effect.can_use(current_time)
        
        return False
    
    def get_equipped_trinkets(self) -> List[str]:
        """获取已装备的饰品列表"""
        trinkets = []
        for slot, item in self.equipped_items.items():
            if item.slot in [EquipmentSlot.TRINKET_1, EquipmentSlot.TRINKET_2]:
                trinkets.append(item.name)
        return trinkets
