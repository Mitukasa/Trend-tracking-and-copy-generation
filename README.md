# 🔥 Trend Tracking and Copy Generation

热点追踪 + AI文案生成 一体化工具

自动抓取多平台实时热点，AI 智能选题并生成多平台适配文案。

## ✨ 功能特性

- **热点抓取**：支持微博、百度、抖音、Bilibili、小红书 5 大平台
- **智能选题**：跨平台去重、热度评分、自动筛选 Top N 话题
- **两步法生成**：AI 先选题拟稿，再基于大纲生成文案（质量更高）
- **多平台文案**：微博短帖 / 小红书笔记 / 公众号文章 / 通用点评
- **可视化界面**：Web UI 配置 AI、选择平台、查看生成进度
- **定时执行**：支持每小时自动抓取 + 生成

## 🏗️ 系统架构

```
┌─────────────────────────────────────┐
│         前端 (Frontend)             │
│  templates/index.html               │
│  - HTML + CSS + JavaScript          │
│  - Bootstrap UI                     │
│  - 用户界面、交互、表单              │
│  - 调用后端 API                     │
└──────────────┬──────────────────────┘
               │ HTTP 请求 (API)
               ▼
┌─────────────────────────────────────┐
│         后端 (Backend)              │
│  web_app.py                         │
│  - Python HTTP 服务器               │
│  - RESTful API 接口                 │
│  - 配置管理、业务逻辑               │
└──────────────┬──────────────────────┘
               │ 调用
               ▼
┌─────────────────────────────────────┐
│         核心逻辑                     │
│  hot_topics_pipeline.py             │
│  - 热点抓取                         │
│  - AI 文案生成                      │
└─────────────────────────────────────┘
```

## 📁 项目结构

```
├── hot_topics_pipeline.py    # 主脚本（抓取+生成一体化）
├── web_app.py                # Web 可视化界面（后端）
├── config.json               # 运行参数配置
├── platforms.json            # 平台配置
├── .env.example              # 环境变量模板
├── requirements.txt          # Python 依赖
├── prompts/                  # AI Prompt 模板
│   ├── system.txt            # 系统人设
│   ├── draft.txt             # 选题拟稿模板
│   ├── weibo.txt             # 微博文案模板
│   ├── xiaohongshu.txt       # 小红书笔记模板
│   ├── wechat.txt            # 公众号文章模板
│   └── general.txt           # 通用点评模板
├── templates/
│   └── index.html            # Web 前端页面
├── static/                   # 静态资源
├── 热点/                     # 热点数据输出（运行时生成）
├── 生成内容/                 # 文案输出（运行时生成）
├── 一键运行.bat               # 命令行：抓取+生成
├── 运行定时模式.bat            # 命令行：每小时自动循环
└── 启动Web界面.bat             # Web：可视化操作
```

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 运行

#### 方式一：Web 可视化界面（推荐）

```bash
python web_app.py
```

浏览器打开 `http://localhost:5000`，在 "AI 配置" 页面填入你的 API 密钥即可使用。

> 💡 无需提前创建 `.env` 文件，前端配置会自动保存。

#### 方式二：命令行

需要先配置 `.env` 文件：

```bash
# Windows
copy .env.example .env

# Linux / macOS
cp .env.example .env
```

编辑 `.env`，填入你的 AI 服务商配置：

```ini
AI_API_KEY=sk-your-api-key
AI_BASE_URL=https://api.deepseek.com/v1
AI_MODEL=deepseek-chat
```

然后运行：

```bash
# 完整流程：抓取热点 + 生成文案
python hot_topics_pipeline.py

# 只生成文案（使用最新热点，跳过抓取）
python hot_topics_pipeline.py --skip-scrape

# 指定平台
python hot_topics_pipeline.py --platforms weibo,xiaohongshu
```

#### 方式三：Windows 一键启动

| 文件 | 功能 |
|------|------|
| `一键运行.bat` | 抓取热点 + 生成文案（单次） |
| `运行定时模式.bat` | 每小时自动循环执行 |
| `启动Web界面.bat` | 启动 Web 可视化界面 |

### 3. 支持的 AI 服务商

支持任何 OpenAI 兼容的服务商：
- **DeepSeek**: `https://api.deepseek.com/v1`
- **SiliconFlow**: `https://api.siliconflow.cn/v1`
- **Moonshot (Kimi)**: `https://api.moonshot.cn/v1`
- **阿里云 DashScope**: `https://dashscope.aliyuncs.com/compatible-mode/v1`

## 📝 输出示例

### 热点数据（`热点/` 目录）

```json
{
  "scrape_time": "20260612_141055",
  "platforms": {
    "weibo": {
      "platform": "微博热搜",
      "success": true,
      "count": 50,
      "data": [
        {
          "rank": 1,
          "title": "白鹿方六连辟谣",
          "hot_value": 2579322,
          "summary": "",
          "url": "https://s.weibo.com/weibo?q=..."
        }
      ]
    }
  }
}
```

### 生成文案（`生成内容/` 目录）

按日期分目录保存：

```
生成内容/20260612/
├── 141055_选题大纲.txt      # AI 选题思路
├── 141055_微博.txt          # 微博文案
├── 141055_小红书.txt        # 小红书笔记
├── 141055_微信公众号.txt     # 公众号文章
└── 141055_通用.txt          # 通用点评
```

## ⚙️ 配置说明

### config.json

```json
{
  "schedule": {
    "interval_minutes": 60,
    "active_hours": {"start": "08:00", "end": "23:00"}
  },
  "topic_selection": {
    "total_topics": 10,
    "exclude_keywords": ["广告", "推广"]
  },
  "generation": {
    "platforms": ["weibo", "xiaohongshu", "wechat", "general"]
  }
}
```

### platforms.json

自定义抓取平台：

```json
{
  "builtin": [
    {"key": "weibo", "name": "微博热搜", "enabled": true},
    {"key": "baidu", "name": "百度热搜", "enabled": true}
  ],
  "custom": []
}
```

## 🛠️ 技术栈

- **后端**：Python 3 + requests（内置 http.server，无外部框架依赖）
- **前端**：HTML5 + Bootstrap 5 + 原生 JavaScript
- **AI**：OpenAI 兼容 API（支持多服务商切换）
- **架构**：前后端分离，RESTful API

## 🤝 贡献者

- **Mitukasa** - 项目发起与开发
- **Claude** (Anthropic) - AI 辅助开发，参与架构设计、代码编写与调试

## 📄 License

GPL 3.0
