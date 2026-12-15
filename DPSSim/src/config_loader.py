"""
配置加载器 - 动态加载玩家、策略和天赋配置
"""

import importlib.util
import os
from typing import Dict, Any

class ConfigLoader:
    """配置加载器"""
    
    def __init__(self, config_root: str = "configs"):
        self.config_root = config_root
        
    def load_player_config(self, config_name: str) -> Dict[str, Any]:
        """加载玩家配置"""
        return self._load_config(f"{self.config_root}/players/{config_name}.py", "get_player_config")
    
    def load_strategy_config(self, config_name: str) -> Dict[str, Any]:
        """加载策略配置"""
        return self._load_config(f"{self.config_root}/strategies/{config_name}.py", "get_strategy_config")
    
    def load_talent_config(self, config_name: str) -> Dict[str, Any]:
        """加载天赋配置"""
        return self._load_config(f"{self.config_root}/talents/{config_name}.py", "get_talent_config")
    
    def _load_config(self, file_path: str, function_name: str) -> Dict[str, Any]:
        """通用配置加载方法"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"配置文件不存在: {file_path}")
        
        # 动态加载模块
        spec = importlib.util.spec_from_file_location("config", file_path)
        config_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(config_module)
        
        # 获取配置函数
        if not hasattr(config_module, function_name):
            raise AttributeError(f"配置文件 {file_path} 中缺少函数 {function_name}")
        
        config_function = getattr(config_module, function_name)
        return config_function()
    
    def list_available_configs(self, config_type: str) -> list:
        """列出可用的配置文件"""
        config_dir = f"{self.config_root}/{config_type}"
        if not os.path.exists(config_dir):
            return []
        
        configs = []
        for file in os.listdir(config_dir):
            if file.endswith('.py') and not file.startswith('__'):
                configs.append(file[:-3])  # 去掉.py扩展名
        
        return sorted(configs)
    
    def get_config_info(self, config_type: str, config_name: str) -> Dict[str, Any]:
        """获取配置信息（不完全加载）"""
        try:
            if config_type == "players":
                config = self.load_player_config(config_name)
                return {
                    "name": config.get("name", config_name),
                    "type": config.get("player_type", "unknown"),
                    "level": config.get("level", 0),
                    "description": config.get("description", "")
                }
            elif config_type == "strategies":
                config = self.load_strategy_config(config_name)
                return {
                    "name": config.get("strategy_name", config_name),
                    "type": config.get("strategy_type", "unknown"),
                    "description": config.get("description", "")
                }
            elif config_type == "talents":
                config = self.load_talent_config(config_name)
                return {
                    "name": config.get("spec_name", config_name),
                    "description": config.get("description", ""),
                    "spell_power": config.get("spell_power", 0),
                    "crit_chance": config.get("crit_chance", 0)
                }
        except Exception as e:
            return {"error": str(e)}
        
        return {}
