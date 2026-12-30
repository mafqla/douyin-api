# 文档索引

## 📚 完整文档列表

### 使用文档

| 文档 | 说明 | 适合人群 |
|------|------|----------|
| [README.md](../README.md) | 项目主页、快速开始、Docker 运行、登录态更新 | 所有用户 |
| [API.md](API.md) | **完整接口总览**（按模块分类、参数与示例） | 所有用户 |
| [user-api.md](user-api.md) | 用户、关系、收藏、音乐、合集、短剧接口 | 接口调用方 |
| [video-api.md](video-api.md) | 视频、评论、弹幕、话题、热搜视频接口 | 接口调用方 |
| [README_PURE.md](../README_PURE.md) | 纯算法 a_bogus 说明（已升级为算法实现） | 开发者 |
| [skills/douyin-api/SKILL.md](../skills/douyin-api/SKILL.md) | 供其他项目/Agent 调用的 douyin-api Skill（MCP 配置与常用接口） | 开发者/Agent |

### 说明

- 当前签名方案：`bdms` 真实 JSVMP 运行时 + 纯算法 a_bogus（移植自 [Johnserf-Seed/f2](https://github.com/Johnserf-Seed/f2)）+ secsdk websign 混合签名
- 旧的查表映射文件（`time_mapping_full.json`、`FIXED_keystream.json`）已不再被 `utils/abogus_pure.py` 使用
- `webid` / `s_v_web_id` 通过 `.env`（`DOUYIN_WEBID` / `DOUYIN_S_V_WEB_ID`）持久化，可使用 `tools/update_browser_state.py` 或 `tools/export_session_auto.py` 更新；Cookie 保持在本地 `config/cookie.json`（两者均已忽略，禁止提交）
- 高风控接口（喜欢列表、直播搜索）依赖浏览器 security-sdk 票据；扫码登录后若被 `bdturing` 滑块或 `verify_check` 拦截，可使用 `tools/sync_browser_session.py` + `POST /aweme/v1/web/passport/browser/sync/` 同步当前浏览器 Cookie 与 localStorage，详见 [API.md](API.md#扫码登录的限制与浏览器会话同步重要)
- 后台无头 Edge 票据初始化可用 `DOUYIN_SECURITY_TICKET_BOOTSTRAP=0` 关闭；调试结束后不要保留多余的无头 Edge 进程

---

## 🎯 根据你的需求选择

### 我想快速启动服务
→ [README.md](../README.md#-快速开始)

### 我想查看所有接口和参数
→ [API.md](API.md)

### 我想查看用户相关接口
→ [user-api.md](user-api.md)

### 我想查看视频/评论/弹幕/话题接口
→ [video-api.md](video-api.md)

### 我想了解纯算法 a_bogus
→ [README_PURE.md](../README_PURE.md)

---

**最后更新**：2026-12-30
**文档整理**：Doubao