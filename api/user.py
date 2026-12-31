import os
import random
import threading
import time

from loguru import logger

from utils.request import Request
from . import api, make_response
from flask import request

request_instance = Request()  # 创建 Request 类的实例
'''
@desc: 获取用户个人的信息
@url: '/aweme/v1/web/user/profile/self/'
'''


@api.route('/user/profile/self/')
def get_user_info_self():
    url = '/aweme/v1/web/user/profile/self/'
    params = {}
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取其他用户信息
@url: /aweme/v1/web/user/profile/other/
"""


def _profile_ok(data) -> bool:
    """上游是否真的返回了用户资料（web2 会返回 200 + 空 body）。"""
    return isinstance(data, dict) and bool(data.get('user'))


def _auto_response(url: str, params: dict, validator=None):
    """在 www / web2 之间轮换请求敏感接口；两个域名都拿不到数据时返回明确错误。"""
    data, code = request_instance.getJSONAuto(url, params, validator=validator)
    if isinstance(data, dict) and data:
        return make_response((data, code))
    logger.error(f'{url} 在 www/web2 上均未返回数据, params={params}')
    return {'error': 'upstream returned empty data', 'uri': url}, 502


# 用户资料短缓存：前端进入主页会重复拉同一个 sec_user_id，缓存几分钟能显著减少上游请求，
# 降低掉 cookie / 触发风控的概率。TTL 可用 DOUYIN_PROFILE_CACHE_TTL 关闭（设为 0）。
_PROFILE_CACHE = {}
_PROFILE_CACHE_LOCK = threading.Lock()
_PROFILE_CACHE_TTL = float(os.getenv('DOUYIN_PROFILE_CACHE_TTL', '120') or 120)
_PROFILE_CACHE_MAX = 200


def _profile_cache_get(sec_user_id: str):
    if _PROFILE_CACHE_TTL <= 0:
        return None
    now = time.time()
    with _PROFILE_CACHE_LOCK:
        item = _PROFILE_CACHE.get(sec_user_id)
        if not item:
            return None
        stamp, payload = item
        if now - stamp > _PROFILE_CACHE_TTL:
            _PROFILE_CACHE.pop(sec_user_id, None)
            return None
        return payload


def _profile_cache_set(sec_user_id: str, payload):
    if _PROFILE_CACHE_TTL <= 0:
        return
    with _PROFILE_CACHE_LOCK:
        if len(_PROFILE_CACHE) >= _PROFILE_CACHE_MAX:
            _PROFILE_CACHE.clear()
        _PROFILE_CACHE[sec_user_id] = (time.time(), payload)


# 作品列表第一页的默认参数（与前端主页首屏一致），用于进入主页时预热
_PREFETCH_INFLIGHT = set()
_PREFETCH_LOCK = threading.Lock()
# 预热结果的缓存寿命（秒）：够覆盖前端“资料 -> 作品”这段间隔，又不至于长期显示旧列表
_POST_PREFETCH_TTL = float(os.getenv('DOUYIN_POST_PREFETCH_TTL', '20') or 20)


def _post_params(sec_user_id: str, count: str = '24', max_cursor: str = '0') -> dict:
    """作品列表的公共参数，预热与正常请求共用，保证缓存键一致。"""
    return {
        'sec_user_id': sec_user_id,
        'count': count,
        'max_cursor': max_cursor,
        'locate_query': 'false',
        'show_live_replay_strategy': '1',
        'need_time_list': '0',
        'time_list_query': '0',
        'publish_video_strategy_type': '2',
    }


def _schedule_post_prefetch(sec_user_id: str):
    """起一个后台线程预热作品第一页（已在缓存里或正在预热时会立即返回）。"""
    threading.Thread(target=_prefetch_user_post, args=(sec_user_id,),
                     name='prefetch-user-post', daemon=True).start()


def _prefetch_user_post(sec_user_id: str):
    """后台预取作品第一页（只在本页没有缓存时做，失败静默）。"""
    if _POST_PREFETCH_TTL <= 0 or not sec_user_id:
        return
    params = _post_params(sec_user_id)
    cache_key = request_instance._cache_key('/aweme/v1/web/aweme/post/', params)
    if request_instance._cache_get(cache_key) is not None:
        return
    with _PREFETCH_LOCK:
        if sec_user_id in _PREFETCH_INFLIGHT:
            return
        _PREFETCH_INFLIGHT.add(sec_user_id)
    try:
        time.sleep(random.uniform(0.05, 0.2))  # 与资料请求稍微错开，避免同时打上游
        data, code = request_instance.getJSONAuto(
            '/aweme/v1/web/aweme/post/', params, cache_ttl=_POST_PREFETCH_TTL)
        if isinstance(data, dict) and data:
            logger.debug(f'已预热作品第一页: {sec_user_id} code={code}')
        else:
            logger.warning(f'预热作品第一页失败: {sec_user_id} code={code}')
    except Exception as exc:  # noqa: BLE001
        logger.warning(f'预热作品第一页异常: {exc}')
    finally:
        with _PREFETCH_LOCK:
            _PREFETCH_INFLIGHT.discard(sec_user_id)


@api.route('/user/profile/other/')
def get_user_info():
    sec_user_id = request.args.get('sec_user_id')
    if not sec_user_id:
        return {'error': 'Missing sec_user_id parameter'}, 400
    url = '/aweme/v1/web/user/profile/other/'
    params = {
        'sec_user_id': sec_user_id,
        'source': 'channel_pc_web',
        'publish_video_strategy_type': '2',
        'personal_center_strategy': '1'
    }
    # 实测 www.douyin.com 能返回完整 user；www-hj(web2) 只会返回 HTTP 200 + 空 body，
    # 旧实现固定走 web2，导致该接口恒返回 {}
    # 上游偶发风控会返回空 body，这里只走 www，并在为空时自动补试一次（不切换 web2）
    cached = _profile_cache_get(sec_user_id)
    if cached is not None:
        _schedule_post_prefetch(sec_user_id)
        return make_response((cached, 200))
    data, code = request_instance.getJSONAuto(url, params, validator=_profile_ok, hosts=('www',))
    # 上游给了明确的错误（如 UserId不合法），原样透出，不要用空对象盖掉
    if isinstance(data, dict) and data and not _profile_ok(data):
        return make_response((data, code))
    if not _profile_ok(data):
        logger.error(f'profile/other 上游返回空数据: sec_user_id={sec_user_id}, upstream={data}')
        return {'error': 'upstream returned empty profile', 'sec_user_id': sec_user_id}, 502
    _profile_cache_set(sec_user_id, data)
    # 进入他人主页后前端紧接着会拉作品列表，这里先悄悄预热一页，点进作品tab时直接命中缓存
    _schedule_post_prefetch(sec_user_id)
    return make_response((data, code))


"""
@desc: 获取用户作品列表
@url：/aweme/v1/web/aweme/post/
@param: forward_end_cursor 上一个接口的max_cursor
@param: sec_user_id 用户id
@param: max_cursor 游标
@param: count 每页数量
@param: locate_item_id 视频id
@param: need_time_list 是否需要时间列表 0 | 1
@param: locate_query 是否定位 默认 false
"""


@api.route('/aweme/post/')
def get_user_post():
    sec_user_id = request.args.get('sec_user_id')
    count = request.args.get('count')
    max_cursor = request.args.get('max_cursor')
    locate_item_id = request.args.get('locate_item_id')
    need_time_list = request.args.get('need_time_list')
    locate_query = request.args.get('locate_query')
    forward_anchor_cursor = request.args.get('forward_anchor_cursor')
    forward_end_cursor = request.args.get('forward_end_cursor')
    locate_item_cursor = request.args.get('locate_item_cursor')
    url = '/aweme/v1/web/aweme/post/'
    params = {
        'sec_user_id': sec_user_id,
        'count': count or '24',
        'max_cursor': max_cursor or '0',
        'locate_item_id': locate_item_id,
        'locate_query': locate_query or 'false',
        'forward_anchor_cursor': forward_anchor_cursor,
        'show_live_replay_strategy': '1',
        'need_time_list': need_time_list or '0',
        'locate_item_cursor': locate_item_cursor,
        'time_list_query': '0',
        'publish_video_strategy_type': '2'
    }
    if forward_end_cursor:
        params["forward_end_cursor"] = forward_end_cursor
    return _auto_response(url, params)


"""
@desc: 获取用户私密作品列表
@url: /aweme/v1/web/private/aweme/
@param: min_cursor 游标
@param: max_cursor 游标
@param: count 每页数量
"""


@api.route('/private/aweme/')
def get_user_private_post():
    min_cursor = request.args.get('min_cursor')
    max_cursor = request.args.get('max_cursor')
    count = request.args.get('count')
    url = '/aweme/v1/web/private/aweme/'
    params = {
        'min_cursor': min_cursor,
        'max_cursor': max_cursor,
        'count': count,
        'pc_client_type': '1'
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取用户作品列表当前的视频列表
@url: /aweme/v1/web/locate/post/
@param: sec_user_id 用户id
@param: max_cursor 游标
@param: count 每页数量
@param: locate_item_id 视频id
@param: locate_item_cursor 定位项游标
@param: locate_query 是否定位 默认 true
"""


@api.route('/locate/post/')
def get_user_post_locate():
    sec_user_id = request.args.get('sec_user_id')
    count = request.args.get('count', '10')
    max_cursor = request.args.get('max_cursor', '0')
    locate_item_id = request.args.get('locate_item_id')
    locate_item_cursor = request.args.get('locate_item_cursor')
    locate_query = request.args.get('locate_query', 'true')
    url = '/aweme/v1/web/locate/post/'
    params = {
        'sec_user_id': sec_user_id,
        'max_cursor': max_cursor,
        'locate_item_id': locate_item_id,
        'locate_item_cursor': locate_item_cursor,
        'locate_query': locate_query,
        'count': count,
        'publish_video_strategy_type': '2',
        'pc_libra_divert': 'Windows',
        'support_h265': '0',
        'support_dash': '0',
    }
    return _auto_response(url, params)


"""
@desc: 获取用户喜欢的列表
@url: /aweme/v1/web/aweme/favorite/
"""


@api.route('/aweme/favorite/')
def get_user_favorite():
    sec_user_id = request.args.get('sec_user_id')
    count = request.args.get('count', '18')
    min_cursor = request.args.get('min_cursor', '0')
    max_cursor = request.args.get('max_cursor', '0')
    url = '/aweme/v1/web/aweme/favorite/'
    params = {
        'sec_user_id': sec_user_id,
        'count': count,
        'max_cursor': max_cursor,
        'min_cursor': min_cursor,
        'whale_cut_token': '',
        'cut_version': '1',
        'publish_video_strategy_type': '2',
    }
    return _auto_response(url, params)


"""
@desc: 获取用户收藏视频列表
@url： /aweme/v1/web/aweme/listcollection/
"""


@api.route('/aweme/listcollection/')
def get_list_collection():
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/aweme/listcollection/'
    params = {}
    data = {
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params, data))


"""
@desc: 获取音乐详情
@url: /aweme/v1/web/music/detail/
@param: music_id 7028149283996125966
@param: scene 1
"""


@api.route('/music/detail/')
def get_music_detail():
    music_id = request.args.get('music_id')
    scene = request.args.get('scene')
    url = '/aweme/v1/web/music/detail/'
    params = {
        'music_id': music_id,
        'scene': scene
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 收藏的音乐
@url: /aweme/v1/web/music/listcollection/
@param: cursor 0
@param: count 18
"""


@api.route('/music/listcollection/')
def get_list_collection_music():
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/music/listcollection/'
    params = {
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 收藏夹
@url: /aweme/v1/web/collects/list/
@param: cursor 0
@param: count 18
"""


@api.route('/collects/list/')
def get_list_collects():
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/collects/list/'
    params = {
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 收藏夹视频信息
@url: /aweme/v1/web/collects/video/list/
@param: cursor 0
@param: count 18
"""


@api.route('/collects/video/list/')
def get_list_collects_video():
    collects_id = request.args.get('collects_id')
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/collects/video/list/'
    params = {
        'collects_id': collects_id,
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 收藏的合集
@url: /aweme/v1/web/mix/listcollection/
"""


@api.route('/mix/listcollection/')
def get_list_collection_mix():
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/mix/listcollection/'
    params = {
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 收藏的短剧
@url: /aweme/v1/web/series/collections
"""


@api.route('/series/collections/')
def get_list_collection_series():
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/series/collections'
    params = {
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 用户创建的合集
@url: /aweme/v1/web/mix/list/
@param: sec_user_id 用户sec_id
@param: count 数量
@param：cursor 游标
"""


@api.route('/mix/list/')
def get_mix_list():
    sec_user_id = request.args.get('sec_user_id')
    count = request.args.get('count')
    cursor = request.args.get('cursor')
    list_scene = request.args.get('list_scene')

    url = '/aweme/v1/web/mix/list/'
    params = {
        'sec_user_id': sec_user_id,
        'count': count,
        'cursor': cursor,
        'req_from': 'channel_pc_web',
        'list_scene': list_scene
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 合集详情
@url: /aweme/v1/web/mix/detail/
@param: mix_id
"""


@api.route('/mix/detail/')
def get_mix_detail():
    mix_id = request.args.get('mix_id')
    url = '/aweme/v1/web/mix/detail/'
    params = {
        'mix_id': mix_id
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 合集的详细列表
@url: /aweme/v1/web/mix/aweme/
"""


@api.route('/mix/aweme/')
def get_mix_list_detail():
    mix_id = request.args.get('mix_id')
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/mix/aweme/'
    params = {
        'mix_id': mix_id,
        'count': count,
        'cursor': cursor,
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取用户查看用户列表
@url: /aweme/v1/web/view/user/visited/list/
@param: count 数量 默认 20
@param: cursor 游标 初始为空
"""


@api.route('/view/user/visited/list/')
def get_view_user_visited_list():
    count = request.args.get('count')
    cursor = request.args.get('cursor')
    # 该接口第一页 cursor 必须为空字符串，传 "0" 会返回 status_code=5 参数不合法
    if cursor in (None, '', '0'):
        cursor = ''
    url = '/aweme/v1/web/view/user/visited/list/'
    params = {}
    data = {
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params, data))


"""
@desc: 获取用户观看历史列表
@url: /aweme/v1/web/history/read/
@param: status  观看进度  不限-1 未看完 0  已看完 1
@param: directory 视频时长 不限：0 小于1分钟：1 1-3分钟：2 3-10分钟：3 10分钟以上：4
@param: category 视频分类  不限：0 二次元：1 音乐：2 体育：3 电影：4 游戏：5
"""


@api.route('/history/read/')
def get_history_read():
    count = request.args.get('count')
    max_cursor = request.args.get('max_cursor')
    directory = request.args.get('directory')
    category = request.args.get('category')
    status = request.args.get('status')

    url = '/aweme/v1/web/history/read/'
    params = {
        'count': count,
        'max_cursor': max_cursor,
        'directory': directory,
        'category': category,
        'status': status
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc:获取用户的观看的影视综记录
@url: /aweme/v1/web/lvideo/query/history/
"""


@api.route('/lvideo/query/history/')
def get_lvideo_history_read():
    count = request.args.get('count')
    cursor = request.args.get('cursor')

    url = '/aweme/v1/web/lvideo/query/history/'
    params = {
        'count': count,
        'cursor': cursor
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取用户观看的直播记录
@url:/webcast/feed/
"""


@api.route('/webcast/history/feed/')
def get_webcast_history_read():
    max_time = request.args.get('max_time')

    url = '/webcast/feed/'
    params = {
        'max_time': max_time,
        'live_id': 1,
        'source_key': 'drawer_hot_live_history',
        'need_map': 1
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 上传历史记录
@url: /aweme/v1/web/history/write/
@param: aweme_id
@param: author_id(不是sec_id)
@method: post
"""

"""
@desc: 获取用户关系列表
@url：/aweme/v1/web/im/spotlight/relation/
"""


@api.route('/im/spotlight/relation/')
def get_relation():
    count = request.args.get('count')
    min_time = request.args.get('min_time')
    max_time = request.args.get('max_time')  # 当前的时间戳
    url = '/aweme/v1/web/im/spotlight/relation/'
    params = {
        'count': count,
        'max_time': max_time,
        'min_time': min_time,
        'need_remove_share_panel': 'true',
        'need_sorted_info': 'true',
        'with_fstatus': '1'
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取用户关注列表
@url: /aweme/v1/web/user/following/list/
@param: source_type 1最近关注 3最早关注 4 综合排序
"""


@api.route('/user/following/list/')
def get_user_following():
    user_id = request.args.get('user_id')
    sec_user_id = request.args.get('sec_user_id')
    count = request.args.get('count')
    source_type = request.args.get('source_type')
    offset = request.args.get('offset')
    min_time = request.args.get('min_time')
    max_time = request.args.get('max_time')
    is_top = request.args.get('is_top')
    url = '/aweme/v1/web/user/following/list/'
    params = {
        'user_id': user_id,
        'sec_user_id': sec_user_id,
        'count': count,
        'offset': offset,
        'max_time': max_time,
        'min_time': min_time,
        'source_type': source_type,
        'gps_access': '0',
        'address_book_access': '0',
        'is_top': is_top,
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取粉丝列表
@url: /aweme/v1/web/user/follower/list/
"""


@api.route('/user/follower/list/')
def get_user_follower():
    user_id = request.args.get('user_id')
    sec_user_id = request.args.get('sec_user_id')
    count = request.args.get('count')
    source_type = request.args.get('source_type')
    offset = request.args.get('offset')
    min_time = request.args.get('min_time')
    max_time = request.args.get('max_time')
    url = '/aweme/v1/web/user/follower/list/'
    params = {
        'user_id': user_id,
        'sec_user_id': sec_user_id,
        'count': count,
        'offset': offset,
        'max_time': max_time,
        'min_time': min_time,
        'source_type': source_type,
        'gps_access': '0',
        'address_book_access': '0',
        'is_top': '1',
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 用户主页搜索
@url: /aweme/v1/web/home/search/item/
@param: search_channel= aweme_favorite_video | aweme_collect_video | aweme_viewed_video | aweme_personal_home_video
"""


@api.route('/home/search/item/')
def get_search_item():
    search_channel = request.args.get('search_channel')
    search_source = request.args.get('search_source')
    search_scene = request.args.get('search_scene')
    sort_type = request.args.get('sort_type')
    keyword = request.args.get('keyword')
    from_user = request.args.get('from_user')
    count = request.args.get('count')
    offset = request.args.get('offset')
    publish_time = request.args.get('publish_time')
    is_filter_search = request.args.get('is_filter_search')
    query_correct_type = request.args.get('query_correct_type')
    enable_history = request.args.get('enable_history')
    url = '/aweme/v1/web/home/search/item/'
    params = {
        'search_channel': search_channel,
        'search_source': search_source,
        'from_user': from_user,
        'count': count,
        'offset': offset,
        'search_scene': search_scene,
        'sort_type': sort_type,
        'publish_time': publish_time,
        'is_filter_search': is_filter_search,
        'query_correct_type': query_correct_type,
        'keyword': keyword,
        'enable_history': enable_history,
        'search_id': ''
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 查询当前用户的短剧列表
@url: /aweme/v1/web/series/list/
@url2: /aweme/v1/web/activity/pull/carnival/  暂时不知道做什么的
@method: get
@param: sec_user_id
@param: cursor 0
@param: count 10
@param: req_from channel_pc_web
'''


@api.route('/series/list/')
def get_series_list():
    sec_user_id = request.args.get('sec_user_id')
    cursor = request.args.get('cursor')
    count = request.args.get('count')
    url = '/aweme/v1/web/series/list/'
    params = {
        'sec_user_id': sec_user_id,
        'cursor': cursor,
        'count': count,
        'req_from': 'channel_pc_web'
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 添加收藏
@url: /aweme/v1/web/aweme/collect/
@method: post
@data： action: 1
@data： aweme_id: 7422146115929247036
@data： aweme_type: 0
'''

'''
@desc: 添加收藏到特定的收藏夹
@url: /aweme/v1/web/collects/video/move/
@method: post
@params： collects_name: 草
@params： item_ids: 7422146115929247036
@params：item_type: 2
@params： move_collects_list: 7417883349374637865
@params：to_collects_id: 7417883349374637865
'''

'''
@desc: 用户关注的人的视频
@url: /aweme/v1/web/follow/feed/
@param: cursor  开始为0 下一次为接口返回的cursor
@param： level 1
@param： count 默认20
@param： pull_type 18
@param: refresh_type 18
@param: aweme_ids 默认为空
@param: room_ids 默认为空
'''


@api.route('/follow/feed/')
def get_follow_feed():
    cursor = request.args.get('cursor')
    level = request.args.get('level')
    count = request.args.get('count')
    pull_type = request.args.get('pull_type')
    refresh_type = request.args.get('refresh_type')
    aweme_ids = request.args.get('aweme_ids')
    room_ids = request.args.get('room_ids')
    url = '/aweme/v1/web/follow/feed/'
    params = {
        'cursor': cursor,
        'level': level,
        'count': count,
        'pull_type': pull_type,
        'refresh_type': refresh_type,
    }
    # 只在有值时才添加这两个参数
    if aweme_ids:
        params['aweme_ids'] = aweme_ids
    if room_ids:
        params['room_ids'] = room_ids
    data, code = request_instance.getJSON(url, params)
    # 上游被风控或登录态失效时返回 200 + 空 body，直接透传 {} 前端会误判成“没有视频”
    if not data:
        logger.warning(f'关注 feed 上游返回空响应 code={code}，请检查 cookie 登录态')
        return make_response(({
            'status_code': -1,
            'status_msg': '上游返回空数据，可能是登录态失效或触发风控',
            'cursor': 0,
            'data': [],
            'has_more': 0,
        }, code or 200))
    return make_response((data, code))


"""
@desc: 朋友页视频流（与抖音网页版 /friend 请求参数一致，上游为 POST 空请求体）
@url: /aweme/v1/web/familiar/feed/
@param: cursor 游标，首次 0，之后取响应 cursor
@param: level 首次 1
@param: pull_type 0 刷新 / 2 上滑加载更多
@param: refresh_type 可选
@param: aweme_ids 可选，当前停留作品 id
@param: room_ids 可选，当前直播 room id
@param: recent_gids 可选，最近看过的作品 id
"""


@api.route('/familiar/feed/', methods=['GET', 'POST'])
def get_familiar_feed():
    payload = request.get_json(silent=True) if request.is_json else None
    source = payload if isinstance(payload, dict) else {}

    def _arg(name, default=''):
        value = request.args.get(name)
        if value is None:
            value = request.form.get(name)
        if value is None:
            value = source.get(name)
        return default if value is None else value

    cursor = _arg('cursor', '0')
    level = _arg('level', '1')
    pull_type = _arg('pull_type', _arg('pullType', '0'))
    refresh_type = _arg('refresh_type', '')
    aweme_ids = _arg('aweme_ids', '')
    room_ids = _arg('room_ids', '')
    recent_gids = _arg('recent_gids', '')
    params = {
        'level': level,
        'cursor': cursor,
        'aweme_ids': aweme_ids,
        'room_ids': room_ids,
        'pull_type': pull_type,
        'address_book_access': '2',
        'gps_access': '2',
        'recent_gids': recent_gids,
    }
    if refresh_type != '':
        params['refresh_type'] = refresh_type
    url = '/aweme/v1/web/familiar/feed/'
    # 网页端为 POST 空 body，使用 data={} 走 POST 签名，参数仍放在 query
    data, code = request_instance.getJSON(url, params, data={})
    if not data:
        logger.warning(f'朋友 feed 上游返回空响应 code={code}，请检查 cookie 登录态')
        return make_response(({
            'status_code': -1,
            'status_msg': '上游返回空数据，可能是登录态失效或触发风控',
            'cursor': 0,
            'data': [],
            'has_more': 0,
        }, code or 200))
    return make_response((data, code))


"""
@desc: 朋友页推荐好友列表
@url: /aweme/v1/web/user/recommend/
@param: uid 当前登录用户 id
@param: cursor 游标，首次 0，之后取响应 cursor
@param: count 每页数量，网页端为 12
"""


@api.route('/user/recommend/')
def get_user_recommend():
    uid = request.args.get('uid', '')
    cursor = request.args.get('cursor', '0')
    count = request.args.get('count', '12')
    params = {
        'uid': uid,
        'cursor': cursor,
        'count': count,
        'address_book_access': '2',
        'gps_access': '2',
        'recommend_type': '36',
    }
    url = '/aweme/v1/web/user/recommend/'
    data, code = request_instance.getJSON(url, params)
    if not data:
        return make_response(({
            'status_code': -1,
            'status_msg': '上游返回空数据',
            'user_list': [],
            'cursor': 0,
            'has_more': False,
        }, code or 200))
    return make_response((data, code))


"""
@desc: 朋友页移除推荐好友
@url: /aweme/v1/web/recommend/user/dislike/
@param: user_id 要移除的用户 id（兼容前端传 uid）
"""


@api.route('/recommend/user/dislike/', methods=['GET', 'POST'])
@api.route('/recommend/user/dislike', methods=['GET', 'POST'])
def dislike_recommend_user():
    payload = request.get_json(silent=True) if request.is_json else None
    source = payload if isinstance(payload, dict) else {}
    user_id = (
        request.args.get('user_id')
        or request.args.get('uid')
        or request.form.get('user_id')
        or request.form.get('uid')
        or source.get('user_id')
        or source.get('uid')
        or ''
    )
    params = {
        'user_id': user_id,
        'address_book_access': '2',
        'gps_access': '2',
        'recommend_type': '36',
    }
    url = '/aweme/v1/web/recommend/user/dislike'
    data, code = request_instance.getJSON(url, params)
    if not data:
        return make_response(({'status_code': -1, 'status_msg': '上游返回空数据'}, code or 200))
    return make_response((data, code))


"""
@desc: 稍后再看记录
@url: /aweme/v1/web/watchlater/list/
@param: offset 0
@param: list_type 0
@param: operate_type 0
"""


@api.route('/watchlater/list/')
def get_watchlater_list():
    offset = request.args.get('offset')
    list_type = request.args.get('list_type')
    operate_type = request.args.get('operate_type')
    url = '/aweme/v1/web/watchlater/list/'
    params = {
        'offset': offset,
        'list_type': list_type,
        'operate_type': operate_type,
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: at列表
@url: /aweme/v1/web/familiar/atlist/
@param: cursor 20
@param: count 20
@param: scene 2
@param: group_id 7586334306945207609
"""


@api.route('/familiar/atlist/')
def get_familiar_atlist():
    count = request.args.get('count')
    cursor = request.args.get('cursor')
    scene = request.args.get('scene')
    group_id = request.args.get('group_id')
    url = '/aweme/v1/web/familiar/atlist/'
    params = {
        'cursor': cursor,
        'count': count,
        'scene': scene,
        'group_id': group_id,
        'need_page': 'true'
    }
    return make_response(request_instance.getJSON(url, params))


"""
@desc: 获取qrcode
@url: /aweme/v1/web/fancy/qrcode/info/
@param: app_name aweme

post 参数
@param: schema_type 4
@param: object_id  75389470922 用户短id
@param  qrcode_type 1  二维码类型
"""


@api.route('/fancy/qrcode/info/')
def get_fancy_qrcode_info():
    app_name = request.args.get('app_name')
    object_id = request.args.get('object_id')
    schema_type = request.args.get('schema_type')
    qrcode_type = request.args.get('qrcode_type')
    url = '/aweme/v1/web/fancy/qrcode/info/'
    params = {
        'app_name': app_name,
    }
    data = {
        'app_name': app_name,
        'schema_type': schema_type,
        'object_id': object_id,
        'qrcode_type': qrcode_type
    }
    return make_response(request_instance.getJSON(url, params, data))


'''
@desc: 获取音乐下的视频列表
@url: /aweme/v1/web/music/aweme/
@param: music_id 音乐ID
@param: cursor 游标，默认 0
@param: count 数量，默认 10
'''


@api.route('/music/aweme/')
def get_music_aweme():
    music_id = request.args.get('music_id')
    if not music_id:
        return {'error': 'Missing music_id parameter'}, 400
    params = {
        'music_id': music_id,
        'cursor': request.args.get('cursor', '0'),
        'count': request.args.get('count', '10')
    }
    url = '/aweme/v1/web/music/aweme/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取短剧/系列详情
@url: /aweme/v1/web/series/detail/
@param: series_id 短剧/系列ID
'''


@api.route('/series/detail/')
@api.route('/series/detail')
def get_series_detail():
    series_id = request.args.get('series_id')
    if not series_id:
        return {'error': 'Missing series_id parameter'}, 400
    params = {
        'series_id': series_id,
        'req_from': request.args.get('req_from', 'channel_pc_web')
    }
    url = '/aweme/v1/web/series/detail/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取短剧/系列下的视频列表
@url: /aweme/v1/web/series/aweme/
@param: series_id 短剧/系列ID
@param: cursor 游标，默认 0
@param: count 数量，默认 12
'''


@api.route('/series/aweme/')
@api.route('/series/aweme')
def get_series_aweme():
    series_id = request.args.get('series_id')
    if not series_id:
        return {'error': 'Missing series_id parameter'}, 400
    params = {
        'series_id': series_id,
        'cursor': request.args.get('cursor', '0'),
        'count': request.args.get('count', '12'),
        'pull_type': request.args.get('pull_type', '2'),
        'source': request.args.get('source', 'playlet_homepage_hot')
    }
    for key in ('need_series_aweme_info', 'is_forced_update'):
        if request.args.get(key):
            params[key] = request.args.get(key)
    url = '/aweme/v1/web/series/aweme/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取用户社交关系计数（关注/粉丝等）
@url: /aweme/v1/web/social/count/
@param: sec_user_id 用户ID（可选）
@param: source 来源（可选；网页端侧边栏状态传 6，可返回 38/40/41/53 分组）
'''


@api.route('/social/count/')
def get_social_count():
    sec_user_id = request.args.get('sec_user_id')
    source = request.args.get('source')
    params = {}
    if sec_user_id:
        params['sec_user_id'] = sec_user_id
    if source:
        params['source'] = source
    url = '/aweme/v1/web/social/count/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取用户关注分类计数
@url: /aweme/v1/web/user/following/category/count/
@param: sec_user_id 用户ID（可选）
'''


@api.route('/user/following/category/count/')
def get_following_category_count():
    sec_user_id = request.args.get('sec_user_id')
    params = {}
    if sec_user_id:
        params['sec_user_id'] = sec_user_id
    url = '/aweme/v1/web/user/following/category/count/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取用户关注的作者列表
@url: /aweme/v1/web/user/following/author/
@param: sec_user_id 用户ID
@param: cursor 游标，默认 0
@param: count 数量，默认 10
'''


@api.route('/user/following/author/')
def get_following_author():
    sec_user_id = request.args.get('sec_user_id')
    if not sec_user_id:
        return {'error': 'Missing sec_user_id parameter'}, 400
    params = {
        'sec_user_id': sec_user_id,
        'cursor': request.args.get('cursor', '0'),
        'count': request.args.get('count', '10')
    }
    url = '/aweme/v1/web/user/following/author/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取用户创作者面板入口/权限信息
@url: /aweme/v1/web/user/dashboard/
'''


@api.route('/user/dashboard/')
def get_user_dashboard():
    url = '/aweme/v1/web/user/dashboard/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 获取当前登录用户设置
@url: /aweme/v1/web/user/settings/
'''


@api.route('/user/settings/')
def get_user_settings():
    url = '/aweme/v1/web/user/settings/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 获取默认首页/登录态设置信息（返回 set_info，含 landing_mode 等）
@url: /aweme/v1/web/get/user/settings/
'''


@api.route('/get/user/settings/')
def get_user_landing_settings():
    url = '/aweme/v1/web/get/user/settings/'
    params = {'channel': 'channel_pc_web'}
    return make_response(request_instance.getJSON(url, params))


def _parse_set_info_payload():
    """兼容 JSON / 表单提交，把 set_info 展开成网页端相同的 set_info[field]=value 查询参数。"""
    body = request.get_json(silent=True) if request.is_json else None
    source = body if isinstance(body, dict) else {}
    set_type = source.get('set_type') or request.form.get('set_type') or request.args.get('set_type')
    raw_info = source.get('set_info', request.form.get('set_info', request.args.get('set_info')))
    if isinstance(raw_info, str) and raw_info.strip():
        try:
            import json
            raw_info = json.loads(raw_info)
        except ValueError:
            raw_info = None
    info = {}
    if isinstance(raw_info, dict):
        info.update(raw_info)
    elif isinstance(raw_info, str) and raw_info.strip():
        # 网页端 sendBeacon 兼容：set_info={"landing_mode":1}
        try:
            import json
            parsed = json.loads(raw_info)
            if isinstance(parsed, dict):
                info.update(parsed)
        except ValueError:
            pass
    # 也允许直接以字段名提交（landing_mode / ai_entry_closed 等）
    direct_fields = (
        'landing_mode', 'quit_select_tab', 'record_show_window',
        'ignore_show_window', 'ai_entry_closed',
    )
    for field in direct_fields:
        if field in source:
            info.setdefault(field, source[field])
        elif field in request.form:
            info.setdefault(field, request.form[field])
        elif field in request.args:
            info.setdefault(field, request.args[field])
    return set_type, info


'''
@desc: 修改当前登录用户设置（默认首页 landing_mode / AI 入口 ai_entry_closed 等）
@url: /aweme/v1/web/set/user/settings
@method: POST
@param: set_type 设置类型（landing_mode / ai_entry_closed / quit_select_tab / ignore_show_window / record_show_window）
@param: set_info 设置内容对象或 JSON 字符串，例如 {"landing_mode": 1}
'''


@api.route('/set/user/settings', methods=['POST'])
@api.route('/set/user/settings/', methods=['POST'])
def set_user_settings():
    set_type, info = _parse_set_info_payload()
    if not set_type or not info:
        return {'error': 'Missing set_type or set_info parameter'}, 400
    # 与网页端一致：参数放在 query 中（set_info[field]=value&set_type=...），POST 空表单体
    params = {'set_type': set_type}
    for key, value in info.items():
        if value is None:
            continue
        params[f'set_info[{key}]'] = value
    url = '/aweme/v1/web/set/user/settings'
    return make_response(request_instance.getJSON(url, params, data={}))
