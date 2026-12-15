"""
德鲁伊天赋定义
包含平衡系、野性战斗系和恢复系天赋
"""
from src.talents.talent_base import Talent, TalentType, TalentTree, TalentEffect, TalentManager
from typing import Dict, Any


class Genesis(Talent):
    """创世 - 增加周期性魔法法术和效果的伤害和治疗"""
    
    def __init__(self):
        super().__init__(
            name="创世",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=3,
            talent_id=17111  # 基础ID，17111, 17112, 17113
        )
        
        # 每级增加5%，满级15%
        self.dot_damage_bonus = TalentEffect(
            name="DOT伤害加成",
            description="增加周期性魔法法术和效果的伤害",
            value=15.0,  # 满级15%
            max_rank=3,
            current_rank=0
        )
        self.effects.append(self.dot_damage_bonus)
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用创世天赋效果"""
        if self.current_rank == 0:
            return {}
        
        # 计算当前等级的DOT伤害加成
        bonus_percent = (self.current_rank * 5.0) / 100.0  # 每级5%
        
        return {
            "dot_damage_multiplier": 1.0 + bonus_percent,
            "hot_healing_multiplier": 1.0 + bonus_percent
        }
    
    def get_dot_damage_multiplier(self) -> float:
        """获取DOT伤害倍数"""
        if self.current_rank == 0:
            return 1.0
        return 1.0 + (self.current_rank * 5.0) / 100.0


class ImprovedWrath(Talent):
    """强化愤怒 - 减少愤怒术施法时间"""
    
    def __init__(self):
        super().__init__(
            name="强化愤怒",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=5,
            talent_id=16814
        )
        
        self.cast_time_reduction = TalentEffect(
            name="施法时间减少",
            description="减少愤怒术的施法时间",
            value=1.0,  # 满级1秒
            max_rank=5,
            current_rank=0
        )
        self.effects.append(self.cast_time_reduction)
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用强化愤怒效果"""
        if self.current_rank == 0:
            return {}
        
        # 每级减少0.1秒施法时间，满级0.5秒
        reduction = self.current_rank * 0.1
        
        return {
            "wrath_cast_time_reduction": reduction
        }


class Vengeance(Talent):
    """复仇 - 增加星火术、月火术和愤怒术的暴击伤害加成"""
    
    def __init__(self):
        super().__init__(
            name="复仇",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=5,
            talent_id=16909  # 基础ID，16909-16913
        )
        
        self.crit_damage_bonus = TalentEffect(
            name="暴击伤害加成",
            description="增加星火术、月火术和愤怒术的暴击伤害加成",
            value=100.0,  # 满级100%
            max_rank=5,
            current_rank=0
        )
        self.effects.append(self.crit_damage_bonus)
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用复仇天赋效果"""
        if self.current_rank == 0:
            return {}
        
        # 每级增加20%暴击伤害加成
        bonus_percent = self.current_rank * 20.0
        
        return {
            "spell_crit_damage_bonus": bonus_percent / 100.0
        }
    
    def get_crit_damage_bonus(self) -> float:
        """获取暴击伤害加成倍数"""
        if self.current_rank == 0:
            return 0.0
        return (self.current_rank * 20.0) / 100.0


class Moonglow(Talent):
    """月辉 - 减少德鲁伊法术的法力消耗"""
    
    def __init__(self):
        super().__init__(
            name="月辉",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=3,
            talent_id=16845  # 基础ID，16845-16847
        )
        
        self.mana_cost_reduction = TalentEffect(
            name="法力消耗减少",
            description="减少月火术、星火术、愤怒术等法术的法力消耗",
            value=9.0,  # 满级9%
            max_rank=3,
            current_rank=0
        )
        self.effects.append(self.mana_cost_reduction)
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用月辉天赋效果"""
        if self.current_rank == 0:
            return {}
        
        # 每级减少3%法力消耗
        reduction_percent = self.current_rank * 3.0
        
        return {
            "spell_mana_cost_reduction": reduction_percent / 100.0
        }
    
    def get_mana_cost_multiplier(self) -> float:
        """获取法力消耗倍数"""
        if self.current_rank == 0:
            return 1.0
        reduction = (self.current_rank * 3.0) / 100.0
        return 1.0 - reduction


class Eclipse(Talent):
    """日月食 - 愤怒和星火术有几率触发日月食效果"""
    
    def __init__(self):
        super().__init__(
            name="日月食",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=1,
            talent_id=319
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用日月食效果"""
        if self.current_rank == 0:
            return {}
        
        return {
            "eclipse_active": True,
            "wrath_arcane_eclipse_chance": 30.0,  # 愤怒术30%几率触发奥术日蚀
            "starfire_nature_eclipse_chance": 50.0  # 星火术50%几率触发自然日蚀
        }
    
    def get_eclipse_damage_bonus(self, player, spell_crit_chance: float) -> float:
        """计算日月蚀伤害加成：10% + 60% × 法术暴击几率"""
        base_bonus = 10.0  # 基础10%
        crit_bonus = 60.0 * (spell_crit_chance / 100.0)  # 60% × 暴击率
        return base_bonus + crit_bonus


class Eclipse181(Talent):
    """
    日月食181 (Eclipse, 1.81补充天赋) - Rank 1/1

    效果：
    - 愤怒术触发月蚀几率 40%（替换旧版30%）
    - 星火术触发日蚀几率 60%（替换旧版50%）
    """

    def __init__(self):
        super().__init__(
            name="日月食181",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=1,
            talent_id=181319  # 项目内占位ID
        )

    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用日月食181效果"""
        if self.current_rank == 0:
            return {}

        return {
            "eclipse_181_enabled": True,
            "wrath_eclipse_trigger_chance": 40.0,
            "starfire_eclipse_trigger_chance": 60.0
        }

    def get_wrath_eclipse_trigger_chance(self) -> float:
        """获取愤怒术触发月蚀几率（40%）"""
        return 40.0 if self.current_rank > 0 else 0.0

    def get_starfire_eclipse_trigger_chance(self) -> float:
        """获取星火术触发日蚀几率（60%）"""
        return 60.0 if self.current_rank > 0 else 0.0


class BalanceOfAllThings(Talent):
    """
    万物平衡 (Balance of All Things) #317 - Rank 5/5
    
    虫群术有 [6/12/18/24/30]% 几率减少下一个星火术施法时间0.5秒
    月火术有 [6/12/18/24/30]% 几率减少下一个愤怒术法力消耗50%
    
    效果说明：
    - 虫群术DOT跳跃时有几率触发"万物平衡"buff，星火术消耗此buff减少施法时间0.5秒
    - 月火术DOT跳跃时有几率触发"自然恩赐"buff，愤怒术消耗此buff减少法力消耗50%
    - 两种buff互相独立，可以同时存在
    """
    
    def __init__(self):
        super().__init__(
            name="万物平衡",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=5,
            talent_id=51433  # 基础ID，51433-51437
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用万物平衡效果"""
        if self.current_rank == 0:
            return {}
        
        # 计算当前等级的触发几率 (每级6%)
        trigger_chance = self.current_rank * 6.0
        
        return {
            "balance_of_all_things_enabled": True,
            "insect_swarm_trigger_chance": trigger_chance,  # 虫群术触发几率
            "moonfire_trigger_chance": trigger_chance,      # 月火术触发几率
            "starfire_cast_time_reduction": 0.5,           # 星火术施法时间减少0.5秒
            "wrath_mana_cost_reduction_percent": 50.0       # 愤怒术法力消耗减少50%
        }
    
    def get_trigger_chance(self) -> float:
        """获取触发几率"""
        return self.current_rank * 6.0


class BalanceOfAllThings181(Talent):
    """
    万物平衡181 (Balance of All Things, 1.81改版) - Rank 3/3
    
    英文描述（原文）：
    Balance of All Things: Reduced from 5 points to 3 points and functionality reworked:
    - Damaging a target affected by Insect Swarm with your Wrath spell returns 10/20/30% of its mana cost back to you.
    - Starfire has a 2/4/6% higher chance to critically strike against targets affected by Moonfire.
    
    中文翻译：
    万物平衡：天赋点数由5点下调为3点，并重做效果：
    - 你的【愤怒术】对受到【虫群】影响的目标造成伤害时，会返还该次【愤怒术】法力消耗的10/20/30%。
    - 你的【星火术】对受到【月火】影响的目标时，暴击几率提高2/4/6%。
    """
    
    def __init__(self):
        super().__init__(
            name="万物平衡181",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=3,
            talent_id=51433  # 复用“万物平衡”基础ID作为占位（此项目不依赖真实spell_id）
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用万物平衡181效果"""
        if self.current_rank == 0:
            return {}
        
        return {
            "balance_of_all_things_181_enabled": True,
            "wrath_insect_swarm_mana_refund_percent": self.get_wrath_mana_refund_percent(player),
            "starfire_moonfire_crit_bonus": self.get_starfire_crit_bonus(player)
        }
    
    def get_wrath_mana_refund_percent(self, player=None) -> float:
        """获取愤怒术对虫群目标的返蓝百分比（10/20/30%）"""
        base = float(self.current_rank * 10.0)
        multiplier = 1.0
        if player and hasattr(player, 'talent_manager') and player.talent_manager:
            if hasattr(player.talent_manager, 'get_balance_talent_bonus_multiplier'):
                multiplier = float(player.talent_manager.get_balance_talent_bonus_multiplier(player))
        return base * multiplier
    
    def get_starfire_crit_bonus(self, player=None) -> float:
        """获取星火术对月火目标的额外暴击率（3/6/9%）"""
        base = float(self.current_rank * 3.0)
        multiplier = 1.0
        if player and hasattr(player, 'talent_manager') and player.talent_manager:
            if hasattr(player.talent_manager, 'get_balance_talent_bonus_multiplier'):
                multiplier = float(player.talent_manager.get_balance_talent_bonus_multiplier(player))
        return base * multiplier


class Moonfury181(Talent):
    """
    月怒181 (Moonfury, 1.81改版) - Rank 3/3
    
    效果：
    - 使你的法术伤害提高4/8/12%。
    """
    
    def __init__(self):
        super().__init__(
            name="月怒181",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=3,
            talent_id=16896  # 复用“月怒”基础ID作为占位
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用月怒181效果"""
        if self.current_rank == 0:
            return {}
        
        return {
            "moonfury_181_enabled": True,
            "spell_damage_bonus": self.get_spell_damage_bonus()
        }
    
    def get_spell_damage_bonus(self) -> float:
        """获取法术伤害加成（4/8/12%）"""
        return (self.current_rank * 4.0) / 100.0


class ImprovedStarfire(Talent):
    """强化星火 - 减少星火术施法时间并增加眩晕几率"""
    
    def __init__(self):
        super().__init__(
            name="强化星火",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=3,
            talent_id=16850  # 基础ID，16850, 16923, 16924
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用强化星火效果"""
        if self.current_rank == 0:
            return {}
        
        # 施法时间减少和眩晕几率
        cast_reduction = [0.2, 0.3, 0.5][self.current_rank - 1]  # 0.2/0.3/0.5秒
        stun_chance = [5.0, 10.0, 15.0][self.current_rank - 1]  # 5/10/15%
        
        return {
            "starfire_cast_time_reduction": cast_reduction,
            "starfire_stun_chance": stun_chance
        }


class NaturesGrace(Talent):
    """自然恩典 - 法术暴击减少下个法术施法时间"""
    
    def __init__(self):
        super().__init__(
            name="自然恩典",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=1,
            talent_id=16880
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用自然恩典效果"""
        if self.current_rank == 0:
            return {}
        
        return {
            "natures_grace_active": True,
            "next_spell_cast_reduction": 0.5  # 减少0.5秒
        }


class ImprovedMoonfire(Talent):
    """强化月火 - 增加月火术伤害和暴击几率"""
    
    def __init__(self):
        super().__init__(
            name="强化月火",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=2,
            talent_id=16821  # 基础ID，16821, 16822
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用强化月火效果"""
        if self.current_rank == 0:
            return {}
        
        # 每级5%伤害和暴击几率提升
        damage_bonus = self.current_rank * 5.0
        crit_bonus = self.current_rank * 5.0
        
        return {
            "moonfire_damage_bonus": damage_bonus / 100.0,
            "moonfire_crit_bonus": crit_bonus
        }


class Moonfury(Talent):
    """月怒 - 增加所有法术伤害"""
    
    def __init__(self):
        super().__init__(
            name="月怒",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=3,
            talent_id=16896  # 基础ID，16896, 16897, 16899
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用月怒效果"""
        if self.current_rank == 0:
            return {}
        
        # 每级增加3%法术伤害，满级10%
        if self.current_rank == 1:
            damage_bonus = 3.0
        elif self.current_rank == 2:
            damage_bonus = 6.0
        elif self.current_rank == 3:
            damage_bonus = 10.0
        else:
            damage_bonus = 0.0
        
        return {
            "spell_damage_bonus": damage_bonus / 100.0
        }


class NaturalWeapons(Talent):
    """自然武器 - 增加物理伤害和命中率"""
    
    def __init__(self):
        super().__init__(
            name="自然武器",
            talent_type=TalentType.PASSIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=3,
            talent_id=45715  # 基础ID，45715-45717
        )
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用自然武器效果"""
        if self.current_rank == 0:
            return {}
        
        # 物理伤害和命中率提升
        damage_bonus = [3.0, 6.0, 10.0][self.current_rank - 1]
        hit_bonus = [1.0, 2.0, 3.0][self.current_rank - 1]
        
        return {
            "physical_damage_bonus": damage_bonus / 100.0,
            "spell_hit_bonus": hit_bonus
        }


class MoonkinForm(Talent):
    """枭兽形态 - 学习月枭形态变身技能"""
    
    def __init__(self):
        super().__init__(
            name="枭兽形态",
            talent_type=TalentType.ACTIVE,
            talent_tree=TalentTree.BALANCE,
            max_rank=1,
            talent_id=24858
        )
        
        self.moonkin_form_skill = TalentEffect(
            name="月枭形态技能",
            description="解锁月枭形态变身技能",
            value=1.0,
            max_rank=1,
            current_rank=0
        )
        self.effects.append(self.moonkin_form_skill)
    
    def apply_effect(self, player=None, target=None, skill=None) -> Dict[str, Any]:
        """应用枭兽形态效果 - 解锁月枭形态技能"""
        if self.current_rank == 0:
            return {}
        
        return {
            "moonkin_form_available": True,  # 解锁月枭形态技能
            "learns_moonkin_form": True
        }
    
    def grants_moonkin_form(self) -> bool:
        """检查是否解锁月枭形态技能"""
        return self.current_rank > 0


class DruidTalentManager(TalentManager):
    """德鲁伊天赋管理器"""
    
    def __init__(self):
        super().__init__()
        self._setup_default_talents()
    
    def _setup_default_talents(self):
        """设置默认天赋"""
        # 平衡系天赋
        self.add_talent(Genesis())
        self.add_talent(ImprovedWrath())
        self.add_talent(ImprovedStarfire())
        self.add_talent(Vengeance())
        self.add_talent(Moonglow())
        self.add_talent(Eclipse())
        self.add_talent(Eclipse181())
        self.add_talent(BalanceOfAllThings())
        self.add_talent(BalanceOfAllThings181())
        self.add_talent(NaturesGrace())
        self.add_talent(ImprovedMoonfire())
        self.add_talent(Moonfury())
        self.add_talent(Moonfury181())
        self.add_talent(NaturalWeapons())
        self.add_talent(MoonkinForm())
    
    def setup_balance_build(self):
        """设置平衡德鲁伊天赋构建"""
        # 设置一个典型的平衡德鲁伊天赋配置
        self.set_talent_rank("创世", 3)  # 满级创世
        self.set_talent_rank("强化愤怒", 5)  # 满级强化愤怒
        self.set_talent_rank("强化星火", 3)  # 满级强化星火
        self.set_talent_rank("复仇", 5)  # 满级复仇
        self.set_talent_rank("月辉", 3)  # 满级月辉
        self.set_talent_rank("日月食181", 1)  # 日月食181
        self.set_talent_rank("万物平衡", 5)  # 满级万物平衡
        self.set_talent_rank("自然恩典", 1)  # 自然恩典
        self.set_talent_rank("强化月火", 2)  # 满级强化月火
        # 1.81：月怒181替换旧月怒
        self.set_talent_rank("月怒181", 3)  # 满级月怒181
        self.set_talent_rank("自然武器", 3)  # 满级自然武器
        self.set_talent_rank("枭兽形态", 1)  # 枭兽形态
    
    def get_dot_damage_multiplier(self) -> float:
        """获取DOT伤害倍数（来自创世天赋）"""
        genesis = self.get_talent("创世")
        if genesis and isinstance(genesis, Genesis):
            return genesis.get_dot_damage_multiplier()
        return 1.0
    
    def get_wrath_cast_time_reduction(self) -> float:
        """获取愤怒术施法时间减少"""
        talent = self.get_talent("强化愤怒")
        if talent and talent.current_rank > 0:
            return talent.current_rank * 0.1  # 每级0.1秒，满级0.5秒
        return 0.0
    
    def get_starfire_cast_time_reduction(self) -> float:
        """获取星火术施法时间减少"""
        talent = self.get_talent("强化星火")
        if talent and talent.current_rank > 0:
            # 根据强化星火天赋定义：每级的减少时间不是线性的
            reductions = [0.2, 0.3, 0.5]  # 对应1/2/3级的减少时间
            return reductions[talent.current_rank - 1]
        return 0.0
    
    def get_spell_crit_bonus(self) -> float:
        """获取法术暴击加成"""
        moonkin = self.get_talent("枭兽形态")
        if moonkin and moonkin.current_rank > 0:
            return 3.0
        return 0.0
    
    def get_crit_damage_bonus(self) -> float:
        """获取暴击伤害加成（来自复仇天赋）"""
        vengeance = self.get_talent("复仇")
        if vengeance and isinstance(vengeance, Vengeance):
            return vengeance.get_crit_damage_bonus()
        return 0.0
    
    def get_mana_cost_multiplier(self) -> float:
        """获取法力消耗倍数（综合月辉天赋和枭兽形态）"""
        total_reduction = 0.0
        
        # 月辉天赋：减少9%法力消耗
        moonglow = self.get_talent("月辉")
        if moonglow and isinstance(moonglow, Moonglow):
            total_reduction += moonglow.current_rank * 3.0  # 每级3%，满级9%
        
        # 枭兽形态：减少20%法力消耗
        moonkin = self.get_talent("枭兽形态")
        if moonkin and moonkin.current_rank > 0:
            total_reduction += 20.0  # 减少20%
        
        # 返回最终倍数（1 - 总减免百分比）
        return max(0.0, 1.0 - total_reduction / 100.0)
    
    def get_balance_talent_enhancement(self, player=None) -> dict:
        """获取万物平衡天赋增强效果（来自5T3.5套装）"""
        if player and hasattr(player, 'bonuses'):
            for bonus in player.bonuses:
                if bonus.get('type') == 'balance_talent_enhancement':
                    return {
                        'mana_reduction': bonus.get('mana_reduction', 0.75),
                        'cast_time_reduction': bonus.get('cast_time_reduction', 0.75)
                    }
        return {'mana_reduction': 0.5, 'cast_time_reduction': 0.5}  # 默认天赋效果

    def get_balance_talent_bonus_multiplier(self, player=None) -> float:
        """获取平衡系“万物平衡”相关天赋的通用倍率（5T3.5：+50%）"""
        if player and hasattr(player, 'bonuses'):
            for bonus in player.bonuses:
                if bonus.get('type') == 'balance_talent_enhancement':
                    return 1.5
        return 1.0
    
    def get_spell_damage_multiplier(self) -> float:
        """获取法术伤害倍数（来自月怒/月怒181天赋）"""
        moonfury181 = self.get_talent("月怒181")
        if moonfury181 and moonfury181.current_rank > 0:
            effects = moonfury181.apply_effect()
            return 1.0 + effects.get("spell_damage_bonus", 0.0)
        
        moonfury = self.get_talent("月怒")
        if moonfury and moonfury.current_rank > 0:
            effects = moonfury.apply_effect()
            return 1.0 + effects.get("spell_damage_bonus", 0.0)
        return 1.0
    
    def get_moonfire_damage_bonus(self) -> float:
        """获取月火术伤害加成（来自强化月火天赋）"""
        improved_moonfire = self.get_talent("强化月火")
        if improved_moonfire and improved_moonfire.current_rank > 0:
            effects = improved_moonfire.apply_effect()
            return effects.get("moonfire_damage_bonus", 0.0)
        return 0.0
    
    def get_moonfire_crit_bonus(self) -> float:
        """获取月火术暴击加成（来自强化月火天赋）"""
        improved_moonfire = self.get_talent("强化月火")
        if improved_moonfire and improved_moonfire.current_rank > 0:
            effects = improved_moonfire.apply_effect()
            return effects.get("moonfire_crit_bonus", 0.0)
        return 0.0
    
    def get_improved_starfire_cast_reduction(self) -> float:
        """获取强化星火的施法时间减少"""
        improved_starfire = self.get_talent("强化星火")
        if improved_starfire and improved_starfire.current_rank > 0:
            effects = improved_starfire.apply_effect()
            return effects.get("starfire_cast_time_reduction", 0.0)
        return 0.0

    def get_wrath_eclipse_trigger_chance(self) -> float:
        """获取愤怒术触发月蚀总几率（旧版30% / 181版40%）"""
        eclipse181 = self.get_talent("日月食181")
        if eclipse181 and isinstance(eclipse181, Eclipse181):
            return min(100.0, eclipse181.get_wrath_eclipse_trigger_chance())
        eclipse = self.get_talent("日月食")
        if eclipse and isinstance(eclipse, Eclipse) and eclipse.current_rank > 0:
            return 30.0
        return 0.0

    def get_starfire_eclipse_trigger_chance(self) -> float:
        """获取星火术触发日蚀总几率（旧版50% / 181版60%）"""
        eclipse181 = self.get_talent("日月食181")
        if eclipse181 and isinstance(eclipse181, Eclipse181):
            return min(100.0, eclipse181.get_starfire_eclipse_trigger_chance())
        eclipse = self.get_talent("日月食")
        if eclipse and isinstance(eclipse, Eclipse) and eclipse.current_rank > 0:
            return 50.0
        return 0.0
