"""
玩家主类
整合属性系统和Buff系统
"""
from typing import Dict, List, Optional
from enum import Enum
from src.player.player_stats import PlayerStats, StatType
from src.player.buff_system import BuffManager, BuffEffect, BuffType


class ResourceType(Enum):
    """资源类型"""
    MANA = "mana"
    RAGE = "rage"
    HEALTH = "health"


class Player:
    """玩家类"""
    
    def __init__(self, config: dict = None):
        if config is None:
            config = {}
        
        self.name = config.get("name", "玩家")
        self.level = config.get("level", 60)
        
        # 核心系统
        self.stats = PlayerStats()
        self.buffs = BuffManager()
        self.talent_manager = None  # 天赋管理器，将在具体职业中设置
        
        # 应用配置中的属性
        if "stats" in config:
            self._apply_config_stats(config["stats"])
        
        # 资源系统
        self.health = config.get("health", 100)
        self.max_health = config.get("max_health", self.health)
        self.mana = config.get("mana", 100)
        self.max_mana = config.get("max_mana", self.mana)
        self.rage = 0
        self.max_rage = 100
        
        # 状态
        self.is_alive = True
        self.in_combat = False
        self.global_cooldown = 0.0
        self.current_target = None
        
        # 施法状态管理
        self.is_casting = False
        self.casting_skill = None
        self.cast_start_time = 0.0
        self.cast_duration = 0.0
        
        # 法术属性
        self.spell_hit_chance = 0.0
    
    def _apply_config_stats(self, stats_config: dict):
        """应用配置中的属性"""
        # 设置基础属性
        if "strength" in stats_config:
            self.stats.base_stats.strength = stats_config["strength"]
        if "agility" in stats_config:
            self.stats.base_stats.agility = stats_config["agility"]
        if "stamina" in stats_config:
            self.stats.base_stats.stamina = stats_config["stamina"]
        if "intellect" in stats_config:
            self.stats.base_stats.intellect = stats_config["intellect"]
        if "spirit" in stats_config:
            self.stats.base_stats.spirit = stats_config["spirit"]
        
        # 设置战斗属性
        if "spell_power" in stats_config:
            self.stats.combat_stats.spell_power = stats_config["spell_power"]
            self.stats._direct_set_stats.add("spell_power")
        if "spell_crit_chance" in stats_config:
            self.stats.combat_stats.spell_crit_chance = stats_config["spell_crit_chance"]
            self.stats._direct_set_stats.add("spell_crit_chance")
        if "spell_hit_chance" in stats_config:
            self.stats.combat_stats.spell_hit_chance = stats_config["spell_hit_chance"]
            self.stats._direct_set_stats.add("spell_hit_chance")
        if "spell_haste" in stats_config:
            self.stats.combat_stats.spell_haste = stats_config["spell_haste"]
            self.stats._direct_set_stats.add("spell_haste")
        
        # 重新计算属性
        self.stats._calculate_combat_stats()
        
    def set_base_attributes(self, strength: int = 0, agility: int = 0, 
                          stamina: int = 0, intellect: int = 0, spirit: int = 0):
        """设置基础属性"""
        self.stats.set_base_stats(strength, agility, stamina, intellect, spirit)
        self._update_derived_stats()
    
    def _update_derived_stats(self):
        """更新派生属性"""
        # 生命值和法力值不再自动计算，直接使用配置中设置的值
        # 如果当前生命/法力超过最大值，调整
        if self.health > self.max_health:
            self.health = self.max_health
        if self.mana > self.max_mana:
            self.mana = self.max_mana
        
        # 如果当前法力小于最大值，设置为满法力（初始化时）
        if self.mana < self.max_mana and self.mana == 100:
            self.mana = self.max_mana
        
        # 设置法术命中等级到战斗属性中（只有在没有通过配置设置时才使用默认值）
        if self.spell_hit_chance > 0 and 'spell_hit_chance' not in self.stats._direct_set_stats:
            self.stats.combat_stats.spell_hit_chance = self.spell_hit_chance
    
    def apply_buff(self, buff: BuffEffect, current_time: float = None) -> bool:
        """应用Buff并更新属性"""
        success = self.buffs.apply_buff(buff, current_time)
        if success:
            self._apply_buff_to_stats(buff)
        return success
    
    def _apply_buff_to_stats(self, buff: BuffEffect):
        """将Buff效果应用到属性系统"""
        if buff.buff_type == BuffType.STAT_BOOST:
            if "力量" in buff.name:
                self.stats.add_stat_modifier(buff.name, StatType.STRENGTH, buff.value)
            elif "攻击强度" in buff.name:
                self.stats.add_stat_modifier(buff.name, StatType.ATTACK_POWER, buff.value)
            elif "暴击" in buff.name:
                self.stats.add_stat_modifier(buff.name, StatType.CRIT_CHANCE, buff.value)
            elif "命中" in buff.name:
                self.stats.add_stat_modifier(buff.name, StatType.HIT_CHANCE, buff.value)
            elif "萨菲隆精华" in buff.name:
                self.stats.add_stat_modifier(buff.name, StatType.SPELL_POWER, buff.value)
            elif "短暂能量" in buff.name:
                self.stats.add_stat_modifier(buff.name, StatType.SPELL_POWER, buff.value)
    
    def remove_buff(self, buff_name: str, current_time: float = None) -> bool:
        """移除Buff并更新属性"""
        buff = self.buffs.get_buff(buff_name)
        if buff:
            self._remove_buff_from_stats(buff)
            return self.buffs.remove_buff(buff_name, current_time, self)
        return False
    
    def get_active_buffs(self) -> List[BuffEffect]:
        """获取当前活跃的Buff列表 - 规范要求的接口"""
        return self.buffs.get_active_buffs()
    
    def consume_resource(self, resource_type: ResourceType, amount: int) -> bool:
        """消耗资源，返回是否成功 - 规范要求的接口"""
        if resource_type == ResourceType.MANA:
            if self.mana >= amount:
                self.mana -= amount
                return True
            return False
        elif resource_type == ResourceType.RAGE:
            if self.rage >= amount:
                self.rage -= amount
                return True
            return False
        elif resource_type == ResourceType.HEALTH:
            if self.health >= amount:
                self.health -= amount
                if self.health <= 0:
                    self.is_alive = False
                return True
            return False
        return False
    
    def _remove_buff_from_stats(self, buff: BuffEffect):
        """从属性系统移除Buff效果"""
        if buff.buff_type == BuffType.STAT_BOOST:
            if "力量" in buff.name:
                self.stats.remove_stat_modifier(buff.name, StatType.STRENGTH)
            elif "攻击强度" in buff.name:
                self.stats.remove_stat_modifier(buff.name, StatType.ATTACK_POWER)
            elif "暴击" in buff.name:
                self.stats.remove_stat_modifier(buff.name, StatType.CRIT_CHANCE)
            elif "命中" in buff.name:
                self.stats.remove_stat_modifier(buff.name, StatType.HIT_CHANCE)
            elif "萨菲隆精华" in buff.name:
                self.stats.remove_stat_modifier(buff.name, StatType.SPELL_POWER)
            elif "短暂能量" in buff.name:
                self.stats.remove_stat_modifier(buff.name, StatType.SPELL_POWER)
    
    def update(self, current_time: float, delta_time: float):
        """更新玩家状态（每帧调用）"""
        # 更新Buff系统
        self.buffs.update_buffs(current_time, self)
        
        # 更新冷却时间
        if self.global_cooldown > 0:
            self.global_cooldown = max(0, self.global_cooldown - delta_time)
        
        # 检查施法是否完成
        if self.is_casting and self.is_casting_complete(current_time):
            self.finish_casting()
        
        # 资源回复逻辑可以在这里添加
        self.regenerate_resources(delta_time)
    
    def regenerate_resources(self, delta_time: float):
        """资源回复"""
        # 法力回复（德鲁伊等法系职业）
        mana_regen_rate = self.stats.get_effective_stat(StatType.MANA_REGEN)
        if not self.in_combat:
            # 脱战状态下的回复（完整回复）
            mana_regen = mana_regen_rate * delta_time
            self.mana = min(self.max_mana, self.mana + mana_regen)
        else:
            # 战斗中法力回复减少到30%
            combat_mana_regen = mana_regen_rate * 0.3 * delta_time
            self.mana = min(self.max_mana, self.mana + combat_mana_regen)
            
            # 战斗中怒气缓慢回复（仅战士机制）
            if hasattr(self, 'class_type') and self.class_type == 'warrior':
                rage_regen = 2.0 * delta_time  # 每秒回复2点怒气
                self.rage = min(self.max_rage, self.rage + rage_regen)
    
    def can_cast_spell(self, mana_cost: int) -> bool:
        """检查是否能释放法术"""
        return (self.is_alive and 
                self.mana >= mana_cost and 
                self.global_cooldown <= 0 and
                not self.is_casting)
    
    def can_use_ability(self, rage_cost: int = 0) -> bool:
        """检查是否能使用技能"""
        return (self.is_alive and 
                self.rage >= rage_cost and 
                self.global_cooldown <= 0)
    
    def spend_mana(self, amount: int):
        """消耗法力"""
        self.mana = max(0, self.mana - amount)
    
    def spend_rage(self, amount: int):
        """消耗怒气"""
        self.rage = max(0, self.rage - amount)
    
    def gain_rage(self, amount: int):
        """获得怒气"""
        self.rage = min(self.max_rage, self.rage + amount)
    
    def trigger_gcd(self, duration: float = 1.5):
        """触发公共冷却时间"""
        self.global_cooldown = duration
    
    def start_casting(self, skill_name: str, cast_duration: float, current_time: float):
        """开始施法"""
        if self.is_casting:
            return False  # 已经在施法状态，不能开始新的施法
        
        self.is_casting = True
        self.casting_skill = skill_name
        self.cast_start_time = current_time
        self.cast_duration = cast_duration
        return True
    
    def finish_casting(self):
        """完成施法"""
        self.is_casting = False
        self.casting_skill = None
        self.cast_start_time = 0.0
        self.cast_duration = 0.0
    
    def is_casting_complete(self, current_time: float) -> bool:
        """检查施法是否完成"""
        if not self.is_casting:
            return False
        return current_time - self.cast_start_time >= self.cast_duration
    
    def can_start_casting(self) -> bool:
        """检查是否可以开始施法"""
        return not self.is_casting and self.global_cooldown <= 0
    
    def enter_combat(self):
        """进入战斗状态"""
        self.in_combat = True
    
    def leave_combat(self):
        """离开战斗状态"""
        self.in_combat = False
    
    def get_effective_attack_power(self) -> float:
        """获取有效攻击强度"""
        base_ap = self.stats.get_effective_stat(StatType.ATTACK_POWER)
        
        # 应用伤害增强类Buff
        damage_buffs = self.buffs.get_buffs_by_type(BuffType.DAMAGE_BOOST)
        multiplier = 1.0
        for buff in damage_buffs:
            multiplier += (buff.value / 100.0) * buff.stack_count
        
        return base_ap * multiplier
    
    def get_crit_chance(self) -> float:
        """获取暴击率"""
        return self.stats.get_effective_stat(StatType.CRIT_CHANCE)
    
    def get_hit_chance(self) -> float:
        """获取物理命中率"""
        return self.stats.get_effective_stat(StatType.HIT_CHANCE)
    
    def get_spell_crit_chance(self) -> float:
        """获取法术暴击率"""
        return self.stats.get_effective_stat(StatType.SPELL_CRIT_CHANCE)
    
    def get_spell_hit_chance(self) -> float:
        """获取法术命中率"""
        return self.stats.get_effective_stat(StatType.SPELL_HIT_CHANCE)
    
    def get_haste_rating(self) -> float:
        """获取普通急速等级"""
        return self.stats.get_effective_stat(StatType.HASTE)
    
    def get_spell_haste_rating(self) -> float:
        """获取法术急速等级"""
        return self.stats.get_effective_stat(StatType.SPELL_HASTE)
    
    def get_effective_stat_value(self, stat_name: str) -> float:
        """根据字符串名称获取属性值"""
        if stat_name == "spell_power":
            return self.stats.get_effective_stat(StatType.SPELL_POWER)
        elif stat_name == "spell_crit":
            return self.stats.get_effective_stat(StatType.SPELL_CRIT_CHANCE)
        elif stat_name == "mana_regen":
            return self.stats.get_effective_stat(StatType.MANA_REGEN)
        elif stat_name == "haste":
            return self.stats.get_effective_stat(StatType.HASTE)
        elif stat_name == "spell_haste":
            return self.stats.get_effective_stat(StatType.SPELL_HASTE)
        else:
            return 0.0
    
    def get_player_summary(self) -> Dict:
        """获取玩家状态摘要"""
        return {
            "基本信息": {
                "姓名": self.name,
                "等级": self.level,
                "生命值": f"{self.health}/{self.max_health}",
                "法力值": f"{self.mana}/{self.max_mana}",
                "怒气": f"{self.rage}/{self.max_rage}",
                "战斗状态": "战斗中" if self.in_combat else "非战斗",
                "公共冷却": f"{self.global_cooldown:.1f}秒",
                "施法状态": f"正在施法 {self.casting_skill}" if self.is_casting else "未施法"
            },
            "属性": self.stats.get_stats_summary(),
            "当前Buff": self.buffs.get_active_buffs_summary()
        }
