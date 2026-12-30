from . import api, make_response
from utils.request import Request
from flask import request

request_instance = Request()  # 创建 Request 类的实例

'''
@desc: 搜索
@url: /aweme/v1/web/general/search/single/
@param: keyword 关键词
@param: offset 游标
@param: count 默认 15
@param： filter_selected  {
  /**
   * 指定排序方式。
   * 0 - 综合排序
   * 1 - 最新发布
   * 3 - 最多点赞
   */
  sort_type?: 0 | 1 | 3

  /**
   * 指定发布时间的范围。
   * 0 - 不限
   * 1 - 一天内
   * 7 - 一周内
   * 180 - 半年内
   */
  public_time?: 0 | 1 | 7 | 180

  /**
   * 指定视频时长的筛选条件。
   * "" - 不限
   * "0-1" - 1分钟以下
   * "1-5" - 1-5分钟
   * "5-10000" - 5分钟以上
   */
  filter_duration?: '' | '0-1' | '1-5' | '5-10000'

  /**
   * 指定搜索范围。
   * "0" - 不限
   * "3" - 关注的人
   * "1" - 最近看过
   * "2" - 还未看过
   */
  search_range?: '0' | '3' | '1' | '2'

  /**
   * 指定内容类型。
   * "0" - 不限
   * "1" - 视频
   * "2" - 图文
   */
  content_type?: '0' | '1' | '2'
}
@param: is_filter_search = 1 | 0
@param: list_type= single | multi
stream/
'''


@api.route('/general/search/single/')
def get_search():
    keyword = request.args.get('keyword')
    offset = request.args.get('offset', '0')
    count = request.args.get('count', '10')
    filter_selected = request.args.get('filter_selected')
    is_filter_search = request.args.get('is_filter_search', '0')
    list_type = request.args.get('list_type', 'single')
    url = '/aweme/v1/web/general/search/single/'
    params = {
        'channel': 'channel_pc_web',
        'search_channel': request.args.get('search_channel') or 'aweme_general',
        'enable_history': '1',
        'keyword': keyword,
        'search_source': request.args.get('search_source') or 'normal_search',
        'query_correct_type': '1',
        'is_filter_search': is_filter_search,
        'from_group_id': request.args.get('from_group_id', ''),
        'disable_rs': '0',
        'offset': offset,
        'count': count,
        'need_filter_settings': '1',
        'list_type': list_type
    }
    if str(is_filter_search) == '1' and filter_selected:
        params['filter_selected'] = filter_selected
    search_id = request.args.get('search_id')
    if search_id:
        params['search_id'] = search_id

    return make_response(request_instance.getJSON(url, params))


def _build_search_params(default_channel, default_count, default_list_type='single'):
    """按抖音网页端真实搜索请求组装参数（视频/用户/直播共用）。"""
    is_filter_search = request.args.get('is_filter_search', '0')
    params = {
        'channel': request.args.get('channel') or 'channel_pc_web',
        'search_channel': request.args.get('search_channel') or default_channel,
        'enable_history': '1',
        'keyword': request.args.get('keyword'),
        'search_source': request.args.get('search_source') or 'normal_search',
        'query_correct_type': request.args.get('query_correct_type', '1'),
        'is_filter_search': is_filter_search,
        'from_group_id': request.args.get('from_group_id', ''),
        'disable_rs': '0',
        'offset': request.args.get('offset', '0'),
        'count': request.args.get('count', default_count),
        'need_filter_settings': '1',
        'list_type': request.args.get('list_type') or default_list_type,
        'pc_search_top_1_params': '{"enable_ai_search_top_1":1}'
    }
    filter_selected = request.args.get('filter_selected')
    if str(is_filter_search) == '1' and filter_selected:
        params['filter_selected'] = filter_selected
    search_id = request.args.get('search_id')
    if search_id:
        params['search_id'] = search_id
    return params


'''
@desc: 搜索 - 视频 tab
@url: /aweme/v1/web/search/item/
@param: keyword 关键词
@param: offset 游标，默认 0
@param: count 数量，默认 20
@param: list_type single | multi
@param: is_filter_search 0 | 1
@param: filter_selected 筛选 JSON 字符串
'''


@api.route('/search/item/')
def get_search_video():
    url = '/aweme/v1/web/search/item/'
    params = _build_search_params('aweme_video_web', '20')
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 搜索 - 用户 tab
@url: /aweme/v1/web/discover/search/
@param: keyword 关键词
@param: offset 游标，默认 0
@param: count 数量，默认 12
@param: list_type single | multi
'''


@api.route('/discover/search/')
def get_search_user():
    url = '/aweme/v1/web/discover/search/'
    params = _build_search_params('aweme_user_web', '12')
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 搜索 - 直播 tab
@url: /aweme/v1/web/live/search/
@param: keyword 关键词
@param: offset 游标，默认 0
@param: count 数量，默认 15
@param: list_type single | multi
'''


@api.route('/live/search/')
def get_search_live():
    url = '/aweme/v1/web/live/search/'
    is_filter_search = request.args.get('is_filter_search', '0')
    # 直播 tab 在抖音网页端是通过切换 tab 进入的，必须带 search_source=switch_tab，
    # 否则上游会返回 search_nil_info.search_nil_type=verify_check（并把整个搜索会话拖入校验冷却）。
    params = {
        'device_platform': request.args.get('device_platform') or 'webapp',
        'aid': request.args.get('aid') or '6383',
        'channel': request.args.get('channel') or 'channel_pc_web',
        'search_channel': request.args.get('search_channel') or 'aweme_live',
        'search_source': request.args.get('search_source') or 'switch_tab',
        'query_correct_type': request.args.get('query_correct_type') or '1',
        'need_filter_settings': '1',
        'list_type': request.args.get('list_type') or 'single',
        'keyword': request.args.get('keyword'),
        'offset': request.args.get('offset') or '0',
        'count': request.args.get('count') or '15',
        'os_version': request.args.get('os_version') or '10',
    }
    filter_selected = request.args.get('filter_selected')
    if str(is_filter_search) == '1' and filter_selected:
        params['is_filter_search'] = '1'
        params['filter_selected'] = filter_selected
    search_id = request.args.get('search_id')
    if search_id:
        params['search_id'] = search_id
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取推荐词
@url: '/aweme/v1/web/api/suggest_words/'
@param: query 查询词
@param: count 数量
@param: from_group_id 从视频信息中获取
'''


@api.route('/api/suggest_words/')
def get_suggest_words():
    query = request.args.get('query')
    count = request.args.get('count')
    from_group_id = request.args.get('from_group_id')
    url = '/aweme/v1/web/api/suggest_words/'
    params = {
        'count': count,
        'business_id': '30068'
    }
    if from_group_id is not None and from_group_id != '':
        params['from_group_id'] = from_group_id
    if query is not None and query != '':
        params['query'] = query

    return make_response(request_instance.getJSON(url, params))


"""
@desc: 搜索推荐
@url: aweme/v1/web/search/sug
@param: keyword
@param: source
@param: from_group_id
"""


@api.route('/search/sug/')
def get_search_sug():
    keyword = request.args.get('keyword')
    source = request.args.get('source') or 'aweme_video_web'
    from_group_id = request.args.get('from_group_id')
    url = '/aweme/v1/web/search/sug/'
    params = {
        'keyword': keyword,
        'source': source
    }
    if from_group_id:
        params['from_group_id'] = from_group_id
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 话题/挑战搜索
@url: /aweme/v1/web/challenge/search/
@param: keyword 关键词
@param: cursor 游标，默认 0
@param: count 数量，默认 10
'''


@api.route('/challenge/search/')
def get_challenge_search():
    keyword = request.args.get('keyword')
    if not keyword:
        return {'error': 'Missing keyword parameter'}, 400
    params = {
        'keyword': keyword,
        'cursor': request.args.get('cursor', '0'),
        'count': request.args.get('count', '10'),
        'search_source': request.args.get('search_source', 'challenge'),
        'query_correct_type': request.args.get('query_correct_type', '1')
    }
    url = '/aweme/v1/web/challenge/search/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取话题详情
@url: /aweme/v1/web/challenge/detail/
@param: ch_id 话题ID（话题搜索结果的 challenge_info.cid）
'''


@api.route('/challenge/detail/')
def get_challenge_detail():
    ch_id = request.args.get('ch_id') or request.args.get('cid')
    if not ch_id:
        return {'error': 'Missing ch_id parameter'}, 400
    params = {
        'ch_id': ch_id,
        'source': request.args.get('source', 'channel_pc_web')
    }
    url = '/aweme/v1/web/challenge/detail/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取话题下的视频列表
@url: /aweme/v1/web/challenge/aweme/
@param: ch_id 话题ID
@param: cursor 游标，默认 0
@param: offset 偏移量，默认 0
@param: count 数量，默认 12
@param: query_type 查询类型，默认 0
@param: sort_type 排序类型，默认 0
'''


@api.route('/challenge/aweme/')
def get_challenge_aweme():
    ch_id = request.args.get('ch_id') or request.args.get('cid')
    if not ch_id:
        return {'error': 'Missing ch_id parameter'}, 400
    cursor = request.args.get('cursor', '0')
    params = {
        'ch_id': ch_id,
        'cursor': cursor,
        'offset': request.args.get('offset', cursor),
        'count': request.args.get('count', '12'),
        'query_type': request.args.get('query_type', '0'),
        'sort_type': request.args.get('sort_type', '0')
    }
    url = '/aweme/v1/web/challenge/aweme/'
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取热搜词相关视频列表
@url: /aweme/v1/web/hot/search/video/list/
@param: keyword 热搜词
@param: sentence_id 热搜词 sentence_id（来自热搜列表）
@param: cursor 游标，默认 0
@param: count 数量，默认 10
'''


@api.route('/hot/search/video/list/')
def get_hot_search_video_list():
    keyword = request.args.get('keyword')
    sentence_id = request.args.get('sentence_id')
    if not keyword and not sentence_id:
        return {'error': 'Missing keyword or sentence_id parameter'}, 400
    params = {
        'keyword': keyword or '',
        'sentence_id': sentence_id or '',
        'cursor': request.args.get('cursor', '0'),
        'offset': request.args.get('offset', request.args.get('cursor', '0')),
        'count': request.args.get('count', '10')
    }
    url = '/aweme/v1/web/hot/search/video/list/'
    return make_response(request_instance.getJSON(url, params))
