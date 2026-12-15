#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from run_multiple_tests import run_multiple_tests

def test_equipment_effects():
    """测试装备效果"""
    
    # 测试配置
    test_configs = [
        {
            "name": "基础配置",
            "player_config": "configs/players/druid_player.py",
            "talent_config": "configs/talents/druid_balance_spec.py",
            "strategy_config": "configs/strategies/wow_addon_rotation.py"
        },
        {
            "name": "月亮神像",
            "player_config": "configs/players/druid_moon_idol.py",
            "talent_config": "configs/talents/druid_balance_spec.py",
            "strategy_config": "configs/strategies/wow_addon_rotation.py"
        },
        {
            "name": "潮汐神像",
            "player_config": "configs/players/druid_tidal_idol.py",
            "talent_config": "configs/talents/druid_balance_spec.py",
            "strategy_config": "configs/strategies/wow_addon_rotation.py"
        },
        {
            "name": "4T3套装",
            "player_config": "configs/players/druid_t3_4piece.py",
            "talent_config": "configs/talents/druid_balance_spec.py",
            "strategy_config": "configs/strategies/wow_addon_rotation.py"
        }
    ]
    
    # 运行测试
    results = []
    for config in test_configs:
        print(f"\n{'='*50}")
        print(f"测试: {config['name']}")
        print(f"{'='*50}")
        
        result = run_multiple_tests(
            player_config=config["player_config"],
            talent_config=config["talent_config"],
            strategy_config=config["strategy_config"],
            duration=300,  # 5分钟
            iterations=30
        )
        
        results.append({
            "name": config["name"],
            "result": result
        })
    
    # 输出比较结果
    print(f"\n{'='*60}")
    print("装备效果比较结果")
    print(f"{'='*60}")
    
    base_result = None
    for result in results:
        if result["name"] == "基础配置":
            base_result = result["result"]
            break
    
    if base_result:
        print(f"基础配置 DPS: {base_result['avg_dps']:.1f}")
        print()
        
        for result in results:
            if result["name"] != "基础配置":
                dps_diff = result["result"]["avg_dps"] - base_result["avg_dps"]
                dps_percent = (dps_diff / base_result["avg_dps"]) * 100
                print(f"{result['name']:12} DPS: {result['result']['avg_dps']:6.1f} ({dps_percent:+5.1f}%)")
    
    return results

if __name__ == "__main__":
    test_equipment_effects()
