# LLM Wiki — 基于大模型的私有知识库智能问答系统

LLM Wiki 是一款面向企业和团队的 **私有知识库 + 智能问答** 一体化平台。基于 RAG（检索增强生成）架构，系统能够将分散的文档、规范、话术等知识沉淀为可检索的向量数据库，并通过大模型提供精确、可追溯、带思考过程的智能问答服务。

<p align="center">
  <img src="screenshots/index.png" alt="智能问答界面" width="800"/>
</p>

---

## 目录

- [功能特性](#功能特性)
- [技术架构](#技术架构)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [核心功能详解](#核心功能详解)
  - [智能问答](#智能问答)
  - [知识库管理](#知识库管理)
  - [文章生成](#文章生成)
  - [PPT 生成](#ppt-生成)
  - [历史记录](#历史记录)
- [用户与权限](#用户与权限)
- [多模型管理](#多模型管理)
- [API 接口](#api-接口)
- [目录结构](#目录结构)
- [开发计划](#开发计划)
- [许可证](#许可证)

---

## 功能特性

### 智能问答
- **流式回答**：基于 SSE（Server-Sent Events）实时输出，低延迟体验
- **思考过程展示**：支持 `reasoning_content` / `<think>` 标签等多种思考过程提取方式，可折叠展示
- **知识库检索溯源**：每个回答都会展示召回的知识片段及相似度分数，确保可追溯
- **多知识库过滤**：支持按知识库范围检索，按住 Ctrl 可多选
- **会话管理**：基于 `session_id` 的多轮对话，自动保存历史记录

### 知识库管理
- **多知识库**：支持创建多个独立知识库，适用于不同业务场景
- **多种导入方式**：
  - 手动录入知识片段
  - 上传 `.txt` / `.md` 文件自动切分导入
  - 批量上传 `.zip` 压缩包导入
  - 知识库整体导出为 `.zip`
- **智能分块**：基于 `RecursiveCharacterTextSplitter`，按中文标点优先切分，支持自定义 chunk 大小和重叠度
- **FTS5 全文索引**：除向量检索外，还支持 SQLite FTS5 全文搜索
- **权限控制**：知识库支持私有、全员共享、指定用户共享三种模式

### 内容生成
- **文章生成向导**：三步完成（主题 → 大纲 → 文章），支持流式生成和 Markdown 预览，可导出 Word
- **PPT 生成向导**：三步完成（主题 → 大纲 → PPT），内置 4 套精美模板，支持 `.pptx` 下载

### 系统管理
- **多模型配置**：支持配置多个大模型，一键切换默认模型，支持扩展参数
- **用户与分组**：支持多用户、用户分组、角色权限（管理员/普通用户）
- **系统参数**：分块参数、检索参数、系统提示词模板均可在线调整

---

## 技术架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        前端层 (Browser)                          │
│  Jinja2 模板 + 原生 JavaScript，SSE 流式渲染，响应式布局          │
└─────────────────────────────┬───────────────────────────────────┘
                              │ HTTP / SSE
┌─────────────────────────────▼───────────────────────────────────┐
│                      Flask 后端 (Python)                         │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐ │
│  │  路由层      │  │  服务层      │  │      数据模型层          │ │
│  │  (routes/)   │──│  (services/) │──│   (database/models.py)   │ │
│  │              │  │              │  │                         │ │
│  │ • 智能问答   │  │ • RAGService │  │ • KnowledgeBaseModel    │ │
│  │ • 知识库     │  │ • LLMService │  │ • KnowledgeModel        │ │
│  │ • 文章/PPT  │  │ • Embedding  │  │ • HistoryModel          │ │
│  │ • 用户管理   │  │ • Article    │  │ • UserModel             │ │
│  │ • 系统配置   │  │ • PPTService │  │ • ConfigModel / LLMModel│ │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘ │
│                              │                                   │
│                         SQLite (含 FTS5)                         │
└─────────────────────────────┬───────────────────────────────────┘
                              │ OpenAI API 格式
┌─────────────────────────────▼───────────────────────────────────┐
│                     外部大模型服务                                │
│  任意兼容 OpenAI 格式的 LLM API + Embedding API                  │
│  （如：GPT-4、Claude、Qwen、DeepSeek、MiniMax、本地 GPUStack 等） │
└─────────────────────────────────────────────────────────────────┘
```

### 核心技术栈

| 层级 | 技术 |
|------|------|
| Web 框架 | Flask 3.0.3 |
| 数据库 | SQLite（含 FTS5 全文索引） |
| 向量化 | OpenAI 兼容 Embedding API（自动降级本地 n-gram 向量） |
| LLM 调用 | OpenAI 兼容 API，支持流式输出 |
| 文本分块 | LangChain RecursiveCharacterTextSplitter |
| 文章导出 | python-docx |
| PPT 生成 | python-pptx |
| 前端 | Jinja2 + 原生 JS，无额外前端框架依赖 |

---

## 快速开始

### 1. 克隆项目

```bash
git clone <repository-url>
cd llmwiki
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 配置大模型（可选，有默认配置）

编辑 `config.py` 或启动后通过 Web 界面配置：

```python
# config.py
DEFAULT_LLM_BASE_URL = "https://your-api-endpoint.com/v1"
DEFAULT_LLM_API_KEY = "sk-your-api-key"
DEFAULT_LLM_MODEL = "your-model-name"

DEFAULT_EMB_BASE_URL = "https://your-embedding-endpoint.com/v1"
DEFAULT_EMB_API_KEY = "sk-your-api-key"
DEFAULT_EMB_MODEL = "text-embedding-3-small"
```

### 4. 启动服务

```bash
python run.py
```

启动后访问：`http://localhost:5000`

**默认管理员账号**：
- 用户名：`admin`
- 密码：`admin123`

> ⚠️ 生产环境请务必修改默认密码！

---

## 配置说明

### 环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `FLASK_HOST` | 监听地址 | `0.0.0.0` |
| `FLASK_PORT` | 监听端口 | `5000` |
| `FLASK_DEBUG` | 调试模式 | `True` |
| `SECRET_KEY` | Session 密钥 | `llmwiki-secret-key-change-me` |
| `DATABASE_PATH` | 数据库路径 | 项目根目录 `llmwiki.db` |
| `LLM_BASE_URL` | 大模型 API 地址 | `https://v2.aicodee.com/v1` |
| `LLM_API_KEY` | 大模型 API Key | *(见 config.py)* |
| `LLM_MODEL` | 大模型名称 | `MiniMax-M2.7-highspeed` |
| `EMB_BASE_URL` | Embedding API 地址 | 同 LLM |
| `EMB_API_KEY` | Embedding API Key | 同 LLM |
| `EMB_MODEL` | Embedding 模型 | `text-embedding-3-small` |

### RAG 参数（可在系统配置页调整）

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `chunk_size` | 文本分块大小 | 500 |
| `chunk_overlap` | 分块重叠大小 | 50 |
| `top_k` | 检索返回片段数 | 5 |
| `similarity_threshold` | 相似度阈值 | 0.35 |

---

## 核心功能详解

### 智能问答

系统首页为智能问答界面，支持以下交互：

1. **输入问题**：在底部输入框输入问题，按 Enter 发送
2. **选择知识库范围**：在工具栏选择要检索的知识库（Ctrl 多选，不选则检索全部）
3. **实时流式输出**：答案逐字显示，思考过程实时更新
4. **查看思考过程**：点击"思考过程"可展开/收起模型的推理链条
5. **查看检索片段**：展开"知识库检索"区域，查看召回的知识片段及相似度分数

<p align="center">
  <img src="screenshots/index.png" alt="智能问答" width="700"/>
</p>

**技术实现**：
- 用户提问 → `EmbeddingService.embed_text()` 向量化 → 与知识库中所有向量计算余弦相似度 → 过滤阈值 → Top-K 排序 → 构造 Prompt → `LLMService.chat_stream()` 流式调用 → SSE 逐段返回前端

### 知识库管理

<p align="center">
  <img src="screenshots/knowledge.png" alt="知识库管理" width="700"/>
</p>

**知识库级别操作**：
- 创建/编辑/删除知识库
- 设置共享权限：私有、全员可见、指定用户可见
- 导出知识库为 ZIP

**知识条目级别操作**：
- 手动添加知识片段（标题 + 内容）
- 上传 `.txt` / `.md` 文件自动切分
- 批量上传 `.zip` 压缩包
- 按知识库/关键词分页查询

**向量检索流程**：
1. 文本导入时自动调用 Embedding API 生成向量（BLOB 存储）
2. API 不可用时自动降级为本地 n-gram 哈希向量
3. 检索时计算余弦相似度，按分数排序返回 Top-K

### 文章生成

三步完成专业文章：

1. **输入主题**：描述文章主题和风格要求
2. **生成/编辑大纲**：系统基于知识库素材生成 Markdown 格式大纲，可在线编辑
3. **生成文章**：基于大纲流式生成完整文章，支持 Markdown 预览、复制、下载 Word

文章生成会优先检索知识库中的相关素材，确保内容基于企业私有知识。

### PPT 生成

与文章生成类似的向导流程：

1. **输入主题并选择模板**：内置 4 套模板（商务蓝、科技黑、清新绿、简约白）
2. **生成/编辑大纲**：JSON 格式大纲，可自由调整章节
3. **生成 PPT**：基于 `python-pptx` 渲染，支持封面、目录、内容页、结束页

### 历史记录

<p align="center">
  <img src="screenshots/history.png" alt="历史记录" width="700"/>
</p>

- 按会话聚合展示问答历史
- 会话详情弹窗展示完整问答对、思考过程、召回片段
- 支持清空个人历史（管理员可查看全部）

---

## 用户与权限

### 角色体系

| 角色 | 权限 |
|------|------|
| `admin` | 系统配置、用户管理、分组管理、查看全部历史、访问全部知识库 |
| `user` | 智能问答、知识库管理（自己的）、历史记录、文章/PPT 生成 |

### 分组机制

- 管理员可创建分组（如：产品组、技术组、销售组）
- 用户可属于多个分组
- 知识库可设置分组可见性，实现分组级别的知识隔离

### 知识库权限矩阵

| 权限 | 私有 | 全员共享 | 指定用户共享 |
|------|------|----------|--------------|
| 所有者 | ✅ 全部 | ✅ 全部 | ✅ 全部 |
| 管理员 | ❌ | ✅ 查看 | ✅ 查看 |
| 同分组用户 | ❌ | ✅ 查看 | 取决于设置 |
| 其他用户 | ❌ | ✅ 查看 | ❌ |

---

## 多模型管理

系统支持配置多个大模型，灵活切换：

<p align="center">
  <img src="screenshots/config.png" alt="系统配置" width="700"/>
</p>

**模型配置项**：
- 名称、Base URL、API Key、模型 ID
- 扩展参数（`extra_params`）：支持 JSON 格式传入 `max_tokens`、`top_p` 等额外参数
- 启用/禁用状态
- 默认模型标记

**兼容性**：
- 已验证兼容：OpenAI GPT-4、MiniMax、Qwen、DeepSeek、本地 GPUStack（vLLM）等
- 支持 `reasoning` / `reasoning_content` / `<think>` 标签三种思考过程提取方式

---

## API 接口

### 智能问答

```http
POST /api/chat/stream
Content-Type: application/json

{
  "question": "请介绍本系统的使用方法",
  "session_id": "sess_xxx",
  "kb_ids": [1, 2]
}
```

**SSE 响应格式**：

```
data: {"type": "retrieval", "chunks": [{"id": 1, "title": "...", "content": "...", "score": 0.95}]}

data: {"type": "reasoning", "delta": "首先，我需要理解用户的问题...", "done": false}

data: {"type": "content", "delta": "本系统是一个基于私有知识库的智能问答平台...", "done": false}

data: {"type": "done", "answer": "本系统是一个...", "reasoning": "首先，我需要..."}
```

### 其他核心 API

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/chat` | POST | 非流式问答 |
| `/api/knowledge-bases` | GET/POST | 知识库列表/创建 |
| `/api/knowledge-bases/<id>/knowledge` | GET/POST | 知识条目查询/添加 |
| `/api/knowledge-bases/<id>/import` | POST | 文件导入 |
| `/api/articles` | GET/POST | 文章列表/生成 |
| `/api/ppt` | POST | PPT 生成 |
| `/api/config` | GET/POST | 系统配置读写 |
| `/api/me` | GET | 当前用户信息 |

---

## 目录结构

```
llmwiki/
├── app.py                      # Flask 应用入口
├── run.py                      # 一键启动脚本
├── config.py                   # 全局配置
├── requirements.txt            # Python 依赖
├── llmwiki.db                  # SQLite 数据库（运行时生成）
│
├── database/                   # 数据库层
│   ├── db.py                   # 连接管理与表初始化
│   └── models.py               # 所有数据模型 CRUD
│
├── routes/                     # Flask 蓝图路由
│   ├── chat.py                 # 智能问答
│   ├── knowledge.py            # 知识库管理
│   ├── article.py              # 文章生成
│   ├── ppt.py                  # PPT 生成
│   ├── history.py              # 历史记录
│   ├── config_routes.py        # 系统配置与多模型管理
│   ├── auth.py                 # 认证与登录
│   ├── admin.py                # 用户/分组管理（管理员）
│
├── services/                   # 业务服务层
│   ├── rag_service.py          # RAG 核心编排
│   ├── llm_service.py          # 大模型调用封装
│   ├── embedding_service.py    # 向量生成服务
│   ├── chunk_service.py        # 文本分块
│   ├── article_service.py      # 文章生成与导出
│   ├── ppt_service.py          # PPT 生成
│   └── auth_service.py         # 认证与权限
│
├── templates/                  # Jinja2 HTML 模板
│   ├── base.html               # 基础布局
│   ├── index.html              # 智能问答
│   ├── knowledge.html          # 知识库管理
│   ├── article.html            # 文章生成向导
│   ├── article_list.html       # 文章列表
│   ├── ppt.html                # PPT 生成向导
│   ├── history.html            # 历史记录
│   ├── config.html             # 系统配置
│   ├── admin_users.html        # 用户管理
│   ├── admin_groups.html       # 分组管理
│   ├── profile.html            # 个人资料
│   └── login.html              # 登录页
│
├── static/                     # 静态资源
│   ├── css/style.css           # 全局样式
│   ├── js/common.js            # 公共 JS 工具
│   └── images/                 # 图片与图标
│
├── uploads/                    # 上传文件存储
├── screenshots/                # 系统截图
└── scripts/                    # 数据种子脚本
    └── seed_knowledge.py
```

---

## 开发计划

- [x] 多知识库管理
- [x] 流式问答与思考过程展示
- [x] 文章生成与 Word 导出
- [x] PPT 生成
- [x] 多模型配置管理
- [x] 用户分组与权限隔离
- [ ] WebSocket 替代 SSE（更高并发）
- [ ] 支持更多文件格式导入（PDF、Word、Excel）
- [ ] 知识库版本管理
- [ ] 问答评价与反馈收集
- [ ] 向量数据库支持（Milvus / Qdrant）

---

## 常见问题

### Q1: 思考过程不显示怎么办？

系统已兼容三种思考过程返回格式：
- `delta.reasoning`（如 Qwen 模型）
- `delta.reasoning_content`（如 DeepSeek 模型）
- `<think>...</think>` 标签（如部分指令微调模型）

如仍不显示，请检查：
1. 模型是否启用了思考过程输出
2. API 返回的数据格式（可通过浏览器开发者工具查看 SSE 流）

### Q2: Embedding API 不可用时如何工作？

系统内置降级机制：当 Embedding API 不可用时，自动切换为本地字符级 n-gram 哈希向量（基于 MD5 + L2 归一化）。虽然精度不如语义向量，但能保证基本检索功能可用。

### Q3: 如何接入本地部署的大模型？

在系统配置页添加模型，填写本地服务地址即可。例如：
- Base URL: `http://localhost:8000/v1`（vLLM）
- Base URL: `http://172.16.1.20:8889/v1`（GPUStack）

---

## 许可证

[MIT License](LICENSE)

---

<p align="center">
  如有问题或建议，欢迎提交 Issue 或 PR
</p>
