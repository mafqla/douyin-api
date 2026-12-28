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
    offset = request.args.get('offset')
    count = request.args.get('count')
    filter_selected = request.args.get('filter_selected')
    is_filter_search = request.args.get('is_filter_search')
    list_type = request.args.get('list_type')
    url = '/aweme/v1/web/general/search/single/'
    params = {
        'search_channel': 'aweme_general',
        'enable_history': 'enable_history',
        'keyword': keyword,
        'query_correct_type': '1',
        'offset': offset,
        'count': count,
        'need_filter_settings': 'need_filter_settings',
        'list_type': list_type
    }
    if str(is_filter_search) == '1' and filter_selected:
        params['filter_selected'] = filter_selected

    print(params)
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
    source = request.args.get('source')
    from_group_id = request.args.get('from_group_id')
    url = '/aweme/v1/web/search/sug/'
    params = {
        'keyword': keyword,
        'source': 'aweme_video_web',
        'from_group_id': '7585517202867047720'
    }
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
