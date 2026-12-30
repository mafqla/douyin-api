# Douyin API

基于 Flask 的抖音 Web 端接口服务，覆盖用户、视频、评论、弹幕、话题、搜索、音乐、合集、短剧、收藏、通知、直播等接口，并内置混合签名方案。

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
  - Cookie 保存在本地 `config/cookie.json`（已加入 `.gitignore`，禁止提交）
  - 设备级参数 `webid` / `s_v_web_id` 保存在项目根目录 `.env`（已加入 `.gitignore`，禁止提交），可复制 `.env.example` 为 `.env` 填写
  - 内置抖音扫码登录 / 短信登录接口，登录成功后自动更新本地 Cookie
- **消息通知**
  - 支持通知列表、未读数、通知详情、点赞通知用户列表、删除通知（写操作）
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

### 2. 配置登录 Cookie 与设备参数

Cookie 保存在本地 `config/cookie.json`（已加入 `.gitignore`，不会提交到 GitHub）；首次调用接口时也可按提示输入 Cookie。

`webid` / `s_v_web_id` 等设备参数放在项目根目录 `.env`（同样已被忽略）：

```bash
cp .env.example .env
```

```dotenv
DOUYIN_WEBID=...
DOUYIN_S_V_WEB_ID=...
```

旧版本地 `config/browser_state.json` 不再跟踪，仍兼容读取，但禁止提交。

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

# 通知未读数与通知列表
curl "http://127.0.0.1:3010/aweme/v1/web/notice/count/"
curl "http://127.0.0.1:3010/aweme/v1/web/notice/?notice_group=all&count=10&is_mark_read=0"
```

### 5. Docker 运行

GitHub Actions 会在推送到 `main` 或 `v*` 标签时自动构建镜像，并推送到 GitHub Container Registry：

```bash
docker pull ghcr.io/mafqla/douyin-api:latest

docker run -d --name douyin-api -p 3010:3010 \
  -v "$(pwd)/config/cookie.json:/app/config/cookie.json" \
  -e DOUYIN_WEBID="<你的webid>" \
  -e DOUYIN_S_V_WEB_ID="<你的verifyFp>" \
  ghcr.io/mafqla/douyin-api:latest
```

> Cookie 文件不随镜像打包，需通过挂载提供；`DOUYIN_WEBID` / `DOUYIN_S_V_WEB_ID` 通过环境变量传入。`.github/workflows/docker-build.yml` 负责自动构建与推送。

---

## 🔌 供其他项目调用（MCP / Skill）

### MCP（推荐）

项目内置零第三方依赖的 MCP stdio 服务 `mcp_server.py`，代理本地 `douyin-api` HTTP 服务。在另一个项目的 MCP 客户端（Claude Desktop / Cursor 等）中配置：

```json
{
  "mcpServers": {
    "douyin-api": {
      "command": "python",
      "args": ["<path-to-douyin-api>/mcp_server.py"],
      "env": {
        "DOUYIN_API_BASE": "http://127.0.0.1:3010"
      }
    }
  }
}
```

使用前确保 douyin-api 服务已启动（`python app.py` 或 Docker 容器）。MCP 提供工具：

`douyin_health`、`douyin_video_detail`、`douyin_user_profile`、`douyin_user_posts`、`douyin_search`、`douyin_comments`、`douyin_hot_search`、`douyin_danmaku`、`douyin_notice_count`、`douyin_notice_list`、`douyin_notice_detail`、`douyin_notice_digg_list`、`douyin_get`（通用只读 GET）。

### Skill

`skills/douyin-api/SKILL.md` 是可直接复制到其他项目或 Agent 技能目录的 Skill，包含服务地址、常用接口表、curl 示例和 MCP 配置说明。

---

## 🔐 登录态更新

如果重新登录或更换浏览器后 `webid` 发生变化，接口可能返回 `{}`，可任选一种方式更新：

```bash
# 方式一：从浏览器请求 URL 中提取 webid / s_v_web_id 更新
python tools/update_browser_state.py "<浏览器请求URL>"

# 方式二：通过 CDP 导出会话时自动同步（推荐）
python tools/export_session_auto.py
```

也可以直接手动修改 `.env` 中的 `DOUYIN_WEBID` 与 `DOUYIN_S_V_WEB_ID`。

登录接口（需要无 Cookie 的环境获取登录二维码）：

```bash
# 获取登录二维码（data.qrcode 为 PNG base64）与 data.token
curl "http://127.0.0.1:3010/aweme/v1/web/passport/web/get_qrcode/"
# 轮询扫码状态
curl "http://127.0.0.1:3010/aweme/v1/web/passport/web/check_qrconnect/?token=<data.token>"
# 检查当前登录账号
curl "http://127.0.0.1:3010/aweme/v1/web/passport/account/info/v2/"
```

无前缀别名同样可用（如 `/passport/web/get_qrcode/`）；登录流程接口使用匿名会话，不会携带本地已登录 Cookie 请求二维码（避免返回安全校验二维码）；短信登录 `send_code` / `sms_login` 为写操作，请谨慎调用。详见 [docs/API.md](docs/API.md#七登录接口新增)。

> **扫码登录注意事项**：扫码登录拿到的是 passport 会话 Cookie，不包含真实浏览器 security-sdk 登记的高风险票据；`profile/self`、综合搜索、作品列表通常正常，但喜欢列表 `aweme/favorite/` 可能返回 HTTP 200 空 body（响应头 `x-vc-bdturing-parameters` 为滑块验证），直播搜索可能返回 `search_nil_info.search_nil_type=verify_check`。这不是 `a_bogus`/websign 签名错误。
>
> - 后端在扫码确认登录后会后台尝试用独立无头 Edge 初始化 security-sdk 票据（`DOUYIN_SECURITY_TICKET_BOOTSTRAP=0` 可关闭；遇到验证码会自动中止，不操作日常 Edge）。
> - 更稳妥的做法是同步当前浏览器会话：从日常 Edge 的 `aweme/favorite/` 请求头复制完整 Cookie 到 `.tmp/browser_cookie.txt`，Console 导出 `security-sdk/*`、`__tea_cache_tokens*` localStorage 到 `.tmp/browser_local_storage.json`，然后运行：
>
> ```powershell
> .\.venv\Scripts\python.exe .\tools\sync_browser_session.py
> ```
>
> 该脚本会调用 `POST /aweme/v1/web/passport/browser/sync/` 合并写入 `config/cookie.json`、`lib/reverse/websign_env.json` 并刷新运行时。完整说明见 [docs/API.md](docs/API.md#扫码登录的限制与浏览器会话同步重要)。

---

## 📚 接口文档

| 文档 | 说明 |
| --- | --- |
| [docs/API.md](docs/API.md) | **完整接口总览**（推荐先看这个） |
| [docs/user-api.md](docs/user-api.md) | 用户、关系、收藏、音乐、合集、短剧等接口 |
| [docs/video-api.md](docs/video-api.md) | 视频、评论、弹幕、话题、热搜视频、Feed 等接口 |
| [docs/INDEX.md](docs/INDEX.md) | 文档索引 |

### 接口模块概览

- **登录**：扫码登录二维码获取/轮询、当前账号信息、短信验证码发送与登录、浏览器当前会话 Cookie + security-sdk 票据同步
- **通知**：通知列表（全部/评论/@/点赞/粉丝/弹幕）、未读数、通知详情、点赞通知用户列表、删除通知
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
  2. `.env` 中的 `DOUYIN_WEBID` 是否与当前浏览器一致
  3. 业务参数（ID、游标等）是否完整有效
- 部分接口（如 `music/aweme`、`challenge/detail`、`challenge/aweme`、`hot/search/video/list`）受上游风控或参数完整性影响可能返回空对象，请以实际抓包参数为准

---

## 📁 文件结构

```text
├── README.md              # 项目简介及使用说明
├── requirements.txt       # 项目依赖
├── app.py                 # Flask 启动入口（端口 3010）
├── mcp_server.py          # 零依赖 MCP stdio 服务（供其他项目调用）
├── skills/
│   └── douyin-api/
│       └── SKILL.md       # 可复制到其他项目的 douyin-api Skill
├── .env.example           # 敏感配置模板（复制为 .env，.env 不提交）
├── api/                   # 接口实现
│   ├── user.py            # 用户/关系/收藏/音乐/短剧等
│   ├── video.py           # 视频/评论/弹幕/长视频/壁纸等
│   ├── search.py          # 搜索/话题/热搜视频等
│   ├── common_api.py      # 公共配置/地区/AB 参数等
│   ├── recommend.py       # 推荐 Feed
│   ├── live_api.py        # 直播接口
│   ├── login.py           # 抖音扫码/短信登录接口
│   ├── notice.py          # 通知列表/未读数/详情/点赞列表/删除接口
│   └── direct_api.py      # 无前缀直连接口（含登录别名）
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
├── config/                # 本地兼容 cookie.json / browser_state.json（均不提交）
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