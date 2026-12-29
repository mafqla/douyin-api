import os

import httpx
import ujson as json
from loguru import logger
import browser_cookie3

from utils.util import save_json

# 每次 cookie 变更时递增，供 Request 实例按需刷新
COOKIE_VERSION = 0


def get_cookie_dict(cookie='') -> dict:
    if cookie:
        # 自动读取的cookie有效期短，且不一定有效
        if cookie in ['edge', 'chrome']:
            cj = eval(f"browser_cookie3.{cookie}(domain_name='douyin.com')")
            cookie = dict(httpx.Cookies(cj))
        else:
            cookie = normalize_cookie(cookie)
        if cookie:
            save_cookie(cookie)
            return cookie

    # cookie.json / cookie.txt 可能只是空壳（如 {} 或空文件），此时继续往下兜底
    for path in ('config/cookie.json', 'config/cookie.txt'):
        if not os.path.exists(path):
            continue
        with open(path, 'r', encoding='utf-8') as f:
            cookie = normalize_cookie(f.read())
        if cookie:
            # 读到的若是损坏的旧格式，修复后回写一次
            save_cookie(cookie)
            return cookie
        logger.warning(f'{path} 中没有有效 cookie，已跳过')

    logger.warning('未找到可用 cookie，请粘贴浏览器 cookie（形如 k=v; k2=v2）')
    cookie = normalize_cookie(input('请输入cookie:'))
    if cookie:
        save_cookie(cookie)
    return cookie


def normalize_cookie(cookie) -> dict:
    """把任意形态的 cookie 输入统一成扁平 {name: value} 字典。

    支持：
      - 已是 dict（直接用）
      - JSON 字符串 {"k":"v",...}
      - 浏览器 cookie 字符串 "k=v; k2=v2"
      - 被多层 JSON 序列化损坏的内容（历史 bug 产物），自动逐层解开
    """
    obj = cookie
    # 最多解 10 层，防御历史上的多重 JSON.stringify 嵌套
    for _ in range(10):
        if isinstance(obj, dict):
            # 空字典（如损坏成 {} 的 cookie 文件）直接返回，避免后续取 keys[0] 越界
            if not obj:
                return {}
            # 已是扁平 cookie 字典
            if 'sessionid' in obj or 'ttwid' in obj or _looks_flat(obj):
                obj.pop('', None)
                return obj
            keys = list(obj.keys())
            # 损坏形态：{ "<整段JSON字符串>": "<尾巴>" }
            if len(keys) <= 2 and isinstance(keys[0], str) and keys[0].lstrip().startswith('{'):
                cand, tail = keys[0], obj[keys[0]]
                for attempt in (cand, cand + '"' + str(tail) + '"}', cand + str(tail)):
                    try:
                        obj = json.loads(attempt)
                        break
                    except ValueError:
                        continue
                else:
                    obj.pop('', None)
                    return obj
                continue
            obj.pop('', None)
            return obj
        if isinstance(obj, str):
            s = obj.strip()
            # 优先按 JSON 解析（兼容被多次 stringify 成 "\"{...}\"" 的字符串）
            if s.startswith('{') or s.startswith('"'):
                try:
                    obj = json.loads(s)
                    continue
                except ValueError:
                    pass
            # 否则按浏览器 cookie 字符串解析
            return cookies_str_to_dict(s)
        # 其它类型，尽力转 dict
        try:
            return dict(obj)
        except Exception:
            return {}
    # 兜底
    return obj if isinstance(obj, dict) else {}


def _looks_flat(d: dict) -> bool:
    """判断字典是否像扁平 cookie（key 短、无 JSON 串当 key）。"""
    if not d:
        return False
    for k in d.keys():
        if not isinstance(k, str) or len(k) > 120 or k.lstrip().startswith('{'):
            return False
    return True


def save_cookie(cookie: dict):
    """保存 Cookie 到本地 config/cookie.json（已被 .gitignore 忽略，不会提交）。"""
    global COOKIE_VERSION
    # 始终保存扁平字典，避免重复 JSON 包裹
    if not isinstance(cookie, dict):
        cookie = normalize_cookie(cookie)
    save_json('config/cookie', cookie)
    COOKIE_VERSION += 1


def test_cookie(cookie):
    url = 'https://sso.douyin.com/check_login/'
    if type(cookie) is dict:
        cookie_dict = cookie
    elif type(cookie) is str:
        cookie_dict = cookies_str_to_dict(cookie)

    res = httpx.get(url, cookies=cookie_dict).json()
    if res['has_login'] is True:
        logger.success('cookie已登录')
        return True
    else:
        logger.error('cookie未登录')
        return False


def cookies_str_to_dict(cookie_string: str) -> dict:
    cookies = cookie_string.strip().split('; ')
    cookie_dict = {}
    for cookie in cookies:
        if cookie == '' or cookie == 'douyin.com' or '=' not in cookie:
            continue
        key, value = cookie.split('=', 1)
        key = key.strip()
        if key:
            cookie_dict[key] = value
    return cookie_dict


def cookies_dict_to_str(cookie_string: dict) -> str:
    return '; '.join([f'{key}={value}' for key, value in cookie_string.items()])


if __name__ == "__main__":
    save_json('edge_cookie', get_cookie_dict())
    # save_json('dict_cookie', cookies_to_dict(x))
