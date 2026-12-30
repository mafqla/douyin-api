# -*- coding: utf-8 -*-
"""补齐可从当前浏览器环境推导的 security-sdk Cookie 字段。

真实浏览器抓包表明：
- ``s_v_web_id``：设备指纹（verifyFp），登录后浏览器与 query 都会携带；
- ``x-web-secsdk-uid``：security-sdk 运行时生成的 UUID，保存在 localStorage
  ``web_runtime_security_uid``；
- ``bd_ticket_guard_ts_sign_id``：取自 localStorage
  ``security-sdk/s_sdk_sign_data_key/web_protect`` 的 ``ts_sign``；
- ``__ac_nonce`` / ``__ac_signature``：由 byted_acrawler 页面 JS 挑战生成的一对
  值，不能单独伪造；只有环境中同时存在完整一对时才同步；
- ``bd_ticket_guard_client_data`` / ``bd_ticket_guard_client_data_v2``：是随请求
  path + timestamp 动态签名的请求头载荷（见 utils/bd_ticket_guard.py），不是静态
  Cookie；这里不会把一次性签名写死进 Cookie。
"""
import json
import os
import re
import uuid
from urllib.parse import unquote

from utils.env import load_env

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
WEBSIGN_ENV_FILE = os.path.join(ROOT, 'lib', 'reverse', 'websign_env.json')
COOKIE_FILE = os.path.join(ROOT, 'config', 'cookie.json')
_UUID_RE = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')


def _parse_cookie_string(value):
    result = {}
    if not isinstance(value, str):
        return result
    for part in value.split('; '):
        if '=' not in part:
            continue
        key, val = part.split('=', 1)
        key = key.strip()
        if key:
            result[key] = val
    return result


def _load_websign_env():
    try:
        with open(WEBSIGN_ENV_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _decode_local_storage(raw):
    if isinstance(raw, (dict, list)):
        return raw
    if not isinstance(raw, str) or not raw:
        return {}
    value = raw
    for _ in range(3):
        if not isinstance(value, str):
            break
        try:
            value = json.loads(value)
        except ValueError:
            break
    return value if isinstance(value, dict) else {}


def _extract_ts_sign(local_storage):
    if not isinstance(local_storage, dict):
        return ''
    value = _decode_local_storage(local_storage.get('security-sdk/s_sdk_sign_data_key/web_protect'))
    if isinstance(value, dict) and isinstance(value.get('data'), str):
        try:
            value = json.loads(value['data'])
        except ValueError:
            pass
    ts_sign = value.get('ts_sign') if isinstance(value, dict) else ''
    return ts_sign if isinstance(ts_sign, str) and ts_sign.startswith('ts.') else ''


def _extract_cookie_ts_sign(cookie_value):
    if not isinstance(cookie_value, str) or not cookie_value:
        return ''
    raw = unquote(cookie_value)
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            value = obj.get('value', '')
            return value if isinstance(value, str) and value.startswith('ts.') else ''
        if isinstance(obj, str) and obj.startswith('ts.'):
            return obj
    except ValueError:
        pass
    return raw if raw.startswith('ts.') else ''


def generate_s_v_web_id():
    """按抖音网页 verifyFp 的格式生成设备指纹占位值。

    格式：verify_<8>_<8>_<4>_<4>_<4>_<12>（共 52 字符，字母数字）。
    """
    alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
    parts = [8, 8, 4, 4, 4, 12]
    body = '_'.join(
        ''.join(alphabet[b % len(alphabet)] for b in os.urandom(size))
        for size in parts
    )
    return f'verify_{body}'


def hydrate_security_cookies(cookies, local_storage=None, env=None, ua=''):
    """返回 ``(new_cookies, changed, env_updates)``。

    - 不修改传入的 cookies 字典；
    - ``changed`` 只包含本次补齐/修正的字段；
    - ``env_updates`` 包含需要同步回 websign_env.json 的 localStorage/cookie/ua。
    """
    load_env()
    base = dict(cookies or {})
    changed = {}
    env = env if isinstance(env, dict) else _load_websign_env()
    env_cookie = _parse_cookie_string(env.get('cookie', ''))
    storage = dict(local_storage) if isinstance(local_storage, dict) else dict(env.get('localStorage') or {})
    env_updates = {}

    # 1) s_v_web_id：优先沿用当前浏览器/环境值，缺失时才按 verifyFp 格式生成
    s_v = base.get('s_v_web_id') or env_cookie.get('s_v_web_id') or os.environ.get('DOUYIN_S_V_WEB_ID') or ''
    if not s_v:
        try:
            state_path = os.path.join(ROOT, 'config', 'browser_state.json')
            with open(state_path, 'r', encoding='utf-8') as f:
                state = json.load(f)
            if isinstance(state, dict):
                s_v = str(state.get('s_v_web_id') or '')
        except (OSError, ValueError):
            s_v = ''
    if not s_v:
        s_v = generate_s_v_web_id()
    if base.get('s_v_web_id') != s_v:
        base['s_v_web_id'] = s_v
        changed['s_v_web_id'] = s_v

    # 2) x-web-secsdk-uid：与 localStorage web_runtime_security_uid 保持一致
    uid = (base.get('x-web-secsdk-uid') or storage.get('web_runtime_security_uid')
           or env_cookie.get('x-web-secsdk-uid') or '')
    uid = str(uid).strip()
    if not _UUID_RE.match(uid):
        uid = str(uuid.uuid4())
    if base.get('x-web-secsdk-uid') != uid:
        base['x-web-secsdk-uid'] = uid
        changed['x-web-secsdk-uid'] = uid
    if str(storage.get('web_runtime_security_uid') or '') != uid:
        storage['web_runtime_security_uid'] = uid
        env_updates['localStorage'] = storage

    # 3) bd_ticket_guard_ts_sign_id：取自 security-sdk web_protect 的 ts_sign
    ts_sign = _extract_ts_sign(storage) or _extract_cookie_ts_sign(base.get('bd_ticket_guard_tssign'))
    if ts_sign and base.get('bd_ticket_guard_ts_sign_id') != ts_sign:
        base['bd_ticket_guard_ts_sign_id'] = ts_sign
        changed['bd_ticket_guard_ts_sign_id'] = ts_sign

    # 4) __ac_nonce / __ac_signature：必须成对，且只能来自 acrawler 页面挑战；
    #    环境里同时有完整一对时才同步，绝不单独伪造 nonce 或 signature。
    env_nonce = env_cookie.get('__ac_nonce', '')
    env_signature = env_cookie.get('__ac_signature', '')
    if (not base.get('__ac_nonce') and not base.get('__ac_signature')
            and env_nonce and env_signature):
        base['__ac_nonce'] = env_nonce
        base['__ac_signature'] = env_signature
        changed['__ac_nonce'] = env_nonce
        changed['__ac_signature'] = env_signature

    if changed:
        env_updates['cookie'] = '; '.join(f'{k}={v}' for k, v in base.items())
    if ua:
        env_updates['ua'] = ua
    return base, changed, env_updates


def persist_security_cookies(cookies=None, local_storage=None, ua=''):
    """同步 Cookie 与 websign_env.json，返回 changed 摘要。"""
    if cookies is None:
        try:
            with open(COOKIE_FILE, 'r', encoding='utf-8') as f:
                cookies = json.load(f)
        except (OSError, ValueError):
            cookies = {}
    env = _load_websign_env()
    new_cookies, changed, env_updates = hydrate_security_cookies(
        cookies, local_storage=local_storage, env=env, ua=ua)
    cookie_str = '; '.join(f'{k}={v}' for k, v in new_cookies.items()) if new_cookies else ''
    if cookie_str and env.get('cookie') != cookie_str:
        env_updates['cookie'] = cookie_str
    if not changed and not env_updates:
        return changed

    # 写回 websign_env.json（保持其余环境字段不变）
    if env_updates:
        if isinstance(env_updates.get('localStorage'), dict):
            env.setdefault('localStorage', {}).update(env_updates['localStorage'])
        if env_updates.get('cookie'):
            env['cookie'] = env_updates['cookie']
        if env_updates.get('ua'):
            env['ua'] = env_updates['ua']
        tmp = WEBSIGN_ENV_FILE + f'.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(env, f, ensure_ascii=False, indent=2)
        os.replace(tmp, WEBSIGN_ENV_FILE)

    if changed:
        try:
            from utils import cookies as cookie_store
            cookie_store.save_cookie(new_cookies)
        except Exception:
            tmp = COOKIE_FILE + f'.{os.getpid()}.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(new_cookies, f, ensure_ascii=False, indent=2)
            os.replace(tmp, COOKIE_FILE)
    return changed


if __name__ == '__main__':
    summary = persist_security_cookies()
    print('补齐字段:', ', '.join(sorted(summary.keys())) if summary else '无（字段已完整）')
