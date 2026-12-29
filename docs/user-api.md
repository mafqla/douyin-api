# 用户信息获取接口文档

> 覆盖用户信息、关系、作品/喜欢/收藏、音乐/合集/短剧、历史与设置等接口。
> 文档更新与接口补充：**Doubao**

## 接口总览

| 序号 | 接口 | 说明 |
| --- | --- | --- |
| 1 | `GET /aweme/v1/web/user/profile/self/` | 当前登录用户信息 |
| 2 | `GET /aweme/v1/web/user/profile/other/` | 其他用户信息 |
| 3 | `GET /aweme/v1/web/social/count/` | 社交关系计数（新增） |
| 4 | `GET /aweme/v1/web/user/settings/` | 当前用户设置（新增） |
| 5 | `GET /aweme/v1/web/user/dashboard/` | 创作者面板入口/权限（新增） |
| 6 | `GET /aweme/v1/web/aweme/post/` | 用户发布作品列表 |
| 7 | `GET /aweme/v1/web/aweme/favorite/` | 用户喜欢/收藏作品列表 |
| 8 | `GET /aweme/v1/web/aweme/listcollection/` | 用户收藏作品列表 |
| 9 | `GET /aweme/v1/web/private/aweme/` | 用户私密作品列表 |
| 10 | `GET /aweme/v1/web/locate/post/` | 定位用户作品列表 |
| 11 | `GET /aweme/v1/web/user/following/list/` | 用户关注列表 |
| 12 | `GET /aweme/v1/web/user/follower/list/` | 用户粉丝列表 |
| 13 | `GET /aweme/v1/web/user/following/category/count/` | 关注分类计数（新增） |
| 14 | `GET /aweme/v1/web/user/following/author/` | 关注的作者列表（新增） |
| 15 | `GET /aweme/v1/web/im/spotlight/relation/` | 用户关系列表 |
| 16 | `GET /aweme/v1/web/familiar/atlist/` | 朋友页 @ 列表 |
| 17 | `GET /aweme/v1/web/home/search/item/` | 用户主页搜索 |
| 18 | `GET /aweme/v1/web/music/detail/` | 音乐详情 |
| 19 | `GET /aweme/v1/web/music/aweme/` | 音乐下的视频列表（新增） |
| 20 | `GET /aweme/v1/web/music/listcollection/` | 收藏的音乐列表 |
| 21 | `GET /aweme/v1/web/collects/list/` | 收藏夹列表 |
| 22 | `GET /aweme/v1/web/collects/video/list/` | 收藏夹视频列表 |
| 23 | `GET /aweme/v1/web/mix/list/` | 用户创建的合集 |
| 24 | `GET /aweme/v1/web/mix/detail/` | 合集详情 |
| 25 | `GET /aweme/v1/web/mix/aweme/` | 合集作品列表 |
| 26 | `GET /aweme/v1/web/mix/listcollection/` | 收藏的合集 |
| 27 | `GET /aweme/v1/web/series/collections/` | 收藏的短剧 |
| 28 | `GET /aweme/v1/web/series/list/` | 创建的短剧列表 |
| 29 | `GET /aweme/v1/web/series/detail/` | 短剧/系列详情（新增） |
| 30 | `GET /aweme/v1/web/series/aweme/` | 短剧/系列视频列表（新增） |
| 31 | `GET /aweme/v1/web/view/user/visited/list/` | 主页访客记录 |
| 32 | `GET /aweme/v1/web/history/read/` | 观看历史 |
| 33 | `GET /aweme/v1/web/lvideo/query/history/` | 放映厅观看历史 |
| 34 | `GET /aweme/v1/web/watchlater/list/` | 稍后再看列表 |
| 35 | `GET /aweme/v1/web/webcast/feed/` | 观看的直播历史 |
| 36 | `GET /aweme/v1/web/follow/feed/` | 关注页 Feed |
| 37 | `GET /aweme/v1/web/fancy/qrcode/info/` | 获取分享/登录二维码 |

---

## 1. 获取当前用户信息
### 1.1 请求 URL
`GET /aweme/v1/web/user/profile/self/`

### 1.2 请求参数
无。

## 2. 获取其他用户信息
### 2.1 请求 URL
`GET /aweme/v1/web/user/profile/other/`

### 2.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户的唯一标识符 |

> 修复说明：该接口在 `www.douyin.com` 上容易返回空对象 `{}`，现已通过 `www-hj.douyin.com` 域名请求并自动补齐 `bd-ticket-guard-*` 请求头，可稳定返回用户信息。

## 3. 社交关系计数（新增）
### 3.1 请求 URL
`GET /aweme/v1/web/social/count/`

### 3.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 否 | string | 用户唯一标识符 |
| source | 否 | string | 来源标识；网页端侧边栏状态传 `6`，可返回 `notice_count` 分组 38/40/41/53 |

## 4. 当前用户设置（新增）
### 4.1 请求 URL
`GET /aweme/v1/web/user/settings/`

### 4.2 请求参数
无。

## 5. 创作者面板入口/权限（新增）
### 5.1 请求 URL
`GET /aweme/v1/web/user/dashboard/`

### 5.2 请求参数
无。

## 6. 获取用户作品列表
### 6.1 请求 URL
`GET /aweme/v1/web/aweme/post/`

### 6.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| count | 否 | int | 每页数量 |
| max_cursor | 否 | string | 分页游标 |
| need_time_list | 否 | int | 是否需要时间列表：0/1 |
| locate_query | 否 | string | 是否定位，默认 `false` |

## 7. 获取用户喜欢列表
### 7.1 请求 URL
`GET /aweme/v1/web/aweme/favorite/`

### 7.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| count | 否 | int | 每页数量 |
| max_cursor | 否 | string | 分页游标 |
| min_cursor | 否 | string | 最小游标，默认 0 |

## 8. 获取用户收藏作品列表
### 8.1 请求 URL
`GET /aweme/v1/web/aweme/listcollection/`

### 8.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 返回数量 |
| cursor | 否 | string | 分页游标 |

## 9. 获取用户私密作品列表
### 9.1 请求 URL
`GET /aweme/v1/web/private/aweme/`

### 9.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| min_cursor | 否 | string | 最小游标 |
| max_cursor | 否 | string | 最大游标 |
| count | 否 | int | 每页数量 |

## 10. 定位用户作品列表
### 10.1 请求 URL
`GET /aweme/v1/web/locate/post/`

### 10.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| max_cursor | 否 | string | 游标 |
| count | 否 | int | 每页数量 |
| locate_item_id | 否 | string | 定位视频 ID |
| locate_item_cursor | 否 | string | 定位项游标 |
| locate_query | 否 | string | 是否定位，默认 `true` |

## 11. 获取用户关注列表
### 11.1 请求 URL
`GET /aweme/v1/web/user/following/list/`

### 11.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| count | 否 | int | 数量 |
| offset | 否 | string | 偏移量 |
| source_type | 否 | int | 1 最近关注、3 最早关注、4 综合排序 |
| min_time / max_time | 否 | int | 时间范围 |

## 12. 获取用户粉丝列表
### 12.1 请求 URL
`GET /aweme/v1/web/user/follower/list/`

### 12.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| count | 否 | int | 数量 |
| offset | 否 | string | 偏移量 |
| source_type | 否 | int | 1 最近关注、2 综合关注 |

## 13. 关注分类计数（新增）
### 13.1 请求 URL
`GET /aweme/v1/web/user/following/category/count/`

### 13.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 否 | string | 用户唯一标识符 |

## 14. 关注的作者列表（新增）
### 14.1 请求 URL
`GET /aweme/v1/web/user/following/author/`

### 14.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| cursor | 否 | string | 游标，默认 0 |
| count | 否 | int | 数量，默认 10 |

## 15. 获取用户关系列表
### 15.1 请求 URL
`GET /aweme/v1/web/im/spotlight/relation/`

### 15.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| min_time | 否 | string | 最小时间 |
| max_time | 否 | string | 最大时间（时间戳） |

## 16. 朋友页 @ 列表
### 16.1 请求 URL
`GET /aweme/v1/web/familiar/atlist/`

### 16.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| cursor | 否 | string | 游标 |
| count | 否 | int | 数量 |
| scene | 否 | int | 场景 |
| group_id | 否 | string | 视频/会话分组 ID |

## 17. 用户主页搜索
### 17.1 请求 URL
`GET /aweme/v1/web/home/search/item/`

### 17.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| search_channel | 是 | string | 搜索渠道，例如 `aweme_personal_home_video` |
| keyword | 否 | string | 搜索关键字 |
| from_user | 否 | string | 用户标识符 |
| count | 否 | int | 数量 |
| offset | 否 | string | 偏移量 |

## 18. 音乐详情
### 18.1 请求 URL
`GET /aweme/v1/web/music/detail/`

### 18.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| music_id | 是 | string | 音乐 ID |

## 19. 音乐下的视频列表（新增）
### 19.1 请求 URL
`GET /aweme/v1/web/music/aweme/`

### 19.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| music_id | 是 | string | 音乐 ID |
| cursor | 否 | string | 游标，默认 0 |
| count | 否 | int | 数量，默认 10 |

> 该接口已加入 WEBSIGN 签名列表；若返回空对象，请确认音乐 ID 有效并检查 Cookie 登录态。

## 20. 收藏的音乐列表
### 20.1 请求 URL
`GET /aweme/v1/web/music/listcollection/`

### 20.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 21. 收藏夹列表
### 21.1 请求 URL
`GET /aweme/v1/web/collects/list/`

### 21.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 22. 收藏夹视频列表
### 22.1 请求 URL
`GET /aweme/v1/web/collects/video/list/`

### 22.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| collects_id | 是 | string | 收藏夹 ID |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 23. 用户创建的合集
### 23.1 请求 URL
`GET /aweme/v1/web/mix/list/`

### 23.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 24. 合集详情
### 24.1 请求 URL
`GET /aweme/v1/web/mix/detail/`

### 24.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| mix_id | 是 | string | 合集 ID |

## 25. 合集作品列表
### 25.1 请求 URL
`GET /aweme/v1/web/mix/aweme/`

### 25.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| mix_id | 是 | string | 合集 ID |
| cursor | 否 | string | 游标 |
| count | 否 | int | 数量 |

## 26. 收藏的合集
### 26.1 请求 URL
`GET /aweme/v1/web/mix/listcollection/`

### 26.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 27. 收藏的短剧
### 27.1 请求 URL
`GET /aweme/v1/web/series/collections/`

### 27.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 28. 创建的短剧列表
### 28.1 请求 URL
`GET /aweme/v1/web/series/list/`

### 28.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| sec_user_id | 是 | string | 用户唯一标识符 |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 29. 短剧/系列详情（新增）
### 29.1 请求 URL
`GET /aweme/v1/web/series/detail/`

### 29.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| series_id | 是 | string | 短剧/系列 ID |

## 30. 短剧/系列视频列表（新增）
### 30.1 请求 URL
`GET /aweme/v1/web/series/aweme/`

### 30.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| series_id | 是 | string | 短剧/系列 ID |
| cursor | 否 | string | 游标，默认 0 |
| count | 否 | int | 数量，默认 10 |

## 31. 主页访客记录
### 31.1 请求 URL
`GET /aweme/v1/web/view/user/visited/list/`

### 31.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 32. 观看历史
### 32.1 请求 URL
`GET /aweme/v1/web/history/read/`

### 32.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 33. 放映厅观看历史
### 33.1 请求 URL
`GET /aweme/v1/web/lvideo/query/history/`

### 33.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| count | 否 | int | 数量 |
| cursor | 否 | string | 游标 |

## 34. 稍后再看列表
### 34.1 请求 URL
`GET /aweme/v1/web/watchlater/list/`

### 34.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| offset | 否 | string | 偏移量 |
| list_type | 否 | int | 列表类型 |
| operate_type | 否 | int | 操作类型 |

## 35. 观看的直播历史
### 35.1 请求 URL
`GET /aweme/v1/web/webcast/feed/`

### 35.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| max_time | 否 | string | 最大时间 |

## 36. 关注页 Feed
### 36.1 请求 URL
`GET /aweme/v1/web/follow/feed/`

### 36.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| cursor | 否 | string | 游标 |
| level | 否 | int | 层级，默认 1 |
| count | 否 | int | 数量 |
| pull_type | 否 | string | 下拉类型 |
| refresh_type | 否 | string | 刷新类型 |
| aweme_ids | 否 | string | 已展示视频 ID |
| room_ids | 否 | string | 已展示直播间 ID |

## 37. 获取分享/登录二维码
### 37.1 请求 URL
`GET /aweme/v1/web/fancy/qrcode/info/`

### 37.2 请求参数
| 参数名 | 必选 | 类型 | 说明 |
| --- | --- | --- | --- |
| app_name | 是 | string | 应用名，如 `aweme` |
| schema_type | 否 | int | 类型，如 `4` |
| object_id | 否 | string | 用户短 ID 等对象 ID |
| qrcode_type | 否 | int | 二维码类型，如 `1` |

---

**文档整理署名：Doubao**