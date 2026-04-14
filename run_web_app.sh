#!/bin/bash
echo "正在安装依赖..."
pip install -r requirements_web.txt

echo "正在启动课堂座位分配系统网页版..."
echo ""
echo "请稍等，浏览器将自动打开..."
echo ""
echo "如果浏览器没有自动打开，请手动访问："
echo "http://localhost:8501"
echo ""
echo "按 Ctrl+C 停止服务"
echo ""

# 使用 python -m streamlit 确保正确调用
python -m streamlit run web_app.py