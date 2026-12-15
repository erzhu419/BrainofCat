#!/usr/bin/env python3
"""
WoW 1.12 DPS模拟器启动脚本
"""
import sys
import os

# 添加项目根目录到Python路径
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

# 导入并运行主程序
from src.main import main

if __name__ == "__main__":
    main()

