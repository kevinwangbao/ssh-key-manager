#!/usr/bin/env python3
"""
重建数据库表结构
"""

import os
from app import app, db

def rebuild_database():
    """重建数据库表结构"""
    
    with app.app_context():
        # 删除数据库文件
        db_path = 'instance/ssh_manager.db'
        if os.path.exists(db_path):
            print("删除现有数据库文件...")
            os.remove(db_path)
            print("✓ 数据库文件已删除")
        
        # 创建新的数据库
        print("创建新的数据库表结构...")
        db.create_all()
        print("✓ 数据库表结构创建完成")
        
        # 验证创建结果
        from app import Host
        print("✓ 数据库重建完成，现在可以正常启动应用")

if __name__ == '__main__':
    print("开始重建数据库...")
    print("=" * 50)
    
    try:
        rebuild_database()
        print("=" * 50)
        print("数据库重建成功！")
        print("\n现在可以正常启动SSH公钥管理平台了。")
    except Exception as e:
        print(f"✗ 重建过程中出错: {e}")
        print("=" * 50)
        print("重建失败，请检查错误信息")