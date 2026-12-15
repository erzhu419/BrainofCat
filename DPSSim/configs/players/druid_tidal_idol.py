"""
德鲁伊玩家配置 - 潮汐神像效果
潮汐神像效果：星火术施法时间减少0.2秒
"""
def get_player_config():
    """获取德鲁伊玩家配置"""
    return {
        "name": "德鲁伊-潮汐神像",
        "level": 60,
        "class": "druid",
        "spec": "balance",
        "stats": {
            "spell_power": 1030,
            "spell_crit_chance": 25.0,
            "spell_haste": 10.0,
            "spell_hit_chance": 16.0,
            "mana": 100000
        },
        "equipment": [
            "潮汐神像"  # 星火术施法时间减少0.2秒
        ]
    }