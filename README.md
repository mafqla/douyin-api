# Douyin API

基于 Flask 的抖音 Web 端接口服务，覆盖用户、视频、评论、弹幕、话题、搜索、音乐、合集、短剧、收藏、直播等 70+ 个只读接口，并内置混合签名方案。

[![Python](https://img.shields.io/badge/Python-3.7+-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.x-green.svg)](https://flask.palletsprojects.com/)
[![Signature](https://img.shields.io/badge/sign-bdms%20%2B%20pure%20a__bogus%20%2B%20websign-success.svg)](docs/API.md)

---

## ✨ 功能特性

- **混合签名方案**
  - 普通接口：默认使用 `lib/runtime/bdms`（真实 JSVMP 运行时）生成 a_bogus，失败时自动回退纯算法
  - `WEBSIGN_URIS` 接口：纯算法 a_bogus + secsdk `uifid / timestamp / x-secsdk-web-signature`
  - 纯算法 a_bogus 位于 `utils/abogus_pure.py`，移植自开源项目 [Johnserf-Seed/f2](https://github.com/Johnserf-Seed/f2)，与 query / UA / body / 时间戳绑定，不再依赖查表映射
- **登录态同步**
  - Cookie 保存在 `config/cookie.json`
  - `webid` / `s_v_web_id` 保存在 `config/browser_state.json`，支持从浏览器请求 URL 或 CDP 导出时自动同步
- **请求风控处理**
  - 统一浏览器 UA 与请求头指纹
  - 内置请求节流，避免高频请求触发风控
  - 部分接口自动走 `www-hj.douyin.com` 并补齐 `bd-ticket-guard-*` 请求头
- **完整文档**
  - [完整 API 文档](docs/API.md)
  - [用户接口文档](docs/user-api.md)
  - [视频接口文档](docs/video-api.md)

---

## 🚀 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置登录 Cookie

首次调用接口时会提示输入 Cookie；也可以手动把浏览器请求头里的 Cookie 写入：

```text
config/cookie.json
```

### 3. 启动服务

```bash
python app.py
```

或使用 Flask 命令：

```bash
python -m flask run --host=0.0.0.0 --port=3010
```

服务默认监听 `http://127.0.0.1:3010`。

### 4. 调用示例

```bash
curl "http://127.0.0.1:3010/aweme/v1/web/aweme/detail/?aweme_id=7722066617496068314"
curl "http://127.0.0.1:3010/aweme/v1/web/user/profile/other/?sec_user_id=MS4wLjABAAAA..."
curl "http://127.0.0.1:3010/aweme/v1/web/multi/aweme/detail/?aweme_ids=[7722066617496068314]"
curl "http://127.0.0.1:3010/aweme/v1/web/danmaku/list/?item_id=7722066617496068314&cursor=0&count=20"
curl "http://127.0.0.1:3010/aweme/v1/web/hot/search/list/"
```

---

## 🔐 登录态更新

如果重新登录或更换浏览器后 `webid` 发生变化，接口可能返回 `{}`，可任选一种方式更新：

```bash
# 方式一：从浏览器请求 URL 中提取 webid / s_v_web_id 更新
python tools/update_browser_state.py "<浏览器请求URL>"

# 方式二：通过 CDP 导出会话时自动同步（推荐）
python tools/export_session_auto.py
```

也可以直接手动修改 `config/browser_state.json` 中的 `webid` 与 `s_v_web_id`。

---

## 📚 接口文档

| 文档 | 说明 |
| --- | --- |
| [docs/API.md](docs/API.md) | **完整接口总览**（推荐先看这个） |
| [docs/user-api.md](docs/user-api.md) | 用户、关系、收藏、音乐、合集、短剧等接口 |
| [docs/video-api.md](docs/video-api.md) | 视频、评论、弹幕、话题、热搜视频、Feed 等接口 |
| [docs/INDEX.md](docs/INDEX.md) | 文档索引 |

### 接口模块概览

- **公共与搜索**：热搜榜、热搜词视频、搜索综合、搜索联想、推荐词、话题搜索、IP 归属地、省份列表、AB 参数、放映厅 Banner 等
- **用户与关系**：当前用户、其他用户主页、社交计数、用户设置、创作者面板、发布作品、喜欢、收藏、私密作品、关注/粉丝、关注分类、关注作者、访客记录、观看历史、稍后再看、关注 Feed 等
- **视频与弹幕**：视频详情、批量详情、相关推荐、长视频详情/元信息、评论、评论回复、弹幕分页、弹幕全量、弹幕配置、话题详情/作品、热搜词视频、壁纸、已看锚点、推荐 Feed、精选 Feed 等
- **音乐/合集/短剧**：音乐详情、音乐作品、音乐收藏、收藏夹、合集列表/详情/作品、短剧收藏/列表/详情/作品等
- **直播**：直播房间信息、直播关注 Feed、观看直播历史

> 详细参数与示例请查看 [docs/API.md](docs/API.md)。

---

## ⚠️ 注意事项

- 请勿随意调用写操作接口（如点赞 `commit/item/digg/`、评论发布、关注等），容易触发风控或导致 Cookie 失效
- 抖音网页接口会不定期升级风控与参数，若某接口返回 `{}`，请检查：
  1. `config/cookie.json` 登录态是否有效
  2. `config/browser_state.json` 中的 `webid` 是否与当前浏览器一致
  3. 业务参数（ID、游标等）是否完整有效
- 部分接口（如 `music/aweme`、`challenge/detail`、`challenge/aweme`、`hot/search/video/list`）受上游风控或参数完整性影响可能返回空对象，请以实际抓包参数为准

---

## 📁 文件结构

```text
├── README.md              # 项目简介及使用说明
├── requirements.txt       # 项目依赖
├── app.py                 # Flask 启动入口（端口 3010）
├── api/                   # 接口实现
│   ├── user.py            # 用户/关系/收藏/音乐/短剧等
│   ├── video.py           # 视频/评论/弹幕/长视频/壁纸等
│   ├── search.py          # 搜索/话题/热搜视频等
│   ├── common_api.py      # 公共配置/地区/AB 参数等
│   ├── recommend.py       # 推荐 Feed
│   ├── live_api.py        # 直播接口
│   └── direct_api.py      # 无前缀直连接口
├── utils/
│   ├── request.py         # 请求封装、混合签名、节流
│   ├── abogus_pure.py     # 纯算法 a_bogus（移植自 f2）
│   └── ...
├── lib/
│   ├── runtime/           # bdms / secsdk websign JS 运行时
│   └── reverse/           # 逆向分析材料
├── docs/                  # 接口文档
│   ├── API.md             # 完整 API 文档
│   ├── user-api.md        # 用户接口文档
│   ├── video-api.md       # 视频接口文档
│   └── INDEX.md           # 文档索引
├── tools/                 # 会话导出、浏览器状态更新等工具
├── config/                # cookie.json / browser_state.json
└── tests/                 # 测试脚本
```

---

## 👤 署名与致谢

- 原始项目作者：`erma0` / `mafqla`
- a_bogus 纯算算法参考开源项目：[Johnserf-Seed/f2](https://github.com/Johnserf-Seed/f2)（Apache-2.0）
- 接口补充、签名方案升级与文档整理：**Doubao**

---

## 贡献

欢迎提交 Issue 或 PR 补充新的网页接口与参数说明。