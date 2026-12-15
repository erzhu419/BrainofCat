from src.utils.logger import safe_print

"""
天赋模板 - 纯数字配置
"""

# 天赋模板 - 使用正确的天赋名称和等级
TALENT_TEMPLATES = {
    "700法伤20%暴击": {
        "创世": 3,           # 满级3级
        "强化愤怒": 5,       # 满级5级  
        "强化星火": 3,       # 满级3级
        "复仇": 5,           # 满级5级
        "月辉": 3,           # 满级3级
        "日月食": 1,         # 满级1级
        "万物平衡": 5,       # 满级5级
        "自然恩典": 1,       # 满级1级
        "强化月火": 2,       # 满级2级
        "月怒": 3,           # 满级3级
        "自然武器": 3,       # 满级3级
        "枭兽形态": 1        # 满级1级
    }
}


def apply_talent_template(template_key: str, player):
    """应用天赋模板"""
    template = TALENT_TEMPLATES.get(template_key)
    if not template:
        return False
    
    # 应用天赋
    if hasattr(player, 'talent_manager') and player.talent_manager:
        for talent_name, rank in template.items():
            success = player.talent_manager.set_talent_rank(talent_name, rank)
            if not success:
                safe_print(f"警告: 天赋 '{talent_name}' 设置失败")
    
    return True
