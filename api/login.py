# -*- coding: utf-8 -*-
"""抖音网页版登录相关接口（passport 代理）。

接口与抖音网页登录 SDK 保持一致，成功登录后会自动将新的 Cookie 保存到
本地 config/cookie.json（已被 .gitignore 忽略，不会提交到 Git）。
"""
from flask import request

import time

from loguru import logger

from utils.request import Request
from . import api, make_response

request_instance = Request()
_QR_SESSIONS = {}
_LAST_QR_STATUS = {}


def _normalize_next(value):
    value = value or 'https://www.douyin.com/'
    return value[:-1] if value.endswith('/') else value


def _get_param(name, default=None):
    """兼容 query / form / JSON body 读取参数。"""
    if request.method == 'POST':
        body = request.get_json(silent=True) if request.is_json else request.form
        if body and name in body:
            return body.get(name)
    return request.args.get(name, default)


def get_passport_qrcode_impl():
    """获取登录二维码（上游 /passport/web/get_qrcode/，使用匿名会话，避免触发安全校验）。"""
    next_url = _normalize_next(_get_param('next', 'https://www.douyin.com/'))
    params = {
        'next': next_url,
        'need_short_url': 'true',
        'need_logo': 'false',
        'is_new_login': '1',
        'is_from_iesaccountsaas': '1',
        'p_ui': '2.4.28',
        'ts': str(int(time.time())),
    }
    result = request_instance.get_passport(
        '/passport/web/get_qrcode/', params, use_cookie=False)
    data = result[0] if isinstance(result, tuple) else result
    payload = data.get('data') if isinstance(data, dict) else {}
    if isinstance(payload, dict) and payload.get('token'):
        _QR_SESSIONS[str(payload['token'])] = {
            'is_frontier': bool(payload.get('is_frontier')),
            'expire_time': payload.get('expire_time'),
        }
    return make_response(result)


def check_qrconnect_impl():
    """轮询扫码状态（上游 /passport/web/check_qrconnect/），需要先获取二维码拿到 token。"""
    token = _get_param('token')
    if not token:
        return {'error': 'missing token（先调用 get_qrcode 获取 data.token）'}, 400
    next_url = _normalize_next(_get_param('next', 'https://www.douyin.com/'))
    qr = _QR_SESSIONS.get(str(token), {})
    params = {
        'is_from_iesaccountsaas': '1',
        'p_ui': '2.4.28',
        'p_ca': '4.0.26',
        'p_ca_real': '1.0.0.1152',
        'ts': str(int(time.time())),
    }
    data = {
        'need_logo': 'false',
        'is_frontier': 'true' if qr.get('is_frontier') else 'false',
        'token': str(token),
        'is_new_login': '1',
        'next': next_url,
        'need_short_url': 'true',
    }
    result = request_instance.get_passport(
        '/passport/web/check_qrconnect/', params, method='POST',
        data=data, use_cookie=False)
    payload = result[0].get('data') if isinstance(result, tuple) and isinstance(result[0], dict) else {}
    if isinstance(payload, dict):
        current_status = str(payload.get('status') or '')
        prev_status = _LAST_QR_STATUS.get(str(token))
        if current_status != prev_status or payload.get('error_code'):
            logger.info(
                f"二维码状态 token={str(token)[:8]} status={current_status} "
                f"error={payload.get('error_code')} desc={payload.get('description')} "
                f"redirect={'yes' if payload.get('redirect_url') else 'no'}")
            _LAST_QR_STATUS[str(token)] = current_status
    return make_response(result)


def get_passport_account_info_impl():
    """获取当前登录账号信息（上游 /passport/account/info/v2/），可用于检查登录态。"""
    return make_response(request_instance.get_passport('/passport/account/info/v2/'))


def send_passport_code_impl():
    """发送短信验证码（上游 /passport/web/send_code/）。注意：会真实发送短信。"""
    mobile = _get_param('mobile')
    if not mobile:
        return {'error': 'missing mobile'}, 400
    data = {
        'mobile': mobile,
        'type': _get_param('type', '7'),
    }
    return make_response(request_instance.get_passport(
        '/passport/web/send_code/', method='POST', data=data, use_cookie=False))


def passport_sms_login_impl():
    """短信验证码登录（上游 /passport/web/sms_login/）。成功后自动保存登录 Cookie。"""
    mobile = _get_param('mobile')
    code = _get_param('code')
    if not mobile or not code:
        return {'error': 'missing mobile or code'}, 400
    data = {
        'mobile': mobile,
        'code': code,
        'type': _get_param('type', '7'),
        'need_frozen_user': _get_param('need_frozen_user', '0'),
    }
    return make_response(request_instance.get_passport(
        '/passport/web/sms_login/', method='POST', data=data, use_cookie=False))


@api.route('/passport/web/get_qrcode/')
def get_passport_qrcode():
    """
    @desc: 获取抖音网页登录二维码（扫码登录第一步）
    @url: /aweme/v1/web/passport/web/get_qrcode/
    @param: next 登录成功后跳转地址，默认 https://www.douyin.com/
    @return: 上游原始 JSON；data.qrcode 为二维码 PNG 的 base64，data.token 用于轮询扫码状态
    """
    return get_passport_qrcode_impl()


@api.route('/passport/web/check_qrconnect/')
def check_passport_qrconnect():
    """
    @desc: 轮询扫码登录状态（扫码登录第二步）
    @url: /aweme/v1/web/passport/web/check_qrconnect/
    @param: token 二维码 token（必填）；next 跳转地址（可选）
    @return: 上游原始 JSON
    """
    return check_qrconnect_impl()


@api.route('/passport/account/info/v2/')
def get_passport_account_info():
    """
    @desc: 获取当前登录账号信息，可用于检查 Cookie 登录态是否有效
    @url: /aweme/v1/web/passport/account/info/v2/
    """
    return get_passport_account_info_impl()


@api.route('/passport/web/send_code/', methods=['POST'])
def send_passport_sms_code():
    """
    @desc: 发送短信验证码（写操作：会真实发送短信，请谨慎调用）
    @url: /aweme/v1/web/passport/web/send_code/
    @param: mobile 手机号（必填）；type 默认 7（网页登录验证码）
    """
    return send_passport_code_impl()


@api.route('/passport/web/sms_login/', methods=['POST'])
def passport_sms_login():
    """
    @desc: 短信验证码登录（写操作：会触发登录并更新本地 Cookie）
    @url: /aweme/v1/web/passport/web/sms_login/
    @param: mobile 手机号（必填）；code 验证码（必填）；type 默认 7；need_frozen_user 默认 0
    """
    return passport_sms_login_impl()


@api.route('/passport/browser/sync/', methods=['POST'])
def sync_browser_login_session():
    """
    @desc: 同步浏览器当前登录会话（Cookie + security-sdk localStorage）到后端
    @url: /aweme/v1/web/passport/browser/sync/
    @param: cookies 浏览器 Cookie（dict / Cookie 字符串 / CDP cookies 列表）；localStorage 浏览器本地存储（可选）；ua 可选
    @return: 同步摘要
    """
    body = request.get_json(silent=True) if request.is_json else request.form
    body = body if isinstance(body, dict) else {}
    cookies = body.get('cookies')
    if cookies is None:
        cookies = body.get('cookie')
    local_storage = body.get('localStorage') or body.get('local_storage')
    if isinstance(local_storage, str):
        try:
            import json as _json
            local_storage = _json.loads(local_storage)
        except Exception:
            local_storage = {}
    if not cookies:
        return {'error': 'missing cookies'}, 400
    try:
        from utils.browser_session_sync import sync_browser_session
        result = sync_browser_session(
            cookies, local_storage=local_storage,
            ua=body.get('ua') or '', source='api')
        return make_response((result, 200))
    except Exception as e:
        logger.error(f'同步浏览器登录会话失败: {e}')
        return {'error': str(e)}, 500