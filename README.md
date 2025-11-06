# SSH公钥管理平台

一个功能完整的SSH公钥管理平台，支持用户管理、主机管理、定时任务等功能。

## 功能特性

### 🔐 用户认证与权限管理
- 用户注册登录界面
- 权限分为管理员和普通成员
- 用户注册默认为普通成员
- 管理员可以管理用户权限
- 不同用户之间数据隔离

### 🔑 SSH公钥管理
- 用户可增删查改自己的公钥
- 支持多种SSH密钥类型（RSA、ED25519、DSA、ECDSA）
- 公钥指纹自动计算和验证
- 公钥启用/禁用状态管理

### 🖥️ 主机管理
- 增删查改主机信息
- 批量导入主机（CSV格式）
- 主机状态管理（启用/禁用）
- 手动同步公钥到主机

### ⏰ 定时任务管理
- 定时同步公钥到主机
- 定时清理不在记录的公钥
- 支持cron表达式配置
- 任务执行状态监控

### 🔌 API接口
- 获取用户SSH公钥列表
- 管理员获取所有公钥
- 通过API添加公钥
- API密钥认证

### ⚙️ 系统配置
- SSH私钥配置
- 系统状态监控
- 安全配置管理

## 快速开始

### 环境要求
- Python 3.7+
- pip包管理器

### 安装步骤

1. **克隆或下载项目**
```bash
cd d:\Void_data\SSH-Manger
```

2. **安装依赖**
```bash
# 方法1: 使用安装脚本（Windows）
双击运行 install.bat

# 方法2: 手动安装
pip install -r requirements.txt
```

3. **启动应用**
```bash
# 方法1: 使用启动脚本
python run.py

# 方法2: 直接运行
python app.py
```

4. **访问应用**
打开浏览器访问：http://localhost:5000

### 默认管理员账号
- **用户名**: admin
- **密码**: admin123

## 使用指南

### 用户注册与登录
1. 普通用户可以通过注册页面自行注册
2. 注册后默认为普通成员权限
3. 管理员可以修改用户权限

### SSH公钥管理
1. 登录后进入"我的公钥"页面
2. 点击"添加公钥"上传SSH公钥
3. 支持复制粘贴公钥内容
4. 系统会自动验证公钥格式和计算指纹

### 主机管理（管理员）
1. 进入"主机管理"页面
2. 添加主机信息（名称、地址、端口、用户名）
3. 支持CSV批量导入主机
4. 配置完成后可手动同步公钥

### 定时任务配置（管理员）
1. 进入"定时任务"页面
2. 创建同步或清理任务
3. 配置cron表达式执行计划
4. 选择目标主机

### API使用
#### 获取用户公钥
```bash
GET /api/v1/users/{username}/ssh_keys
```

#### 获取所有公钥（管理员）
```bash
GET /api/v1/ssh_keys
Headers: X-API-Key: {username}
```

#### 添加公钥
```bash
POST /api/v1/ssh_keys
Headers: 
    X-API-Key: {username}
    Content-Type: application/json

Body:
{
    "name": "服务器名称",
    "public_key": "ssh-rsa AAAAB3NzaC1yc2E..."
}
```

## 文件结构

```
SSH-Manger/
├── app.py                 # 主应用文件
├── run.py                # 启动脚本
├── requirements.txt      # 依赖包列表
├── install.bat          # Windows安装脚本
├── README.md            # 项目文档
├── templates/           # HTML模板文件
│   ├── base.html        # 基础模板
│   ├── login.html       # 登录页面
│   ├── register.html    # 注册页面
│   ├── dashboard.html   # 仪表板
│   ├── ssh_keys.html    # 公钥管理
│   ├── add_ssh_key.html # 添加公钥
│   ├── hosts.html       # 主机管理
│   ├── add_host.html    # 添加主机
│   ├── import_hosts.html # 批量导入
│   ├── users.html       # 用户管理
│   ├── add_user.html    # 添加用户
│   ├── tasks.html       # 定时任务
│   ├── add_task.html    # 添加任务
│   └── config.html      # 系统配置
├── uploads/             # 文件上传目录
└── instance/            # 数据库文件目录
```

## 数据库模型

### User（用户）
- id: 用户ID
- username: 用户名
- email: 邮箱
- password: 加密密码
- is_admin: 是否管理员
- is_active: 是否活跃
- created_at: 创建时间

### SSHKey（SSH公钥）
- id: 公钥ID
- name: 公钥名称
- public_key: 公钥内容
- fingerprint: 公钥指纹
- user_id: 所属用户ID
- is_active: 是否活跃
- created_at: 创建时间

### Host（主机）
- id: 主机ID
- name: 主机名称
- hostname: 主机地址
- port: SSH端口
- username: 用户名
- is_active: 是否活跃
- last_sync: 最后同步时间
- sync_status: 同步状态

### Task（定时任务）
- id: 任务ID
- name: 任务名称
- task_type: 任务类型
- schedule: 执行计划
- hosts: 目标主机
- is_active: 是否活跃
- last_run: 最后执行时间
- last_status: 执行状态

## 安全说明

1. **密码安全**: 使用bcrypt加密存储用户密码
2. **会话管理**: 使用Flask-Login管理用户会话
3. **API认证**: API接口需要有效的API密钥
4. **数据隔离**: 普通用户只能访问自己的数据
5. **输入验证**: 所有输入都经过严格验证

## 故障排除

### 常见问题

1. **端口被占用**
   ```bash
   # 修改端口号
   python app.py --port 5001
   ```

2. **依赖安装失败**
   ```bash
   # 更新pip
   python -m pip install --upgrade pip
   
   # 重新安装
   pip install -r requirements.txt
   ```

3. **数据库错误**
   ```bash
   # 删除数据库文件重新初始化
   rm instance/ssh_manager.db
   python app.py
   ```

### 日志查看
应用运行时会在控制台输出详细日志，包括错误信息和调试信息。

## 开发说明

### 添加新功能
1. 在`app.py`中添加新的路由和业务逻辑
2. 在`templates/`目录下创建对应的HTML模板
3. 更新数据库模型（如果需要）
4. 测试功能完整性

### 数据库迁移
当前使用SQLite数据库，如需迁移到其他数据库：
1. 修改`app.py`中的数据库连接字符串
2. 重新初始化数据库
3. 导入现有数据

## 许可证

本项目采用MIT许可证。

## 技术支持

如有问题或建议，请提交Issue或联系开发团队。