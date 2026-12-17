# MiniBI

MiniBI 是一个可自托管的轻量级 BI 平台。连接数据库后，可以用 SQL 创建数据集，拖拽图表搭建看板，也可以用自然语言提问、生成 SQL 和解读报表。后端使用 FastAPI 和 SQLAlchemy，前端使用 Vue 3 和 ECharts。

- 支持 SQLite、MySQL、PostgreSQL、SQL Server、Oracle 和 MongoDB 等数据源。
- 支持图表联动、筛选、报表授权、Excel 导出和定时推送。
- 可选接入 OpenAI 兼容模型和 MCP 工具。首次体验无需配置模型。

## 快速开始

建议使用 Python 3.12 和 Node.js 22 或 24，确保已安装 npm。首次启动会创建 Python 虚拟环境、安装依赖并构建前端。

```bash
git clone https://github.com/Nourishman/minibi-oss.git
cd minibi-oss
```

Windows 在 PowerShell 运行

```powershell
.\start.bat
```

macOS 或 Linux 在终端运行

```bash
bash start.sh
```

根据终端提示为 `admin` 设置 12 至 72 个字符的密码。输入时不会回显。启动完成后打开 [本地工作台](http://127.0.0.1:8000)，登录并打开「销售经营看板」查看自动生成的演示数据。按 Ctrl+C 停止服务。

## 配置

默认仅监听本机，使用 SQLite，自助注册关闭。可通过环境变量或本机的 `backend/.env` 配置服务，修改后重启生效。

| 变量 | 用途 |
| --- | --- |
| `MINIBI_ADMIN_PASSWORD` | 无人值守安装时通过环境变量注入，仅在创建首个管理员时使用，创建后移除 |
| `MINIBI_HOST`、`MINIBI_PORT` | 监听地址和端口，默认为 `127.0.0.1` 和 `8000` |
| `MINIBI_ALLOW_REGISTRATION` | 设为 `1` 开放普通用户注册 |
| `DATABASE_URL` | 可选的 PostgreSQL 元数据库连接串 |
| `JWT_SECRET` | 可选的随机签名密钥，留空时从本机密钥派生 |
| `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` | 可选的模型配置，也可登录后在系统设置中填写 |

请妥善保管 `backend/data/` 中的数据库、上传文件和加密密钥。不要提交本地配置和运行数据。接入业务库时使用只读账号，按需授权 AI 工具。对外提供服务前，请配置 HTTPS 和访问控制。

## 本地开发

首次启动完成后，在项目根目录运行 `npm --prefix frontend run dev` 即可使用前端热更新，默认代理到本机 8000 端口。修改前端后，运行 `npm --prefix frontend run build` 更新后端托管的页面。

## 许可

[MIT](LICENSE)
