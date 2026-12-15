"""
目标系统
定义木桩和其他目标的属性和行为
"""
from dataclasses import dataclass
from typing import Dict, List, Optional
from enum import Enum
import time
from src.skills.skill_base import DamageType
from src.player.buff_system import BuffManager, BuffEffect
from src.utils.logger import safe_print

class TargetType(Enum):
    """目标类型"""
    DUMMY = "dummy"           # 木桩
    HUMANOID = "humanoid"     # 人形
    BEAST = "beast"           # 野兽
    UNDEAD = "undead"         # 亡灵
    DEMON = "demon"           # 恶魔
    ELEMENTAL = "elemental"   # 元素


class ArmorType(Enum):
    """护甲类型"""
    CLOTH = "cloth"           # 布甲
    LEATHER = "leather"       # 皮甲
    MAIL = "mail"             # 锁甲
    PLATE = "plate"           # 板甲


@dataclass
class DamageRecord:
    """伤害记录"""
    timestamp: float
    damage: float
    damage_type: DamageType
    is_crit: bool
    skill_name: str = ""
    is_dot: bool = False      # 是否为持续伤害


@dataclass
class ResistanceStats:
    """抗性属性"""
    fire: int = 0
    frost: int = 0
    nature: int = 0
    shadow: int = 0
    arcane: int = 0


class Target:
    """目标基类"""
    
    def __init__(self, name: str, target_type: TargetType, level: int = 63):
        self.name = name
        self.target_type = target_type
        self.level = level
        
        # 基础属性
        self.max_health = 1000000  # 默认100万血量（木桩）
        self.health = self.max_health
        self.armor = 3700          # 默认护甲值（约30%物理减伤）
        self.armor_type = ArmorType.PLATE
        
        # 抗性
        self.resistances = ResistanceStats()
        
        # 状态
        self.is_alive = True
        self.in_combat = False
        
        # Debuff系统
        self.debuffs = BuffManager()
        
        # 伤害统计
        self.damage_taken_total = 0.0
        self.damage_records: List[DamageRecord] = []
        self.dps_window = 60.0  # DPS统计窗口（秒）
        
        # 特殊机制
        self.is_immune_to = set()  # 免疫的伤害类型
        self.damage_reduction = 0.0  # 额外伤害减免（百分比）
        
        # 易伤效果管理
        self.vulnerabilities = {}  # {damage_type: {bonus: float, end_time: float}}
        
        # 平衡debuff管理
        self.balance_debuff = None  # {bonus: float, end_time: float}
        
        # 6T3效果统计
        self.balance_debuff_stats = {
            'total_triggers': 0,  # 总触发次数
            'total_duration': 0.0,  # 总持续时间
            'damage_with_debuff': 0.0,  # 带debuff的伤害
            'damage_without_debuff': 0.0,  # 不带debuff的伤害
            'coverage_time': 0.0,  # 覆盖率时间
            'simulation_start_time': None,  # 模拟开始时间
        }
        
        # 日志回调函数（可选）
        self.log_callback = None
        
        # 设置debuff管理器的模拟开始时间
        self.debuffs.simulation_start_time = 0.0
    
    def take_damage(self, damage: float, damage_type: DamageType, 
                   is_crit: bool = False, skill_name: str = "", current_time: float = None) -> float:
        """受到伤害"""
        if not self.is_alive:
            return 0.0
        
        # 检查免疫
        if damage_type in self.is_immune_to:
            return 0.0
        
        # 计算减伤
        final_damage = self._calculate_damage_reduction(damage, damage_type)
        
        # 应用易伤效果
        final_damage = self._apply_vulnerability_damage(final_damage, damage_type)
        
        # 应用平衡debuff效果
        final_damage = self._apply_balance_debuff_damage(final_damage, damage_type, current_time, skill_name)
        
        # 应用伤害
        self.health -= final_damage
        self.damage_taken_total += final_damage
        
        # 记录伤害
        damage_record = DamageRecord(
            timestamp=current_time if current_time is not None else 0.0,
            damage=final_damage,
            damage_type=damage_type,
            is_crit=is_crit,
            skill_name=skill_name,
            is_dot="DOT" in skill_name  # 根据技能名称判断是否为DOT
        )
        self.damage_records.append(damage_record)
        
        # 清理旧记录
        self._cleanup_old_records()
        
        # 检查死亡
        if self.health <= 0:
            self.health = 0
            self.is_alive = False
        
        # 进入战斗状态
        if not self.in_combat:
            self.enter_combat()
        
        return final_damage
    
    def _calculate_damage_reduction(self, damage: float, damage_type: DamageType) -> float:
        """计算伤害减免"""
        final_damage = damage
        
        # 物理伤害护甲减免
        if damage_type == DamageType.PHYSICAL:
            # 护甲减伤公式：减伤% = 护甲 / (护甲 + 400 + 85 * 攻击者等级)
            # 假设攻击者60级
            attacker_level = 60
            armor_reduction = self.armor / (self.armor + 400 + 85 * attacker_level)
            final_damage *= (1 - armor_reduction)
        
        # 法术抗性减免
        elif damage_type in [DamageType.FIRE, DamageType.FROST, DamageType.NATURE, 
                           DamageType.SHADOW]:
            resistance = 0
            if damage_type == DamageType.FIRE:
                resistance = self.resistances.fire
            elif damage_type == DamageType.FROST:
                resistance = self.resistances.frost
            elif damage_type == DamageType.NATURE:
                resistance = self.resistances.nature
            elif damage_type == DamageType.SHADOW:
                resistance = self.resistances.shadow
            
            # 简化的抗性计算
            resistance_reduction = resistance / (resistance + 300)
            final_damage *= (1 - resistance_reduction)
        
        # 应用额外减伤
        final_damage *= (1 - self.damage_reduction)
        
        return max(0, final_damage)
    
    def apply_debuff(self, debuff: BuffEffect, current_time: float = None) -> bool:
        """应用Debuff"""
        success = self.debuffs.apply_buff(debuff, current_time)
        
        # 记录debuff获得日志
        if success:
            log_message = f"[{current_time:7.2f}s] 🎯 目标获得Debuff: {debuff.name} (持续{debuff.duration:.1f}秒)"
            safe_print(log_message)
            if self.log_callback:
                self.log_callback(log_message)
        
        return success
    
    def remove_debuff(self, debuff_name: str, current_time: float = None) -> bool:
        """移除Debuff"""
        success = self.debuffs.remove_buff(debuff_name, current_time, None)
        
        # 记录debuff失去日志
        if success:
            log_message = f"[{current_time:7.2f}s] 🎯 目标失去Debuff: {debuff_name}"
            safe_print(log_message)
            if self.log_callback:
                self.log_callback(log_message)
        
        return success
    
    def update(self, current_time: float, delta_time: float):
        """更新目标状态"""
        # 更新Debuff并处理DOT伤害
        self._process_dot_damage(current_time)
        self._update_debuffs_with_logging(current_time)
        
        # 处理脱战
        if self.in_combat:
            # 简单的脱战逻辑：5秒没有受到伤害
            if self.damage_records:
                last_damage_time = self.damage_records[-1].timestamp
                if current_time - last_damage_time > 5.0:
                    self.leave_combat()
    
    def _update_debuffs_with_logging(self, current_time: float):
        """更新debuff状态并记录消失日志"""
        expired_debuffs = []
        
        for debuff_name, debuff in self.debuffs.active_buffs.items():
            # 检查是否过期
            if current_time - debuff.applied_time >= debuff.duration:
                expired_debuffs.append(debuff_name)
                
                # 记录月火术debuff消失日志
                if "月火术" in debuff_name:
                    log_message = f"[{current_time:7.2f}s] ❌ 目标 {debuff_name} 消失"
                    safe_print(log_message)
                    if self.log_callback:
                        self.log_callback(log_message)
                
                # 记录艾露恩debuff消失日志
                if debuff_name in ["艾露恩的恩赐", "艾露恩的赐福"]:
                    log_message = f"[{current_time:7.2f}s] 🌙 目标 {debuff_name} 消失 (持续了{debuff.duration:.1f}秒)"
                    safe_print(log_message)
                    if self.log_callback:
                        self.log_callback(log_message)
        
        # 移除过期的debuff
        for debuff_name in expired_debuffs:
            self.debuffs.remove_buff(debuff_name, current_time, None)
    
    def _process_dot_damage(self, current_time: float):
        """处理DOT伤害"""
        # 创建副本以避免在迭代时修改字典
        active_buffs_copy = dict(self.debuffs.active_buffs)
        for debuff_name, debuff in active_buffs_copy.items():
            if debuff.tick_interval > 0:  # 检查是否有跳跃间隔
                # 检查是否到了DOT跳跃时间
                time_since_last_tick = current_time - debuff.last_tick
                if time_since_last_tick >= debuff.tick_interval:
                    # 造成DOT伤害（使用释放时计算好的固定伤害）
                    dot_damage = debuff.value
                    # 根据DOT类型确定伤害类型
                    if "月火" in debuff_name:
                        damage_type = DamageType.ARCANE
                    elif "虫群" in debuff_name:
                        damage_type = DamageType.NATURE
                    else:
                        damage_type = DamageType.NATURE  # 默认自然伤害
                    
                    # 应用艾露恩debuff加成到DOT伤害
                    dot_damage = self._apply_elune_debuff_damage(dot_damage, damage_type, current_time)
                    
                    self.take_damage(dot_damage, damage_type, False, debuff_name, current_time)
                    debuff.last_tick = current_time
                    
                    # 检查6T3平衡debuff触发（DOT伤害也应该触发）
                    if hasattr(debuff, 'player_ref') and debuff.player_ref:
                        player = debuff.player_ref
                        # 根据DOT名称确定技能名称
                        skill_name = None
                        if "月火" in debuff_name:
                            skill_name = "月火术"
                        elif "虫群" in debuff_name:
                            skill_name = "虫群术"
                        
                        # 尝试从target获取skill_manager
                        skill_manager = None
                        if hasattr(self, 'skill_manager'):
                            skill_manager = self.skill_manager
                        elif hasattr(player, 'skill_manager'):
                            skill_manager = player.skill_manager
                        
                        if skill_name and skill_manager:
                            # 获取技能实例并调用6T3触发检查
                            skill = skill_manager.get_skill(skill_name)
                            if skill and hasattr(skill, '_check_6t3_balance_debuff_trigger'):
                                skill._check_6t3_balance_debuff_trigger(player, self, current_time, skill_name)
                    
                    # 记录DOT伤害日志
                    log_message = f"[{current_time:7.2f}s] 🔥 {debuff_name} 跳跃伤害: {dot_damage:.0f}"
                    safe_print(log_message)
                    
                    # 使用回调函数写入日志文件
                    if self.log_callback:
                        self.log_callback(log_message)
                    
                    # 通知策略管理器DOT伤害（如果有玩家引用）
                    if hasattr(debuff, 'player_ref') and debuff.player_ref:
                        player = debuff.player_ref
                        if hasattr(player, 'strategy_manager'):
                            # 创建DOT伤害结果
                            dot_result = {
                                "damage": dot_damage,
                                "is_crit": False,  # DOT不会暴击
                                "is_dot": True
                            }
                            # 使用DOT名称作为技能名称统计
                            fake_skill = type('', (), {'name': debuff_name})()
                            player.strategy_manager.on_skill_finish(fake_skill, dot_result, current_time)
                    
                    # 检查万物平衡天赋触发（月火和虫群都可以触发）
                    if debuff_name in ["月火", "虫群"] and hasattr(debuff, 'player_ref'):
                        self._check_balance_of_all_things_trigger(debuff.player_ref, current_time, debuff_name)
    
    def _check_balance_of_all_things_trigger(self, player, current_time: float, debuff_name: str = "月火"):
        """检查万物平衡天赋触发"""
        if not hasattr(player, 'talent_manager') or not player.talent_manager:
            return
            
        balance_talent = player.talent_manager.get_talent("万物平衡")
        if not balance_talent or balance_talent.current_rank == 0:
            return
            
        # 计算触发几率（每级6%，满级30%）
        trigger_chance = balance_talent.get_trigger_chance()
        
        import random
        balance_roll = random.random() * 100
        log_message = f"[{current_time:7.2f}s] 🎲 万物平衡触发检查: {balance_roll:.1f} vs {trigger_chance:.1f}%"
        safe_print(log_message)
        if hasattr(player, 'strategy_manager') and hasattr(player.strategy_manager, '_write_log'):
            player.strategy_manager._write_log(log_message)
        if balance_roll < trigger_chance:
            from src.player.buff_system import CommonBuffs
            
            if debuff_name == "月火":
                # 月火触发"自然恩赐"buff（愤怒术消耗）
                buff = CommonBuffs.create_balance_of_all_things_buff(stacks=1, duration=30.0)
                buff.name = "自然恩赐"  # 月火触发自然恩赐
                success = player.buffs.apply_buff(buff, current_time)
                if success:
                    current_stacks = player.buffs.get_buff_stacks("自然恩赐")
                    log_message = f"[{current_time:7.2f}s] 🌙 月火触发万物平衡 - 获得1层自然恩赐 (当前{current_stacks}层, 触发率{trigger_chance}%)"
                    safe_print(log_message)
                    if self.log_callback:
                        self.log_callback(log_message)
                        
            elif debuff_name == "虫群":
                # 虫群触发"万物平衡"buff（星火术消耗）
                buff = CommonBuffs.create_balance_of_all_things_buff(stacks=1, duration=30.0)
                buff.name = "万物平衡"  # 虫群触发万物平衡
                success = player.buffs.apply_buff(buff, current_time)
                if success:
                    current_stacks = player.buffs.get_buff_stacks("万物平衡")
                    log_message = f"[{current_time:7.2f}s] 🦗 虫群触发万物平衡 - 获得1层万物平衡 (当前{current_stacks}层, 触发率{trigger_chance}%)"
                    safe_print(log_message)
                    if self.log_callback:
                        self.log_callback(log_message)
    
    def enter_combat(self):
        """进入战斗"""
        self.in_combat = True
        # 设置debuff管理器的模拟开始时间
        import time
        self.debuffs.simulation_start_time = 0.0  # 模拟开始时间
    
    def leave_combat(self):
        """离开战斗"""
        self.in_combat = False
    
    def reset(self):
        """重置目标状态"""
        self.health = self.max_health
        self.is_alive = True
        self.damage_taken_total = 0.0
        self.damage_records.clear()
        self.debuffs.clear_all_buffs()
        self.in_combat = False
    
    def _cleanup_old_records(self):
        """清理过期的伤害记录"""
        current_time = 0.0  # 使用模拟时间
        cutoff_time = current_time - self.dps_window
        
        # 移除超出统计窗口的记录
        self.damage_records = [
            record for record in self.damage_records 
            if record.timestamp > cutoff_time
        ]
    
    def get_dps(self, window_seconds: float = None) -> float:
        """计算DPS"""
        if window_seconds is None:
            window_seconds = self.dps_window
        
        current_time = 0.0  # 使用模拟时间
        cutoff_time = current_time - window_seconds
        
        # 获取时间窗口内的伤害
        window_damage = sum(
            record.damage for record in self.damage_records 
            if record.timestamp > cutoff_time
        )
        
        # 计算实际时间跨度
        if self.damage_records:
            window_records = [
                record for record in self.damage_records 
                if record.timestamp > cutoff_time
            ]
            if window_records:
                actual_time = current_time - window_records[0].timestamp
                if actual_time > 0:
                    return window_damage / actual_time
        
        return 0.0
    
    def get_damage_breakdown(self) -> Dict[str, Dict]:
        """获取伤害分解统计"""
        breakdown = {}
        
        for record in self.damage_records:
            skill_name = record.skill_name or "普通攻击"
            
            if skill_name not in breakdown:
                breakdown[skill_name] = {
                    "总伤害": 0.0,
                    "次数": 0,
                    "暴击次数": 0,
                    "平均伤害": 0.0,
                    "暴击率": 0.0,
                    "伤害类型": record.damage_type.value
                }
            
            stats = breakdown[skill_name]
            stats["总伤害"] += record.damage
            stats["次数"] += 1
            
            if record.is_crit:
                stats["暴击次数"] += 1
        
        # 计算平均值和百分比
        for skill_name, stats in breakdown.items():
            if stats["次数"] > 0:
                stats["平均伤害"] = stats["总伤害"] / stats["次数"]
                stats["暴击率"] = (stats["暴击次数"] / stats["次数"]) * 100
        
        return breakdown
    
    def get_health_percentage(self) -> float:
        """获取生命值百分比"""
        return (self.health / self.max_health) * 100
    
    def get_target_summary(self) -> Dict:
        """获取目标状态摘要"""
        return {
            "基本信息": {
                "名称": self.name,
                "类型": self.target_type.value,
                "等级": self.level,
                "生命值": f"{int(self.health):,}/{int(self.max_health):,}",
                "生命百分比": f"{self.get_health_percentage():.1f}%",
                "护甲": self.armor,
                "战斗状态": "战斗中" if self.in_combat else "非战斗"
            },
            "伤害统计": {
                "总伤害": f"{int(self.damage_taken_total):,}",
                "当前DPS": f"{self.get_dps():.1f}",
                "伤害记录数": len(self.damage_records)
            },
            "当前Debuff": self.debuffs.get_active_buffs_summary()
        }
    
    def get_debuff_uptime_stats(self, simulation_end_time: float = None) -> Dict[str, Dict]:
        """获取debuff存在时间统计"""
        return self.debuffs.get_buff_uptime_stats(simulation_end_time)
    
    def _apply_balance_debuff_damage(self, damage: float, damage_type: DamageType, current_time: float = None, skill_name: str = "") -> float:
        """应用平衡debuff效果到伤害"""
        original_damage = damage
        
        # 应用6T3平衡debuff
        if self.balance_debuff:
            # 检查平衡debuff是否还在持续
            # 如果没有提供current_time，使用系统时间作为fallback
            check_time = current_time if current_time is not None else 0.0
            if self.balance_debuff['end_time'] > check_time:
                # 平衡debuff只对自然和奥术伤害生效
                if damage_type in [DamageType.NATURE, DamageType.ARCANE]:
                    bonus = self.balance_debuff['bonus']
                    damage *= (1.0 + bonus)
                    
                    # 记录伤害统计
                    self.balance_debuff_stats['damage_with_debuff'] += damage
                    self.balance_debuff_stats['damage_without_debuff'] += original_damage
                else:
                    # 记录非自然/奥术伤害（不受debuff影响）
                    self.balance_debuff_stats['damage_without_debuff'] += damage
            else:
                # 平衡debuff已过期，移除
                self.balance_debuff = None
                # 记录无debuff时的伤害
                self.balance_debuff_stats['damage_without_debuff'] += damage
        else:
            # 记录无debuff时的伤害
            self.balance_debuff_stats['damage_without_debuff'] += damage
        
        # 应用艾露恩debuff效果
        damage = self._apply_elune_debuff_damage(damage, damage_type, current_time, skill_name)
        
        return damage
    
    def _apply_elune_debuff_damage(self, damage: float, damage_type: DamageType, current_time: float = None, skill_name: str = "") -> float:
        """应用艾露恩debuff效果到伤害"""
        # 查找艾露恩debuff
        for debuff_name, debuff in self.debuffs.active_buffs.items():
            if debuff_name in ["艾露恩的恩赐", "艾露恩的赐福"]:
                # 检查debuff是否还在持续
                check_time = current_time if current_time is not None else 0.0
                if debuff.applied_time is not None and check_time - debuff.applied_time < debuff.duration:
                    # 根据debuff类型和伤害类型匹配
                    if (debuff_name == "艾露恩的恩赐" and damage_type == DamageType.ARCANE) or \
                       (debuff_name == "艾露恩的赐福" and damage_type == DamageType.NATURE):
                        
                        bonus = debuff.value
                        damage *= (1.0 + bonus)
                        
                        # 记录日志
                        from src.utils.logger import safe_print
                        log_message = f"[{check_time:7.2f}s] 🌙 {debuff_name}生效: {damage_type.value}伤害+{bonus*100:.0f}%"
                        safe_print(log_message)
                        if self.log_callback:
                            self.log_callback(log_message)
        
        return damage
    
    def apply_vulnerability(self, damage_type: str, bonus: float, duration: float, current_time: float):
        """应用易伤效果"""
        # 将伤害类型字符串转换为DamageType枚举
        damage_type_enum = None
        if damage_type == "自然":
            damage_type_enum = DamageType.NATURE
        elif damage_type == "奥术":
            damage_type_enum = DamageType.ARCANE
        elif damage_type == "火焰":
            damage_type_enum = DamageType.FIRE
        elif damage_type == "冰霜":
            damage_type_enum = DamageType.FROST
        elif damage_type == "暗影":
            damage_type_enum = DamageType.SHADOW
        
        if damage_type_enum is not None:
            self.vulnerabilities[damage_type_enum] = {
                'bonus': bonus,
                'end_time': current_time + duration
            }
    
    def _apply_vulnerability_damage(self, damage: float, damage_type: DamageType) -> float:
        """应用易伤效果到伤害"""
        if damage_type in self.vulnerabilities:
            vulnerability = self.vulnerabilities[damage_type]
            # 检查易伤效果是否还在持续
            if vulnerability['end_time'] > 0.0:  # 使用模拟时间
                bonus = vulnerability['bonus']
                damage *= (1.0 + bonus)
                return damage
            else:
                # 易伤效果已过期，移除
                del self.vulnerabilities[damage_type]
        
        return damage
    
    def _cleanup_vulnerabilities(self, current_time: float):
        """清理过期的易伤效果"""
        expired_vulnerabilities = []
        for damage_type, vulnerability in self.vulnerabilities.items():
            if vulnerability['end_time'] <= current_time:
                expired_vulnerabilities.append(damage_type)
        
        for damage_type in expired_vulnerabilities:
            del self.vulnerabilities[damage_type]
    
    def apply_balance_debuff(self, bonus: float, duration: float, current_time: float):
        """应用平衡debuff效果"""
        self.balance_debuff = {
            'bonus': bonus,
            'end_time': current_time + duration
        }
        
        # 同时通过debuff系统管理，以便统计
        from src.player.buff_system import BuffEffect, BuffType
        balance_debuff_effect = BuffEffect(
            name="平衡",
            buff_type=BuffType.SPECIAL_EFFECT,
            value=bonus,
            duration=duration
        )
        self.debuffs.apply_buff(balance_debuff_effect, current_time)
        
        # 记录统计信息
        self.balance_debuff_stats['total_triggers'] += 1
        self.balance_debuff_stats['total_duration'] += duration
        
        # 如果这是第一次触发，记录模拟开始时间
        if self.balance_debuff_stats['simulation_start_time'] is None:
            self.balance_debuff_stats['simulation_start_time'] = current_time
    
    def apply_elune_debuff(self, debuff_name: str, damage_bonus: float, damage_type: str, 
                          duration: float, current_time: float, has_extra_trigger: bool = False):
        """应用艾露恩debuff效果"""
        from src.player.buff_system import BuffEffect, BuffType
        from src.utils.logger import safe_print
        
        # 创建艾露恩debuff效果
        elune_debuff = BuffEffect(
            name=debuff_name,
            buff_type=BuffType.SPECIAL_EFFECT,
            value=damage_bonus,
            duration=duration
        )
        
        # 添加额外属性来跟踪艾露恩debuff的特殊效果
        elune_debuff.damage_type = damage_type
        elune_debuff.has_extra_trigger = has_extra_trigger
        elune_debuff.extra_trigger_used = False  # 标记是否已经触发过额外效果
        
        # 应用debuff
        success = self.debuffs.apply_buff(elune_debuff, current_time)
        
        if success:
            # 记录日志
            log_message = f"[{current_time:7.2f}s] 🌙 目标获得{debuff_name} - {damage_type}伤害+{damage_bonus*100:.0f}% (持续{duration}秒)"
            safe_print(log_message)
            if self.log_callback:
                self.log_callback(log_message)
        
        return success
    
        
    
    def get_balance_debuff_coverage_stats(self, simulation_end_time: float = None):
        """获取6T3平衡debuff覆盖率统计"""
        if simulation_end_time is None:
            raise ValueError("simulation_end_time must be provided in simulation mode")
        
        if self.balance_debuff_stats['simulation_start_time'] is None:
            return {
                'total_triggers': 0,
                'coverage_percentage': 0.0,
                'damage_bonus_percentage': 0.0,
                'average_uptime_per_trigger': 0.0
            }
        
        total_simulation_time = simulation_end_time - self.balance_debuff_stats['simulation_start_time']
        coverage_percentage = (self.balance_debuff_stats['total_duration'] / total_simulation_time) * 100 if total_simulation_time > 0 else 0.0
        
        # 计算伤害加成百分比
        total_damage = self.balance_debuff_stats['damage_with_debuff'] + self.balance_debuff_stats['damage_without_debuff']
        damage_bonus_percentage = 0.0
        if total_damage > 0:
            # 正确的伤害加成计算：加成伤害 = 有debuff时的伤害 - 无debuff时的伤害
            bonus_damage = self.balance_debuff_stats['damage_with_debuff'] - self.balance_debuff_stats['damage_without_debuff']
            damage_bonus_percentage = (bonus_damage / self.balance_debuff_stats['damage_without_debuff']) * 100 if self.balance_debuff_stats['damage_without_debuff'] > 0 else 0.0
        
        # 计算平均每次触发的持续时间
        average_uptime_per_trigger = self.balance_debuff_stats['total_duration'] / max(1, self.balance_debuff_stats['total_triggers'])
        
        return {
            'total_triggers': self.balance_debuff_stats['total_triggers'],
            'total_duration': self.balance_debuff_stats['total_duration'],
            'coverage_percentage': coverage_percentage,
            'damage_bonus_percentage': damage_bonus_percentage,
            'average_uptime_per_trigger': average_uptime_per_trigger,
            'damage_with_debuff': self.balance_debuff_stats['damage_with_debuff'],
            'damage_without_debuff': self.balance_debuff_stats['damage_without_debuff']
        }


class TrainingDummy(Target):
    """训练木桩"""
    
    def __init__(self, level: int = 63):
        super().__init__("训练木桩", TargetType.DUMMY, level)
        
        # 木桩特性：无限生命值，不会死亡
        self.max_health = float('inf')
        self.health = self.max_health
        self.is_alive = True
        
        # 根据等级调整护甲值
        if level == 60:
            self.armor = 3700
        elif level == 63:
            self.armor = 4691  # Boss级护甲
        else:
            self.armor = 3700 + (level - 60) * 200
    
    def take_damage(self, damage: float, damage_type: DamageType, 
                   is_crit: bool = False, skill_name: str = "", current_time: float = None) -> float:
        """木桩受到伤害（不会死亡）"""
        if damage_type in self.is_immune_to:
            return 0.0
        
        # 计算减伤
        final_damage = self._calculate_damage_reduction(damage, damage_type)
        
        # 应用平衡debuff效果
        final_damage = self._apply_balance_debuff_damage(final_damage, damage_type, current_time, skill_name)
        
        # 只统计伤害，不减少生命值
        self.damage_taken_total += final_damage
        
        # 记录伤害
        damage_record = DamageRecord(
            timestamp=current_time if current_time is not None else 0.0,
            damage=final_damage,
            damage_type=damage_type,
            is_crit=is_crit,
            skill_name=skill_name,
            is_dot="DOT" in skill_name  # 根据技能名称判断是否为DOT
        )
        self.damage_records.append(damage_record)
        
        # 清理旧记录
        self._cleanup_old_records()
        
        # 进入战斗状态
        if not self.in_combat:
            self.enter_combat()
        
        return final_damage


