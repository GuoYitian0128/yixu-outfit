---
domain:
- nlp
- multi-modal
tags:
- 穿搭推荐
- Streamlit
- Qwen
- 智能体
license: MIT
deployspec:
- entry_file: app.py
---

# AI 个性化穿搭助手（算法 V4.0 · 衣序）

场景驱动的个性化穿搭推荐：**Qwen Plus 解析需求 → 算法 V4.0 从 1000 件单品库检索排序 → 组合 3 套造型**；
「我的衣橱」支持上传自己的衣服照片，**Qwen-VL 识别并确认后**给出互补单品与整套搭配方案。

界面为手账 / 画册造型板风格，四个页签：造型方案 · 服装画册 · 我的衣橱 · 收藏夹。

## 功能

| 能力 | 说明 |
|---|---|
| 文字咨询 | 输入场景/身材/季节/风格，解析成结构化需求，检索排序后生成 3 套造型 |
| 服装画册 | 1000 件单品按页浏览，可按当前需求重排，查看单品详情与加入衣橱 |
| 我的衣橱 | 上传单品照片 → Qwen-VL 识别品类/颜色/风格 → 人工确认后入库 |
| 搭配方案 | 基于已有衣橱给互补单品与整套方案，区分「已有单品 / 推荐单品」 |

## 运行所需环境变量（创空间「设置 → 环境变量」）

| 名称 | 必填 | 说明 |
|---|---|---|
| `DASHSCOPE_API_KEY` | 是 | 阿里云百炼（DashScope）API Key |
| `DASHSCOPE_BASE_URL` | 否 | 默认 `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `QWEN_VISION_MODEL` | 否 | 默认 `qwen3-vl-plus`（按账号可用模型调整） |
| `QWEN_TEXT_MODEL` | 否 | 默认 `qwen-plus` |

配置环境变量后需**重启空间**才生效。

## 目录结构

```
app.py                 Streamlit 入口（聊天咨询 + 页面组织）
scrapbook.py           手账风界面主体（画册、衣橱、收藏夹、造型卡片）
modules/               前端适配层：数据目录、造型组合、需求解析、衣橱能力
jiuxu/                 算法 V4.0：检索评分、互补单品、整套方案、图片识别
data/衣序_穿搭数据库_v2.sqlite   1000 件单品数据库（含图片）
requirements.txt       Python 依赖
ms_deploy.json         魔搭创空间部署配置
```

## 本地运行

```bash
pip install -r requirements.txt
streamlit run app.py
```

> 请勿把真实 API Key 写进代码或提交到仓库，统一用环境变量 / 平台密钥配置。