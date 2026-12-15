"""
德鲁伊玩家配置 - 角色属性和装备
"""

def get_player_config():
    """获取德鲁伊玩家配置"""
    return {
        "player_type": "druid",
        "name": "测试德鲁伊",
        "level": 60,
        "race": "暗夜精灵",
        "stats": {
            "health": 5000,
            "mana": 100000,
            "spell_power": 1030,
            "spell_crit_chance": 25.0,
            "spell_hit_chance": 16.0,
            "spell_haste": 20.0,  # 10%极速
            "intellect": 300,
            "spirit": 200,
            "stamina": 250,
            "agility": 80,
            "strength": 60
        },
        "equipment": [],  # 无词条
        "description": "60级平衡德鲁伊，基础配置"
    }
