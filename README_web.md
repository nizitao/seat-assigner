# 课堂座位智慧分配系统 · 网页版

独立的 HTML/CSS/JavaScript 前端与 Flask 后端，复用桌面版排座求解器和轮换逻辑，不依赖 Streamlit。

## 启动

需要 Python 3.8 或更新版本。建议在虚拟环境中安装依赖：

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements_web.txt
python web_server.py
```

访问 <http://localhost:8501>。也可在安装依赖后运行 `run_web_app.sh` 或 `run_web_app.bat`。CP-SAT 精确判定需要额外安装 `ortools`，不可用时自动回退到禁忌搜索。

## 功能

- 输入学生名单或导入 `.xlsx`，重名学生按名单位置区分。
- 设置教室行列、算法、禁用座位及多周轮换；点击座位可切换禁用状态。
- 创建、编辑和删除规则组；同组学生两两不得前后或左右相邻。
- 查看各周座位及冲突，将所有周导出为 Excel 工作表。
- 支持深浅色界面。

修改名单会清除规则组，避免规则指向错误学生；修改配置后需要重新生成。暂不支持 `.xls` 导入。刷新页面会清空当前数据，请及时导出。

## 测试

```bash
python -m unittest discover -s tests -v
```

此服务面向本地使用，没有登录、权限隔离或持久化功能，请勿直接暴露到公网。
