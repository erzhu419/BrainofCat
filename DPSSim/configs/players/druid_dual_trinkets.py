def get_player_config():
    """获取德鲁伊玩家配置（双饰品）"""
    return {
        "player_type": "druid",
        "name": "双饰品德鲁伊",
        "level": 60,
        "race": "暗夜精灵",
        "stats": {
            "health": 5000,
            "mana": 100000,
            "spell_power": 1030,  # 基础法术强度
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
            "短暂能量护符"     # 175法伤，15秒，2分钟CD
        ],
        "description": "60级平衡德鲁伊，装备萨菲隆精华和短暂能量护符，提供双重爆发能力"
    }
