"""
德鲁伊玩家类
继承基础玩家类，添加德鲁伊特有的机制
"""
from typing import Dict
from src.player.player import Player, ResourceType
from src.talents.druid_talents import DruidTalentManager
from src.player.player_stats import StatType
from src.utils.logger import safe_print
from src.equipment.druid_equipment import DruidEquipmentManager

class DruidPlayer(Player):
    """德鲁伊玩家类"""
    
    # 所有词条定义
    _all_bonuses = {
        # 神像词条
        "月亮神像": [
            {"type": "damage_multiplier", "skill": "月火术", "value": 1.17, "source": "月亮神像"}
        ],
        "潮汐神像": [
            {"type": "cast_time_reduction", "skill": "星火术", "value": 0.2, "source": "潮汐神像"}
        ],
        # 饰品词条
        "萨菲隆精华": [
            {"type": "active_trinket", "name": "萨菲隆精华", "spell_power_bonus": 130, "duration": 20.0, "cooldown": 120.0, "source": "萨菲隆精华"}
        ],
        "短暂能量护符": [
            {"type": "active_trinket", "name": "短暂能量护符", "spell_power_bonus": 175, "duration": 15.0, "cooldown": 120.0, "source": "短暂能量护符"}
        ],
        # T3套装词条
        "4T3": [
            {"type": "duration_increase", "skill": "月火术", "value": 3.0, "source": "4T3套装"},
            {"type": "duration_increase", "skill": "虫群术", "value": 2.0, "source": "4T3套装"}
        ],
        "6T3": [
            {"type": "balance_debuff", "trigger_skill": "月火术", "bonus": 0.03, "chance": 0.08, "source": "6T3套装"},
            {"type": "balance_debuff", "trigger_skill": "虫群术", "bonus": 0.03, "chance": 0.08, "source": "6T3套装"}
        ],
        "8T3": [
            {"type": "eclipse_haste", "bonus": 0.10, "duration": 8.0, "source": "8T3套装"}
        ],
        "5T3.5": [
            {"type": "balance_talent_enhancement", "mana_reduction": 0.75, "cast_time_reduction": 0.75, "source": "5T3.5套装"}
        ]
    }
    
    def __init__(self, config: dict):
        super().__init__(config)
        
        # 设置职业类型
        self.class_type = "druid"
        
        # 德鲁伊特有属性
        self.form = "人形态"  # 当前形态
        self.available_forms = ["人形态", "月枭形态", "熊形态", "猎豹形态", "海豹形态"]
        
        # 初始化德鲁伊天赋管理器
        self.talent_manager = DruidTalentManager()
        
        # 初始化装备管理器
        self.equipment_manager = DruidEquipmentManager()
        
        # 设置德鲁伊基础属性
        self._setup_druid_stats()
        
        # 存储装备配置
        self.equipment_config = config.get("equipment", [])
        
        # 初始化词条列表
        self.bonuses = []
        
        # 应用装备配置
        if self.equipment_config:
            self._apply_equipment_config(self.equipment_config)
    
    def _setup_druid_stats(self):
        """设置德鲁伊的基础属性"""
        # 德鲁伊基础属性（60级）- 只在没有配置时设置默认值
        if self.stats.base_stats.strength == 0:
            self.set_base_attributes(
                strength=81,      # 力量
                agility=65,       # 敏捷  
                stamina=106,      # 耐力
                intellect=115,    # 智力
                spirit=126        # 精神
            )
        
        # 德鲁伊特有的初始属性 - 只在没有配置时设置默认值
        if self.stats.combat_stats.spell_crit_chance == 0:
            self.stats.combat_stats.spell_crit_chance = 3.2  # 基础法术暴击率（智力提供）
        
        # 总是设置法力回复（这个通常不在配置中）
        self.stats.mana_regen = 15.0         # 基础法力回复
        
    def get_spell_crit_chance(self) -> float:
        """获取法术暴击率（包含天赋和形态加成）"""
        base_crit = super().get_spell_crit_chance()
        
        # 天赋加成
        if self.talent_manager:
            # 枭兽形态天赋提供法术暴击加成
            spell_crit_bonus = self.talent_manager.get_spell_crit_bonus()
            base_crit += spell_crit_bonus
        
        # 形态加成已经包含在天赋中了（枭兽形态天赋包含+3%法术暴击）
            
        return base_crit
    
    def get_effective_stat_value(self, stat_name: str) -> float:
        """获取有效属性值（包含德鲁伊特有的加成）"""
        base_value = super().get_effective_stat_value(stat_name)
        
        # 德鲁伊的法术强度没有来自天赋的直接加成
        # 自然武器天赋只影响物理攻击，不影响法术伤害
        
        return base_value
    
    def transform_to_form(self, form_name: str) -> bool:
        """变身到指定形态"""
        if form_name not in self.available_forms:
            return False
        
        # 检查是否学会了这个形态
        if form_name == "月枭形态":
            if not self._has_moonkin_form():
                return False
        
        old_form = self.form
        self.form = form_name
        
        # 应用形态效果
        self._apply_form_effects(old_form, form_name)
        
        safe_print(f"🔄 {self.name} 从{old_form}变身为{form_name}")
        return True
    
    def _has_moonkin_form(self) -> bool:
        """检查是否学会了月枭形态"""
        if not self.talent_manager:
            return False
        
        moonkin_talent = self.talent_manager.get_talent("枭兽形态")
        return moonkin_talent and moonkin_talent.current_rank > 0
    
    def _apply_form_effects(self, old_form: str, new_form: str):
        """应用形态转换效果"""
        # 移除旧形态效果
        if old_form == "月枭形态":
            self._remove_moonkin_effects()
        
        # 应用新形态效果
        if new_form == "月枭形态":
            self._apply_moonkin_effects()
    
    def _apply_moonkin_effects(self):
        """应用月枭形态效果"""
        # 月枭形态效果：
        # 1. 装甲贡献增加360%
        # 2. 平衡法术法力消耗减少20%
        # 3. 队友法术暴击+3%
        # 实际效果需要在技能使用时计算
        pass
    
    def _remove_moonkin_effects(self):
        """移除月枭形态效果"""
        pass
    
    def regenerate_resources(self, delta_time: float):
        """德鲁伊特有的资源回复"""
        # 调用基础回复
        super().regenerate_resources(delta_time)
        
        # 德鲁伊特有的回复机制
        if self.talent_manager:
            # 月光天赋影响法力回复
            moonglow = self.talent_manager.get_talent("月光")
            if moonglow and moonglow.current_rank > 0:
                # 月光天赋可能影响法力回复效率
                pass
    
    def _apply_equipment_config(self, equipment_config):
        """应用装备配置"""
        # 初始化词条列表
        self.bonuses = []
        
        # 处理装备列表
        equipment_list = []
        if isinstance(equipment_config, list):
            equipment_list = equipment_config
        elif isinstance(equipment_config, dict) and "equipment" in equipment_config:
            equipment_list = equipment_config["equipment"]
        
        # 使用装备管理器装备物品
        for equipment_name in equipment_list:
            result = self.equipment_manager.equip_item(equipment_name, self)
            if "error" in result:
                safe_print(f"⚠️ 装备失败: {equipment_name} - {result['error']}")
            else:
                safe_print(f"✅ 装备成功: {equipment_name}")
        
        # 同时应用旧的词条系统（向后兼容）
        if isinstance(equipment_config, list):
            # 新格式：直接是词条列表
            self._apply_bonuses({"equipment": equipment_config})
        elif isinstance(equipment_config, dict):
            # 旧格式：字典格式
            self._apply_bonuses(equipment_config)
    
    def _apply_bonuses(self, equipment_config: dict):
        """应用所有词条"""
        # 处理装备列表
        if "equipment" in equipment_config:
            for equipment_name in equipment_config["equipment"]:
                if equipment_name in self._all_bonuses:
                    for bonus in self._all_bonuses[equipment_name]:
                        self._apply_single_bonus(bonus)
                else:
                    safe_print(f"⚠️ 未找到装备配置: {equipment_name}")
            return
        
        # 处理旧格式的装备配置
        for bonus_name, bonus_list in self._all_bonuses.items():
            if bonus_name in equipment_config.get("equipment", []):
                for bonus in bonus_list:
                    self._apply_single_bonus(bonus)
    
    def _apply_single_bonus(self, bonus: dict):
        """应用单个词条"""
        self.bonuses.append(bonus)
        
        if bonus["type"] == "damage_multiplier":
            safe_print(f"✅ 激活词条: {bonus['skill']}伤害+{(bonus['value']-1)*100:.0f}% ({bonus['source']})")
        elif bonus["type"] == "cast_time_reduction":
            safe_print(f"✅ 激活词条: {bonus['skill']}施法时间-{bonus['value']*100:.0f}% ({bonus['source']})")
        elif bonus["type"] == "duration_increase":
            safe_print(f"✅ 激活词条: {bonus['skill']}持续时间+{bonus['value']:.0f}秒 ({bonus['source']})")
        elif bonus["type"] == "balance_debuff":
            safe_print(f"✅ 激活词条: {bonus['trigger_skill']}触发万物平衡+{bonus['bonus']*100:.0f}% ({bonus['source']})")
        elif bonus["type"] == "eclipse_haste":
            safe_print(f"✅ 激活词条: 日月蚀极速+{bonus['bonus']*100:.0f}%, 持续{bonus['duration']}秒 ({bonus['source']})")
        elif bonus["type"] == "active_trinket":
            safe_print(f"✅ 激活词条: {bonus['name']} (法术强度+{bonus['spell_power_bonus']}, 持续{bonus['duration']}秒, 冷却{bonus['cooldown']}秒) ({bonus['source']})")
            # 直接使用装备名称装备萨菲隆精华
            equip_result = self.equipment_manager.equip_item(bonus['name'], self)
            if "error" in equip_result:
                safe_print(f"⚠️ 装备失败: {equip_result['error']}")
            else:
                safe_print(f"✅ 装备成功: {bonus['name']}")
    
    def _print_bonus_activation(self, bonus: dict):
        """打印词条激活信息"""
        if bonus["type"] == "damage_multiplier":
            safe_print(f"✅ 激活词条: {bonus['skill']}伤害+{(bonus['value']-1)*100:.0f}% ({bonus['source']})")
        elif bonus["type"] == "cast_time_reduction":
            safe_print(f"✅ 激活词条: {bonus['skill']}施法时间-{bonus['value']}秒 ({bonus['source']})")
        elif bonus["type"] == "duration_increase":
            safe_print(f"✅ 激活词条: {bonus['skill']}持续时间增加{bonus['value']}秒 ({bonus['source']})")
        elif bonus["type"] == "balance_debuff":
            safe_print(f"✅ 激活词条: {bonus['trigger_skill']}平衡debuff(自然/奥术伤害+{bonus['bonus']*100:.0f}%, {bonus['chance']*100:.0f}%触发) ({bonus['source']})")
        elif bonus["type"] == "eclipse_haste":
            safe_print(f"✅ 激活词条: 日月蚀极速+{bonus['bonus']*100:.0f}%, 持续{bonus['duration']}秒 ({bonus['source']})")
        elif bonus["type"] == "active_trinket":
            safe_print(f"✅ 激活词条: {bonus['name']} (法术强度+{bonus['spell_power_bonus']}, 持续{bonus['duration']}秒, 冷却{bonus['cooldown']}秒) ({bonus['source']})")
            # 直接使用装备名称装备萨菲隆精华
            equip_result = self.equipment_manager.equip_item(bonus['name'], self)
            if "error" in equip_result:
                safe_print(f"⚠️ 装备失败: {equip_result['error']}")
            else:
                safe_print(f"✅ 装备成功: {bonus['name']}")
    
    
    def get_mana_cost_multiplier(self) -> float:
        """获取法力消耗倍数（考虑天赋和形态）"""
        multiplier = 1.0
        
        # 天赋影响
        if self.talent_manager:
            # 月光天赋：减少法力消耗
            moonglow = self.talent_manager.get_talent("月光")
            if moonglow and moonglow.current_rank > 0:
                # 每级减少3%法力消耗，满级5级=15%
                mana_reduction = moonglow.current_rank * 0.03
                multiplier *= (1.0 - mana_reduction)
        
        # 形态影响
        if self.form == "月枭形态":
            # 月枭形态：平衡法术法力消耗减少20%
            multiplier *= 0.8
        
        return multiplier
    
    def equip_item(self, item_name: str) -> dict:
        """装备物品"""
        return self.equipment_manager.equip_item(item_name, self)
    
    def unequip_item(self, slot_name: str) -> dict:
        """卸下物品"""
        from src.equipment.equipment_base import EquipmentSlot
        try:
            slot = EquipmentSlot(slot_name)
            return self.equipment_manager.unequip_item(slot, self)
        except ValueError:
            return {"error": f"无效的装备槽位: {slot_name}"}
    
    def get_equipment_effects(self) -> dict:
        """获取装备效果"""
        return self.equipment_manager.get_active_effects()
    
    def get_skill_damage_modifier(self, skill_name: str) -> float:
        """获取技能伤害修正（包含词条效果）"""
        base_modifier = 1.0
        
        # 检查所有词条中的伤害加成
        for bonus in self.bonuses:
            if bonus["type"] == "damage_multiplier" and bonus["skill"] == skill_name:
                base_modifier *= bonus["value"]
        
        return base_modifier
    
    def get_skill_cast_time_modifier(self, skill_name: str) -> float:
        """获取技能施法时间修正（包含词条效果）"""
        base_modifier = 0.0
        
        # 检查所有词条中的施法时间减少
        for bonus in self.bonuses:
            if bonus["type"] == "cast_time_reduction" and bonus["skill"] == skill_name:
                base_modifier += bonus["value"]
        
        return base_modifier
    
    def get_skill_duration_modifier(self, skill_name: str) -> float:
        """获取技能持续时间修正（包含词条效果）"""
        base_modifier = 0.0
        
        # 检查所有词条中的持续时间增加
        for bonus in self.bonuses:
            if bonus["type"] == "duration_increase" and bonus["skill"] == skill_name:
                base_modifier += bonus["value"]
        
        return base_modifier
    
    def get_all_bonuses(self) -> list:
        """获取所有词条列表"""
        return self.bonuses
    
    def get_bonuses_by_type(self, bonus_type: str) -> list:
        """根据类型获取词条列表"""
        return [bonus for bonus in self.bonuses if bonus["type"] == bonus_type]

    def get_druid_summary(self) -> dict:
        """获取德鲁伊特有的状态摘要"""
        base_summary = self.get_player_summary()
        
        # 添加德鲁伊特有信息
        base_summary["德鲁伊信息"] = {
            "当前形态": self.form,
            "可用形态": self.available_forms,
            "月枭形态可用": self._has_moonkin_form(),
            "法力消耗倍数": f"{self.get_mana_cost_multiplier():.2f}",
            "有效法术强度": self.get_effective_stat_value("spell_power")
        }
        
        # 添加装备信息
        base_summary["装备信息"] = self.equipment_manager.get_equipment_summary()
        
        return base_summary
    
    def get_buff_uptime_stats(self, simulation_end_time: float = None) -> Dict[str, Dict]:
        """获取buff存在时间统计"""
        return self.buffs.get_buff_uptime_stats(simulation_end_time)
    
    def __str__(self):
        return f"{self.name} (60级德鲁伊, {self.form})"
