# -*- encoding: utf-8 -*-
'''
@File    :   request.py
@Time    :   2024年07月15日
@Author  :   erma0
@Version :   1.1
@Link    :   参考   https://github.com/ShilongLee/Crawler/blob/main/service/douyin/logic/common.py
@Desc    :   抖音sign
'''
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
from urllib.parse import quote

import httpx
from loguru import logger

from utils import cookies as cookie_store
from utils.cookies import get_cookie_dict
from utils.env import load_env, set_env_values
from utils.execjs_fix import execjs


# import requests


class Request(object):
    HOST = 'https://www.douyin.com'
    LIVE_HOST = 'https://live.douyin.com'
    WEB2_HOST = 'https://www-hj.douyin.com'
    PARAMS = {
        'device_platform': 'webapp',
        'aid': '6383',
        'channel': 'channel_pc_web',
        'update_version_code': '170400',
        'pc_client_type': '1',  # Windows
        'version_code': '190500',
        'version_name': '19.5.0',
        'cookie_enabled': 'true',
        'screen_width': '2560',  # from cookie dy_swidth
        'screen_height': '1440',  # from cookie dy_sheight
        'browser_language': 'zh-CN',
        'browser_platform': 'Win32',
        'browser_name': 'Chrome',
        'browser_version': '126.0.0.0',
        'browser_online': 'true',
        'engine_name': 'Blink',
        'engine_version': '126.0.0.0',
        'os_name': 'Windows',
        'os_version': '10',
        'cpu_core_num': '24',  # device_web_cpu_core
        'device_memory': '8',  # device_web_memory_size
        'platform': 'PC',
        'downlink': '10',
        'effective_type': '4g',
        'round_trip_time': '50',
        # 'webid': '',   # from doc
        # 'verifyFp': '',   # from cookie s_v_web_id
        # 'fp': '', # from cookie s_v_web_id
        # 'msToken': '',  # from cookie msToken
        # 'a_bogus': '' # sign
    }
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
        "sec-ch-ua-platform": "Windows",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua": '"Not/A)Brand";v="8", "Chromium";v="126", "Google Chrome";v="126"',
        "referer": "https://www.douyin.com/?recommend=1",
        "priority": "u=1, i",
        "pragma": "no-cache",
        "cache-control": "no-cache",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
        "accept": "application/json, text/plain, */*",
        "dnt": "1",
    }
    filepath = os.path.dirname(__file__)
    # 需要 secsdk 三件套签名（uifid+timestamp+x-secsdk-web-signature）的接口
    # 缺失该签名会被网关拦截：403 Blocked by ArgusSecurityPlugin Signature Not Found
    # 或返回空对象 {}
    WEBSIGN_URIS = [
        '/aweme/v1/web/tab/feed/',
        '/aweme/v1/web/aweme/favorite/',
        '/aweme/v2/web/module/feed/',
        '/aweme/v1/web/follow/feed/',
        '/aweme/v1/web/aweme/detail/',
        '/aweme/v1/web/aweme/post/',
        '/aweme/v1/web/aweme/listcollection/',
        '/aweme/v1/web/music/detail/',
        '/aweme/v1/web/collects/list/',
        '/aweme/v1/web/collects/video/list/',
        '/aweme/v1/web/mix/listcollection/',
        '/aweme/v1/web/mix/list/',
        '/aweme/v1/web/mix/detail/',
        '/aweme/v1/web/mix/aweme/',
        '/aweme/v1/web/aweme/related/',
        '/aweme/v1/web/music/aweme/',
        '/aweme/v1/web/search/item/',
        '/aweme/v1/web/discover/search/',
        '/aweme/v1/web/live/search/',
    ]
    # 新版纯算 a_bogus（V1.0.1.19-fix.01）已对齐 bdms 运行时输出，默认不再强制走 bdms；
    # 保留该列表用于必要时指定走本地 bdms 签名的接口。
    BDMS_SIGN_URIS = []
    SIGN = execjs.compile(
        open(os.path.join(filepath, '../lib/reverse/douyin_old_algo_ref.js'), 'r', encoding='utf-8').read())
    WEBID = ''
    client = httpx.Client(
        proxies=None,
        timeout=30.0,
        verify=False,
        follow_redirects=True
    )

    def __init__(self, cookie='', UA=''):
        load_env()
        self.COOKIES = get_cookie_dict(cookie)
        self._cookie_version = cookie_store.COOKIE_VERSION
        # 登录流程使用的匿名会话 Cookie（不携带已登录 sessionid，避免触发安全校验）
        self.LOGIN_COOKIES = {}
        # 每个实例一份独立副本，避免 POST 的 Content-Type、上一个接口的 referer 等污染后续请求
        self.HEADERS = Request.HEADERS.copy()
        self.PARAMS = Request.PARAMS.copy()
        # 指纹统一：优先使用 cookie 里记录的当前浏览器 UA（__druidClientInfo），
        # 让 HTTP 头、业务参数、websign 签名环境三者的 UA/版本保持一致
        browser_ua = UA or self._get_cookie_ua() or self.HEADERS.get('User-Agent', '')
        self._apply_ua(browser_ua)

    # 抖音 passport 登录接口公共参数（网页登录 SDK 实际请求所需，缺失会被 4031 风控拦截）
    PASSPORT_PARAMS = {
        'aid': '6383',
        'next': 'https://www.douyin.com/',
        'is_from_ttaccountsdk': '1',
        'passport_jssdk_type': 'normal',
        'passport_jssdk_version': '3.4.25',
        'account_sdk_source': 'web',
        'language': 'zh',
        'account_app_language': 'zh-CN',
    }

    def _refresh_cookies(self):
        """其他实例登录/更新 Cookie 后，当前实例按版本号自动刷新。"""
        if self._cookie_version != cookie_store.COOKIE_VERSION:
            self.COOKIES = get_cookie_dict()
            self._cookie_version = cookie_store.COOKIE_VERSION

    def get_passport(self, uri: str, params: dict = None, method: str = 'GET', data: dict = None,
                     use_cookie: bool = True):
        """调用抖音 passport 登录相关接口（不走 a_bogus 签名，补齐登录 SDK 公共参数）。

        use_cookie=False 时使用独立的匿名会话 Cookie（不携带已登录 sessionid），
        避免登录二维码请求被上游识别为已登录环境而触发安全校验；登录成功后仍会把
        新 Cookie 合并到主 Cookie 并写入本地 config/cookie.json。
        """
        self._refresh_cookies()
        cookies = self.COOKIES if use_cookie else self.LOGIN_COOKIES
        headers = self.HEADERS.copy()
        headers.update({
            'referer': 'https://www.douyin.com/',
            'origin': 'https://www.douyin.com',
            'sec-fetch-site': 'same-origin',
            'x-requested-with': 'XMLHttpRequest',
            'accept': 'application/json, text/plain, */*',
        })
        csrf = (cookies.get('passport_csrf_token')
                or cookies.get('passport_csrf_token_default') or '')
        if csrf:
            headers['x-tt-passport-csrf-token'] = csrf

        q = dict(self.PASSPORT_PARAMS)
        for k, v in (params or {}).items():
            if v is not None:
                q[k] = v

        url = f'{self.HOST}{uri}'
        if (method or 'GET').upper() == 'POST':
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
            headers['X-Secsdk-Csrf-Token'] = 'DOWNGRADE'
            response = self.client.post(url, params=q, data=data or {}, headers=headers, cookies=cookies)
        else:
            response = self.client.get(url, params=q, headers=headers, cookies=cookies)

        # 吸收 CSRF/登录 Cookie；只有出现登录凭证时才持久化，避免每次获取二维码都改写 cookie
        new_cookies = dict(response.cookies)
        if new_cookies:
            for key in ('passport_csrf_token', 'passport_csrf_token_default', 'ttwid'):
                if new_cookies.get(key):
                    cookies[key] = new_cookies[key]
            if any(k in new_cookies for k in ('sessionid', 'sessionid_ss', 'sid_tt', 'sid_guard')):
                # 登录成功：合并匿名会话 Cookie 与登录响应 Cookie 到主 Cookie
                if not use_cookie and self.LOGIN_COOKIES:
                    self.COOKIES.update(self.LOGIN_COOKIES)
                self.COOKIES.update(new_cookies)
                self.LOGIN_COOKIES = {}
                cookie_store.save_cookie(self.COOKIES)
                self._cookie_version = cookie_store.COOKIE_VERSION
                if new_cookies.get('s_v_web_id'):
                    state = Request._load_browser_state()
                    state['s_v_web_id'] = new_cookies['s_v_web_id']
                    Request._save_browser_state(state)
                logger.success('登录 Cookie 已更新并保存到 config/cookie.json')

        try:
            json_data = response.json() if response.text else {}
        except Exception as e:
            logger.error(f"Passport JSON 解析失败: {e}, raw text: {response.text[:500]}")
            json_data = {'error': 'Invalid JSON response', 'raw': response.text[:500] if response.text else ''}
        if response.status_code != 200:
            logger.error(f'Passport 请求失败：url: {url}, code: {response.status_code}, body: {response.text[:500]}')
        return json_data, response.status_code

    def _get_cookie_ua(self) -> str:
        """从 cookie 的 __druidClientInfo（urlencode + base64 的 JSON）里取出真实浏览器 UA"""
        raw = (self.COOKIES or {}).get('__druidClientInfo', '')
        if not raw:
            return ''
        try:
            import base64
            from urllib.parse import unquote
            s = unquote(raw)
            s += '=' * (-len(s) % 4)
            text = base64.b64decode(s).decode('utf-8')
            # 可能被 URL 编码了多层，逐层解开直到是 JSON 文本
            for _ in range(3):
                if text.lstrip().startswith('{'):
                    break
                text = unquote(text)
            info = json.loads(text)
            return info.get('userAgent', '') or ''
        except Exception:
            return ''

    def _apply_ua(self, ua: str):
        """按 UA 同步 headers（UA / sec-ch-ua）和业务参数（browser_version 等）"""
        if not ua:
            return
        m = re.search(r'(?:Edg|Chrome)/(\d+)\.(\d+)\.(\d+)\.(\d+)', ua)
        if not m:
            self.HEADERS['User-Agent'] = ua
            return
        major, minor, build, patch = m.groups()
        full_version = f'{major}.{minor}.{build}.{patch}'
        is_edge = 'Edg/' in ua
        brand = f'"Microsoft Edge";v="{major}"' if is_edge else f'"Google Chrome";v="{major}"'
        self.HEADERS.update({
            'User-Agent': ua,
            'sec-ch-ua': f'"Not/A)Brand";v="8", "Chromium";v="{major}", {brand}',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
        })
        self.PARAMS.update({
            'browser_name': 'Edge' if is_edge else 'Chrome',
            'browser_version': full_version,
            'engine_version': full_version,
        })

    @staticmethod
    def _build_query(params: dict) -> str:
        """与 httpx 实际发送的 query 保持完全一致：None 编码为空字符串"""
        return '&'.join(
            [f'{k}={quote("" if v is None else str(v))}' for k, v in params.items()])

    def get_sign(self, uri: str, params: dict) -> dict:
        query = self._build_query(params)
        call_name = 'sign_datail'
        if 'reply' in uri:
            call_name = 'sign_reply'
        a_bogus = self.SIGN.call(
            call_name, query, self.HEADERS.get("User-Agent"))
        return a_bogus

    def get_sign_bdms(self, full_url: str, params: dict, method: str = 'GET', body: str = '') -> str:
        """使用 bdms 方案生成 a_bogus 签名（通过 Node.js 子进程）

        Args:
            full_url: 完整的请求 URL（含域名，如 https://www.douyin.com/aweme/v1/...）
            params: 请求参数字典（会拼到 URL query 上参与签名）
            method: 请求方法，GET / POST，需与实际请求一致
            body: POST 请求体（application/x-www-form-urlencoded 字符串），参与签名
        """
        query = self._build_query(params)
        # full_url 已经包含完整域名，直接拼接参数
        url = f'{full_url}?{query}'
        uifid = self.COOKIES.get('UIFID', '')

        # 使用持久的 CLI 脚本 + JSON(stdin) 入参，避免 node -e 拼接代码的转义问题
        # 用绝对路径，保证 Node 的 __dirname / require 解析正确
        js_path = os.path.abspath(
            os.path.join(self.filepath, '..', 'lib', 'runtime', 'sign_cli.js'))
        js_dir = os.path.dirname(js_path)
        ua = self.HEADERS.get('User-Agent', '')

        # 优先走常驻 node 进程（省掉每次请求的进程启动 + 环境初始化，约 0.35s）
        worker = self._get_sign_worker('bdms')
        if worker is not None:
            data = worker.call(
                {'url': url, 'uifid': uifid, 'method': (method or 'GET').upper(),
                 'body': body or '', 'ua': ua},
                env_extra={'BDMS_UA': ua})
            if data and data.get('a_bogus'):
                return data['a_bogus']
            logger.warning('常驻签名进程不可用，回退到一次性 node 子进程')

        payload = json.dumps({
            'url': url,
            'uifid': uifid,
            'method': (method or 'GET').upper(),
            'body': body or '',
            'ua': ua,
        })
        try:
            # bdms 的浏览器指纹（navigator.userAgent 等）必须与请求头 UA 一致
            node_env = os.environ.copy()
            if ua:
                node_env['BDMS_UA'] = ua
            result = subprocess.run(
                ['node', js_path],
                input=payload,
                capture_output=True,
                text=True,
                timeout=40,
                cwd=js_dir,
                env=node_env,
            )
            # 结果以 __SIGN_RESULT__ 前缀输出，便于在混杂日志中定位
            marker = '__SIGN_RESULT__'
            for line in result.stdout.splitlines():
                idx = line.find(marker)
                if idx != -1:
                    data = json.loads(line[idx + len(marker):])
                    a_bogus = data.get('a_bogus', '')
                    if a_bogus:
                        return a_bogus
                    logger.error(f"bdms 签名为空: {data.get('error', '')}")
                    return ''
            logger.error(
                f"bdms 签名失败 (code={result.returncode})\n"
                f"  stdout: {result.stdout[-500:]}\n"
                f"  stderr: {result.stderr[-500:]}")
        except subprocess.TimeoutExpired:
            logger.error("bdms 签名超时")
        except Exception as e:
            logger.error(f"调用 Node.js 生成签名出错: {e}")
        return ''

    def get_sign_pure(self, full_url: str, params: dict, timestamp: int = None,
                      method: str = 'GET', body: str = '') -> str:
        """纯 Python 算法生成 a_bogus（V1.0.1.19-fix.01，与 query / UA / body 绑定）

        Args:
            full_url: 完整的请求 URL
            params: 请求参数字典
            timestamp: 毫秒时间戳（可选，默认当前时间）
            method: 请求方法，GET / POST，需与实际请求一致
            body: POST 请求体（可选）

        Returns:
            a_bogus 字符串
        """
        try:
            from utils.abogus_pure import generate_abogus
            import time

            if timestamp is None:
                timestamp = int(time.time() * 1000)

            query = self._build_query(params)
            url = f'{full_url}?{query}'

            return generate_abogus(
                url,
                timestamp,
                user_agent=self.HEADERS.get('User-Agent', ''),
                body=body or '',
                method=method or 'GET',
            )
        except Exception as e:
            logger.error(f"纯 Python 生成 a_bogus 失败: {e}")
            return ''

    def get_websign(self, full_url: str, params: dict) -> dict:
        """使用 secsdk 补环境生成 x-secsdk-web-signature（通过 Node.js 子进程）

        返回 {'uifid':..., 'timestamp':..., 'signature':...}；失败返回 {}。
        注意：调用前 params 里应已包含 a_bogus（浏览器实际签名顺序：先 a_bogus 后 secsdk）。

        Args:
            full_url: 完整请求 URL（含域名）
            params: 请求参数字典（拼到 URL query 上参与 secsdk 签名）
        """
        query = self._build_query(params)
        url = f'{full_url}?{query}'

        js_path = os.path.abspath(
            os.path.join(self.filepath, '..', 'lib', 'runtime', 'sign_websign.js'))
        js_dir = os.path.dirname(js_path)

        # 优先走常驻 node 进程（省掉每次请求的进程启动 + secsdk 补环境，约 0.28s）
        worker = self._get_sign_worker('websign')
        if worker is not None:
            data = worker.call({'url': url}, env_extra={'WEBSIGN_UA': self.HEADERS.get('User-Agent', '')})
            if data and data.get('ok'):
                return {
                    'uifid': data.get('uifid', ''),
                    'timestamp': data.get('timestamp', ''),
                    'signature': data.get('signature', ''),
                }
            logger.warning('常驻 websign 进程不可用，回退到一次性 node 子进程')

        payload = json.dumps({'url': url})
        try:
            # websign 补环境里的 navigator.userAgent 必须与 HTTP 请求头 UA 一致
            node_env = os.environ.copy()
            node_env['WEBSIGN_UA'] = self.HEADERS.get('User-Agent', '')
            result = subprocess.run(
                ['node', js_path],
                input=payload,
                capture_output=True,
                text=True,
                timeout=40,
                cwd=js_dir,
                env=node_env,
            )
            marker = '__WEBSIGN_RESULT__'
            for line in result.stdout.splitlines():
                idx = line.find(marker)
                if idx != -1:
                    data = json.loads(line[idx + len(marker):])
                    if data.get('ok'):
                        return {
                            'uifid': data.get('uifid', ''),
                            'timestamp': data.get('timestamp', ''),
                            'signature': data.get('signature', ''),
                        }
                    logger.error(f"secsdk 签名失败: {data.get('error', '')}")
                    return {}
            logger.error(
                f"secsdk 签名失败 (code={result.returncode})\n"
                f"  stdout: {result.stdout[-500:]}\n"
                f"  stderr: {result.stderr[-500:]}")
        except subprocess.TimeoutExpired:
            logger.error("secsdk 签名超时")
        except Exception as e:
            logger.error(f"调用 Node.js 生成 secsdk 签名出错: {e}")
        return {}

    def get_params(self, params: dict) -> dict:
        params.update(self.PARAMS)
        params['msToken'] = self.get_ms_token()
        params['screen_width'] = self.COOKIES.get('dy_swidth', 2560)
        params['screen_height'] = self.COOKIES.get('dy_sheight', 1440)
        params['cpu_core_num'] = self.COOKIES.get('device_web_cpu_core', 24)
        params['device_memory'] = self.COOKIES.get('device_web_memory_size', 8)
        s_v_web_id = self.COOKIES.get('s_v_web_id') or Request._load_browser_state().get('s_v_web_id', '')
        params['verifyFp'] = s_v_web_id or None
        params['fp'] = s_v_web_id or None
        params['uifid'] = self.COOKIES.get('UIFID', None)
        params['webid'] = self.get_webid()
        return params

    # 浏览器状态持久化（webid / s_v_web_id 等无法从 cookie 稳定拿到的设备级参数）
    # 独立于 config/cookie.json，重新导出 cookie 不会覆盖它
    BROWSER_STATE_FILE = os.path.abspath(os.path.join(filepath, '..', 'config', 'browser_state.json'))

    @classmethod
    def _load_browser_state(cls) -> dict:
        load_env()
        state = {}
        try:
            if os.path.exists(cls.BROWSER_STATE_FILE):
                with open(cls.BROWSER_STATE_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    state.update(data)
        except Exception:
            pass
        # .env 优先（敏感配置不入库；config/browser_state.json 仅保留旧版本地兼容读取）
        if os.environ.get('DOUYIN_WEBID'):
            state['webid'] = os.environ['DOUYIN_WEBID']
        if os.environ.get('DOUYIN_S_V_WEB_ID'):
            state['s_v_web_id'] = os.environ['DOUYIN_S_V_WEB_ID']
        return state

    @classmethod
    def _save_browser_state(cls, state: dict):
        """将设备级参数写入 .env（DOUYIN_WEBID / DOUYIN_S_V_WEB_ID）。"""
        try:
            updates = {}
            if state.get('webid'):
                updates['DOUYIN_WEBID'] = str(state['webid'])
            if state.get('s_v_web_id'):
                updates['DOUYIN_S_V_WEB_ID'] = str(state['s_v_web_id'])
            if updates:
                set_env_values(updates)
        except Exception as e:
            logger.warning(f'保存浏览器状态到 .env 失败: {e}')

    def get_webid(self):
        """获取 webid（抖音请求必带参数）。

        获取顺序：
          1) cookie 里的 webid / user_unique_id（部分导出方式会带上）
          2) .env 的 DOUYIN_WEBID（config/browser_state.json 仅作旧版兼容回退）
             （webid 是设备级标识，浏览器里存放在 localStorage 的 __tea_cache_tokens_6383；
              网站首页现在会返回 JS 挑战页，HTTP 抓不到，只能从浏览器会话导出或请求 URL 里取）
          3) 抓首页 HTML 正则提取（老办法，成功时顺便持久化到 .env）
        注意：webid 必须与当前浏览器会话一致，乱填或使用旧值会导致接口返回 {}。
        """
        if self.WEBID:
            return self.WEBID
        webid = self.COOKIES.get('webid') or self.COOKIES.get('user_unique_id') or ''
        if webid:
            Request.WEBID = str(webid)
            return Request.WEBID
        state = Request._load_browser_state()
        if state.get('webid'):
            Request.WEBID = str(state['webid'])
            return Request.WEBID
        try:
            url = 'https://www.douyin.com/?recommend=1'
            text = self.getHTML(url) or ''
            match = re.search(r'\\"user_unique_id\\":\\"(\d+)\\"', text) or re.search(r'"user_unique_id":"(\d+)"', text)
            if match:
                Request.WEBID = match.group(1)
                state['webid'] = Request.WEBID
                Request._save_browser_state(state)
                logger.info(f'从首页 HTML 提取到 webid={Request.WEBID} 并已持久化')
        except Exception as e:
            logger.warning(f'从首页 HTML 提取 webid 失败: {e}')
        return Request.WEBID

    _MS_TOKEN = ''
    # 风控惩罚系数：上游返回空 body 说明可能被风控，间隔翻倍放慢；连续成功后逐步恢复
    _RATE_PENALTY = 1.0
    RATE_PENALTY_MAX = 8.0
    # 下一次可以发请求的时间点（全局 / 每个接口各一份）
    _NEXT_GLOBAL_AT = 0.0
    _NEXT_URI_AT = {}
    # ===== 短缓存（只缓存 GET 读接口，减少前端重复拉取带来的上游请求）=====
    RESPONSE_CACHE_TTL = 3.0
    _RESPONSE_CACHE = {}
    _RESPONSE_CACHE_LOCK = threading.Lock()
    RESPONSE_CACHE_MAX = 300
    # 缓存键里忽略的参数：定位相关字段在 locate_query=false 时对结果无影响，
    # 但前端每次都带不同的 locate_item_id，忽略它们才能让“预热”与真实请求命中同一份缓存
    CACHE_KEY_IGNORED = ('locate_item_id', 'locate_item_cursor', 'forward_end_cursor', 'time_list_query')
    # 通过 GET 但会改变服务端状态的接口，禁止走短缓存
    NO_CACHE_URIS = {
        '/aweme/v1/web/danmaku/digg/',
        '/aweme/v1/web/danmaku/post_v2/',
        '/aweme/v1/web/danmaku/delete_v2/',
        '/aweme/v1/web/danmaku/report/',
        '/aweme/v1/web/danmaku/conf/set/',
        '/aweme/v1/web/commit/item/digg/',
        '/aweme/v1/web/digg/',
        '/aweme/v1/web/follow/',
        '/aweme/v1/web/commit/follow/',
        '/aweme/v1/web/aweme/collect/',
        '/aweme/v1/web/aweme/uncollect/',
        '/aweme/v1/web/watchlater/upsert/',
        '/aweme/v1/web/watchlater/remove/',
        '/aweme/v1/web/comment/digg',
        '/aweme/v1/web/comment/publish',
        '/aweme/v1/web/comment/delete',
    }
    # 需要动态生成 bd-ticket-guard-client-data 的写/风控接口
    TICKET_GUARD_URIS = {
        '/aweme/v1/web/commit/item/digg/',
        '/aweme/v1/web/digg/',
        '/aweme/v1/web/follow/',
        '/aweme/v1/web/commit/follow/',
        '/aweme/v1/web/aweme/collect/',
        '/aweme/v1/web/aweme/uncollect/',
        '/aweme/v1/web/watchlater/upsert/',
        '/aweme/v1/web/watchlater/remove/',
        '/aweme/v1/web/comment/digg',
        '/aweme/v1/web/comment/publish',
        '/aweme/v1/web/comment/delete',
        '/aweme/v1/web/danmaku/digg/',
        '/aweme/v1/web/danmaku/post_v2/',
        '/aweme/v1/web/danmaku/delete_v2/',
        '/aweme/v1/web/danmaku/report/',
        '/aweme/v1/web/danmaku/conf/set/',
        '/aweme/v1/report/submit/',
    }
    # 常驻 node 签名进程（bdms / websign 各一个），None 表示尚未初始化，False 表示不可用
    _SIGN_WORKERS = {}
    _SIGN_WORKERS_LOCK = threading.Lock()
    # 全局节流锁：Flask 是多线程的，所有上游请求在这里排队，避免并发突发被风控
    _RATE_LOCK = threading.Lock()
    # 两次上游请求的最小间隔（秒），可用 .env 的 DOUYIN_MIN_REQUEST_INTERVAL 覆盖
    MIN_REQUEST_INTERVAL = 0.15
    # 敏感接口（用户资料/作品/收藏/定位等）的额外间隔，可用 DOUYIN_SLOW_URI_INTERVAL 覆盖
    SLOW_URI_INTERVAL = 0.5
    SLOW_URIS = {
        '/aweme/v1/web/user/profile/self/',
        '/aweme/v1/web/user/profile/other/',
        '/aweme/v1/web/aweme/post/',
        '/aweme/v1/web/aweme/favorite/',
        '/aweme/v1/web/locate/post/',
    }
    # ===== 域名轮换 =====
    # 同一批敏感接口在 www 与 www-hj(web2) 之间交替请求：
    # 哪个域名能正常返回数据就用哪个，避免一直压同一个域名被风控
    HOST_KEYS = ('www', 'web2')
    # 每个接口下一次优先使用的域名下标
    _HOST_CURSOR = {}
    # (uri, host) 的冷却截止时间：某域名对这个接口返回空数据后，一段时间内不再用它
    _HOST_BLOCK_UNTIL = {}
    # 每个域名最近一次成功返回的时间
    _HOST_OK = {}
    # 域名冷却时长（秒），可用 .env 的 DOUYIN_HOST_COOLDOWN 覆盖
    HOST_COOLDOWN = 120.0
    # 两个域名都在冷却时，最多等待多久（秒）再硬试一次
    HOST_MAX_WAIT = 10.0

    @staticmethod
    def _env_interval(name: str, default: float, allow_zero: bool = False) -> float:
        """读取 .env 中的间隔配置，非法值回退默认值；allow_zero=True 时允许配成 0（关闭）。"""
        try:
            value = float(os.environ.get(name) if os.environ.get(name) not in (None, '') else default)
        except (TypeError, ValueError):
            return default
        if value > 0:
            return value
        return 0.0 if (allow_zero and value == 0) else default

    @classmethod
    def _penalize(cls):
        """上游给了空 body（通常是风控信号）：把请求间隔整体放大，先求稳。"""
        with cls._RATE_LOCK:
            cls._RATE_PENALTY = min(cls.RATE_PENALTY_MAX, cls._RATE_PENALTY * 2)
            logger.warning(f'检测到上游空响应，请求间隔放大到 {cls._RATE_PENALTY:.1f} 倍')

    @classmethod
    def _relax(cls):
        """一次正常返回就慢慢恢复常态间隔，避免惩罚系数只增不减。"""
        with cls._RATE_LOCK:
            if cls._RATE_PENALTY > 1.0:
                cls._RATE_PENALTY = max(1.0, cls._RATE_PENALTY * 0.9)

    def _wait_for_slot(self, uri: str):
        """请求节流：在锁内只“预约”自己的发送时刻，锁外再等，互不阻塞。

        常态间隔很小（默认全局 0.15s、敏感接口 0.5s），接近真实浏览器一次页面加载
        并发十几个请求的表现；一旦上游返回空 body，惩罚系数翻倍把间隔拉大，连续成功
        后再逐步恢复，兼顾速度与不触发风控。间隔可用 .env 的
        DOUYIN_MIN_REQUEST_INTERVAL / DOUYIN_SLOW_URI_INTERVAL 覆盖。
        """
        with Request._RATE_LOCK:
            penalty = Request._RATE_PENALTY
            if uri in self.SLOW_URIS:
                base = self._env_interval('DOUYIN_SLOW_URI_INTERVAL', self.SLOW_URI_INTERVAL)
            else:
                base = self._env_interval('DOUYIN_MIN_REQUEST_INTERVAL', self.MIN_REQUEST_INTERVAL)
            global_base = self._env_interval('DOUYIN_MIN_REQUEST_INTERVAL', self.MIN_REQUEST_INTERVAL)
            global_interval = global_base * penalty
            uri_interval = max(base * penalty, global_base * penalty)
            now = time.time()
            slot = max(now, Request._NEXT_GLOBAL_AT, Request._NEXT_URI_AT.get(uri, 0.0))
            wait = slot - now
            Request._NEXT_GLOBAL_AT = slot + global_interval
            Request._NEXT_URI_AT[uri] = slot + uri_interval
        if wait > 0:
            time.sleep(wait + random.uniform(0.0, 0.05))

    # ===== 域名轮换与失效切换 =====

    @classmethod
    def _host_candidates(cls, uri: str, ignore_cooldown: bool = False):
        """按接口轮换出本次要尝试的域名顺序（默认跳过冷却中的域名）。

        - 每个接口维护一个轮换下标，本次用哪个域名、下次换另一个，负载均摊；
        - 某域名对该接口刚返回过空数据，则在冷却期内跳过，直接用另一个；
        - ignore_cooldown=True 时不再等待冷却（用于同一请求内的最后一次补试）。
        """
        now = time.time()
        with Request._RATE_LOCK:
            cursor = Request._HOST_CURSOR.get(uri, 0)
            Request._HOST_CURSOR[uri] = (cursor + 1) % len(cls.HOST_KEYS)
            order = [cls.HOST_KEYS[cursor], cls.HOST_KEYS[(cursor + 1) % len(cls.HOST_KEYS)]]
            blocked = [h for h in order if Request._HOST_BLOCK_UNTIL.get((uri, h), 0.0) > now]
            unblock_at = {h: Request._HOST_BLOCK_UNTIL.get((uri, h), 0.0) for h in order}
        if ignore_cooldown:
            return order
        usable = [h for h in order if h not in blocked]
        if usable:
            return usable
        # 两个域名都在冷却：等最早解封的那个，但最多等 HOST_MAX_WAIT 秒
        wait = min(unblock_at.values()) - now
        cooldown = cls._env_interval('DOUYIN_HOST_COOLDOWN', cls.HOST_COOLDOWN)
        wait = max(0.0, min(wait, cls.HOST_MAX_WAIT, cooldown))
        if wait > 0:
            logger.warning(f'{uri} 的 www/web2 均在风控冷却，等待 {wait:.1f}s 后再试')
            time.sleep(wait)
        return [order[0]]

    @staticmethod
    def _response_ok(result, validator=None) -> bool:
        """判断这个域名是否“拿到了响应”：HTTP 200 且 JSON body 非空。

        上游用 status_code 表达参数/业务错误（如 UserId不合法）时不算域名失效，
        不做域名切换；只有 200 + 空 body、非 200、body 解析不出字典才认为是这个域名不可用。
        """
        if isinstance(result, tuple) and len(result) == 2:
            data, code = result
        else:
            data, code = result, 200
        if code != 200 or not isinstance(data, dict) or not data:
            return False
        if validator is not None:
            return bool(validator(data))
        return True

    @classmethod
    def _mark_host_failed(cls, uri: str, host: str):
        cooldown = cls._env_interval('DOUYIN_HOST_COOLDOWN', cls.HOST_COOLDOWN)
        with Request._RATE_LOCK:
            Request._HOST_BLOCK_UNTIL[(uri, host)] = time.time() + cooldown

    @classmethod
    def _mark_host_ok(cls, uri: str, host: str):
        with Request._RATE_LOCK:
            Request._HOST_BLOCK_UNTIL.pop((uri, host), None)
            Request._HOST_OK[host] = time.time()

    def getJSONAuto(self, uri: str, params: dict, data: dict = None, validator=None,
                    hosts=None, retries: int = 1, cache_ttl: float = None):
        """在 www / www-hj 之间轮换请求，返回第一个有效结果。

        适用需要换域名兜底的敏感接口（作品、收藏、定位、用户资料等）：
          - 每个接口轮换域名，多个域名压力均摊；
          - 某个域名返回 200+空 body 时，换另一个域名立刻重试一次，并让该域名冷却；
          - 全部域名都没拿到数据时，等 1.5~2.5s 再整体补试一轮（风控多为瞬时）；
          - 仍然为空则返回最后一次结果，由接口层决定如何提示。
        """
        host_keys = tuple(hosts or self.HOST_KEYS)
        last_result = ({}, 200)
        for round_no in range(retries + 1):
            for host in self._host_candidates(uri, ignore_cooldown=(round_no > 0)):
                if host not in host_keys:
                    continue
                result = self.getJSON(uri, dict(params), data=data, web2=(host == 'web2'),
                                      cache_ttl=cache_ttl)
                if self._response_ok(result, validator):
                    self._mark_host_ok(uri, host)
                    return result
                self._mark_host_failed(uri, host)
                logger.warning(f'{uri} 在 {host} 未返回有效数据')
                last_result = result
                # 切域名前补一点抖动，避免两个域名上的请求紧挨着
                time.sleep(random.uniform(0.2, 0.6))
            if round_no < retries:
                delay = random.uniform(1.5, 2.5)
                logger.warning(f'{uri} 本轮没有拿到有效数据，{delay:.1f}s 后补试一次')
                time.sleep(delay)
        return last_result

    def get_ms_token(self, randomlength=120):
        """
        返回cookie中的msToken；没有时生成一次并复用（真浏览器同一会话内是稳定的，
        每次请求都换随机串反而像脚本）
        """
        ms_token = self.COOKIES.get('msToken', None)
        if ms_token:
            return ms_token
        if not Request._MS_TOKEN:
            token = ''
            base_str = 'ABCDEFGHIGKLMNOPQRSTUVWXYZabcdefghigklmnopqrstuvwxyz0123456789'
            for _ in range(randomlength):
                token += base_str[random.randint(0, len(base_str) - 1)]
            Request._MS_TOKEN = token
        return Request._MS_TOKEN

    def getHTML(self, url) -> str:
        headers = self.HEADERS.copy()
        headers['sec-fetch-dest'] = 'document'
        response = self.client.get(url, headers=headers, cookies=self.COOKIES)
        if response.status_code != 200 or response.text == '':
            logger.error(f'HTML请求失败, url: {url}, header: {headers}')
            return ''
        return response.text

    @classmethod
    def _get_sign_worker(cls, kind: str):
        """取常驻 node 签名进程；环境不具备（没装 node / 脚本缺失）时返回 None。"""
        with cls._SIGN_WORKERS_LOCK:
            cached = cls._SIGN_WORKERS.get(kind)
            if cached is not None:
                return cached or None
            from utils.sign_worker import NodeSignWorker

            script, prefix = {
                'bdms': ('sign_server_bdms.js', '__SIGN_RESULT__'),
                'websign': ('sign_server_websign.js', '__WEBSIGN_RESULT__'),
            }.get(kind, (None, None))
            if not script:
                cls._SIGN_WORKERS[kind] = False
                return None
            script_path = os.path.abspath(os.path.join(cls.filepath, '..', 'lib', 'runtime', script))
            if not os.path.exists(script_path) or shutil.which('node') is None:
                logger.warning(f'常驻签名进程不可用（缺 node 或脚本）：{script}')
                cls._SIGN_WORKERS[kind] = False
                return None
            worker = NodeSignWorker(script_path, prefix)
            cls._SIGN_WORKERS[kind] = worker
            return worker

    @classmethod
    def _response_cache_ttl(cls) -> float:
        return cls._env_interval('DOUYIN_RESPONSE_CACHE_TTL', cls.RESPONSE_CACHE_TTL, allow_zero=True)

    @classmethod
    def _cache_get(cls, key):
        with cls._RESPONSE_CACHE_LOCK:
            item = cls._RESPONSE_CACHE.get(key)
            if not item:
                return None
            stamp, payload, ttl = item
            if time.time() - stamp > ttl:
                cls._RESPONSE_CACHE.pop(key, None)
                return None
            return payload

    @classmethod
    def _cache_set(cls, key, payload, ttl: float = None):
        with cls._RESPONSE_CACHE_LOCK:
            if len(cls._RESPONSE_CACHE) >= cls.RESPONSE_CACHE_MAX:
                cls._RESPONSE_CACHE.clear()
            cls._RESPONSE_CACHE[key] = (time.time(), payload, ttl or cls._response_cache_ttl())

    def _cache_key(self, uri: str, params: dict, web2=None, live=None):
        """构造短缓存键：忽略空值，以及 locate_query=false 时对结果无影响的定位字段。"""
        ignore = ()
        if str(params.get('locate_query', '')).lower() in ('', 'false', '0', 'none'):
            ignore = self.CACHE_KEY_IGNORED
        content = [(str(k), str(v)) for k, v in params.items()
                   if v not in (None, '') and k not in ignore]
        content.sort()
        # 结果与走哪个域名无关（www / www-hj 返回同一份数据），键里不带域名，
        # 否则轮换到另一个域名时会重复打上游
        return (uri, tuple(content))

    def getJSON(self, uri: str, params: dict, data: dict = None, live=None, web2=None,
                cache_ttl: float = None):
        self._refresh_cookies()
        # 短缓存：同一份 query 在 TTL 内直接复用上游结果，前端重复渲染/轮询时几乎零耗时
        cache_key = None
        effective_ttl = self._response_cache_ttl() if cache_ttl is None else max(0.0, cache_ttl)
        if data is None and uri not in self.NO_CACHE_URIS and effective_ttl > 0:
            cache_key = self._cache_key(uri, params, web2=web2, live=live)
            cached = self._cache_get(cache_key)
            if cached is not None:
                return cached
        url = f'{self.HOST}{uri}'
        live_url = f'{self.LIVE_HOST}{uri}'
        web2_url = f'{self.WEB2_HOST}{uri}'
        params = self.get_params(dict(params))
        # 每次请求用独立的 headers 副本，避免本次的 Content-Type / origin / referer 等残留到后续请求
        headers = self.HEADERS.copy()

        # 确定签名 URL（根据 live/web2 参数）
        if web2:
            sign_url = web2_url
        elif live:
            sign_url = live_url
        else:
            sign_url = url

        # 需要 POST 的接口列表（提前定义，签名时需要知道方法）
        post_uris = ['/aweme/v2/web/module/feed/', '/aweme/v1/web/commit/item/digg/']

        # 签名策略（实测结论）：
        #   - 需要 secsdk 三件套签名的接口（WEBSIGN_URIS）：
        #     先算纯算法 a_bogus（URL 不含 uifid），再由 secsdk 末尾追加 uifid + timestamp +
        #     x-secsdk-web-signature，与线上通过的版本保持一致；
        #     （曾尝试把它们改成 bdms 签名 + uifid 参与 query，网关直接 403 Sign Invalid）
        #   - 其他接口：同样优先使用纯算法 a_bogus（已对齐 V1.0.1.19-fix.01 算法）；
        #     纯算异常时再回退本地 bdms 运行时。
        method = 'POST' if (data is not None or uri in post_uris) else 'GET'
        body = ''
        if method == 'POST':
            if isinstance(data, dict):
                from urllib.parse import urlencode
                body = urlencode(data)
            elif isinstance(data, str):
                body = data

        if uri in self.WEBSIGN_URIS:
            # secsdk 会在末尾追加 uifid，base 参数里不应预置
            params.pop('uifid', None)
            if uri in self.BDMS_SIGN_URIS:
                ab = self.get_sign_bdms(sign_url, params, method=method, body=body)
                if not ab:
                    logger.warning(f"bdms 签名失败，回退纯算法 a_bogus: {uri}")
                    ab = self.get_sign_pure(sign_url, params, method=method, body=body)
                params["a_bogus"] = ab
            else:
                params["a_bogus"] = self.get_sign_pure(sign_url, params, method=method, body=body)
                ws = self.get_websign(sign_url, params)
                logger.info(f"生成 websign for {uri}: uifid={ws.get('uifid', '')[:20]}... signature={ws.get('signature', '')[:30]}...")
                if ws:
                    params["uifid"] = ws["uifid"]
                    params["timestamp"] = ws["timestamp"]
                    params["x-secsdk-web-signature"] = ws["signature"]
        else:
            ab = self.get_sign_pure(sign_url, params, method=method, body=body)
            if not ab:
                logger.warning(f"纯算法签名失败，回退 bdms 签名: {uri}")
                ab = self.get_sign_bdms(sign_url, params, method=method, body=body)
            params["a_bogus"] = ab

        # 这个接口必须更改referer的值为当前请求页面的url
        referer_map = {
            '/aweme/v1/web/aweme/related/': f"https://www.douyin.com/video/{params.get('aweme_id')}",
            '/aweme/v1/web/comment/list/': f"https://www.douyin.com/video/{params.get('aweme_id')}",
            '/aweme/v1/web/comment/list/reply/': f"https://www.douyin.com/video/{params.get('item_id')}",
            '/aweme/v1/web/user/profile/other/': f"https://www.douyin.com/user/{params.get('sec_user_id')}?",
            '/aweme/v1/web/aweme/post/': f"https://www.douyin.com/user/{params.get('sec_user_id')}?",
            '/aweme/v1/web/locate/post/': f"https://www.douyin.com/",
            '/aweme/v1/web/im/spotlight/relation/': f"https://www.douyin.com/user/",
            '/aweme/v1/web/user/following/list/': f"https://www.douyin.com/user/",
            '/aweme/v1/web/user/follower/list/': f"https://www.douyin.com/user/",
            '/aweme/v1/web/aweme/favorite/': f"https://www.douyin.com/",
            '/aweme/v1/web/aweme/listcollection/': f"https://www.douyin.com/user/self?from_tab_name=main&showTab=favorite_collection",
            '/aweme/v1/web/music/listcollection/': f"https://www.douyin.com/user/self?from_tab_name=main&showSubTab=music&showTab=favorite_collection",
            '/aweme/v1/web/collects/video/list/': f"https://www.douyin.com/user/self?from_tab_name=main&showSubTab=favorite_folder&showTab=favorite_collection",
            '/aweme/v1/web/collects/list/': f"https://www.douyin.com/user/self?from_tab_name=main&showSubTab=favorite_folder&showTab=favorite_collection",
            '/aweme/v1/web/mix/listcollection/': f"https://www.douyin.com/user/self?from_tab_name=main&showSubTab=favorite_folder&showTab=favorite_collection",
            '/aweme/v1/web/series/collections': f"https://www.douyin.com/user/self?from_tab_name=main&showSubTab=favorite_folder&showTab=favorite_collection",
            '/aweme/v1/web/mix/list/': f"https://www.douyin.com/user/",
            '/aweme/v1/web/home/search/item/': f"https://www.douyin.com/user/",
            '/aweme/v1/web/seo/inner/link/': f"https://www.douyin.com/user/",
            '/aweme/v2/web/module/feed/': f"https://www.douyin.com/jingxuan",
            '/aweme/v1/web/follow/feed/': f"https://www.douyin.com/follow",
            '/aweme/v1/web/challenge/detail/': f"https://www.douyin.com/hashtag/{params.get('ch_id')}",
            '/aweme/v1/web/challenge/aweme/': f"https://www.douyin.com/hashtag/{params.get('ch_id')}",
            '/aweme/v1/web/challenge/search/': "https://www.douyin.com/search/",
            '/aweme/v1/web/search/item/': f"https://www.douyin.com/search/{quote(str(params.get('keyword', '')))}?type=video",
            '/aweme/v1/web/discover/search/': f"https://www.douyin.com/search/{quote(str(params.get('keyword', '')))}?type=user",
            '/aweme/v1/web/live/search/': f"https://www.douyin.com/search/{quote(str(params.get('keyword', '')))}?type=live",
            '/aweme/v1/web/music/aweme/': f"https://www.douyin.com/music/{params.get('music_id')}",
            '/aweme/v1/web/music/detail/': f"https://www.douyin.com/music/{params.get('music_id')}",
            '/aweme/v1/web/series/detail/': f"https://www.douyin.com/series/{params.get('series_id')}",
            '/aweme/v1/web/series/aweme/': f"https://www.douyin.com/series/{params.get('series_id')}",
            '/aweme/v1/web/hot/search/video/list/': "https://www.douyin.com/hot",
            '/aweme/v1/web/multi/aweme/detail/': "https://www.douyin.com/",
            '/aweme/v1/web/danmaku/list/': f"https://www.douyin.com/video/{params.get('item_id')}",
            '/aweme/v1/web/danmaku/get_v2/': f"https://www.douyin.com/video/{params.get('item_id')}",
            '/aweme/v1/web/danmaku/conf/get/': f"https://www.douyin.com/video/{params.get('aweme_id') or params.get('item_id')}",
            '/aweme/v1/web/danmaku/conf/set/': f"https://www.douyin.com/video/{params.get('aweme_id') or params.get('item_id')}",
            '/aweme/v1/web/danmaku/post_v2/': f"https://www.douyin.com/video/{params.get('item_id')}",
            '/aweme/v1/web/danmaku/digg/': f"https://www.douyin.com/video/{params.get('aweme_id')}",
            '/aweme/v1/web/danmaku/delete_v2/': f"https://www.douyin.com/video/{params.get('aweme_id', '')}",
            '/aweme/v1/report/submit/': "https://www.douyin.com/",
        }
        for pattern, referer_value in referer_map.items():
            if pattern == uri:
                headers['referer'] = referer_value
                break

        # 写接口、web2 请求和需要风控票据的接口：生成 bd-ticket-guard-client-data
        # 网页端由 security-sdk 用本地 P-256 私钥 + 服务端证书做 ECDH 后动态签名，
        # 不是固定 Cookie，因此这里用纯算按请求 path 和当前秒级时间生成。
        needs_ticket_guard = uri in self.TICKET_GUARD_URIS
        if needs_ticket_guard:
            if sign_url.startswith(self.WEB2_HOST):
                headers['origin'] = 'https://www.douyin.com'
            generated = False
            try:
                from utils.bd_ticket_guard import generate_ticket_guard_headers
                headers.update(generate_ticket_guard_headers(uri))
                generated = True
            except Exception as e:
                logger.warning(f'生成 bd-ticket-guard-client-data 失败: {e}')
            if not generated and sign_url.startswith(self.WEB2_HOST):
                # 兼容旧版：Cookie 里直接带 bd_ticket_guard_client_data_v2 时回退使用
                bd_client_data_v2 = self.COOKIES.get("bd_ticket_guard_client_data_v2", "")
                if bd_client_data_v2:
                    headers["bd-ticket-guard-client-data"] = bd_client_data_v2
                    try:
                        import base64
                        missing = len(bd_client_data_v2) % 4
                        if missing:
                            bd_client_data_v2 += '=' * (4 - missing)
                        decoded = json.loads(base64.b64decode(bd_client_data_v2).decode('utf-8'))
                        ree_key = decoded.get('ree_public_key', '')
                        if ree_key:
                            headers["bd-ticket-guard-ree-public-key"] = ree_key
                    except Exception:
                        pass
            headers.setdefault("bd-ticket-guard-version", "2")
            headers.setdefault("bd-ticket-guard-web-version", "2")
            headers.setdefault("bd-ticket-guard-web-sign-type", "1")
            # uifid 既要在 query 也要在 header
            if params.get("uifid"):
                headers["uifid"] = params["uifid"]

        # 请求节奏控制：真人是点击触发，不会一秒十几个请求；签名后再等，保证不拉开签名与发送的间隔
        self._wait_for_slot(uri)

        if data is not None or uri in post_uris:
            bd_client_data = self.COOKIES.get("bd_ticket_guard_client_data", None)
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            headers["Uifid"] = self.COOKIES.get("UIFID", None)
            headers["X-Secsdk-Csrf-Token"] = 'DOWNGRADE'
            # POST 请求时也要判断是否使用 web2
            if web2:
                post_headers = headers.copy()
                post_headers['sec-fetch-site'] = 'same-site'
                post_headers['origin'] = 'https://www.douyin.com'
                response = self.client.post(
                    web2_url, params=params, data=data or {}, headers=post_headers, cookies=self.COOKIES)
                actual_url = web2_url
            else:
                response = self.client.post(
                    url, params=params, data=data or {}, headers=headers, cookies=self.COOKIES)
                actual_url = url
            logger.debug(f'上游响应 {str(response.url).split(chr(63))[0]} code={response.status_code}')
        elif live:
            response = self.client.get(
                live_url, params=params, headers=headers, cookies=self.COOKIES)
            logger.debug(f'上游响应 {str(response.url).split(chr(63))[0]} code={response.status_code}')
            actual_url = live_url
        elif web2:
            # web2 请求需要修改 headers（跨子域名）
            web2_headers = headers.copy()
            web2_headers['sec-fetch-site'] = 'same-site'
            # origin 已在前面 bd-ticket-guard 逻辑里设置
            response = self.client.get(
                web2_url, params=params, headers=web2_headers, cookies=self.COOKIES)
            logger.debug(f'上游响应 {str(response.url).split(chr(63))[0]} code={response.status_code}')
            actual_url = web2_url
        else:
            response = self.client.get(
                url, params=params, headers=headers, cookies=self.COOKIES)
            logger.debug(f'上游响应 {str(response.url).split(chr(63))[0]} code={response.status_code}')
            actual_url = url
        # 尝试解析 JSON 响应
        try:
            json_data = response.json() if response.text else {}
        except Exception as e:
            logger.error(f"JSON 解析失败: {e}, raw text: {response.text[:500]}")
            json_data = {'error': 'Invalid JSON response', 'raw': response.text[:500] if response.text else ''}

        if response.status_code != 200:
            logger.error(
                f'JSON请求失败：url: {actual_url}, params: {params}, header: {headers}, code: {response.status_code}, body: {response.text[:500] if response.text else "empty"}')

        # 风控联动：空 body 视为风控信号（放慢），正常数据则缓慢恢复常态间隔
        if response.status_code == 200:
            if json_data:
                self._relax()
            else:
                self._penalize()
        if cache_key is not None and response.status_code == 200 and json_data:
            self._cache_set(cache_key, (json_data, response.status_code), ttl=effective_ttl)

        # 返回元组：(数据, HTTP状态码)，让调用方可以直接使用
        return json_data, response.status_code


if __name__ == "__main__":
    r = Request()
    print(r.get_webid())
