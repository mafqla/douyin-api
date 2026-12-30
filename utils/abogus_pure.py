# -*- coding: utf-8 -*-
"""
纯 Python a_bogus 生成器（V1.0.1.19-fix.01 纯算实现，与 query/UA/body 绑定）

覆盖 bdms V1.0.1.19-fix.01 的签名链路：
  - query/body 双 SM3（盐值 dhzx），UA 经改版 RC4 -> 自定义 Base64 -> SM3；
  - 时间戳、行为/环境标志、50 字节核心字段组装；
  - 8 字节版本区与 3->4 随机扩展、改版 RC4（密钥 211）、自定义 Base64 输出。
  - 使用仓库内纯 Python SM3 实现，不依赖 Node/bdms 运行时；
  - 保持对外入口 generate_abogus(url, timestamp=None, user_agent=None, body="", method="GET")；
  - 支持传入固定 timestamp（毫秒），便于测试对齐。
"""
import random
import time
from typing import List, Optional, Union

# ---------------- 纯 Python SM3（与 JS 端标准 SM3 一致） ----------------

_SM3_IV = [
    1937774191, 1226093241, 388252375, 3666478592,
    2842636476, 372324522, 3817729613, 2969243214,
]


def _rotl(x: int, n: int) -> int:
    n %= 32
    if n == 0:
        return x & 0xFFFFFFFF
    return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF


def _sm3_tj(j: int) -> int:
    return 2043430169 if j < 16 else 2055708042


def _sm3_ff(j: int, x: int, y: int, z: int) -> int:
    if j < 16:
        return (x ^ y ^ z) & 0xFFFFFFFF
    return (x & y | x & z | y & z) & 0xFFFFFFFF


def _sm3_gg(j: int, x: int, y: int, z: int) -> int:
    if j < 16:
        return (x ^ y ^ z) & 0xFFFFFFFF
    return (x & y | (~x & 0xFFFFFFFF) & z) & 0xFFFFFFFF


def _sm3_compress(reg: List[int], block: List[int]) -> List[int]:
    w = [0] * 132
    for t in range(16):
        w[t] = (
            (block[4 * t] << 24)
            | (block[4 * t + 1] << 16)
            | (block[4 * t + 2] << 8)
            | block[4 * t + 3]
        ) & 0xFFFFFFFF
    for n in range(16, 68):
        a = w[n - 16] ^ w[n - 9] ^ _rotl(w[n - 3], 15)
        a = a ^ _rotl(a, 15) ^ _rotl(a, 23)
        w[n] = (a ^ _rotl(w[n - 13], 7) ^ w[n - 6]) & 0xFFFFFFFF
    for n in range(64):
        w[n + 68] = (w[n] ^ w[n + 4]) & 0xFFFFFFFF
    i = reg[:]
    for c in range(64):
        o = (_rotl(i[0], 12) + i[4] + _rotl(_sm3_tj(c), c)) & 0xFFFFFFFF
        o = _rotl(o, 7)
        s = (o ^ _rotl(i[0], 12)) & 0xFFFFFFFF
        u = (i[0] ^ i[1] ^ i[2]) & 0xFFFFFFFF if c < 16 else ((i[0] & i[1]) | (i[0] & i[2]) | (i[1] & i[2])) & 0xFFFFFFFF
        u = (u + i[3] + s + w[c + 68]) & 0xFFFFFFFF
        g = (i[4] ^ i[5] ^ i[6]) & 0xFFFFFFFF if c < 16 else ((i[4] & i[5]) | ((~i[4] & 0xFFFFFFFF) & i[6])) & 0xFFFFFFFF
        b = (g + i[7] + o + w[c]) & 0xFFFFFFFF
        i[3] = i[2]
        i[2] = _rotl(i[1], 9)
        i[1] = i[0]
        i[0] = u
        i[7] = i[6]
        i[6] = _rotl(i[5], 19)
        i[5] = i[4]
        i[4] = (b ^ _rotl(b, 9) ^ _rotl(b, 17)) & 0xFFFFFFFF
    return [(reg[k] ^ i[k]) & 0xFFFFFFFF for k in range(8)]


def sm3_digest(data: Union[str, List[int], bytes]) -> List[int]:
    """返回 32 字节的 SM3 摘要列表。"""
    if isinstance(data, str):
        data_bytes = list(data.encode("utf-8"))
    elif isinstance(data, bytes):
        data_bytes = list(data)
    else:
        data_bytes = list(data)

    reg = _SM3_IV[:]
    chunk = list(data_bytes)
    bit_len = 8 * len(chunk)
    chunk.append(128)
    f = len(chunk) % 64
    if 64 - f < 8:
        f -= 64
    while f < 56:
        chunk.append(0)
        f += 1
    high = bit_len // 4294967296
    for i in range(4):
        chunk.append((high >> (8 * (3 - i))) & 255)
    for i in range(4):
        chunk.append((bit_len >> (8 * (3 - i))) & 255)

    for off in range(0, len(chunk), 64):
        reg = _sm3_compress(reg, chunk[off:off + 64])

    out = [0] * 32
    for idx in range(8):
        val = reg[idx]
        out[4 * idx + 3] = val & 255
        val >>= 8
        out[4 * idx + 2] = val & 255
        val >>= 8
        out[4 * idx + 1] = val & 255
        val >>= 8
        out[4 * idx] = val & 255
    return out


# ---------------- V1.0.1.19-fix.01 纯算 a_bogus ----------------

_SALT = "dhzx"
_S3_TABLE = "ckdp1h4ZKsUB80/Mfvw36XIgR25+WQAlEi7NLboqYTOPuzmFjJnryx9HVGDaStCe"
_S4_TABLE = "Dkdpgh2ZmsQB80/MfvV36XI1R45-WUAlEixNLwoqYTOPuzKFjJnry79HbGcaStCe"
_EPOCH_BASE = 1721836800000
_AID = 6383
_ENV_CODE = 5            # 真实 Edge 页面环境检测结果（抓包 payload core[8]）
_ENV_FLAGS = 1           # 第二组环境检查标志（抓包 payload core[10]）
_DEFAULT_BEHAVIOR_CODE = 14  # 页面加载/浏览行为（抓包 GET 请求 core[1]）
_WRITE_BEHAVIOR_CODE = 10    # 点击类写操作行为（抓包点赞/收藏等 POST 请求 core[1]）
_DEFAULT_BEHAVIOR_COUNTS = (0, 0, 0, 0)  # Move / ClickStart / ClickEnd / Key
_WRITE_BEHAVIOR_COUNTS = (0, 1, 1, 0)
_SDK_FLAG = 3
# 兜底屏幕文本；正常签名会按 query 里的 screen_width/screen_height 动态生成，
# 保证 payload 里的屏幕尺寸与请求参数一致。
_SCREEN_TEXT = "2530|1345|2560|1440|2560|1440|2560|1440|Win32"
_CORE13_VALUE = 24
_CORE37_VALUE = 97


def _rc4_variant(key: Union[bytes, List[int]], data: Union[bytes, List[int]]) -> bytes:
    """bdms 改版 RC4：S 表倒序初始化，KSA 使用 j=(j*S[i]+j+key[i])%256，PRGA 标准。"""
    key = bytes(key)
    data = bytes(data)
    S = list(range(255, -1, -1))
    j = 0
    for i in range(256):
        j = (j * S[i] + j + key[i % len(key)]) % 256
        S[i], S[j] = S[j], S[i]
    out = bytearray()
    i = 0
    j = 0
    for ch in data:
        i = (i + 1) % 256
        j = (j + S[i]) % 256
        S[i], S[j] = S[j], S[i]
        out.append(ch ^ S[(S[i] + S[j]) % 256])
    return bytes(out)


def _base64_encode(data: Union[bytes, List[int]], table: str) -> str:
    """使用指定字符表做标准 Base64 编码并补齐 '='。"""
    data = bytes(data)
    out = []
    for i in range(0, len(data), 3):
        chunk = data[i:i + 3]
        val = 0
        for b in chunk:
            val = (val << 8) | b
        val <<= (3 - len(chunk)) * 8
        for k in range(4):
            out.append(table[(val >> (18 - 6 * k)) & 63])
    r = len(data) % 3
    if r == 1:
        out[-2:] = ["=", "="]
    elif r == 2:
        out[-1] = "="
    return "".join(out)


def _utf16_le_bytes(text: str) -> List[int]:
    """按 UTF-16 code unit 转字节：高 8 位为 0 写单字节，否则先高后低。"""
    out = []
    for ch in text:
        code = ord(ch)
        if code >= 0x10000:
            code -= 0x10000
            high = 0xD800 + (code >> 10)
            low = 0xDC00 + (code & 0x3FF)
            for unit in (high, low):
                out.append((unit >> 8) & 255)
                out.append(unit & 255)
        elif code > 0xFF:
            out.append((code >> 8) & 255)
            out.append(code & 255)
        else:
            out.append(code & 255)
    return out


def _garble_2to4(pair0: int, pair1: int, rand0: int, rand1: int) -> List[int]:
    """2 字节与两个随机字节做 0xAA/0x55 掩码交错，输出 4 字节。"""
    return [
        (rand0 & 0xAA) | (pair0 & 0x55),
        (rand0 & 0x55) | (pair0 & 0xAA),
        (rand1 & 0xAA) | (pair1 & 0x55),
        (rand1 & 0x55) | (pair1 & 0xAA),
    ]


def _expand_3to4(data: List[int], rand_func) -> List[int]:
    """每 3 字节扩展为 4 字节（注入随机噪声），不足 3 字节的尾部原样追加。"""
    out = []
    full = len(data) // 3 * 3
    for i in range(0, full, 3):
        a, b, c = data[i], data[i + 1], data[i + 2]
        r = int(rand_func() * 1000) & 0xFF
        out.append((r & 0x91) | (a & 0x6E))
        out.append((r & 0x42) | (b & 0xBD))
        out.append((r & 0x2C) | (c & 0xD3))
        out.append((a & 0x91) | (b & 0x42) | (c & 0x2C))
    out.extend(data[full:])
    return out


def _sm3_double(data: Union[str, bytes]) -> List[int]:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return sm3_digest(sm3_digest(data))


def _ua_hash(user_agent: str, env_code: int = _ENV_CODE,
             behavior_code: int = _DEFAULT_BEHAVIOR_CODE) -> List[int]:
    ua = (user_agent or "").strip().encode("utf-8")
    # UA 侧 RC4 key 必须与 payload 中的 ENV_CODE / BEHAVIOR_CODE 保持一致，
    # 服务端会按 payload 中的环境编码还原 key 校验 UA 哈希。
    key = bytes([env_code // 256, env_code % 256, behavior_code % 256])
    encrypted = _rc4_variant(key, ua)
    encoded = _base64_encode(encrypted, _S3_TABLE)
    return sm3_digest(encoded)


def _query_hash_bytes(h: List[int]) -> tuple:
    # 真实浏览器：query 侧第三字节取摘要第 3 字节
    return h[9], h[18], h[3]


def _body_hash_bytes(h: List[int]) -> tuple:
    # body 侧从 [4] 起扫描，遇到 8 跳过；耗尽回退 9
    idx = 4
    while idx < len(h):
        if h[idx] != 8:
            return h[10], h[19], h[idx]
        idx += 1
    return h[10], h[19], 9


def _ua_hash_bytes(h: List[int]) -> tuple:
    # 真实 Edge 抓包校验：UA 侧第三字节取摘要第 5 字节（随行为和 UA 变化）
    return h[11], h[21], h[5]


def _screen_text_from_query(query: str) -> str:
    """按请求 query 的 screen_width/screen_height 生成同一套屏幕文本。

    真实 Edge 抓包的 payload 尾部必为
    ``innerW|innerH|outerW|outerH|availW|availH|screenW|screenH|Win32``，
    且最后两项与 query 的 ``screen_width`` / ``screen_height`` 一致；
    之前写死为 800x600 环境，导致默认 2560x1440 请求的 payload 与 query
    屏幕尺寸不一致，容易触发风控。这里按桌面浏览器常见窗口关系推导
    inner/outer/avail，并强制 screenW/H 与 query 对齐。
    """
    from urllib.parse import parse_qs

    q = parse_qs(query or "", keep_blank_values=True)
    def _num(key, default):
        try:
            value = int(str(q.get(key, [""])[0]).strip())
            return value if value > 0 else default
        except (TypeError, ValueError):
            return default

    screen_w = _num("screen_width", 2560)
    screen_h = _num("screen_height", 1440)
    # 常见最大化窗口：外框=屏幕，内部可视区减去边框/工具栏高度
    outer_w, outer_h = screen_w, screen_h
    inner_w = max(1, screen_w - 30)
    inner_h = max(1, screen_h - 95)
    avail_w, avail_h = screen_w, screen_h
    platform = "Win32"
    return (f"{inner_w}|{inner_h}|{outer_w}|{outer_h}|"
            f"{avail_w}|{avail_h}|{screen_w}|{screen_h}|{platform}")


def _build_payload(query: str, body: str, user_agent: str, now_ms: int,
                   method: str = "GET", behavior_code: Optional[int] = None,
                   behavior_counts: Optional[tuple] = None) -> tuple:
    method = (method or "GET").upper()
    if behavior_code is None:
        behavior_code = _DEFAULT_BEHAVIOR_CODE
    if behavior_counts is None:
        behavior_counts = _WRITE_BEHAVIOR_COUNTS if behavior_code == _WRITE_BEHAVIOR_CODE else _DEFAULT_BEHAVIOR_COUNTS

    qh = _sm3_double(query + _SALT)
    bh = _sm3_double((body or "") + _SALT)
    uh = _ua_hash(user_agent, _ENV_CODE, behavior_code)

    q9, q18, q3 = _query_hash_bytes(qh)
    b10, b19, b4 = _body_hash_bytes(bh)
    u11, u21, u5 = _ua_hash_bytes(uh)

    ink = now_ms - 1
    now_b = [(now_ms >> (8 * i)) & 0xFF for i in range(6)]
    ink_b = [(ink >> (8 * i)) & 0xFF for i in range(6)]
    period = int((now_ms - _EPOCH_BASE) / 1000 / 60 / 60 / 24 / 14)

    screen_text = _screen_text_from_query(query) or _SCREEN_TEXT
    screen_bytes = _utf16_le_bytes(screen_text)
    time_text = str((now_ms + 3) & 0xFF) + ","
    time_bytes = list(time_text.encode("ascii"))

    core = [0] * 50
    core[0] = now_b[5]
    core[1] = behavior_code & 0xFF
    core[2] = u11
    core[3] = ink_b[1]
    core[4] = (_AID >> 16) & 0xFF
    core[5] = now_b[0]
    core[6] = 0
    core[7] = (behavior_code >> 8) & 0xFF
    core[8] = _ENV_CODE & 0xFF
    core[9] = q18
    core[10] = _ENV_FLAGS & 0xFF
    core[11] = _SDK_FLAG
    core[12] = q3
    core[13] = _CORE13_VALUE
    core[14] = 3
    core[15] = q9
    core[16] = ink_b[4]
    core[17] = (behavior_code >> 24) & 0xFF
    core[18] = now_b[1]
    core[19] = _AID & 0xFF
    core[20] = period & 0xFF
    core[21] = b4
    core[22] = now_b[2]
    core[23] = 0
    core[24] = u5
    core[25] = behavior_counts[0]
    core[26] = ink_b[2]
    core[27] = ink_b[3]
    core[28] = 6
    core[29] = (_AID >> 8) & 0xFF
    core[30] = behavior_counts[1]
    core[31] = (_AID >> 24) & 0xFF
    core[32] = u21
    core[33] = b10
    core[34] = behavior_counts[2]
    core[35] = (_ENV_FLAGS >> 8) & 0xFF
    core[36] = now_b[4]
    core[37] = _CORE37_VALUE
    core[38] = b19
    core[39] = behavior_counts[3]
    core[40] = ink_b[5]
    core[41] = (behavior_code >> 16) & 0xFF
    core[42] = (_ENV_CODE >> 8) & 0xFF
    core[43] = 41
    core[44] = ink_b[0]
    core[45] = now_b[3]
    core[46] = len(screen_bytes) & 0xFF
    core[47] = (len(screen_bytes) >> 8) & 0xFF
    core[48] = len(time_bytes) & 0xFF
    core[49] = (len(time_bytes) >> 8) & 0xFF

    version_bytes = []
    # 版本号 1.0.1.19-fix.01 -> [1,0,1,0]，两对分别与随机量交错
    for pair in ((1, 0), (1, 0)):
        r = int(random.random() * 65535)
        version_bytes.extend(_garble_2to4(pair[0], pair[1], r & 0xFF, (r >> 8) & 0xFF))

    checksum = 0
    for b in version_bytes:
        checksum ^= b
    for b in core:
        checksum ^= b

    payload = core + screen_bytes + time_bytes + [checksum]
    return version_bytes, payload


def generate_abogus(
    url: str,
    timestamp: Optional[int] = None,
    user_agent: Optional[str] = None,
    body: str = "",
    method: str = "GET",
    fp: Optional[str] = None,
    behavior_code: Optional[int] = None,
    behavior_counts: Optional[tuple] = None,
) -> str:
    """生成 V1.0.1.19-fix.01 纯算 a_bogus（不使用 Node/bdms 运行时）。

    Args:
        url: 完整 URL（含 ?query），或直接传 query 字符串
        timestamp: 毫秒时间戳（可选，默认当前时间）
        user_agent: 与 HTTP 请求头一致的 User-Agent
        body: POST body（application/x-www-form-urlencoded），GET 传空
        method: GET / POST / HEAD
        fp: 保留参数（不影响新算法）
        behavior_code: 可选覆盖行为码；默认 GET/页面加载 14，写操作 POST 10
        behavior_counts: 可选覆盖 (Move, ClickStart, ClickEnd, Key) 计数
    Returns:
        a_bogus 字符串
    """
    query = url.split("?", 1)[1] if "?" in url else url
    if timestamp is None:
        now_ms = int(time.time() * 1000)
    else:
        now_ms = int(timestamp)
    if not user_agent:
        user_agent = ""

    version_bytes, payload = _build_payload(
        query, body or "", user_agent, now_ms,
        method=method, behavior_code=behavior_code, behavior_counts=behavior_counts,
    )

    rand_func = random.random
    # 4 字节随机前缀：固定对 [3, 82]，与随机量交错（不参与最终 RC4）
    prefix = _garble_2to4(3, 82, int(rand_func() * 65535) & 0xFF, int(rand_func() * 40))

    expanded = _expand_3to4(payload, rand_func)
    cipher = _rc4_variant(bytes([211]), bytes(version_bytes + expanded))
    return _base64_encode(bytes(prefix) + cipher, _S4_TABLE)
