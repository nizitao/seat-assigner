"""课堂座位智慧分配系统 · 网页版后端。

架构：
    webapp/seating.py   领域逻辑——请求校验与求解编排
    webapp/excel_io.py  Excel 名单导入 / 座位表导出
    webapp/api.py       HTTP 路由（/api/solve、/api/import、/api/export）
    web_server.py       进程入口与 ``app`` 导出（兼容测试与启动脚本）
"""

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify

from .api import api

# 静态资源位于仓库根目录的 web_static/（本包的上一级）
WEB_ROOT = Path(__file__).resolve().parent.parent / "web_static"


def create_app() -> Flask:
    """创建并配置 Flask 应用。"""
    app = Flask(__name__, static_folder=str(WEB_ROOT), static_url_path="")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 上传上限 5 MB

    app.register_blueprint(api)

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="接口不存在"), 404

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="文件过大，最大支持 5 MB"), 413

    return app

__all__ = ["create_app"]
