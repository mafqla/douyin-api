---
name: douyin-api
description: 调用本地 douyin-api 服务（Flask，默认 http://127.0.0.1:3010）获取抖音 Web 数据，包括视频详情、用户主页、用户作品、搜索、评论、弹幕、热搜榜和通知等。当另一个项目或用户需要读取抖音视频/用户/评论/通知数据，或需要接入 douyin-api 服务时使用。
---

# douyin-api 调用 Skill

## 服务信息

- 基础地址：`http://127.0.0.1:3010`
- 默认接口前缀：`/aweme/v1/web`
- 启动服务：在 douyin-api 项目目录执行 `python app.py`（或 `python -m flask run --host=0.0.0.0 --port=3010`）
- 登录态保存在服务端本地 `config/cookie.json`，设备参数在服务端 `.env` 中；调用方通常不需要传 Cookie
- 服务未启动时先启动服务；也可用环境变量 `DOUYIN_API_BASE` 指向其他地址

## 常用接口

| 用途 | 方法与路径 | 参数 |
| --- | --- | --- |
| 视频详情 | `GET /aweme/v1/web/aweme/detail/` | `aweme_id` |
| 用户主页 | `GET /aweme/v1/web/user/profile/other/` | `sec_user_id` |
| 用户作品 | `GET /aweme/v1/web/aweme/post/` | `sec_user_id`、`count`、`max_cursor` |
| 综合搜索 | `GET /aweme/v1/web/general/search/single/` | `keyword`、`offset`、`count`、`list_type=single`、`is_filter_search=0` |
| 评论列表 | `GET /aweme/v1/web/comment/list/` | `aweme_id`、`cursor`、`count` |
| 弹幕列表 | `GET /aweme/v1/web/danmaku/list/` | `item_id`、`cursor`、`count` |
| 热搜榜 | `GET /aweme/v1/web/hot/search/list/` | 无 |
| 通知未读数 | `GET /aweme/v1/web/notice/count/` | 无 |
| 通知列表 | `GET /aweme/v1/web/notice/` | `notice_group`、`count`、`min_time`、`max_time`、`is_mark_read` |
| 通知详情 | `GET /aweme/v1/web/notice/detail/` | `id_list`（或兼容 `notice_id_str`） |
| 评论/弹幕点赞通知用户列表 | `GET /aweme/v1/web/notice/digg/list/` | `notice_id`、`count`、`max_time`、`min_time`、`notice_type` |
| 作品点赞通知用户列表 | `GET /aweme/v1/web/favorite/list/` | `item_id`、`count`、`min_cursor`、`max_cursor` |

通知分组（网页端侧边栏）：`all`(960)、`recommend`(961)、`fans`(401)、`mentions`(601)、`comments`(2)、`diggs`(3)、`danmaku`(520)。

## 调用示例

```bash
curl "http://127.0.0.1:3010/aweme/v1/web/aweme/detail/?aweme_id=7722066617496068314"
curl "http://127.0.0.1:3010/aweme/v1/web/general/search/single/?keyword=海口&offset=0&count=10&list_type=single&is_filter_search=0"
curl "http://127.0.0.1:3010/aweme/v1/web/notice/count/"
curl "http://127.0.0.1:3010/aweme/v1/web/notice/?notice_group=all&count=10&is_mark_read=0"
```

返回通常为抖音上游原始 JSON，`status_code=0` 表示成功；若返回 `{}`，检查服务端 Cookie 与 `.env` 设备参数是否有效。

## MCP 方式（推荐）

项目提供零依赖 MCP stdio 服务 `mcp_server.py`，其他项目可直接在 MCP 客户端配置：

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

MCP 工具包括：`douyin_health`、`douyin_video_detail`、`douyin_user_profile`、`douyin_user_posts`、`douyin_search`、`douyin_comments`、`douyin_hot_search`、`douyin_danmaku`、`douyin_notice_count`、`douyin_notice_list`、`douyin_notice_detail`、`douyin_notice_digg_list`、`douyin_get`（通用只读 GET）。

## 注意

- 不要调用点赞、删除通知、登录等写操作接口，避免触发风控或导致 Cookie 失效。
- 完整接口文档见 douyin-api 项目的 `docs/API.md`。