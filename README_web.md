# 课堂座位智慧分配系统 · 网页版

独立的 HTML/CSS/JavaScript 前端与 Flask 后端，复用桌面版排座求解器和轮换逻辑，不依赖 Streamlit，也不需要任何前端构建步骤。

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

## 架构

```
web_server.py        入口：预加载 OR-Tools、导出 app、启动服务
webapp/
  __init__.py        Flask 应用工厂（静态资源、错误处理）
  api.py             路由：/api/solve、/api/import、/api/export
  seating.py         领域逻辑：输入校验 + 求解编排
  excel_io.py        Excel 名单导入 / 座位表导出（含公式注入防护）
web_static/
  index.html         页面结构（语义化、带注释）
  css/               按级联顺序拆分：base → layout → components → board → theme → responsive
  js/
    main.js          入口：装配视图、生成与重置动作
    store.js         单一状态源：订阅通知 + localStorage 持久化
    api.js / dom.js / toast.js / theme.js
    views/           统计卡、名单、教室设置、规则、座位板
```

前端使用原生 ES Modules，浏览器直接加载，无需 npm 或打包器。状态集中在 `store.js`：视图订阅状态变化后重渲染，配置变更会作废已生成的结果并递增版本号，用于丢弃过期的求解响应。

## 功能

- 输入学生名单或导入 `.xlsx`，重名学生按名单位置区分。
- 设置教室行列、算法、禁用座位及多周轮换；点击座位可切换禁用状态。
- 创建、编辑和删除规则组；同组学生两两不得前后或左右相邻。
- 查看各周座位及冲突（含冲突明细列表与求解耗时），将所有周导出为 Excel 工作表。
- 名单、教室设置、规则组与禁用座位自动保存在浏览器本地，刷新页面不丢失。
- 支持深浅色界面。

修改名单会清除规则组，避免规则指向错误学生；修改配置后需要重新生成。暂不支持 `.xls` 导入。求解结果本身不持久化，刷新后需重新生成。

## 测试

```bash
python -m unittest discover -s tests -v
```

单元测试覆盖求解、导入、导出与静态资源；另可用 jsdom 等无头环境加载页面做端到端冒烟验证。

此服务面向本地使用，没有登录、权限隔离或持久化服务端存储，请勿直接暴露到公网。
