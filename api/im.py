# -*- encoding: utf-8 -*-
"""
抖音网页版私信（IM）接口。

会话列表与建会没有公开的 JSON 接口，网页端通过 imapi.douyin.com 的 protobuf
接口通信：
- 会话列表: POST /v1/message/get_message_by_init (cmd 2043)
- 单聊建会: POST /v2/conversation/create (cmd 609)
联系人列表复用网页端「关注列表」接口；用户昵称/头像用 /aweme/v1/web/im/user/info/ 补齐。
"""
import json
import re
import time
import uuid

from flask import request

from utils.request import Request
from . import api

request_instance: Request = Request()

IM_HOST = 'https://imapi.douyin.com'
INIT_MESSAGE_URL = f'{IM_HOST}/v1/message/get_message_by_init'
HISTORY_MESSAGE_URL = f'{IM_HOST}/v1/message/get_by_conversation'
SEND_MESSAGE_URL = f'{IM_HOST}/v1/message/send'
CREATE_CONVERSATION_URL = f'{IM_HOST}/v2/conversation/create'
LOGIN_COOKIE_KEYS = ('sessionid', 'sessionid_ss', 'sid_tt', 'sid_guard')


# ─────────────────────────── protobuf 编解码 ───────────────────────────

def _pb_varint(n: int) -> bytes:
    n = int(n)
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _pb_tag(field: int, wire_type: int) -> bytes:
    return _pb_varint((field << 3) | wire_type)


def _pb_v(field: int, n: int) -> bytes:
    return _pb_tag(field, 0) + _pb_varint(n)


def _pb_ld(field: int, data: bytes) -> bytes:
    if isinstance(data, str):
        data = data.encode('utf-8')
    return _pb_tag(field, 2) + _pb_varint(len(data)) + data


def _pb_read_varint(data: bytes, pos: int):
    shift = result = 0
    while True:
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7


def _pb_fields(data: bytes) -> dict:
    """按 protobuf wire type 解析顶层字段，返回 {field: [value, ...]}。"""
    out = {}
    pos = 0
    end = len(data)
    while pos < end:
        try:
            tag, pos = _pb_read_varint(data, pos)
        except IndexError:
            break
        field, wire = tag >> 3, tag & 7
        if field == 0:
            break
        try:
            if wire == 0:
                value, pos = _pb_read_varint(data, pos)
            elif wire == 1:
                value, pos = data[pos:pos + 8], pos + 8
            elif wire == 5:
                value, pos = data[pos:pos + 4], pos + 4
            elif wire == 2:
                length, pos = _pb_read_varint(data, pos)
                value, pos = data[pos:pos + length], pos + length
            else:
                break
        except IndexError:
            break
        if wire == 2 and pos > end:
            break
        out.setdefault(field, []).append(value)
    return out


def _pb_first(fields: dict, key: int, default=None):
    values = fields.get(key)
    return values[0] if values else default


def _pb_str(value) -> str:
    if isinstance(value, bytes):
        try:
            return value.decode('utf-8')
        except UnicodeDecodeError:
            return ''
    return '' if value is None else str(value)


def _pb_int(value, default=0) -> int:
    return value if isinstance(value, int) else default


def _build_envelope(cmd: int, body: bytes, inbox_type: int = 1) -> bytes:
    """构造抖音网页端 IM 请求信封。"""
    ua = request_instance.HEADERS.get('User-Agent', '')
    headers = {
        'session_aid': '6383',
        'session_did': '0',
        'app_name': 'douyin_pc',
        'priority_region': 'cn',
        'user_agent': ua,
        'cookie_enabled': 'true',
        'browser_language': 'zh-CN',
        'browser_platform': 'Win32',
        'browser_name': 'Mozilla',
        'browser_version': ua[len('Mozilla/'):] if ua.startswith('Mozilla/') else ua,
        'browser_online': 'true',
        'screen_width': str(request_instance.COOKIES.get('dy_swidth', '2560')),
        'screen_height': str(request_instance.COOKIES.get('dy_sheight', '1440')),
        'referer': 'https://www.douyin.com/',
        'timezone_name': 'Asia/Shanghai',
        'deviceId': '0',
        'is-retry': '0',
    }
    header_map = b''.join(
        _pb_ld(15, _pb_ld(1, key) + _pb_ld(2, value))
        for key, value in headers.items()
    )
    return (
        _pb_v(1, cmd)
        + _pb_v(2, 10000)
        + _pb_ld(3, b'0.1.8')
        + _pb_ld(4, b'')
        + _pb_v(5, 3)
        + _pb_v(6, inbox_type)
        + _pb_ld(7, b'0d50935:feat/pc-im-group')
        + _pb_ld(8, body)
        + _pb_ld(9, b'0')
        + _pb_ld(11, b'douyin_pc')
        + _pb_ld(14, b'360000')
        + header_map
        + _pb_v(18, 1)
        + _pb_ld(21, b'douyin_web')
        + _pb_ld(22, b'web_sdk')
    )


def _is_logged_in() -> bool:
    cookies = getattr(request_instance, 'COOKIES', {}) or {}
    return any(cookies.get(key) for key in LOGIN_COOKIE_KEYS)


def _not_login_response():
    return {'status_code': 8, 'status_msg': '请先登录'}


def _im_post_bytes(url: str, payload: bytes):
    """发送 imapi protobuf 请求，返回 (content_bytes, status_code)。"""
    request_instance._refresh_cookies()
    headers = {
        'Content-Type': 'application/x-protobuf',
        'Accept': 'application/x-protobuf',
        'Referer': 'https://www.douyin.com/',
        'Origin': 'https://www.douyin.com',
        'User-Agent': request_instance.HEADERS.get('User-Agent', ''),
    }
    response = request_instance.client.post(
        url,
        headers=headers,
        cookies=request_instance.COOKIES,
        content=payload,
        timeout=20.0,
    )
    return response.content or b'', response.status_code


def _im_get_json(uri: str, params: dict, data: dict = None):
    """统一的 JSON 请求入口，便于测试 mock 且避免直接依赖 Request 内部属性。"""
    return request_instance.getJSON(uri, params, data=data)


# ─────────────────────────── 会话列表解析 ───────────────────────────

def _peer_uid_from_conv_id(conv_id: str, self_uid: str) -> str:
    parts = conv_id.split(':')
    if len(parts) < 4 or parts[1] != '1':
        return ''
    uid_a, uid_b = parts[2], parts[3]
    if not self_uid:
        return uid_a
    if uid_a == self_uid:
        return uid_b
    if uid_b == self_uid:
        return uid_a
    return uid_a


def _msg_ext(msg_fields: dict) -> dict:
    out = {}
    for entry in msg_fields.get(9, []):
        if not isinstance(entry, bytes):
            continue
        kv = _pb_fields(entry)
        key = _pb_str(_pb_first(kv, 1, b''))
        if key:
            out[key] = _pb_str(_pb_first(kv, 2, b''))
    return out


def _message_create_time(msg_fields: dict) -> int:
    ext = _msg_ext(msg_fields)
    for key in ('s:server_message_create_time', 'a:im_client_send_msg_time'):
        raw = ext.get(key)
        if raw:
            try:
                ts = int(float(raw))
                return ts // 1000 if ts > 10_000_000_000 else ts
            except (TypeError, ValueError):
                pass
    field10 = _pb_int(_pb_first(msg_fields, 10))
    if field10 > 0:
        return field10 // 1000 if field10 > 10_000_000_000 else field10
    field13 = _pb_int(_pb_first(msg_fields, 13))
    if field13 > 0:
        return field13 // 1_000_000 if field13 > 10_000_000_000_000 else field13
    field5 = _pb_int(_pb_first(msg_fields, 5))
    if field5 > 1_000_000_000_000_000:
        return field5 // 1_000_000
    return 0


_NON_TEXT_LABELS = {
    5: '[表情]',
    8: '分享[视频]',
    17: '[语音]',
    27: '[图片]',
    39: '[转账]',
    77: '分享[视频]',
}

_INVISIBLE_NAME_RE = re.compile(
    r'[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]'
)


def _clean_display_text(text: str) -> str:
    """折叠换行和连续空白，去掉首尾空白，避免预览出现空行/异常缩进。"""
    return re.sub(r'\s+', ' ', str(text or '')).strip()


def _clean_nickname(name: str) -> str:
    """去掉抖音昵称里可能夹带的不可见字符（如自聊会话的 tag 字符）。"""
    return _INVISIBLE_NAME_RE.sub('', str(name or '')).strip()


def _first_url(value) -> str:
    if isinstance(value, dict):
        urls = value.get('url_list') or []
        if isinstance(urls, list) and urls and isinstance(urls[0], str):
            return urls[0]
    return ''


def _is_temp_conversation(msg_type: int, msg_fields: dict, content: bytes) -> bool:
    """临时会话（对方回复/关注前只能发一条文字）在网页端不会出现在消息列表。"""
    if msg_type != 1:
        return False
    ext = _msg_ext(msg_fields)
    if 'aweme_im_script_private_chat_temp_con' in (ext.get('a:biz') or ''):
        return True
    raw = _pb_str(content)
    return ('只能发送一条文字消息' in raw) or ('对方回复或关注你之前' in raw)


def _preview_text(content: bytes, msg_type: int) -> str:
    raw = _pb_str(content).strip()
    obj = None
    if raw.startswith('{') or raw.startswith('['):
        try:
            obj = json.loads(raw)
        except Exception:
            obj = None
    if msg_type == 8:
        return '分享[视频]'
    if isinstance(obj, dict):
        for key in ('text', 'tips', 'push_detail', 'description', 'title', 'content'):
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                cleaned = _clean_display_text(value.replace('{{0}}', ''))
                if cleaned:
                    return cleaned[:120]
        if msg_type in _NON_TEXT_LABELS:
            return _NON_TEXT_LABELS[msg_type]
        for key in ('share_info', 'video', 'aweme_detail'):
            if isinstance(obj.get(key), dict):
                title = obj[key].get('title') or obj[key].get('desc')
                if title:
                    return f'分享[{_clean_display_text(title)}]'[:120]
        if msg_type == 7 and raw and obj.get('text') is None:
            return _clean_display_text(raw)[:120]
    elif isinstance(obj, list):
        texts = [x for x in obj if isinstance(x, str) and x.strip()]
        if texts:
            return _clean_display_text(''.join(texts))[:120]
    if raw and not raw.startswith('{'):
        return _clean_display_text(raw)[:120]
    label = _NON_TEXT_LABELS.get(msg_type)
    if label:
        return label
    return '[消息]'


def _participant_sec_uid(core_fields: dict, peer_uid: str, msg_fields: dict) -> str:
    # core.6 是参与者容器，里面 field 1 才是 repeated 参与者 {1: uid, 5: sec_uid}
    for raw in core_fields.get(6, []):
        if not isinstance(raw, bytes):
            continue
        for part_raw in _pb_fields(raw).get(1, []):
            if not isinstance(part_raw, bytes):
                continue
            part = _pb_fields(part_raw)
            uid = _pb_str(_pb_first(part, 1, b''))
            if uid == peer_uid:
                sec = _pb_str(_pb_first(part, 5, b''))
                if sec:
                    return sec
    sender_uid = _pb_str(_pb_first(msg_fields, 7, b''))
    if sender_uid == peer_uid:
        return _pb_str(_pb_first(msg_fields, 14, b''))
    return ''


def _parse_conversations(raw: bytes) -> dict:
    if not raw:
        return {'self_uid': '', 'list': []}
    env = _pb_fields(raw)
    self_uid = _pb_str(_pb_first(env, 13, b''))
    body_raw = _pb_first(env, 6)
    if not isinstance(body_raw, bytes):
        return {'self_uid': self_uid, 'list': []}
    body = _pb_fields(body_raw)
    inner_raw = _pb_first(body, 2043)
    if not isinstance(inner_raw, bytes):
        return {'self_uid': self_uid, 'list': []}
    inner = _pb_fields(inner_raw)
    out = []
    for wrapper_raw in inner.get(1, []):
        if not isinstance(wrapper_raw, bytes):
            continue
        wrapper = _pb_fields(wrapper_raw)
        core_raw = _pb_first(wrapper, 1)
        core = _pb_fields(core_raw) if isinstance(core_raw, bytes) else {}
        conv_id = _pb_str(_pb_first(core, 1, b''))
        if not conv_id:
            continue
        conv_type = _pb_int(_pb_first(core, 3))
        if conv_type != 1:
            continue
        peer_uid = _peer_uid_from_conv_id(conv_id, self_uid)
        if not peer_uid:
            continue
        msg_raw = _pb_first(wrapper, 2)
        msg = _pb_fields(msg_raw) if isinstance(msg_raw, bytes) else {}
        content = _pb_first(msg, 8, b'')
        content = content if isinstance(content, bytes) else b''
        msg_type = _pb_int(_pb_first(msg, 6))
        if _is_temp_conversation(msg_type, msg, content):
            continue
        out.append({
            'conversation_id': conv_id,
            'conversation_short_id': _pb_str(_pb_first(core, 2, b'')),
            'conversation_type': conv_type,
            'peer_uid': peer_uid,
            'peer_sec_uid': _participant_sec_uid(core, peer_uid, msg),
            'ticket': _pb_str(_pb_first(core, 4, b'')),
            'last_message': _preview_text(content, msg_type),
            'last_msg_type': msg_type,
            'last_sender_uid': _pb_str(_pb_first(msg, 7, b'')),
            'last_time': _message_create_time(msg),
        })
    out.sort(key=lambda item: item['last_time'], reverse=True)
    return {'self_uid': self_uid, 'list': out}


def _hydrate_users(conversations: list) -> dict:
    """按 sec_uid 批量拉取 IM 用户昵称和头像，返回 {sec_uid: user}。"""
    sec_uids = list(dict.fromkeys(
        item['peer_sec_uid'] for item in conversations if item.get('peer_sec_uid')
    ))
    users = {}
    for start in range(0, len(sec_uids), 50):
        chunk = sec_uids[start:start + 50]
        try:
            res, _ = _im_get_json(
                '/aweme/v1/web/im/user/info/',
                {},
                data={'sec_user_ids': json.dumps(chunk)},
            )
        except Exception:
            continue
        for user in (res or {}).get('data') or []:
            sec = user.get('sec_uid') or ''
            if not sec:
                continue
            avatar = ''
            for avatar_key in ('avatar_thumb', 'avatar_small', 'avatar_medium'):
                info = user.get(avatar_key) or {}
                urls = info.get('url_list') or []
                if urls:
                    avatar = urls[0]
                    break
            users[sec] = {
                'uid': str(user.get('uid') or ''),
                'sec_uid': sec,
                'nickname': user.get('nickname') or '',
                'remark_name': user.get('remark_name') or '',
                'avatar': avatar,
                'unique_id': user.get('unique_id') or '',
                'short_id': user.get('short_id') or '',
            }
    return users


def query_im_conversations(count: int = 50, cursor: int = None, hydrate: bool = True) -> dict:
    """查询会话列表，供 HTTP 接口与 WebSocket 推送轮询复用。"""
    if not _is_logged_in():
        return {**_not_login_response(), 'conversations': []}
    if cursor is None:
        cursor = int(time.time() * 1_000_000)

    body = _pb_v(1, max(1, cursor)) + _pb_v(2, 1) + _pb_v(4, 1)
    payload = _build_envelope(2043, _pb_ld(2043, body), inbox_type=1)
    try:
        raw, http_code = _im_post_bytes(INIT_MESSAGE_URL, payload)
    except Exception as e:
        return {'status_code': -1, 'status_msg': f'会话列表请求失败: {e}', 'conversations': []}
    if http_code != 200:
        return {'status_code': http_code, 'status_msg': '会话列表请求失败', 'conversations': []}

    parsed = _parse_conversations(raw)
    conversations = parsed['list']
    hydrated = _hydrate_users(conversations) if hydrate else {}
    result = []
    for item in conversations[:count]:
        user = hydrated.get(item.get('peer_sec_uid') or '', {})
        is_self = bool(parsed['self_uid'] and item.get('peer_uid') == parsed['self_uid'])
        if is_self:
            display_name = ''
        else:
            remark = _clean_nickname(user.get('remark_name') or '')
            raw_nick = _clean_nickname(user.get('nickname') or '')
            display_name = remark or raw_nick
            if hydrate and not display_name:
                display_name = f"用户{item['peer_uid'][-4:]}"
        result.append({
            **item,
            'nickname': display_name,
            'avatar': user.get('avatar') or '',
            'unique_id': user.get('unique_id') or '',
            'short_id': user.get('short_id') or '',
            'is_self': is_self,
            'unread_count': 0,
        })
    return {
        'status_code': 0,
        'status_msg': '',
        'self_uid': parsed['self_uid'],
        'conversations': result,
        'has_more': len(conversations) > len(result),
    }


@api.route('/im/conversations/')
def get_im_conversations():
    if not _is_logged_in():
        return {**_not_login_response(), 'conversations': []}
    try:
        count = int(request.args.get('count', 50))
    except (TypeError, ValueError):
        count = 50
    count = max(1, min(count, 100))
    cursor_us = request.args.get('cursor_us')
    try:
        cursor = int(cursor_us) if cursor_us else int(time.time() * 1_000_000)
    except (TypeError, ValueError):
        cursor = int(time.time() * 1_000_000)
    return query_im_conversations(count=count, cursor=cursor, hydrate=True)


# ─────────────────────────── 会话历史消息 ───────────────────────────

_DISPLAY_MSG_TYPES = {5, 7, 8, 17, 27, 39, 77}


def _share_card(obj) -> dict:
    if not isinstance(obj, dict):
        return {}
    title = _clean_display_text(
        obj.get('content_title') or obj.get('title') or obj.get('desc') or ''
    )
    author = _clean_display_text(obj.get('content_name') or '')
    cover = (
        _first_url(obj.get('cover_url'))
        or _first_url(obj.get('cover_url_v2'))
        or _first_url(obj.get('content_thumb'))
    )
    return {
        'item_id': str(obj.get('itemId') or obj.get('aweme_id') or ''),
        'title': title,
        'author': author,
        'cover': cover,
        'avatar': _first_url(obj.get('content_thumb')),
        'author_sec_uid': str(obj.get('secUID') or obj.get('profile_sec_uid') or ''),
    }


def _parse_history_messages(raw: bytes) -> dict:
    """解析 /v1/message/get_by_conversation (cmd 301) 响应。"""
    if not raw:
        return {'self_uid': '', 'messages': [], 'next_cursor': '0', 'has_more': False}
    env = _pb_fields(raw)
    self_uid = _pb_str(_pb_first(env, 13, b''))
    body_raw = _pb_first(env, 6)
    if not isinstance(body_raw, bytes):
        return {'self_uid': self_uid, 'messages': [], 'next_cursor': '0', 'has_more': False}
    body = _pb_fields(body_raw)
    inner_raw = _pb_first(body, 301)
    if not isinstance(inner_raw, bytes):
        return {'self_uid': self_uid, 'messages': [], 'next_cursor': '0', 'has_more': False}
    inner = _pb_fields(inner_raw)

    messages = []
    for msg_raw in inner.get(1, []):
        if not isinstance(msg_raw, bytes):
            continue
        mf = _pb_fields(msg_raw)
        msg_type = _pb_int(_pb_first(mf, 6))
        if msg_type not in _DISPLAY_MSG_TYPES:
            continue
        content_raw = _pb_first(mf, 8, b'')
        content_raw = content_raw if isinstance(content_raw, bytes) else b''
        content = _pb_str(content_raw).strip()
        obj = None
        if content.startswith('{') or content.startswith('['):
            try:
                obj = json.loads(content)
            except Exception:
                obj = None
        card = {}
        image = ''
        if msg_type in (8, 77):
            card = _share_card(obj)
        elif msg_type in (5, 27) and isinstance(obj, dict):
            image = _first_url(obj.get('url')) or _first_url(obj.get('resource_url'))
        text = ''
        if not card:
            if image:
                text = _NON_TEXT_LABELS.get(msg_type, '[消息]')
            else:
                text = _preview_text(content_raw, msg_type)
        sender_uid = _pb_str(_pb_first(mf, 7, b''))
        created = _message_create_time(mf)
        index = _pb_int(_pb_first(mf, 4))
        messages.append({
            'message_id': _pb_str(_pb_first(mf, 3, b'')),
            'index': str(index),
            'seq': _pb_int(_pb_first(mf, 17)),
            'msg_type': msg_type,
            'sender_uid': sender_uid,
            'sender_sec_uid': _pb_str(_pb_first(mf, 14, b'')),
            'text': text,
            'content': content,
            'card': card,
            'image': image,
            'create_time': created,
            'is_self': bool(self_uid and sender_uid == self_uid),
        })

    next_cursor = _pb_int(_pb_first(inner, 2))
    if not next_cursor and messages:
        try:
            next_cursor = int(messages[0]['index'])
        except (TypeError, ValueError):
            next_cursor = 0
    return {
        'self_uid': self_uid,
        'messages': messages,
        'next_cursor': str(next_cursor or 0),
        'has_more': bool(_pb_int(_pb_first(inner, 3)) and messages),
    }


@api.route('/im/messages/')
def get_im_messages():
    if not _is_logged_in():
        return {**_not_login_response(), 'messages': []}
    conversation_id = (request.args.get('conversation_id') or '').strip()
    short_id_raw = (request.args.get('conversation_short_id') or '').strip()
    if not conversation_id or not short_id_raw.isdigit():
        return {'status_code': 400, 'status_msg': '参数 conversation_id / conversation_short_id 无效', 'messages': []}, 400
    try:
        conversation_type = int(request.args.get('conversation_type', 1))
    except (TypeError, ValueError):
        conversation_type = 1
    try:
        cursor = int(request.args.get('cursor') or 0)
    except (TypeError, ValueError):
        cursor = 0
    try:
        count = int(request.args.get('count') or 50)
    except (TypeError, ValueError):
        count = 50
    cursor = max(0, cursor)
    count = max(1, min(count, 100))

    body301 = (
        _pb_ld(1, conversation_id)
        + _pb_v(2, conversation_type)
        + _pb_v(3, int(short_id_raw))
        + _pb_v(4, 1)
        + _pb_v(5, cursor)
        + _pb_v(6, count)
    )
    payload = _build_envelope(301, _pb_ld(301, body301), inbox_type=1)
    try:
        raw, http_code = _im_post_bytes(HISTORY_MESSAGE_URL, payload)
    except Exception as e:
        return {'status_code': -1, 'status_msg': f'聊天记录请求失败: {e}', 'messages': []}
    if http_code != 200:
        return {'status_code': http_code, 'status_msg': '聊天记录请求失败', 'messages': []}

    parsed = _parse_history_messages(raw)
    return {
        'status_code': 0,
        'status_msg': '',
        'self_uid': parsed['self_uid'],
        'conversation_id': conversation_id,
        'messages': parsed['messages'],
        'next_cursor': parsed['next_cursor'],
        'has_more': parsed['has_more'],
    }


def _parse_send_result(raw: bytes, msg_type: int = 7) -> dict:
    if not raw:
        return {'ok': False, 'msg': '发送失败', 'error_code': -1}
    env = _pb_fields(raw)
    cmd = _pb_int(_pb_first(env, 1))
    err = _pb_int(_pb_first(env, 3))
    status = _pb_str(_pb_first(env, 4, b''))
    ok = cmd == 100 and err == 0 and status == 'OK'
    return {'ok': ok, 'msg': 'OK' if ok else (status or '发送失败'), 'error_code': err}


@api.route('/im/message/send/', methods=['POST'])
def send_im_message():
    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    conversation_id = str(payload.get('conversation_id') or '').strip()
    short_id_raw = str(payload.get('conversation_short_id') or '').strip()
    ticket = str(payload.get('ticket') or '').strip()
    text = str(payload.get('text') or payload.get('content') or '').strip()
    try:
        conversation_type = int(payload.get('conversation_type') or 1)
    except (TypeError, ValueError):
        conversation_type = 1
    if not conversation_id or not short_id_raw.isdigit():
        return {'status_code': 400, 'status_msg': '参数 conversation_id / conversation_short_id 无效'}, 400
    if not text:
        return {'status_code': 400, 'status_msg': '消息内容不能为空'}, 400
    if len(text) > 1000:
        return {'status_code': 400, 'status_msg': '消息内容过长'}, 400
    if not _is_logged_in():
        return _not_login_response()

    client_msg_id = uuid.uuid4().hex
    stime_ms = int(time.time() * 1000)
    content = json.dumps({
        'mention_users': [],
        'aweType': 700,
        'richTextInfos': [],
        'text': text,
    }, ensure_ascii=False, separators=(',', ':'))

    def _ext(key: str, value: str) -> bytes:
        return _pb_ld(5, _pb_ld(1, key) + _pb_ld(2, value))

    body100 = (
        _pb_ld(1, conversation_id)
        + _pb_v(2, conversation_type)
        + _pb_v(3, int(short_id_raw))
        + _pb_ld(4, content)
        + _ext('s:client_message_id', client_msg_id)
        + _ext('s:stime', str(stime_ms))
        + _ext('s:mentioned_users', '')
        + _pb_v(6, 7)
        + _pb_ld(7, ticket)
        + _pb_ld(8, client_msg_id)
    )
    req = _build_envelope(100, _pb_ld(100, body100), inbox_type=1)
    try:
        raw, http_code = _im_post_bytes(SEND_MESSAGE_URL, req)
    except Exception as e:
        return {'status_code': -1, 'status_msg': f'消息发送失败: {e}'}
    if http_code != 200:
        return {'status_code': http_code, 'status_msg': '消息发送失败'}
    result = _parse_send_result(raw)
    if not result['ok']:
        return {'status_code': result['error_code'] or 1, 'status_msg': result['msg']}
    return {
        'status_code': 0,
        'status_msg': 'OK',
        'message': {
            'message_id': client_msg_id,
            'index': '',
            'seq': 0,
            'msg_type': 7,
            'sender_uid': '',
            'sender_sec_uid': '',
            'text': _clean_display_text(text),
            'content': content,
            'card': {},
            'image': '',
            'create_time': stime_ms // 1000,
            'is_self': True,
        },
    }


# ─────────────────────────── 联系人（关注列表） ───────────────────────────

def _get_self_profile():
    """获取当前账号 uid / sec_uid，按登录 Cookie 做简单缓存。"""
    sig = '|'.join(
        str((getattr(request_instance, 'COOKIES', {}) or {}).get(k, ''))
        for k in LOGIN_COOKIE_KEYS
    )
    cached = getattr(request_instance, '_im_self_profile', None)
    if cached and cached.get('sig') == sig:
        return cached
    res, _ = _im_get_json('/aweme/v1/web/user/profile/self/', {})
    user = (res or {}).get('user') or {}
    profile = {
        'sig': sig,
        'uid': str(user.get('uid') or ''),
        'sec_uid': user.get('sec_uid') or '',
    }
    try:
        request_instance._im_self_profile = profile
    except Exception:
        pass
    return profile


def _user_avatar(user: dict) -> str:
    for key in ('avatar_thumb', 'avatar_small', 'avatar_medium', 'avatar_larger'):
        info = user.get(key) or {}
        urls = info.get('url_list') or []
        if urls:
            return urls[0]
    return ''


@api.route('/im/contacts/')
def get_im_contacts():
    """发起群聊可选联系人（当前账号关注列表，支持按昵称/抖音号搜索）。"""
    if not _is_logged_in():
        return {**_not_login_response(), 'users': []}
    try:
        count = int(request.args.get('count', 50))
    except (TypeError, ValueError):
        count = 50
    count = max(1, min(count, 100))
    keyword = (request.args.get('keyword') or '').strip().lower()

    profile = _get_self_profile()
    if not profile.get('sec_uid'):
        return {'status_code': -1, 'status_msg': '获取当前账号信息失败', 'users': []}
    params = {
        'sec_user_id': profile['sec_uid'],
        'count': count,
        'max_time': request.args.get('max_time', '0'),
        'min_time': request.args.get('min_time', '0'),
    }
    try:
        res, _ = _im_get_json('/aweme/v1/web/user/following/list/', params)
    except Exception as e:
        return {'status_code': -1, 'status_msg': f'联系人请求失败: {e}', 'users': []}
    if not isinstance(res, dict):
        return {'status_code': -1, 'status_msg': '联系人请求失败', 'users': []}
    if res.get('status_code') not in (0, None):
        return {
            'status_code': res.get('status_code'),
            'status_msg': res.get('status_msg') or '联系人请求失败',
            'users': [],
        }

    users = []
    for user in res.get('followings') or []:
        item = {
            'uid': str(user.get('uid') or ''),
            'sec_uid': user.get('sec_uid') or '',
            'nickname': user.get('nickname') or '',
            'avatar': _user_avatar(user),
            'unique_id': user.get('unique_id') or '',
            'short_id': str(user.get('short_id') or ''),
            'follow_status': user.get('follow_status', 0),
            'follower_status': user.get('follower_status', 0),
        }
        if keyword:
            haystack = ' '.join([item['nickname'], item['unique_id'], item['short_id']]).lower()
            if keyword not in haystack:
                continue
        users.append(item)
    return {
        'status_code': 0,
        'status_msg': '',
        'users': users[:count],
        'has_more': bool(res.get('has_more')),
        'max_time': res.get('max_time', 0),
    }


# ─────────────────────────── 单聊建会 ───────────────────────────

def _parse_create_result(raw: bytes) -> dict:
    env = _pb_fields(raw)
    msg = _pb_str(_pb_first(env, 4, b''))
    cmd = _pb_int(_pb_first(env, 1))
    err_code = _pb_int(_pb_first(env, 3))
    body_raw = _pb_first(env, 6)
    body609 = {}
    if isinstance(body_raw, bytes):
        body = _pb_fields(body_raw)
        b609_raw = _pb_first(body, 609)
        if isinstance(b609_raw, bytes):
            body609 = _pb_fields(b609_raw)
    core_raw = _pb_first(body609, 1)
    core = _pb_fields(core_raw) if isinstance(core_raw, bytes) else {}
    conversation = {
        'conversation_id': _pb_str(_pb_first(core, 1, b'')),
        'conversation_short_id': _pb_str(_pb_first(core, 2, b'')),
        'conversation_type': _pb_int(_pb_first(core, 3)),
        'ticket': _pb_str(_pb_first(core, 4, b'')),
    }
    check_code = _pb_int(_pb_first(body609, 2))
    check_msg = _pb_str(_pb_first(body609, 3, b''))
    body_status = _pb_int(_pb_first(body609, 5))
    ok = (
        cmd == 609
        and msg == 'OK'
        and err_code == 0
        and check_code == 0
        and body_status == 0
        and bool(conversation['conversation_id'])
    )
    return {
        'ok': ok,
        'msg': 'OK' if ok else (check_msg or msg or '发起群聊失败'),
        'error_code': err_code or check_code or body_status,
        'conversation': conversation if conversation['conversation_id'] else {},
    }


@api.route('/im/conversation/create/', methods=['POST'])
def create_im_conversation():
    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    target_uid = str(
        payload.get('to_user_id') or payload.get('target_uid') or payload.get('uid') or ''
    ).strip()
    if not target_uid.isdigit() or int(target_uid) <= 0:
        return {'status_code': 400, 'status_msg': '参数 to_user_id 无效'}, 400
    if not _is_logged_in():
        return _not_login_response()
    profile = _get_self_profile()
    self_uid = profile.get('uid') or ''
    if not self_uid:
        return {'status_code': -1, 'status_msg': '获取当前账号信息失败'}
    if target_uid == self_uid:
        return {'status_code': 400, 'status_msg': '不能和自己发起会话'}, 400

    body609 = (
        _pb_v(1, 1)
        + _pb_v(2, int(target_uid))
        + _pb_v(2, int(self_uid))
    )
    # 建会请求 inbox_type 必须为 0，否则会返回 code=4 INVALID_REQUEST
    request_bytes = _build_envelope(
        609, _pb_ld(609, body609), inbox_type=0
    )
    try:
        raw, http_code = _im_post_bytes(CREATE_CONVERSATION_URL, request_bytes)
    except Exception as e:
        return {'status_code': -1, 'status_msg': f'发起群聊失败: {e}'}
    if http_code != 200:
        return {'status_code': http_code, 'status_msg': '发起群聊失败'}
    result = _parse_create_result(raw)
    if not result['ok']:
        return {
            'status_code': result['error_code'] or 1,
            'status_msg': result['msg'],
            'conversation': result['conversation'],
        }
    return {
        'status_code': 0,
        'status_msg': 'OK',
        'conversation': result['conversation'],
    }