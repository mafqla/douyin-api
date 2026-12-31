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
import secrets
import shutil
import subprocess
import threading
import time
import uuid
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
        'pc_libra_divert': 'Windows',
        'support_h265': '1',
        'support_dash': '1',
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
    # 新版纯算 a_bogus（V1.0.1.19-fix.01）已对齐浏览器签名链路，默认全部走纯算；
    # 保留该列表用于必要时指定走本地 bdms 签名的接口。
    BDMS_SIGN_URIS = []
    # 纯算 a_bogus 行为码按浏览器真实抓包对齐：
    # 评论回复接口浏览器使用行为码 8（与普通页面加载的 14 不同），
    # 行为码会参与 UA 哈希和 core[1] 校验，不一致会被上游静默返回空对象。
    PURE_BEHAVIOR_CODE_URIS = {
        '/aweme/v1/web/comment/list/reply/': 8,
    }
    # 纯算返回空响应时自动切换 bdms，并在一段时间内优先走 bdms，避免反复多打一次上游请求
    PURE_FALLBACK_COOLDOWN = 300.0
    _PURE_FALLBACK_UNTIL = {}
    # 这些接口浏览器把 verifyFp/fp 放在 a_bogus 之前，参与 a_bogus 的 query 签名
    SIGN_WITH_FP_URIS = {
        '/aweme/v1/web/aweme/favorite/',
    }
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
        # 记录当前 cookie 文件指纹，避免刚初始化就被 _refresh_cookies 判为“外部更新”
        Request._COOKIE_FILE_SIG = Request._cookie_file_signature()
        # 登录流程使用的匿名会话 Cookie（不携带已登录 sessionid，避免触发安全校验）
        self.LOGIN_COOKIES = {}
        # 每个实例一份独立副本，避免 POST 的 Content-Type、上一个接口的 referer 等污染后续请求
        self.HEADERS = Request.HEADERS.copy()
        self.PARAMS = Request.PARAMS.copy()
        # 指纹统一：优先使用 cookie 里记录的当前浏览器 UA（__druidClientInfo），
        # 让 HTTP 头、业务参数、websign 签名环境三者的 UA/版本保持一致
        browser_ua = UA or self._get_cookie_ua() or self.HEADERS.get('User-Agent', '')
        self._apply_ua(browser_ua)
        # 从浏览器环境补齐可推导的 security-sdk Cookie 字段（s_v_web_id / x-web-secsdk-uid /
        # bd_ticket_guard_ts_sign_id 等），只在确有缺失时写回本地配置
        if not cookie:
            try:
                from utils.security_cookies import hydrate_security_cookies, persist_security_cookies
                enriched, changed, _ = hydrate_security_cookies(
                    self.COOKIES, ua=self.HEADERS.get('User-Agent', ''))
                if changed:
                    self.COOKIES = enriched
                    persist_security_cookies(enriched, ua=self.HEADERS.get('User-Agent', ''))
                    Request._COOKIE_FILE_SIG = Request._cookie_file_signature()
                    self._cookie_version = cookie_store.COOKIE_VERSION
                    logger.info(f"已补齐安全 Cookie 字段: {', '.join(sorted(changed.keys()))}")
            except Exception as e:
                logger.warning(f"补齐安全 Cookie 字段失败: {e}")

    # 抖音 passport 登录接口公共参数（网页登录 SDK 实际请求所需，缺失会被 4031 风控拦截）
    PASSPORT_PARAMS = {
        'aid': '6383',
        'is_from_ttaccountsdk': '1',
        'passport_jssdk_type': 'normal',
        'passport_jssdk_version': '3.4.25',
        'account_sdk_source': 'web',
        'device_platform': 'web_app',
        'language': 'zh',
        'account_app_language': 'zh-CN',
    }
    PASSPORT_APP_KEY = '163e7ce78d58971a41f5b969996d85c2'
    ANON_COOKIE_KEYS = ()

    @staticmethod
    def _fetch_anonymous_ttwid() -> str:
        """向 ttwid 注册接口申请全新的匿名 ttwid（不携带任何旧账号 Cookie）。"""
        try:
            resp = httpx.post(
                'https://ttwid.bytedance.com/ttwid/union/register/',
                headers={
                    'User-Agent': Request.HEADERS.get('User-Agent', ''),
                    'Content-Type': 'application/json',
                },
                json={
                    'region': 'cn',
                    'aid': 6383,
                    'needFid': False,
                    'service': 'www.douyin.com',
                    'migrate_info': {'ticket': '', 'source': 'node'},
                    'cbUrlProtocol': 'https',
                    'union': True,
                },
                timeout=15,
            )
            set_cookie = resp.headers.get('set-cookie', '')
            if 'ttwid=' in set_cookie:
                value = set_cookie.split('ttwid=', 1)[1].split(';', 1)[0].strip()
                if value:
                    logger.info('已获取全新匿名 ttwid 用于扫码登录')
                    return value
        except Exception as e:
            logger.warning(f'获取匿名 ttwid 失败: {e}')
        return ''

    @staticmethod
    def _passport_aid_sign(uri: str) -> str:
        """生成 x-tt-passport-aid-sign（与登录 SDK 的 HKDF + HMAC 方案一致）。"""
        import datetime
        import hashlib
        import hmac

        now = datetime.datetime.now(datetime.timezone.utc)
        ts = str(int(datetime.datetime(
            now.year, now.month, now.day, 12, 0, 0, tzinfo=datetime.timezone.utc).timestamp()))
        app = Request.PASSPORT_APP_KEY.encode('utf-8')
        # HKDF-SHA256(ikm=ts_bytes, salt=app_key, info="", length=32)
        prk = hmac.new(ts.encode('utf-8'), app, hashlib.sha256).digest()
        okm = b''
        block = b''
        counter = 1
        while len(okm) < 32:
            block = hmac.new(prk, block + bytes([counter]), hashlib.sha256).digest()
            okm += block
            counter += 1
        key = okm[:32]
        content = f'aid=6383&path={uri}&ts={ts}'.encode('utf-8')
        return hmac.new(key, content, hashlib.sha256).hexdigest()
    # 浏览器登录 SDK 采集的环境信息（JSON 做 XOR5 hex 编码后作为 account_sdk_source_info）
    PASSPORT_SOURCE_INFO_JSON = (
        '{"hardwareConcurrency":12,"webdriver":false,"chromedriver":false,"shelldriver":false,'
        '"plugins":5,"innerHeight":758,"innerWidth":1250,"outerHeight":900,"outerWidth":1280,'
        '"webgl":{"vendor":"Google Inc. (Microsoft)","renderer":"ANGLE (Microsoft, Microsoft Basic '
        'Render Driver (0x0000008C) Direct3D11 vs_5_0 ps_5_0, D3D11)"},'
        '"automation":{"s":"02000000","c":"0000","p":"0000000","s1":"00000000","c1":"0000","p1":"0"},'
        '"performance":{"timeOrigin":1798608398824.4,"usedJSHeapSize":264762508,'
        '"navigationTiming":{"decodedBodySize":1014773,"entryType":"navigation",'
        '"initiatorType":"navigation","name":"https://www.douyin.com/",'
        '"renderBlockingStatus":"non-blocking","serverTiming":"cdn-cache,edge,origin,inner,tt_agw",'
        '"guleStart":1684.3999999761581,"guleDuration":24}},"custom":{},'
        '"browser":{"t":"9796148068971","bit_protocol":"","bit_helper":false,"bit_n":false,'
        '"bit_n_raw":0,"os_version":"win10"}}'
    )

    @staticmethod
    def _account_sdk_source_info() -> str:
        raw = Request.PASSPORT_SOURCE_INFO_JSON.encode('utf-8')
        return ''.join(f'{b ^ 5:02x}' for b in raw)

    @staticmethod
    def _passport_sign(params: dict, data: dict = None) -> dict:
        """按抖音网页登录 SDK 的 sign / qs 规则签名。

        SDK 只取参数按键名排序后的前 10 个键参与 sign（splice(10) 截断），
        data 按 key 排序后以 k=v&... 拼接，再做 sha256；qs 是同 10 个键名
        做 XOR5 后的 hex。
        """
        import hashlib
        import json as _json

        def _join(obj):
            keys = sorted(obj.keys())
            parts = []
            for k in keys:
                v = obj[k]
                if isinstance(v, (dict, list)):
                    v = _json.dumps(v, ensure_ascii=False, separators=(',', ':'))
                parts.append(f'{k}={v}')
            return '&'.join(parts), keys

        first10 = sorted(params.keys())[:10]
        str_params = '&'.join(
            f'{k}={_json.dumps(params[k], ensure_ascii=False, separators=(",", ":")) if isinstance(params[k], (dict, list)) else params[k]}'
            for k in first10)
        str_data, _ = _join(data or {})
        content = f'{str_params}&{str_data}&app_key={Request.PASSPORT_APP_KEY}'
        sign = hashlib.sha256(content.encode('utf-8')).hexdigest()
        qs = ','.join(first10).encode('utf-8')
        qs_hex = ''.join(f'{b ^ 5:02x}' for b in qs)
        return {'sign': sign, 'qs': qs_hex}

    @staticmethod
    def _passport_sdk_params(params: dict) -> None:
        """补齐登录 SDK 的 p_* 风控参数（p_ts / p_no / browser 等）。"""
        import hashlib

        p_ts = str(int(time.time() * 1000))
        p_ca = str(params.get('p_ca') or '0')
        base = {
            'passport_jssdk_version': str(params.get('passport_jssdk_version') or '3.4.25'),
            'p_bd': '1.0.1.19-fix.01',
            'p_ca': p_ca,
            'p_ts': p_ts,
            'p_ver': '1.1.4-beta.5',
            'p_zt': '3.3.45',
        }
        p_no_src = '&'.join(f'{k}={base[k]}' for k in sorted(base.keys()))
        p_no = hashlib.sha256(p_no_src.encode('utf-8')).hexdigest()
        params.setdefault('account_sdk_source_info', Request._account_sdk_source_info())
        params.setdefault('p_js_v', '3.4.25')
        params.setdefault('p_js_t', 'pro')
        params.setdefault('p_zt', '3.3.45')
        params.setdefault('p_ver', '1.1.4-beta.5')
        params.setdefault('p_ver_real', '0')
        params.setdefault('request_host', quote('https://www.douyin.com', safe=''))
        params.setdefault('p_bd', '1.0.1.19-fix.01')
        params.setdefault('p_ts', p_ts)
        params.setdefault('p_no', p_no)

    def _refresh_cookies(self):
        """Cookie 有变化时自动刷新当前实例。

        两种来源都要感知：
          1) 本进程内其他实例登录/保存 Cookie（COOKIE_VERSION 变化）；
          2) 进程外部重新导出 Cookie（浏览器登录脚本直接改写 config/cookie.json），
             这类更新不会改变本进程的内存版本号，靠文件 mtime/size 判断。
        长时间运行的 Flask 进程若一直用启动时的旧 Cookie，会出现接口 200 但返回空
        body（关注 feed 等表现为 `{}`），因此这里主动重载并清掉进程级缓存。
        """
        file_sig = self._cookie_file_signature()
        version_changed = self._cookie_version != cookie_store.COOKIE_VERSION
        if not version_changed and file_sig == Request._COOKIE_FILE_SIG:
            return

        if version_changed:
            cookies = get_cookie_dict()
        else:
            cookies = self._load_cookie_from_file()
        if cookies:
            self.COOKIES = cookies
            # 新会话的 webid / msToken / websign 环境与限速状态统一刷新
            Request._sync_login_runtime(self.COOKIES, ua=self.HEADERS.get('User-Agent', ''))
            logger.info('检测到 cookie 文件变化，已重新加载登录态')
        self._cookie_version = cookie_store.COOKIE_VERSION
        Request._COOKIE_FILE_SIG = Request._cookie_file_signature()

    WEBSIGN_ENV_FILE = os.path.abspath(os.path.join(filepath, '..', 'lib', 'reverse', 'websign_env.json'))
    # 旧账号登录后残留在 cookie 字典里的身份/会话字段；换账号时必须清掉
    ACCOUNT_BOUND_COOKIES = {
        'sessionid', 'sessionid_ss', 'sid_tt', 'sid_guard',
        'uid_tt', 'uid_tt_ss', 'odin_tt',
        'sid_ucp_v1', 'ssid_ucp_v1', 'session_tlb_tag', 'd_ticket',
        'passport_csrf_token', 'passport_csrf_token_default',
        'passport_auth_status', 'passport_auth_status_ss',
        'passport_assist_user', 'passport_mfa_token', 'passport_auth_mix_state',
        'PhoneResumeUidCacheV1', '_bd_ticket_crypt_cookie',
        'bd_ticket_guard_pubKey', 'bd_ticket_guard_ticket',
        'bd_ticket_guard_tssign', 'bd_ticket_guard_client_data_v2',
    }

    @classmethod
    def _reset_rate_state(cls):
        """登录态切换后清掉旧账号/旧会话积累的限速惩罚，避免一直背着 8 倍间隔。"""
        with cls._RATE_LOCK:
            cls._RATE_PENALTY = 1.0
            cls._URI_RATE_PENALTY.clear()
            cls._NEXT_GLOBAL_AT = 0.0
            cls._NEXT_URI_AT.clear()

    @classmethod
    def _webid_from_websign_env(cls) -> str:
        """从浏览器导出的 websign_env.json 里读取当前 webid（__tea_cache_tokens_6383）。"""
        try:
            with open(cls.WEBSIGN_ENV_FILE, 'r', encoding='utf-8') as f:
                env = json.load(f)
            ls = env.get('localStorage') or {}
            raw = ls.get('__tea_cache_tokens_6383')
            if raw:
                tea = json.loads(raw)
                # 请求参数里的 webid 对应 user_unique_id（纯数字）；web_id 是另一组设备标识，
                # 用来当 webid 会导致喜欢等强校验接口返回空 body。
                uid = str(tea.get('user_unique_id') or '').strip()
                webid = str(tea.get('web_id') or '').strip()
                if uid.isdigit():
                    return uid
                if webid:
                    return webid
                if uid:
                    return uid
            m = re.search(r'"user_unique_id"\s*:\s*"(\d+)"', json.dumps(ls))
            if not m:
                m = re.search(r'"web_id"\s*:\s*"(\d+)"', json.dumps(ls))
            return m.group(1) if m else ''
        except Exception:
            return ''

    @classmethod
    def _sync_websign_env(cls, cookies: dict, ua: str = ''):
        """把最新 Cookie/UA 写回 websign_env.json，保证 Node 补环境与 HTTP 请求同一会话。"""
        if not cookies:
            return
        try:
            with open(cls.WEBSIGN_ENV_FILE, 'r', encoding='utf-8') as f:
                env = json.load(f)
        except Exception as e:
            logger.warning(f'读取 websign_env.json 失败，跳过同步: {e}')
            return
        cookie_str = cookie_store.cookies_dict_to_str(cookies)
        changed = False
        if env.get('cookie') != cookie_str:
            env['cookie'] = cookie_str
            changed = True
        if ua and env.get('ua') != ua:
            env['ua'] = ua
            changed = True
        if not changed:
            return
        try:
            tmp = cls.WEBSIGN_ENV_FILE + f'.{os.getpid()}.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(env, f, ensure_ascii=False, indent=2)
            os.replace(tmp, cls.WEBSIGN_ENV_FILE)
            logger.info('已同步 websign_env.json 的 Cookie/UA')
        except Exception as e:
            logger.warning(f'同步 websign_env.json 失败: {e}')

    @classmethod
    def _sync_device_state(cls, cookies: dict):
        """同步设备级参数到 .env（s_v_web_id / webid），并重置内存中的 webid。"""
        state = cls._load_browser_state()
        changed = False
        s_v = (cookies or {}).get('s_v_web_id')
        if s_v and state.get('s_v_web_id') != s_v:
            state['s_v_web_id'] = s_v
            changed = True
        webid = cls._webid_from_websign_env()
        if webid and state.get('webid') != webid:
            state['webid'] = webid
            changed = True
            logger.info(f'检测到浏览器环境 webid 变化，已更新为 {webid}')
        if changed:
            cls._save_browser_state(state)
        cls.WEBID = str(state.get('webid') or '')

    @classmethod
    def _sync_login_runtime(cls, cookies: dict, ua: str = ''):
        """登录态变化后统一刷新 websign 环境、设备参数、限速和请求缓存。"""
        cls._reset_rate_state()
        cls._MS_TOKEN = ''
        cls._clear_response_cache()
        cls._sync_websign_env(cookies, ua)
        cls._sync_device_state(cookies)

    @classmethod
    def _cookie_file_signature(cls):
        """config/cookie.json 的 (mtime_ns, size)，用于发现进程外的 Cookie 更新。"""
        try:
            st = os.stat(cls.COOKIE_FILE)
            return st.st_mtime_ns, st.st_size
        except OSError:
            return None

    @staticmethod
    def _load_cookie_from_file():
        """只读地解析 config/cookie.json，不触发 save_cookie / input 交互。"""
        try:
            with open(Request.COOKIE_FILE, 'r', encoding='utf-8') as f:
                return cookie_store.normalize_cookie(f.read()) or None
        except OSError:
            return None

    def get_passport(self, uri: str, params: dict = None, method: str = 'GET', data: dict = None,
                     use_cookie: bool = True):
        """调用抖音 passport 登录相关接口：补齐登录 SDK 公共参数并生成纯算 a_bogus。

        use_cookie=False 时使用独立的匿名会话 Cookie（不携带已登录 sessionid），
        避免登录二维码请求被上游识别为已登录环境而触发安全校验；登录成功后仍会把
        新 Cookie 合并到主 Cookie 并写入本地 config/cookie.json。
        """
        self._refresh_cookies()
        cookies = self.COOKIES if use_cookie else self.LOGIN_COOKIES
        headers = self.HEADERS.copy()
        # 同一次扫码会话保持同一个 trace id，并同步到 query 的 biz_trace_id（与浏览器一致）
        if use_cookie is False:
            if not getattr(self, '_qr_trace_id', ''):
                self._qr_trace_id = secrets.token_hex(4)
            trace_id = self._qr_trace_id
            # 匿名会话使用全新的 ttwid（不能复用本地旧登录 Cookie 的 ttwid，
            # 旧 ttwid 与已失效账号会话绑定，会让登录确认阶段返回 2156）。
            if not self.LOGIN_COOKIES.get('ttwid'):
                ttwid = self._fetch_anonymous_ttwid()
                if ttwid:
                    self.LOGIN_COOKIES['ttwid'] = ttwid
            if not getattr(self, '_qr_verify_portrait', ''):
                self._qr_verify_portrait = f'{uuid.uuid4()}.login'
        else:
            trace_id = secrets.token_hex(4)
        headers.update({
            'referer': 'https://www.douyin.com/',
            'origin': 'https://www.douyin.com',
            'sec-fetch-site': 'same-origin',
            'x-requested-with': 'XMLHttpRequest',
            'accept': 'application/json, text/plain, */*',
            'x-tt-passport-trace-id': trace_id,
            'web-sdk-version': '1',
            'bd-ticket-guard-web-version': '2',
            'bd-ticket-guard-web-sign-type': '0',
        })
        if use_cookie is False and getattr(self, '_qr_verify_portrait', ''):
            headers['x-tt-passport-verify-portrait'] = self._qr_verify_portrait
        pub_key = self.COOKIES.get('bd_ticket_guard_pubKey')
        if pub_key:
            headers['bd-ticket-guard-ree-public-key'] = pub_key
        csrf = (cookies.get('passport_csrf_token')
                or cookies.get('passport_csrf_token_default') or '')
        if csrf:
            headers['x-tt-passport-csrf-token'] = csrf

        q = dict(self.PASSPORT_PARAMS)
        for k, v in (params or {}).items():
            if v is not None:
                q[k] = v
        self._passport_sdk_params(q)
        q.setdefault('msToken', self.get_ms_token())
        q.setdefault('biz_trace_id', trace_id)
        s_v_web_id = (cookies.get('s_v_web_id') or self.COOKIES.get('s_v_web_id')
                      or Request._load_browser_state().get('s_v_web_id', ''))
        if s_v_web_id:
            q.setdefault('fp', s_v_web_id)
            q.setdefault('verifyFp', s_v_web_id)
            if use_cookie is False and not cookies.get('s_v_web_id'):
                cookies['s_v_web_id'] = s_v_web_id

        headers['x-tt-passport-aid-sign'] = self._passport_aid_sign(uri)

        method = (method or 'GET').upper()
        body = ''
        if method == 'POST':
            from urllib.parse import urlencode
            headers['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8'
            headers['X-Secsdk-Csrf-Token'] = 'DOWNGRADE'
            if isinstance(data, dict):
                body = urlencode(data)
            elif isinstance(data, str):
                body = data

        # 登录 SDK 的 sign / qs：POST 时 data 参与签名，GET 时 data 为空
        q.update(self._passport_sign(q, data if isinstance(data, dict) else {}))

        # passport 现在也会校验 a_bogus；按实际发送顺序编码 query 并签名
        query = '&'.join(
            f'{k}={quote("" if v is None else str(v), safe="")}' for k, v in q.items())
        base_url = f'{self.HOST}{uri}'
        sign_url = f'{base_url}?{query}'
        try:
            from utils.abogus_pure import generate_abogus
            ab = generate_abogus(
                sign_url,
                int(time.time() * 1000),
                user_agent=self.HEADERS.get('User-Agent', ''),
                body=body,
                method=method,
            )
            request_url = f'{sign_url}&a_bogus={quote(ab, safe="")}'
        except Exception as e:
            logger.warning(f'passport a_bogus 生成失败，使用未签名 URL: {e}')
            request_url = sign_url

        url = base_url
        if method == 'POST':
            response = self.client.post(request_url, content=body, headers=headers, cookies=cookies)
        else:
            response = self.client.get(request_url, headers=headers, cookies=cookies)

        # 吸收 CSRF/登录 Cookie；只有出现登录凭证时才持久化，避免每次获取二维码都改写 cookie
        new_cookies = {k: v for k, v in dict(response.cookies).items() if k}
        if new_cookies and use_cookie is False:
            # 浏览器会把二维码会话拿到的所有 Set-Cookie 都带进后续轮询，
            # 只保留 3 个字段会导致确认时匿名会话匹配不上。
            cookies.update(new_cookies)

        try:
            json_data = response.json() if response.text else {}
        except Exception as e:
            logger.error(f"Passport JSON 解析失败: {e}, raw text: {response.text[:500]}")
            json_data = {'error': 'Invalid JSON response', 'raw': response.text[:500] if response.text else ''}
        if response.status_code != 200:
            logger.error(f'Passport 请求失败：url: {url}, code: {response.status_code}, body: {response.text[:500]}')

        # 扫码确认登录后 check_qrconnect 会返回 redirect_url，真正写 sessionid 的
        # Set-Cookie 在后续重定向链里（浏览器会自动跳转并落 Cookie，这里需手动跟进）。
        if use_cookie is False:
            confirmed, redirect_url = self._extract_qr_redirect(json_data)
            if confirmed and redirect_url:
                logger.info(f'二维码已确认，跟随登录 redirect_url 获取 Cookie')
                redirect_cookies = self._follow_login_redirect(redirect_url, cookies, headers)
                if redirect_cookies:
                    new_cookies.update(redirect_cookies)
                    cookies.update(redirect_cookies)

        self._persist_login_cookies(new_cookies, use_cookie)
        return json_data, response.status_code

    @staticmethod
    def _extract_qr_redirect(payload):
        """从 check_qrconnect 响应中提取 confirmed 状态和 redirect_url。"""
        if not isinstance(payload, dict):
            return False, ''
        nodes = []
        for candidate in (payload, payload.get('data')):
            if isinstance(candidate, dict):
                nodes.append(candidate)
                inner = candidate.get('data')
                if isinstance(inner, dict):
                    nodes.append(inner)
        for node in nodes:
            status = str(node.get('status') or '').strip().lower()
            if status in ('confirmed', 'confirm', 'success', '3'):
                redirect = node.get('redirect_url') or node.get('redirectUrl') or ''
                return True, str(redirect)
        return False, ''

    def _follow_login_redirect(self, redirect_url: str, cookies: dict, headers: dict) -> dict:
        """手动跟随登录回调重定向链，收集每一跳返回的 Set-Cookie。"""
        from urllib.parse import urljoin

        current = urljoin(self.HOST + '/', redirect_url)
        collected = {}
        hop_headers = {
            k: v for k, v in headers.items()
            if k.lower() not in ('content-type', 'x-secsdk-csrf-token', 'x-tt-passport-csrf-token')
        }
        hop_headers['referer'] = 'https://www.douyin.com/'
        for _ in range(10):
            merged = dict(cookies)
            merged.update(collected)
            try:
                resp = self.client.get(
                    current, headers=hop_headers, cookies=merged, follow_redirects=False)
            except Exception as e:
                logger.error(f'跟随登录 redirect 失败: {current[:160]} error={e}')
                break
            hop_cookies = {k: v for k, v in dict(resp.cookies).items() if k}
            collected.update(hop_cookies)
            logger.info(
                f'登录回调状态 code={resp.status_code} url={current[:160]} '
                f'新增Cookie={list(hop_cookies.keys())}')
            location = resp.headers.get('location')
            if resp.status_code in (301, 302, 303, 307, 308) and location:
                current = urljoin(current, location)
                continue
            break
        return collected

    def _persist_login_cookies(self, new_cookies: dict, use_cookie: bool):
        session_keys = ('sessionid', 'sessionid_ss', 'sid_tt', 'sid_guard')
        if not any(k in new_cookies for k in session_keys):
            return
        # 换账号时清掉旧账号残留的身份/会话 Cookie，避免新旧账号字段混在一起
        for stale_key in Request.ACCOUNT_BOUND_COOKIES:
            if stale_key not in new_cookies:
                self.COOKIES.pop(stale_key, None)
        if not use_cookie and self.LOGIN_COOKIES:
            self.COOKIES.update(self.LOGIN_COOKIES)
        self.COOKIES.update(new_cookies)
        # 旧会话的 ticket guard 票据不能沿用到新 sessionid，否则写接口会被判票据不匹配
        for stale_key in ('bd_ticket_guard_ticket', 'bd_ticket_guard_tssign'):
            if stale_key not in new_cookies:
                self.COOKIES.pop(stale_key, None)
        self.LOGIN_COOKIES = {}
        self._qr_trace_id = ''
        cookie_store.save_cookie(self.COOKIES)
        self._cookie_version = cookie_store.COOKIE_VERSION
        Request._COOKIE_FILE_SIG = Request._cookie_file_signature()
        # 登录态变化后同步 websign 环境/Cookie、设备参数、限速与缓存
        Request._sync_login_runtime(self.COOKIES, ua=self.HEADERS.get('User-Agent', ''))
        logger.success('登录 Cookie 已更新并保存到 config/cookie.json')
        # 扫码登录只能拿到 passport 会话 Cookie，浏览器 security-sdk 票据需要页面初始化；
        # 后台用独立无头 Edge（临时 profile，不操作用户日常浏览器）补齐。
        if not any(self.COOKIES.get(k) for k in (
                'bd_ticket_guard_ticket', 'bd_ticket_guard_ts_sign_id',
                'bd_ticket_guard_client_data', 'bd_ticket_guard_client_data_v2')):
            try:
                from utils.browser_session_sync import schedule_ticket_guard_bootstrap
                schedule_ticket_guard_bootstrap(dict(self.COOKIES))
            except Exception as e:
                logger.warning(f'调度 security-sdk 票据初始化失败: {e}')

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
        """与 httpx 实际发送的 query 保持完全一致：None 编码为空字符串，'/' 也编码为 %2F。"""
        return '&'.join(
            [f'{k}={quote("" if v is None else str(v), safe="")}' for k, v in params.items()])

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
            from urllib.parse import urlparse
            path = urlparse(full_url).path or full_url.split('?', 1)[0]
            if path and not path.startswith('/'):
                path = '/' + path
            behavior_code = self.PURE_BEHAVIOR_CODE_URIS.get(path)
            if behavior_code is None and path in self.TICKET_GUARD_URIS:
                behavior_code = 10

            return generate_abogus(
                url,
                timestamp,
                user_agent=self.HEADERS.get('User-Agent', ''),
                body=body or '',
                method=method or 'GET',
                behavior_code=behavior_code,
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
        cookie_str = cookie_store.cookies_dict_to_str(self.COOKIES)
        worker = self._get_sign_worker('websign')
        if worker is not None:
            data = worker.call(
                {'url': url, 'cookie': cookie_str},
                env_extra={
                    'WEBSIGN_UA': self.HEADERS.get('User-Agent', ''),
                    'WEBSIGN_COOKIE': cookie_str,
                },
            )
            if data and data.get('ok'):
                return {
                    'uifid': data.get('uifid', ''),
                    'timestamp': data.get('timestamp', ''),
                    'signature': data.get('signature', ''),
                }
            logger.warning('常驻 websign 进程不可用，回退到一次性 node 子进程')

        payload = json.dumps({'url': url, 'cookie': cookie_str})
        try:
            # websign 补环境里的 navigator.userAgent / cookie 必须与 HTTP 请求一致
            node_env = os.environ.copy()
            node_env['WEBSIGN_UA'] = self.HEADERS.get('User-Agent', '')
            node_env['WEBSIGN_COOKIE'] = cookie_str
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
    # 本地 cookie 文件；进程外部（浏览器导出脚本）改写后按 mtime/size 热加载
    COOKIE_FILE = os.path.abspath(os.path.join(filepath, '..', 'config', 'cookie.json'))
    _COOKIE_FILE_SIG = None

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
    # _RATE_PENALTY 为全局兼容字段；实际请求按接口分别惩罚，避免某个接口失败拖慢其它接口
    _RATE_PENALTY = 1.0
    _URI_RATE_PENALTY = {}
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
        '/aweme/v1/web/set/user/settings',
        '/aweme/v1/web/get/user/settings/',
        '/aweme/v1/web/recommend/user/dislike/',
        '/aweme/v1/web/recommend/user/dislike',
    }
    # 需要动态生成 bd-ticket-guard-client-data 的写/风控接口
    TICKET_GUARD_URIS = {
        '/aweme/v1/web/set/user/settings',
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
    def _penalize(cls, uri: str = None):
        """上游给了空 body（通常是风控信号）：拉大该接口的请求间隔，先求稳。

        不传 uri 时保持旧的全局惩罚行为；带 uri 时只影响对应接口，
        避免某个接口持续失败把评论等无关接口的全局间隔也放大到 8 倍。
        """
        with cls._RATE_LOCK:
            if uri:
                penalty = min(cls.RATE_PENALTY_MAX, cls._URI_RATE_PENALTY.get(uri, 1.0) * 2)
                cls._URI_RATE_PENALTY[uri] = penalty
                logger.warning(f'检测到上游空响应 uri={uri}，该接口请求间隔放大到 {penalty:.1f} 倍')
            else:
                cls._RATE_PENALTY = min(cls.RATE_PENALTY_MAX, cls._RATE_PENALTY * 2)
                logger.warning(f'检测到上游空响应，请求间隔放大到 {cls._RATE_PENALTY:.1f} 倍')

    @classmethod
    def _relax(cls, uri: str = None):
        """一次正常返回就慢慢恢复常态间隔，避免惩罚系数只增不减。"""
        with cls._RATE_LOCK:
            if uri:
                penalty = cls._URI_RATE_PENALTY.get(uri, 1.0)
                if penalty > 1.0:
                    penalty = max(1.0, penalty * 0.9)
                    if penalty <= 1.0:
                        cls._URI_RATE_PENALTY.pop(uri, None)
                    else:
                        cls._URI_RATE_PENALTY[uri] = penalty
            elif cls._RATE_PENALTY > 1.0:
                cls._RATE_PENALTY = max(1.0, cls._RATE_PENALTY * 0.9)

    def _wait_for_slot(self, uri: str):
        """请求节流：在锁内只“预约”自己的发送时刻，锁外再等，互不阻塞。

        常态间隔很小（默认全局 0.15s、敏感接口 0.5s），接近真实浏览器一次页面加载
        并发十几个请求的表现；某个接口上游返回空 body 时只放大该接口的间隔，连续成功
        后再逐步恢复，避免接口之间互相拖慢。间隔可用 .env 的
        DOUYIN_MIN_REQUEST_INTERVAL / DOUYIN_SLOW_URI_INTERVAL 覆盖。
        """
        with Request._RATE_LOCK:
            global_penalty = Request._RATE_PENALTY
            uri_penalty = Request._URI_RATE_PENALTY.get(uri, 1.0)
            if uri in self.SLOW_URIS:
                base = self._env_interval('DOUYIN_SLOW_URI_INTERVAL', self.SLOW_URI_INTERVAL)
            else:
                base = self._env_interval('DOUYIN_MIN_REQUEST_INTERVAL', self.MIN_REQUEST_INTERVAL)
            global_base = self._env_interval('DOUYIN_MIN_REQUEST_INTERVAL', self.MIN_REQUEST_INTERVAL)
            global_interval = global_base * global_penalty
            uri_interval = max(base * uri_penalty, global_base * uri_penalty)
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

    @classmethod
    def _clear_response_cache(cls):
        """Cookie/登录态变化后旧响应不再可信，直接清空短缓存。"""
        with cls._RESPONSE_CACHE_LOCK:
            cls._RESPONSE_CACHE.clear()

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
        if uri == '/aweme/v1/web/comment/list/reply/':
            # 浏览器真实请求：只补 cut_version/item_type（不含 whale_cut_token），
            # 参数顺序按真实抓包排列：cut_version -> cursor -> count -> item_type。
            params.pop('whale_cut_token', None)
            params.setdefault('cut_version', '1')
            params.setdefault('item_type', '0')
            reply_param_order = [
                'device_platform', 'aid', 'channel',
                'item_id', 'comment_id', 'cut_version',
                'cursor', 'count', 'item_type',
                'update_version_code', 'pc_client_type', 'pc_libra_divert',
                'support_h265', 'support_dash', 'cpu_core_num',
                'version_code', 'version_name', 'cookie_enabled',
                'screen_width', 'screen_height', 'browser_language',
                'browser_platform', 'browser_name', 'browser_version',
                'browser_online', 'engine_name', 'engine_version',
                'os_name', 'os_version', 'device_memory', 'platform',
                'downlink', 'effective_type', 'round_trip_time',
                'webid', 'uifid', 'msToken',
            ]
            ordered_params = {k: params[k] for k in reply_param_order if k in params}
            for k, v in params.items():
                if k not in ordered_params:
                    ordered_params[k] = v
            params = ordered_params
        if uri == '/aweme/v1/web/aweme/favorite/':
            params.setdefault('min_cursor', '0')
            params.setdefault('whale_cut_token', '')
            params.setdefault('cut_version', '1')
            params.setdefault('publish_video_strategy_type', '2')
            # 真实浏览器喜欢接口同样携带 msToken，不能移除
        if uri == '/aweme/v1/web/live/search/':
            params.setdefault('is_filter_search', '0')
            params.setdefault('from_group_id', '')
            params.setdefault('disable_rs', '0')
            params.setdefault('pc_search_top_1_params', '{"enable_ai_search_top_1":1}')
            params.setdefault('round_trip_time', '0')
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

        # 真实网页签名顺序（抓包验证）：
        #   1) a_bogus 签名的 query 包含 webid / uifid / msToken 等业务参数，
        #      不包含 a_bogus / timestamp / x-secsdk-web-signature；
        #   2) 绝大多数接口不把 verifyFp / fp 纳入 a_bogus 签名（放在 a_bogus 之后追加），
        #      但喜欢接口（SIGN_WITH_FP_URIS）浏览器会把 verifyFp / fp 放在 a_bogus 之前参与签名；
        #   3) websign 接口在 a_bogus 之后再追加 websign 参数。
        # 之前统一先排除 verifyFp/fp 且把 uifid 排除，导致 query 哈希与真实浏览器不一致。
        include_fp_in_sign = uri in self.SIGN_WITH_FP_URIS
        if include_fp_in_sign:
            verify_fp = None
            fp_value = None
        else:
            verify_fp = params.pop('verifyFp', None)
            fp_value = params.pop('fp', None)

        sign_mode = 'websign'
        if uri in self.WEBSIGN_URIS:
            if uri in self.BDMS_SIGN_URIS:
                ab = self.get_sign_bdms(sign_url, params, method=method, body=body)
                if not ab:
                    logger.warning(f"bdms 签名失败，回退纯算法 a_bogus: {uri}")
                    ab = self.get_sign_pure(sign_url, params, method=method, body=body)
                params["a_bogus"] = ab
            else:
                params["a_bogus"] = self.get_sign_pure(sign_url, params, method=method, body=body)
            if verify_fp is not None:
                params["verifyFp"] = verify_fp
            if fp_value is not None:
                params["fp"] = fp_value
            ws = self.get_websign(sign_url, params)
            logger.info(f"生成 websign for {uri}: uifid={ws.get('uifid', '')[:20]}... signature={ws.get('signature', '')[:30]}...")
            if ws:
                params["uifid"] = ws["uifid"]
                params["timestamp"] = ws["timestamp"]
                params["x-secsdk-web-signature"] = ws["signature"]
        else:
            with Request._RATE_LOCK:
                fallback_active = time.time() < Request._PURE_FALLBACK_UNTIL.get(uri, 0.0)
            use_bdms = uri in self.BDMS_SIGN_URIS or fallback_active
            if use_bdms:
                ab = self.get_sign_bdms(sign_url, params, method=method, body=body)
                if ab:
                    sign_mode = 'bdms'
                else:
                    logger.warning(f"bdms 签名失败，回退纯算法 a_bogus: {uri}")
                    ab = self.get_sign_pure(sign_url, params, method=method, body=body)
                    sign_mode = 'pure'
            else:
                ab = self.get_sign_pure(sign_url, params, method=method, body=body)
                if ab:
                    sign_mode = 'pure'
                else:
                    logger.warning(f"纯算法签名失败，回退 bdms 签名: {uri}")
                    ab = self.get_sign_bdms(sign_url, params, method=method, body=body)
                    sign_mode = 'bdms'
            params["a_bogus"] = ab
            if verify_fp is not None:
                params["verifyFp"] = verify_fp
            if fp_value is not None:
                params["fp"] = fp_value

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
            '/aweme/v1/web/aweme/favorite/': f"https://www.douyin.com/user/{params.get('sec_user_id')}?showTab=like",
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
            '/aweme/v1/web/familiar/feed/': f"https://www.douyin.com/friend",
            '/aweme/v1/web/user/recommend/': f"https://www.douyin.com/friend",
            '/aweme/v1/web/recommend/user/dislike/': f"https://www.douyin.com/friend",
            '/aweme/v1/web/recommend/user/dislike': f"https://www.douyin.com/friend",
            '/aweme/v1/web/challenge/detail/': f"https://www.douyin.com/hashtag/{params.get('ch_id')}",
            '/aweme/v1/web/challenge/aweme/': f"https://www.douyin.com/hashtag/{params.get('ch_id')}",
            '/aweme/v1/web/challenge/search/': "https://www.douyin.com/search/",
            '/aweme/v1/web/search/item/': f"https://www.douyin.com/search/{quote(str(params.get('keyword', '')))}?type=video",
            '/aweme/v1/web/discover/search/': f"https://www.douyin.com/search/{quote(str(params.get('keyword', '')))}?type=user",
            '/aweme/v1/web/live/search/': f"https://www.douyin.com/search/{quote(str(params.get('keyword', '')))}?aid={__import__('uuid').uuid4()}&type=live",
            '/aweme/v1/web/music/aweme/': f"https://www.douyin.com/music/{params.get('music_id')}",
            '/aweme/v1/web/music/detail/': f"https://www.douyin.com/music/{params.get('music_id')}",
            '/aweme/v1/web/series/detail/': f"https://www.douyin.com/series{('?modal_id=' + str(params.get('series_id'))) if params.get('series_id') else ''}",
            '/aweme/v1/web/series/aweme/': f"https://www.douyin.com/series{('?modal_id=' + str(params.get('series_id'))) if params.get('series_id') else ''}",
            '/aweme/v1/web/long/video/detail/': "https://www.douyin.com/",
            '/aweme/v1/web/long/video/meta/': "https://www.douyin.com/",
            '/aweme/v1/web/medium_related/feed/': f"https://www.douyin.com/lvdetail/{params.get('related_aweme_id') or params.get('episode_id_current') or ''}",
            '/aweme/v1/web/lvideo/theater/feed/': "https://www.douyin.com/vs",
            '/aweme/v1/web/lvideo/theater/feed': "https://www.douyin.com/vs",
            '/aweme/v1/web/series/card/feed/': "https://www.douyin.com/series",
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
            '/aweme/v1/web/set/user/settings': "https://www.douyin.com/",
        }
        for pattern, referer_value in referer_map.items():
            if pattern == uri:
                headers['referer'] = referer_value
                break
        if uri == '/aweme/v1/web/live/search/':
            if self.COOKIES.get('UIFID'):
                headers['uifid'] = self.COOKIES['UIFID']

        # 写接口、web2 请求和需要风控票据的接口：生成 bd-ticket-guard-client-data
        # 网页端由 security-sdk 用本地 P-256 私钥 + 服务端证书做 ECDH 后动态签名，
        # 不是固定 Cookie，因此这里用纯算按请求 path 和当前秒级时间生成。
        needs_ticket_guard = uri in self.TICKET_GUARD_URIS
        if (not needs_ticket_guard) and uri in (
                '/aweme/v1/web/aweme/favorite/', '/aweme/v1/web/live/search/'):
            # 只读高风控接口按浏览器发送 4 个只读 bd-ticket-guard 头（不含 client-data）
            # 公钥优先取新登录 Cookie 里的 bd_ticket_guard_pubKey
            pub_key = ''
            raw_pub = self.COOKIES.get('bd_ticket_guard_pubKey') or ''
            if raw_pub:
                try:
                    from urllib.parse import unquote
                    raw_pub = unquote(raw_pub)
                    try:
                        obj = json.loads(raw_pub)
                        pub_key = (obj.get('value') if isinstance(obj, dict) else '') or ''
                    except Exception:
                        m = re.search(r'"value"\s*:\s*"([^"]+)"', raw_pub)
                        pub_key = m.group(1) if m else raw_pub
                except Exception:
                    pub_key = ''
            if not pub_key:
                try:
                    from utils.bd_ticket_guard import _cookie_ticket_material
                    material = _cookie_ticket_material(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
                    pub_key = material.get('public_key_b64') or ''
                except Exception:
                    pub_key = ''
            if pub_key:
                if pub_key.startswith('pub.'):
                    pub_key = pub_key[4:]
                headers['bd-ticket-guard-ree-public-key'] = pub_key
                headers['bd-ticket-guard-version'] = '2'
                headers['bd-ticket-guard-web-version'] = '2'
                headers['bd-ticket-guard-web-sign-type'] = '1'
        if needs_ticket_guard:
            if sign_url.startswith(self.WEB2_HOST):
                headers['origin'] = 'https://www.douyin.com'
            try:
                from utils.bd_ticket_guard import generate_ticket_guard_headers
                headers.update(generate_ticket_guard_headers(uri))
            except Exception as e:
                # 票据材料缺失/过期或 Cookie 未同步时，绝不能把无票据或旧票据的
                # 写请求发给抖音：上游会返回 403 并直接注销当前 sessionid。
                logger.error(f'生成 bd-ticket-guard-client-data 失败，已中止请求: {e}')
                return {
                    'error': 'ticket_guard_unavailable',
                    'detail': str(e),
                }, 500
            headers.setdefault("bd-ticket-guard-version", "2")
            headers.setdefault("bd-ticket-guard-web-version", "2")
            headers.setdefault("bd-ticket-guard-web-sign-type", "1")
            # uifid 既要在 query 也要在 header
            if params.get("uifid"):
                headers["uifid"] = params["uifid"]

        # 请求节奏控制：真人是点击触发，不会一秒十几个请求；签名后再等，保证不拉开签名与发送的间隔
        def _send_upstream(req_params):
            self._wait_for_slot(uri)
            if data is not None or uri in post_uris:
                headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
                headers["Uifid"] = self.COOKIES.get("UIFID", None)
                headers["X-Secsdk-Csrf-Token"] = 'DOWNGRADE'
                # POST 请求时也要判断是否使用 web2
                if web2:
                    post_headers = headers.copy()
                    post_headers['sec-fetch-site'] = 'same-site'
                    post_headers['origin'] = 'https://www.douyin.com'
                    resp = self.client.post(
                        web2_url, params=req_params, data=data or {}, headers=post_headers, cookies=self.COOKIES)
                    target = web2_url
                else:
                    resp = self.client.post(
                        url, params=req_params, data=data or {}, headers=headers, cookies=self.COOKIES)
                    target = url
            elif live:
                resp = self.client.get(
                    live_url, params=req_params, headers=headers, cookies=self.COOKIES)
                target = live_url
            elif web2:
                # web2 请求需要修改 headers（跨子域名）
                web2_headers = headers.copy()
                web2_headers['sec-fetch-site'] = 'same-site'
                # origin 已在前面 bd-ticket-guard 逻辑里设置
                resp = self.client.get(
                    web2_url, params=req_params, headers=web2_headers, cookies=self.COOKIES)
                target = web2_url
            else:
                resp = self.client.get(
                    url, params=req_params, headers=headers, cookies=self.COOKIES)
                target = url
            logger.debug(f'上游响应 {str(resp.url).split(chr(63))[0]} code={resp.status_code}')
            return resp, target

        def _parse_json(resp):
            try:
                return resp.json() if resp.text else {}
            except Exception as e:
                logger.error(f"JSON 解析失败: {e}, raw text: {resp.text[:500]}")
                return {'error': 'Invalid JSON response', 'raw': resp.text[:500] if resp.text else ''}

        response, actual_url = _send_upstream(params)
        json_data = _parse_json(response)

        # 纯算签名被上游判定无效时会静默返回 200 + 空对象 {}；只对幂等 GET 自动用 bdms 重签重试一次，
        # 成功后短时间记住该接口走 bdms，避免每次请求都先失败一次再重试。
        if (sign_mode == 'pure' and method == 'GET'
                and data is None and uri not in post_uris
                and uri not in self.WEBSIGN_URIS
                and response.status_code == 200 and json_data == {}):
            logger.warning(f'纯算法 a_bogus 返回空响应，自动切换 bdms 重试: {uri}')
            retry_params = {
                k: v for k, v in params.items()
                if k not in ('a_bogus', 'verifyFp', 'fp')
            }
            retry_ab = self.get_sign_bdms(sign_url, retry_params, method=method, body=body)
            if retry_ab:
                retry_params['a_bogus'] = retry_ab
                if verify_fp is not None:
                    retry_params['verifyFp'] = verify_fp
                if fp_value is not None:
                    retry_params['fp'] = fp_value
                params = retry_params
                response, actual_url = _send_upstream(params)
                json_data = _parse_json(response)
                if response.status_code == 200 and json_data:
                    with Request._RATE_LOCK:
                        Request._PURE_FALLBACK_UNTIL[uri] = time.time() + Request.PURE_FALLBACK_COOLDOWN
                    logger.warning(
                        f'纯算法签名重试成功，后续 {Request.PURE_FALLBACK_COOLDOWN:.0f}s 内该接口优先使用 bdms: {uri}')

        if response.status_code != 200:
            logger.error(
                f'JSON请求失败：url: {actual_url}, params: {params}, header: {headers}, code: {response.status_code}, body: {response.text[:500] if response.text else "empty"}')

        # 风控联动：空 body 视为风控信号（只放慢当前接口），正常数据则缓慢恢复常态间隔
        if response.status_code == 200:
            if json_data:
                self._relax(uri)
            else:
                self._penalize(uri)
                logger.warning(f'上游空响应 uri={uri} url={response.request.url}')
        if cache_key is not None and response.status_code == 200 and json_data:
            self._cache_set(cache_key, (json_data, response.status_code), ttl=effective_ttl)

        # 返回元组：(数据, HTTP状态码)，让调用方可以直接使用
        return json_data, response.status_code


if __name__ == "__main__":
    r = Request()
    print(r.get_webid())
