"""课堂座位智慧分配系统 · 网页版入口。

    python web_server.py        # 启动服务，访问 http://localhost:8501

对外导出 ``app``，供 ``tests/test_web_server.py`` 与 WSGI 部署使用。
"""

# 必须在导入 PyQt5（algorithms → QThread）之前预加载 OR-Tools 原生库，
# 否则 Windows 上 CP-SAT 的 Solve() 会段错误；详见 cpsat_boot 模块说明。
import cpsat_boot

cpsat_boot.preload()

from webapp import create_app  # noqa: E402  （顺序依赖见上方注释）

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8501)
