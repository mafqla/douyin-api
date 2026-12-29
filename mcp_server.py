# -*- coding: utf-8 -*-
"""douyin-api 的轻量 MCP stdio 服务（零第三方依赖）。

供其他项目通过 MCP 调用本地 douyin-api HTTP 服务（默认 http://127.0.0.1:3010）。
用法：
  DOUYIN_API_BASE=http://127.0.0.1:3010 python mcp_server.py

支持 MCP JSON-RPC：initialize / tools/list / tools/call / ping。
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

SERVER_NAME = 'douyin-api'
SERVER_VERSION = '1.0.0'
DEFAULT_BASE = 'http://127.0.0.1:3010'
API_PREFIX = '/aweme/v1/web'


def _base_url():
    return os.environ.get('DOUYIN_API_BASE', DEFAULT_BASE).rstrip('/')


def _clean_params(params):
    out = {}
    for key, value in (params or {}).items():
        if value is None:
            continue
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        out[str(key)] = str(value)
    return out


def _http_get(url):
    req = urllib.request.Request(
        url,
        headers={'Accept': 'application/json', 'User-Agent': 'douyin-api-mcp/1.0'},
    )
    timeout = float(os.environ.get('DOUYIN_API_TIMEOUT', '120'))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode('utf-8', errors='replace'), False
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', errors='replace')
        return body, True
    except Exception as e:
        return f'douyin-api 请求失败: {e}', True


def _format_result(body, http_error=False):
    try:
        data = json.loads(body) if body else {}
        text = json.dumps(data, ensure_ascii=False, indent=2)
        is_error = http_error
        if isinstance(data, dict) and data.get('status_code') not in (0, None):
            is_error = True
        return text, is_error
    except Exception:
        return body or '', http_error


def api_get(path, params=None):
    """GET 调用 douyin-api；path 自动补 /aweme/v1/web 前缀。"""
    path = str(path or '').strip()
    if not path.startswith('/'):
        path = '/' + path
    if path.startswith(API_PREFIX):
        path = path[len(API_PREFIX):] or '/'
    query = urllib.parse.urlencode(_clean_params(params))
    url = f'{_base_url()}{API_PREFIX}{path}'
    if query:
        url += '?' + query
    return _http_get(url)


def health_get():
    return _http_get(_base_url() + '/')


# ---- MCP tool definitions ----

def _tool(name, description, properties=None, required=None):
    return {
        'name': name,
        'description': description,
        'inputSchema': {
            'type': 'object',
            'properties': properties or {},
            'required': required or [],
        },
    }


def _str(desc, default=None):
    schema = {'type': 'string', 'description': desc}
    if default is not None:
        schema['default'] = default
    return schema


def _int(desc, default=None):
    schema = {'type': 'integer', 'description': desc}
    if default is not None:
        schema['default'] = default
    return schema


TOOLS = [
    _tool('douyin_health', '检查 douyin-api 服务是否可访问。'),
    _tool('douyin_video_detail', '获取抖音视频详情。', {
        'aweme_id': _str('视频 ID（必填）'),
    }, ['aweme_id']),
    _tool('douyin_user_profile', '获取用户主页信息。', {
        'sec_user_id': _str('用户 sec_user_id（必填）'),
    }, ['sec_user_id']),
    _tool('douyin_user_posts', '获取用户发布的作品列表。', {
        'sec_user_id': _str('用户 sec_user_id（必填）'),
        'count': _int('数量，默认 20', 20),
        'max_cursor': _str('翻页游标，首次 0', '0'),
    }, ['sec_user_id']),
    _tool('douyin_search', '综合搜索抖音内容。', {
        'keyword': _str('搜索关键词（必填）'),
        'offset': _int('偏移量，默认 0', 0),
        'count': _int('数量，默认 10', 10),
    }, ['keyword']),
    _tool('douyin_comments', '获取视频评论列表。', {
        'aweme_id': _str('视频 ID（必填）'),
        'cursor': _str('翻页游标，首次 0', '0'),
        'count': _int('数量，默认 20', 20),
    }, ['aweme_id']),
    _tool('douyin_hot_search', '获取抖音搜索框热搜榜。'),
    _tool('douyin_danmaku', '获取视频弹幕列表。', {
        'item_id': _str('视频 ID（必填，兼容 aweme_id）'),
        'cursor': _str('翻页游标，首次 0', '0'),
        'count': _int('数量，默认 20', 20),
    }, ['item_id']),
    _tool('douyin_notice_count', '获取通知未读数（评论/@、点赞、粉丝等分区）。'),
    _tool('douyin_notice_list', '获取当前登录账号的通知列表。', {
        'notice_group': _str('分组：all/recommend/fans/mentions/comments/diggs/danmaku 或数字分组，默认 all(960)', 'all'),
        'count': _int('每页数量，默认 10', 10),
        'min_time': _str('翻页下界，首次 0', '0'),
        'max_time': _str('翻页上界，首次 0', '0'),
        'is_mark_read': _str('是否标记已读：1 是（默认）/0 否', '1'),
    }),
    _tool('douyin_notice_detail', '获取单条通知详情。', {
        'notice_id_str': _str('通知 ID（必填，来自通知列表的 nid_str）'),
    }, ['notice_id_str']),
    _tool('douyin_notice_digg_list', '获取点赞通知下的点赞用户列表。', {
        'notice_id': _str('点赞通知 ID（必填）'),
        'count': _int('每页数量，默认 20', 20),
        'max_time': _str('翻页游标，首次 0', '0'),
        'min_time': _str('翻页游标，首次 0', '0'),
    }, ['notice_id']),
    _tool('douyin_get', '通用只读 GET 调用 douyin-api（未列出的其他接口可用）。', {
        'path': _str('接口路径，如 /aweme/detail/ 或 /aweme/v1/web/aweme/detail/（必填）'),
        'params': {
            'type': 'object',
            'description': '查询参数对象，例如 {"aweme_id": "123"}',
            'additionalProperties': True,
        },
    }, ['path']),
]

TOOL_NAMES = {t['name'] for t in TOOLS}


def call_tool(name, arguments):
    """执行一个 MCP tool，返回 MCP tools/call 的 result 结构。"""
    args = arguments or {}
    try:
        if name == 'douyin_health':
            body, http_error = health_get()
        elif name == 'douyin_video_detail':
            body, http_error = api_get('/aweme/detail/', {'aweme_id': args.get('aweme_id')})
        elif name == 'douyin_user_profile':
            body, http_error = api_get('/user/profile/other/', {'sec_user_id': args.get('sec_user_id')})
        elif name == 'douyin_user_posts':
            body, http_error = api_get('/aweme/post/', {
                'sec_user_id': args.get('sec_user_id'),
                'count': args.get('count', 20),
                'max_cursor': args.get('max_cursor', '0'),
            })
        elif name == 'douyin_search':
            body, http_error = api_get('/general/search/single/', {
                'keyword': args.get('keyword'),
                'offset': args.get('offset', 0),
                'count': args.get('count', 10),
                'list_type': 'single',
                'is_filter_search': '0',
            })
        elif name == 'douyin_comments':
            body, http_error = api_get('/comment/list/', {
                'aweme_id': args.get('aweme_id'),
                'cursor': args.get('cursor', '0'),
                'count': args.get('count', 20),
            })
        elif name == 'douyin_hot_search':
            body, http_error = api_get('/hot/search/list/', {})
        elif name == 'douyin_danmaku':
            body, http_error = api_get('/danmaku/list/', {
                'item_id': args.get('item_id') or args.get('aweme_id'),
                'cursor': args.get('cursor', '0'),
                'count': args.get('count', 20),
            })
        elif name == 'douyin_notice_count':
            body, http_error = api_get('/notice/count/', {
                'is_new_notice': '1', 'need_social_count': '1',
            })
        elif name == 'douyin_notice_list':
            group = args.get('notice_group', 'all')
            group_map = {
                'all': '960', 'recommend': '961', 'fans': '401', 'mentions': '601',
                'comments': '2', 'diggs': '3', 'danmaku': '520',
            }
            body, http_error = api_get('/notice/', {
                'notice_group': group_map.get(str(group).lower(), str(group)),
                'count': args.get('count', 10),
                'min_time': args.get('min_time', '0'),
                'max_time': args.get('max_time', '0'),
                'is_new_notice': '1',
                'is_mark_read': args.get('is_mark_read', '1'),
            })
        elif name == 'douyin_notice_detail':
            body, http_error = api_get('/notice/detail/', {
                'notice_id_str': args.get('notice_id_str'),
            })
        elif name == 'douyin_notice_digg_list':
            body, http_error = api_get('/notice/digg/list/', {
                'notice_id': args.get('notice_id'),
                'count': args.get('count', 20),
                'max_time': args.get('max_time', '0'),
                'min_time': args.get('min_time', '0'),
                'is_new_notice': '1',
                'is_mark_read': args.get('is_mark_read', '1'),
            })
        elif name == 'douyin_get':
            body, http_error = api_get(args.get('path'), args.get('params') or {})
        else:
            return {'content': [{'type': 'text', 'text': f'未知工具: {name}'}], 'isError': True}
        text, is_error = _format_result(body, http_error)
        return {'content': [{'type': 'text', 'text': text}], 'isError': is_error}
    except Exception as e:
        return {'content': [{'type': 'text', 'text': f'工具执行异常: {e}'}], 'isError': True}


def handle_message(msg):
    """处理单条 JSON-RPC 消息；通知类消息返回 None。"""
    if not isinstance(msg, dict):
        return {'jsonrpc': '2.0', 'id': None,
                'error': {'code': -32600, 'message': 'Invalid Request'}}
    method = msg.get('method')
    msg_id = msg.get('id')
    if msg_id is None:
        return None
    if method == 'initialize':
        params = msg.get('params') or {}
        protocol = params.get('protocolVersion') or '2024-11-05'
        return {
            'jsonrpc': '2.0', 'id': msg_id,
            'result': {
                'protocolVersion': protocol,
                'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': {'name': SERVER_NAME, 'version': SERVER_VERSION},
            },
        }
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': msg_id, 'result': {}}
    if method == 'tools/list':
        return {'jsonrpc': '2.0', 'id': msg_id, 'result': {'tools': TOOLS}}
    if method == 'tools/call':
        params = msg.get('params') or {}
        result = call_tool(params.get('name'), params.get('arguments') or {})
        return {'jsonrpc': '2.0', 'id': msg_id, 'result': result}
    return {
        'jsonrpc': '2.0', 'id': msg_id,
        'error': {'code': -32601, 'message': f'Method not found: {method}'},
    }


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            resp = {'jsonrpc': '2.0', 'id': None,
                    'error': {'code': -32700, 'message': 'Parse error'}}
        else:
            resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + '\n')
            sys.stdout.flush()


if __name__ == '__main__':
    main()