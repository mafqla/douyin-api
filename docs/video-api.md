# 视频信息获取接口文档

> 覆盖视频详情、批量详情、相关推荐、评论/回复、弹幕、话题、热搜视频、壁纸与 Feed 等接口。
> 文档更新与接口补充：**Doubao**

## 接口总览

| 序号 | 接口 | 说明 |
| --- | --- | --- |
| 1 | `GET /aweme/v1/web/aweme/detail/` | 视频详情 |
| 2 | `GET /aweme/v1/web/multi/aweme/detail/` | 批量视频详情（新增） |
| 3 | `GET /aweme/v1/web/aweme/related/` | 相关视频 |
| 4 | `GET /aweme/v1/web/long/video/detail/` | 长视频详情（新增） |
| 5 | `GET /aweme/v1/web/long/video/meta/` | 长视频元信息（新增） |
| 6 | `GET /aweme/v1/web/comment/list/` | 视频评论 |
| 7 | `GET /aweme/v1/web/comment/list/reply/` | 展开更多评论回复 |
| 8 | `GET /aweme/v1/web/danmaku/list/` | 弹幕分页列表（新增） |
| 9 | `GET /aweme/v1/web/danmaku/get_v2/` | 弹幕全量/旧版数据（新增） |
| 10 | `GET /aweme/v1/web/danmaku/conf/get/` | 弹幕配置（新增） |
| 11 | `GET /aweme/v1/web/challenge/search/` | 话题搜索（新增） |
| 12 | `GET /aweme/v1/web/challenge/detail/` | 话题详情（新增） |
| 13 | `GET /aweme/v1/web/challenge/aweme/` | 话题下的视频列表（新增） |
| 14 | `GET /aweme/v1/web/hot/search/video/list/` | 热搜词相关视频（新增） |
| 15 | `GET /aweme/v1/web/wallpaper/item/` | 壁纸作品信息（新增） |
| 16 | `GET /aweme/v1/web/watched/anchors/` | 已看作品锚点信息（新增） |
| 17 | `GET /aweme/v1/web/module/feed/` | 精选页瀑布流 |
| 18 | `GET /aweme/v1/web/tab/feed/` | 推荐页 Feed |
| 19 | `GET /aweme/v1/web/web/tab/feed/` | 推荐页 Feed（兼容旧路径） |
| 20 | `GET /aweme/v1/web/commit/item/digg/` | ⚠️ 点赞/取消点赞（写操作） |

---

## 1. 获取视频详细信息
### 1.1 请求 URL
`GET /aweme/v1/web/aweme/detail/`

### 1.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 是 | string | 视频唯一标识符 |

## 2. 批量获取视频详情（新增）
### 2.1 请求 URL
`GET /aweme/v1/web/multi/aweme/detail/`

### 2.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_ids | 是 | string | 视频 ID 列表，支持 JSON 数组字符串（如 `["123","456"]`）或逗号分隔字符串（如 `123,456`） |
| request_source | 否 | string | 请求来源，默认 `0` |

### 2.3 示例
```bash
curl "http://127.0.0.1:3010/aweme/v1/web/multi/aweme/detail/?aweme_ids=[7722066617496068314]"
curl "http://127.0.0.1:3010/aweme/v1/web/multi/aweme/detail/?aweme_ids=7722066617496068314,7722066617496068315"
```

## 3. 获取相关视频
### 3.1 请求 URL
`GET /aweme/v1/web/aweme/related/`

### 3.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 是 | string | 视频唯一标识符 |
| count | 否 | int | 相关视频数量 |
| filterGids | 否 | string | 过滤已显示的视频 ID，多个用逗号分隔 |
| refresh_index | 否 | int | 刷新索引，第一次传 1 |

## 4. 长视频详情（新增）
### 4.1 请求 URL
`GET /aweme/v1/web/long/video/detail/`

### 4.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 否 | string | 视频 ID（与 `vid` 至少传一个） |
| vid | 否 | string | 长视频 VID |

## 5. 长视频元信息（新增）
### 5.1 请求 URL
`GET /aweme/v1/web/long/video/meta/`

### 5.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 否 | string | 视频 ID（与 `vid` 至少传一个） |
| vid | 否 | string | 长视频 VID |

## 6. 获取视频评论
### 6.1 请求 URL
`GET /aweme/v1/web/comment/list/`

### 6.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 是 | string | 视频唯一标识符 |
| cursor | 否 | int | 评论游标，默认 0 |
| count | 否 | int | 每页评论数量 |

## 7. 展开更多评论回复
### 7.1 请求 URL
`GET /aweme/v1/web/comment/list/reply/`

### 7.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| item_id | 是 | string | 视频唯一标识符 |
| comment_id | 是 | string | 评论唯一标识符 |
| cursor | 否 | int | 评论游标 |
| count | 否 | int | 每页评论数量 |

## 8. 弹幕分页列表（新增）
### 8.1 请求 URL
`GET /aweme/v1/web/danmaku/list/`

### 8.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| item_id | 是 | string | 视频 ID（兼容 `aweme_id` 别名） |
| cursor | 否 | string | 游标，默认 0 |
| count | 否 | int | 每页数量，默认 20 |

## 9. 弹幕全量/旧版接口（新增）
### 9.1 请求 URL
`GET /aweme/v1/web/danmaku/get_v2/`

### 9.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| item_id | 是 | string | 视频 ID（兼容 `aweme_id` 别名） |
| duration | 否 | int | 视频时长（毫秒），默认 60000 |
| enable_topic | 否 | int | 是否启用话题，默认 0 |

## 10. 弹幕配置（新增）
### 10.1 请求 URL
`GET /aweme/v1/web/danmaku/conf/get/`

### 10.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 是 | string | 视频 ID（兼容 `item_id` 别名） |

## 11. 话题搜索（新增）
### 11.1 请求 URL
`GET /aweme/v1/web/challenge/search/`

### 11.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| keyword | 是 | string | 关键词 |
| cursor | 否 | string | 游标，默认 0 |
| count | 否 | int | 数量，默认 10 |
| search_source | 否 | string | 默认 `challenge` |
| query_correct_type | 否 | int | 默认 1 |

## 12. 话题详情（新增）
### 12.1 请求 URL
`GET /aweme/v1/web/challenge/detail/`

### 12.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| ch_id | 是 | string | 话题 ID（可从话题搜索结果的 `challenge_info.cid` 获取；兼容 `cid` 传参） |

## 13. 话题下的视频列表（新增）
### 13.1 请求 URL
`GET /aweme/v1/web/challenge/aweme/`

### 13.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| ch_id | 是 | string | 话题 ID（兼容 `cid`） |
| cursor | 否 | string | 游标，默认 0 |
| offset | 否 | string | 偏移量，默认等于 cursor |
| count | 否 | int | 数量，默认 12 |
| query_type | 否 | int | 查询类型，默认 0 |
| sort_type | 否 | int | 排序类型，默认 0 |

## 14. 热搜词相关视频（新增）
### 14.1 请求 URL
`GET /aweme/v1/web/hot/search/video/list/`

### 14.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| keyword | 否 | string | 热搜词（与 `sentence_id` 至少传一个） |
| sentence_id | 否 | string | 热搜词 `sentence_id`（来自 `/hot/search/list/`） |
| cursor | 否 | string | 游标，默认 0 |
| offset | 否 | string | 偏移量，默认等于 cursor |
| count | 否 | int | 数量，默认 10 |

## 15. 壁纸作品信息（新增）
### 15.1 请求 URL
`GET /aweme/v1/web/wallpaper/item/`

### 15.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 是 | string | 视频/壁纸 ID |

## 16. 已看作品锚点信息（新增）
### 16.1 请求 URL
`GET /aweme/v1/web/watched/anchors/`

### 16.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 是 | string | 视频 ID |

## 17. 精选页瀑布流
### 17.1 请求 URL
`GET /aweme/v1/web/module/feed/`（上游实际为 `POST /aweme/v2/web/module/feed/`）

### 17.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量，默认 20 |
| tag_id | 否 | string | 频道标签 ID（如 `300205` 游戏） |
| refresh_index | 否 | int | 刷新索引 |
| presented_ids | 否 | string | 已展示的视频 ID |
| filter_gids | 否 | string | 过滤的视频 ID |

## 18. 推荐页 Feed
### 18.1 请求 URL
`GET /aweme/v1/web/tab/feed/`

### 18.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| refresh_index | 否 | int | 刷新索引 |

## 19. 推荐页 Feed（兼容旧路径）
### 19.1 请求 URL
`GET /aweme/v1/web/web/tab/feed/`
参数同 `/aweme/v1/web/tab/feed/`。

## 20. 点赞/取消点赞（写操作，谨慎调用）
### 20.1 请求 URL
`GET /aweme/v1/web/commit/item/digg/`（上游实际以 `POST` 表单提交）

### 20.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| aweme_id | 是 | string | 视频 ID |
| type | 是 | int | 1 点赞，0 取消点赞 |
| item_type | 否 | int | 默认 0 |

> ⚠️ 写接口容易触发风控或导致 Cookie 失效，测试阶段请勿随意调用。

---

**文档整理署名：Doubao**