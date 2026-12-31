import gzip
from urllib.parse import urlencode

from . import api, make_response
from utils.request import Request
from flask import request

"""
直播相关API接口
"""

request_instance = Request()


def _pb_varint(buf, idx):
    value = 0
    shift = 0
    while idx < len(buf):
        b = buf[idx]
        idx += 1
        value |= (b & 0x7F) << shift
        if not (b & 0x80):
            return value, idx
        shift += 7
    return value, idx


def _pb_fields(buf):
    """极简 protobuf wire 解码，返回 [(field_no, wire_type, value)]。"""
    out = []
    i = 0
    n = len(buf)
    while i < n:
        try:
            key, i = _pb_varint(buf, i)
        except Exception:
            break
        field_no = key >> 3
        wire_type = key & 7
        if field_no <= 0:
            break
        if wire_type == 0:
            val, i = _pb_varint(buf, i)
            out.append((field_no, wire_type, val))
        elif wire_type == 2:
            length, i = _pb_varint(buf, i)
            if i + length > n:
                break
            out.append((field_no, wire_type, buf[i:i + length]))
            i += length
        elif wire_type == 1:
            if i + 8 > n:
                break
            out.append((field_no, wire_type, buf[i:i + 8]))
            i += 8
        elif wire_type == 5:
            if i + 4 > n:
                break
            out.append((field_no, wire_type, buf[i:i + 4]))
            i += 4
        else:
            break
    return out


def _pb_first(fields, field_no, default=None):
    for f, w, v in fields:
        if f == field_no:
            return v
    return default


def _pb_bytes(fields, field_no, default=b''):
    v = _pb_first(fields, field_no)
    return v if isinstance(v, bytes) else default


def _pb_text(fields, field_no, default=''):
    v = _pb_bytes(fields, field_no)
    return v.decode('utf-8', 'ignore') if v else default


def _pb_int(fields, field_no, default=0):
    v = _pb_first(fields, field_no, default)
    if isinstance(v, bytes):
        return default
    try:
        return int(v)
    except Exception:
        return default


def _pb_decompress(buf):
    if isinstance(buf, bytes) and buf[:2] == b'\x1f\x8b':
        try:
            return gzip.decompress(buf)
        except Exception:
            return buf
    return buf


def _decode_live_im(raw):
    """解析 live.douyin.com/webcast/im/fetch 返回的 protobuf Response。"""
    messages = []
    cursor = ''
    internal_ext = ''
    allowed_methods = {
        'WebcastChatMessage',
        'WebcastMemberMessage',
        'WebcastSocialMessage',
        'WebcastLikeMessage',
        'WebcastGiftMessage',
    }
    response = _pb_fields(raw)
    for f, w, v in response:
        if f == 2 and isinstance(v, bytes):
            cursor = v.decode('utf-8', 'ignore')
        elif f == 5 and isinstance(v, bytes):
            internal_ext = v.decode('utf-8', 'ignore')
        elif f != 1 or not isinstance(v, bytes):
            continue
        msg_fields = _pb_fields(v)
        method = _pb_bytes(msg_fields, 1).decode('utf-8', 'ignore')
        if method not in allowed_methods:
            continue
        payload = _pb_decompress(_pb_bytes(msg_fields, 2))
        msg_id = str(_pb_first(msg_fields, 3, '') or '')
        if not payload:
            continue
        pf = _pb_fields(payload)
        user_raw = _pb_bytes(pf, 2)
        uf = _pb_fields(user_raw) if user_raw else []
        user = {
            'id': str(_pb_first(uf, 1, '') or ''),
            'nickname': _pb_text(uf, 3),
            'avatar': '',
            'level': 0,
        }
        avatar_fields = _pb_fields(_pb_bytes(uf, 9))
        user['avatar'] = _pb_text(avatar_fields, 1)
        level_fields = _pb_fields(_pb_bytes(uf, 23))
        user['level'] = _pb_int(level_fields, 6, 0)

        item = {
            'id': msg_id or str(_pb_first(pf, 15, '') or ''),
            'type': method,
            'kind': '',
            'text': '',
            'name': user['nickname'],
            'uid': user['id'],
            'avatar': user['avatar'],
            'level': user['level'],
            'timestamp': _pb_int(pf, 15, 0),
        }
        if method == 'WebcastChatMessage':
            item['kind'] = 'chat'
            item['text'] = _pb_text(pf, 3)
        elif method == 'WebcastMemberMessage':
            item['kind'] = 'join'
            item['text'] = '来了'
        elif method == 'WebcastSocialMessage':
            item['kind'] = 'join'
            item['text'] = '关注了主播'
        elif method == 'WebcastLikeMessage':
            count = int(_pb_first(pf, 2, 1) or 1)
            item['kind'] = 'join'
            item['text'] = f'为主播点赞了 × {count}'
        elif method == 'WebcastGiftMessage':
            item['kind'] = 'gift'
            gift_fields = _pb_fields(_pb_bytes(pf, 15))
            gift_id = _pb_first(gift_fields, 2, '') or _pb_first(pf, 5, '')
            gift_name = ''
            # 礼物结构随版本变化：从重复礼物字段里探测 gift_name(10) / name(1)
            for gf, gw, gv in _pb_fields(_pb_bytes(pf, 15)):
                if isinstance(gv, bytes) and gf in (10, 12, 14):
                    cand = _pb_text(_pb_fields(gv), 1)
                    if cand:
                        gift_name = cand
            if not gift_name and gift_id:
                gift_name = '礼物'
            if gift_name:
                item['text'] = '送出了'
                item['giftName'] = gift_name
            else:
                continue
        else:
            continue
        if item['kind'] == 'chat' and not item['text']:
            continue
        if item['id']:
            messages.append(item)
    return {'messages': messages, 'cursor': cursor, 'internal_ext': internal_ext}


def _fetch_live_im(room_id, user_unique_id='', cursor='', internal_ext=''):
    """请求直播真实弹幕接口（live.douyin.com/webcast/im/fetch，protobuf）。"""
    request_instance._refresh_cookies()
    params = {
        'resp_content_type': 'protobuf',
        'did_rule': '3',
        'device_id': '',
        'app_name': 'douyin_web',
        'endpoint': 'live_pc',
        'support_wrds': '1',
        'user_unique_id': user_unique_id or '7479740799304599055',
        'identity': 'audience',
        'need_persist_msg_count': '15',
        'insert_task_id': '',
        'live_reason': '',
        'room_id': room_id,
        'version_code': '180800',
        'last_rtt': '0',
        'live_id': '1',
        'aid': '6383',
        'fetch_rule': '1',
        'cursor': cursor,
        'internal_ext': internal_ext,
        'device_platform': 'web',
        'cookie_enabled': 'true',
        'screen_width': '2560',
        'screen_height': '1311',
        'browser_language': 'zh-CN',
        'browser_platform': 'Win32',
        'browser_name': 'Mozilla',
        'browser_version': '5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0',
        'browser_online': 'true',
        'tz_name': 'Asia/Shanghai',
    }
    host = request_instance.LIVE_HOST
    url = f'{host}/webcast/im/fetch/'
    sign_params = dict(params)
    ab = request_instance.get_sign_pure(url, sign_params)
    if not ab:
        ab = request_instance.get_sign_bdms(url, sign_params)
    if not ab:
        return {'error': 'sign_failed'}, 500
    params['a_bogus'] = ab
    headers = request_instance.HEADERS.copy()
    headers['referer'] = 'https://live.douyin.com/'
    headers['origin'] = 'https://live.douyin.com'
    resp = request_instance.client.get(
        url, params=params, headers=headers, cookies=request_instance.COOKIES, timeout=20)
    if resp.status_code != 200 or not resp.content:
        return {
            'error': 'upstream_failed',
            'status': resp.status_code,
            'messages': [],
            'cursor': cursor,
            'internal_ext': internal_ext,
        }, 200
    data = _decode_live_im(resp.content)
    data['status_code'] = 0
    return data, 200


@api.route('/webcast/room/info_by_scene/')
def get_live_info_by_scene():
    """
    @desc: 通过房间id获取获取直播的推流
    @param: room_id
    @url: 实际访问路径: /aweme/v1/web/webcast/room/info_by_scene/ (通过蓝图前缀)
    """
    room_id = request.args.get('room_id')
    if not room_id:
        return {'error': 'Missing room_id parameter'}, 400
    url = '/webcast/room/info_by_scene/'
    params = {
        'room_id': room_id,
        'live_id': '1',
        'scene': 'aweme_video_feed_pc',
        'region': 'cn'
    }
    return make_response(request_instance.getJSON(url, params, live=1))


@api.route('/webcast/feed/')
def get_live_feed():
    """
    @desc: 直播频道 / 更多直播 feed
    @url: 实际访问路径: /aweme/v1/web/webcast/feed/ (通过蓝图前缀)
    """
    source_key = request.args.get('source_key') or 'web_homepage_hot_web_live_card'
    params = {
        'app_name': 'douyin_web',
        'live_id': '1',
        'device_platform': 'web',
        'language': 'zh-CN',
        'enter_from': 'link_share',
        'channel': 'channel_pc_web',
        'request_tag_from': 'web',
        'need_map': '1',
        'liveid': '1',
        'is_draw': '1',
        'inner_from_drawer': '0',
        'custom_count': request.args.get('custom_count', '50'),
        'action': request.args.get('action', 'load_more'),
        'action_type': request.args.get('action_type', 'loadmore'),
        'enter_source': source_key,
        'source_key': source_key,
        'is_ssr': 'true',
        'maxtime': request.args.get('maxtime', '0'),
    }
    for key in ('offset', 'category', 'web_rid'):
        if request.args.get(key) is not None:
            params[key] = request.args.get(key)
    return make_response(request_instance.getJSON('/webcast/feed/', params, live=1))


@api.route('/webcast/web/partition/detail/room/v2/')
def get_live_partition_room_list():
    """
    @desc: 直播频道分类页房间列表（真实页面 /categorynew/4_101~108 使用）
    @param: partition 分类号（101 聊天/102 音乐/103 游戏/104 二次元/105 舞蹈/106 文化/107 生活/108 运动）
    @param: offset 已加载数量，count 默认 15
    """
    partition = request.args.get('partition', '101')
    params = {
        'app_name': 'douyin_web',
        'live_id': '1',
        'device_platform': 'web',
        'language': 'zh-CN',
        'count': request.args.get('count', '15'),
        'offset': request.args.get('offset', '0'),
        'partition': partition,
        'partition_type': request.args.get('partition_type', '4'),
        'req_from': request.args.get('req_from', '2'),
    }
    for key in ('enter_from', 'source', 'need_map', 'web_rid', 'sec_user_id'):
        if request.args.get(key) is not None:
            params[key] = request.args.get(key)
    return make_response(request_instance.getJSON('/webcast/web/partition/detail/room/v2/', params, live=1))


@api.route('/webcast/room/web/enter/')
def enter_live_room():
    """
    @desc: 进入直播间，返回房间详情、主播信息与推拉流地址
    @param: room_id_str / web_rid
    """
    room_id_str = request.args.get('room_id_str') or request.args.get('room_id') or ''
    web_rid = request.args.get('web_rid') or ''
    if not room_id_str and not web_rid:
        return {'error': 'Missing room_id_str or web_rid parameter'}, 400
    params = {
        'app_name': 'douyin_web',
        'live_id': '1',
        'device_platform': 'web',
        'language': 'zh-CN',
        'enter_from': 'link_share',
        'web_rid': web_rid,
        'room_id_str': room_id_str,
        'enter_source': request.args.get('enter_source', ''),
        'is_need_double_stream': 'false',
        'insert_task_id': '',
        'live_reason': '',
    }
    return make_response(request_instance.getJSON('/webcast/room/web/enter/', params, live=1))


@api.route('/webcast/gift/list/')
def get_live_gift_list():
    """@desc: 直播间礼物列表"""
    room_id = request.args.get('room_id', '')
    sec_anchor_id = request.args.get('sec_anchor_id', '')
    params = {
        'app_name': 'douyin_web',
        'live_id': '1',
        'device_platform': 'web',
        'language': 'zh-CN',
        'enter_from': 'link_share',
        'device_id': request.args.get('device_id', ''),
        'webcast_sdk_version': '2450',
        'room_id': room_id,
        'to_room_id': room_id,
        'sec_anchor_id': sec_anchor_id,
        'sec_to_user_id': sec_anchor_id,
        'gift_scene': '1',
        'to_episode_id': '0',
        'fetch_giftlist_from': '3',
    }
    return make_response(request_instance.getJSON('/webcast/gift/list/', params, live=1))


@api.route('/webcast/room/interaction/info/')
def get_live_interaction_info():
    """@desc: 直播间互动配置（点赞图标、表情等）"""
    room_id = request.args.get('room_id', '')
    params = {
        'app_name': 'douyin_web',
        'live_id': '1',
        'device_platform': 'web',
        'language': 'zh-CN',
        'enter_from': 'link_share',
        'room_id': room_id,
        'scene': '10',
    }
    return make_response(request_instance.getJSON('/webcast/room/interaction/info/', params, live=1))


@api.route('/webcast/ranklist/audience/')
def get_live_audience_rank():
    """@desc: 直播间在线观众榜"""
    room_id = request.args.get('room_id', '')
    params = {
        'app_name': 'douyin_web',
        'live_id': '1',
        'device_platform': 'web',
        'language': 'zh-CN',
        'enter_from': 'link_share',
        'webcast_sdk_version': '2450',
        'room_id': room_id,
        'anchor_id': request.args.get('anchor_id', ''),
        'sec_anchor_id': request.args.get('sec_anchor_id', ''),
        'ignoreToast': request.args.get('ignore_toast', 'true'),
        'rank_type': request.args.get('rank_type', '30'),
    }
    return make_response(request_instance.getJSON('/webcast/ranklist/audience/', params, live=1))


@api.route('/webcast/ranklist/hour_entrance/')
def get_live_rank_entrance():
    """@desc: 直播间榜单入口信息"""
    params = {
        'app_name': 'douyin_web',
        'live_id': '1',
        'device_platform': 'web',
        'language': 'zh-CN',
        'enter_from': 'link_share',
    }
    return make_response(request_instance.getJSON('/webcast/ranklist/hour_entrance/', params, live=1))


@api.route('/webcast/im/fetch/')
def fetch_live_im_messages():
    """@desc: 直播间实时弹幕/聊天消息（protobuf 转 JSON）
    @param: room_id / cursor / internal_ext / user_unique_id
    """
    room_id = request.args.get('room_id', '')
    if not room_id:
        return {'error': 'Missing room_id parameter', 'messages': []}, 400
    result, code = _fetch_live_im(
        room_id,
        request.args.get('user_unique_id', ''),
        request.args.get('cursor', ''),
        request.args.get('internal_ext', ''),
    )
    return make_response((result, code))


