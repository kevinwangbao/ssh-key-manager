#!/usr/bin/env python3
"""
SSH公钥管理平台 - 完整版本
支持用户管理、主机管理、定时任务等功能
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from datetime import datetime, timedelta
import os
import re
import json
import paramiko
from threading import Thread
import schedule
import time
from werkzeug.utils import secure_filename
import csv
import io

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-this-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ssh_manager.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

# 用户模型
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    ssh_keys = db.relationship('SSHKey', backref='owner', lazy=True)
    tasks = db.relationship('Task', backref='creator', lazy=True)

# SSH公钥模型
class SSHKey(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    public_key = db.Column(db.Text, nullable=False)
    fingerprint = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    is_active = db.Column(db.Boolean, default=True)

# 主机模型
class Host(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    hostname = db.Column(db.String(200), nullable=False)
    port = db.Column(db.Integer, default=22)
    username = db.Column(db.String(100), nullable=False)
    group = db.Column(db.String(100), default='default')  # 主机组标识
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    last_sync = db.Column(db.DateTime)
    sync_status = db.Column(db.String(20), default='pending')  # pending, success, failed

# 定时任务模型
class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    task_type = db.Column(db.String(20), nullable=False)  # sync_keys, cleanup_keys
    schedule = db.Column(db.String(50), nullable=False)  # cron表达式
    hosts = db.Column(db.Text)  # JSON格式的主机ID列表
    is_active = db.Column(db.Boolean, default=True)
    last_run = db.Column(db.DateTime)
    last_status = db.Column(db.String(20), default='pending')
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# 系统配置模型
class Config(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)
    description = db.Column(db.Text)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def validate_ssh_key(public_key):
    """验证SSH公钥格式"""
    patterns = [
        r'ssh-rsa AAAA[0-9A-Za-z+/]+[=]{0,3}( [^@]+@[^@]+)?',
        r'ssh-ed25519 AAAA[0-9A-Za-z+/]+[=]{0,3}( [^@]+@[^@]+)?',
        r'ssh-dss AAAA[0-9A-Za-z+/]+[=]{0,3}( [^@]+@[^@]+)?',
        r'ecdsa-sha2-nistp256 AAAA[0-9A-Za-z+/]+[=]{0,3}( [^@]+@[^@]+)?',
        r'ecdsa-sha2-nistp384 AAAA[0-9A-Za-z+/]+[=]{0,3}( [^@]+@[^@]+)?',
        r'ecdsa-sha2-nistp521 AAAA[0-9A-Za-z+/]+[=]{0,3}( [^@]+@[^@]+)?'
    ]
    
    for pattern in patterns:
        if re.match(pattern, public_key.strip()):
            return True
    return False

def calculate_fingerprint(public_key):
    """计算SSH公钥指纹"""
    import hashlib
    import base64
    
    parts = public_key.strip().split()
    if len(parts) < 2:
        return None
    
    key_data = parts[1]
    try:
        decoded_key = base64.b64decode(key_data)
        md5_hash = hashlib.md5(decoded_key).hexdigest()
        return ':'.join([md5_hash[i:i+2] for i in range(0, len(md5_hash), 2)])
    except:
        return None

def get_ssh_private_key():
    """获取SSH私钥配置"""
    config = Config.query.filter_by(key='ssh_private_key').first()
    return config.value if config else None

def sync_keys_to_host(host_id):
    """同步公钥到指定主机"""
    try:
        host = Host.query.get(host_id)
        if not host or not host.is_active:
            return False, "主机不存在或已禁用"
        
        # 获取所有活跃的公钥
        active_keys = SSHKey.query.filter_by(is_active=True).all()
        
        # 构建authorized_keys内容
        keys_content = ""
        for key in active_keys:
            keys_content += f"{key.public_key}\n"
        
        # 使用paramiko连接主机
        private_key = get_ssh_private_key()
        if not private_key:
            return False, "未配置SSH私钥"
        
        # 创建SSH客户端
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
        # 从字符串加载私钥
        private_key_obj = paramiko.RSAKey.from_private_key(io.StringIO(private_key))
        
        ssh.connect(host.hostname, port=host.port, username=host.username, pkey=private_key_obj)
        
        # 上传公钥到authorized_keys文件
        sftp = ssh.open_sftp()
        
        # 创建.ssh目录（如果不存在）
        try:
            sftp.stat('.ssh')
        except:
            sftp.mkdir('.ssh', 0o700)
        
        # 写入authorized_keys文件
        with sftp.file('.ssh/authorized_keys', 'w') as f:
            f.write(keys_content)
        
        # 设置正确的权限
        sftp.chmod('.ssh/authorized_keys', 0o600)
        
        sftp.close()
        ssh.close()
        
        # 更新主机同步状态
        host.last_sync = datetime.utcnow()
        host.sync_status = 'success'
        db.session.commit()
        
        return True, "同步成功"
    except Exception as e:
        if host:
            host.sync_status = 'failed'
            db.session.commit()
        return False, f"同步失败: {str(e)}"

def cleanup_host_keys(host_id):
    """清理主机上不在记录的公钥"""
    try:
        host = Host.query.get(host_id)
        if not host or not host.is_active:
            return False, "主机不存在或已禁用"
        
        # 获取所有活跃的公钥指纹
        active_fingerprints = set(key.fingerprint for key in SSHKey.query.filter_by(is_active=True).all())
        
        private_key = get_ssh_private_key()
        if not private_key:
            return False, "未配置SSH私钥"
        
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        private_key_obj = paramiko.RSAKey.from_private_key(io.StringIO(private_key))
        
        ssh.connect(host.hostname, port=host.port, username=host.username, pkey=private_key_obj)
        
        sftp = ssh.open_sftp()
        
        try:
            # 读取现有的authorized_keys文件
            with sftp.file('.ssh/authorized_keys', 'r') as f:
                existing_keys = f.read().split('\n')
        except:
            existing_keys = []
        
        # 过滤出有效的公钥
        valid_keys = []
        for key_line in existing_keys:
            if key_line.strip() and validate_ssh_key(key_line):
                fingerprint = calculate_fingerprint(key_line)
                if fingerprint and fingerprint in active_fingerprints:
                    valid_keys.append(key_line)
        
        # 写入清理后的公钥
        with sftp.file('.ssh/authorized_keys', 'w') as f:
            f.write('\n'.join(valid_keys) + '\n')
        
        sftp.chmod('.ssh/authorized_keys', 0o600)
        sftp.close()
        ssh.close()
        
        return True, "清理成功"
    except Exception as e:
        return False, f"清理失败: {str(e)}"

def run_scheduled_tasks():
    """运行定时任务"""
    with app.app_context():
        tasks = Task.query.filter_by(is_active=True).all()
        
        for task in tasks:
            try:
                hosts = json.loads(task.hosts) if task.hosts else []
                
                for host_id in hosts:
                    if task.task_type == 'sync_keys':
                        success, message = sync_keys_to_host(host_id)
                    elif task.task_type == 'cleanup_keys':
                        success, message = cleanup_host_keys(host_id)
                    else:
                        continue
                    
                    task.last_run = datetime.utcnow()
                    task.last_status = 'success' if success else 'failed'
                    db.session.commit()
                    
            except Exception as e:
                task.last_status = 'failed'
                db.session.commit()

# 启动定时任务线程
def start_scheduler():
    def scheduler_loop():
        while True:
            schedule.run_pending()
            time.sleep(60)  # 每分钟检查一次
    
    # 设置定时任务
    schedule.every(5).minutes.do(run_scheduled_tasks)
    
    # 启动调度器线程
    thread = Thread(target=scheduler_loop, daemon=True)
    thread.start()

# 路由定义
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if password != confirm_password:
            flash('密码不匹配', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('邮箱已存在', 'danger')
            return render_template('register.html')
        
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(username=username, email=email, password=hashed_password)
        db.session.add(user)
        db.session.commit()
        
        flash('注册成功，请登录', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username, is_active=True).first()
        
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('用户名或密码错误', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    # 统计信息
    total_users = User.query.count()
    total_keys = SSHKey.query.count()
    total_hosts = Host.query.count()
    active_tasks = Task.query.filter_by(is_active=True).count()
    
    # 最近活动
    recent_keys = SSHKey.query.order_by(SSHKey.created_at.desc()).limit(5).all()
    recent_hosts = Host.query.order_by(Host.created_at.desc()).limit(5).all()
    
    if current_user.is_admin:
        ssh_keys = SSHKey.query.all()
        users = User.query.all()
        hosts = Host.query.all()
    else:
        ssh_keys = SSHKey.query.filter_by(user_id=current_user.id).all()
        users = [current_user]
        hosts = Host.query.filter_by(is_active=True).all()
    
    return render_template('dashboard.html', 
                         ssh_keys=ssh_keys, 
                         users=users,
                         hosts=hosts,
                         total_users=total_users,
                         total_keys=total_keys,
                         total_hosts=total_hosts,
                         active_tasks=active_tasks,
                         recent_keys=recent_keys,
                         recent_hosts=recent_hosts)

# SSH公钥管理路由
@app.route('/ssh_keys')
@login_required
def ssh_keys():
    if current_user.is_admin:
        keys = SSHKey.query.all()
    else:
        keys = SSHKey.query.filter_by(user_id=current_user.id).all()
    
    return render_template('ssh_keys.html', ssh_keys=keys)

@app.route('/ssh_keys/add', methods=['GET', 'POST'])
@login_required
def add_ssh_key():
    if request.method == 'POST':
        name = request.form.get('name')
        public_key = request.form.get('public_key')
        
        if not validate_ssh_key(public_key):
            flash('无效的SSH公钥格式', 'danger')
            return render_template('add_ssh_key.html')
        
        fingerprint = calculate_fingerprint(public_key)
        if not fingerprint:
            flash('无法计算公钥指纹', 'danger')
            return render_template('add_ssh_key.html')
        
        if SSHKey.query.filter_by(fingerprint=fingerprint).first():
            flash('该公钥已存在', 'danger')
            return render_template('add_ssh_key.html')
        
        ssh_key = SSHKey(
            name=name,
            public_key=public_key,
            fingerprint=fingerprint,
            user_id=current_user.id
        )
        
        db.session.add(ssh_key)
        db.session.commit()
        
        flash('SSH公钥添加成功', 'success')
        return redirect(url_for('ssh_keys'))
    
    return render_template('add_ssh_key.html')

@app.route('/ssh_keys/<int:key_id>/delete', methods=['POST'])
@login_required
def delete_ssh_key(key_id):
    ssh_key = SSHKey.query.get_or_404(key_id)
    
    if not current_user.is_admin and ssh_key.user_id != current_user.id:
        flash('无权删除此公钥', 'danger')
        return redirect(url_for('ssh_keys'))
    
    db.session.delete(ssh_key)
    db.session.commit()
    
    flash('SSH公钥删除成功', 'success')
    return redirect(url_for('ssh_keys'))

@app.route('/ssh_keys/<int:key_id>/toggle', methods=['POST'])
@login_required
def toggle_ssh_key(key_id):
    ssh_key = SSHKey.query.get_or_404(key_id)
    
    if not current_user.is_admin and ssh_key.user_id != current_user.id:
        flash('无权操作此公钥', 'danger')
        return redirect(url_for('ssh_keys'))
    
    ssh_key.is_active = not ssh_key.is_active
    db.session.commit()
    
    status = "启用" if ssh_key.is_active else "禁用"
    flash(f'SSH公钥{status}成功', 'success')
    return redirect(url_for('ssh_keys'))

@app.route('/ssh_keys/<int:key_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_ssh_key(key_id):
    ssh_key = SSHKey.query.get_or_404(key_id)
    
    if not current_user.is_admin and ssh_key.user_id != current_user.id:
        flash('无权编辑此公钥', 'danger')
        return redirect(url_for('ssh_keys'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        public_key = request.form.get('public_key')
        
        if not validate_ssh_key(public_key):
            flash('无效的SSH公钥格式', 'danger')
            return render_template('edit_ssh_key.html', ssh_key=ssh_key)
        
        fingerprint = calculate_fingerprint(public_key)
        if not fingerprint:
            flash('无法计算公钥指纹', 'danger')
            return render_template('edit_ssh_key.html', ssh_key=ssh_key)
        
        # 检查指纹是否已存在（排除当前公钥）
        existing_key = SSHKey.query.filter_by(fingerprint=fingerprint).first()
        if existing_key and existing_key.id != ssh_key.id:
            flash('该公钥已存在', 'danger')
            return render_template('edit_ssh_key.html', ssh_key=ssh_key)
        
        # 更新公钥信息
        ssh_key.name = name
        ssh_key.public_key = public_key
        ssh_key.fingerprint = fingerprint
        db.session.commit()
        
        flash('SSH公钥编辑成功', 'success')
        return redirect(url_for('ssh_keys'))
    
    return render_template('edit_ssh_key.html', ssh_key=ssh_key)

# 主机管理路由
@app.route('/hosts')
@login_required
def hosts():
    # 获取筛选参数
    group_filter = request.args.get('group', '')
    name_filter = request.args.get('name', '')
    hostname_filter = request.args.get('hostname', '')
    status_filter = request.args.get('status', '')
    
    # 构建查询
    query = Host.query
    
    # 权限控制
    if not current_user.is_admin:
        query = query.filter_by(is_active=True)
    
    # 应用筛选条件
    if group_filter:
        query = query.filter(Host.group.contains(group_filter))
    if name_filter:
        query = query.filter(Host.name.contains(name_filter))
    if hostname_filter:
        query = query.filter(Host.hostname.contains(hostname_filter))
    if status_filter:
        if status_filter == 'active':
            query = query.filter_by(is_active=True)
        elif status_filter == 'inactive':
            query = query.filter_by(is_active=False)
    
    # 获取主机列表和分组信息
    hosts_list = query.order_by(Host.group, Host.name).all()
    
    # 获取所有主机组（去重）
    groups = db.session.query(Host.group).distinct().all()
    groups = [group[0] for group in groups if group[0]]
    
    return render_template('hosts.html', 
                         hosts=hosts_list, 
                         groups=groups,
                         current_group=group_filter,
                         current_name=name_filter,
                         current_hostname=hostname_filter,
                         current_status=status_filter)

@app.route('/hosts/add', methods=['GET', 'POST'])
@login_required
def add_host():
    if not current_user.is_admin:
        flash('只有管理员可以添加主机', 'danger')
        return redirect(url_for('hosts'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        hostname = request.form.get('hostname')
        port = request.form.get('port', 22)
        username = request.form.get('username')
        group = request.form.get('group', 'default')
        description = request.form.get('description')
        
        host = Host(
            name=name,
            hostname=hostname,
            port=port,
            username=username,
            group=group,
            description=description
        )
        
        db.session.add(host)
        db.session.commit()
        
        flash('主机添加成功', 'success')
        return redirect(url_for('hosts'))
    
    return render_template('add_host.html')

@app.route('/hosts/import', methods=['GET', 'POST'])
@login_required
def import_hosts():
    if not current_user.is_admin:
        flash('只有管理员可以导入主机', 'danger')
        return redirect(url_for('hosts'))
    
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('请选择文件', 'danger')
            return redirect(url_for('import_hosts'))
        
        file = request.files['file']
        if file.filename == '':
            flash('请选择文件', 'danger')
            return redirect(url_for('import_hosts'))
        
        if file and file.filename.endswith('.csv'):
            try:
                stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
                csv_input = csv.reader(stream)
                
                imported = 0
                for row in csv_input:
                    if len(row) >= 3:  # 至少需要名称、主机名、用户名
                        host = Host(
                            name=row[0],
                            hostname=row[1],
                            username=row[2],
                            port=int(row[3]) if len(row) > 3 and row[3].isdigit() else 22,
                            group=row[4] if len(row) > 4 and row[4] else 'default',
                            description=row[5] if len(row) > 5 else ''
                        )
                        db.session.add(host)
                        imported += 1
                
                db.session.commit()
                flash(f'成功导入 {imported} 台主机', 'success')
                return redirect(url_for('hosts'))
                
            except Exception as e:
                flash(f'导入失败: {str(e)}', 'danger')
                return redirect(url_for('import_hosts'))
    
    return render_template('import_hosts.html')

@app.route('/hosts/<int:host_id>/delete', methods=['POST'])
@login_required
def delete_host(host_id):
    if not current_user.is_admin:
        flash('只有管理员可以删除主机', 'danger')
        return redirect(url_for('hosts'))
    
    host = Host.query.get_or_404(host_id)
    db.session.delete(host)
    db.session.commit()
    
    flash('主机删除成功', 'success')
    return redirect(url_for('hosts'))

@app.route('/hosts/<int:host_id>/toggle', methods=['POST'])
@login_required
def toggle_host(host_id):
    if not current_user.is_admin:
        flash('只有管理员可以操作主机', 'danger')
        return redirect(url_for('hosts'))
    
    host = Host.query.get_or_404(host_id)
    host.is_active = not host.is_active
    db.session.commit()
    
    status = "启用" if host.is_active else "禁用"
    flash(f'主机{status}成功', 'success')
    return redirect(url_for('hosts'))

@app.route('/hosts/<int:host_id>/sync', methods=['POST'])
@login_required
def sync_host(host_id):
    if not current_user.is_admin:
        flash('只有管理员可以同步主机', 'danger')
        return redirect(url_for('hosts'))
    
    success, message = sync_keys_to_host(host_id)
    
    if success:
        flash(message, 'success')
    else:
        flash(message, 'danger')
    
    return redirect(url_for('hosts'))

@app.route('/hosts/<int:host_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_host(host_id):
    if not current_user.is_admin:
        flash('只有管理员可以编辑主机', 'danger')
        return redirect(url_for('hosts'))
    
    host = Host.query.get_or_404(host_id)
    
    if request.method == 'POST':
        name = request.form.get('name')
        hostname = request.form.get('hostname')
        port = request.form.get('port', 22)
        username = request.form.get('username')
        group = request.form.get('group', 'default')
        description = request.form.get('description')
        
        # 更新主机信息
        host.name = name
        host.hostname = hostname
        host.port = port
        host.username = username
        host.group = group
        host.description = description
        db.session.commit()
        
        flash('主机编辑成功', 'success')
        return redirect(url_for('hosts'))
    
    return render_template('edit_host.html', host=host)

# 用户管理路由
@app.route('/users')
@login_required
def users():
    if not current_user.is_admin:
        flash('只有管理员可以查看用户列表', 'danger')
        return redirect(url_for('dashboard'))
    
    users_list = User.query.all()
    return render_template('users.html', users=users_list)

@app.route('/users/add', methods=['GET', 'POST'])
@login_required
def add_user():
    if not current_user.is_admin:
        flash('只有管理员可以添加用户', 'danger')
        return redirect(url_for('users'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        is_admin = 'is_admin' in request.form
        
        if User.query.filter_by(username=username).first():
            flash('用户名已存在', 'danger')
            return render_template('add_user.html')
        
        if User.query.filter_by(email=email).first():
            flash('邮箱已存在', 'danger')
            return render_template('add_user.html')
        
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(username=username, email=email, password=hashed_password, is_admin=is_admin)
        
        db.session.add(user)
        db.session.commit()
        
        flash('用户添加成功', 'success')
        return redirect(url_for('users'))
    
    return render_template('add_user.html')

@app.route('/users/<int:user_id>/toggle_admin', methods=['POST'])
@login_required
def toggle_user_admin(user_id):
    if not current_user.is_admin:
        flash('只有管理员可以修改用户权限', 'danger')
        return redirect(url_for('users'))
    
    user = User.query.get_or_404(user_id)
    
    # 不能修改自己的管理员权限
    if user.id == current_user.id:
        flash('不能修改自己的管理员权限', 'danger')
        return redirect(url_for('users'))
    
    user.is_admin = not user.is_admin
    db.session.commit()
    
    status = "设置为管理员" if user.is_admin else "取消管理员权限"
    flash(f'用户 {user.username} {status}', 'success')
    return redirect(url_for('users'))

@app.route('/users/<int:user_id>/toggle_active', methods=['POST'])
@login_required
def toggle_user_active(user_id):
    if not current_user.is_admin:
        flash('只有管理员可以操作用户状态', 'danger')
        return redirect(url_for('users'))
    
    user = User.query.get_or_404(user_id)
    
    # 不能禁用自己
    if user.id == current_user.id:
        flash('不能禁用自己', 'danger')
        return redirect(url_for('users'))
    
    user.is_active = not user.is_active
    db.session.commit()
    
    status = "启用" if user.is_active else "禁用"
    flash(f'用户 {user.username} {status}成功', 'success')
    return redirect(url_for('users'))

@app.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id):
    if not current_user.is_admin:
        flash('只有管理员可以删除用户', 'danger')
        return redirect(url_for('users'))
    
    user = User.query.get_or_404(user_id)
    
    # 不能删除自己
    if user.id == current_user.id:
        flash('不能删除自己', 'danger')
        return redirect(url_for('users'))
    
    db.session.delete(user)
    db.session.commit()
    
    flash('用户删除成功', 'success')
    return redirect(url_for('users'))

# 定时任务管理路由
@app.route('/tasks')
@login_required
def tasks():
    if not current_user.is_admin:
        flash('只有管理员可以管理定时任务', 'danger')
        return redirect(url_for('dashboard'))
    
    tasks_list = Task.query.all()
    hosts_list = Host.query.filter_by(is_active=True).all()
    
    return render_template('tasks.html', tasks=tasks_list, hosts=hosts_list)

@app.route('/tasks/add', methods=['GET', 'POST'])
@login_required
def add_task():
    if not current_user.is_admin:
        flash('只有管理员可以添加定时任务', 'danger')
        return redirect(url_for('tasks'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        task_type = request.form.get('task_type')
        schedule_expr = request.form.get('schedule')
        selected_hosts = request.form.getlist('hosts')
        
        task = Task(
            name=name,
            task_type=task_type,
            schedule=schedule_expr,
            hosts=json.dumps(selected_hosts),
            created_by=current_user.id
        )
        
        db.session.add(task)
        db.session.commit()
        
        flash('定时任务添加成功', 'success')
        return redirect(url_for('tasks'))
    
    hosts_list = Host.query.filter_by(is_active=True).all()
    return render_template('add_task.html', hosts=hosts_list)

@app.route('/tasks/<int:task_id>/toggle', methods=['POST'])
@login_required
def toggle_task(task_id):
    if not current_user.is_admin:
        flash('只有管理员可以操作定时任务', 'danger')
        return redirect(url_for('tasks'))
    
    task = Task.query.get_or_404(task_id)
    task.is_active = not task.is_active
    db.session.commit()
    
    status = "启用" if task.is_active else "禁用"
    flash(f'定时任务{status}成功', 'success')
    return redirect(url_for('tasks'))

@app.route('/tasks/<int:task_id>/delete', methods=['POST'])
@login_required
def delete_task(task_id):
    if not current_user.is_admin:
        flash('只有管理员可以删除定时任务', 'danger')
        return redirect(url_for('tasks'))
    
    task = Task.query.get_or_404(task_id)
    db.session.delete(task)
    db.session.commit()
    
    flash('定时任务删除成功', 'success')
    return redirect(url_for('tasks'))

@app.route('/tasks/<int:task_id>/run', methods=['POST'])
@login_required
def run_task(task_id):
    if not current_user.is_admin:
        flash('只有管理员可以运行定时任务', 'danger')
        return redirect(url_for('tasks'))
    
    task = Task.query.get_or_404(task_id)
    
    try:
        hosts = json.loads(task.hosts) if task.hosts else []
        
        for host_id in hosts:
            if task.task_type == 'sync_keys':
                success, message = sync_keys_to_host(host_id)
            elif task.task_type == 'cleanup_keys':
                success, message = cleanup_host_keys(host_id)
            else:
                flash('未知的任务类型', 'danger')
                return redirect(url_for('tasks'))
        
        task.last_run = datetime.utcnow()
        task.last_status = 'success' if success else 'failed'
        db.session.commit()
        
        if success:
            flash('任务执行成功', 'success')
        else:
            flash(f'任务执行失败: {message}', 'danger')
            
    except Exception as e:
        flash(f'任务执行失败: {str(e)}', 'danger')
    
    return redirect(url_for('tasks'))

@app.route('/tasks/<int:task_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_task(task_id):
    if not current_user.is_admin:
        flash('只有管理员可以编辑定时任务', 'danger')
        return redirect(url_for('tasks'))
    
    task = Task.query.get_or_404(task_id)
    hosts_list = Host.query.filter_by(is_active=True).all()
    
    if request.method == 'POST':
        name = request.form.get('name')
        task_type = request.form.get('task_type')
        schedule_expr = request.form.get('schedule')
        selected_hosts = request.form.getlist('hosts')
        
        # 更新任务信息
        task.name = name
        task.task_type = task_type
        task.schedule = schedule_expr
        task.hosts = json.dumps(selected_hosts)
        db.session.commit()
        
        flash('定时任务编辑成功', 'success')
        return redirect(url_for('tasks'))
    
    return render_template('edit_task.html', task=task, hosts=hosts_list)

# 系统配置路由
@app.route('/config')
@login_required
def config():
    if not current_user.is_admin:
        flash('只有管理员可以查看系统配置', 'danger')
        return redirect(url_for('dashboard'))
    
    ssh_private_key = Config.query.filter_by(key='ssh_private_key').first()
    return render_template('config.html', ssh_private_key=ssh_private_key.value if ssh_private_key else '')

@app.route('/config/ssh_private_key', methods=['POST'])
@login_required
def update_ssh_private_key():
    if not current_user.is_admin:
        flash('只有管理员可以配置SSH私钥', 'danger')
        return redirect(url_for('config'))
    
    private_key = request.form.get('ssh_private_key')
    
    config = Config.query.filter_by(key='ssh_private_key').first()
    if config:
        config.value = private_key
    else:
        config = Config(key='ssh_private_key', value=private_key, description='SSH私钥用于连接主机')
        db.session.add(config)
    
    db.session.commit()
    
    flash('SSH私钥配置更新成功', 'success')
    return redirect(url_for('config'))

# API路由
@app.route('/api/v1/users/<username>/ssh_keys')
def api_get_user_ssh_keys(username):
    """获取指定用户的SSH公钥列表"""
    user = User.query.filter_by(username=username, is_active=True).first()
    if not user:
        return jsonify({'error': '用户不存在'}), 404
    
    ssh_keys = SSHKey.query.filter_by(user_id=user.id, is_active=True).all()
    result = []
    for key in ssh_keys:
        result.append({
            'id': key.id,
            'name': key.name,
            'public_key': key.public_key,
            'fingerprint': key.fingerprint,
            'created_at': key.created_at.isoformat()
        })
    
    return jsonify(result)

@app.route('/api/v1/ssh_keys')
def api_get_all_ssh_keys():
    """获取所有SSH公钥（需要管理员权限）"""
    api_key = request.headers.get('X-API-Key')
    if not api_key:
        return jsonify({'error': '需要API密钥'}), 401
    
    user = User.query.filter_by(username=api_key, is_active=True).first()
    if not user or not user.is_admin:
        return jsonify({'error': '未授权访问'}), 401
    
    ssh_keys = SSHKey.query.filter_by(is_active=True).all()
    result = []
    for key in ssh_keys:
        result.append({
            'id': key.id,
            'name': key.name,
            'public_key': key.public_key,
            'fingerprint': key.fingerprint,
            'user_id': key.user_id,
            'username': key.owner.username,
            'created_at': key.created_at.isoformat()
        })
    
    return jsonify(result)

@app.route('/api/v1/ssh_keys', methods=['POST'])
def api_add_ssh_key():
    """通过API添加SSH公钥"""
    api_key = request.headers.get('X-API-Key')
    if not api_key:
        return jsonify({'error': '需要API密钥'}), 401
    
    user = User.query.filter_by(username=api_key, is_active=True).first()
    if not user:
        return jsonify({'error': '无效的API密钥'}), 401
    
    data = request.get_json()
    if not data:
        return jsonify({'error': '需要JSON数据'}), 400
    
    name = data.get('name')
    public_key = data.get('public_key')
    
    if not name or not public_key:
        return jsonify({'error': '需要名称和公钥'}), 400
    
    if not validate_ssh_key(public_key):
        return jsonify({'error': '无效的SSH公钥格式'}), 400
    
    fingerprint = calculate_fingerprint(public_key)
    if not fingerprint:
        return jsonify({'error': '无法计算公钥指纹'}), 400
    
    if SSHKey.query.filter_by(fingerprint=fingerprint).first():
        return jsonify({'error': '该公钥已存在'}), 400
    
    ssh_key = SSHKey(
        name=name,
        public_key=public_key,
        fingerprint=fingerprint,
        user_id=user.id
    )
    
    db.session.add(ssh_key)
    db.session.commit()
    
    return jsonify({
        'id': ssh_key.id,
        'name': ssh_key.name,
        'fingerprint': ssh_key.fingerprint,
        'message': 'SSH公钥添加成功'
    }), 201

# 初始化数据库
def create_tables():
    db.create_all()
    
    # 创建默认管理员用户（如果不存在）
    if not User.query.filter_by(username='admin').first():
        hashed_password = bcrypt.generate_password_hash('admin123').decode('utf-8')
        admin_user = User(username='admin', email='admin@example.com', 
                         password=hashed_password, is_admin=True)
        db.session.add(admin_user)
        db.session.commit()

# 在应用启动时初始化数据库和定时任务
with app.app_context():
    create_tables()
    start_scheduler()

if __name__ == '__main__':
    # 创建上传目录
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    app.run(debug=True, host='0.0.0.0', port=5000)