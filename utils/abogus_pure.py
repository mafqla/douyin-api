# -*- coding: utf-8 -*-
"""
纯 Python a_bogus 生成器（算法版，与 query/UA 绑定）

移植自开源项目 Johnserf-Seed/f2 的 f2/utils/abogus.py（Apache License 2.0）：
https://github.com/Johnserf-Seed/f2/blob/main/f2/utils/abogus.py
在其基础上做了如下适配：
  - 使用仓库内纯 Python SM3 实现，去掉 gmssl 依赖；
  - 保持对外入口 generate_abogus(url, timestamp=None, user_agent=None, body="", method="GET")；
  - transform_bytes 每次调用前重置 big_array，支持同一实例/模块连续多次生成；
  - 支持传入固定 timestamp（毫秒），便于测试对齐。

生成结果与请求参数（query）、User-Agent、浏览器指纹、时间戳强相关，替代原
先按时间戳查表 XOR 的旧方案。
"""
import random
import time
from typing import List, Optional, Union
from urllib.parse import quote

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


# ---------------- 开源 f2 ABogus 算法移植 ----------------

_BIG_ARRAY_TEMPLATE = [
    121, 243, 55, 234, 103, 36, 47, 228, 30, 231, 106, 6, 115, 95, 78, 101, 250, 207, 198, 50,
    139, 227, 220, 105, 97, 143, 34, 28, 194, 215, 18, 100, 159, 160, 43, 8, 169, 217, 180, 120,
    247, 45, 90, 11, 27, 197, 46, 3, 84, 72, 5, 68, 62, 56, 221, 75, 144, 79, 73, 161,
    178, 81, 64, 187, 134, 117, 186, 118, 16, 241, 130, 71, 89, 147, 122, 129, 65, 40, 88, 150,
    110, 219, 199, 255, 181, 254, 48, 4, 195, 248, 208, 32, 116, 167, 69, 201, 17, 124, 125, 104,
    96, 83, 80, 127, 236, 108, 154, 126, 204, 15, 20, 135, 112, 158, 13, 1, 188, 164, 210, 237,
    222, 98, 212, 77, 253, 42, 170, 202, 26, 22, 29, 182, 251, 10, 173, 152, 58, 138, 54, 141,
    185, 33, 157, 31, 252, 132, 233, 235, 102, 196, 191, 223, 240, 148, 39, 123, 92, 82, 128, 109,
    57, 24, 38, 113, 209, 245, 2, 119, 153, 229, 189, 214, 230, 174, 232, 63, 52, 205, 86, 140,
    66, 175, 111, 171, 246, 133, 238, 193, 99, 60, 74, 91, 225, 51, 76, 37, 145, 211, 166, 151,
    213, 206, 0, 200, 244, 176, 218, 44, 184, 172, 49, 216, 93, 168, 53, 21, 183, 41, 67, 85,
    224, 155, 226, 242, 87, 177, 146, 70, 190, 12, 162, 19, 137, 114, 25, 165, 163, 192, 23, 59,
    9, 94, 179, 107, 35, 7, 142, 131, 239, 203, 149, 136, 61, 249, 14, 156,
]

_S4_TABLE = "Dkdpgh2ZmsQB80/MfvV36XI1R45-WUAlEixNLwoqYTOPuzKFjJnry79HbGcaStCe"
_S4_TABLE_2 = "ckdp1h4ZKsUB80/Mfvw36XIgR25+WQAlEi7NLboqYTOPuzmFjJnryx9HVGDaStCe"
_ALPHABETS = [_S4_TABLE, _S4_TABLE_2]


def _js_shift_right(val: int, n: int) -> int:
    return (val % 0x100000000) >> n


def _generate_random_bytes(length: int = 3) -> str:
    def one() -> List[str]:
        rd = int(random.random() * 10000)
        return [
            chr(((rd & 255) & 170) | 1),
            chr(((rd & 255) & 85) | 2),
            chr((_js_shift_right(rd, 8) & 170) | 5),
            chr((_js_shift_right(rd, 8) & 85) | 40),
        ]

    result: List[str] = []
    for _ in range(length):
        result.extend(one())
    return "".join(result)


def _to_char_array(s: str) -> List[int]:
    return [ord(c) for c in s]


def _to_char_str(arr) -> str:
    return "".join(chr(i) for i in arr)


def _sm3_to_array(input_data) -> List[int]:
    return sm3_digest(input_data)


def _add_salt(param: str, salt: str) -> str:
    return param + salt


def _params_to_array(param, salt: str, add_salt: bool = True) -> List[int]:
    if isinstance(param, str) and add_salt:
        param = _add_salt(param, salt)
    return _sm3_to_array(param)


def _transform_bytes(bytes_list: List[int]) -> str:
    """对字节列表做置换混淆（big_array 每次使用全新副本）。"""
    big_array = list(_BIG_ARRAY_TEMPLATE)
    bytes_str = _to_char_str(bytes_list)
    result_str: List[str] = []
    index_b = big_array[1]
    initial_value = 0
    value_e = 0
    for index, char in enumerate(bytes_str):
        if index == 0:
            initial_value = big_array[index_b]
            sum_initial = index_b + initial_value
            big_array[1] = initial_value
            big_array[index_b] = index_b
        else:
            sum_initial = initial_value + value_e
        char_value = ord(char)
        sum_initial %= len(big_array)
        value_f = big_array[sum_initial]
        encrypted_char = char_value ^ value_f
        result_str.append(chr(encrypted_char))
        # 交换数组元素
        value_e = big_array[(index + 2) % len(big_array)]
        sum_initial = (index_b + value_e) % len(big_array)
        initial_value = big_array[sum_initial]
        big_array[sum_initial] = big_array[(index + 2) % len(big_array)]
        big_array[(index + 2) % len(big_array)] = initial_value
        index_b = sum_initial
    return "".join(result_str)


def _base64_encode(input_string: str, alphabet: str) -> str:
    binary_string = "".join(["{:08b}".format(ord(char)) for char in input_string])
    padding_length = (6 - len(binary_string) % 6) % 6
    binary_string += "0" * padding_length
    base64_indices = [
        int(binary_string[i:i + 6], 2) for i in range(0, len(binary_string), 6)
    ]
    output_string = "".join([alphabet[index] for index in base64_indices])
    output_string += "=" * (padding_length // 2)
    return output_string


def _abogus_encode(abogus_bytes_str: str, alphabet: str) -> str:
    abogus: List[str] = []
    length = len(abogus_bytes_str)
    for i in range(0, length, 3):
        if i + 2 < length:
            n = (
                (ord(abogus_bytes_str[i]) << 16)
                | (ord(abogus_bytes_str[i + 1]) << 8)
                | ord(abogus_bytes_str[i + 2])
            )
        elif i + 1 < length:
            n = (ord(abogus_bytes_str[i]) << 16) | (ord(abogus_bytes_str[i + 1]) << 8)
        else:
            n = ord(abogus_bytes_str[i]) << 16
        for j, k in zip(range(18, -1, -6), (0xFC0000, 0x03F000, 0x0FC0, 0x3F)):
            if j == 6 and i + 1 >= length:
                break
            if j == 0 and i + 2 >= length:
                break
            abogus.append(alphabet[(n & k) >> j])
    abogus.append("=" * ((4 - len(abogus) % 4) % 4))
    return "".join(abogus)


def _rc4_encrypt(key: bytes, plaintext: str) -> bytes:
    s = list(range(256))
    j = 0
    for i in range(256):
        j = (j + s[i] + key[i % len(key)]) % 256
        s[i], s[j] = s[j], s[i]
    i = j = 0
    ciphertext: List[int] = []
    for char in plaintext:
        i = (i + 1) % 256
        j = (j + s[i]) % 256
        s[i], s[j] = s[j], s[i]
        k = s[(s[i] + s[j]) % 256]
        ciphertext.append(ord(char) ^ k)
    return bytes(ciphertext)


class BrowserFingerprintGenerator:
    @classmethod
    def generate_fingerprint(cls, browser_type: str = "Edge") -> str:
        platform = "MacIntel" if browser_type == "Safari" else "Win32"
        return cls._generate_fingerprint(platform)

    @staticmethod
    def _generate_fingerprint(platform: str = "Win32") -> str:
        inner_width = random.randint(1024, 1920)
        inner_height = random.randint(768, 1080)
        outer_width = inner_width + random.randint(24, 32)
        outer_height = inner_height + random.randint(75, 90)
        screen_x = 0
        screen_y = random.choice([0, 30])
        size_width = random.randint(1024, 1920)
        size_height = random.randint(768, 1080)
        avail_width = random.randint(1280, 1920)
        avail_height = random.randint(800, 1080)
        return (
            f"{inner_width}|{inner_height}|{outer_width}|{outer_height}|"
            f"{screen_x}|{screen_y}|0|0|{size_width}|{size_height}|"
            f"{avail_width}|{avail_height}|{inner_width}|{inner_height}|24|24|{platform}"
        )


class ABogus:
    """基于开源 f2 实现的新版 a_bogus 算法（salt=cus，pageId=0）。"""

    def __init__(self, fp: str = "", user_agent: str = "", options=None, timestamp: Optional[int] = None):
        self.aid = 6383
        self.pageId = 0
        self.salt = "cus"
        self.boe = False
        self.ddrt = 8.5
        self.ic = 8.5
        self.paths = [
            "^/webcast/",
            "^/aweme/v1/",
            "^/aweme/v2/",
            "/v1/message/send",
            "^/live/",
            "^/captcha/",
            "^/ecom/",
        ]
        self.options = options if options is not None else [0, 1, 14]
        self.ua_key = b"\x00\x01\x0E"
        self.character = _S4_TABLE
        self.character2 = _S4_TABLE_2
        self.character_list = [self.character, self.character2]
        self.user_agent = (
            user_agent
            if user_agent
            else "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0"
        )
        self.browser_fp = fp if fp else BrowserFingerprintGenerator.generate_fingerprint("Edge")
        self.sort_index = [
            18, 20, 52, 26, 30, 34, 58, 38, 40, 53, 42, 21, 27, 54, 55, 31, 35, 57, 39, 41, 43, 22, 28,
            32, 60, 36, 23, 29, 33, 37, 44, 45, 59, 46, 47, 48, 49, 50, 24, 25, 65, 66, 70, 71,
        ]
        self.sort_index_2 = [
            18, 20, 26, 30, 34, 38, 40, 42, 21, 27, 31, 35, 39, 41, 43, 22, 28, 32, 36, 23, 29, 33, 37,
            44, 45, 46, 47, 48, 49, 50, 24, 25, 52, 53, 54, 55, 57, 58, 59, 60, 65, 66, 70, 71,
        ]
        self.timestamp = timestamp

    def generate_abogus(self, params: str, body: str = "") -> tuple:
        ab_dir = {
            8: 3,
            15: {
                "aid": self.aid,
                "pageId": self.pageId,
                "boe": self.boe,
                "ddrt": self.ddrt,
                "paths": self.paths,
                "track": {"mode": 0, "delay": 300, "paths": []},
                "dump": True,
                "rpU": "",
            },
            18: 44,
            19: [1, 0, 1, 0, 1],
            66: 0,
            69: 0,
            70: 0,
            71: 0,
        }
        start_encryption = int(self.timestamp if self.timestamp is not None else time.time() * 1000)
        end_encryption = int(time.time() * 1000) if self.timestamp is None else start_encryption + random.randint(1, 3)

        array1 = _params_to_array(_params_to_array(params, self.salt), self.salt)
        array2 = _params_to_array(_params_to_array(body, self.salt), self.salt)
        ua_base64 = _base64_encode(
            _to_char_str(list(_rc4_encrypt(self.ua_key, self.user_agent))),
            self.character2,
        )
        array3 = _params_to_array(ua_base64, self.salt, add_salt=False)

        ab_dir[20] = (start_encryption >> 24) & 255
        ab_dir[21] = (start_encryption >> 16) & 255
        ab_dir[22] = (start_encryption >> 8) & 255
        ab_dir[23] = start_encryption & 255
        ab_dir[24] = int(start_encryption / 256 / 256 / 256 / 256) >> 0
        ab_dir[25] = int(start_encryption / 256 / 256 / 256 / 256 / 256) >> 0

        ab_dir[26] = (self.options[0] >> 24) & 255
        ab_dir[27] = (self.options[0] >> 16) & 255
        ab_dir[28] = (self.options[0] >> 8) & 255
        ab_dir[29] = self.options[0] & 255

        ab_dir[30] = int(self.options[1] / 256) & 255
        ab_dir[31] = (self.options[1] % 256) & 255
        ab_dir[32] = (self.options[1] >> 24) & 255
        ab_dir[33] = (self.options[1] >> 16) & 255

        ab_dir[34] = (self.options[2] >> 24) & 255
        ab_dir[35] = (self.options[2] >> 16) & 255
        ab_dir[36] = (self.options[2] >> 8) & 255
        ab_dir[37] = self.options[2] & 255

        ab_dir[38] = array1[21]
        ab_dir[39] = array1[22]
        ab_dir[40] = array2[21]
        ab_dir[41] = array2[22]
        ab_dir[42] = array3[23]
        ab_dir[43] = array3[24]

        ab_dir[44] = (end_encryption >> 24) & 255
        ab_dir[45] = (end_encryption >> 16) & 255
        ab_dir[46] = (end_encryption >> 8) & 255
        ab_dir[47] = end_encryption & 255
        ab_dir[48] = ab_dir[8]
        ab_dir[49] = int(end_encryption / 256 / 256 / 256 / 256) >> 0
        ab_dir[50] = int(end_encryption / 256 / 256 / 256 / 256 / 256) >> 0

        ab_dir[51] = (self.pageId >> 24) & 255
        ab_dir[52] = (self.pageId >> 16) & 255
        ab_dir[53] = (self.pageId >> 8) & 255
        ab_dir[54] = self.pageId & 255
        ab_dir[55] = self.pageId
        ab_dir[56] = self.aid
        ab_dir[57] = self.aid & 255
        ab_dir[58] = (self.aid >> 8) & 255
        ab_dir[59] = (self.aid >> 16) & 255
        ab_dir[60] = (self.aid >> 24) & 255

        ab_dir[64] = len(self.browser_fp)
        ab_dir[65] = len(self.browser_fp)

        sorted_values = [ab_dir.get(i, 0) for i in self.sort_index]
        edge_fp_array = _to_char_array(self.browser_fp)
        ab_xor = 0
        for index in range(len(self.sort_index_2) - 1):
            if index == 0:
                ab_xor = ab_dir.get(self.sort_index_2[index], 0)
            ab_xor ^= ab_dir.get(self.sort_index_2[index + 1], 0)
        sorted_values.extend(edge_fp_array)
        sorted_values.append(ab_xor)

        abogus_bytes_str = _generate_random_bytes() + _transform_bytes(sorted_values)
        abogus = _abogus_encode(abogus_bytes_str, self.character)
        return (f"{params}&a_bogus={abogus}", abogus, self.user_agent, body)


def generate_abogus(
    url: str,
    timestamp: Optional[int] = None,
    user_agent: Optional[str] = None,
    body: str = "",
    method: str = "GET",
    fp: Optional[str] = None,
) -> str:
    """生成与 query/UA 绑定的 a_bogus。

    Args:
        url: 完整 URL（含 ?query），或直接传 query 字符串
        timestamp: 毫秒时间戳（可选，默认当前时间）
        user_agent: 与 HTTP 请求头一致的 User-Agent（强烈建议传入）
        body: POST body（application/x-www-form-urlencoded），GET 传空
        method: GET / POST
        fp: 浏览器指纹（可选，默认随机 Edge 指纹）
    Returns:
        a_bogus 字符串
    """
    if "?" in url:
        params = url.split("?", 1)[1]
    else:
        params = url
    options = [0, 1, 8] if str(method).upper() == "GET" else [0, 1, 14]
    ab = ABogus(fp=fp or "", user_agent=user_agent or "", options=options, timestamp=timestamp)
    _, abogus, _, _ = ab.generate_abogus(params=params, body=body or "")
    return abogus