"""
德鲁伊装备配置文件
"""
from src.equipment.druid_equipment import (
    create_moon_idol, create_tidal_idol, create_sapphiron_essence,
    create_elune_scythe, create_t3_4piece_bonus, create_t3_6piece_bonus, create_t3_8piece_bonus,
    DruidEquipmentManager
)

def get_equipment_config():
    """获取德鲁伊装备配置"""
    return {
        "available_idols": {
            "月亮神像": {
                "name": "月亮神像",
                "description": "月火术伤害增加17%（包括dot）",
                "level": 60,
                "effects": ["月火术伤害加成"]
            },
            "潮汐神像": {
                "name": "潮汐神像", 
                "description": "星火术施法时间减少0.2秒",
                "level": 60,
                "effects": ["星火术施法时间减少"]
            }
        },
        "available_trinkets": {
            "萨菲隆精华": {
                "name": "萨菲隆精华",
                "description": "使用后增加130法术强度，持续20秒，冷却120秒",
                "level": 60,
                "effects": ["萨菲隆精华效果"],
                "type": "burst_trinket"
            }
        },
        "available_weapons": {
            "艾露恩之镰": {
                "name": "艾露恩之镰",
                "description": "直接伤害法术有5%几率触发艾露恩的恩赐/赐福效果",
                "level": 60,
                "effects": ["艾露恩之镰特效"],
                "type": "proc_weapon",
                "special_effects": {
                    "trigger_chance": 0.05,
                    "debuff_duration": 10.0,
                    "damage_bonus": 0.08,
                    "infusion_damage": "375-500 + 25%法伤",
                    "infusion_type": "奥术"
                }
            }
        },
        "t3_set_bonuses": {
            "4件套": {
                "description": "月火术持续时间增加3秒，虫群持续时间增加2秒",
                "effects": [
                    {"skill": "月火术", "duration_increase": 3.0},
                    {"skill": "虫群", "duration_increase": 2.0}
                ]
            },
            "6件套": {
                "description": "月火术和虫群在产生伤害时有8%的几率使目标受到的自然和奥术伤害增加3%",
                "effects": [
                    {"trigger_skill": "月火术", "damage_type": "自然", "vulnerability_bonus": 0.03, "trigger_chance": 0.08},
                    {"trigger_skill": "虫群", "damage_type": "奥术", "vulnerability_bonus": 0.03, "trigger_chance": 0.08}
                ]
            },
            "8件套": {
                "description": "进入日月蚀时，极速加10%，持续8秒",
                "effects": [
                    {"trigger": "eclipse_enter", "stat": "spell_haste", "bonus": 0.10, "duration": 8.0}
                ]
            }
        }
    }

def create_equipment_manager():
    """创建装备管理器实例"""
    return DruidEquipmentManager()

def get_equipment_summary():
    """获取装备系统摘要"""
    config = get_equipment_config()
    manager = create_equipment_manager()
    
    return {
        "配置信息": {
            "可用神像": list(config["available_idols"].keys()),
            "可用饰品": list(config["available_trinkets"].keys()),
            "T3套装奖励": list(config["t3_set_bonuses"].keys())
        },
        "装备管理器": {
            "可用装备": list(manager.available_equipment.keys()),
            "套装": list(manager.equipment_sets.keys())
        }
    }
