"""
德鲁伊玩家配置 - 6T3套装效果
6T3效果：月火术和虫群在产生伤害时有8%的几率使目标受到的自然和奥术伤害增加3%
"""

def get_player_config():
    """获取德鲁伊玩家配置"""
    return {
        "name": "德鲁伊-6T3",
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
            "6T3"  # 月火术/虫群术易伤效果
        ]
    }
