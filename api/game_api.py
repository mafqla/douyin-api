from . import api, make_response
from utils.request import Request
from flask import jsonify, request

"""
小游戏频道（microgame / gamehub）接口
上游为 https://www.douyin.com/mgplatform/api/apps/gamehub/*
该组接口直接使用浏览器同款查询参数 + 本地登录 Cookie，不参与 a_bogus 签名。
"""

request_instance = Request()

MG_BASE = 'https://www.douyin.com/mgplatform/api/apps/gamehub/'


def _mg_headers():
    headers = request_instance.HEADERS.copy()
    headers['referer'] = 'https://www.douyin.com/microgame'
    headers['accept'] = 'application/json, text/plain, */*'
    return headers


def _mg_get(path, extra=None):
    params = {
        'device_platform': 'webapp',
        'aid': '6383',
        'app_name': 'douyin_web',
        'channel': 'channel_pc_web',
        'version_code': '170400',
        'version_name': '17.4.0',
        'pc_client_type': '1',
        'support_h265': '0',
        'support_dash': '1',
        'browser_language': 'zh-CN',
        'browser_platform': 'Win32',
        'browser_name': 'Edge',
        'browser_version': '143.0.0.0',
        'browser_online': 'true',
        'engine_name': 'Blink',
        'engine_version': '143.0.0.0',
        'os_name': 'Windows',
        'os_version': '10',
        'platform': 'PC',
        'webid': request_instance.get_webid(),
    }
    if extra:
        params.update({k: v for k, v in extra.items() if v is not None})
    try:
        resp = request_instance.client.get(
            MG_BASE + path,
            params=params,
            headers=_mg_headers(),
            cookies=request_instance.COOKIES,
            timeout=20,
        )
        return resp.json(), resp.status_code
    except Exception as e:
        return {'status_code': -1, 'status_msg': str(e), 'data': {}}, 502


@api.route('/mgplatform/api/apps/gamehub/home')
def get_microgame_home():
    return make_response(_mg_get('home'))


@api.route('/mgplatform/api/apps/gamehub/categories')
def get_microgame_categories():
    return make_response(_mg_get('categories'))


@api.route('/mgplatform/api/apps/gamehub/modules')
def get_microgame_modules():
    extra = {}
    for key in ('offset', 'tab'):
        if request.args.get(key) is not None:
            extra[key] = request.args.get(key)
    return make_response(_mg_get('modules', extra))


@api.route('/mgplatform/api/apps/gamehub/module/change')
def change_microgame_module():
    extra = {}
    for key in ('module_id', 'module_type', 'offset', 'limit', 'tab'):
        if request.args.get(key) is not None:
            extra[key] = request.args.get(key)
    return make_response(_mg_get('module/change', extra))


@api.route('/mgplatform/api/apps/gamehub/category/games')
def get_microgame_category_games():
    extra = {}
    for key in ('first_category_id', 'second_category_id', 'offset', 'limit', 'tab'):
        if request.args.get(key) is not None:
            extra[key] = request.args.get(key)
    return make_response(_mg_get('category/games', extra))


@api.route('/mgplatform/api/apps/gamehub/rank')
def get_microgame_rank():
    names = request.args.getlist('name[]') or request.args.getlist('name')
    if not names:
        names = ['热门榜', '畅销榜', '新游榜']
    params = {
        'name[]': names,
        'limit': request.args.get('limit', '20'),
        'offset': request.args.get('offset', '0'),
    }
    data, status = _mg_get('rank', params)
    return jsonify(data), status
