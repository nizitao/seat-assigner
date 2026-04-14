@echo off
echo 正在启动课堂座位分配系统网页版...
echo.
echo 请稍等，浏览器将自动打开...
echo.
echo 如果浏览器没有自动打开，请手动访问：
echo http://localhost:8501
echo.
echo 按 Ctrl+C 停止服务
echo.

streamlit run web_app.py

pause