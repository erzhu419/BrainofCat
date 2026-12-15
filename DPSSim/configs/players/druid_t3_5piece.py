"""
德鲁伊玩家配置 - 5T3.5套装效果
5T3.5效果：万物平衡天赋加成50%，愤怒术省蓝变75%，星火术减施法时间变0.75秒
"""
def get_player_config():
    """获取德鲁伊玩家配置"""
    return {
        "name": "德鲁伊-5T3.5",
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
            "5T3.5"  # 万物平衡天赋加成50%
        ]
    }
