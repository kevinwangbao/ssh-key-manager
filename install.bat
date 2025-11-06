@echo off
echo ========================================
echo SSH公钥管理平台 - 安装脚本
echo ========================================

REM 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到Python，请先安装Python 3.7+
    echo 下载地址: https://www.python.org/downloads/
    pause
    exit /b 1
)

REM 检查pip是否安装
pip --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到pip，请先安装pip
    pause
    exit /b 1
)

echo 正在安装依赖包...
pip install -r requirements.txt

if errorlevel 1 (
    echo 错误: 依赖包安装失败
    pause
    exit /b 1
)

echo.
echo ========================================
echo 安装完成！
echo ========================================
echo.
echo 启动方法:
echo   1. 双击运行 run.py
echo   2. 或在命令行中执行: python run.py
echo.
echo 默认管理员账号:
echo   用户名: admin
echo   密码: admin123
echo.
echo 访问地址: http://localhost:5000
echo.
pause