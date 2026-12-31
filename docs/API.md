# 抖音 Web API 完整接口文档

> 本文档覆盖当前项目已实现的全部接口（共 80+ 个路由），按功能模块分类。
> 文档整理与接口补充：**Doubao**
> 最后更新：2026-12-30

## 基本信息

- 服务地址：`http://127.0.0.1:3010`
- 默认前缀：`/aweme/v1/web`
- 项目同时把 `api` 蓝图挂载到 `/aweme/v2/web`（例如 `POST /aweme/v2/web/module/feed/`）
- 直接访问接口：`/webcast/web/feed/follow/`（无前缀）
- 登录态：Cookie 从本地 `config/cookie.json` 读取（已被 `.gitignore` 忽略，禁止提交）；设备参数 `webid` / `s_v_web_id` 从 `.env` 读取 `DOUYIN_WEBID` / `DOUYIN_S_V_WEB_ID`（`.env` 同样不提交）
- 通用参数由 `utils/request.py` 自动补充（`device_platform`、`aid`、`version_code`、`webid`、`verifyFp`、`fp`、`msToken` 等），调用方只需传业务参数
- 返回值：上游接口原始 JSON；通常 `status_code=0` 表示成功，若返回 `{}` 通常是登录态/签名/风控或参数不完整

### 签名说明

- 普通接口：默认使用 `lib/runtime/bdms`（真实 JSVMP 运行时）生成 a_bogus；失败回退纯算法
- WEBSIGN 接口：使用纯算法 a_bogus + secsdk `uifid/timestamp/x-secsdk-web-signature`
- 纯算法 a_bogus 位于 `utils/abogus_pure.py`，移植自开源项目 [Johnserf-Seed/f2](https://github.com/Johnserf-Seed/f2)，与 query / UA / body / 时间戳绑定
- 需要额外 `web2` 域名的接口（如用户主页、喜欢列表）会自动走 `www-hj.douyin.com` 并补齐 `bd-ticket-guard-*` 请求头
- 高风控接口（如 `aweme/favorite` 喜欢列表、`live/search` 直播搜索）要求 **Cookie 与浏览器 security-sdk 票据来自同一真实浏览器会话**；仅靠扫码登录拿到的 passport 会话 Cookie 可能被下发滑块验证（HTTP 200 空 body + `x-vc-bdturing-parameters`）或 `search_nil_info.search_nil_type=verify_check`，详见「七、登录接口」中的扫码登录说明

### 请求节流与域名轮换

- 签名为常驻进程：`lib/runtime/sign_server_bdms.js` / `sign_server_websign.js` 以行协议复用同一 node 进程，单次签名从 ~0.35s 降到 ~0.02s；进程不可用时自动回退到一次性 `node` 子进程
- 节流：默认全局间隔 0.15s、敏感接口 0.5s（`profile/self|other`、`aweme/post`、`aweme/favorite`、`locate/post`），Flask 多线程下只预约发送时刻、不在锁内睡眠；上游返回空 body 时惩罚系数翻倍把间隔放大（最多 8 倍），正常返回后逐步恢复，可用 `DOUYIN_MIN_REQUEST_INTERVAL`、`DOUYIN_SLOW_URI_INTERVAL` 调整
- 短缓存：GET 读接口结果默认缓存 3s（`DOUYIN_RESPONSE_CACHE_TTL`，设为 0 关闭），写接口（点赞、关注、弹幕增删等）不缓存；缓存键不带域名（www / www-hj 共用），并忽略 `locate_query=false` 时无影响的 `locate_item_id` / `locate_item_cursor` 等定位字段
- 预热：`user/profile/other` 成功后会在后台预取该用户作品第一页（`DOUYIN_POST_PREFETCH_TTL`，默认缓存 20s），前端从主页切到作品 tab 时直接命中缓存
- 域名轮换：`aweme/post`、`aweme/favorite`、`locate/post` 在 `www` 与 `www-hj(web2)` 之间交替请求；某域名返回 200 + 空 body 时立即换另一个域名重试，并让该域名对该接口冷却一段时间（`DOUYIN_HOST_COOLDOWN`，默认 120s），冷却期内直接使用另一个域名
- 上游用 `status_code` 表达的参数/业务错误（如 `UserId不合法`）不算域名失效，会原样返回，不触发切换
- 补试：一轮下来仍没有有效数据时，等 1.5~2.5s 整体再试一轮（上游风控多是瞬时的），可用 `getJSONAuto(retries=)` 调整
- 缓存：`user/profile/other` 结果默认缓存 120s（`DOUYIN_PROFILE_CACHE_TTL`，设为 0 关闭），避免前端重复进入主页时反复打上游
- 两个域名都拿不到有效数据时，接口返回 `502` + `{"error": "upstream returned empty data"}`，不再静默返回 `{}`

---

## 一、公共与搜索接口

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/seo/inner/link/` | 底部栏推荐词 | 无 |
| GET | `/aweme/v1/web/emoji/list/` | 表情列表 | 无 |
| GET | `/aweme/v1/web/im/resources/emoticon/trending` | 收藏/自定义表情 | `cursor`、`count` |
| GET | `/aweme/v1/web/hot/search/list/` | 搜索框热搜榜 | 无 |
| GET | `/aweme/v1/web/hot/search/video/list/` | 热搜词相关视频（新增） | `keyword`、`sentence_id`、`cursor`、`count` |
| GET | `/aweme/v1/web/home/channel/setting/` | 精选页频道标签 | 无 |
| GET | `/aweme/v1/web/query/user/` | 当前请求设备/用户查询信息（新增） | 无 |
| GET | `/aweme/v1/web/query/ip/location/` | 当前 IP 归属地（新增） | 无 |
| GET | `/aweme/v1/web/area/province/list/` | 省份列表（新增） | 无 |
| GET | `/aweme/v1/web/ab/params/` | AB 实验参数（新增） | 无 |
| GET | `/aweme/v1/web/lvideo/theater/banner/` | 放映厅剧场 Banner（新增） | 无 |
| GET | `/aweme/v1/web/lvideo/spring/list/` | 放映厅活动列表（新增） | 无 |
| GET | `/aweme/v1/web/fancy/qrcode/info/` | 生成分享/登录二维码 | `app_name`、`schema_type`、`object_id`、`qrcode_type` |
| GET | `/aweme/v1/web/api/suggest_words/` | 搜索推荐词 | `query`、`count`、`from_group_id` |
| GET | `/aweme/v1/web/search/sug/` | 搜索联想词 | `keyword`、`source`、`from_group_id` |
| GET | `/aweme/v1/web/general/search/single/` | 综合搜索 | `keyword`、`offset`、`count`、`filter_selected`、`is_filter_search`、`list_type` |
| GET | `/aweme/v1/web/challenge/search/` | 话题/挑战搜索（新增） | `keyword`、`cursor`、`count`、`search_source`、`query_correct_type` |

### 搜索示例

```bash
curl "http://127.0.0.1:3010/aweme/v1/web/general/search/single/?keyword=海口&offset=0&count=10&list_type=single&is_filter_search=0"
```

`filter_selected` 为 JSON 字符串，可指定：

- `sort_type`: `0` 综合排序、`1` 最新发布、`3` 最多点赞
- `public_time`: `0` 不限、`1` 一天内、`7` 一周内、`180` 半年内
- `filter_duration`: `""` 不限、`"0-1"` 1 分钟以下、`"1-5"` 1-5 分钟、`"5-10000"` 5 分钟以上
- `search_range`: `"0"` 不限、`"3"` 关注的人、`"1"` 最近看过、`"2"` 还未看过
- `content_type`: `"0"` 不限、`"1"` 视频、`"2"` 图文

---

## 二、用户与关系接口

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/user/profile/self/` | 当前登录用户信息 | 无 |
| GET | `/aweme/v1/web/user/profile/other/` | 其他用户信息（走 `www`，无 `user` 时返回 502 说明） | `sec_user_id` |
| GET | `/aweme/v1/web/social/count/` | 社交关系计数（新增） | `sec_user_id`（可选）、`source`（可选；网页端侧边栏状态传 `6`，返回分组 38/40/41/53） |
| GET | `/aweme/v1/web/user/settings/` | 当前用户设置（新增） | 无 |
| GET | `/aweme/v1/web/user/dashboard/` | 创作者面板入口/权限信息（新增） | 无 |
| GET | `/aweme/v1/web/aweme/post/` | 用户发布作品列表（www/web2 轮换） | `sec_user_id`、`count`、`max_cursor`、`need_time_list`、`locate_query` |
| GET | `/aweme/v1/web/aweme/favorite/` | 用户喜欢/收藏作品列表（www/web2 轮换） | `sec_user_id`、`count`、`max_cursor`、`min_cursor` |
| GET | `/aweme/v1/web/aweme/listcollection/` | 用户收藏作品列表 | `count`、`cursor` |
| GET | `/aweme/v1/web/private/aweme/` | 当前用户私密作品 | `min_cursor`、`max_cursor`、`count` |
| GET | `/aweme/v1/web/locate/post/` | 定位用户作品列表（www/web2 轮换） | `sec_user_id`、`max_cursor`、`locate_item_id`、`locate_item_cursor`、`locate_query`、`count` |
| GET | `/aweme/v1/web/home/search/item/` | 用户主页内搜索作品 | `search_channel`、`keyword`、`from_user`、`count`、`offset` |
| GET | `/aweme/v1/web/user/following/list/` | 用户关注列表 | `sec_user_id`、`count`、`offset`、`source_type`、`min_time`、`max_time` |
| GET | `/aweme/v1/web/user/follower/list/` | 用户粉丝列表 | `sec_user_id`、`count`、`offset`、`source_type`、`min_time`、`max_time` |
| GET | `/aweme/v1/web/user/following/category/count/` | 关注分类计数（新增） | `sec_user_id`（可选） |
| GET | `/aweme/v1/web/user/following/author/` | 关注的作者列表（新增） | `sec_user_id`、`cursor`、`count` |
| GET | `/aweme/v1/web/im/spotlight/relation/` | 关系列表（互关/关注/粉丝） | `count`、`min_time`、`max_time` |
| GET | `/aweme/v1/web/familiar/atlist/` | 朋友页 @ 列表 | `cursor`、`count`、`scene`、`group_id` |
| GET | `/aweme/v1/web/view/user/visited/list/` | 主页访客记录 | `count`、`cursor` |
| GET | `/aweme/v1/web/history/read/` | 观看历史 | `count`、`cursor` |
| GET | `/aweme/v1/web/lvideo/query/history/` | 放映厅观看历史 | `cursor`、`count` |
| GET | `/aweme/v1/web/watchlater/list/` | 稍后再看列表 | `offset`、`list_type`、`operate_type` |
| GET | `/aweme/v1/web/webcast/feed/` | 观看的直播历史 | `max_time` |
| GET | `/aweme/v1/web/follow/feed/` | 关注页 Feed | `cursor`、`level`、`count`、`pull_type`、`refresh_type`、`aweme_ids`、`room_ids` |

### 用户信息示例

```bash
curl "http://127.0.0.1:3010/aweme/v1/web/user/profile/other/?sec_user_id=MS4wLjABAAAA..."
```

> 说明：`user/profile/other/` 实测在 `www.douyin.com` 上能正常返回完整 `user`，而 `www-hj.douyin.com`（`web2`）会返回 HTTP 200 + 空 body。该接口已改回走 `www`；上游没返回 `user` 时接口返回 502 与 `{"error": "upstream returned empty profile"}`，不再静默返回 `{}`；若上游给出 `UserId不合法` 之类的错误，则原样透出。

---

## 三、视频、评论与弹幕接口

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/aweme/detail/` | 视频详情 | `aweme_id` |
| GET | `/aweme/v1/web/multi/aweme/detail/` | 批量视频详情（新增） | `aweme_ids`（JSON 数组或逗号分隔）、`request_source` |
| GET | `/aweme/v1/web/aweme/related/` | 相关推荐视频 | `aweme_id`、`count`、`filterGids`、`refresh_index` |
| GET | `/aweme/v1/web/long/video/detail/` | 长视频详情（新增） | `aweme_id` 或 `vid` |
| GET | `/aweme/v1/web/long/video/meta/` | 长视频元信息（新增） | `aweme_id` 或 `vid` |
| GET | `/aweme/v1/web/comment/list/` | 视频评论列表 | `aweme_id`、`cursor`、`count` |
| GET | `/aweme/v1/web/comment/list/reply/` | 评论回复列表 | `item_id`、`comment_id`、`cursor`、`count` |
| GET | `/aweme/v1/web/danmaku/list/` | 弹幕分页列表（新增） | `item_id`（兼容 `aweme_id`）、`cursor`、`count` |
| GET | `/aweme/v1/web/danmaku/get_v2/` | 弹幕全量/旧版接口（新增） | `item_id`（兼容 `aweme_id`）、`duration`、`enable_topic` |
| GET | `/aweme/v1/web/danmaku/conf/get/` | 弹幕配置（新增） | `aweme_id`（兼容 `item_id`） |
| GET | `/aweme/v1/web/wallpaper/item/` | 壁纸作品信息（新增） | `aweme_id` |
| GET | `/aweme/v1/web/watched/anchors/` | 已看作品锚点信息（新增） | `aweme_id` |
| GET | `/aweme/v1/web/challenge/detail/` | 话题详情（新增） | `ch_id` 或 `cid` |
| GET | `/aweme/v1/web/challenge/aweme/` | 话题下的视频列表（新增） | `ch_id`、`cursor`、`offset`、`count`、`query_type`、`sort_type` |
| GET | `/aweme/v1/web/module/feed/` | 精选页瀑布流（POST 到 `/aweme/v2/web/module/feed/`） | `count`、`tag_id`、`refresh_index`、`presented_ids`、`filter_gids` |
| GET | `/aweme/v1/web/tab/feed/` | 推荐页 Feed | `count`、`refresh_index` |
| GET | `/aweme/v1/web/web/tab/feed/` | 推荐页 Feed（兼容旧路径） | `count`、`refresh_index` |
| GET | `/aweme/v1/web/commit/item/digg/` | ⚠️ 点赞/取消点赞（写操作，勿随意测试） | `aweme_id`、`type`、`item_type` |

### 批量视频详情示例

```bash
curl "http://127.0.0.1:3010/aweme/v1/web/multi/aweme/detail/?aweme_ids=[7722066617496068314]"
curl "http://127.0.0.1:3010/aweme/v1/web/multi/aweme/detail/?aweme_ids=7722066617496068314,7722066617496068315"
```

### 弹幕示例

```bash
curl "http://127.0.0.1:3010/aweme/v1/web/danmaku/list/?item_id=7722066617496068314&cursor=0&count=20"
curl "http://127.0.0.1:3010/aweme/v1/web/danmaku/get_v2/?item_id=7722066617496068314&duration=60000&enable_topic=0"
curl "http://127.0.0.1:3010/aweme/v1/web/danmaku/conf/get/?aweme_id=7722066617496068314"
```

---

## 四、音乐、合集、收藏与短剧接口

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/music/detail/` | 音乐详情 | `music_id` |
| GET | `/aweme/v1/web/music/aweme/` | 音乐下的视频列表（新增） | `music_id`、`cursor`、`count` |
| GET | `/aweme/v1/web/music/listcollection/` | 用户收藏的音乐 | `count`、`cursor` |
| GET | `/aweme/v1/web/collects/list/` | 收藏夹列表 | `count`、`cursor` |
| GET | `/aweme/v1/web/collects/video/list/` | 收藏夹内视频列表 | `collects_id`、`count`、`cursor` |
| GET | `/aweme/v1/web/mix/list/` | 用户创建的合集 | `sec_user_id`、`count`、`cursor` |
| GET | `/aweme/v1/web/mix/detail/` | 合集详情 | `mix_id` |
| GET | `/aweme/v1/web/mix/aweme/` | 合集作品列表 | `mix_id`、`cursor`、`count` |
| GET | `/aweme/v1/web/mix/listcollection/` | 用户收藏的合集 | `count`、`cursor` |
| GET | `/aweme/v1/web/series/collections/` | 用户收藏的短剧 | `count`、`cursor` |
| GET | `/aweme/v1/web/series/list/` | 用户创建的短剧列表 | `sec_user_id`、`count`、`cursor` |
| GET | `/aweme/v1/web/series/detail/` | 短剧/系列详情（新增） | `series_id` |
| GET | `/aweme/v1/web/series/aweme/` | 短剧/系列视频列表（新增） | `series_id`、`cursor`、`count` |

> 部分接口（如 `music/aweme`、`challenge/detail`、`challenge/aweme`、`hot/search/video/list`、`series/aweme`）受抖音风控、音乐/短剧 ID 有效性或参数完整性影响，可能返回空对象 `{}` 或 `status_code=5`，属于上游接口行为；调用时请确保传入真实有效的 ID 与完整 Cookie。

---

## 五、直播接口

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/webcast/room/info_by_scene/` | 通过房间 ID 获取直播推流/房间信息 | `room_id` |
| GET | `/webcast/web/feed/follow/` | 直播关注页 Feed（无前缀直连接口） | `scene`（默认 `aweme_pc_follow_top`） |
| GET | `/aweme/v1/web/webcast/feed/` | 观看的直播历史 | `max_time` |

---

## 六、路由前缀说明

`api/__init__.py` 中的蓝图在 `app.py` 中同时注册到：

- `/aweme/v1/web`（默认接口前缀）
- `/aweme/v2/web`（精选页模块接口使用）

因此除特别说明外，上述 `/aweme/v1/web/...` 路径都可以把前缀替换为 `/aweme/v2/web/...` 访问。

---

## 七、登录接口（新增）

登录相关接口代理抖音 passport 登录流程，同时提供无前缀别名（如 `http://127.0.0.1:3010/passport/web/get_qrcode/`）。登录成功后返回的 `Set-Cookie`（含 `sessionid` 等）会自动写回本地 `config/cookie.json`（已被 `.gitignore` 忽略，不会提交到 Git）。

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/passport/web/get_qrcode/` | 获取扫码登录二维码（`data.qrcode` 为 PNG 的 base64，`data.token` 用于轮询） | `next`（可选，默认 `https://www.douyin.com/`） |
| GET | `/aweme/v1/web/passport/web/check_qrconnect/` | 轮询扫码登录状态 | `token`（必填，来自 `get_qrcode`）、`next`（可选） |
| GET | `/aweme/v1/web/passport/account/info/v2/` | 获取当前登录账号信息（检查登录态） | 无 |
| POST | `/aweme/v1/web/passport/web/send_code/` | 发送短信验证码（⚠️ 写操作，会真实发送短信） | `mobile`（必填）、`type`（默认 `7`） |
| POST | `/aweme/v1/web/passport/web/sms_login/` | 短信验证码登录（⚠️ 写操作，成功后更新本地 Cookie） | `mobile`、`code`（必填）、`type`（默认 `7`）、`need_frozen_user`（默认 `0`） |
| POST | `/aweme/v1/web/passport/browser/sync/` | 同步浏览器当前登录会话（Cookie + security-sdk localStorage）到后端并刷新运行时 | `cookies`（必填，dict / Cookie 字符串 / CDP cookies 列表）、`localStorage`（可选）、`ua`（可选） |

### 扫码登录示例

```bash
# 1. 获取二维码：把 data.qrcode 拼成 data:image/png;base64,<qrcode> 即可展示
curl "http://127.0.0.1:3010/aweme/v1/web/passport/web/get_qrcode/"

# 2. 使用第 1 步返回的 data.token 轮询扫码状态
curl "http://127.0.0.1:3010/aweme/v1/web/passport/web/check_qrconnect/?token=<data.token>"

# 3. 登录后检查当前账号
curl "http://127.0.0.1:3010/aweme/v1/web/passport/account/info/v2/"
```

> 说明：登录流程接口（`get_qrcode` / `check_qrconnect` / `send_code` / `sms_login`）使用独立的匿名登录会话，不会携带本地已登录的 `sessionid`，避免抖音把二维码请求识别为已登录环境而返回 `is_frontier=true` 的安全校验二维码；登录成功后仍会把新 Cookie 合并并保存到本地 `config/cookie.json`。`send_code` / `sms_login` 属于真实发送短信与登录的写操作，默认测试不要调用；若 `check_qrconnect` 在风险环境下仍返回 `error_code=4031`，可改用短信登录或直接在浏览器登录后导出 Cookie。

### 扫码登录的限制与浏览器会话同步（重要）

扫码登录成功后，后端拿到的是 passport 会话 Cookie（`sessionid`、`sid_guard`、`ttwid`、`UIFID` 等），**不包含或不一定包含真实浏览器 security-sdk 登记的高风险票据**（`bd_ticket_guard_ticket`、`bd_ticket_guard_ts_sign_id`、`bd_ticket_guard_client_data`、`bd_ticket_guard_client_data_v2`、`_bd_ticket_crypt_cookie` 等）：

- `user/profile/self/`、综合搜索 `general/search/single/`、`aweme/post/` 等普通接口通常可用；
- 喜欢列表 `aweme/favorite/` 可能返回 HTTP 200 空 body，响应头带 `x-vc-bdturing-parameters`（解码后为滑块验证 `type=verify, subtype=slide`）；
- 直播搜索 `live/search/` 可能返回 `data=[]` 且 `search_nil_info.search_nil_type=verify_check`；
- 这类失败不是 `a_bogus` 签名错误（移除 websign 会得到 403 Argus，带 websign 则是风控校验），也不是参数缺失，补请求头无法绕过。

#### 自动补齐（扫码登录后）

`check_qrconnect` 确认登录并保存 Cookie 后，若检测到缺少 `bd_ticket_guard_*` 字段，后端会在后台线程执行 `utils/browser_session_sync.py` 的 `bootstrap_ticket_guard_headless()`：

1. 启动独立临时 profile 的无头 Edge（**不连接、不关闭、不操作用户日常 Edge**）；
2. 注入新扫码 Cookie 和当前 localStorage，访问 `https://www.douyin.com/`；
3. 等待 security-sdk 写入 `bd_ticket_guard_ticket` / `bd_ticket_guard_ts_sign_id` 并回写到 `config/cookie.json`、`lib/reverse/websign_env.json`；
4. 如果无头 Edge 触发验证码则中止并保持现有 Cookie 不变，不影响登录接口返回。

该过程可用环境变量关闭：

```bash
DOUYIN_SECURITY_TICKET_BOOTSTRAP=0
```

#### 手动同步当前浏览器会话（推荐，和 GitHub 开源项目做法一致）

最稳妥的方式是复用日常浏览器已经登录好的 Cookie（含 HttpOnly `sessionid`）和 security-sdk localStorage。开源项目 `cv-cat/DouYin_Spider` 也是依赖浏览器 localStorage 中的 `security-sdk/s_sdk_sign_data_key/web_protect`、`security-sdk/s_sdk_cert_key` 生成只读 `bd-ticket-guard` 请求头，而不是在后端重新创建一个空票据会话。

1. 在日常 Edge 打开 `https://www.douyin.com/user/self?showTab=like`；
2. `F12 -> Network` 筛选 `favorite`，刷新后点开 `aweme/v1/web/aweme/favorite/` 请求，把 `Request Headers` 中完整的 `Cookie` 值保存到 `.tmp/browser_cookie.txt`；
3. 在页面 Console 执行并把结果保存到 `.tmp/browser_local_storage.json`：

```js
copy(JSON.stringify(Object.fromEntries(Object.entries(localStorage).filter(([k]) =>
  k.startsWith('security-sdk/') || k.startsWith('__tea_cache_tokens')
))))
```

4. 运行同步脚本（需要后端 3010 已启动）：

```powershell
.\.venv\Scripts\python.exe .\tools\sync_browser_session.py
```

也可以直接调用同步接口：

```bash
POST http://127.0.0.1:3010/aweme/v1/web/passport/browser/sync/
Content-Type: application/json

{
  "cookies": "<完整 Cookie 字符串或对象>",
  "localStorage": {
    "security-sdk/s_sdk_sign_data_key/web_protect": "...",
    "security-sdk/s_sdk_cert_key": "..."
  },
  "ua": "..."
}
```

返回 `has_sessionid: true` 且 `has_ticket_guard: true` 表示同步完成；该接口会把浏览器 Cookie 与 security-sdk localStorage 合并写入本地 `config/cookie.json` 和 `lib/reverse/websign_env.json`，同步补写 `bd_ticket_guard_ts_sign_id`，并刷新 `Request` 的 websign 环境与限速状态。

> 注意：不要把真实 Cookie / localStorage 内容提交到 Git；`config/cookie.json`、`lib/reverse/websign_env.json` 和 `.tmp/` 下的导出文件均属于本地敏感数据。

---

## 八、通知接口（新增）

需要登录 Cookie；用于获取消息通知列表、未读数、通知详情、点赞通知用户列表、作品点赞用户列表，以及删除通知（写操作）。这组接口与抖音网页版「通知」侧边栏使用的请求一致。

通知分组 `notice_group` 取值（与网页端侧边栏筛选菜单一致）：`960` 全部消息（默认）、`961` 推荐、`401` 新粉丝、`601` @我的、`2` 评论、`3` 点赞、`520` 弹幕；也支持传别名 `all` / `recommend` / `fans` / `mentions` / `comments` / `diggs` / `danmaku`（旧分组 `700` 仍可直接传数字使用）。

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/notice/` | 获取通知列表（已将 `notice_list_v2` 回填到 `notice_list`） | `notice_group`、`count`、`min_time`、`max_time`、`is_new_notice`、`is_mark_read` |
| GET | `/aweme/v1/web/notice/count/` | 获取各分区未读数，返回的 `interactive_group` 即各通知分组 ID | `is_new_notice`、`need_social_count` |
| GET | `/aweme/v1/web/notice/detail/` | 获取通知详情 | `id_list`（网页端格式 `[{"notice_id_str":"<nid_str>","type":0}]`）；也可传 `notice_id_str` 兼容单条查询 |
| GET | `/aweme/v1/web/notice/digg/list/` | 获取某条评论/弹幕点赞通知下的点赞用户列表 | `notice_id`（必填，注意不是 `notice_id_str`）、`count`、`max_time`、`min_time`、`notice_type`（默认 `0`） |
| GET | `/aweme/v1/web/favorite/list/` | 获取某条作品通知（「赞了你的作品」）下的点赞用户列表 | `item_id`（必填，取自通知列表的 `aweme_id`）、`count`（默认 `50`）、`min_cursor`、`max_cursor` |
| POST | `/aweme/v1/web/notice/del/` | 删除一条通知（⚠️ 写操作，请谨慎调用） | `notice_id_str`（必填）、`action_type`（默认 `0`） |

### 通知接口示例

```bash
# 未读数
curl "http://127.0.0.1:3010/aweme/v1/web/notice/count/"

# 全部消息通知（is_mark_read=0 避免标记已读；默认 1 与网页端一致）
curl "http://127.0.0.1:3010/aweme/v1/web/notice/?notice_group=all&count=10&min_time=0&max_time=0&is_mark_read=0"

# 推荐分组
curl "http://127.0.0.1:3010/aweme/v1/web/notice/?notice_group=recommend&count=10"

# 点赞通知
curl "http://127.0.0.1:3010/aweme/v1/web/notice/?notice_group=diggs&count=10"

# 通知详情（网页端按 id_list 传）
curl "http://127.0.0.1:3010/aweme/v1/web/notice/detail/?id_list=[{\"notice_id_str\":\"<nid_str>\",\"type\":0}]"
# 兼容旧调用：只传 notice_id_str
curl "http://127.0.0.1:3010/aweme/v1/web/notice/detail/?notice_id_str=<nid_str>"

# 评论/弹幕点赞通知下的用户列表（参数名是 notice_id）
curl "http://127.0.0.1:3010/aweme/v1/web/notice/digg/list/?notice_id=<nid_str>&count=20&max_time=0&min_time=0&notice_type=0"

# 作品点赞通知下的点赞用户列表（item_id 取自通知条目的 aweme_id）
curl "http://127.0.0.1:3010/aweme/v1/web/favorite/list/?item_id=<aweme_id>&count=50&min_cursor=0&max_cursor=0"

# 删除通知（写操作，示例不要随意执行）
# curl -X POST "http://127.0.0.1:3010/aweme/v1/web/notice/del/?action_type=0&notice_id_str=<nid_str>"
```

> 说明：列表翻页使用返回的 `min_time` / `max_time`（秒级时间戳）；上游当前把通知放在 `notice_list_v2`，本服务已同时回填 `notice_list` 方便兼容旧调用方。`notice/detail/` 上游已改为读取 `id_list`，旧参数 `notice_id_str` 由本服务自动拼装；`favorite/list/` 返回的 `user_list` 可能为空，并附带 `favorite_list_text` 说明（作者隐私设置导致部分点赞不展示）。`notice/del/` 为写操作，未做自动化测试，调用前请确认通知 ID。

---

## 九、私信（IM）接口（新增）

需要登录 Cookie；会话列表与建会通过 imapi protobuf 接口实现，本服务已转换为标准 JSON 返回。

| 方法 | 路径 | 说明 | 主要参数 |
| --- | --- | --- | --- |
| GET | `/aweme/v1/web/im/conversations/` | 获取私信会话列表（含对方昵称、头像、最后一条消息与时间） | `count`（默认 50，最大 100）、`cursor_us`（可选初始化游标） |
| GET | `/aweme/v1/web/im/contacts/` | 获取发起群聊可选联系人（当前账号关注列表） | `count`（默认 50，最大 100）、`keyword`（按昵称 / 抖音号搜索）、`max_time`、`min_time` |
| POST | `/aweme/v1/web/im/conversation/create/` | 发起单聊（创建会话，⚠️ 写操作，请谨慎调用） | `to_user_id`（必填，目标用户 uid） |

### 私信接口示例

```bash
# 会话列表
curl "http://127.0.0.1:3010/aweme/v1/web/im/conversations/?count=50"

# 发起群聊联系人（搜索昵称 / 抖音号）
curl "http://127.0.0.1:3010/aweme/v1/web/im/contacts/?keyword=抖音号"

# 发起单聊（写操作，示例不要随意执行）
# curl -X POST "http://127.0.0.1:3010/aweme/v1/web/im/conversation/create/" -d "to_user_id=<uid>"
```

> 说明：未登录时接口返回 `status_code: 8`。`conversations` 中 `last_time` 为秒级时间戳；`im/conversation/create/` 为写操作，未做真实账号自动化测试，调用前请确认目标用户 uid。

---

## 十、常用调用示例

```python
import requests

BASE = "http://127.0.0.1:3010/aweme/v1/web"

# 用户主页
print(requests.get(f"{BASE}/user/profile/other/", params={
    "sec_user_id": "MS4wLjABAAAA..."
}).json())

# 视频详情
print(requests.get(f"{BASE}/aweme/detail/", params={
    "aweme_id": "7722066617496068314"
}).json())

# 批量视频详情
print(requests.get(f"{BASE}/multi/aweme/detail/", params={
    "aweme_ids": "[7722066617496068314]"
}).json())

# 视频弹幕
print(requests.get(f"{BASE}/danmaku/list/", params={
    "item_id": "7722066617496068314", "cursor": 0, "count": 20
}).json())

# 热搜榜
print(requests.get(f"{BASE}/hot/search/list/").json())
```

---

## 十一、WebSocket 实时推送

服务端提供一个只读推送通道，登录后由前端连接，用于替代浏览器端定时轮询上游接口：

- 地址：`ws://127.0.0.1:3010/ws/push`（生产环境按后端实际域名/端口替换，路径固定为 `/ws/push`）
- 轮询间隔：通知计数默认 15 秒（`WS_NOTICE_POLL_INTERVAL`），私信会话默认 20 秒（`WS_IM_POLL_INTERVAL`）；仅在存在已连接客户端时轮询上游
- 客户端可发送 `{"type":"ping"}`，服务端回复 `{"type":"pong"}`

服务端事件均为 JSON：

| 事件 `type` | 说明 | 主要字段 |
| --- | --- | --- |
| `connected` | 连接建立成功 | `ts` |
| `notice_count` | 通知分组计数发生变化（连接建立时也会下发当前快照） | `notice_count`（同 `/notice/count/` 的数组）、`changed_groups`、`has_new`、`ts` |
| `message` | 私信会话出现对方发来的新消息 | `conversations`（变化的会话摘要数组）、`self_uid`、`has_new`、`ts` |
| `heartbeat` | 服务端保活心跳 | `ts` |

> 说明：推送服务在服务端轮询上游 `notice/count` 与 `im/conversations`（不拉取通知详情或聊天记录），前端收到事件后再按需刷新对应列表；该通道不会调用任何写接口。

---

## 十二、直播 / 放映厅 / 短剧 / 小游戏接口（新增）

以下接口均为只读 GET 代理（转发抖音网页上游，不调用写接口），返回结构以抖音网页端为准。

### 直播（`api/live_api.py`）

| 路由 | 说明 |
| --- | --- |
| `GET /webcast/feed/` | 直播频道推荐流（支持 `offset`、`category`、`source_key` 等参数） |
| `GET /webcast/web/partition/detail/room/v2/` | 分区直播间列表（`offset`、`category`、`web_rid`） |
| `GET /webcast/room/web/enter/` | 进入直播间信息 |
| `GET /webcast/gift/list/` | 直播间礼物列表 |
| `GET /webcast/room/interaction/info/` | 直播间互动信息 |
| `GET /webcast/ranklist/audience/` | 在线观众榜 |
| `GET /webcast/ranklist/hour_entrance/` | 小时榜入口 |
| `GET /webcast/im/fetch/` | 直播间弹幕/IM 消息（解码 protobuf 推送） |
| `GET /webcast/history/feed/` | 历史直播回放流 |

### 放映厅 / 短剧 / 相关推荐（`api/video.py`、`api/user.py`）

| 路由 | 说明 |
| --- | --- |
| `GET /lvideo/theater/feed/` | 放映厅长视频推荐流 |
| `GET /series/card/feed/` | 短剧卡片推荐流 |
| `GET /medium_related/feed/` | 中视频相关推荐流（`album_id`、`related_aweme_id`、`cursor`、`count` 等） |
| `GET /series/detail` | 短剧详情 |
| `GET /series/aweme` | 短剧下的剧集列表 |
| `GET /media/proxy` | 媒体资源代理（仅放行白名单媒体域名） |

### 小游戏（`api/game_api.py`）

| 路由 | 说明 |
| --- | --- |
| `GET /mgplatform/api/apps/gamehub/home` | 小游戏中心首页 |
| `GET /mgplatform/api/apps/gamehub/categories` | 分类列表 |
| `GET /mgplatform/api/apps/gamehub/modules` | 模块列表 |
| `GET /mgplatform/api/apps/gamehub/module/change` | 切换模块 |
| `GET /mgplatform/api/apps/gamehub/category/games` | 分类下游戏列表 |
| `GET /mgplatform/api/apps/gamehub/rank` | 游戏榜单 |

> 说明：前端直播、放映厅、短剧、小游戏页面的互动写接口（点赞、送礼、关注等）默认仅做本地交互，不调用抖音写接口。

---

**文档整理署名：Doubao**  
如接口因抖音网页改版发生变化，以 `api/` 目录下实际实现与抖音网页抓包为准。