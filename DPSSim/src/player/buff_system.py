"""
Buff系统
管理玩家身上的增益和减益效果
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Callable
from enum import Enum
import time


class BuffType(Enum):
    """Buff类型"""
    STAT_BOOST = "stat_boost"      # 属性增强
    DAMAGE_BOOST = "damage_boost"  # 伤害增强
    COOLDOWN_REDUCTION = "cd_reduction"  # 冷却缩减
    RESOURCE_REGEN = "resource_regen"    # 资源回复
    SPECIAL_EFFECT = "special_effect"    # 特殊效果


@dataclass
class BuffEffect:
    """Buff效果数据"""
    name: str
    buff_type: BuffType
    value: float                    # 效果数值
    duration: float                 # 持续时间（秒）
    stack_count: int = 1           # 叠加层数
    max_stacks: int = 1            # 最大叠加数
    applied_time: float = 0.0      # 应用时间戳
    tick_interval: float = 0.0     # 跳跃间隔（0表示不跳跃）
    last_tick: float = 0.0         # 上次跳跃时间
    on_apply: Optional[Callable] = None     # 应用时回调
    on_remove: Optional[Callable] = None    # 移除时回调
    on_tick: Optional[Callable] = None      # 跳跃时回调


class BuffManager:
    """Buff管理器"""
    
    def __init__(self):
        self.active_buffs: Dict[str, BuffEffect] = {}
        self.buff_history: List[Dict] = []  # Buff历史记录
        self.buff_total_uptime: Dict[str, float] = {}  # 每个buff的总存在时间
        self.simulation_start_time: float = 0.0  # 模拟开始时间
        
    def apply_buff(self, buff: BuffEffect, current_time: float = None) -> bool:
        """应用Buff"""
        if current_time is None:
            raise ValueError("current_time must be provided in simulation mode")
        buff.applied_time = current_time
        buff.last_tick = current_time
        
        if buff.name in self.active_buffs:
            existing_buff = self.active_buffs[buff.name]
            
            # 如果可以叠加
            if existing_buff.stack_count < existing_buff.max_stacks:
                existing_buff.stack_count += 1
                existing_buff.duration = buff.duration  # 刷新持续时间
                existing_buff.applied_time = current_time
                
                # 记录叠加
                self.buff_history.append({
                    "action": "stack",
                    "buff_name": buff.name,
                    "stacks": existing_buff.stack_count,
                    "time": current_time
                })
                
                # 记录到战斗日志
                from src.utils.logger import safe_print
                safe_print(f"[{current_time:7.2f}s] ✨ 获得Buff叠加: {buff.name} (层数: {existing_buff.stack_count})")
                return True
            else:
                # 刷新持续时间 - 先移除旧的buff来计算存在时间
                self.remove_buff(buff.name, current_time, None)
                
                # 然后应用新的buff
                buff.applied_time = current_time
                buff.last_tick = current_time
                self.active_buffs[buff.name] = buff
                
                # 记录刷新
                self.buff_history.append({
                    "action": "refresh",
                    "buff_name": buff.name,
                    "time": current_time
                })
                
                # 记录到战斗日志
                from src.utils.logger import safe_print
                safe_print(f"[{current_time:7.2f}s] ✨ 刷新Buff: {buff.name} (持续{buff.duration:.1f}秒)")
                return True
        else:
            # 应用新Buff
            self.active_buffs[buff.name] = buff
            
            # 初始化总存在时间
            if buff.name not in self.buff_total_uptime:
                self.buff_total_uptime[buff.name] = 0.0
            
            # 触发应用回调
            if buff.on_apply:
                buff.on_apply(buff)
            
            self.buff_history.append({
                "action": "apply",
                "buff_name": buff.name,
                "duration": buff.duration,
                "time": current_time
            })
            
            # 记录到战斗日志
            from src.utils.logger import safe_print
            safe_print(f"[{current_time:7.2f}s] ✨ 获得Buff: {buff.name} (持续{buff.duration:.1f}秒)")
            return True
        
        return False
    
    def remove_buff(self, buff_name: str, current_simulation_time: float = None, player = None) -> bool:
        """移除Buff"""
        if buff_name in self.active_buffs:
            buff = self.active_buffs[buff_name]
            
            # 计算并累加存在时间（使用模拟时间）
            if buff_name in self.buff_total_uptime:
                if current_simulation_time is not None:
                    # 使用模拟时间计算
                    uptime = current_simulation_time - buff.applied_time
                else:
                    raise ValueError("current_simulation_time must be provided in simulation mode")
                # 对于同一个buff名称，累加时间（因为可能被多次应用）
                self.buff_total_uptime[buff_name] += uptime
            
            # 触发移除回调
            if buff.on_remove:
                buff.on_remove(buff)
            
            del self.active_buffs[buff_name]
            
            self.buff_history.append({
                "action": "remove",
                "buff_name": buff_name,
                "time": current_simulation_time if current_simulation_time is not None else 0.0
            })
            
            # 记录到战斗日志
            from src.utils.logger import safe_print
            log_message = f"[{current_simulation_time:7.2f}s] ❌ 失去Buff: {buff_name}"
            safe_print(log_message)
            # 尝试写入到策略管理器日志文件
            if player and hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
                player.strategy_manager._write_log(log_message)
            return True
        return False
    
    def update_buffs(self, current_time: float, player=None):
        """更新Buff状态（需要在主循环中调用）"""
        expired_buffs = []
        
        for buff_name, buff in self.active_buffs.items():
            # 检查是否过期
            if current_time - buff.applied_time >= buff.duration:
                expired_buffs.append(buff_name)
                continue
            
            # 处理跳跃效果
            if buff.tick_interval > 0:
                if current_time - buff.last_tick >= buff.tick_interval:
                    if buff.on_tick:
                        buff.on_tick(buff)
                    buff.last_tick = current_time
        
        # 移除过期的Buff
        for buff_name in expired_buffs:
            # current_time 已经是模拟时间，直接使用
            self.remove_buff(buff_name, current_time, player)
    
    def has_buff(self, buff_name: str) -> bool:
        """检查是否有指定Buff"""
        return buff_name in self.active_buffs
    
    def get_buff(self, buff_name: str) -> Optional[BuffEffect]:
        """获取指定Buff"""
        return self.active_buffs.get(buff_name)
    
    def get_buff_stacks(self, buff_name: str) -> int:
        """获取Buff叠加层数"""
        if buff_name in self.active_buffs:
            return self.active_buffs[buff_name].stack_count
        return 0
    
    def get_buffs_by_type(self, buff_type: BuffType) -> List[BuffEffect]:
        """根据类型获取Buff列表"""
        return [buff for buff in self.active_buffs.values() 
                if buff.buff_type == buff_type]
    
    def get_active_buffs(self) -> List[BuffEffect]:
        """获取当前活跃的Buff列表 - 规范要求的接口"""
        return list(self.active_buffs.values())
    
    def clear_all_buffs(self):
        """清除所有Buff"""
        for buff_name in list(self.active_buffs.keys()):
            self.remove_buff(buff_name, None, None)
    
    def get_active_buffs_summary(self, current_time: float = None) -> Dict[str, Dict]:
        """获取当前激活Buff的摘要"""
        summary = {}
        if current_time is None:
            raise ValueError("current_time must be provided in simulation mode")
        
        for buff_name, buff in self.active_buffs.items():
            remaining_time = buff.duration - (current_time - buff.applied_time)
            summary[buff_name] = {
                "类型": buff.buff_type.value,
                "数值": buff.value,
                "层数": buff.stack_count,
                "剩余时间": round(remaining_time, 1)
            }
        
        return summary
    
    def set_simulation_start_time(self, start_time: float):
        """设置模拟开始时间"""
        self.simulation_start_time = start_time
    
    def get_buff_uptime_stats(self, simulation_end_time: float = None) -> Dict[str, Dict]:
        """获取buff存在时间统计"""
        if simulation_end_time is None:
            raise ValueError("simulation_end_time must be provided in simulation mode")
        
        stats = {}
        # 计算总的模拟时间
        total_simulation_time = simulation_end_time - self.simulation_start_time
        if total_simulation_time <= 0:
            total_simulation_time = 1.0  # 避免除零错误
        
        # 处理当前活跃的buff
        for buff_name, buff in self.active_buffs.items():
            if buff_name not in self.buff_total_uptime:
                self.buff_total_uptime[buff_name] = 0.0
            
            # buff.applied_time 现在存储的是模拟时间
            buff_simulation_start = buff.applied_time
            if buff_simulation_start < 0:
                buff_simulation_start = 0  # 确保不会出现负数
            
            # 计算从buff开始到模拟结束的时间，但不能超过buff的持续时间
            max_uptime = min(simulation_end_time - buff_simulation_start, buff.duration)
            current_uptime = max(0, max_uptime)
            total_uptime = self.buff_total_uptime[buff_name] + current_uptime
            
            coverage_percentage = (total_uptime / total_simulation_time * 100) if total_simulation_time > 0 else 0
            
            stats[buff_name] = {
                "总存在时间": round(total_uptime, 1),
                "覆盖率": round(coverage_percentage, 1),
                "当前层数": buff.stack_count,
                "类型": buff.buff_type.value
            }
        
        # 处理已结束的buff
        for buff_name, total_uptime in self.buff_total_uptime.items():
            if buff_name not in self.active_buffs:
                coverage_percentage = (total_uptime / total_simulation_time * 100) if total_simulation_time > 0 else 0
                stats[buff_name] = {
                    "总存在时间": round(total_uptime, 1),
                    "覆盖率": round(coverage_percentage, 1),
                    "当前层数": 0,
                    "类型": "已结束"
                }
        
        return stats
    
    def clear_uptime_stats(self):
        """清除存在时间统计"""
        self.buff_total_uptime.clear()
        self.simulation_start_time = 0.0


# 预定义的常用Buff
class CommonBuffs:
    """常用Buff定义"""
    
    @staticmethod
    def create_strength_buff(value: float, duration: float) -> BuffEffect:
        """创建力量增益Buff"""
        return BuffEffect(
            name="力量增益",
            buff_type=BuffType.STAT_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_attack_power_buff(value: float, duration: float) -> BuffEffect:
        """创建攻击强度增益Buff"""
        return BuffEffect(
            name="攻击强度增益",
            buff_type=BuffType.STAT_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_crit_buff(value: float, duration: float) -> BuffEffect:
        """创建暴击率增益Buff"""
        return BuffEffect(
            name="暴击率增益",
            buff_type=BuffType.STAT_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_damage_boost_buff(value: float, duration: float) -> BuffEffect:
        """创建伤害增强Buff"""
        return BuffEffect(
            name="伤害增强",
            buff_type=BuffType.DAMAGE_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_spell_power_buff(value: float, duration: float) -> BuffEffect:
        """创建法术强度增益Buff"""
        return BuffEffect(
            name="法术强度增益",
            buff_type=BuffType.STAT_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_spell_crit_buff(value: float, duration: float) -> BuffEffect:
        """创建法术暴击率增益Buff"""
        return BuffEffect(
            name="法术暴击率增益",
            buff_type=BuffType.STAT_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_balance_of_all_things_buff(stacks: int = 1, duration: float = 30.0) -> BuffEffect:
        """创建万物平衡buff - 实际名称为自然恩赐"""
        return BuffEffect(
            name="自然恩赐",
            buff_type=BuffType.DAMAGE_BOOST,
            value=stacks,  # 使用value字段存储层数信息
            duration=duration,
            stack_count=stacks,
            max_stacks=5
        )
    
    @staticmethod
    def create_mana_regen_buff(value: float, duration: float) -> BuffEffect:
        """创建法力回复增益Buff"""
        return BuffEffect(
            name="法力回复增益",
            buff_type=BuffType.RESOURCE_REGEN,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_armor_buff(name: str, value: float, duration: float = -1) -> BuffEffect:
        """创建护甲增益Buff"""
        return BuffEffect(
            name=name,
            buff_type=BuffType.STAT_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_mana_cost_reduction_buff(name: str, value: float, duration: float = -1) -> BuffEffect:
        """创建法力消耗减少Buff"""
        return BuffEffect(
            name=name,
            buff_type=BuffType.STAT_BOOST,
            value=value,
            duration=duration
        )
    
    @staticmethod
    def create_eclipse_buff(eclipse_type: str, damage_bonus: float, duration: float = 15.0) -> BuffEffect:
        """创建日月蚀buff"""
        if eclipse_type == "arcane":
            return BuffEffect(
                name="日蚀",
                buff_type=BuffType.DAMAGE_BOOST,
                value=damage_bonus,
                duration=duration
            )
        elif eclipse_type == "nature":
            return BuffEffect(
                name="月蚀",
                buff_type=BuffType.DAMAGE_BOOST,
                value=damage_bonus,
                duration=duration
            )
    
    @staticmethod
    def create_eclipse_cooldown_debuff(eclipse_type: str, duration: float = 30.0) -> BuffEffect:
        """创建日月食冷却debuff"""
        if eclipse_type == "arcane":
            return BuffEffect(
                name="夜至",
                buff_type=BuffType.SPECIAL_EFFECT,
                value=0,
                duration=duration
            )
        elif eclipse_type == "nature":
            return BuffEffect(
                name="昼至",
                buff_type=BuffType.SPECIAL_EFFECT,
                value=0,
                duration=duration
            )
    

