"""
德鲁伊玩家配置 - 4T3套装效果
4T3效果：月火术持续时间增加3秒，虫群持续时间增加2秒
"""

def get_player_config():
    """获取德鲁伊玩家配置"""
    return {
        "name": "德鲁伊-4T3",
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
            "4T3"  # 月火术+3秒，虫群术+2秒
        ]
    }
