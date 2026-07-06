# AI 资讯早报 Agent

每日自动采集多平台 AI 资讯，通过智谱 GLM-4-Flash 生成中文摘要，自动写入微信公众号草稿箱。

## 功能特性
- 🔄 多源 RSS 抓取 + 正文抽取
- 🤖 GLM-4-Flash 智能摘要（JSON 结构化输出）
- 📝 自动渲染精美排版 Markdown → 微信兼容 HTML
- 📨 一键写入公众号草稿箱
- ⏰ APScheduler 定时调度

## 快速开始
1. `pip install -r requirements.txt`
2. `cp .env.example .env` 并填入 API Key
3. `python -m ai_news_agent.main`

## 项目结构
采用 src 目录布局，遵循 PyPA 推荐[8](@ref)。