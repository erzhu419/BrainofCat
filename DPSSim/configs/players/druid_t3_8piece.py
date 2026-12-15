"""
德鲁伊玩家配置 - T3 8件套装备
"""
def get_player_config():
    """获取德鲁伊玩家配置（T3 8件套）"""
    return {
        "player_type": "druid",
        "name": "T3套装德鲁伊",
        "level": 60,
        "race": "暗夜精灵",
        "stats": {
            "health": 5000,
            "mana": 100000,
            "spell_power": 1030,
            "spell_crit_chance": 25.0,
            "spell_hit_chance": 16.0,
            "spell_haste": 10.0,  # 10%极速
            "intellect": 300,
            "spirit": 200,
            "stamina": 250,
            "agility": 80,
            "strength": 60
        },
        "equipment": [
            "8T3"  # 日月蚀极速+10%，持续8秒
        ],
        "description": "60级平衡德鲁伊，装备8T3套装，获得日月蚀极速效果"
    }
