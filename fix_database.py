#!/usr/bin/env python3
"""
修复数据库结构 - 添加host表的group字段
"""

import os
import sqlite3
from app import app, db

def fix_database():
    """修复数据库结构"""
    
    with app.app_context():
        # 获取数据库文件路径
        db_path = app.config['SQLALCHEMY_DATABASE_URI'].replace('sqlite:///', '')
        
        print(f"数据库文件: {db_path}")
        
        # 检查数据库文件是否存在
        if not os.path.exists(db_path):
            print("数据库文件不存在，创建新数据库...")
            db.create_all()
            print("✓ 新数据库创建完成")
            return
        
        # 连接到SQLite数据库
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 检查host表是否存在group列
        cursor.execute("PRAGMA table_info(host)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'group' in columns:
            print("✓ host表已包含group字段")
            conn.close()
            return
        
        print("检测到host表缺少group字段，开始修复...")
        
        # 备份现有数据
        print("正在备份host表数据...")
        cursor.execute("SELECT * FROM host")
        host_data = cursor.fetchall()
        
        # 获取列名
        cursor.execute("PRAGMA table_info(host)")
        column_info = cursor.fetchall()
        column_names = [info[1] for info in column_info]
        
        print(f"备份了 {len(host_data)} 条主机记录")
        
        # 删除现有host表
        print("删除现有host表...")
        cursor.execute("DROP TABLE IF EXISTS host")
        
        # 重新创建所有表（使用新的模型定义）
        print("重新创建数据库表...")
        db.create_all()
        
        # 恢复数据
        print("恢复主机数据...")
        
        # 重新连接以使用新的表结构
        conn.close()
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 插入数据
        for row in host_data:
            # 构建插入语句
            placeholders = ', '.join(['?'] * (len(column_names) + 1))  # 增加group字段
            columns_with_group = column_names + ['group']
            
            # 构建值列表，为group字段添加默认值
            values = list(row) + ['default']
            
            insert_sql = f"INSERT INTO host ({', '.join(columns_with_group)}) VALUES ({placeholders})"
            cursor.execute(insert_sql, values)
        
        conn.commit()
        conn.close()
        
        print("✓ 数据库修复完成")
        
        # 验证修复结果
        with app.app_context():
            from app import Host
            hosts_count = Host.query.count()
            print(f"✓ 验证: 数据库中有 {hosts_count} 台主机")
            
            # 检查group字段
            host = Host.query.first()
            if host and hasattr(host, 'group'):
                print("✓ 验证: group字段已成功添加")
            else:
                print("✗ 验证失败: group字段未正确添加")

if __name__ == '__main__':
    print("开始修复数据库结构...")
    print("=" * 50)
    
    try:
        fix_database()
        print("=" * 50)
        print("数据库修复成功！")
    except Exception as e:
        print(f"✗ 修复过程中出错: {e}")
        print("=" * 50)
        print("修复失败，请检查错误信息")
        
    print("\n注意：如果问题仍然存在，请尝试删除数据库文件后重新启动应用。")
    print("数据库文件位置: instance/ssh_manager.db")