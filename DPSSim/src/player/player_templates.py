"""
人物模板 - 纯数字配置
"""

# 人物属性模板
PLAYER_TEMPLATES = {
    "700法伤20%暴击": {
        "stats": {
            "spell_power": 700,
            "spell_crit_chance": 20.0,
            "spell_hit_chance": 16.0,
            "mana_regen": 50.0
        },
        "resources": {
            "max_mana": 10000,
            "mana": 10000,
            "max_health": 5000,
            "health": 5000
        }
    },
    
    "无限法力": {
        "stats": {
            "spell_power": 700,
            "spell_crit_chance": 20.0,
            "spell_hit_chance": 16.0,
            "mana_regen": 100.0
        },
        "resources": {
            "max_mana": 50000,
            "mana": 50000,
            "max_health": 5000,
            "health": 5000
        }
    }
}


def apply_player_template(template_key: str, player):
    """应用人物模板"""
    template = PLAYER_TEMPLATES.get(template_key)
    if not template:
        return False
    
    # 应用属性 - 使用Player类的stats_config方式
    stats_config = template["stats"]
    player._apply_config_stats(stats_config)
    
    # 应用资源
    for resource_name, value in template["resources"].items():
        if hasattr(player, resource_name):
            setattr(player, resource_name, value)
    
    return True