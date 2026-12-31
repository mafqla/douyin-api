import json
import re
from urllib.parse import urlparse, urljoin, quote

import httpx
from . import api, make_response
from flask import request, Response, stream_with_context
from utils.request import Request

request_instance = Request()  # 创建 Request 类的实例

_MEDIA_PROXY_HOSTS = (
    'douyinvod.com',
    'douyinpic.com',
    'byteimg.com',
    'douyin.com',
    'snssdk.com',
    'amemv.com',
    'ibytedtos.com',
    'douyincdn.com',
    'douyinliving.com',
    'livehwc4.com',
    'pstatp.com',
    'bytecdn.cn',
)


def _is_allowed_media_host(host: str) -> bool:
    host = (host or '').lower().strip('.')
    return any(host == item or host.endswith('.' + item) for item in _MEDIA_PROXY_HOSTS)


"""
@desc: 代理播放版权视频/音频直链（上游CDN校验 Referer: https://www.douyin.com/）
@url: /aweme/v1/web/media/proxy/
@param: url 原始媒体地址
@param: referer 可选，默认 https://www.douyin.com/
"""


@api.route('/media/proxy/')
@api.route('/media/proxy')
def proxy_media():
    target_url = request.args.get('url', '').strip()
    parsed = urlparse(target_url)
    host = (parsed.hostname or '').lower()
    # 抖音 HLS 子清单/分片会下发 IP 形式边缘节点，路径仍带 pull-hls-xxx.douyincdn.com 前缀
    is_cdn_edge_ip = bool(
        re.match(r'^\d{1,3}(\.\d{1,3}){3}$', host)
        and re.match(r'^/pull-(?:hls|flv)-[^/]*\.(?:douyincdn\.com|douyinliving\.com|livehwc4\.com)/', parsed.path)
    )
    if parsed.scheme not in ('http', 'https') or (not _is_allowed_media_host(parsed.hostname or '') and not is_cdn_edge_ip):
        return {'error': 'Invalid media url'}, 400
    host = (parsed.hostname or '').lower()
    default_referer = 'https://live.douyin.com/' if ('douyincdn.com' in host or 'livehwc4.com' in host) else 'https://www.douyin.com/'
    if 'livehwc4.com' in host and '/pull-hls-' in parsed.path:
        default_referer = 'https://live.douyin.com/'
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0',
        'Referer': request.args.get('referer', default_referer),
        'Accept': '*/*',
    }
    range_header = request.headers.get('Range')
    if range_header:
        headers['Range'] = range_header
    client = httpx.Client(timeout=httpx.Timeout(30.0, read=120.0), follow_redirects=True)
    upstream = None
    try:
        req = client.build_request('GET', target_url, headers=headers)
        upstream = client.send(req, stream=True)
    except Exception as exc:
        client.close()
        return {'error': 'Media fetch failed', 'detail': str(exc)}, 502
    upstream_type = (upstream.headers.get('Content-Type') or '').lower()
    is_m3u8 = (
        'mpegurl' in upstream_type
        or urlparse(target_url).path.lower().endswith('.m3u8')
    )
    if is_m3u8 and upstream.status_code < 400:
        # HLS 清单里的分片/子清单地址也要走代理，否则浏览器直连 CDN 会被防盗链拦截
        try:
            playlist_text = upstream.read().decode('utf-8', 'ignore')
        finally:
            try:
                upstream.close()
            finally:
                client.close()
        ref_value = quote(headers['Referer'], safe='')
        lines = []
        for line in playlist_text.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith('#'):
                absolute = urljoin(target_url, stripped)
                # 浏览器开发服务器/生产统一经 /api 前缀访问后端，子清单与分片地址保持同前缀
                line = f"/api/aweme/v1/web/media/proxy/?url={quote(absolute, safe='')}&referer={ref_value}"
            lines.append(line)
        resp_headers = {
            'Content-Type': 'application/vnd.apple.mpegurl',
            'Cache-Control': 'no-cache',
            'Access-Control-Allow-Origin': '*',
        }
        return Response('\n'.join(lines), status=upstream.status_code, headers=resp_headers)

    resp_headers = {}
    for key in ('Content-Type', 'Content-Length', 'Content-Range', 'Accept-Ranges', 'Cache-Control', 'Last-Modified', 'ETag'):
        if key in upstream.headers:
            resp_headers[key] = upstream.headers[key]

    def generate():
        try:
            for chunk in upstream.iter_raw():
                yield chunk
        finally:
            try:
                upstream.close()
            finally:
                client.close()

    return Response(stream_with_context(generate()), status=upstream.status_code, headers=resp_headers)

"""
@desc: 获取视频详细信息
@url: /aweme/v1/web/aweme/detail/
@param: aweme_id
@param: request_source 请求来源，默认 600
@param: origin_type 来源类型，默认 video_page
"""


@api.route('/aweme/detail/')
def get_detail():
    aweme_id = request.args.get('aweme_id')
    if not aweme_id:
        return {'error': 'Missing aweme_id parameter'}, 400
    params = {
        'aweme_id': aweme_id,
        'request_source': request.args.get('request_source', '600'),
        'origin_type': request.args.get('origin_type', 'video_page'),
    }
    url = '/aweme/v1/web/aweme/detail/'
    return make_response(request_instance.getJSON(url, params, web2=1))


"""
@desc: 获取相关视频
@url：/aweme/related
@param: aweme_id
@param: count
@param: filterGids 第一次可以不传值，第二次传入 第一次请求的aweme_id ;
示例：filterGids: 7380308118061780287,7386945509082025225,
7386952050208247080,7379532523379903795,7379995831534947618,7360577857900350746,7391047134314908982,
7391866100910247207,7405446866906729782
@param： refresh_index  第一次：1
"""


@api.route('/aweme/related/')
def get_related():
    aweme_id = request.args.get('aweme_id')
    count = request.args.get('count')
    filter_gids = request.args.get('filterGids')
    refresh_index = request.args.get('refresh_index')
    if not aweme_id:
        return {'error': 'Missing aweme_id parameter'}, 400
    params = {"aweme_id": aweme_id, "count": count, "filterGids": filter_gids,
              "awemePcRecRawData": '{"is_client":false}', "sub_channel_id": 0, "Seo-Flag": 0,
              "refresh_index": refresh_index
              }
    url = '/aweme/v1/web/aweme/related/'
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取视频评论
@url: /aweme/v1/web/comment/list/
@param: cursor 0 第二次请求为上一个请求的请求count；第一次为0 5 第二次为5 20 第三次为25 25依次递增
@param: count 5
"""


@api.route('/comment/list/')
def get_comment_list():
    aweme_id = request.args.get('aweme_id')
    cursor = request.args.get('cursor')
    count = request.args.get('count')
    params = {
        "aweme_id": aweme_id,
        "cursor": cursor,
        "count": count
    }
    url = '/aweme/v1/web/comment/list/'
    return make_response(request_instance.getJSON(url, params))


"""
@desc： 展开更多评论
@url： /aweme/v1/web/comment/list/reply/
@param: item_id 视频id
@param：comment_id 评论id
@param：cursor 0 3 13
@param： count 3 10 10
"""


@api.route('/comment/list/reply/')
def get_reply_list():
    item_id = request.args.get('item_id')  # 视频id
    comment_id = request.args.get('comment_id')
    cursor = request.args.get('cursor')
    count = request.args.get('count')
    params = {
        "item_id": item_id,
        "comment_id": comment_id,
        "cursor": cursor,
        "count": count
    }
    url = '/aweme/v1/web/comment/list/reply/'
    return make_response(request_instance.getJSON(url, params))


def _video_request_payload():
    if request.is_json:
        payload = request.get_json(silent=True)
        if isinstance(payload, dict):
            return payload
    return request.form.to_dict()


def _video_param(payload, *names, default=None):
    for name in names:
        value = payload.get(name)
        if value not in (None, ''):
            return value
        value = request.args.get(name)
        if value not in (None, ''):
            return value
    return default


'''
@desc: 评论点赞 / 取消点赞
@url: /aweme/v1/web/comment/digg
@param: cid 评论ID
@param: aweme_id 视频ID
@param: digg_type 1 点赞 2 取消点赞（兼容 type）
@param: item_type 默认 0
@param: level 可选
@param: enter_from 默认 video_detail
@param: previous_page 默认 video_detail
'''


@api.route('/comment/digg', methods=['GET', 'POST'])
@api.route('/comment/digg/', methods=['GET', 'POST'])
def digg_comment():
    payload = _video_request_payload()
    cid = _video_param(payload, 'cid', 'comment_id')
    aweme_id = _video_param(payload, 'aweme_id', 'item_id')
    digg_type = _video_param(payload, 'digg_type', 'type')
    if not cid or not aweme_id:
        return {'error': 'Missing cid or aweme_id parameter'}, 400
    if str(digg_type) not in ('1', '2'):
        return {'error': 'Invalid digg_type parameter, expected 1 or 2'}, 400
    params = {
        'cid': str(cid),
        'aweme_id': str(aweme_id),
        'digg_type': str(digg_type),
        'channel_id': '0',
        'app_name': 'aweme',
        'item_type': str(_video_param(payload, 'item_type', default='0')),
        'enter_from': str(_video_param(payload, 'enter_from', default='video_detail')),
        'previous_page': str(_video_param(payload, 'previous_page', default='video_detail')),
    }
    level = _video_param(payload, 'level')
    if level not in (None, ''):
        params['level'] = str(level)
    url = '/aweme/v1/web/comment/digg'
    return make_response(request_instance.getJSON(url, params, data={}, web2=1))


'''
@desc: 发布评论
@url: /aweme/v1/web/comment/publish
@param: aweme_id 视频ID（必填）
@param: text 评论内容（必填）
@param: reply_id 回复的评论ID（可选）
@param: reply_to_reply_id 回复的回复ID（可选）
@param: text_extra 文本扩展 JSON 字符串或数组（可选，默认 []）
@param: comment_send_celltime 可选，默认 0
@param: comment_video_celltime 可选，默认 0
@param: enter_from / previous_page 可选，默认 video_detail
'''


@api.route('/comment/publish', methods=['GET', 'POST'])
@api.route('/comment/publish/', methods=['GET', 'POST'])
def publish_comment():
    payload = _video_request_payload()
    aweme_id = _video_param(payload, 'aweme_id', 'item_id')
    text = _video_param(payload, 'text', 'content')
    if not aweme_id:
        return {'error': 'Missing aweme_id parameter'}, 400
    if not text or not str(text).strip():
        return {'error': 'Missing text parameter'}, 400
    text_extra = _video_param(payload, 'text_extra', default='[]')
    if not isinstance(text_extra, str):
        text_extra = json.dumps(text_extra, ensure_ascii=False, separators=(',', ':'))
    params = {
        'app_name': str(_video_param(payload, 'app_name', default='aweme')),
        'enter_from': str(_video_param(payload, 'enter_from', default='video_detail')),
        'previous_page': str(_video_param(payload, 'previous_page', default='video_detail')),
    }
    data = {
        'aweme_id': str(aweme_id),
        'text': str(text).strip(),
        'text_extra': text_extra,
        'comment_send_celltime': str(_video_param(payload, 'comment_send_celltime', default='0')),
        'comment_video_celltime': str(_video_param(payload, 'comment_video_celltime', default='0')),
    }
    reply_id = _video_param(payload, 'reply_id')
    reply_to_reply_id = _video_param(payload, 'reply_to_reply_id')
    if reply_id not in (None, ''):
        data['reply_id'] = str(reply_id)
    if reply_to_reply_id not in (None, ''):
        data['reply_to_reply_id'] = str(reply_to_reply_id)
    url = '/aweme/v1/web/comment/publish'
    return make_response(request_instance.getJSON(url, params, data=data, web2=1))


'''
@desc: 删除评论
@url: /aweme/v1/web/comment/delete
@param: cid 评论ID（必填）
'''


@api.route('/comment/delete', methods=['GET', 'POST'])
@api.route('/comment/delete/', methods=['GET', 'POST'])
def delete_comment():
    payload = _video_request_payload()
    cid = _video_param(payload, 'cid', 'comment_id')
    if not cid:
        return {'error': 'Missing cid parameter'}, 400
    params = {
        'cid': str(cid),
        'channel_id': '0',
        'app_name': 'aweme',
    }
    url = '/aweme/v1/web/comment/delete'
    return make_response(request_instance.getJSON(url, params, data={}, web2=1))


"""
@desc: 获取首页瀑布流视频
@url: /aweme/v2/web/module/feed/
@param: count 数量
@param: tag_id 标签id "300205-游戏","300206-二次元",  "300209-音乐" "300215-影视"，"300204-美食",300213 知识
    300214 小剧场  300216 生活  "300207-体育",300221 旅行 300217 亲子 300220 动物 300219 三农 300218 汽车 300222 美妆穿搭

"""


@api.route('/module/feed/')
def get_module_feed():
    count = request.args.get('count', '20')
    refresh_index = request.args.get('refresh_index', '1')
    tag_id = request.args.get('tag_id', '')
    presented_ids = request.args.get('presented_ids', '')
    filter_gids = request.args.get('filter_gids', '')
    is_active_tab = request.args.get('is_active_tab', 'false')
    active_id = request.args.get('active_id', '')
    params = {
        'module_id': '3003101',
        'count': count,
        'filterGids': filter_gids,
        'presented_ids': presented_ids,
        'refresh_index': refresh_index,
        'refer_id': '',
        'refer_type': '10',
        'pull_type': '2',
        'awemePcRecRawData': '{"is_xigua_user":0,"danmaku_switch_status":1,"is_client":false}',
        'Seo-Flag': '0',
        'install_time': str(int(__import__('time').time()) - 86400),
        'tag_id': tag_id,
        'active_id': active_id,
        'is_active_tab': is_active_tab,
        'use_lite_type': '0',
        'xigua_user': '0',
        'pc_libra_divert': 'Windows',
        'support_h265': '0',
        'support_dash': '0',
    }
    url = '/aweme/v2/web/module/feed/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取推荐页feed
@url: /aweme/v1/web/tab/feed/
'''


@api.route('/web/tab/feed/')
def get_tab_feed():
    count = request.args.get('count')
    refresh_index = request.args.get('refresh_index')
    params = {"count": count,
              'video_type_select': '1',
              "aweme_pc_rec_raw_data": '{"is_client":false,"ff_danmaku_status":1,"danmaku_switch_status":1,'
                                       '"is_auto_play":0,"is_full_screen":0,"is_full_webscreen":0,"is_mute":0,'
                                       '"is_speed":1,"is_visible":1,"related_recommend":1}',
              "refresh_index": refresh_index
              }
    url = '/aweme/v1/web/tab/feed/'
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 用户点赞
@url: /aweme/v1/web/commit/item/digg/
@param: aweme_id 视频id 必须
@param: type 点赞类型 1 点赞 0 取消
@param： item_type 暂未知道含义 默认为0
"""


@api.route('/commit/item/digg/', methods=['GET', 'POST'])
def post_digg():
    payload = _video_request_payload()
    aweme_id = _video_param(payload, 'aweme_id', 'item_id')
    digg_type = _video_param(payload, 'type', 'digg_type')
    if not aweme_id:
        return {'error': 'Missing aweme_id parameter'}, 400
    if str(digg_type) not in ('0', '1'):
        return {'error': 'Invalid type parameter, expected 0 or 1'}, 400
    item_type = _video_param(payload, 'item_type', default='0')
    url = '/aweme/v1/web/commit/item/digg/'
    params = {}
    data = {
        'aweme_id': str(aweme_id),
        'item_type': str(item_type),
        'type': str(digg_type)
    }
    return make_response(request_instance.getJSON(url, params, data, live=None, web2=1))


'''
@desc: 批量获取视频详情
@url: /aweme/v1/web/multi/aweme/detail/
@param: aweme_ids 视频ID列表，支持 JSON 数组字符串（如 ["123","456"]）、[123,456] 或逗号分隔字符串
@param: request_source 请求来源，默认 600
@param: origin_type 来源类型，默认 general
'''


def _normalize_multi_aweme_ids(raw):
    raw = (raw or '').strip()
    if not raw:
        return ''
    values = []
    if raw.startswith('['):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                values = parsed
            else:
                values = [parsed]
        except Exception:
            values = [x.strip().strip('"\'') for x in raw.strip('[]').split(',') if x.strip()]
    else:
        values = [x.strip() for x in raw.split(',') if x.strip()]
    ids = []
    for item in values:
        if isinstance(item, dict):
            item = item.get('aweme_id', '')
        item = str(item).strip().strip('"\'')
        if item:
            ids.append(item)
    if not ids:
        return ''
    # 浏览器实际请求的 aweme_ids 为 [772...,772...]，数字 ID 不带引号
    return '[' + ','.join(x if x.isdigit() else json.dumps(x) for x in ids) + ']'


@api.route('/multi/aweme/detail/', methods=['GET', 'POST'])
def get_multi_aweme_detail():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = {}
    raw_ids = request.values.get('aweme_ids') or payload.get('aweme_ids', '')
    aweme_ids = _normalize_multi_aweme_ids(raw_ids)
    if not aweme_ids:
        return {'error': 'Missing aweme_ids parameter'}, 400
    data = {
        'aweme_ids': aweme_ids,
        'origin_type': request.values.get('origin_type') or payload.get('origin_type', 'general'),
        'request_source': str(request.values.get('request_source') or payload.get('request_source', '600')),
    }
    url = '/aweme/v1/web/multi/aweme/detail/'
    return make_response(request_instance.getJSON(url, {}, data=data, web2=1))


'''
@desc: 获取长视频详情
@url: /aweme/v1/web/long/video/detail/
@param: aweme_id 视频ID
@param: vid 长视频 vid（可选）
'''


@api.route('/long/video/detail/')
def get_long_video_detail():
    episode_id = request.args.get('episode_id')
    aweme_id = request.args.get('aweme_id')
    vid = request.args.get('vid')
    if not episode_id and not aweme_id and not vid:
        return {'error': 'Missing episode_id or aweme_id or vid parameter'}, 400
    params = {}
    if episode_id:
        params['episode_id'] = episode_id
    if aweme_id:
        params['aweme_id'] = aweme_id
    if vid:
        params['vid'] = vid
    url = '/aweme/v1/web/long/video/detail/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取长视频元信息
@url: /aweme/v1/web/long/video/meta/
@param: album_id 专辑ID
@param: aweme_id_current 当前视频ID
@param: episode_id_current 当前分集ID
@param: aweme_id / vid 兼容旧参数
'''


@api.route('/long/video/meta/')
def get_long_video_meta():
    params = {}
    for key in ('album_id', 'aweme_id_current', 'episode_id_current', 'aweme_id', 'vid'):
        value = request.args.get(key)
        if value:
            params[key] = value
    if not params:
        return {'error': 'Missing album_id or episode_id_current parameter'}, 400
    url = '/aweme/v1/web/long/video/meta/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取视频弹幕列表（分页）
@url: /aweme/v1/web/danmaku/list/
@param: item_id 视频ID（也兼容 aweme_id）
@param: cursor 游标，默认 0
@param: count 每页数量，默认 20
'''


@api.route('/danmaku/list/')
def get_danmaku_list():
    item_id = request.args.get('item_id') or request.args.get('aweme_id')
    if not item_id:
        return {'error': 'Missing item_id parameter'}, 400
    params = {
        'item_id': item_id,
        'group_id': request.args.get('group_id', item_id),
        'offset': request.args.get('offset') or request.args.get('cursor', '0'),
        'count': request.args.get('count', '20'),
        'app_name': request.args.get('app_name', 'aweme_pc'),
        'format': request.args.get('format', 'json')
    }
    url = '/aweme/v1/web/danmaku/list/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取视频弹幕数据（分段拉取）
@url: /aweme/v1/web/danmaku/get_v2/
@param: item_id 视频ID（也兼容 aweme_id）
@param: group_id 视频ID，默认同 item_id
@param: duration 视频时长（毫秒），默认 60000
@param: start_time 分段开始时间（毫秒），默认 0
@param: end_time 分段结束时间（毫秒），默认等于 duration
@param: has_total 是否返回总数，默认 0
@param: total 已拉取总数，默认 0
@param: enable_topic 是否启用话题，默认 0
'''


@api.route('/danmaku/get_v2/')
def get_danmaku_get_v2():
    item_id = request.args.get('item_id') or request.args.get('aweme_id')
    if not item_id:
        return {'error': 'Missing item_id parameter'}, 400
    duration = request.args.get('duration', '60000')
    params = {
        'item_id': item_id,
        'group_id': request.args.get('group_id', item_id),
        'duration': duration,
        'start_time': request.args.get('start_time', '0'),
        'end_time': request.args.get('end_time', duration),
        'has_total': request.args.get('has_total', '0'),
        'total': request.args.get('total', '0'),
        'authentication_token': request.args.get('authentication_token', ''),
        'enable_topic': request.args.get('enable_topic', '0'),
        'format': request.args.get('format', 'json'),
        'app_name': request.args.get('app_name', 'aweme_pc')
    }
    url = '/aweme/v1/web/danmaku/get_v2/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取视频弹幕配置
@url: /aweme/v1/web/danmaku/conf/get/
@param: aweme_id 视频ID（也兼容 item_id）
'''


@api.route('/danmaku/conf/get/')
def get_danmaku_conf():
    aweme_id = request.args.get('aweme_id') or request.args.get('item_id')
    if not aweme_id:
        return {'error': 'Missing aweme_id parameter'}, 400
    params = {
        'aweme_id': aweme_id,
        'conf_end_type': request.args.get('conf_end_type', '4'),
        'hardware_concurrency': request.args.get('hardware_concurrency', '8')
    }
    url = '/aweme/v1/web/danmaku/conf/get/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 保存视频弹幕配置
@url: /aweme/v1/web/danmaku/conf/set/
@param: item_id / aweme_id 视频ID
@param: opacity 不透明度
@param: font_size 字号
@param: speed 速度
@param: region 显示区域
@param: simplified_mode_switch 精简模式
@param: switch 弹幕开关
'''


@api.route('/danmaku/conf/set/', methods=['POST'])
def set_danmaku_conf():
    payload = request.get_json(silent=True) if request.is_json else None
    payload = payload or request.form.to_dict()
    item_id = payload.get('item_id') or payload.get('aweme_id') or request.args.get('item_id') or request.args.get('aweme_id')
    if not item_id:
        return {'error': 'Missing item_id parameter'}, 400
    params = {
        'item_id': item_id,
        'conf_end_type': payload.get('conf_end_type', '4')
    }
    data = {}
    for key in ['opacity', 'font_size', 'speed', 'region', 'simplified_mode_switch', 'switch']:
        if key in payload:
            data[key] = payload.get(key)
    url = '/aweme/v1/web/danmaku/conf/set/'
    return make_response(request_instance.getJSON(url, params, data=data))


'''
@desc: 发送视频弹幕
@url: /aweme/v1/web/danmaku/post_v2/
@param: item_id 视频ID
@param: offset_time 弹幕出现时间（毫秒）
@param: text 弹幕文本
@param: user_id 当前用户ID（可选）
@param: enter_from 进入来源（可选）
@param: previous_page 上一页（可选）
'''


@api.route('/danmaku/post_v2/', methods=['POST'])
def post_danmaku():
    payload = request.get_json(silent=True) if request.is_json else None
    payload = payload or request.form.to_dict()
    item_id = payload.get('item_id') or request.args.get('item_id')
    text = payload.get('text') or payload.get('content') or request.args.get('text')
    if not item_id:
        return {'error': 'Missing item_id parameter'}, 400
    if not text or not str(text).strip():
        return {'error': 'Missing text parameter'}, 400
    params = {
        'item_id': item_id,
        'offset_time': str(payload.get('offset_time', request.args.get('offset_time', '0'))),
        'text': str(text).strip(),
        'user_id': str(payload.get('user_id', request.args.get('user_id', ''))),
        'enter_from': payload.get('enter_from', request.args.get('enter_from', 'video_detail')),
        'previous_page': payload.get('previous_page', request.args.get('previous_page', 'video_detail'))
    }
    url = '/aweme/v1/web/danmaku/post_v2/'
    return make_response(request_instance.getJSON(url, params, data=params))


'''
@desc: 弹幕点赞 / 取消点赞
@url: /aweme/v1/web/danmaku/digg/
@param: danmaku_id 弹幕ID
@param: aweme_id 视频ID
@param: action_type 1 点赞 0 取消点赞
@param: enter_from 进入来源（可选）
@param: previous_page 上一页（可选）
'''


@api.route('/danmaku/digg/')
def digg_danmaku():
    danmaku_id = request.args.get('danmaku_id')
    aweme_id = request.args.get('aweme_id')
    if not danmaku_id or not aweme_id:
        return {'error': 'Missing danmaku_id or aweme_id parameter'}, 400
    action_type = request.args.get('action_type', '0')
    params = {
        'danmaku_id': str(danmaku_id),
        'aweme_id': str(aweme_id),
        'action_type': str(action_type),
        'enter_from': request.args.get('enter_from', 'video_detail'),
        'previous_page': request.args.get('previous_page', 'video_detail')
    }
    url = '/aweme/v1/web/danmaku/digg/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 删除弹幕
@url: /aweme/v1/web/danmaku/delete_v2/
@param: danmaku_id 弹幕ID
@param: user_type 1 弹幕作者 2 视频作者
'''


@api.route('/danmaku/delete_v2/', methods=['POST'])
def delete_danmaku():
    payload = request.get_json(silent=True) if request.is_json else None
    payload = payload or request.form.to_dict()
    danmaku_id = payload.get('danmaku_id') or request.args.get('danmaku_id')
    if not danmaku_id:
        return {'error': 'Missing danmaku_id parameter'}, 400
    params = {
        'app_name': payload.get('app_name', request.args.get('app_name', 'aweme_pc')),
        'format': payload.get('format', request.args.get('format', 'json')),
        'user_type': str(payload.get('user_type', request.args.get('user_type', '1'))),
        'danmaku_id': str(danmaku_id)
    }
    url = '/aweme/v1/web/danmaku/delete_v2/'
    return make_response(request_instance.getJSON(url, params, data=params))


'''
@desc: 举报弹幕
@url: /aweme/v1/web/danmaku/report/
@param: danmaku_id 弹幕ID
@param: reason 举报理由
@param: content 补充描述（可选）
@param: aweme_id 视频ID（可选）
@param: danmaku_user_id 弹幕作者ID（可选）
'''


@api.route('/danmaku/report/', methods=['POST'])
def report_danmaku():
    payload = request.get_json(silent=True) if request.is_json else None
    payload = payload or request.form.to_dict()
    danmaku_id = payload.get('danmaku_id') or request.args.get('danmaku_id')
    reason = payload.get('reason') or payload.get('reason_text') or request.args.get('reason')
    if not danmaku_id:
        return {'error': 'Missing danmaku_id parameter'}, 400
    if not reason or not str(reason).strip():
        return {'error': 'Missing reason parameter'}, 400
    reason = str(reason).strip()
    content = str(payload.get('content', '') or '').strip()
    report_detail = {
        'object_id': str(danmaku_id),
        'object_type': 'danmaku',
        'reason': reason,
        'reason_text': content or reason,
        'aweme_id': str(payload.get('aweme_id', '')),
        'danmaku_user_id': str(payload.get('danmaku_user_id', ''))
    }
    data = {
        'app_id': '6383',
        'object_id': str(danmaku_id),
        'report_type': 'danmaku',
        'reason': reason,
        'reason_text': content or reason,
        'report_data': json.dumps(report_detail, ensure_ascii=False)
    }
    url = '/aweme/v1/report/submit/'
    return make_response(request_instance.getJSON(url, {}, data=data))


'''
@desc: 获取壁纸作品信息
@url: /aweme/v1/web/wallpaper/item/
@param: aweme_id 视频ID
'''


@api.route('/wallpaper/item/')
def get_wallpaper_item():
    aweme_id = request.args.get('aweme_id')
    if not aweme_id:
        return {'error': 'Missing aweme_id parameter'}, 400
    params = {'aweme_id': aweme_id}
    url = '/aweme/v1/web/wallpaper/item/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取已看作品的锚点信息
@url: /aweme/v1/web/watched/anchors/
@param: aweme_id 视频ID
'''


@api.route('/watched/anchors/')
def get_watched_anchors():
    aweme_id = request.args.get('aweme_id')
    if not aweme_id:
        return {'error': 'Missing aweme_id parameter'}, 400
    params = {'aweme_id': aweme_id}
    url = '/aweme/v1/web/watched/anchors/'
    return make_response(request_instance.getJSON(url, params))
