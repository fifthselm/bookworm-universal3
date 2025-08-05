#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
万卷书虫 3.01 启动器
安全启动脚本，包含错误处理和诊断功能
"""

import sys
import os

def check_environment():
    """检查运行环境"""
    print("🔍 检查运行环境...")
    
    # 检查Python版本
    if sys.version_info < (3, 7):
        print(f"❌ Python版本过低: {sys.version}")
        print("需要Python 3.7或更高版本")
        return False
    else:
        print(f"✅ Python版本: {sys.version}")
    
    # 检查必需的包
    required_packages = [
        'PyQt5', 'requests', 'beautifulsoup4', 
        'lxml', 'chardet', 'reportlab'
    ]
    
    missing_packages = []
    for package in required_packages:
        try:
            __import__(package.replace('-', '_').lower())
            print(f"✅ {package}")
        except ImportError:
            print(f"❌ {package} 未安装")
            missing_packages.append(package)
    
    if missing_packages:
        print(f"\n❌ 缺少依赖包: {', '.join(missing_packages)}")
        print("请运行: pip install -r requirements.txt")
        return False
    
    return True

def start_application():
    """启动应用程序"""
    try:
        print("\n🚀 启动万卷书虫 3.01...")
        
        # 导入主程序
        import main_v3
        
        # 启动GUI
        main_v3.main()
        
    except ImportError as e:
        print(f"❌ 导入错误: {str(e)}")
        print("可能存在模块依赖问题")
        return False
    except Exception as e:
        print(f"❌ 启动失败: {str(e)}")
        return False

def main():
    """主函数"""
    print("=" * 50)
    print("🐛 万卷书虫 (BookWorm Universal) v3.01")
    print("=" * 50)
    
    # 检查环境
    if not check_environment():
        print("\n❌ 环境检查失败，无法启动")
        input("按回车键退出...")
        return
    
    # 启动应用
    start_application()

if __name__ == "__main__":
    main()