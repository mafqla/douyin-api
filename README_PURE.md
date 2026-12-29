# 纯算法 a_bogus 说明

> 更新于 2026-12-29，升级为 bdms V1.0.1.19-fix.01 纯算实现

## 当前实现

`utils/abogus_pure.py` 已升级为 **bdms V1.0.1.19-fix.01 纯算实现**：

- 不再移植旧版 f2 算法，按最新版链路还原
- 内置纯 Python SM3 实现（不依赖 `gmssl`）
- query/body 双 SM3（盐值 `dhzx`），UA 经改版 RC4 + 自定义 Base64 + SM3
- 组装时间戳、环境/行为、50 字节核心字段、版本区与 3→4 随机扩展
- 改版 RC4（密钥 `211`）+ 自定义 Base64 输出 a_bogus
- 签名与以下输入强绑定：
  - 请求 query 参数
  - User-Agent
  - 时间戳
  - POST body（如有）
- 不再加载 `lib/reverse/time_mapping_full.json` 与 `FIXED_keystream.json`

## 对外入口

```python
from utils.abogus_pure import generate_abogus

ab = generate_abogus(
    url="https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id=123&aid=6383",
    timestamp=None,          # 毫秒时间戳，可选
    user_agent="Mozilla/5.0 ...",
    body="",                 # POST body，可选
    method="GET",
)
```

`utils/request.py` 中的 `Request.get_sign_pure` 会自动把当前请求的 URL、UA、method、body 传入，无需业务代码手动调用。

## 签名策略

- `WEBSIGN_URIS` 中的接口：纯算法 a_bogus + secsdk `uifid / timestamp / x-secsdk-web-signature`
- 其他接口：默认同样使用纯算法 a_bogus；纯算异常时才回退 `lib/runtime/bdms`（JSVMP 运行时）
- 需要 `www-hj.douyin.com` 的接口会自动补齐 `bd-ticket-guard-*` 请求头（如用户主页、喜欢列表）

## 相关文件

- `utils/abogus_pure.py`：纯算法实现
- `utils/request.py`：请求封装、混合签名、节流
- `lib/runtime/bdms/`：bdms 运行时
- `lib/runtime/secsdk/`：secsdk websign 运行时
- `docs/API.md`：完整接口文档

> 旧的逆向分析文档与脚本仍保留在 `docs/` 与 `lib/reverse/` 中作为历史参考，但生产代码已不再使用查表映射。