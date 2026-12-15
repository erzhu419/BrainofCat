"""
WoW 1.12 DPS模拟器主程序
整合所有模块并提供用户界面
"""
import sys
import time
from typing import Dict, Any

# 导入各个模块
from src.player.player import Player
from src.player.buff_system import CommonBuffs
from src.skills.druid_skills import DruidSkillManager
from src.target.target import TrainingDummy
from src.strategy.druid_strategies import DruidStrategyManager
from src.talents.druid_talents import DruidTalentManager
from src.time_system.simulation_engine import SimulationEngine, SimulationConfig
from src.config_loader import ConfigLoader
from src.utils.logger import safe_print, set_global_quiet_mode


class DPSSimulator:
    """DPS模拟器主类"""
    
    def __init__(self, player_config: str = None, strategy_config: str = None, talent_config: str = None, test_id: int = None):
        self.config_loader = ConfigLoader()
        self.player = None
        self.target = None
        self.skill_manager = None
        self.strategy_manager = None
        self.simulation_engine = None
        self._quiet_mode = False
        self.test_id = test_id  # 保存测试ID
        
        # 如果提供了配置文件，使用配置文件初始化
        if player_config or strategy_config or talent_config:
            self.setup_from_configs(player_config, strategy_config, talent_config)
        else:
            # 否则使用默认场景
            self.setup_default_scenario()
    
    def setup_default_scenario(self):
        """设置默认场景"""
        # 默认为德鲁伊
        self._setup_druid()
        
        # 创建目标（63级训练木桩）
        self.target = TrainingDummy(63)
        self.player.current_target = self.target
        
        # 创建模拟引擎
        config = SimulationConfig(
            tick_rate=0.01,         # 0.01秒tick (更精确)
            max_duration=300.0,     # 5分钟模拟
            real_time=False         # 非实时模拟
        )
        self.simulation_engine = SimulationEngine(config)
        self.simulation_engine.register_modules(
            self.player, self.target, self.skill_manager, self.strategy_manager
        )
        
        # 设置玩家对策略管理器的引用，用于技能完成回调
        self.player.strategy_manager = self.strategy_manager
        
        # 设置目标的日志回调，用于DOT伤害记录
        self.target.log_callback = self.strategy_manager._write_log
        
        # 添加事件回调
        self._setup_event_callbacks()
    
    def setup_from_configs(self, player_config: str = None, strategy_config: str = None, talent_config: str = None, quiet: bool = False):
        """从配置文件设置模拟场景"""
        self._quiet_mode = quiet
        if not quiet:
            safe_print(f"🔧 使用配置文件初始化模拟器...")
        
        # 加载配置
        player_cfg = self.config_loader.load_player_config(player_config) if player_config else None
        strategy_cfg = self.config_loader.load_strategy_config(strategy_config) if strategy_config else None
        talent_cfg = self.config_loader.load_talent_config(talent_config) if talent_config else None
        
        # 创建玩家
        if player_cfg:
            self._setup_player_from_config(player_cfg)
            if not quiet:
                safe_print(f"✅ 加载玩家配置: {player_cfg['name']}")
        else:
            # 使用默认德鲁伊配置
            self._setup_default_druid_player()
            safe_print(f"✅ 使用默认德鲁伊玩家配置")
        
        # 设置天赋
        if talent_cfg:
            self._setup_talents_from_config(talent_cfg)
            if not quiet:
                safe_print(f"✅ 加载天赋配置: {talent_cfg['spec_name']}")
        else:
            # 使用默认天赋
            self._setup_default_druid_talents()
            safe_print(f"✅ 使用默认德鲁伊天赋配置")
        
        # 设置策略
        if strategy_cfg:
            self._setup_strategy_from_config(strategy_cfg)
            if not quiet:
                safe_print(f"✅ 加载策略配置: {strategy_cfg['strategy_name']}")
        else:
            # 使用默认策略
            self._setup_default_druid_strategy()
            safe_print(f"✅ 使用默认德鲁伊策略配置")
        
        # 创建目标
        self.target = TrainingDummy(63)
        self.player.current_target = self.target
        
        # 设置模拟引擎
        config = SimulationConfig(
            tick_rate=0.01,
            max_duration=300.0,
            real_time=False
        )
        self.simulation_engine = SimulationEngine(config)
        self.simulation_engine.register_modules(
            self.player, self.target, self.skill_manager, self.strategy_manager
        )
        
        # 设置引用和回调
        self.player.strategy_manager = self.strategy_manager
        self.target.log_callback = self.strategy_manager._write_log
        self._setup_event_callbacks()
        
        # 应用默认buff（重要！）
        self.apply_buffs()
        
        if not quiet:
            safe_print(f"🎯 配置加载完成！")
    
    def _setup_druid(self):
        """设置德鲁伊职业"""
        # 使用德鲁伊玩家类
        from src.player.druid import DruidPlayer
        
        # 创建德鲁伊玩家（60级）
        self.player = DruidPlayer({"name": "测试德鲁伊", "level": 60, "equipment": []})
        
        # 天赋管理器已在DruidPlayer中自动初始化
        # 设置平衡德鲁伊天赋构建
        if hasattr(self.player.talent_manager, 'setup_balance_build'):
            self.player.talent_manager.setup_balance_build()
        
        # 创建技能管理器
        self.skill_manager = DruidSkillManager()
        
        # 创建策略管理器并设置默认策略
        self.strategy_manager = DruidStrategyManager(test_id=self.test_id)
        self.strategy_manager.set_strategy("月火愤怒循环", 0.0)
    
    def _setup_event_callbacks(self):
        """设置事件回调"""
        def on_simulation_start(sim_time):
            if not getattr(self, '_quiet_mode', False):
                safe_print(f"模拟开始 - 时间: {sim_time:.1f}秒")
            if not getattr(self, '_quiet_mode', False):
                safe_print(f"玩家: {self.player.name} (等级 {self.player.level})")
                safe_print(f"目标: {self.target.name} (等级 {self.target.level})")
                safe_print(f"策略: {self.strategy_manager.current_strategy.name}")
                safe_print("-" * 50)
        
        def on_simulation_stop(sim_time):
            if not getattr(self, '_quiet_mode', False):
                safe_print(f"\n模拟结束 - 总时间: {sim_time:.1f}秒")
                self._print_final_results()
        
        # 使用状态变量来避免重复输出
        self._last_status_output_time = -1
        
        def on_tick_end(sim_time):
            # 每30秒输出一次状态，使用状态变量避免重复
            current_interval = int(sim_time // 30) * 30
            if current_interval > 0 and current_interval != self._last_status_output_time and sim_time >= current_interval:
                self._last_status_output_time = current_interval
                dps = self.target.get_dps()
                safe_print(f"[{sim_time:7.2f}s] DPS: {dps:8.1f} | "
                      f"总伤害: {self.target.damage_taken_total:12,.0f} | "
                      f"怒气: {self.player.rage:3.0f}")
        
        self.simulation_engine.add_event_callback("simulation_start", on_simulation_start)
        self.simulation_engine.add_event_callback("simulation_stop", on_simulation_stop)
        self.simulation_engine.add_event_callback("tick_end", on_tick_end)
    
    def apply_buffs(self, buff_list: list = None, current_time: float = 0.0):
        """应用Buff"""
        if buff_list is None:
            # 检查玩家类型
            from src.player.druid import DruidPlayer
            if isinstance(self.player, DruidPlayer):
                
                # 如果有枭兽形态天赋，自动变身枭兽形态
                if hasattr(self.player, 'talent_manager') and self.player.talent_manager:
                    moonkin_talent = self.player.talent_manager.get_talent("枭兽形态")
                    if moonkin_talent and moonkin_talent.current_rank > 0:
                        # 创建枭兽形态技能并激活
                        moonkin_skill = self.skill_manager.get_skill("月枭形态")
                        if moonkin_skill:
                            if not getattr(self, '_quiet_mode', False):
                                safe_print("🌙 激活枭兽形态 - 法力消耗减少20%，法术暴击+3%")
                            # 手动应用枭兽形态效果而不是真正施法
                            moonkin_skill._apply_moonkin_effects(self.player)
        else:
            for buff in buff_list:
                self.player.apply_buff(buff, current_time)
    
    def change_strategy(self, strategy_name: str):
        """更改策略"""
        available_strategies = self.strategy_manager.get_available_strategies()
        if strategy_name in available_strategies:
            self.strategy_manager.set_strategy(strategy_name, self.simulation_engine.simulation_time)
            safe_print(f"策略已更改为: {strategy_name}")
        else:
            safe_print(f"策略 '{strategy_name}' 不存在")
            safe_print(f"可用策略: {', '.join(available_strategies)}")
    
    def change_target(self, target_type: str, level: int = 63):
        """更改目标"""
        if target_type.lower() == "dummy":
            self.target = TrainingDummy(level)
        else:
            safe_print(f"未知目标类型: {target_type}")
            return
        
        self.player.current_target = self.target
        self.simulation_engine.target = self.target
        safe_print(f"目标已更改为: {self.target.name} (等级 {level})")
    
    def run_simulation(self, duration: float = 300.0, quiet: bool = False):
        """运行指定时长的模拟"""
        if not quiet:
            safe_print("=" * 60)
            safe_print(f"🔥 开始 {duration} 秒的DPS模拟")
            safe_print("=" * 60)
        
        # 应用默认Buff
        self.apply_buffs()
        
        # 输出初始状态
        if not quiet:
            safe_print(f"玩家: {self.player.name} (等级 {self.player.level})")
            safe_print(f"目标: {self.target.name} (等级 {self.target.level})")
            safe_print(f"策略: {self.strategy_manager.current_strategy.name}")
            safe_print()
        
        # 设置自动停止条件
        self.simulation_engine.config.auto_stop_conditions = {
            "stop_on_target_death": False,  # 不因目标死亡停止
            "stop_on_player_death": True    # 玩家死亡时停止
        }
        
        # 更新配置
        self.simulation_engine.config.max_duration = duration
        self.simulation_engine.config.real_time = False  # 非实时模拟
        
        # 设置静默模式
        if hasattr(self.strategy_manager, 'set_quiet_mode'):
            self.strategy_manager.set_quiet_mode(quiet)
        if hasattr(self.target, 'set_quiet_mode'):
            self.target.set_quiet_mode(quiet)
        
        # 开始模拟
        if not quiet:
            safe_print("⏱️  模拟进行中...")
        import time
        start_time = time.time()
        self.simulation_engine.start_simulation(threaded=False)
        end_time = time.time()
        
        # 输出结果
        if not quiet:
            self._print_simulation_results(duration, end_time - start_time)
        
        # 关闭log文件
        if hasattr(self.strategy_manager, 'close_log'):
            self.strategy_manager.close_log()
    
    def setup_700sp_infinite_wrath(self):
        """设置700法伤20%暴击无限愤怒配置"""
        if not self.player:
            return
        
        from src.player.player_templates import apply_player_template
        from src.talents.talent_templates import apply_talent_template
        
        safe_print("⚡ 应用700法伤无限愤怒配置...")
        
        # 应用模板
        apply_player_template("700法伤20%暴击", self.player)
        apply_talent_template("700法伤20%暴击", self.player)
        # 设置无限愤怒策略
        self.strategy_manager.set_strategy("无限愤怒")
        
        safe_print("✅ 700法伤20%暴击无限愤怒配置完成！")
    
    def setup_700sp_moonfire_wrath(self):
        """设置700法伤20%暴击月火愤怒循环配置"""
        if not self.player:
            return
        
        from src.player.player_templates import apply_player_template
        from src.talents.talent_templates import apply_talent_template
        
        safe_print("🌙 应用700法伤月火愤怒循环配置...")
        
        # 应用模板
        apply_player_template("700法伤20%暴击", self.player)
        apply_talent_template("700法伤20%暴击", self.player)
        
        # 设置月火愤怒循环策略
        self.strategy_manager.set_strategy("月火愤怒循环")
        
        safe_print("✅ 700法伤20%暴击月火愤怒循环配置完成！")
    
    def _print_simulation_results(self, expected_duration: float, real_time: float):
        """输出模拟结果统计"""
        safe_print("\n" + "=" * 60)
        safe_print("📊 **模拟结果统计**")
        safe_print("=" * 60)
        
        # 基本信息
        actual_duration = self.simulation_engine.simulation_time
        safe_print(f"🕐 战斗时长: {actual_duration:.1f}秒 (预期: {expected_duration:.1f}秒)")
        safe_print(f"⚡ 计算用时: {real_time:.3f}秒")
        safe_print(f"🔄 模拟Tick数: {self.simulation_engine.stats.total_ticks}")
        safe_print()
        
        # 伤害统计 - 优先使用策略管理器统计
        target_damage_stats = self.target.get_damage_breakdown() if self.target else {}
        target_total_damage = target_damage_stats.get("总伤害", 0)
        
        # 从策略管理器获取伤害统计
        strategy_total_damage = 0
        if hasattr(self.strategy_manager, 'total_damage'):
            strategy_total_damage = self.strategy_manager.total_damage
        
        # 使用策略管理器的统计（更准确）
        total_damage = strategy_total_damage if strategy_total_damage > 0 else target_total_damage
        dps = total_damage / actual_duration if actual_duration > 0 else 0
        
        safe_print(f"🎯 **目标状态**")
        if self.target:
            safe_print(f"   血量: {self.target.health:,}/{self.target.max_health:,} ({self.target.get_health_percentage():.1f}%)")
        safe_print(f"   总伤害: {total_damage:,}")
        safe_print(f"   DPS: {dps:.1f}")
        safe_print()
            
        # 技能伤害占比 - 使用策略管理器统计
        safe_print(f"⚔️  **技能伤害统计**")
        
        # 优先使用策略管理器的技能统计
        if hasattr(self.strategy_manager, 'skill_damage') and self.strategy_manager.skill_damage:
            for skill_name, skill_damage in self.strategy_manager.skill_damage.items():
                skill_casts = self.strategy_manager.skill_casts.get(skill_name, 0)
                avg_damage = skill_damage / skill_casts if skill_casts > 0 else 0
                damage_percent = (skill_damage / total_damage * 100) if total_damage > 0 else 0
                
                # 获取抵抗统计
                resist_info = ""
                if hasattr(self.skill_manager, 'get_skill'):
                    skill = self.skill_manager.get_skill(skill_name)
                    if skill and hasattr(skill, 'get_resist_stats'):
                        resist_stats = skill.get_resist_stats()
                        if resist_stats['总释放次数'] > 0:
                            resist_info = f", 抵抗{resist_stats['被抵抗次数']}次({resist_stats['抵抗率']})"
                
                safe_print(f"   {skill_name}: {skill_damage:,.0f} ({damage_percent:.1f}%) - {skill_casts}次, 平均{avg_damage:.0f}{resist_info}")
        else:
            # 回退到目标统计
            skill_damages = target_damage_stats.get("技能伤害", {})
            if skill_damages:
                for skill_name, skill_data in skill_damages.items():
                    skill_total = skill_data.get("总伤害", 0)
                    hit_count = skill_data.get("命中次数", 0)
                    crit_count = skill_data.get("暴击次数", 0)
                    total_count = hit_count + crit_count
                    
                    if total_count > 0:
                        percentage = (skill_total / total_damage * 100) if total_damage > 0 else 0
                        crit_rate = (crit_count / total_count * 100) if total_count > 0 else 0
                        avg_damage = skill_total / total_count if total_count > 0 else 0
                        
                        safe_print(f"   {skill_name}:")
                        safe_print(f"     伤害: {skill_total:,} ({percentage:.1f}%)")
                        safe_print(f"     次数: {total_count} (命中{hit_count}, 暴击{crit_count})")
                        safe_print(f"     暴击率: {crit_rate:.1f}%")
                        safe_print(f"     平均伤害: {avg_damage:.1f}")
        
        # 玩家状态统计
        if self.player:
            safe_print(f"\n🧙 **玩家状态**")
            safe_print(f"   血量: {self.player.health}/{self.player.max_health}")
            safe_print(f"   法力: {self.player.mana}/{self.player.max_mana}")
            if hasattr(self.player, 'buffs'):
                active_buffs = len(self.player.buffs.active_buffs)
                safe_print(f"   活跃Buff: {active_buffs}")
        
        # 玩家Buff统计
        if self.player and hasattr(self.player, 'get_buff_uptime_stats'):
            buff_stats = self.player.get_buff_uptime_stats(actual_duration)
            if buff_stats:
                safe_print(f"\n🌟 **玩家Buff统计**")
                for buff_name, stats in buff_stats.items():
                    # 只显示实际存在过的buff（总存在时间大于0）
                    if stats['总存在时间'] > 0:
                        safe_print(f"   {buff_name}:")
                        safe_print(f"     总存在时间: {stats['总存在时间']}秒")
                        safe_print(f"     覆盖率: {stats['覆盖率']}%")
        
        # 目标Debuff统计
        if self.target and hasattr(self.target, 'get_debuff_uptime_stats'):
            debuff_stats = self.target.get_debuff_uptime_stats(self.simulation_engine.simulation_time)
            if debuff_stats:
                safe_print(f"\n🎯 **目标Debuff统计**")
                for debuff_name, stats in debuff_stats.items():
                    # 只显示实际存在过的debuff（总存在时间大于0）
                    if stats['总存在时间'] > 0:
                        safe_print(f"   {debuff_name}:")
                        safe_print(f"     总存在时间: {stats['总存在时间']}秒")
                        safe_print(f"     覆盖率: {stats['覆盖率']}%")
        
        
        # 性能统计
        safe_print(f"\n⚙️  **性能统计**")
        safe_print(f"   平均Tick时间: {self.simulation_engine.stats.average_tick_time*1000:.2f}ms")
        safe_print(f"   模拟速度: {actual_duration/real_time:.1f}x实时速度")
        
        safe_print("\n" + "=" * 60)
        
        # 将最终结果写入log文件
        self._write_final_results_to_log(actual_duration, total_damage, dps, real_time)
    
    def _write_final_results_to_log(self, duration: float, total_damage: float, dps: float, real_time: float):
        """将最终DPS结果写入log文件"""
        if not hasattr(self.strategy_manager, '_write_log'):
            return
            
        # 写入分隔线
        self.strategy_manager._write_log("\n" + "=" * 60)
        self.strategy_manager._write_log("📊 **最终模拟结果统计**")
        self.strategy_manager._write_log("=" * 60)
        
        # 基本统计
        self.strategy_manager._write_log(f"🕐 战斗时长: {duration:.1f}秒")
        self.strategy_manager._write_log(f"⚡ 计算用时: {real_time:.3f}秒")
        self.strategy_manager._write_log(f"🔄 模拟Tick数: {self.simulation_engine.stats.total_ticks}")
        
        # DPS统计
        self.strategy_manager._write_log(f"\n🎯 **伤害统计**")
        self.strategy_manager._write_log(f"   总伤害: {total_damage:,.0f}")
        self.strategy_manager._write_log(f"   平均DPS: {dps:.1f}")
        
        # 技能统计
        if hasattr(self.strategy_manager, 'skill_damage') and self.strategy_manager.skill_damage:
            self.strategy_manager._write_log(f"\n⚔️  **技能详细统计**")
            for skill_name, skill_damage in self.strategy_manager.skill_damage.items():
                skill_casts = self.strategy_manager.skill_casts.get(skill_name, 0)
                crit_count = self.strategy_manager.skill_crits.get(skill_name, 0)
                normal_count = self.strategy_manager.skill_normal_hits.get(skill_name, 0)
                max_damage = self.strategy_manager.skill_max_damage.get(skill_name, 0)
                min_damage = self.strategy_manager.skill_min_damage.get(skill_name, 0)
                
                avg_damage = skill_damage / skill_casts if skill_casts > 0 else 0
                damage_percent = (skill_damage / total_damage * 100) if total_damage > 0 else 0
                crit_rate = (crit_count / skill_casts * 100) if skill_casts > 0 else 0
                
                # 获取抵抗统计
                resist_info = ""
                if hasattr(self.skill_manager, 'get_skill'):
                    skill = self.skill_manager.get_skill(skill_name)
                    if skill and hasattr(skill, 'get_resist_stats'):
                        resist_stats = skill.get_resist_stats()
                        if resist_stats['总释放次数'] > 0:
                            resist_info = f", 抵抗{resist_stats['被抵抗次数']}次({resist_stats['抵抗率']})"
                
                self.strategy_manager._write_log(f"   {skill_name}:")
                self.strategy_manager._write_log(f"     总伤害: {skill_damage:,.0f} ({damage_percent:.1f}%)")
                self.strategy_manager._write_log(f"     释放次数: {skill_casts}次 (暴击{crit_count}次, 普通{normal_count}次){resist_info}")
                self.strategy_manager._write_log(f"     暴击率: {crit_rate:.1f}%")
                self.strategy_manager._write_log(f"     伤害范围: {min_damage:.0f} - {max_damage:.0f}")
                self.strategy_manager._write_log(f"     平均伤害: {avg_damage:.0f}")
        
        # 玩家状态
        if self.player:
            self.strategy_manager._write_log(f"\n🧙 **玩家状态**")
            self.strategy_manager._write_log(f"   血量: {self.player.health}/{self.player.max_health}")
            self.strategy_manager._write_log(f"   法力: {self.player.mana:.0f}/{self.player.max_mana}")
        
        # 玩家Buff统计
        if self.player and hasattr(self.player, 'get_buff_uptime_stats'):
            buff_stats = self.player.get_buff_uptime_stats(duration)
            if buff_stats:
                self.strategy_manager._write_log(f"\n🌟 **玩家Buff统计**")
                for buff_name, stats in buff_stats.items():
                    self.strategy_manager._write_log(f"   {buff_name}:")
                    self.strategy_manager._write_log(f"     总存在时间: {stats['总存在时间']}秒")
                    self.strategy_manager._write_log(f"     覆盖率: {stats['覆盖率']}%")
                    self.strategy_manager._write_log(f"     当前层数: {stats['当前层数']}")
                    self.strategy_manager._write_log(f"     类型: {stats['类型']}")
        
        # 目标Debuff统计
        if self.target and hasattr(self.target, 'get_debuff_uptime_stats'):
            debuff_stats = self.target.get_debuff_uptime_stats(duration)
            if debuff_stats:
                self.strategy_manager._write_log(f"\n🎯 **目标Debuff统计**")
                for debuff_name, stats in debuff_stats.items():
                    # 只显示实际存在过的debuff（总存在时间大于0）
                    if stats['总存在时间'] > 0:
                        self.strategy_manager._write_log(f"   {debuff_name}:")
                        self.strategy_manager._write_log(f"     总存在时间: {stats['总存在时间']}秒")
                        self.strategy_manager._write_log(f"     覆盖率: {stats['覆盖率']}%")
                        self.strategy_manager._write_log(f"     当前层数: {stats['当前层数']}")
                        self.strategy_manager._write_log(f"     类型: {stats['类型']}")
        
        
        # 性能统计
        self.strategy_manager._write_log(f"\n⚙️  **性能统计**")
        self.strategy_manager._write_log(f"   平均Tick时间: {self.simulation_engine.stats.average_tick_time*1000:.2f}ms")
        self.strategy_manager._write_log(f"   模拟速度: {duration/real_time:.1f}x实时速度")
        
        self.strategy_manager._write_log("\n" + "=" * 60)
        self.strategy_manager._write_log("✅ 模拟完成")
    
    def run_interactive_simulation(self):
        """运行交互式模拟 - 已禁用，直接运行纯模拟"""
        safe_print("❌ 交互模式已禁用，自动切换到纯模拟模式")
        self.run_simulation(300.0)  # 默认5分钟
    
    def _print_current_status(self):
        """打印当前状态"""
        safe_print("\n=== 当前状态 ===")
        
        # 玩家状态
        player_summary = self.player.get_player_summary()
        safe_print("玩家信息:")
        for category, info in player_summary.items():
            safe_print(f"  {category}:")
            if isinstance(info, dict):
                for key, value in info.items():
                    safe_print(f"    {key}: {value}")
            else:
                safe_print(f"    {info}")
        
        # 目标状态
        target_summary = self.target.get_target_summary()
        safe_print("\n目标信息:")
        for category, info in target_summary.items():
            safe_print(f"  {category}:")
            if isinstance(info, dict):
                for key, value in info.items():
                    safe_print(f"    {key}: {value}")
            else:
                safe_print(f"    {info}")
        
        # 策略信息
        if self.strategy_manager.current_strategy:
            safe_print(f"\n当前策略: {self.strategy_manager.current_strategy.name}")
        
        safe_print()
    
    def _print_buffs(self):
        """打印Buff信息"""
        safe_print("\n=== 当前Buff ===")
        buffs = self.player.buffs.get_active_buffs_summary()
        if buffs:
            for buff_name, info in buffs.items():
                safe_print(f"{buff_name}:")
                for key, value in info.items():
                    safe_print(f"  {key}: {value}")
        else:
            safe_print("当前没有激活的Buff")
        safe_print()
    
    def _print_skills(self):
        """打印技能信息"""
        safe_print("\n=== 技能信息 ===")
        skills_summary = self.skill_manager.get_skills_summary(time.time())
        for skill_name, info in skills_summary.items():
            safe_print(f"{skill_name}:")
            for key, value in info.items():
                safe_print(f"  {key}: {value}")
            safe_print()
    
    def _print_final_results(self):
        """打印最终结果"""
        safe_print("\n" + "="*60)
        safe_print("最终结果")
        safe_print("="*60)
        
        # DPS统计 - 优先使用策略管理器的伤害统计
        total_time = self.simulation_engine.simulation_time
        
        # 尝试从策略管理器获取伤害统计
        strategy_damage = 0
        if hasattr(self.strategy_manager, 'total_damage'):
            strategy_damage = self.strategy_manager.total_damage
        
        # 如果策略管理器有伤害统计，使用它；否则使用目标的伤害统计
        total_damage = strategy_damage if strategy_damage > 0 else getattr(self.target, 'damage_taken_total', 0)
        average_dps = total_damage / total_time if total_time > 0 else 0
        
        safe_print(f"模拟时间: {total_time:.1f} 秒")
        safe_print(f"总伤害: {total_damage:,.0f}")
        safe_print(f"平均DPS: {average_dps:.1f}")
        safe_print(f"最终DPS: {self.target.get_dps():.1f}")
        
        # 伤害分解（使用策略管理器的统计数据）
        if hasattr(self.strategy_manager, 'skill_damage') and self.strategy_manager.skill_damage:
            safe_print("\n技能伤害分解:")
            safe_print("-" * 60)
            safe_print(f"{'技能名称':<15} {'总伤害':<12} {'次数':<8} {'平均伤害':<10} {'暴击率':<8}")
            safe_print("-" * 60)
            
            # 按总伤害排序
            skill_stats = []
            for skill_name, skill_damage in self.strategy_manager.skill_damage.items():
                skill_casts = self.strategy_manager.skill_casts.get(skill_name, 0)
                crit_count = self.strategy_manager.skill_crits.get(skill_name, 0)
                
                if skill_casts > 0:
                    avg_damage = skill_damage / skill_casts
                    crit_rate = (crit_count / skill_casts) * 100
                    skill_stats.append((skill_name, {
                        "总伤害": skill_damage,
                        "次数": skill_casts,
                        "平均伤害": avg_damage,
                        "暴击率": crit_rate
                    }))
            
            # 按总伤害排序
            sorted_skills = sorted(skill_stats, key=lambda x: x[1]["总伤害"], reverse=True)
            
            for skill_name, stats in sorted_skills:
                safe_print(f"{skill_name:<15} {stats['总伤害']:<12,.0f} {stats['次数']:<8} "
                      f"{stats['平均伤害']:<10,.0f} {stats['暴击率']:<8.1f}%")
        
        # 策略统计
        strategy_stats = self.strategy_manager.get_strategy_stats()
        current_strategy = self.strategy_manager.current_strategy
        if current_strategy:
            stats = strategy_stats[current_strategy.name]
            safe_print(f"\n策略执行统计:")
            safe_print(f"  策略名称: {stats['策略名称']}")
            safe_print(f"  执行次数: {stats['执行次数']}")
        
        safe_print("="*60)
    
    def _setup_player_from_config(self, player_cfg: Dict[str, Any]):
        """从配置创建玩家"""
        player_type = player_cfg.get("player_type", "druid")
        
        if player_type == "druid":
            from src.player.druid import DruidPlayer
            
            # 获取装备配置
            equipment_config = player_cfg.get("equipment", [])
            
            self.player = DruidPlayer(player_cfg)  # 传递完整配置
            # 应用属性配置（在装备效果之后）
            stats = player_cfg.get("stats", {})
            if "spell_power" in stats:
                # 直接设置法术强度，装备效果会在基础上增加
                self.player.stats.spell_power = stats["spell_power"]
            if "spell_crit_chance" in stats:
                # 直接设置法术暴击，装备效果会在基础上增加
                self.player.stats.spell_crit_chance = stats["spell_crit_chance"]
            if "spell_haste" in stats:
                self.player.stats.spell_haste = stats["spell_haste"]
            # 注意：spell_hit_chance 已经在 Player.__init__ 中通过 _apply_config_stats 正确设置了
            if "health" in stats:
                self.player.health = stats["health"]
                self.player.max_health = stats["health"]
            if "mana" in stats:
                self.player.mana = stats["mana"]
                self.player.max_mana = stats["mana"]
            
            # 设置基础属性
            if any(attr in stats for attr in ["strength", "agility", "stamina", "intellect", "spirit"]):
                self.player.set_base_attributes(
                    strength=stats.get("strength", 81),
                    agility=stats.get("agility", 65),
                    stamina=stats.get("stamina", 106),
                    intellect=stats.get("intellect", 115),
                    spirit=stats.get("spirit", 126)
                )
            
            # 重新计算战斗属性以应用新的属性值
            self.player.stats._calculate_combat_stats()
            # 更新派生属性以应用命中等级
            self.player._update_derived_stats()
            # 设置技能管理器
            self.skill_manager = DruidSkillManager()
            self.player.skill_manager = self.skill_manager
        else:
            raise ValueError(f"不支持的玩家类型: {player_type}")
    
    def _setup_default_druid_player(self):
        """设置默认德鲁伊玩家"""
        from src.player.druid import DruidPlayer
        self.player = DruidPlayer({"name": "测试德鲁伊", "level": 60, "equipment": []})
        self.player.spell_power = 700
        self.player.crit_chance = 20.0
        self.player.spell_hit_chance = 0.0  # 默认命中等级为0
        # 设置正确的法力值和生命值
        self.player.mana = 100000
        self.player.max_mana = 100000
        self.player.health = 5000
        self.player.max_health = 5000
        # 更新派生属性以应用命中等级
        self.player._update_derived_stats()
        self.skill_manager = DruidSkillManager()
        self.player.skill_manager = self.skill_manager
    
    def _setup_talents_from_config(self, talent_cfg: Dict[str, Any]):
        """从配置设置天赋"""
        # 先创建默认天赋管理器
        self.player.talent_manager = DruidTalentManager()
        
        # 从配置中学习额外天赋或修改现有天赋等级
        talents = talent_cfg.get("talents", {})
        for talent_name, talent_info in talents.items():
            rank = talent_info.get("rank", 0)
            if rank > 0:
                # 通过名称查找天赋并设置等级
                talent = self.player.talent_manager.get_talent(talent_name)
                if talent:
                    talent.current_rank = rank
    
    def _setup_default_druid_talents(self):
        """设置默认德鲁伊天赋"""
        # 使用默认的DruidTalentManager，它会自动设置所有天赋
        self.player.talent_manager = DruidTalentManager()
        
        # 设置关键天赋的等级
        moon_fury = self.player.talent_manager.get_talent("月怒")
        if moon_fury:
            moon_fury.current_rank = 5
            
        moonglow = self.player.talent_manager.get_talent("月辉")
        if moonglow:
            moonglow.current_rank = 3
            
        natures_grace = self.player.talent_manager.get_talent("自然恩典")
        if natures_grace:
            natures_grace.current_rank = 1
            
        balance_talent = self.player.talent_manager.get_talent("万物平衡")
        if balance_talent:
            balance_talent.current_rank = 5
            
        vengeance = self.player.talent_manager.get_talent("复仇")
        if vengeance:
            vengeance.current_rank = 5
    
    def _setup_strategy_from_config(self, strategy_cfg: Dict[str, Any]):
        """从配置设置策略"""
        strategy_implementation = strategy_cfg.get("implementation")
        
        if strategy_implementation:
            # 从配置文件中直接使用策略实现
            strategy = strategy_implementation()
            
            # 创建适配器，使配置文件中的策略与现有系统兼容
            from src.strategy.druid_strategies import DruidStrategyManager
            self.strategy_manager = DruidStrategyManager(test_id=self.test_id)
            
            # 创建一个适配器策略，将配置文件策略包装成现有系统的格式
            self._create_strategy_adapter(strategy)
        else:
            raise ValueError(f"配置文件中缺少策略实现")
    
    def _create_strategy_adapter(self, config_strategy):
        """创建策略适配器，将配置文件策略适配到现有系统"""
        from src.strategy.strategy_base import StrategyBase, StrategyAction, ActionType, StrategyType
        
        class ConfigStrategyAdapter(StrategyBase):
            """配置文件策略适配器"""
            
            def __init__(self, config_strategy):
                super().__init__(config_strategy.name, StrategyType.PRIORITY)
                self.config_strategy = config_strategy
                # 确保名称正确设置
                self.name = config_strategy.name
            
            def decide_next_action(self, player, target, current_time):
                """决定下一个行动"""
                # 调用配置文件中的策略逻辑
                action_data = self.config_strategy.decide_next_action(player, target, current_time)
                
                if action_data and "skill" in action_data:
                    # 将配置策略的结果转换为StrategyAction
                    action = StrategyAction(
                        action_type=ActionType.CAST_SKILL,
                        target_name=action_data["skill"],
                        priority=action_data.get("priority", 50)
                    )
                    return action
                elif action_data and "trinket" in action_data:
                    # 处理饰品激活
                    action = StrategyAction(
                        action_type=ActionType.ACTIVATE_TRINKET,
                        target_name=action_data["trinket"],
                        priority=action_data.get("priority", 50)
                    )
                    return action
                return None
        
        # 创建适配器实例并设置到策略管理器
        adapter = ConfigStrategyAdapter(config_strategy)
        self.strategy_manager.strategies[config_strategy.name] = adapter
        self.strategy_manager.current_strategy = adapter
        
        # 调试信息
        if not self._quiet_mode:
            safe_print(f"🔧 策略适配器创建完成: {adapter.name}")
            safe_print(f"🔧 当前策略: {self.strategy_manager.current_strategy.name}")
        
        # 重新设置日志文件头部，使用正确的策略名称
        self.strategy_manager._setup_log_file()
    
    def _setup_default_druid_strategy(self):
        """设置默认德鲁伊策略"""
        from src.strategy.druid_strategies import MoonfireWrathStrategy, DruidStrategyManager
        strategy = MoonfireWrathStrategy()
        self.strategy_manager = DruidStrategyManager(test_id=self.test_id)
        self.strategy_manager.set_strategy(strategy)
    
    def list_available_configs(self):
        """列出所有可用的配置文件"""
        safe_print("📋 可用配置文件:")
        
        safe_print("\n🧙 玩家配置:")
        for config in self.config_loader.list_available_configs("players"):
            info = self.config_loader.get_config_info("players", config)
            safe_print(f"  - {config}: {info.get('name', '')} ({info.get('description', '')})")
        
        safe_print("\n⚔️ 策略配置:")
        for config in self.config_loader.list_available_configs("strategies"):
            info = self.config_loader.get_config_info("strategies", config)
            safe_print(f"  - {config}: {info.get('name', '')} ({info.get('description', '')})")
        
        safe_print("\n🌟 天赋配置:")
        for config in self.config_loader.list_available_configs("talents"):
            info = self.config_loader.get_config_info("talents", config)
            safe_print(f"  - {config}: {info.get('name', '')} ({info.get('description', '')})")


def main():
    """主函数"""
    player_class = "druid"  # 默认职业
    
    # 检查命令行参数
    args = sys.argv[1:]
    
    # 配置文件参数
    player_config = None
    strategy_config = None
    talent_config = None
    
    # 模板参数  
    player_template = None
    talent_template = None
    strategy_template = None
    preset_combination = None
    
    # 检查配置文件参数
    if "--player-config" in args:
        player_config_index = args.index("--player-config")
        if player_config_index + 1 < len(args):
            player_config = args[player_config_index + 1]
            args.pop(player_config_index)  # 移除 --player-config
            args.pop(player_config_index)  # 移除配置名称
    
    if "--strategy-config" in args:
        strategy_config_index = args.index("--strategy-config")
        if strategy_config_index + 1 < len(args):
            strategy_config = args[strategy_config_index + 1]
            args.pop(strategy_config_index)  # 移除 --strategy-config
            args.pop(strategy_config_index)  # 移除配置名称
    
    if "--talent-config" in args:
        talent_config_index = args.index("--talent-config")
        if talent_config_index + 1 < len(args):
            talent_config = args[talent_config_index + 1]
            args.pop(talent_config_index)  # 移除 --talent-config
            args.pop(talent_config_index)  # 移除配置名称
    
    # 检查是否列出配置文件
    if "--list-configs" in args:
        temp_simulator = DPSSimulator()
        temp_simulator.list_available_configs()
        return
    
    # 检查是否指定了职业
    if "--class" in args:
        class_index = args.index("--class")
        if class_index + 1 < len(args):
            player_class = args[class_index + 1]
            # 移除职业参数
            args.pop(class_index)  # 移除 --class
            args.pop(class_index)  # 移除职业名称
    
    # 创建模拟器 - 优先使用配置文件
    if player_config or strategy_config or talent_config:
        simulator = DPSSimulator(player_config, strategy_config, talent_config)
    else:
        simulator = DPSSimulator()
    
    # 检查700法伤配置
    if "--700sp" in args:
        # 使用新的月火愤怒循环策略
        simulator.setup_700sp_moonfire_wrath()
        args = [arg for arg in args if arg not in ["--700sp"]]
    elif "--infinite-wrath" in args:
        player_template = "无限法力"
        talent_template = "愤怒专精"
        strategy_template = "无限愤怒"
        args = [arg for arg in args if arg not in ["--infinite-wrath"]]
    
    # 解析模拟时长参数
    duration = 300.0  # 默认5分钟
    
    if len(args) > 0:
        if args[0] == "--quick":
            duration = 60.0
            safe_print(f"🚀 快速测试模式 - 运行60秒{player_class}模拟")
        elif args[0] == "--benchmark":
            duration = 300.0
            safe_print(f"📊 基准测试模式 - 运行300秒{player_class}模拟")
        elif args[0] == "--interactive":
            # 交互模式
            simulator.run_interactive_simulation()
            return
        else:
            try:
                duration = float(args[0])
                safe_print(f"🎯 自定义模拟 - 运行{duration}秒{player_class}模拟")
            except ValueError:
                safe_print(f"❌ 无效的时长参数: {args[0]}")
                safe_print("用法: python run_simulator.py [时长秒数|--quick|--benchmark|--interactive] [--700sp]")
                return
    else:
        safe_print(f"🔥 默认模拟 - 运行{duration}秒{player_class}模拟")
    
    # 应用模板配置
    if player_template or talent_template or strategy_template:
        if player_template:
            from src.player.player_templates import apply_player_template
            apply_player_template(player_template, simulator.player)
        if talent_template:
            from src.talents.talent_templates import apply_talent_template
            apply_talent_template(talent_template, simulator.player)
        if strategy_template:
            # 直接使用策略管理器设置策略
            simulator.strategy_manager.set_strategy(strategy_template)
    
    # 运行纯模拟
    simulator.run_simulation(duration)


if __name__ == "__main__":
    main()
