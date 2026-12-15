#!/usr/bin/env python3
"""
多次测试DPS统计工具
运行多次模拟并统计DPS数据，提供平均值、标准差、最大最小值等统计信息
"""

import sys
import os
import argparse
import time
import statistics
from typing import List, Dict, Any
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime

# 添加src目录到Python路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.main import DPSSimulator
from src.utils.logger import set_global_quiet_mode


def run_single_test_job(job_args: Dict[str, Any]) -> Dict[str, Any]:
    """子进程/并发执行的单次测试函数（可被pickle）。"""
    duration = job_args['duration']
    player_config = job_args['player_config']
    strategy_config = job_args['strategy_config']
    talent_config = job_args['talent_config']
    test_id = job_args['test_id']
    quiet = job_args.get('quiet', False)

    # 在子进程中设置静默模式
    if quiet:
        set_global_quiet_mode(True)

    try:
        simulator = DPSSimulator(test_id=test_id)
        simulator.setup_from_configs(
            player_config=player_config,
            talent_config=talent_config,
            strategy_config=strategy_config,
            quiet=quiet
        )

        player_stats = {
            'spell_power': simulator.player.get_effective_stat_value("spell_power"),
            'spell_crit': simulator.player.get_spell_crit_chance(),
            'spell_haste': simulator.player.get_spell_haste_rating() if hasattr(simulator.player, 'get_spell_haste_rating') else 0.0,
            'spell_hit': simulator.player.get_spell_hit_chance(),
            'mana': simulator.player.mana,
            'max_mana': simulator.player.max_mana
        }

        start_time = time.time()
        simulator.run_simulation(duration, quiet=quiet)
        end_time = time.time()

        total_damage = simulator.target.damage_taken_total
        dps = total_damage / duration
        execution_time = end_time - start_time

        # 技能统计（优先目标系统）
        skill_stats: Dict[str, Any] = {}
        if hasattr(simulator, 'target') and hasattr(simulator.target, 'get_damage_breakdown'):
            target_damage_breakdown = simulator.target.get_damage_breakdown()
            for skill_name, stats in target_damage_breakdown.items():
                resist_count = 0
                resist_rate = 0.0
                if skill_name == "艾露恩的灌注":
                    # 特殊处理艾露恩的灌注的抵抗统计
                    if hasattr(simulator, 'player') and hasattr(simulator.player, 'equipment_manager'):
                        # 从已装备物品中查找艾露恩之镰
                        for slot, item in simulator.player.equipment_manager.equipped_items.items():
                            if item.name == "艾露恩之镰" and hasattr(item, 'get_infusion_resist_stats'):
                                resist_stats = item.get_infusion_resist_stats()
                                resist_count = resist_stats['被抵抗次数']
                                resist_rate = float(resist_stats['抵抗率'].replace('%', ''))
                                break
                elif hasattr(simulator, 'skill_manager') and simulator.skill_manager:
                    skill = simulator.skill_manager.get_skill(skill_name)
                    if skill and hasattr(skill, 'get_resist_stats'):
                        resist_stats = skill.get_resist_stats()
                        resist_count = resist_stats['被抵抗次数']
                        resist_rate = float(resist_stats['抵抗率'].replace('%', ''))

                skill_stats[skill_name] = {
                    'total_damage': stats['总伤害'],
                    'cast_count': stats['次数'],
                    'crit_count': stats['暴击次数'],
                    'resist_count': resist_count,
                    'resist_rate': resist_rate,
                    'average_damage': stats['平均伤害'],
                    'crit_rate': stats['暴击率'],
                    'min_damage': 0,
                    'max_damage': 0,
                    'min_crit_damage': 0,
                    'max_crit_damage': 0,
                    'avg_crit_damage': 0,
                    'avg_normal_damage': 0,
                    'damage_type': stats['伤害类型']
                }

        if not skill_stats and hasattr(simulator, 'strategy_manager') and hasattr(simulator.strategy_manager, 'skill_statistics'):
            for skill_name, stats in simulator.strategy_manager.skill_statistics.items():
                crit_rate = (stats['crit_count'] / max(1, stats['cast_count'])) * 100
                skill_stats[skill_name] = {
                    'total_damage': stats['total_damage'],
                    'cast_count': stats['cast_count'],
                    'crit_count': stats['crit_count'],
                    'resist_count': stats.get('resist_count', 0),
                    'resist_rate': stats.get('resist_rate', 0.0),
                    'average_damage': stats['total_damage'] / max(1, stats['cast_count']),
                    'crit_rate': crit_rate,
                    'min_damage': stats.get('min_damage', 0),
                    'max_damage': stats.get('max_damage', 0),
                    'min_crit_damage': stats.get('min_crit_damage', 0),
                    'max_crit_damage': stats.get('max_crit_damage', 0),
                    'avg_crit_damage': stats.get('avg_crit_damage', 0),
                    'avg_normal_damage': stats.get('avg_normal_damage', 0)
                }

        buff_stats = {}
        debuff_stats = {}
        try:
            if hasattr(simulator.player, 'get_buff_uptime_stats'):
                buff_stats = simulator.player.get_buff_uptime_stats(duration)
            if hasattr(simulator.target, 'get_debuff_uptime_stats'):
                debuff_stats = simulator.target.get_debuff_uptime_stats(duration)
        except Exception:
            buff_stats = {}
            debuff_stats = {}

        return {
            'test_id': test_id + 1,
            'duration': duration,
            'total_damage': total_damage,
            'dps': dps,
            'execution_time': execution_time,
            'skill_stats': skill_stats,
            'buff_stats': buff_stats,
            'debuff_stats': debuff_stats,
            'player_stats': player_stats,
            'success': True
        }
    except Exception as e:
        return {
            'test_id': test_id + 1,
            'duration': duration,
            'total_damage': 0,
            'dps': 0,
            'execution_time': 0,
            'skill_stats': {},
            'buff_stats': {},
            'debuff_stats': {},
            'success': False,
            'error': str(e)
        }

class MultiTestRunner:
    """多次测试运行器"""
    
    def __init__(self, quiet: bool = False):
        self.results: List[Dict[str, Any]] = []
        self.quiet = quiet
        
    def run_single_test(self, duration: float, player_config: str, 
                       strategy_config: str, talent_config: str, 
                       test_id: int) -> Dict[str, Any]:
        """运行单次测试"""
        if not self.quiet:
            print(f"🔄 运行第 {test_id + 1} 次测试...")
        
        try:
            # 创建模拟器实例
            simulator = DPSSimulator(test_id=test_id)
            
            # 从配置文件加载
            simulator.setup_from_configs(
                player_config=player_config,
                talent_config=talent_config,
                strategy_config=strategy_config,
                quiet=self.quiet
            )
            
            # 使用用户指定的策略（已在setup_from_configs中设置）
            
            # 获取玩家属性
            player_stats = {
                'spell_power': simulator.player.get_effective_stat_value("spell_power"),
                'spell_crit': simulator.player.get_spell_crit_chance(),
                'spell_haste': simulator.player.get_spell_haste_rating() if hasattr(simulator.player, 'get_spell_haste_rating') else 0.0,
                'spell_hit': simulator.player.get_spell_hit_chance(),
                'mana': simulator.player.mana,
                'max_mana': simulator.player.max_mana
            }
            
            # 运行模拟
            start_time = time.time()
            simulator.run_simulation(duration, quiet=self.quiet)
            end_time = time.time()
            
            # 获取结果
            total_damage = simulator.target.damage_taken_total
            dps = total_damage / duration
            execution_time = end_time - start_time
            
            # 获取技能统计 - 优先使用目标系统的伤害统计
            skill_stats = {}
            
            # 首先从目标系统获取伤害统计（包含装备伤害）
            if hasattr(simulator, 'target') and hasattr(simulator.target, 'get_damage_breakdown'):
                target_damage_breakdown = simulator.target.get_damage_breakdown()
                for skill_name, stats in target_damage_breakdown.items():
                    # 获取抵抗统计
                    resist_count = 0
                    resist_rate = 0.0
                    if skill_name == "艾露恩的灌注":
                        # 特殊处理艾露恩的灌注的抵抗统计
                        if hasattr(simulator, 'player') and hasattr(simulator.player, 'equipment_manager'):
                            # 从已装备物品中查找艾露恩之镰
                            for slot, item in simulator.player.equipment_manager.equipped_items.items():
                                if item.name == "艾露恩之镰" and hasattr(item, 'get_infusion_resist_stats'):
                                    resist_stats = item.get_infusion_resist_stats()
                                    resist_count = resist_stats['被抵抗次数']
                                    resist_rate = float(resist_stats['抵抗率'].replace('%', ''))
                                    break
                    elif hasattr(simulator, 'skill_manager') and simulator.skill_manager:
                        skill = simulator.skill_manager.get_skill(skill_name)
                        if skill and hasattr(skill, 'get_resist_stats'):
                            resist_stats = skill.get_resist_stats()
                            resist_count = resist_stats['被抵抗次数']
                            resist_rate = float(resist_stats['抵抗率'].replace('%', ''))
                    
                    skill_stats[skill_name] = {
                        'total_damage': stats['总伤害'],
                        'cast_count': stats['次数'],
                        'crit_count': stats['暴击次数'],
                        'resist_count': resist_count,
                        'resist_rate': resist_rate,
                        'average_damage': stats['平均伤害'],
                        'crit_rate': stats['暴击率'],
                        'min_damage': 0,  # 目标系统不记录最小/最大伤害
                        'max_damage': 0,
                        'min_crit_damage': 0,
                        'max_crit_damage': 0,
                        'avg_crit_damage': 0,
                        'avg_normal_damage': 0,
                        'damage_type': stats['伤害类型']
                    }
            
            # 如果目标系统没有数据，回退到策略管理器统计
            if not skill_stats and hasattr(simulator, 'strategy_manager') and hasattr(simulator.strategy_manager, 'skill_statistics'):
                for skill_name, stats in simulator.strategy_manager.skill_statistics.items():
                    # 计算暴击率
                    crit_rate = (stats['crit_count'] / max(1, stats['cast_count'])) * 100
                    
                    skill_stats[skill_name] = {
                        'total_damage': stats['total_damage'],
                        'cast_count': stats['cast_count'],
                        'crit_count': stats['crit_count'],
                        'resist_count': stats.get('resist_count', 0),
                        'resist_rate': stats.get('resist_rate', 0.0),
                        'average_damage': stats['total_damage'] / max(1, stats['cast_count']),
                        'crit_rate': crit_rate,
                        'min_damage': stats.get('min_damage', 0),
                        'max_damage': stats.get('max_damage', 0),
                        'min_crit_damage': stats.get('min_crit_damage', 0),
                        'max_crit_damage': stats.get('max_crit_damage', 0),
                        'avg_crit_damage': stats.get('avg_crit_damage', 0),
                        'avg_normal_damage': stats.get('avg_normal_damage', 0)
                    }
            
            # 获取buff和debuff统计
            buff_stats = {}
            debuff_stats = {}
            
            try:
                # 获取玩家buff统计
                if hasattr(simulator.player, 'get_buff_uptime_stats'):
                    buff_stats = simulator.player.get_buff_uptime_stats(duration)
                
                # 获取目标debuff统计
                if hasattr(simulator.target, 'get_debuff_uptime_stats'):
                    debuff_stats = simulator.target.get_debuff_uptime_stats(duration)
            except Exception as e:
                if not self.quiet:
                    print(f"⚠️  获取buff/debuff统计时出错: {str(e)}")
                buff_stats = {}
                debuff_stats = {}
            
            return {
                'test_id': test_id + 1,
                'duration': duration,
                'total_damage': total_damage,
                'dps': dps,
                'execution_time': execution_time,
                'skill_stats': skill_stats,
                'buff_stats': buff_stats,
                'debuff_stats': debuff_stats,
                'player_stats': player_stats,
                'success': True
            }
            
        except Exception as e:
            print(f"❌ 第 {test_id + 1} 次测试失败: {str(e)}")
            return {
                'test_id': test_id + 1,
                'duration': duration,
                'total_damage': 0,
                'dps': 0,
                'execution_time': 0,
                'skill_stats': {},
                'buff_stats': {},
                'debuff_stats': {},
                'success': False,
                'error': str(e)
            }
    
    def run_multiple_tests(self, num_tests: int, duration: float, 
                          player_config: str, strategy_config: str, 
                          talent_config: str, workers: int = 1) -> Dict[str, Any]:
        """运行多次测试"""
        if not self.quiet:
            print(f"🎯 开始运行 {num_tests} 次测试，每次 {duration} 秒")
            if workers and workers > 1:
                print(f"🧵 并发工作进程: {workers}")
            print("=" * 60)
        
        self.results = []
        successful_tests = []
        
        if workers and workers > 1:
            jobs = [
                {
                    'duration': duration,
                    'player_config': player_config,
                    'strategy_config': strategy_config,
                    'talent_config': talent_config,
                    'test_id': i,
                    'quiet': True  # 子进程强制静默，主进程汇总打印
                }
                for i in range(num_tests)
            ]

            with ProcessPoolExecutor(max_workers=workers) as executor:
                future_to_id = {executor.submit(run_single_test_job, job): job['test_id'] for job in jobs}
                for future in as_completed(future_to_id):
                    result = future.result()
                    self.results.append(result)
                    if result['success']:
                        successful_tests.append(result)
                        if not self.quiet:
                            print(f"✅ 第 {result['test_id']} 次: DPS = {result['dps']:.1f}, 总伤害 = {result['total_damage']:.0f}")
                    else:
                        if not self.quiet:
                            print(f"❌ 第 {result.get('test_id', '?')} 次: 测试失败")
        else:
            for i in range(num_tests):
                result = self.run_single_test(duration, player_config, strategy_config, talent_config, i)
                self.results.append(result)
                if result['success']:
                    successful_tests.append(result)
                    if not self.quiet:
                        print(f"✅ 第 {i + 1} 次: DPS = {result['dps']:.1f}, 总伤害 = {result['total_damage']:.0f}")
                else:
                    if not self.quiet:
                        print(f"❌ 第 {i + 1} 次: 测试失败")
        
        # 计算统计数据
        if successful_tests:
            return self._calculate_statistics(successful_tests, num_tests)
        else:
            return {
                'total_tests': num_tests,
                'successful_tests': 0,
                'failed_tests': num_tests,
                'statistics': {}
            }
    
    def _calculate_statistics(self, successful_tests: List[Dict], total_tests: int) -> Dict[str, Any]:
        """计算统计数据"""
        dps_values = [test['dps'] for test in successful_tests]
        damage_values = [test['total_damage'] for test in successful_tests]
        execution_times = [test['execution_time'] for test in successful_tests]
        
        # 基础统计
        stats = {
            'total_tests': total_tests,
            'successful_tests': len(successful_tests),
            'failed_tests': total_tests - len(successful_tests),
            'dps_statistics': {
                'mean': statistics.mean(dps_values),
                'median': statistics.median(dps_values),
                'min': min(dps_values),
                'max': max(dps_values),
                'std_dev': statistics.stdev(dps_values) if len(dps_values) > 1 else 0,
                'variance': statistics.variance(dps_values) if len(dps_values) > 1 else 0
            },
            'damage_statistics': {
                'mean': statistics.mean(damage_values),
                'median': statistics.median(damage_values),
                'min': min(damage_values),
                'max': max(damage_values),
                'std_dev': statistics.stdev(damage_values) if len(damage_values) > 1 else 0
            },
            'performance': {
                'avg_execution_time': statistics.mean(execution_times),
                'total_execution_time': sum(execution_times)
            }
        }
        
        # 技能统计汇总
        skill_aggregated = {}
        for test in successful_tests:
            for skill_name, skill_data in test['skill_stats'].items():
                if skill_name not in skill_aggregated:
                    skill_aggregated[skill_name] = {
                        'total_damage_list': [],
                        'cast_count_list': [],
                        'crit_count_list': [],
                        'resist_count_list': [],
                        'resist_rate_list': [],
                        'average_damage_list': [],
                        'crit_rate_list': [],
                        'min_damage_list': [],
                        'max_damage_list': [],
                        'min_crit_damage_list': [],
                        'max_crit_damage_list': [],
                        'avg_crit_damage_list': [],
                        'avg_normal_damage_list': []
                    }
                
                skill_aggregated[skill_name]['total_damage_list'].append(skill_data['total_damage'])
                skill_aggregated[skill_name]['cast_count_list'].append(skill_data['cast_count'])
                skill_aggregated[skill_name]['crit_count_list'].append(skill_data['crit_count'])
                skill_aggregated[skill_name]['resist_count_list'].append(skill_data.get('resist_count', 0))
                skill_aggregated[skill_name]['resist_rate_list'].append(skill_data.get('resist_rate', 0.0))
                skill_aggregated[skill_name]['average_damage_list'].append(skill_data['average_damage'])
                skill_aggregated[skill_name]['crit_rate_list'].append(skill_data.get('crit_rate', 0))
                skill_aggregated[skill_name]['min_damage_list'].append(skill_data.get('min_damage', 0))
                skill_aggregated[skill_name]['max_damage_list'].append(skill_data.get('max_damage', 0))
                skill_aggregated[skill_name]['min_crit_damage_list'].append(skill_data.get('min_crit_damage', 0))
                skill_aggregated[skill_name]['max_crit_damage_list'].append(skill_data.get('max_crit_damage', 0))
                skill_aggregated[skill_name]['avg_crit_damage_list'].append(skill_data.get('avg_crit_damage', 0))
                skill_aggregated[skill_name]['avg_normal_damage_list'].append(skill_data.get('avg_normal_damage', 0))
        
        # Buff统计汇总
        buff_aggregated = {}
        for test in successful_tests:
            for buff_name, buff_data in test.get('buff_stats', {}).items():
                if buff_name not in buff_aggregated:
                    buff_aggregated[buff_name] = {
                        'uptime_list': [],
                        'coverage_list': []
                    }
                
                buff_aggregated[buff_name]['uptime_list'].append(buff_data.get('总存在时间', 0))
                buff_aggregated[buff_name]['coverage_list'].append(buff_data.get('覆盖率', 0))
        
        # Debuff统计汇总
        debuff_aggregated = {}
        for test in successful_tests:
            for debuff_name, debuff_data in test.get('debuff_stats', {}).items():
                if debuff_name not in debuff_aggregated:
                    debuff_aggregated[debuff_name] = {
                        'uptime_list': [],
                        'coverage_list': []
                    }
                
                debuff_aggregated[debuff_name]['uptime_list'].append(debuff_data.get('总存在时间', 0))
                debuff_aggregated[debuff_name]['coverage_list'].append(debuff_data.get('覆盖率', 0))
        
        # 计算技能平均统计
        stats['skill_statistics'] = {}
        for skill_name, data in skill_aggregated.items():
            stats['skill_statistics'][skill_name] = {
                'avg_total_damage': statistics.mean(data['total_damage_list']),
                'avg_cast_count': statistics.mean(data['cast_count_list']),
                'avg_crit_count': statistics.mean(data['crit_count_list']),
                'avg_resist_count': statistics.mean(data['resist_count_list']),
                'avg_resist_rate': statistics.mean(data['resist_rate_list']),
                'avg_damage_per_cast': statistics.mean(data['average_damage_list']),
                'avg_crit_rate': statistics.mean(data['crit_rate_list']),
                'avg_min_damage': statistics.mean([x for x in data['min_damage_list'] if x > 0]) if any(x > 0 for x in data['min_damage_list']) else 0,
                'avg_max_damage': statistics.mean([x for x in data['max_damage_list'] if x > 0]) if any(x > 0 for x in data['max_damage_list']) else 0,
                'avg_min_crit_damage': statistics.mean([x for x in data['min_crit_damage_list'] if x > 0]) if any(x > 0 for x in data['min_crit_damage_list']) else 0,
                'avg_max_crit_damage': statistics.mean([x for x in data['max_crit_damage_list'] if x > 0]) if any(x > 0 for x in data['max_crit_damage_list']) else 0,
                'avg_avg_crit_damage': statistics.mean([x for x in data['avg_crit_damage_list'] if x > 0]) if any(x > 0 for x in data['avg_crit_damage_list']) else 0,
                'avg_avg_normal_damage': statistics.mean([x for x in data['avg_normal_damage_list'] if x > 0]) if any(x > 0 for x in data['avg_normal_damage_list']) else 0,
                'damage_std_dev': statistics.stdev(data['total_damage_list']) if len(data['total_damage_list']) > 1 else 0,
                'resist_rate_std_dev': statistics.stdev(data['resist_rate_list']) if len(data['resist_rate_list']) > 1 else 0
            }
        
        # 计算buff平均统计
        stats['buff_statistics'] = {}
        for buff_name, data in buff_aggregated.items():
            if data['uptime_list']:  # 只统计实际出现的buff
                stats['buff_statistics'][buff_name] = {
                    'avg_uptime': statistics.mean(data['uptime_list']),
                    'avg_coverage': statistics.mean(data['coverage_list']),
                    'min_coverage': min(data['coverage_list']),
                    'max_coverage': max(data['coverage_list']),
                    'coverage_std_dev': statistics.stdev(data['coverage_list']) if len(data['coverage_list']) > 1 else 0
                }
        
        # 计算debuff平均统计
        stats['debuff_statistics'] = {}
        for debuff_name, data in debuff_aggregated.items():
            if data['uptime_list']:  # 只统计实际出现的debuff
                stats['debuff_statistics'][debuff_name] = {
                    'avg_uptime': statistics.mean(data['uptime_list']),
                    'avg_coverage': statistics.mean(data['coverage_list']),
                    'min_coverage': min(data['coverage_list']),
                    'max_coverage': max(data['coverage_list']),
                    'coverage_std_dev': statistics.stdev(data['coverage_list']) if len(data['coverage_list']) > 1 else 0
                }
        
        # 获取玩家属性（从第一个成功的测试中获取）
        if successful_tests and 'player_stats' in successful_tests[0]:
            stats['player_stats'] = successful_tests[0]['player_stats']
        
        return stats
    
    def print_results(self, stats: Dict[str, Any]):
        """打印统计结果"""
        print("\n" + "=" * 60)
        print("📊 **多次测试统计结果**")
        print("=" * 60)
        
        # 基础信息
        print(f"🔢 总测试次数: {stats['total_tests']}")
        print(f"✅ 成功测试: {stats['successful_tests']}")
        print(f"❌ 失败测试: {stats['failed_tests']}")
        
        if stats['successful_tests'] == 0:
            print("❌ 没有成功的测试，无法生成统计数据")
            return
        
        print(f"📈 成功率: {stats['successful_tests']/stats['total_tests']*100:.1f}%")
        
        # DPS统计
        dps_stats = stats['dps_statistics']
        print(f"\n🎯 **DPS统计**")
        print(f"   平均DPS: {dps_stats['mean']:.1f}")
        print(f"   中位数DPS: {dps_stats['median']:.1f}")
        print(f"   最高DPS: {dps_stats['max']:.1f}")
        print(f"   最低DPS: {dps_stats['min']:.1f}")
        print(f"   标准差: {dps_stats['std_dev']:.1f}")
        print(f"   变异系数: {dps_stats['std_dev']/dps_stats['mean']*100:.1f}%")
        
        # 伤害统计
        damage_stats = stats['damage_statistics']
        print(f"\n💥 **伤害统计**")
        print(f"   平均总伤害: {damage_stats['mean']:.0f}")
        print(f"   中位数总伤害: {damage_stats['median']:.0f}")
        print(f"   最高总伤害: {damage_stats['max']:.0f}")
        print(f"   最低总伤害: {damage_stats['min']:.0f}")
        print(f"   标准差: {damage_stats['std_dev']:.0f}")
        
        # 性能统计
        perf_stats = stats['performance']
        print(f"\n⚡ **性能统计**")
        print(f"   平均执行时间: {perf_stats['avg_execution_time']:.3f}秒")
        print(f"   总执行时间: {perf_stats['total_execution_time']:.3f}秒")
        
        # 技能统计
        if 'skill_statistics' in stats and stats['skill_statistics']:
            print(f"\n⚔️  **技能平均统计**")
            print("-" * 80)
            print(f"{'技能名称':<12} {'平均伤害':<10} {'平均次数':<8} {'暴击率':<8} {'抵抗率':<8} {'单次伤害':<10} {'伤害占比':<8}")
            print("-" * 80)
            
            # 计算总平均伤害用于计算占比
            total_avg_damage = sum(skill_stats['avg_total_damage'] for skill_stats in stats['skill_statistics'].values())
            
            for skill_name, skill_stats in stats['skill_statistics'].items():
                damage_ratio = (skill_stats['avg_total_damage'] / total_avg_damage * 100) if total_avg_damage > 0 else 0
                print(f"{skill_name:<12} {skill_stats['avg_total_damage']:<10.0f} "
                      f"{skill_stats['avg_cast_count']:<8.1f} {skill_stats['avg_crit_rate']:<8.1f}% "
                      f"{skill_stats['avg_resist_rate']:<8.1f}% {skill_stats['avg_damage_per_cast']:<10.0f} "
                      f"{damage_ratio:<8.1f}%")
        
        # Buff统计
        if 'buff_statistics' in stats and stats['buff_statistics']:
            print(f"\n🌟 **玩家Buff统计**")
            print("-" * 60)
            print(f"{'Buff名称':<15} {'平均覆盖率':<10} {'最小覆盖率':<10} {'最大覆盖率':<10} {'标准差':<8}")
            print("-" * 60)
            
            for buff_name, buff_stats in stats['buff_statistics'].items():
                print(f"{buff_name:<15} {buff_stats['avg_coverage']:<10.1f}% "
                      f"{buff_stats['min_coverage']:<10.1f}% {buff_stats['max_coverage']:<10.1f}% "
                      f"{buff_stats['coverage_std_dev']:<8.1f}")
        
        # Debuff统计
        if 'debuff_statistics' in stats and stats['debuff_statistics']:
            print(f"\n🎯 **目标Debuff统计**")
            print("-" * 60)
            print(f"{'Debuff名称':<15} {'平均覆盖率':<10} {'最小覆盖率':<10} {'最大覆盖率':<10} {'标准差':<8}")
            print("-" * 60)
            
            for debuff_name, debuff_stats in stats['debuff_statistics'].items():
                print(f"{debuff_name:<15} {debuff_stats['avg_coverage']:<10.1f}% "
                      f"{debuff_stats['min_coverage']:<10.1f}% {debuff_stats['max_coverage']:<10.1f}% "
                      f"{debuff_stats['coverage_std_dev']:<8.1f}")
    
    def save_results(self, stats: Dict[str, Any], filename: str = None, config_info: Dict[str, str] = None):
        """保存中文格式的测试报告"""
        if filename is None:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"test_results/test_report_{timestamp}.md"
        
        # 确保test_results目录存在
        os.makedirs("test_results", exist_ok=True)
        
        # 生成中文测试报告
        report = self._generate_chinese_report(stats, config_info)
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(report)
        
        print(f"\n💾 测试报告已保存到: {filename}")
    
    def _generate_chinese_report(self, stats: Dict[str, Any], config_info: Dict[str, str] = None) -> str:
        """生成中文格式的测试报告"""
        timestamp = datetime.now().strftime("%Y 年 %m 月 %d 日 %H:%M:%S")
        
        report = f"""# DPS 模拟测试报告

## 测试基本信息

- **测试时间**: {timestamp}
- **测试次数**: {stats['total_tests']} 次
- **成功测试**: {stats['successful_tests']} 次
- **失败测试**: {stats['failed_tests']} 次
- **成功率**: {stats['successful_tests']/stats['total_tests']*100:.1f}%
- **单次测试时长**: {config_info.get('duration', '未知')} 秒
- **总测试时长**: {float(config_info.get('duration', 0)) * stats['total_tests']:.1f} 秒
"""
        
        # 添加配置信息
        if config_info:
            report += f"""
## 测试配置

- **玩家配置**: {config_info.get('player_config', '未知')}
- **策略配置**: {config_info.get('strategy_config', '未知')}
- **天赋配置**: {config_info.get('talent_config', '未知')}
"""
        
        # 添加玩家属性信息
        if 'player_stats' in stats:
            player_stats = stats['player_stats']
            report += f"""
## 玩家属性

- **法术强度**: {player_stats.get('spell_power', 0):.0f}
- **法术暴击**: {player_stats.get('spell_crit', 0):.1f}%
- **法术极速**: {player_stats.get('spell_haste', 0):.1f}%
- **法术命中率**: {player_stats.get('spell_hit', 0):.1f}%
- **法力值**: {player_stats.get('mana', 0):.0f} / {player_stats.get('max_mana', 0):.0f}
"""
        
        if stats['successful_tests'] == 0:
            report += "\n## 测试结果\n\n❌ 所有测试均失败，无法生成统计数据。\n"
            return report
        
        # DPS 统计
        dps_stats = stats['dps_statistics']
        report += f"""
## DPS 统计结果

- **平均 DPS**: {dps_stats['mean']:.1f}
- **中位数 DPS**: {dps_stats['median']:.1f}
- **最高 DPS**: {dps_stats['max']:.1f}
- **最低 DPS**: {dps_stats['min']:.1f}
- **标准差**: {dps_stats['std_dev']:.1f}
- **变异系数**: {dps_stats['std_dev']/dps_stats['mean']*100:.1f}%
"""
        
        # 伤害统计
        damage_stats = stats['damage_statistics']
        report += f"""
## 伤害统计结果

- **平均总伤害**: {damage_stats['mean']:.0f} 点
- **中位数总伤害**: {damage_stats['median']:.0f} 点
- **最高总伤害**: {damage_stats['max']:.0f} 点
- **最低总伤害**: {damage_stats['min']:.0f} 点
- **标准差**: {damage_stats['std_dev']:.0f} 点
"""
        
        # 技能统计
        if 'skill_statistics' in stats and stats['skill_statistics']:
            report += "\n## 技能使用统计\n\n| 技能名称 | 平均伤害 | 使用次数 | 暴击率 | 抵抗率 | 单次平均 | 最小伤害 | 最大伤害 | 最小暴击 | 最大暴击 | 平均暴击 | 平均普通 | 伤害占比 |\n"
            report += "|----------|----------|----------|--------|--------|----------|----------|----------|----------|----------|----------|----------|----------|\n"
            
            total_avg_damage = sum(skill_data['avg_total_damage'] for skill_data in stats['skill_statistics'].values())
            
            for skill_name, skill_stats in stats['skill_statistics'].items():
                damage_ratio = (skill_stats['avg_total_damage'] / total_avg_damage * 100) if total_avg_damage > 0 else 0
                min_dmg = skill_stats['avg_min_damage']
                max_dmg = skill_stats['avg_max_damage']
                min_crit = skill_stats['avg_min_crit_damage']
                max_crit = skill_stats['avg_max_crit_damage']
                
                min_dmg_str = f"{min_dmg:.0f}" if min_dmg > 0 else "-"
                max_dmg_str = f"{max_dmg:.0f}" if max_dmg > 0 else "-"
                min_crit_str = f"{min_crit:.0f}" if min_crit > 0 else "-"
                max_crit_str = f"{max_crit:.0f}" if max_crit > 0 else "-"
                
                # 添加平均暴击伤害和平均普通伤害
                avg_crit_str = f"{skill_stats.get('avg_avg_crit_damage', 0):.0f}" if skill_stats.get('avg_avg_crit_damage', 0) > 0 else "-"
                avg_normal_str = f"{skill_stats.get('avg_avg_normal_damage', 0):.0f}" if skill_stats.get('avg_avg_normal_damage', 0) > 0 else "-"
                
                # 只有直接伤害法术（星火、月火、愤怒）才显示暴击/普通伤害数据
                if skill_name in ['星火术', '月火术', '愤怒术']:
                    report += f"| {skill_name} | {skill_stats['avg_total_damage']:.0f} | {skill_stats['avg_cast_count']:.1f} | {skill_stats['avg_crit_rate']:.1f}% | {skill_stats['avg_resist_rate']:.1f}% | {skill_stats['avg_damage_per_cast']:.0f} | {min_dmg_str} | {max_dmg_str} | {min_crit_str} | {max_crit_str} | {avg_crit_str} | {avg_normal_str} | {damage_ratio:.1f}% |\n"
                else:
                    # DOT技能或其他技能不显示暴击/普通伤害平均值
                    report += f"| {skill_name} | {skill_stats['avg_total_damage']:.0f} | {skill_stats['avg_cast_count']:.1f} | {skill_stats['avg_crit_rate']:.1f}% | {skill_stats['avg_resist_rate']:.1f}% | {skill_stats['avg_damage_per_cast']:.0f} | {min_dmg_str} | {max_dmg_str} | {min_crit_str} | {max_crit_str} | - | - | {damage_ratio:.1f}% |\n"
        
        # 性能统计
        perf_stats = stats['performance']
        report += f"""
## 性能统计

- **平均执行时间**: {perf_stats['avg_execution_time']:.3f} 秒
- **总执行时间**: {perf_stats['total_execution_time']:.3f} 秒
- **测试效率**: {perf_stats['total_execution_time']/stats['total_tests']:.3f} 秒/次
"""
        
        # Buff统计
        if 'buff_statistics' in stats and stats['buff_statistics']:
            report += "\n## 玩家Buff统计\n\n| Buff名称 | 平均覆盖率 | 最小覆盖率 | 最大覆盖率 | 标准差 |\n"
            report += "|----------|------------|------------|------------|--------|\n"
            
            for buff_name, buff_stats in stats['buff_statistics'].items():
                report += f"| {buff_name} | {buff_stats['avg_coverage']:.1f}% | {buff_stats['min_coverage']:.1f}% | {buff_stats['max_coverage']:.1f}% | {buff_stats['coverage_std_dev']:.1f} |\n"
        
        # Debuff统计
        if 'debuff_statistics' in stats and stats['debuff_statistics']:
            report += "\n## 目标Debuff统计\n\n| Debuff名称 | 平均覆盖率 | 最小覆盖率 | 最大覆盖率 | 标准差 |\n"
            report += "|------------|------------|------------|------------|--------|\n"
            
            for debuff_name, debuff_stats in stats['debuff_statistics'].items():
                report += f"| {debuff_name} | {debuff_stats['avg_coverage']:.1f}% | {debuff_stats['min_coverage']:.1f}% | {debuff_stats['max_coverage']:.1f}% | {debuff_stats['coverage_std_dev']:.1f} |\n"
        
        # 移除了各次测试详细结果部分
        
        report += f"\n---\n\n*报告生成时间: {timestamp}*\n*DPSSim 版本: 1.0*\n"
        
        return report


def main():
    parser = argparse.ArgumentParser(description='多次DPS测试统计工具')
    parser.add_argument('duration', type=float, help='每次测试的持续时间（秒）')
    parser.add_argument('-n', '--num-tests', type=int, default=10, help='测试次数（默认10次）')
    parser.add_argument('-p', '--player-config', type=str, default='druid_player', help='玩家配置文件名')
    parser.add_argument('-s', '--strategy-config', type=str, default='eclipse_optimization_rotation', help='策略配置文件名')
    parser.add_argument('-t', '--talent-config', type=str, default='druid_balance_spec', help='天赋配置文件名')
    parser.add_argument('-o', '--save', type=str, help='保存结果到指定文件')
    parser.add_argument('-q', '--quiet', action='store_true', help='静默模式，隐藏测试过程信息')
    parser.add_argument('-j', '--workers', type=int, default=1, help='并发工作进程数（默认1）')
    
    args = parser.parse_args()
    
    if not args.quiet:
        print("🔥 DPS多次测试统计工具")
        print(f"📋 配置: 玩家={args.player_config}, 策略={args.strategy_config}, 天赋={args.talent_config}")
        print(f"⏱️  每次测试: {args.duration}秒, 总测试次数: {args.num_tests}")
    
    # 设置全局静默模式
    set_global_quiet_mode(args.quiet)
    
    # 运行多次测试
    runner = MultiTestRunner(quiet=args.quiet)
    stats = runner.run_multiple_tests(
        num_tests=args.num_tests,
        duration=args.duration,
        player_config=args.player_config,
        strategy_config=args.strategy_config,
        talent_config=args.talent_config,
        workers=args.workers
    )
    
    # 显示结果
    runner.print_results(stats)
    
    # 保存结果
    config_info = {
        'player_config': args.player_config,
        'strategy_config': args.strategy_config,
        'talent_config': args.talent_config,
        'duration': args.duration
    }
    
    if args.save:
        runner.save_results(stats, args.save, config_info)
    else:
        runner.save_results(stats, config_info=config_info)


if __name__ == "__main__":
    main()
