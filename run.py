#!/usr/bin/env python3
"""
SSH公钥管理平台 - 启动脚本
"""

import os
import sys
from app import app

def main():
    # 创建必要的目录
    os.makedirs('uploads', exist_ok=True)
    os.makedirs('instance', exist_ok=True)
    
    print("=" * 60)
    print("SSH公钥管理平台")
    print("=" * 60)
    print("默认管理员账号:")
    print("  用户名: admin")
    print("  密码: admin123")
    print("=" * 60)
    print("访问地址: http://localhost:5000")
    print("=" * 60)
    
    # 启动应用
    app.run(debug=True, host='0.0.0.0', port=5000)

if __name__ == '__main__':
    main()