"""
模拟引擎
负责时间轮询和各模块的协调
"""
import time
import threading
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass
from enum import Enum
from src.utils.logger import safe_print


class SimulationState(Enum):
    """模拟状态"""
    STOPPED = "stopped"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"


@dataclass
class SimulationConfig:
    """模拟配置"""
    tick_rate: float = 0.01         # 时间步长（秒）
    max_duration: float = 300.0     # 最大模拟时间（秒）
    real_time: bool = False         # 是否实时模拟
    auto_stop_conditions: Dict = None  # 自动停止条件


@dataclass
class SkillCastLog:
    """技能释放日志"""
    timestamp: float
    skill_name: str
    damage: float
    is_crit: bool
    player_mana_before: float
    player_mana_after: float
    target_health_before: float
    target_health_after: float
    additional_info: Dict = None


@dataclass
class SimulationStats:
    """模拟统计"""
    total_time: float = 0.0
    total_ticks: int = 0
    average_tick_time: float = 0.0
    max_tick_time: float = 0.0
    min_tick_time: float = float('inf')
    
    # 战斗统计
    total_damage: float = 0.0
    skill_casts: Dict[str, int] = None
    skill_damage: Dict[str, float] = None
    skill_crits: Dict[str, int] = None
    cast_logs: List[SkillCastLog] = None
    
    def __post_init__(self):
        if self.skill_casts is None:
            self.skill_casts = {}
        if self.skill_damage is None:
            self.skill_damage = {}
        if self.skill_crits is None:
            self.skill_crits = {}
        if self.cast_logs is None:
            self.cast_logs = []
    
    def update(self, tick_time: float):
        """更新统计信息"""
        self.total_ticks += 1
        self.max_tick_time = max(self.max_tick_time, tick_time)
        self.min_tick_time = min(self.min_tick_time, tick_time)
        
        # 计算平均时间
        total_tick_time = self.average_tick_time * (self.total_ticks - 1) + tick_time
        self.average_tick_time = total_tick_time / self.total_ticks
    
    def log_skill_cast(self, log: SkillCastLog):
        """记录技能释放"""
        self.cast_logs.append(log)
        
        # 更新统计
        skill_name = log.skill_name
        self.skill_casts[skill_name] = self.skill_casts.get(skill_name, 0) + 1
        self.skill_damage[skill_name] = self.skill_damage.get(skill_name, 0.0) + log.damage
        
        if log.is_crit:
            self.skill_crits[skill_name] = self.skill_crits.get(skill_name, 0) + 1
        
        self.total_damage += log.damage


class SimulationEngine:
    """模拟引擎主类"""
    
    def __init__(self, config: SimulationConfig = None):
        self.config = config or SimulationConfig()
        self.state = SimulationState.STOPPED
        
        # 时间管理
        self.simulation_time = 0.0
        self.real_start_time = 0.0
        self.last_tick_time = 0.0
        
        # 统计信息
        self.stats = SimulationStats()
        
        # 模块引用
        self.player = None
        self.target = None
        self.skill_manager = None
        self.strategy_manager = None
        
        # 事件系统
        self.event_callbacks: Dict[str, List[Callable]] = {
            "simulation_start": [],
            "simulation_stop": [],
            "simulation_pause": [],
            "simulation_resume": [],
            "tick_start": [],
            "tick_end": [],
            "player_death": [],
            "target_death": []
        }
        
        # 控制变量
        self._stop_requested = False
        self._pause_requested = False
        self._simulation_thread = None
        
        # 数据记录
        self.data_log: List[Dict] = []
        self.log_interval = 1.0  # 每秒记录一次数据
        self.last_log_time = 0.0
    
    def register_modules(self, player, target, skill_manager, strategy_manager):
        """注册各个模块"""
        self.player = player
        self.target = target
        self.skill_manager = skill_manager
        self.strategy_manager = strategy_manager
        
        # 将skill_manager传递给target，以便DOT伤害处理可以访问
        target.skill_manager = skill_manager
        
        # 将skill_manager传递给strategy_manager，以便抵抗统计可以访问
        strategy_manager.skill_manager = skill_manager
    
    def add_event_callback(self, event_name: str, callback: Callable):
        """添加事件回调"""
        if event_name in self.event_callbacks:
            self.event_callbacks[event_name].append(callback)
    
    def trigger_event(self, event_name: str, *args, **kwargs):
        """触发事件"""
        if event_name in self.event_callbacks:
            for callback in self.event_callbacks[event_name]:
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    safe_print(f"事件回调错误 {event_name}: {e}")
    
    def start_simulation(self, threaded: bool = True):
        """开始模拟"""
        if self.state == SimulationState.RUNNING:
            return False
        
        # 重置状态
        self.simulation_time = 0.0
        self.real_start_time = time.time()
        self.last_tick_time = self.real_start_time
        self.stats = SimulationStats()
        self.data_log.clear()
        self.last_log_time = 0.0
        
        # 重置模块状态
        if self.player:
            self.player.enter_combat()
            # 设置玩家buff管理器的模拟开始时间
            if hasattr(self.player, 'buffs'):
                self.player.buffs.set_simulation_start_time(0.0)
        if self.target:
            self.target.enter_combat()
            # 设置目标debuff管理器的模拟开始时间
            if hasattr(self.target, 'debuffs'):
                self.target.debuffs.set_simulation_start_time(0.0)
        
        self._stop_requested = False
        self._pause_requested = False
        self.state = SimulationState.RUNNING
        
        self.trigger_event("simulation_start", self.simulation_time)
        
        if threaded:
            self._simulation_thread = threading.Thread(target=self._simulation_loop)
            self._simulation_thread.start()
            return True
        else:
            self._simulation_loop()
            return True
    
    def stop_simulation(self):
        """停止模拟"""
        self._stop_requested = True
        
        if self._simulation_thread and self._simulation_thread.is_alive():
            self._simulation_thread.join(timeout=1.0)
        
        self.state = SimulationState.STOPPED
        self.trigger_event("simulation_stop", self.simulation_time)
    
    def pause_simulation(self):
        """暂停模拟"""
        if self.state == SimulationState.RUNNING:
            self._pause_requested = True
            self.state = SimulationState.PAUSED
            self.trigger_event("simulation_pause", self.simulation_time)
    
    def resume_simulation(self):
        """恢复模拟"""
        if self.state == SimulationState.PAUSED:
            self._pause_requested = False
            self.state = SimulationState.RUNNING
            self.trigger_event("simulation_resume", self.simulation_time)
    
    def _simulation_loop(self):
        """主模拟循环"""
        while not self._stop_requested and self.simulation_time < self.config.max_duration:
            # 处理暂停
            while self._pause_requested and not self._stop_requested:
                time.sleep(0.1)
            
            if self._stop_requested:
                break
            
            tick_start = time.time()
            self.trigger_event("tick_start", self.simulation_time)
            
            # 执行单次tick
            self._execute_tick()
            
            tick_end = time.time()
            tick_duration = tick_end - tick_start
            
            # 更新统计
            self.stats.update(tick_duration)
            self.stats.total_time = self.simulation_time
            
            self.trigger_event("tick_end", self.simulation_time)
            
            # 检查自动停止条件
            if self._check_auto_stop_conditions():
                break
            
            # 时间控制
            if self.config.real_time:
                # 实时模拟：等待到下一个tick时间
                target_time = self.real_start_time + self.simulation_time + self.config.tick_rate
                current_time = time.time()
                if current_time < target_time:
                    time.sleep(target_time - current_time)
            
            self.simulation_time += self.config.tick_rate
        
        # 模拟结束
        self.state = SimulationState.FINISHED
        self.trigger_event("simulation_stop", self.simulation_time)
    
    def _execute_tick(self):
        """执行单次tick - 时间轮询攻击系统"""
        current_time = self.simulation_time
        delta_time = self.config.tick_rate
        
        # 第一步：更新所有模块状态
        if self.player:
            self.player.update(current_time, delta_time)
        
        if self.target:
            self.target.update(current_time, delta_time)
        
        if self.skill_manager:
            self.skill_manager.update_all_skills(self.player, self.target, current_time)
        
        # 第二步：核心攻击流程
        if self.strategy_manager and self.player and self.target and self.skill_manager:
            # 询问攻击逻辑：现在应该释放哪个技能？
            # 询问技能模块：这个技能是否准备好？
            # 技能模块根据天赋+人物属性+目标状态计算状态并给出伤害
            action_executed = self.strategy_manager.execute_strategy(
                self.player, self.target, self.skill_manager, current_time)
            
            if not action_executed:
                # 如果没有技能可以释放，进行等待
                pass
        
        # 第三步：检查战斗结束条件
        if self.player and not self.player.is_alive:
            self.trigger_event("player_death", current_time)
        
        if self.target and not self.target.is_alive:
            self.trigger_event("target_death", current_time)
        
        # 第四步：记录数据用于分析
        if current_time - self.last_log_time >= self.log_interval:
            self._log_simulation_data(current_time)
            self.last_log_time = current_time
    
    def _check_auto_stop_conditions(self) -> bool:
        """检查自动停止条件"""
        if not self.config.auto_stop_conditions:
            return False
        
        conditions = self.config.auto_stop_conditions
        
        # 检查玩家死亡
        if conditions.get("stop_on_player_death", False):
            if self.player and not self.player.is_alive:
                return True
        
        # 检查目标死亡
        if conditions.get("stop_on_target_death", False):
            if self.target and not self.target.is_alive:
                return True
        
        # 检查DPS目标
        if "min_dps" in conditions:
            if self.target:
                current_dps = self.target.get_dps()
                if current_dps < conditions["min_dps"] and self.simulation_time > 30:
                    return True
        
        return False
    
    def _log_simulation_data(self, current_time: float):
        """记录模拟数据"""
        data_point = {
            "time": current_time,
            "player": {},
            "target": {},
            "performance": {}
        }
        
        # 玩家数据
        if self.player:
            data_point["player"] = {
                "health": self.player.health,
                "mana": self.player.mana,
                "rage": self.player.rage,
                "attack_power": self.player.get_effective_attack_power(),
                "crit_chance": self.player.get_crit_chance(),
                "active_buffs": len(self.player.buffs.active_buffs)
            }
        
        # 目标数据
        if self.target:
            data_point["target"] = {
                "health": self.target.health,
                "health_percent": self.target.get_health_percentage(),
                "total_damage": self.target.damage_taken_total,
                "current_dps": self.target.get_dps(),
                "active_debuffs": len(self.target.debuffs.active_buffs)
            }
        
        # 性能数据
        data_point["performance"] = {
            "tick_count": self.stats.total_ticks,
            "average_tick_time": self.stats.average_tick_time * 1000  # 转换为毫秒
        }
        
        self.data_log.append(data_point)
    
    def get_simulation_summary(self) -> Dict:
        """获取模拟总结"""
        summary = {
            "基本信息": {
                "状态": self.state.value,
                "模拟时间": f"{self.simulation_time:.1f}秒",
                "Tick数量": self.stats.total_ticks,
                "平均Tick时间": f"{self.stats.average_tick_time*1000:.2f}ms"
            }
        }
        
        if self.player:
            summary["玩家状态"] = self.player.get_player_summary()
        
        if self.target:
            summary["目标状态"] = self.target.get_target_summary()
            summary["伤害统计"] = self.target.get_damage_breakdown()
            
            # 添加6T3平衡debuff覆盖率统计
            if hasattr(self.target, 'get_balance_debuff_coverage_stats'):
                coverage_stats = self.target.get_balance_debuff_coverage_stats(self.simulation_time)
                if coverage_stats['total_triggers'] > 0:
                    summary["6T3平衡debuff统计"] = {
                        "总触发次数": coverage_stats['total_triggers'],
                        "覆盖率": f"{coverage_stats['coverage_percentage']:.1f}%",
                        "伤害加成": f"{coverage_stats['damage_bonus_percentage']:.2f}%",
                        "平均持续时间": f"{coverage_stats['average_uptime_per_trigger']:.1f}秒",
                        "带debuff伤害": f"{coverage_stats['damage_with_debuff']:.0f}",
                        "无debuff伤害": f"{coverage_stats['damage_without_debuff']:.0f}"
                    }
        
        if self.strategy_manager:
            summary["策略统计"] = self.strategy_manager.get_strategy_stats()
        
        return summary
    
    def export_data(self, filename: str = None) -> str:
        """导出模拟数据"""
        if filename is None:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"simulation_data_{timestamp}.json"
        
        import json
        data = {
            "config": {
                "tick_rate": self.config.tick_rate,
                "max_duration": self.config.max_duration,
                "real_time": self.config.real_time
            },
            "stats": {
                "total_time": self.stats.total_time,
                "total_ticks": self.stats.total_ticks,
                "average_tick_time": self.stats.average_tick_time
            },
            "data_log": self.data_log,
            "summary": self.get_simulation_summary()
        }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        return filename
    
    def get_current_dps(self) -> float:
        """获取当前DPS"""
        if self.target:
            return self.target.get_dps()
        return 0.0
    
    def get_simulation_progress(self) -> float:
        """获取模拟进度（百分比）"""
        return (self.simulation_time / self.config.max_duration) * 100

