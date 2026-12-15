"""
德鲁伊玩家配置 - 艾露恩之镰测试
测试艾露恩之镰的特效：5%触发几率，艾露恩的恩赐/赐福debuff，艾露恩的灌注伤害
"""

def get_player_config():
    """获取艾露恩之镰测试德鲁伊配置"""
    return {
        "name": "艾露恩之镰测试德鲁伊",
        "level": 60,
        "class": "druid",
        "spec": "balance",
        "stats": {
            "spell_power": 1030,
            "spell_crit_chance": 25.0,
            "spell_hit_chance": 16.0,
            "spell_haste": 10.0,
            "mana": 100000,
            "intellect": 300,
            "spirit": 200,
            "stamina": 250,
            "agility": 80,
            "strength": 60
        },
        "equipment": [
            "艾露恩之镰",  # 直接伤害法术5%几率触发艾露恩的恩赐/赐福
        ],
        "description": "测试艾露恩之镰特效的德鲁伊配置"
    }
