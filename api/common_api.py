from . import api, make_response
from utils.request import Request
from flask import request, jsonify

request_instance = Request()  # 创建 Request 类的实例

'''
@desc: 底部栏推荐词
@url: aweme/v1/web/seo/inner/link/
'''


@api.route('/seo/inner/link/')
def get_seo_link():
    url = '/aweme/v1/web/seo/inner/link/'
    params = {
        'channel': 'channel_pc_web'
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取表情列表
@url： '/aweme/v1/web/emoji/list'
'''


@api.route('/emoji/list/')
def get_emoji_list():
    url = '/aweme/v1/web/emoji/list'
    params = {
        'channel': 'channel_pc_web'
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 自定义的表情或者收藏的
@url: /aweme/v1/web/im/resources/emoticon/trending
'''


@api.route('/im/resources/emoticon/trending')
def get_emoticon_list():
    url = '/aweme/v1/web/im/resources/emoticon/trending'
    cursor = request.args.get('cursor', '0')
    count = request.args.get('count', '80')
    params = {
        'cursor': cursor,
        'count': count
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 自定义/收藏表情列表
@url: /aweme/v1/web/im/resource/list/aggregation
'''


@api.route('/im/resource/list/aggregation')
def get_custom_sticker_list():
    url = '/aweme/v1/web/im/resource/list/aggregation'
    params = {
        'aid': 1128,
        'app_id': 1128,
        'scenes': 'CUSTOM_STICKER_PAGE',
        'custom_cursor': request.args.get('custom_cursor', '0'),
        'custom_page_size': request.args.get('custom_page_size', '20')
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 搜索表情
@url: /aweme/v1/web/im/resource/emoticon/search
'''


@api.route('/im/resource/emoticon/search')
def search_emoticon():
    url = '/aweme/v1/web/im/resource/emoticon/search'
    keyword = request.args.get('keyword', '').strip()
    if not keyword:
        return jsonify({'error': 'keyword is required'}), 400
    params = {
        'aid': 1128,
        'app_id': 1128,
        'keyword': keyword,
        'cursor': request.args.get('cursor', '0'),
        'need_effect': 0
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 搜索框热搜列表
@url: /aweme/v1/web/hot/search/list/
'''


@api.route('/hot/search/list/')
def get_hot_list():
    url = '/aweme/v1/web/hot/search/list/'
    params = {
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 精选页标签
@url： /aweme/v1/web/home/channel/setting/
'''


@api.route('/home/channel/setting/')
def get_channel_setting():
    url = '/aweme/v1/web/home/channel/setting/'
    params = {
        'channel': 'channel_pc_web'
    }
    return make_response(request_instance.getJSON(url, params))


'''
@desc: 获取当前查询用户设备信息
@url: /aweme/v1/web/query/user/
'''


@api.route('/query/user/')
def get_query_user():
    url = '/aweme/v1/web/query/user/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 获取当前请求的 IP 归属地
@url: /aweme/v1/web/query/ip/location/
'''


@api.route('/query/ip/location/')
def get_ip_location():
    url = '/aweme/v1/web/query/ip/location/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 获取省份列表
@url: /aweme/v1/web/area/province/list/
'''


@api.route('/area/province/list/')
def get_province_list():
    url = '/aweme/v1/web/area/province/list/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 获取放映厅剧场 banner
@url: /aweme/v1/web/lvideo/theater/banner/
'''


@api.route('/lvideo/theater/banner/')
def get_lvideo_theater_banner():
    url = '/aweme/v1/web/lvideo/theater/banner/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 获取放映厅活动列表
@url: /aweme/v1/web/lvideo/spring/list/
'''


@api.route('/lvideo/spring/list/')
def get_lvideo_spring_list():
    url = '/aweme/v1/web/lvideo/spring/list/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 获取 AB 实验参数
@url: /aweme/v1/web/ab/params/
'''


@api.route('/ab/params/')
def get_ab_params():
    url = '/aweme/v1/web/ab/params/'
    return make_response(request_instance.getJSON(url, {}))


'''
@desc: 放映厅分类影视 feed
@url: /aweme/v1/web/lvideo/theater/feed
@param: custom_album_type 1电影 2电视剧 3动画 4综艺 5纪录片
'''


@api.route('/lvideo/theater/feed/')
@api.route('/lvideo/theater/feed')
def get_lvideo_theater_feed():
    params = {
        'count': request.args.get('count', '12'),
        'custom_album_type': request.args.get('custom_album_type', '1'),
        'cursor': request.args.get('cursor', '0')
    }
    return make_response(request_instance.getJSON('/aweme/v1/web/lvideo/theater/feed', params))


'''
@desc: 短剧频道卡片 feed
@url: /aweme/v1/web/series/card/feed/
@param: offset, count
'''


@api.route('/series/card/feed/')
def get_series_card_feed():
    params = {
        'offset': request.args.get('offset', '0'),
        'count': request.args.get('count', '16')
    }
    return make_response(request_instance.getJSON('/aweme/v1/web/series/card/feed/', params))


'''
@desc: 放映厅相关推荐（更多节目）
@url: /aweme/v1/web/medium_related/feed/
'''


@api.route('/medium_related/feed/')
@api.route('/medium_related/feed')
def get_medium_related_feed():
    params = {}
    for key in ('album_id', 'album_type', 'related_aweme_id', 'related_rt', 'scene', 'cursor', 'count'):
        value = request.args.get(key)
        if value:
            params[key] = value
    if 'scene' not in params:
        params['scene'] = 'long_video'
    return make_response(request_instance.getJSON('/aweme/v1/web/medium_related/feed/', params))
