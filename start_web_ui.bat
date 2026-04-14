@echo off
echo 正在启动课堂座位分配系统网页版...
echo 请访问: http://localhost:8501
echo.
echo 按任意键启动服务，或按 Ctrl+C 停止...

REM 等待用户按键
pause

REM 启动Streamlit服务
streamlit run web_app.py --server.port=8501 --server.address=0.0.0.0 --server.headless=false --browser.serverAddress=localhost

echo.
echo 服务已停止
pause