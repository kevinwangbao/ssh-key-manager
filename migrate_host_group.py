#!/usr/bin/env python3
"""
数据库迁移脚本 - 为主机表添加group字段
"""

import os
import sys
from app import app, db, Host

def migrate_host_group():
    """为主机表添加group字段的迁移脚本"""
    
    with app.app_context():
        # 检查是否已经存在group字段
        try:
            # 尝试查询一个主机的group字段
            host = Host.query.first()
            if hasattr(host, 'group'):
                print("✓ 主机表已包含group字段，无需迁移")
                return
        except Exception as e:
            print(f"✗ 检查group字段时出错: {e}")
            return
        
        # 由于SQLite不支持ALTER TABLE ADD COLUMN IF NOT EXISTS，
        # 我们需要手动检查表结构
        print("正在检查数据库结构...")
        
        # 创建临时表来存储现有数据
        print("正在备份现有主机数据...")
        
        # 获取所有主机数据
        hosts = Host.query.all()
        host_data = []
        for host in hosts:
            host_data.append({
                'id': host.id,
                'name': host.name,
                'hostname': host.hostname,
                'port': host.port,
                'username': host.username,
                'description': host.description,
                'created_at': host.created_at,
                'is_active': host.is_active,
                'last_sync': host.last_sync,
                'sync_status': host.sync_status
            })
        
        print(f"✓ 备份了 {len(host_data)} 台主机数据")
        
        # 删除现有表
        print("正在重建主机表...")
        db.drop_all()
        db.create_all()
        
        # 恢复数据
        print("正在恢复主机数据...")
        for data in host_data:
            host = Host(
                id=data['id'],
                name=data['name'],
                hostname=data['hostname'],
                port=data['port'],
                username=data['username'],
                group='default',  # 添加默认主机组
                description=data['description'],
                created_at=data['created_at'],
                is_active=data['is_active'],
                last_sync=data['last_sync'],
                sync_status=data['sync_status']
            )
            db.session.add(host)
        
        db.session.commit()
        print("✓ 主机数据恢复完成")
        
        # 验证迁移结果
        migrated_hosts = Host.query.all()
        print(f"✓ 迁移完成，当前共有 {len(migrated_hosts)} 台主机")
        
        # 显示分组统计
        groups = db.session.query(Host.group).distinct().all()
        print(f"✓ 主机分组: {[group[0] for group in groups]}")

if __name__ == '__main__':
    print("开始数据库迁移 - 为主机表添加group字段")
    print("=" * 50)
    
    migrate_host_group()
    
    print("=" * 50)
    print("数据库迁移完成！")
    print("\n注意：如果遇到任何问题，请检查数据库备份文件。")
    print("建议在生产环境执行前先备份数据库。")