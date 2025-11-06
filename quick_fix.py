#!/usr/bin/env python3
"""
快速修复数据库结构问题
"""

import os
import sqlite3

def quick_fix():
    """快速修复数据库结构"""
    
    db_path = 'instance/ssh_manager.db'
    
    if not os.path.exists(db_path):
        print("数据库文件不存在，将创建新数据库")
        return
    
    # 连接到SQLite数据库
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 检查host表是否存在group列
    cursor.execute("PRAGMA table_info(host)")
    columns = [column[1] for column in cursor.fetchall()]
    
    if 'group' in columns:
        print("✓ host表已包含group字段，无需修复")
        conn.close()
        return
    
    print("检测到host表缺少group字段，开始修复...")
    
    # 使用ALTER TABLE添加group列
    try:
        cursor.execute("ALTER TABLE host ADD COLUMN group VARCHAR(100) DEFAULT 'default'")
        conn.commit()
        print("✓ 成功添加group字段到host表")
    except Exception as e:
        print(f"✗ 添加group字段失败: {e}")
        print("尝试使用备份重建方法...")
        
        # 备份并重建表
        backup_and_rebuild(conn, cursor)
    
    conn.close()

def backup_and_rebuild(conn, cursor):
    """备份数据并重建表"""
    
    # 备份现有数据
    print("正在备份host表数据...")
    cursor.execute("SELECT * FROM host")
    host_data = cursor.fetchall()
    
    # 获取列信息
    cursor.execute("PRAGMA table_info(host)")
    column_info = cursor.fetchall()
    column_names = [info[1] for info in column_info]
    
    print(f"备份了 {len(host_data)} 条记录")
    
    # 创建临时表
    cursor.execute("CREATE TABLE host_backup AS SELECT * FROM host")
    
    # 删除原表
    cursor.execute("DROP TABLE host")
    
    # 重新创建表（使用新的模型定义）
    from app import app, db
    with app.app_context():
        db.create_all()
    
    # 从备份表恢复数据
    print("恢复数据到新表...")
    
    for row in host_data:
        # 构建插入语句
        placeholders = ', '.join(['?'] * len(column_names))
        insert_sql = f"INSERT INTO host ({', '.join(column_names)}) VALUES ({placeholders})"
        
        # 执行插入
        cursor.execute(insert_sql, row)
    
    # 删除备份表
    cursor.execute("DROP TABLE host_backup")
    
    conn.commit()
    print("✓ 表结构重建完成")

if __name__ == '__main__':
    print("开始快速修复数据库...")
    print("=" * 50)
    
    try:
        quick_fix()
        print("=" * 50)
        print("数据库修复完成！")
        print("\n现在可以正常启动SSH公钥管理平台了。")
    except Exception as e:
        print(f"✗ 修复过程中出错: {e}")
        print("=" * 50)
        print("修复失败，请尝试删除数据库文件后重新启动")
        print("数据库文件位置: instance/ssh_manager.db")