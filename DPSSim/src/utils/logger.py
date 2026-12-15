"""
全局日志管理模块
提供统一的打印函数，支持静默模式控制
"""

# 全局静默模式变量
_GLOBAL_QUIET_MODE = False

def safe_print(*args, **kwargs):
    """安全的打印函数，会检查全局静默模式"""
    if not _GLOBAL_QUIET_MODE:
        print(*args, **kwargs)

def set_global_quiet_mode(quiet: bool):
    """设置全局静默模式"""
    global _GLOBAL_QUIET_MODE
    _GLOBAL_QUIET_MODE = quiet

def get_global_quiet_mode() -> bool:
    """获取当前全局静默模式状态"""
    return _GLOBAL_QUIET_MODE
