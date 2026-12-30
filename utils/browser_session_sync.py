# -*- coding: utf-8 -*-
"""浏览器登录会话同步与扫码登录后的 security-sdk 票据初始化。

两种入口：
1. ``sync_browser_session(cookies, local_storage, ua)``：
   把已在浏览器（Edge）登录好的 douyin.com Cookie 与 security-sdk 相关
   localStorage 合并写入 ``config/cookie.json`` / ``lib/reverse/websign_env.json``，
   并刷新 ``Request`` 运行时，用于“沿用浏览器当前登录会话”。
2. ``bootstrap_ticket_guard_headless(cookie_dict)``：
   扫码登录拿到新 Cookie 后，启动**独立无头 Edge 调试 profile**（绝不操作用户
   日常 Edge），注入新 Cookie 访问抖音页面，让页面 security-sdk 运行并回写
   ``bd_ticket_guard_*`` Cookie / ``security-sdk/*`` localStorage。
"""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time

from loguru import logger

from utils import cookies as cookie_store

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
WEBSIGN_ENV_FILE = os.path.join(ROOT, 'lib', 'reverse', 'websign_env.json')

SECURITY_LS_PREFIXES = (
    'security-sdk/',
    '__tea_cache_tokens_',
    'web_security_runtime_cache',
    'web_runtime_security_uid',
    'x-secsdk-csrf-session',
    'SLARDARuc_secure_sdk',
    'ztsdk_tcc_config',
)

_BOOTSTRAP_LOCK = threading.Lock()
_BOOTSTRAP_STARTED = False


def _normalize_ls_value(value):
    """websign_env.json 的 localStorage 以字符串保存，兼容对象/字符串。"""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _extract_ts_sign(local_storage):
    if not isinstance(local_storage, dict):
        return ''
    raw = local_storage.get('security-sdk/s_sdk_sign_data_key/web_protect')
    if not raw:
        return ''
    try:
        obj = raw if isinstance(raw, dict) else json.loads(raw)
        # websign_env / CDP 导出可能是 {"data": "<json str>"} 包装
        if isinstance(obj, dict) and isinstance(obj.get('data'), str):
            inner = json.loads(obj['data'])
            if isinstance(inner, dict):
                obj = inner
        ts_sign = obj.get('ts_sign') if isinstance(obj, dict) else ''
        return ts_sign if isinstance(ts_sign, str) and ts_sign.startswith('ts.') else ''
    except Exception:
        return ''


def _normalize_cookie_input(cookie_input):
    """支持 dict / Cookie 头字符串 / CDP cookies 列表。"""
    if isinstance(cookie_input, str):
        return cookie_store.normalize_cookie(cookie_input)
    if isinstance(cookie_input, dict):
        return cookie_store.normalize_cookie(cookie_input)
    if isinstance(cookie_input, list):
        jar = {}
        for item in cookie_input:
            if not isinstance(item, dict):
                continue
            domain = str(item.get('domain') or '.douyin.com').lower()
            if 'douyin.com' not in domain:
                continue
            name = item.get('name')
            if name:
                jar[str(name)] = '' if item.get('value') is None else str(item.get('value'))
        return jar
    return {}


def sync_browser_session(cookie_input=None, local_storage=None, ua='', source='browser'):
    """同步浏览器当前登录会话 Cookie / security-sdk localStorage 到后端。

    :return: dict 摘要（cookie 数量、是否带 sessionid、票据 localStorage 数量等）
    """
    from utils.request import Request

    new_cookies = _normalize_cookie_input(cookie_input) if cookie_input is not None else {}
    ls_updates = {}
    if isinstance(local_storage, dict):
        for k, v in local_storage.items():
            if any(str(k).startswith(p) for p in SECURITY_LS_PREFIXES):
                ls_updates[str(k)] = _normalize_ls_value(v)

    current = {}
    try:
        with open(Request.COOKIE_FILE, 'r', encoding='utf-8') as f:
            current = cookie_store.normalize_cookie(json.load(f))
    except Exception:
        current = {}

    if new_cookies:
        # 换账号/换浏览器会话时清掉旧账号遗留的身份 Cookie
        for stale_key in Request.ACCOUNT_BOUND_COOKIES:
            if stale_key not in new_cookies:
                current.pop(stale_key, None)
        current.update(new_cookies)

    ts_sign = _extract_ts_sign(ls_updates)
    if ts_sign and not current.get('bd_ticket_guard_ts_sign_id'):
        current['bd_ticket_guard_ts_sign_id'] = ts_sign

    try:
        with open(WEBSIGN_ENV_FILE, 'r', encoding='utf-8') as f:
            env = json.load(f)
    except Exception:
        env = {}
    storage = env.get('localStorage') if isinstance(env.get('localStorage'), dict) else {}
    # CDP 导出时浏览器 localStorage 可能全量返回，同步阶段已过滤关键前缀
    if ls_updates:
        storage.update(ls_updates)

    # 补齐 s_v_web_id / x-web-secsdk-uid / bd_ticket_guard_ts_sign_id 等可推导字段
    from utils.security_cookies import hydrate_security_cookies
    current, hydrated, env_updates = hydrate_security_cookies(
        current, local_storage=storage, env=env, ua=ua)

    if ls_updates or hydrated or env_updates:
        storage.update(env_updates.get('localStorage') or {})
        env['localStorage'] = storage
        if current:
            env['cookie'] = cookie_store.cookies_dict_to_str(current)
        if ua:
            env['ua'] = ua
        tmp = WEBSIGN_ENV_FILE + f'.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(env, f, ensure_ascii=False, indent=2)
        os.replace(tmp, WEBSIGN_ENV_FILE)

    if current:
        cookie_store.save_cookie(current)
        Request._COOKIE_FILE_SIG = Request._cookie_file_signature()
        Request._sync_login_runtime(current, ua=ua)
    logger.success(
        f'浏览器会话已同步({source})：cookies={len(new_cookies)} '
        f'has_sessionid={bool(current.get("sessionid"))} '
        f'security_ls={len(ls_updates)} '
        f'has_ticket_guard={bool(current.get("bd_ticket_guard_ticket")) or bool(current.get("bd_ticket_guard_ts_sign_id"))}'
    )
    return {
        'ok': True,
        'cookies': len(new_cookies),
        'has_sessionid': bool(current.get('sessionid')),
        'security_storage': len(ls_updates),
        'has_ticket_guard': bool(
            current.get('bd_ticket_guard_ticket')
            or current.get('bd_ticket_guard_ts_sign_id')
            or current.get('bd_ticket_guard_client_data')
            or current.get('bd_ticket_guard_client_data_v2')
        ),
    }


def _find_edge_executable():
    candidates = [
        os.environ.get('DOUYIN_EDGE_PATH'),
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return ''


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def bootstrap_ticket_guard_headless(cookies=None, timeout=15):
    """用独立无头 Edge 让新扫码会话完成 security-sdk 初始化并回写票据。

    注意：始终使用临时 user-data-dir，不连接、不关闭、不操作用户日常 Edge。
    """
    edge = _find_edge_executable()
    if not edge:
        logger.warning('未找到 Edge，跳过 security-sdk 票据初始化')
        return False
    try:
        import urllib.request
        import websocket
    except Exception as e:
        logger.warning(f'缺少 websocket-client，跳过 security-sdk 票据初始化: {e}')
        return False

    from utils.request import Request

    if cookies is None:
        cookies = Request().COOKIES
    if not cookies:
        return False

    try:
        with open(WEBSIGN_ENV_FILE, 'r', encoding='utf-8') as f:
            env = json.load(f)
        local_storage = env.get('localStorage') or {}
    except Exception:
        local_storage = {}

    tmp_root = os.path.join(ROOT, '.tmp')
    os.makedirs(tmp_root, exist_ok=True)
    profile = tempfile.mkdtemp(prefix='edge_ticket_', dir=tmp_root)
    port = _free_port()
    proc = None
    ws = None
    try:
        ua = env.get('ua') or Request.HEADERS.get('User-Agent', '')
        proc = subprocess.Popen(
            [
                edge, '--headless=new', '--disable-gpu', '--no-first-run',
                '--no-default-browser-check', '--disable-extensions',
                f'--remote-debugging-port={port}', f'--user-data-dir={profile}',
                '--window-size=1400,900', 'about:blank',
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        version = None
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                version = json.load(urllib.request.urlopen(
                    f'http://127.0.0.1:{port}/json/version', timeout=2))
                break
            except Exception:
                time.sleep(0.4)
        if not version:
            logger.warning('无头 Edge 启动失败，security-sdk 票据初始化中止')
            return False

        tab = json.load(urllib.request.urlopen(urllib.request.Request(
            f'http://127.0.0.1:{port}/json/new?about:blank', method='PUT'), timeout=5))
        ws = websocket.create_connection(tab['webSocketDebuggerUrl'], max_size=None, timeout=30)
        seq = [0]

        def send(method, params=None, wait=20):
            seq[0] += 1
            mid = seq[0]
            ws.send(json.dumps({'id': mid, 'method': method, 'params': params or {}}))
            t0 = time.time()
            while time.time() - t0 < wait:
                try:
                    msg = json.loads(ws.recv())
                except Exception:
                    break
                if msg.get('id') == mid:
                    return msg
            return {}

        def evaluate(expr):
            res = send('Runtime.evaluate', {'expression': expr, 'returnByValue': True}).get('result', {})
            return res.get('result', {}).get('value')

        send('Page.enable')
        send('Network.enable')
        send('Runtime.enable')
        if ua:
            send('Network.setUserAgentOverride', {'userAgent': ua})
        for k, v in cookies.items():
            send('Network.setCookie', {
                'name': str(k), 'value': '' if v is None else str(v),
                'domain': '.douyin.com', 'path': '/', 'secure': True,
            })
        init_js = "try{" + ";".join(
            "localStorage.setItem(%s,%s)" % (
                json.dumps(str(k), ensure_ascii=False),
                json.dumps(_normalize_ls_value(v), ensure_ascii=False),
            ) for k, v in local_storage.items()
        ) + "}catch(e){}"
        send('Page.addScriptToEvaluateOnNewDocument', {'source': init_js})
        send('Page.navigate', {'url': 'https://www.douyin.com/'})

        found_ticket = False
        all_cookies = []
        browser_ls = {}
        deadline = time.time() + max(5, timeout)
        while time.time() < deadline:
            time.sleep(0.8)
            ck = send('Network.getAllCookies').get('result', {}).get('cookies', [])
            names = {c.get('name') for c in ck}
            if 'bd_ticket_guard_ticket' in names or 'bd_ticket_guard_ts_sign_id' in names:
                found_ticket = True
                all_cookies = ck
                break
            title = evaluate('document.title') or ''
            if '验证码' in str(title) or 'captcha' in str(title).lower():
                logger.warning('无头 Edge 访问抖音页面触发了验证码，security-sdk 票据初始化未完成')
                break

        if found_ticket:
            raw_ls = evaluate(
                "JSON.stringify(Object.fromEntries(Object.keys(localStorage).map(k=>[k,localStorage.getItem(k)])))"
            )
            if raw_ls:
                try:
                    browser_ls = json.loads(raw_ls)
                except Exception:
                    browser_ls = {}
            # 浏览器可能返回全部 localStorage，sync 内部只合并 security-sdk 等关键前缀
            summary = sync_browser_session(all_cookies, browser_ls, ua=ua, source='headless-bootstrap')
            logger.success(f'扫码登录 security-sdk 票据初始化完成: {summary}')
            return True

        logger.warning('未在无头 Edge 中获取到 bd_ticket_guard 票据，保持当前 Cookie 不变')
        return False
    except Exception as e:
        logger.warning(f'security-sdk 票据初始化失败: {e}')
        return False
    finally:
        try:
            if ws is not None:
                ws.close()
        except Exception:
            pass
        try:
            if proc is not None and proc.poll() is None:
                proc.kill()
        except Exception:
            pass
        shutil.rmtree(profile, ignore_errors=True)


def schedule_ticket_guard_bootstrap(cookies=None, timeout=15):
    """在扫码登录确认后后台初始化 security-sdk 票据，不阻塞登录轮询响应。"""
    global _BOOTSTRAP_STARTED
    if os.environ.get('DOUYIN_SECURITY_TICKET_BOOTSTRAP', '1').lower() in ('0', 'false', 'no', 'off'):
        return False

    def runner():
        global _BOOTSTRAP_STARTED
        try:
            bootstrap_ticket_guard_headless(dict(cookies or {}), timeout=timeout)
        finally:
            with _BOOTSTRAP_LOCK:
                _BOOTSTRAP_STARTED = False

    with _BOOTSTRAP_LOCK:
        if _BOOTSTRAP_STARTED:
            return False
        _BOOTSTRAP_STARTED = True
    threading.Thread(target=runner, name='douyin-ticket-bootstrap', daemon=True).start()
    return True