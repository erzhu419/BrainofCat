"""
德鲁伊技能定义
基于WoW 1.12版本的德鲁伊技能，专注于平衡德鲁伊（鸟德）
"""
from src.skills.skill_base import Skill, SkillType, DamageType, ResourceType, SkillCost, SkillDamage
from src.player.buff_system import BuffEffect, BuffType
import random
from src.utils.logger import safe_print


class DruidSkillBase(Skill):
    """德鲁伊技能基类，提供统一的法力消耗计算"""
    
    def _check_natures_grace_trigger(self, player, current_time: float, is_crit: bool):
        """检查并触发自然恩典buff（任何暴击都触发）"""
        if is_crit:
            if hasattr(player, 'talent_manager') and player.talent_manager:
                natures_grace = player.talent_manager.get_talent("自然恩典")
                if natures_grace and natures_grace.current_rank > 0:
                    log_msg = f"[{current_time:7.2f}s] 🌿 检测到自然恩典天赋 (等级{natures_grace.current_rank}) - 准备触发buff"
                    safe_print(log_msg)
                    if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                        player.strategy_manager._write_log(log_msg)
                    self._apply_natures_grace_buff(player, current_time)
    
    def _apply_natures_grace_buff(self, player, current_time: float):
        """应用自然恩典buff"""
        from src.player.buff_system import BuffEffect, BuffType
        
        # 创建自然恩典buff
        natures_grace_buff = BuffEffect(
            name="自然恩典",
            buff_type=BuffType.SPECIAL_EFFECT,
            value=0.5,  # 施法时间减少0.5秒
            duration=15.0,  # 持续15秒
            stack_count=1,
            max_stacks=1
        )
        
        # 添加到玩家
        success = player.buffs.apply_buff(natures_grace_buff, current_time)
        if success:
            # 单独记录buff获得事件
            log_message = f"[{current_time:7.2f}s] 💨 获得自然恩典buff - 下一个法术施法时间减少0.5秒 (持续15秒)"
            safe_print(log_message)
            # 写入log文件
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
        else:
            log_message = f"[{current_time:7.2f}s] ❌ 自然恩典buff添加失败"
            safe_print(log_message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
    
    def _check_6t3_balance_debuff_trigger(self, player, target, current_time: float, skill_name: str):
        """检查6T3平衡debuff触发"""
        if not hasattr(player, 'bonuses'):
            return
        
        # 查找对应的平衡debuff效果
        balance_bonus = None
        for bonus in player.bonuses:
            if (bonus.get('type') == 'balance_debuff' and 
                bonus.get('trigger_skill') == skill_name):
                balance_bonus = bonus
                break
        
        if not balance_bonus:
            return
        
        # 检查触发几率
        trigger_chance = balance_bonus.get('chance', 0.08)
        balance_roll = random.random()
        log_message = f"[{current_time:7.2f}s] 🎲 6T3平衡debuff触发检查: {balance_roll:.3f} vs {trigger_chance:.3f}"
        safe_print(log_message)
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(log_message)
        if balance_roll < trigger_chance:
            # 触发平衡debuff效果
            bonus_value = balance_bonus.get('bonus', 0.03)
            duration = 6.0  # debuff持续6秒
            
            # 应用平衡debuff到目标
            if hasattr(target, 'apply_balance_debuff'):
                target.apply_balance_debuff(bonus_value, duration, current_time)
            
            # 记录日志
            log_message = f"[{current_time:7.2f}s] 🎯 6T3平衡debuff触发: {skill_name}使目标获得平衡debuff(自然/奥术伤害+{bonus_value*100:.0f}%) (持续{duration}秒)"
            safe_print(log_message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
    
    def _check_bloodstone_dagger_trigger(self, player, target, current_time: float, skill_name: str):
        """检查华丽血石匕首触发（只在直接伤害法术命中时触发，不包括DOT）"""
        # 检查玩家是否装备了华丽血石匕首
        if not hasattr(player, 'equipment_manager'):
            return
        
        # 查找华丽血石匕首装备
        bloodstone_dagger = None
        for slot, item in player.equipment_manager.equipped_items.items():
            if item.name == "华丽血石匕首":
                bloodstone_dagger = item
                break
        
        if not bloodstone_dagger:
            return
        
        # 查找华丽血石匕首效果
        for effect in bloodstone_dagger.effects:
            if hasattr(effect, 'check_trigger'):
                # 调用华丽血石匕首的触发检查
                result = effect.check_trigger(player, target, current_time, skill_name)
                break
    
    def _check_elune_scythe_trigger(self, player, target, current_time: float, skill_name: str, damage_type: str):
        """检查艾露恩之镰触发"""
        # 首先检查艾露恩的震怒是否应该触发
        if hasattr(player, 'equipment_manager'):
            for slot, item in player.equipment_manager.equipped_items.items():
                if item.name == "艾露恩之镰":
                    for effect in item.effects:
                        if hasattr(effect, 'check_elune_wrath_trigger'):
                            # 检查艾露恩的震怒是否应该触发
                            if effect.check_elune_wrath_trigger(player, target, current_time):
                                # 艾露恩的震怒已触发，跳出循环
                                break
                    break
        
        # 检查玩家是否装备了艾露恩之镰
        if not hasattr(player, 'equipment_manager'):
            return
        
        # 查找艾露恩之镰装备
        elune_scythe = None
        for slot, item in player.equipment_manager.equipped_items.items():
            if item.name == "艾露恩之镰":
                elune_scythe = item
                break
        
        if not elune_scythe:
            return
        
        # 查找艾露恩之镰效果
        for effect in elune_scythe.effects:
            if hasattr(effect, 'check_trigger'):
                # 调用艾露恩之镰的触发检查
                result = effect.check_trigger(player, target, current_time, skill_name, damage_type)
                break
    
    def get_effective_mana_cost(self, player, specific_buff: str = None) -> float:
        """获取考虑所有减免效果的有效法力消耗
        
        Args:
            player: 玩家对象
            specific_buff: 特定的buff名称（如"自然恩赐"对愤怒术）
        """
        base_cost = self.base_mana_cost
        total_reduction = 0.0
        
        # 应用天赋减免（月辉天赋 + 枭兽形态）
        if hasattr(player, 'talent_manager') and player.talent_manager:
            # 月辉天赋：减少9%
            moonglow = player.talent_manager.get_talent("月辉")
            if moonglow and moonglow.current_rank > 0:
                total_reduction += moonglow.current_rank * 3.0  # 每级3%，满级9%
            
            # 枭兽形态：减少20%
            moonkin = player.talent_manager.get_talent("枭兽形态")
            if moonkin and moonkin.current_rank > 0:
                total_reduction += 20.0
        
        # 检查特定buff的减免效果
        if specific_buff and hasattr(player, 'buffs'):
            buff = player.buffs.get_buff(specific_buff)
            if buff:
                if specific_buff == "自然恩赐":
                    # 获取万物平衡天赋增强效果（5T3.5套装）
                    if hasattr(player, 'talent_manager') and player.talent_manager:
                        enhancement = player.talent_manager.get_balance_talent_enhancement(player)
                        mana_reduction_percent = enhancement.get('mana_reduction', 0.5) * 100
                        total_reduction += mana_reduction_percent
                    else:
                        total_reduction += 50.0  # 默认自然恩赐减少50%
                # 未来可以添加其他buff的效果
        
        # 计算最终法力消耗：基础消耗 × (1 - 总减免百分比)
        final_multiplier = max(0.0, 1.0 - total_reduction / 100.0)
        return base_cost * final_multiplier
    
    def _check_eclipse_trigger(self, player, current_time: float, skill_type: str, skill_name: str = None):
        """检查日月蚀天赋触发"""
        import random
        from src.player.buff_system import CommonBuffs
        
        # 写入log的辅助函数
        def write_log(message):
            safe_print(message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(message)
        
        if not hasattr(player, 'talent_manager') or not player.talent_manager:
            return
        
        old_eclipse_talent = player.talent_manager.get_talent("日月食")
        eclipse181_talent = player.talent_manager.get_talent("日月食181")
        has_old_eclipse = old_eclipse_talent and old_eclipse_talent.current_rank > 0
        has_eclipse181 = eclipse181_talent and eclipse181_talent.current_rank > 0
        if not has_old_eclipse and not has_eclipse181:
            return
        
        # 伤害加成沿用旧日月食定义（181仅替换触发几率）
        eclipse_talent = old_eclipse_talent or eclipse181_talent
        
        wrath_trigger_chance = 30.0
        starfire_trigger_chance = 50.0
        if hasattr(player.talent_manager, "get_wrath_eclipse_trigger_chance"):
            wrath_trigger_chance = player.talent_manager.get_wrath_eclipse_trigger_chance()
        if hasattr(player.talent_manager, "get_starfire_eclipse_trigger_chance"):
            starfire_trigger_chance = player.talent_manager.get_starfire_eclipse_trigger_chance()
        
        if skill_type == "wrath":
            # 愤怒术（自然伤害）触发月蚀（增加奥术伤害）
            # 检查是否已经有任何日食效果（互斥机制）或冷却debuff
            if hasattr(player, 'buffs'):
                if player.buffs.has_buff("日蚀"):
                    write_log(f"[{current_time:7.2f}s] ❌ 月蚀触发被阻止: 已有日蚀效果")
                    return
                elif player.buffs.has_buff("月蚀"):
                    write_log(f"[{current_time:7.2f}s] ❌ 月蚀触发被阻止: 已有月蚀效果")
                    return
                elif player.buffs.has_buff("昼至"):
                    write_log(f"[{current_time:7.2f}s] ❌ 月蚀触发被阻止: 昼至冷却中")
                    return
            
            # 基础30%，可被日月食181提升
            eclipse_roll = random.random() * 100
            write_log(f"[{current_time:7.2f}s] 🎲 月蚀触发检查: {eclipse_roll:.1f} vs {wrath_trigger_chance:.1f}%")
            if eclipse_roll < wrath_trigger_chance:
                # 计算伤害加成
                spell_crit_chance = player.get_spell_crit_chance()
                damage_bonus = eclipse_talent.get_eclipse_damage_bonus(player, spell_crit_chance)
                
                # 创建月蚀buff和昼至冷却debuff
                # 月蚀增加奥术伤害，所以buff类型是nature（表示月蚀，增加奥术伤害）
                lunar_eclipse_buff = CommonBuffs.create_eclipse_buff("nature", damage_bonus, 15.0)
                day_cooldown_debuff = CommonBuffs.create_eclipse_cooldown_debuff("nature", 30.0)
                
                if hasattr(player, 'buffs'):
                    player.buffs.apply_buff(lunar_eclipse_buff, current_time)
                    player.buffs.apply_buff(day_cooldown_debuff, current_time)
                    skill_display_name = skill_name if skill_name else "愤怒术"
                    write_log(f"[{current_time:7.2f}s] 🌙 {skill_display_name}触发月蚀！奥术伤害增加{damage_bonus:.1f}% (持续15秒)")
                    write_log(f"[{current_time:7.2f}s] ☀️ 获得昼至debuff，30秒内无法再次触发月蚀")
                    
                    # 检查8T3套装效果
                    self._check_8t3_eclipse_haste(player, current_time)
        
        elif skill_type == "starfire":
            # 星火术（奥术伤害）触发日蚀（增加奥术伤害）
            # 检查是否已经有任何日食效果（互斥机制）或冷却debuff
            if hasattr(player, 'buffs'):
                if player.buffs.has_buff("日蚀"):
                    write_log(f"[{current_time:7.2f}s] ❌ 日蚀触发被阻止: 已有日蚀效果")
                    return
                elif player.buffs.has_buff("月蚀"):
                    write_log(f"[{current_time:7.2f}s] ❌ 日蚀触发被阻止: 已有月蚀效果")
                    return
                elif player.buffs.has_buff("夜至"):
                    write_log(f"[{current_time:7.2f}s] ❌ 日蚀触发被阻止: 夜至冷却中")
                    return
            
            # 基础50%，可被日月食181提升
            eclipse_roll = random.random() * 100
            write_log(f"[{current_time:7.2f}s] 🎲 日蚀触发检查: {eclipse_roll:.1f} vs {starfire_trigger_chance:.1f}%")
            if eclipse_roll < starfire_trigger_chance:
                # 计算伤害加成
                spell_crit_chance = player.get_spell_crit_chance()
                damage_bonus = eclipse_talent.get_eclipse_damage_bonus(player, spell_crit_chance)
                
                # 创建日蚀buff和夜至冷却debuff
                # 日蚀增加自然伤害，所以buff类型是arcane（表示日蚀，增加自然伤害）
                solar_eclipse_buff = CommonBuffs.create_eclipse_buff("arcane", damage_bonus, 15.0)
                night_cooldown_debuff = CommonBuffs.create_eclipse_cooldown_debuff("arcane", 30.0)
                
                if hasattr(player, 'buffs'):
                    player.buffs.apply_buff(solar_eclipse_buff, current_time)
                    player.buffs.apply_buff(night_cooldown_debuff, current_time)
                    skill_display_name = skill_name if skill_name else "星火术"
                    write_log(f"[{current_time:7.2f}s] ☀️ {skill_display_name}触发日蚀！自然伤害增加{damage_bonus:.1f}% (持续15秒)")
                    write_log(f"[{current_time:7.2f}s] 🌙 获得夜至debuff，30秒内无法再次触发日蚀")
                    
                    # 检查8T3套装效果
                    self._check_8t3_eclipse_haste(player, current_time)

    def _check_8t3_eclipse_haste(self, player, current_time: float):
        """检查8T3套装效果：日月蚀时获得极速加成"""
        if not hasattr(player, 'bonuses'):
            return
        
        # 查找8T3套装效果
        eclipse_haste_bonus = None
        for bonus in player.bonuses:
            if bonus.get('type') == 'eclipse_haste':
                eclipse_haste_bonus = bonus
                break
        
        if not eclipse_haste_bonus:
            return
        
        # 应用8T3极速效果
        from src.player.buff_system import BuffEffect, BuffType
        from src.player.player_stats import StatType
        
        # 定义buff应用和移除时的回调
        haste_value = eclipse_haste_bonus['bonus'] * 100  # 转换为百分比
        
        def on_apply_haste(buff):
            """应用极速加成"""
            if hasattr(player, 'stats'):
                player.stats.add_stat_modifier("速至", StatType.SPELL_HASTE, haste_value)
        
        def on_remove_haste(buff):
            """移除极速加成"""
            if hasattr(player, 'stats'):
                player.stats.remove_stat_modifier("速至", StatType.SPELL_HASTE)
        
        haste_buff = BuffEffect(
            name="速至",
            buff_type=BuffType.SPECIAL_EFFECT,
            value=haste_value,
            duration=eclipse_haste_bonus['duration'],
            on_apply=on_apply_haste,
            on_remove=on_remove_haste
        )
        
        if hasattr(player, 'buffs'):
            player.buffs.apply_buff(haste_buff, current_time)
            safe_print(f"[{current_time:7.2f}s] ⚡ 8T3套装效果：获得{eclipse_haste_bonus['bonus']*100:.0f}%极速加成 (持续{eclipse_haste_bonus['duration']:.0f}秒)")

    def _check_spell_hit(self, player) -> bool:
        """检查法术命中（使用统一的命中检查工具）"""
        # 更新技能统计
        self.total_casts += 1
        
        # 使用统一的命中检查工具
        from src.skills.spell_hit_checker import SpellHitChecker
        is_hit = SpellHitChecker.check_spell_hit(player, self.name)
        
        # 更新抵抗统计
        if not is_hit:
            self.resisted_casts += 1
        
        return is_hit


class Wrath(DruidSkillBase):
    """愤怒术 - 基于Turtle WoW数据库 spell=45967
    Turtle WoW增强：基础伤害和法术强度系数提升5%
    """
    
    def __init__(self):
        super().__init__("愤怒术", SkillType.CAST_TIME)
        self.cooldown = 0.0
        self.cast_time = 2.0  # 2秒施法时间
        self.base_mana_cost = 210  # 基础法力消耗
        self.cost = SkillCost(ResourceType.MANA, 210)  # Turtle WoW数据库确认数值
        
        # 施法完成回调将由基类自动处理
        self.damage = SkillDamage(
            damage_type=DamageType.NATURE,
            base_damage_min=292,  # 确认基础伤害范围
            base_damage_max=329,  # 确认基础伤害范围
            weapon_damage_percent=0.0,
            attack_power_ratio=0.0,
            spell_power_ratio=0.621,  # 62.1%法术强度加成 (2/3.5+0.05, Turtle WoW增强)
            crit_multiplier=1.5  # 法术暴击1.5倍
        )
    
    def get_effective_cast_time(self, player) -> float:
        """获取考虑天赋、buff和极速的有效施法时间"""
        base_cast_time = 2.0  # 基础施法时间
        
        # 应用强化愤怒天赋减少施法时间
        if hasattr(player, 'talent_manager') and player.talent_manager:
            reduction = player.talent_manager.get_wrath_cast_time_reduction()
            base_cast_time -= reduction
        
        # 检查并应用自然恩典buff
        natures_grace_reduction = 0.0
        if hasattr(player, 'buffs'):
            for buff in player.buffs.get_active_buffs():
                if buff.name == "自然恩典":
                    natures_grace_reduction = buff.value
                    break
        
        # 应用buff减少
        effective_cast_time = base_cast_time - natures_grace_reduction
        
        # 应用极速效果
        effective_cast_time = self.apply_haste_to_cast_time(effective_cast_time, player)
        
        return max(0.5, effective_cast_time)  # 最低0.5秒
    
    def get_effective_mana_cost(self, player) -> float:
        """获取考虑所有减免效果的有效法力消耗"""
        # 愤怒术可以被自然恩赐buff减免
        return super().get_effective_mana_cost(player, "自然恩赐")
    
    def start_cast(self, player, target, current_time: float) -> bool:
        """开始施法（应用天赋效果）"""
        # 记录施法前的状态
        active_buffs_before = len(player.buffs.get_active_buffs()) if hasattr(player, 'buffs') else 0
        
        # 先计算施法时间（包含自然恩典buff的影响）
        original_cast_time = self.get_effective_cast_time(player)
        self.cast_time = original_cast_time
        
        # 检查当前buff状态
        has_natures_grace = False
        natures_grace_buff = None
        if hasattr(player, 'buffs'):
            for buff in player.buffs.get_active_buffs():
                if buff.name == "自然恩典":
                    has_natures_grace = True
                    natures_grace_buff = buff
                    break
        
        # 写入log的辅助函数
        def write_log(message):
            safe_print(message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(message)
        
        # 显示施法时间计算详情
        base_time = 2.0
        talent_reduction = 0.0
        if hasattr(player, 'talent_manager') and player.talent_manager:
            talent_reduction = player.talent_manager.get_wrath_cast_time_reduction()
        
        natures_grace_reduction = 0.5 if has_natures_grace else 0.0
        time_after_buffs = base_time - talent_reduction - natures_grace_reduction
        
        # 计算极速效果
        spell_haste = player.get_spell_haste_rating() if hasattr(player, 'get_spell_haste_rating') else 0.0
        haste_details = ""
        if spell_haste > 0:
            haste_multiplier = 1.0 + (spell_haste / 100.0)
            haste_details = f", 极速{spell_haste:.1f}%"
        
        
        if has_natures_grace:
            write_log(f"  🔮 检测到自然恩典buff (剩余时间: {natures_grace_buff.duration:.1f}s)")
            write_log(f"  📏 施法时间: {original_cast_time:.1f}s (含自然恩典加速{haste_details})")
        else:
            if spell_haste > 0:
                write_log(f"  📏 施法时间: {original_cast_time:.1f}s (含极速{spell_haste:.1f}%)")
            else:
                write_log(f"  📏 施法时间: {original_cast_time:.1f}s (正常)")
        
        # 然后检查并消耗自然恩典buff
        natures_grace_consumed = False
        if has_natures_grace:
            success = player.buffs.remove_buff("自然恩典", current_time, player)
            if success:
                natures_grace_consumed = True
                # 单独记录buff消耗事件
                log_message = f"[{current_time:7.2f}s] ⚡ 消耗自然恩典buff - 获得0.5秒施法时间减少"
                safe_print(log_message)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_message)
            else:
                log_message = f"[{current_time:7.2f}s] ❌ 自然恩典buff移除失败"
                safe_print(log_message)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_message)
        
        # 计算有效法力消耗（包含所有减免效果）
        original_cost = self.base_mana_cost
        effective_cost = self.get_effective_mana_cost(player)
        
        # 检查并消耗自然恩赐buff
        gift_buff = None
        if hasattr(player, 'buffs'):
            gift_buff = player.buffs.get_buff("自然恩赐")
        
        # 设置实际消耗的法力
        self.cost.amount = int(effective_cost)
        
        # 记录减免效果
        if effective_cost != original_cost:
            reduction_amount = original_cost - effective_cost
            reduction_percent = (reduction_amount / original_cost) * 100
            write_log(f"  💰 法力消耗: {original_cost} -> {int(effective_cost)} (-{reduction_amount:.1f}, {reduction_percent:.1f}%减免)")
            
            # 详细显示各种减免来源
            if hasattr(player, 'talent_manager') and player.talent_manager:
                moonglow = player.talent_manager.get_talent("月辉")
                moonkin = player.talent_manager.get_talent("枭兽形态")
                details = []
                if moonglow and moonglow.current_rank > 0:
                    details.append(f"月辉{moonglow.current_rank * 3}%")
                if moonkin and moonkin.current_rank > 0:
                    details.append("枭兽形态20%")
                if gift_buff:
                    details.append("自然恩赐50%")
                if details:
                    write_log(f"    📋 减免来源: {', '.join(details)}")
        
        # 消耗自然恩赐buff
        if gift_buff:
            if gift_buff.stack_count > 1:
                gift_buff.stack_count -= 1
                write_log(f"  🎁 消耗自然恩赐 (剩余{gift_buff.stack_count}层)")
            else:
                player.buffs.remove_buff("自然恩赐", current_time, player)
                write_log(f"  🎁 消耗自然恩赐 (buff已用完)")
        
        # 记录施法后的状态
        active_buffs_after = len(player.buffs.get_active_buffs()) if hasattr(player, 'buffs') else 0
        if active_buffs_before != active_buffs_after:
            write_log(f"  📊 Buff状态变化: {active_buffs_before} -> {active_buffs_after}")
        
        # 调用父类的start_cast，但不触发GCD（我们自己处理）
        # 先暂时禁用全局冷却，让父类不触发GCD
        original_gcd_setting = self.global_cooldown
        self.global_cooldown = False
        
        result = super().start_cast(player, target, current_time)
        
        # 恢复GCD设置
        self.global_cooldown = original_gcd_setting
        
        # 如果施法成功且技能开始施法，手动触发愤怒术专用的GCD
        if result and self.is_casting:
            # 愤怒术的GCD受强化愤怒天赋影响
            gcd_duration = 1.5  # 基础GCD
            if hasattr(player, 'talent_manager') and player.talent_manager:
                # 强化愤怒天赋减少GCD
                wrath_gcd_reduction = player.talent_manager.get_wrath_cast_time_reduction()
                gcd_duration = max(1.0, gcd_duration - wrath_gcd_reduction)  # 最低1.0秒
            
            player.trigger_gcd(gcd_duration)
            safe_print(f"  ⏰ 愤怒术GCD: {gcd_duration:.1f}s (受强化愤怒天赋影响)")
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(f"  ⏰ 愤怒术GCD: {gcd_duration:.1f}s (受强化愤怒天赋影响)")
        
        return result
    
    def can_use(self, player, current_time: float) -> bool:
        """检查是否可以使用技能（考虑天赋效果）"""
        # 应用月辉天赋减少法力消耗
        if hasattr(player, 'talent_manager') and player.talent_manager:
            mana_multiplier = player.talent_manager.get_mana_cost_multiplier()
            adjusted_cost = int(self.base_mana_cost * mana_multiplier)
            self.cost.amount = adjusted_cost
        
        return super().can_use(player, current_time)
    
    def _execute_effect(self, player, target, current_time: float):
        """执行愤怒术效果 - 技能完成时的伤害计算和命中检定"""
        if self.damage and target:
            # 写入log的辅助函数
            def write_log(message):
                # 检查静默模式
                quiet = False
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, 'quiet'):
                    quiet = player.strategy_manager.quiet
                
                if not quiet:
                    safe_print(message)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(message)
            
            # 检查法术命中
            write_log(f"[{current_time:7.2f}s] 🔍 开始命中检查...")
            is_hit = self._check_spell_hit(player)
            if not is_hit:
                write_log(f"[{current_time:7.2f}s] ❌ 法术被抵抗！")
                return {
                    "damage": 0,
                    "is_crit": False,
                    "skill_name": self.name,
                    "resisted": True
                }
            else:
                write_log(f"[{current_time:7.2f}s] ✅ 法术命中！")
            
            # 技能命中和伤害计算 - 所有日志都带时间戳
            completion_log = f"[{current_time:7.2f}s] 🎯 技能命中目标: {target.name}"
            write_log(completion_log)
            
            # 随机基础伤害（在最小和最大值之间）
            base_damage = random.uniform(self.damage.base_damage_min, self.damage.base_damage_max)
            log_msg = f"[{current_time:7.2f}s] 🎲 基础伤害随机: {base_damage:.0f} (范围: {self.damage.base_damage_min}-{self.damage.base_damage_max})"
            write_log(log_msg)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_msg)
            
            # 基础伤害 + 法术强度加成
            spell_power = player.get_effective_stat_value("spell_power")
            spell_power_bonus = spell_power * self.damage.spell_power_ratio
            total_damage = base_damage + spell_power_bonus
            log_msg = f"[{current_time:7.2f}s] 🔮 法术强度加成: +{spell_power_bonus:.0f} (法强{spell_power:.0f} × {self.damage.spell_power_ratio:.1%})"
            write_log(log_msg)
            
            # 应用月怒天赋的法术伤害加成
            if hasattr(player, 'talent_manager') and player.talent_manager:
                spell_damage_multiplier = player.talent_manager.get_spell_damage_multiplier()
                if spell_damage_multiplier != 1.0:
                    damage_before_moonfury = total_damage
                    total_damage *= spell_damage_multiplier
                    log_msg = f"[{current_time:7.2f}s] 🌙 月怒天赋: {damage_before_moonfury:.0f} × {spell_damage_multiplier:.2f} = {total_damage:.0f}"
                    write_log(log_msg)
            
            # 应用日蚀buff加成（愤怒术是自然伤害）
            if hasattr(player, 'buffs'):
                solar_eclipse_buff = player.buffs.get_buff("日蚀")
                if solar_eclipse_buff:
                    damage_before_eclipse = total_damage
                    eclipse_multiplier = 1.0 + (solar_eclipse_buff.value / 100.0)
                    total_damage *= eclipse_multiplier
                    log_msg = f"[{current_time:7.2f}s] ☀️ 日蚀: {damage_before_eclipse:.0f} × {eclipse_multiplier:.2f} = {total_damage:.0f}"
                    safe_print(log_msg)
                    if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                        player.strategy_manager._write_log(log_msg)
            
            # 万物平衡效果将在mana_cost计算时处理，这里不做伤害修改
            
            # 使用统一的暴击检查方法
            from src.skills.spell_crit_checker import SpellCritChecker
            
            def log_callback(msg):
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(msg)
            
            crit_result = SpellCritChecker.check_spell_crit(
                player, "愤怒术", 
                crit_bonus=0.0,  # 愤怒术没有额外暴击率加成
                current_time=current_time,
                log_callback=log_callback
            )
            
            is_crit = crit_result["is_crit"]
            
            if is_crit:
                # 使用统一的暴击伤害计算
                final_crit_multiplier = SpellCritChecker.calculate_crit_damage_multiplier(player, self.damage.crit_multiplier)
                
                damage_before_crit = total_damage
                total_damage *= final_crit_multiplier
                log_msg = f"[{current_time:7.2f}s] ⚡ 暴击伤害: {damage_before_crit:.0f} × {final_crit_multiplier:.2f} = {total_damage:.0f}"
                safe_print(log_msg)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_msg)
                
                # 记录复仇天赋影响
                if hasattr(player, 'talent_manager') and player.talent_manager:
                    vengeance_talent = player.talent_manager.get_talent("复仇")
                    if vengeance_talent and vengeance_talent.current_rank > 0:
                        vengeance_bonus = vengeance_talent.get_crit_damage_bonus()
                        log_msg = f"[{current_time:7.2f}s] 🗡️ 复仇天赋: 暴击倍率 +{vengeance_bonus:.0%}"
                        safe_print(log_msg)
                        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                            player.strategy_manager._write_log(log_msg)
            
            # 对目标造成伤害
            target.take_damage(total_damage, self.damage.damage_type, is_crit, self.name, current_time)
            log_msg = f"[{current_time:7.2f}s] 💥 最终伤害: {total_damage:.0f} -> {target.name}"
            safe_print(log_msg)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_msg)
            
            # 万物平衡181：愤怒术对虫群目标造成伤害时返还法力（10/20/30%）
            try:
                if hasattr(player, 'talent_manager') and player.talent_manager and hasattr(target, 'debuffs'):
                    boat181 = player.talent_manager.get_talent("万物平衡181")
                    if boat181 and boat181.current_rank > 0 and target.debuffs.has_buff("虫群"):
                        refund_percent = boat181.get_wrath_mana_refund_percent(player)
                        mana_cost = int(getattr(self.cost, "amount", 0) or 0)
                        refund_amount = int(round(mana_cost * (refund_percent / 100.0)))
                        if refund_amount > 0 and hasattr(player, 'mana') and hasattr(player, 'max_mana'):
                            before = player.mana
                            player.mana = min(player.max_mana, player.mana + refund_amount)
                            gained = player.mana - before
                            if gained > 0:
                                write_log(f"[{current_time:7.2f}s] 🔋 万物平衡181: 目标有虫群，返还{gained}法力 ({refund_percent:.0f}%×{mana_cost})")
            except Exception:
                # 返还逻辑不应影响主流程
                pass
            
            # 伤害造成后，检查是否触发自然恩典buff（任何暴击都触发）
            self._check_natures_grace_trigger(player, current_time, is_crit)
            
            # 检查艾露恩之镰触发
            self._check_elune_scythe_trigger(player, target, current_time, self.name, self.damage.damage_type.value)
            
            # 检查华丽血石匕首触发（直接伤害法术）
            self._check_bloodstone_dagger_trigger(player, target, current_time, self.name)
            
            # 检查日月蚀天赋触发（愤怒术触发日蚀）
            self._check_eclipse_trigger(player, current_time, "wrath", "愤怒术")
            
            # 输出技能完成的时间戳日志
            crit_mark = " ⚡暴击!" if is_crit else ""
            completion_log = f"[{current_time:7.2f}s] 🔥 {self.name} -> 伤害: {total_damage:.0f}{crit_mark}"
            safe_print(completion_log)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(completion_log)
            
            # 返回执行结果
            return {
                "damage": total_damage,
                "is_crit": is_crit,
                "skill_name": self.name
            }
        
        return None
    


class Starfire(DruidSkillBase):
    """星火术 - 基于Turtle WoW数据库 spell=25298"""
    
    def __init__(self):
        super().__init__("星火术", SkillType.CAST_TIME)
        self.cooldown = 0.0
        self.cast_time = 3.5  # 3.5秒施法时间
        self.base_mana_cost = 340  # 基础法力消耗
        self.cost = SkillCost(ResourceType.MANA, 340)  # Turtle WoW数据库确认数值
        self.damage = SkillDamage(
            damage_type=DamageType.ARCANE,
            base_damage_min=496,  # Turtle WoW数据库确认伤害范围 496-585
            base_damage_max=585,  # Turtle WoW数据库确认最大伤害
            weapon_damage_percent=0.0,
            attack_power_ratio=0.0,
            spell_power_ratio=1.0,  # 100%法术强度加成
            crit_multiplier=1.5
        )
    
    def get_effective_cast_time(self, player) -> float:
        """获取考虑天赋、buff和极速的有效施法时间"""
        base_cast_time = 3.5  # 基础施法时间
        
        # 应用强化星火天赋减少施法时间
        if hasattr(player, 'talent_manager') and player.talent_manager:
            reduction = player.talent_manager.get_starfire_cast_time_reduction()
            base_cast_time -= reduction
        
        # 检查并应用自然恩典buff
        natures_grace_reduction = 0.0
        if hasattr(player, 'buffs'):
            for buff in player.buffs.get_active_buffs():
                if buff.name == "自然恩典":
                    natures_grace_reduction = buff.value
                    break
        
        # 检查并应用万物平衡buff减少施法时间
        balance_reduction = 0.0
        if hasattr(player, 'buffs'):
            for buff in player.buffs.get_active_buffs():
                if buff.name == "万物平衡":
                    # 获取万物平衡天赋增强效果（5T3.5套装）
                    if hasattr(player, 'talent_manager') and player.talent_manager:
                        enhancement = player.talent_manager.get_balance_talent_enhancement(player)
                        balance_reduction = enhancement.get('cast_time_reduction', 0.5)
                    else:
                        balance_reduction = 0.5  # 默认万物平衡减少0.5秒施法时间
                    break
        
        # 应用buff减少
        effective_cast_time = base_cast_time - natures_grace_reduction - balance_reduction
        
        # 应用装备效果（潮汐神像等）
        if hasattr(player, 'get_skill_cast_time_modifier'):
            equipment_reduction = player.get_skill_cast_time_modifier("星火术")
            effective_cast_time -= equipment_reduction
        
        # 应用极速效果
        effective_cast_time = self.apply_haste_to_cast_time(effective_cast_time, player)
        
        return max(0.5, effective_cast_time)  # 最低0.5秒
    
    def can_use(self, player, current_time: float) -> bool:
        """检查是否可以使用技能（考虑天赋效果）"""
        # 使用统一的法力消耗计算
        effective_cost = self.get_effective_mana_cost(player)
        self.cost.amount = int(effective_cost)
        
        return super().can_use(player, current_time)
    
    def start_cast(self, player, target, current_time: float) -> bool:
        """开始施法（处理万物平衡buff消耗）"""
        # 写入log的辅助函数
        def write_log(message):
            safe_print(message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(message)
        
        # 先计算施法时间（包含各种buff的影响）
        original_cast_time = self.get_effective_cast_time(player)
        self.cast_time = original_cast_time
        
        # 检查并消耗自然恩典buff
        natures_grace_buff = None
        if hasattr(player, 'buffs'):
            natures_grace_buff = player.buffs.get_buff("自然恩典")
        
        if natures_grace_buff:
            # 消耗自然恩典buff
            player.buffs.remove_buff("自然恩典", current_time, player)
            write_log(f"  ⚡ 消耗自然恩典buff - 获得0.5秒施法时间减少")
        
        # 检查并消耗万物平衡buff
        balance_buff = None
        if hasattr(player, 'buffs'):
            balance_buff = player.buffs.get_buff("万物平衡")
        
        if balance_buff:
            # 消耗一层万物平衡buff
            if balance_buff.stack_count > 1:
                balance_buff.stack_count -= 1
                write_log(f"  ⚖️ 万物平衡: 施法时间减少0.5秒, 剩余{balance_buff.stack_count}层")
            else:
                player.buffs.remove_buff("万物平衡", current_time, player)
                write_log(f"  ⚖️ 万物平衡: 施法时间减少0.5秒, buff已用完")
        
        # 显示星火术施法时间详情
        base_time = 3.5
        talent_reduction = 0.0
        if hasattr(player, 'talent_manager') and player.talent_manager:
            talent_reduction = player.talent_manager.get_starfire_cast_time_reduction()
        
        natures_grace_reduction = 0.5 if natures_grace_buff else 0.0
        balance_reduction = 0.5 if balance_buff else 0.0
        spell_haste = player.get_spell_haste_rating() if hasattr(player, 'get_spell_haste_rating') else 0.0
        
        details = []
        if talent_reduction > 0:
            details.append(f"强化星火-{talent_reduction:.1f}s")
        if natures_grace_reduction > 0:
            details.append("自然恩典-0.5s")
        if balance_reduction > 0:
            details.append("万物平衡-0.5s")
        if spell_haste > 0:
            details.append(f"极速{spell_haste:.1f}%")
        
        detail_str = f" ({', '.join(details)})" if details else ""
        write_log(f"  📏 星火术施法时间: {original_cast_time:.1f}s{detail_str}")
        
        # 调用父类的start_cast方法
        return super().start_cast(player, target, current_time)
    
    def _execute_effect(self, player, target, current_time: float):
        """执行星火术效果"""
        # 写入log的辅助函数
        def write_log(message):
            safe_print(message)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(message)
        
        write_log(f"[{current_time:7.2f}s] 🌟 星火术完成施法！")
        
        if self.damage and target:
            # 检查法术命中
            is_hit = self._check_spell_hit(player)
            if not is_hit:
                write_log(f"[{current_time:7.2f}s] ❌ 星火术被抵抗！")
                return {
                    "damage": 0,
                    "is_crit": False,
                    "skill_name": self.name,
                    "resisted": True
                }
            write_log(f"[{current_time:7.2f}s] ✅ 星火术命中！")
            
            # 随机基础伤害（在最小和最大值之间）
            base_damage = random.uniform(self.damage.base_damage_min, self.damage.base_damage_max)
            write_log(f"[{current_time:7.2f}s] 🎲 星火术基础伤害: {base_damage:.0f} (范围: {self.damage.base_damage_min}-{self.damage.base_damage_max})")
            
            # 基础伤害 + 法术强度加成
            spell_power = player.get_effective_stat_value("spell_power")
            spell_power_bonus = spell_power * self.damage.spell_power_ratio
            total_damage = base_damage + spell_power_bonus
            write_log(f"[{current_time:7.2f}s] 🔮 星火术法术强度加成: +{spell_power_bonus:.0f} (法强{spell_power:.0f} × {self.damage.spell_power_ratio:.1%})")
            
            # 应用月怒天赋的法术伤害加成
            if hasattr(player, 'talent_manager') and player.talent_manager:
                spell_damage_multiplier = player.talent_manager.get_spell_damage_multiplier()
                total_damage *= spell_damage_multiplier
                write_log(f"[{current_time:7.2f}s] 🌙 星火术月怒天赋: {total_damage/spell_damage_multiplier:.0f} × {spell_damage_multiplier:.2f} = {total_damage:.0f}")
            
            # 应用月蚀buff加成（星火术是奥术伤害）
            if hasattr(player, 'buffs'):
                lunar_eclipse_buff = player.buffs.get_buff("月蚀")
                if lunar_eclipse_buff:
                    damage_before_eclipse = total_damage
                    eclipse_multiplier = 1.0 + (lunar_eclipse_buff.value / 100.0)
                    total_damage *= eclipse_multiplier
                    write_log(f"[{current_time:7.2f}s] 🌙 月蚀: {damage_before_eclipse:.0f} × {eclipse_multiplier:.2f} = {total_damage:.0f}")
            
            # 使用统一的暴击检查方法
            from src.skills.spell_crit_checker import SpellCritChecker
            # 万物平衡181：星火术对月火目标暴击率 +2/4/6%
            crit_bonus = 0.0
            if hasattr(player, 'talent_manager') and player.talent_manager and hasattr(target, 'debuffs'):
                boat181 = player.talent_manager.get_talent("万物平衡181")
                if boat181 and boat181.current_rank > 0 and target.debuffs.has_buff("月火"):
                    crit_bonus += boat181.get_starfire_crit_bonus(player)
            
            crit_result = SpellCritChecker.check_spell_crit(
                player, "星火术", 
                crit_bonus=crit_bonus,
                current_time=current_time,
                log_callback=write_log
            )
            
            is_crit = crit_result["is_crit"]
            
            if is_crit:
                # 使用统一的暴击伤害计算
                final_crit_multiplier = SpellCritChecker.calculate_crit_damage_multiplier(player, self.damage.crit_multiplier)
                
                damage_before_crit = total_damage
                total_damage *= final_crit_multiplier
                write_log(f"[{current_time:7.2f}s] ⚡ 星火术暴击伤害: {damage_before_crit:.0f} × {final_crit_multiplier:.2f} = {total_damage:.0f}")
            
            write_log(f"[{current_time:7.2f}s] 💥 星火术最终伤害: {total_damage:.0f} -> {target.name}")
            
            # 对目标造成伤害
            target.take_damage(total_damage, self.damage.damage_type, is_crit, self.name, current_time)
            
            # 伤害造成后，检查是否触发自然恩典buff（任何暴击都触发）
            self._check_natures_grace_trigger(player, current_time, is_crit)
            
            # 检查艾露恩之镰触发
            self._check_elune_scythe_trigger(player, target, current_time, self.name, self.damage.damage_type.value)
            
            # 检查华丽血石匕首触发（直接伤害法术）
            self._check_bloodstone_dagger_trigger(player, target, current_time, self.name)
            
            # 检查日月蚀天赋触发（星火术触发日蚀）
            self._check_eclipse_trigger(player, current_time, "starfire", "星火术")
            
            return {
                "damage": total_damage,
                "is_crit": is_crit
            }


class Moonfire(DruidSkillBase):
    """月火术 - 基于Turtle WoW数据库 spell=9835"""
    
    def __init__(self):
        super().__init__("月火术", SkillType.INSTANT)
        self.cooldown = 0.0
        self.base_mana_cost = 375  # 基础法力消耗
        self.cost = SkillCost(ResourceType.MANA, 375)  # Turtle WoW数据库确认数值
        self.damage = SkillDamage(
            damage_type=DamageType.ARCANE,
            base_damage_min=195,  # 更新后的直接伤害范围
            base_damage_max=228,  # 更新后的直接伤害最大值
            weapon_damage_percent=0.0,
            attack_power_ratio=0.0,
            spell_power_ratio=0.152,  # 直接伤害法术强度加成 15.2%
            crit_multiplier=1.5
        )
        # DOT伤害参数 (Turtle WoW 1.17.2: 持续时间增加至18秒，增加2跳)
        self.dot_damage = 576  # 总DOT伤害
        self.base_dot_duration = 18.0  # 基础持续时间18秒
        self.dot_tick_interval = 3.0  # 每3秒跳一次，现在共6跳
        self.dot_spell_power_ratio = 0.777  # DOT的法术强度加成 77.7%
    
    def can_use(self, player, current_time: float) -> bool:
        """检查是否可以使用技能（考虑天赋效果）"""
        # 使用统一的法力消耗计算
        effective_cost = self.get_effective_mana_cost(player)
        self.cost.amount = int(effective_cost)
        
        return super().can_use(player, current_time)
    
    def _execute_effect(self, player, target, current_time: float):
        """执行月火术效果"""
        # 记录技能释放日志
        safe_print(f"[{current_time:7.2f}s] 🌙 月火术 -> 释放")
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(f"[{current_time:7.2f}s] 🌙 月火术 -> 释放")
        
        if self.damage and target:
            # 检查法术命中
            is_hit = self._check_spell_hit(player)
            if not is_hit:
                miss_msg = f"[{current_time:7.2f}s] ❌ 月火术被抵抗！"
                safe_print(miss_msg)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(miss_msg)
                return {
                    "damage": 0,
                    "is_crit": False,
                    "skill_name": self.name,
                    "resisted": True
                }
            
            hit_msg = f"[{current_time:7.2f}s] ✅ 月火术命中！"
            safe_print(hit_msg)
            if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(hit_msg)
            
            # 计算直接伤害（使用随机伤害范围）
            base_damage = random.uniform(self.damage.base_damage_min, self.damage.base_damage_max)
            spell_power = player.get_effective_stat_value("spell_power")
            direct_damage = base_damage + (spell_power * self.damage.spell_power_ratio)
            
            # 应用强化月火和月怒天赋的伤害加成
            if hasattr(player, 'talent_manager') and player.talent_manager:
                # 强化月火天赋伤害加成
                moonfire_bonus = player.talent_manager.get_moonfire_damage_bonus()
                direct_damage *= (1.0 + moonfire_bonus)
                
                # 月怒天赋法术伤害加成
                spell_damage_multiplier = player.talent_manager.get_spell_damage_multiplier()
                direct_damage *= spell_damage_multiplier
            
            # 应用月蚀buff加成（月火术是奥术伤害）
            if hasattr(player, 'buffs'):
                lunar_eclipse_buff = player.buffs.get_buff("月蚀")
                if lunar_eclipse_buff:
                    damage_before_eclipse = direct_damage
                    eclipse_multiplier = 1.0 + (lunar_eclipse_buff.value / 100.0)
                    direct_damage *= eclipse_multiplier
                    safe_print(f"[{current_time:7.2f}s] 🌙 月蚀: {damage_before_eclipse:.0f} × {eclipse_multiplier:.2f} = {direct_damage:.0f}")
            
            # 应用装备效果（月亮神像等）
            if hasattr(player, 'get_skill_damage_modifier'):
                equipment_multiplier = player.get_skill_damage_modifier("月火术")
                if equipment_multiplier != 1.0:
                    damage_before_equipment = direct_damage
                    direct_damage *= equipment_multiplier
                    safe_print(f"[{current_time:7.2f}s] 🏺 装备效果: {damage_before_equipment:.0f} × {equipment_multiplier:.2f} = {direct_damage:.0f}")
            
            # 使用统一的暴击检查方法（月火术有特殊的暴击率加成）
            from src.skills.spell_crit_checker import SpellCritChecker
            
            # 获取强化月火天赋的暴击率加成
            moonfire_crit_bonus = 0.0
            if hasattr(player, 'talent_manager') and player.talent_manager:
                moonfire_crit_bonus = player.talent_manager.get_moonfire_crit_bonus()
            
            def log_callback(msg):
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(msg)
            
            crit_result = SpellCritChecker.check_spell_crit(
                player, "月火术", 
                crit_bonus=moonfire_crit_bonus,  # 月火术有强化月火天赋的暴击率加成
                current_time=current_time,
                log_callback=log_callback
            )
            
            is_crit = crit_result["is_crit"]
            
            if is_crit:
                # 使用统一的暴击伤害计算
                final_crit_multiplier = SpellCritChecker.calculate_crit_damage_multiplier(player, self.damage.crit_multiplier)
                
                damage_before_crit = direct_damage
                direct_damage *= final_crit_multiplier
                
                # 日志输出暴击伤害（与愤怒术保持一致）
                log_msg = f"[{current_time:7.2f}s] ⚡ 月火术暴击伤害: {damage_before_crit:.0f} × {final_crit_multiplier:.2f} = {direct_damage:.0f}"
                safe_print(log_msg)
                if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                    player.strategy_manager._write_log(log_msg)
            
            # 造成直接伤害
            target.take_damage(direct_damage, self.damage.damage_type, is_crit, self.name, current_time)
            
            # 检查6T3平衡debuff触发（月火术触发平衡debuff）
            self._check_6t3_balance_debuff_trigger(player, target, current_time, "月火术")
            
            # 伤害造成后，检查是否触发自然恩典buff（任何暴击都触发）
            self._check_natures_grace_trigger(player, current_time, is_crit)
            
            # 检查艾露恩之镰触发
            self._check_elune_scythe_trigger(player, target, current_time, self.name, self.damage.damage_type.value)
            
            # 检查华丽血石匕首触发（月火术直接伤害可以触发）
            self._check_bloodstone_dagger_trigger(player, target, current_time, self.name)
            
            # 月火术不触发日月蚀（根据魔兽世界机制）
            
            # 应用DOT效果
            # 计算基础单次跳跃伤害（基于基础持续时间）
            base_tick_count = int(self.base_dot_duration / self.dot_tick_interval)
            base_dot_per_tick = (self.dot_damage + spell_power * self.dot_spell_power_ratio) / base_tick_count
            
            # 应用天赋加成（创世天赋+月怒天赋+强化月火天赋）
            dot_multiplier = 1.0
            spell_damage_multiplier = 1.0
            moonfire_bonus = 0.0
            eclipse_multiplier = 1.0
            if hasattr(player, 'talent_manager') and player.talent_manager:
                dot_multiplier = player.talent_manager.get_dot_damage_multiplier()  # 创世天赋
                spell_damage_multiplier = player.talent_manager.get_spell_damage_multiplier()  # 月怒天赋
                moonfire_bonus = player.talent_manager.get_moonfire_damage_bonus()  # 强化月火天赋
            
            # 应用月蚀buff加成（月火术是奥术伤害，受月蚀影响）
            if hasattr(player, 'buffs'):
                lunar_eclipse_buff = player.buffs.get_buff("月蚀")
                if lunar_eclipse_buff:
                    eclipse_multiplier = 1.0 + (lunar_eclipse_buff.value / 100.0)
            
            # 应用装备效果（月亮神像等）
            equipment_multiplier = 1.0
            if hasattr(player, 'get_skill_damage_modifier'):
                equipment_multiplier = player.get_skill_damage_modifier("月火术")
            
            final_dot_per_tick = base_dot_per_tick * dot_multiplier * spell_damage_multiplier * (1.0 + moonfire_bonus) * eclipse_multiplier * equipment_multiplier
            
            # 获取有效的持续时间（包含装备效果）
            effective_duration = self.base_dot_duration
            if hasattr(player, 'get_skill_duration_modifier'):
                duration_increase = player.get_skill_duration_modifier("月火术")
                effective_duration += duration_increase
            
            moonfire_dot = BuffEffect(
                name="月火",
                buff_type=BuffType.SPECIAL_EFFECT,
                value=final_dot_per_tick,
                duration=effective_duration,
                tick_interval=self.dot_tick_interval,
                on_tick=self._moonfire_dot_tick
            )
            # 添加玩家引用以便触发万物平衡
            moonfire_dot.player_ref = player
            target.apply_debuff(moonfire_dot, current_time)
            
            # 万物平衡天赋只在DOT跳跃时触发，这里不触发
            
            result = {
                "damage": direct_damage,
                "is_crit": is_crit,
                "dot_applied": True
            }
            
            # 瞬发技能需要手动通知策略管理器技能完成（因为不会调用_finish_cast）
            if hasattr(player, 'strategy_manager') and result:
                player.strategy_manager.on_skill_finish(self, result, current_time)
            
            return result
    
    
    def _moonfire_dot_tick(self, buff_effect):
        """月火术DOT跳跃效果"""
        # 这个方法会在Buff系统中被调用
        # 实际的DOT伤害在target的update中处理
        pass


class Insect_Swarm(DruidSkillBase):
    """虫群术 - 基于Turtle WoW数据库 spell=24977"""
    
    def __init__(self):
        super().__init__("虫群术", SkillType.INSTANT)
        self.cooldown = 0.0
        self.base_mana_cost = 160  # 基础法力消耗
        self.cost = SkillCost(ResourceType.MANA, 160)  # Turtle WoW数据库确认数值
        # 虫群术只有DOT伤害，没有直接伤害 (Turtle WoW 1.17.2: 持续时间增加至18秒，增加3跳)
        self.dot_damage = 486  # 总DOT伤害 (54*9跳)
        self.base_dot_duration = 18.0  # 基础持续时间18秒
        self.dot_tick_interval = 2.0  # 每2秒跳一次，现在共9跳
        self.dot_spell_power_ratio = 1.421  # DOT的法术强度加成 142.1%
    
    def can_use(self, player, current_time: float) -> bool:
        """检查是否可以使用技能（考虑天赋效果）"""
        # 使用统一的法力消耗计算
        effective_cost = self.get_effective_mana_cost(player)
        self.cost.amount = int(effective_cost)
        
        return super().can_use(player, current_time)
    
    def _execute_effect(self, player, target, current_time: float):
        """执行虫群术效果"""
        # 记录技能释放日志
        safe_print(f"[{current_time:7.2f}s] 🦗 虫群术 -> 释放")
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(f"[{current_time:7.2f}s] 🦗 虫群术 -> 释放")
        
        if target:
            # 检查法术命中
            is_hit = self._check_spell_hit(player)
            if not is_hit:
                safe_print(f"[{current_time:7.2f}s] ❌ 虫群术被抵抗！")
                return {
                    "damage": 0,
                    "is_crit": False,
                    "skill_name": self.name,
                    "resisted": True
                }
            # 计算DOT伤害
            spell_power = player.get_effective_stat_value("spell_power")
            # 计算基础单次跳跃伤害（基于基础持续时间）
            base_tick_count = int(self.base_dot_duration / self.dot_tick_interval)
            base_dot_per_tick = (self.dot_damage + spell_power * self.dot_spell_power_ratio) / base_tick_count
            
            # 应用天赋加成（创世天赋+月怒天赋）
            dot_multiplier = 1.0
            spell_damage_multiplier = 1.0
            eclipse_multiplier = 1.0
            if hasattr(player, 'talent_manager') and player.talent_manager:
                dot_multiplier = player.talent_manager.get_dot_damage_multiplier()  # 创世天赋
                spell_damage_multiplier = player.talent_manager.get_spell_damage_multiplier()  # 月怒天赋
            
            # 应用日蚀buff加成（虫群术是自然伤害，受日蚀影响）
            if hasattr(player, 'buffs'):
                solar_eclipse_buff = player.buffs.get_buff("日蚀")
                if solar_eclipse_buff:
                    eclipse_multiplier = 1.0 + (solar_eclipse_buff.value / 100.0)
            
            final_dot_per_tick = base_dot_per_tick * dot_multiplier * spell_damage_multiplier * eclipse_multiplier
            
            # 获取有效的持续时间（包含装备效果）
            effective_duration = self.base_dot_duration
            if hasattr(player, 'get_skill_duration_modifier'):
                duration_increase = player.get_skill_duration_modifier("虫群术")
                effective_duration += duration_increase
            
            insect_swarm_dot = BuffEffect(
                name="虫群",
                buff_type=BuffType.SPECIAL_EFFECT,
                value=final_dot_per_tick,
                duration=effective_duration,
                tick_interval=self.dot_tick_interval,
                on_tick=self._insect_swarm_dot_tick
            )
            # 添加玩家引用以便触发万物平衡
            insect_swarm_dot.player_ref = player
            target.apply_debuff(insect_swarm_dot, current_time)
            
            # 虫群术没有直接伤害，6T3效果只在DOT伤害时触发
            
            result = {
                "damage": 0,  # 虫群术没有直接伤害
                "is_crit": False,
                "dot_applied": True
            }
            
            # 瞬发技能需要手动通知策略管理器技能完成
            if hasattr(player, 'strategy_manager') and result:
                player.strategy_manager.on_skill_finish(self, result, current_time)
            
            return result
    
    def _insect_swarm_dot_tick(self, buff_effect):
        """虫群术DOT跳跃效果"""
        pass


class MoonkinForm(Skill):
    """月枭形态 - 变身技能"""
    
    def __init__(self):
        super().__init__("月枭形态", SkillType.INSTANT)
        self.cooldown = 0.0
        self.cast_time = 0.0  # 瞬发
        self.base_mana_cost = 0  # 22% of base mana - 需要在使用时计算
        self.cost = SkillCost(ResourceType.MANA, 0)  # 动态计算
        # 月枭形态没有直接伤害，是变身技能
        self.damage = None
        
        # 月枭形态效果
        self.armor_bonus = 3.6  # 装甲贡献增加360%
        self.mana_cost_reduction = 0.20  # 平衡法术法力消耗减少20%
        self.party_spell_crit_bonus = 3.0  # 队友法术暴击增加3%
        self.form_duration = -1  # 持续到手动取消或死亡
        
    def can_use(self, player, current_time: float) -> bool:
        """检查是否可以使用技能"""
        # 计算22%基础法力消耗
        base_mana = 1000  # 假设基础法力为1000，实际应该从玩家属性获取
        mana_cost = int(base_mana * 0.22)
        self.cost.amount = mana_cost
        
        return super().can_use(player, current_time)
    
    def _execute_effect(self, player, target, current_time: float):
        """执行月枭形态变身效果"""
        from src.player.buff_system import CommonBuffs
        
        # 应用月枭形态效果
        if hasattr(player, 'buff_manager'):
            # 装甲加成 (360%增加)
            armor_buff = CommonBuffs.create_armor_buff("月枭形态护甲", self.armor_bonus)
            player.buff_manager.apply_buff(armor_buff)
            
            # 法力消耗减少 (20%)
            mana_reduction_buff = CommonBuffs.create_mana_cost_reduction_buff(
                "月枭形态法力减免", self.mana_cost_reduction
            )
            player.buff_manager.apply_buff(mana_reduction_buff)
            
            safe_print(f"🌙 {player.name if hasattr(player, 'name') else '德鲁伊'} 变身为月枭形态！")
            safe_print(f"   • 装甲贡献增加 {self.armor_bonus*100:.0f}%")
            safe_print(f"   • 平衡法术法力消耗减少 {self.mana_cost_reduction*100:.0f}%")
            safe_print(f"   • 队友法术暴击增加 {self.party_spell_crit_bonus:.0f}%")
    
    def _apply_moonkin_effects(self, player):
        """直接应用枭兽形态效果（用于初始化）"""
        from src.player.buff_system import CommonBuffs

# 应用月枭形态效果
        if hasattr(player, 'buffs'):
            # 装甲加成 (360%增加)
            armor_buff = CommonBuffs.create_armor_buff("月枭形态护甲", self.armor_bonus)
            player.buffs.apply_buff(armor_buff, 0.0)
            
            # 法力消耗减少 (20%)
            mana_reduction_buff = CommonBuffs.create_mana_cost_reduction_buff(
                "月枭形态法力减免", self.mana_cost_reduction
            )
            player.buffs.apply_buff(mana_reduction_buff, 0.0)


class DruidSkillManager:
    """德鲁伊技能管理器"""
    
    def __init__(self):
        self.skills = {
            "愤怒术": Wrath(),
            "星火术": Starfire(),
            "月火术": Moonfire(),
            "虫群术": Insect_Swarm(),
            "月枭形态": MoonkinForm()
        }
    
    def get_skill(self, name: str) -> Skill:
        """获取技能"""
        return self.skills.get(name)
    
    def get_available_skills(self, player, current_time: float) -> list:
        """获取当前可用的技能列表"""
        available = []
        for name, skill in self.skills.items():
            if skill.can_use(player, current_time):
                available.append(name)
        return available
    
    def update_all_skills(self, player, target, current_time: float):
        """更新所有技能状态"""
        for skill in self.skills.values():
            skill.update(player, target, current_time)
    
    def get_skills_summary(self, current_time: float) -> dict:
        """获取技能状态摘要"""
        summary = {}
        for name, skill in self.skills.items():
            summary[name] = skill.get_skill_info(current_time)
        return summary
