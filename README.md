# 🍳 AI 私厨管家（Personal Chief）

一个可完整跑通的**多模态智能体（Agent）Web 应用**：拍下冰箱里的食材，或直接输入食材清单，AI 会识别食材、联网检索菜谱，从**营养价值**与**制作难度**两个维度评分排序，最后流式输出一份带参考图片的推荐方案。

> 技术栈：Python · FastAPI · LangGraph / LangChain · Qwen3-Omni 多模态模型 · Tavily Search · SQLite · 阿里云 OSS · SSE · Next.js 16 / React 19 / TypeScript / Tailwind CSS

---

## ✨ 功能特性

- **多模态输入**：上传食材照片，由视觉模型识别食材并评估新鲜度与可用量；也支持纯文字描述。
- **联网菜谱检索**：Agent 自动调用 Tavily 搜索工具，按食材关键词查找可行菜谱，并返回图片 URL 与描述。
- **双维度评分排序**：对候选菜谱按营养价值、制作难度量化打分，简单营养的菜谱优先展示。
- **流式输出**：后端 SSE 推送，前端逐字渲染 Markdown 图文结果，无需等待完整响应。
- **多轮会话记忆**：以 `thread_id` 为单位持久化对话历史，刷新页面不丢上下文，支持新建/清空会话。
- **参考图稳定显示**：内置图片代理，自动适配不同图站互相冲突的防盗链策略，并过滤 logo、备案图标等噪声图片。
- **OSS 预签名直传**：浏览器直传图片到阿里云 OSS，服务端不中转文件。

---

## 📁 项目结构

```
Agenttest/
├── app/
│   ├── main.py                     # FastAPI 入口：CORS、路由、静态资源托管
│   ├── agents/
│   │   └── personal_chief.py       # LangGraph Agent：提示词、模型、工具、会话记忆
│   ├── api/v1/
│   │   ├── chat.py                 # 流式对话、历史消息查询/清空
│   │   ├── oss.py                  # OSS 预签名上传 URL
│   │   └── image_proxy.py          # 图片代理（防盗链 + SSRF 防护）
│   ├── models/schemas.py           # Pydantic 请求模型
│   ├── common/logger.py            # 日志配置
│   ├── db/                         # SQLite checkpoint 数据库（运行时生成）
│   └── static/                     # 前端构建产物（由 Next.js out/ 复制而来）
├── 私厨-前端源码/                  # Next.js 前端源码
│   ├── app/page.tsx                # 主页面：会话管理、消息流、图片上传
│   ├── components/                 # ChatInput / ChatMessage / RecipeCard
│   └── lib/api.ts                  # 后端接口封装（SSE 流式解析）
├── jupyter/                        # 学习笔记与实验（非应用运行依赖）
├── pyproject.toml / uv.lock        # Python 依赖
└── README.md
```

---

## 🚀 快速开始

### 环境要求

- Python 3.14（使用 [uv](https://docs.astral.sh/uv/) 管理依赖）
- Node.js 18+ 与 npm
- 阿里云 OSS Bucket、DashScope API Key、Tavily API Key

### 1. 安装 Python 依赖

```bash
uv sync
```

### 2. 配置环境变量

在 `app/` 目录下创建 `.env` 文件（**该文件已被 `.gitignore` 忽略，切勿提交**）：

```ini
# 模型：DashScope OpenAI 兼容接口
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
DASHSCOPE_API_KEY=你的_DashScope_API_Key

# 联网搜索
TAVILY_API_KEY=你的_Tavily_API_Key

# 阿里云 OSS（图片上传）
OSS_ACCESS_KEY_ID=你的_AccessKey_ID
OSS_ACCESS_KEY_SECRET=你的_AccessKey_Secret
OSS_BUCKET=你的_Bucket_名称
OSS_ENDPOINT=oss-cn-beijing.aliyuncs.com   # 可选，默认值为该地址
```

> 说明：数据库 `app/db/personal_chief.db` 会在首次启动时由 `SqliteSaver` 自动创建，无需手动初始化。

### 3. 启动后端

```bash
cd app
PYTHONPATH=.. ../.venv/Scripts/python.exe -m app.main
```

服务监听 `http://127.0.0.1:8001`，接口文档位于 `http://127.0.0.1:8001/docs`。

> Windows 下若使用 Git Bash，需设置 `PYTHONPATH=..`（指向项目根目录），否则会报 `No module named 'app'`。

### 4. 启动前端（开发模式）

```bash
cd 私厨-前端源码
npm ci
npm run dev
```

打开 `http://localhost:3000`。前端默认请求后端 `http://localhost:8001`（见 `lib/api.ts` 中的 `API_BASE`）。

### 5. 构建前端到后端静态目录

项目使用 Next.js 静态导出（`output: "export"`），构建产物可以直接由 FastAPI 托管：

```bash
cd 私厨-前端源码
npm run build
# 将 out/ 下的内容复制到 app/static/
cp -r out/. ../app/static/
```

之后仅启动后端即可通过 `http://127.0.0.1:8001` 访问完整应用。

---

## 🔌 API 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/v1/chat/stream` | 流式对话，参数 `message` / `image_url` / `thread_id`，返回 SSE 文本流 |
| `GET` | `/api/v1/chat/messages?thread_id=...` | 查询会话历史消息 |
| `DELETE` | `/api/v1/chat/messages?thread_id=...` | 清空指定会话 |
| `GET` | `/api/v1/oss/presign?filename=...` | 获取 OSS 预签名上传 URL（有效期 1 小时） |
| `GET` | `/api/v1/image/proxy?url=...` | 代理加载远程参考图片，规避图站防盗链 |

---

## 🧠 实现要点

### Agent 编排

`app/agents/personal_chief.py` 使用 LangGraph `create_agent` 将 Qwen3-Omni 多模态模型与 Tavily 搜索工具组合：收到食材后先识别与评估，再调用 `web_search` 检索菜谱，按营养与难度评分排序，最终输出带 `![菜名](图片URL)` 的 Markdown 报告。系统提示词明确禁止编造图片 URL、禁止将 logo / 备案图标 / 占位图当作参考图。

### 会话记忆

通过 `SqliteSaver` 将 Agent 状态持久化到本地 SQLite，`thread_id` 由前端 `localStorage` 维护，支持文本 + 图片混合消息的历史恢复与一键清空。

### 图片代理与防盗链

不同图站的防盗链策略互相冲突（下厨房允许空 Referer 但拒绝外站 Referer；美食天下要求非空 Referer），浏览器无法同时满足。后端 `/api/v1/image/proxy` 依次尝试「图片站点同源 Referer → 空 Referer → 本机代理」四种组合，成功后把图片字节回传前端。安全措施包括：

- 仅允许 `http/https` 且解析结果为**公网 IP** 的地址，防止 SSRF 访问内网；
- 手动跟随重定向，每一跳重新校验目标地址；
- 仅接受 `image/*` 响应，限制 10MB 上限；
- 成功响应缓存 24 小时。

### 搜索结果清洗

`CleanTavilySearch` 继承 `TavilySearch`，在结果进入模型前过滤 `beian` / `logo` / `favicon` / `blank.gif` 等装饰性图片 URL，避免模型误选为菜谱配图。

---

## ⚠️ 注意事项

- **密钥安全**：`.env`、`*.db` 等敏感文件已被 `.gitignore` 忽略。不要把任何 API Key、AccessKey 写进代码、README 或提交记录。
- **仓库可见性**：如将本仓库用于求职展示，请在 GitHub Settings 中确认可见性符合预期，并定期轮换曾经明文出现过的密钥。
- **网络环境**：若 OSS 域名解析异常，可检查本机 DNS / hosts 或代理设置（本项目开发环境曾使用 `127.0.0.1:7890` 本机代理作为图片代理的最后回退）。
- **模型选择**：`qwen3-omni-flash` 支持流式对话与工具调用；`qwen-mt-uni` 是翻译模型，不支持流式，请勿替换。
