@echo off
echo 启动重构后的课堂座位分配系统网页版...
echo.
echo 重构内容：
echo 1. CSS样式已从web_app.py中分离到独立的style.css文件
echo 2. 侧边栏始终保持浅色主题
echo 3. 支持浅色/深色主题切换
echo.
echo 主题切换说明：
echo - 浅色模式：白色背景，黑色文字
echo - 深色模式：深色背景，浅色文字
echo - 侧边栏：无论主题如何，始终保持浅色
echo.
echo 请访问: http://localhost:8501
echo.
echo 按任意键启动服务，或按 Ctrl+C 取消...

pause

echo.
echo 正在启动Streamlit服务...
echo.

rem 清理之前的进程
taskkill /f /im streamlit.exe >nul 2>nul

rem 启动Streamlit服务
streamlit run web_app.py --server.port=8501 --server.address=0.0.0.0

echo.
echo 服务已停止
pause