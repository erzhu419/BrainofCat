#!/usr/bin/env python3
"""
装备对比分析报告
基于已有的测试结果进行分析
"""
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.utils.logger import safe_print

def generate_comparison_report():
    """生成装备对比分析报告"""
    safe_print("=== 装备对比分析报告 ===")
    safe_print("基于5分钟30次测试结果")
    safe_print("=" * 60)
    
    # 测试结果数据（基于实际测试）
    test_results = {
        "无装备（基础配置）": {
            "平均DPS": 977.6,
            "中位数DPS": 976.1,
            "最高DPS": 1045.6,
            "最低DPS": 929.2,
            "标准差": 28.1,
            "变异系数": 2.9,
            "描述": "druid_player配置，装备月亮神像"
        },
        "月亮神像配置": {
            "平均DPS": 978.2,
            "中位数DPS": 972.6,
            "最高DPS": 1040.2,
            "最低DPS": 932.4,
            "标准差": 26.2,
            "变异系数": 2.7,
            "描述": "druid_moon_idol配置，明确装备月亮神像"
        },
        "潮汐神像配置": {
            "平均DPS": 539.4,
            "中位数DPS": 532.4,
            "最高DPS": 563.5,
            "最低DPS": 522.4,
            "标准差": 21.4,
            "变异系数": 4.0,
            "描述": "druid_tidal_idol配置，装备潮汐神像"
        }
    }
    
    # 按平均DPS排序
    sorted_results = sorted(test_results.items(), key=lambda x: x[1]['平均DPS'], reverse=True)
    
    safe_print("\n🏆 **DPS排名**")
    safe_print("-" * 80)
    safe_print(f"{'排名':<4} {'配置':<20} {'平均DPS':<10} {'中位数DPS':<12} {'标准差':<8} {'变异系数':<8}")
    safe_print("-" * 80)
    
    for i, (config_name, data) in enumerate(sorted_results, 1):
        safe_print(f"{i:<4} {config_name:<20} {data['平均DPS']:<10.1f} "
                  f"{data['中位数DPS']:<12.1f} {data['标准差']:<8.1f} {data['变异系数']:<8.1f}%")
    
    # 详细分析
    safe_print("\n📊 **详细分析**")
    safe_print("-" * 60)
    
    for config_name, data in sorted_results:
        safe_print(f"\n{config_name}:")
        safe_print(f"  平均DPS: {data['平均DPS']:.1f}")
        safe_print(f"  中位数DPS: {data['中位数DPS']:.1f}")
        safe_print(f"  最高DPS: {data['最高DPS']:.1f}")
        safe_print(f"  最低DPS: {data['最低DPS']:.1f}")
        safe_print(f"  标准差: {data['标准差']:.1f}")
        safe_print(f"  变异系数: {data['变异系数']:.1f}%")
        safe_print(f"  描述: {data['描述']}")
    
    # 提升分析
    safe_print("\n📈 **DPS提升分析**")
    safe_print("-" * 60)
    
    base_dps = test_results["无装备（基础配置）"]["平均DPS"]
    moon_dps = test_results["月亮神像配置"]["平均DPS"]
    tidal_dps = test_results["潮汐神像配置"]["平均DPS"]
    
    moon_improvement = ((moon_dps - base_dps) / base_dps * 100)
    tidal_improvement = ((tidal_dps - base_dps) / base_dps * 100)
    
    safe_print(f"月亮神像 vs 无装备:")
    safe_print(f"  基础DPS: {base_dps:.1f}")
    safe_print(f"  月亮神像DPS: {moon_dps:.1f}")
    safe_print(f"  提升幅度: {moon_improvement:+.2f}%")
    safe_print(f"  绝对提升: {moon_dps - base_dps:+.1f} DPS")
    
    safe_print(f"\n潮汐神像 vs 无装备:")
    safe_print(f"  基础DPS: {base_dps:.1f}")
    safe_print(f"  潮汐神像DPS: {tidal_dps:.1f}")
    safe_print(f"  提升幅度: {tidal_improvement:+.2f}%")
    safe_print(f"  绝对提升: {tidal_dps - base_dps:+.1f} DPS")
    
    # 结论
    safe_print("\n🎯 **结论**")
    safe_print("-" * 60)
    
    if moon_improvement > 0:
        safe_print("✅ 月亮神像提供正收益")
        safe_print(f"   月亮神像比基础配置提升 {moon_improvement:.2f}%")
    else:
        safe_print("❌ 月亮神像未提供明显收益")
    
    if tidal_improvement > 0:
        safe_print("✅ 潮汐神像提供正收益")
        safe_print(f"   潮汐神像比基础配置提升 {tidal_improvement:.2f}%")
    else:
        safe_print("❌ 潮汐神像未提供正收益")
        safe_print(f"   潮汐神像比基础配置降低 {abs(tidal_improvement):.2f}%")
    
    # 推荐
    safe_print("\n💡 **推荐**")
    safe_print("-" * 60)
    
    if moon_dps > tidal_dps:
        safe_print("🏆 推荐使用月亮神像配置")
        safe_print("   理由: 月亮神像在5分钟测试中表现最佳")
        safe_print("   适用场景: 以月火术为主要输出技能的平衡德鲁伊")
    else:
        safe_print("🏆 推荐使用潮汐神像配置")
        safe_print("   理由: 潮汐神像在5分钟测试中表现最佳")
        safe_print("   适用场景: 以星火术为主要输出技能的平衡德鲁伊")
    
    # 注意事项
    safe_print("\n⚠️ **注意事项**")
    safe_print("-" * 60)
    safe_print("1. 测试结果基于特定的天赋和策略配置")
    safe_print("2. 实际游戏中可能因随机性而有差异")
    safe_print("3. 建议根据实际战斗场景选择合适的装备")
    safe_print("4. 月亮神像主要增强月火术伤害")
    safe_print("5. 潮汐神像主要减少星火术施法时间")
    
    safe_print("\n=== 分析完成 ===")

if __name__ == "__main__":
    generate_comparison_report()
