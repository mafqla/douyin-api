# -*- coding: utf-8 -*-
"""抖音消息通知接口（通知列表、未读数、详情、点赞列表、删除、点赞用户列表）。

上游路径：
  GET  /aweme/v1/web/notice/
  GET  /aweme/v1/web/notice/count/
  GET  /aweme/v1/web/notice/detail/
  GET  /aweme/v1/web/notice/digg/list/
  POST /aweme/v1/web/notice/del/
  GET  /aweme/v1/web/favorite/list/
"""
import json

from flask import request

from utils.request import Request
from . import api, make_response

request_instance = Request()

# 网页端通知分组 ID（与网页端「通知」侧边栏筛选菜单一致）；同时兼容直接传数字分组
NOTICE_GROUPS = {
    'all': '960',        # 全部消息（网页端侧边栏默认）
    'recommend': '961',  # 推荐
    'fans': '401',       # 新粉丝
    'mentions': '601',   # @我的
    'comments': '2',     # 评论
    'diggs': '3',        # 点赞
    'danmaku': '520',    # 弹幕
}


def _group_value():
    raw = (request.args.get('notice_group')
           or request.args.get('group')
           or '960')
    return NOTICE_GROUPS.get(str(raw).lower(), str(raw))


def _body_param(name, default=None):
    """POST 时兼容 JSON body / form / query 读取参数。"""
    if request.method == 'POST':
        body = request.get_json(silent=True) if request.is_json else request.form
        if body and name in body:
            return body.get(name)
    return request.args.get(name, default)


@api.route('/notice/')
def get_notice_list():
    """
    @desc: 获取当前登录账号的消息通知列表
    @url: /aweme/v1/web/notice/
    @param: notice_group 分组，默认 960（全部消息）；支持 all/recommend/fans/mentions/comments/diggs/danmaku
    @param: count 每页数量，默认 10
    @param: min_time / max_time 翻页游标（毫秒时间戳），首次传 0
    @param: is_new_notice 默认 1；is_mark_read 默认 1（设为 0 可避免把通知标记为已读）
    """
    params = {
        'is_new_notice': request.args.get('is_new_notice', '1'),
        'is_mark_read': request.args.get('is_mark_read', '1'),
        'notice_group': _group_value(),
        'count': request.args.get('count', '10'),
        'min_time': request.args.get('min_time', '0'),
        'max_time': request.args.get('max_time', '0'),
    }
    result = request_instance.getJSON('/aweme/v1/web/notice/', params)
    # 上游当前把通知放在 notice_list_v2，notice_list 恒为空；回填兼容字段
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], dict):
        data, status = result
        if not data.get('notice_list') and data.get('notice_list_v2'):
            data['notice_list'] = data['notice_list_v2']
        return make_response((data, status))
    return make_response(result)


@api.route('/notice/count/')
def get_notice_count():
    """
    @desc: 获取通知未读数（评论/@、点赞、粉丝等分区计数）
    @url: /aweme/v1/web/notice/count/
    @param: is_new_notice 默认 1；need_social_count 默认 1
    """
    params = {
        'is_new_notice': request.args.get('is_new_notice', '1'),
        'need_social_count': request.args.get('need_social_count', '1'),
    }
    return make_response(request_instance.getJSON('/aweme/v1/web/notice/count/', params))


@api.route('/notice/detail/')
def get_notice_detail():
    """
    @desc: 获取通知详情（网页端按 id_list 批量查询）
    @url: /aweme/v1/web/notice/detail/
    @param: id_list JSON 数组字符串，如 [{"notice_id_str":"<nid_str>","type":0}]
    @param: notice_id_str 单条通知 ID（兼容旧调用，自动拼装成 id_list）
    """
    id_list = request.args.get('id_list')
    if not id_list:
        notice_id = (request.args.get('notice_id_str')
                     or request.args.get('notice_id'))
        if not notice_id:
            return {'error': 'Missing id_list or notice_id_str parameter'}, 400
        id_list = json.dumps([{'notice_id_str': notice_id, 'type': 0}],
                             separators=(',', ':'))
    params = {'id_list': id_list}
    return make_response(request_instance.getJSON('/aweme/v1/web/notice/detail/', params))


@api.route('/notice/digg/list/')
def get_notice_digg_list():
    """
    @desc: 获取某条点赞通知下的点赞用户列表
    @url: /aweme/v1/web/notice/digg/list/
    @param: notice_id 点赞通知 ID（必填，注意参数名是 notice_id，不是 notice_id_str）
    @param: count 每页数量，默认 20；max_time / min_time 翻页游标，首次传 0
    @param: notice_type 通知类型，网页端固定传 0
    """
    notice_id = request.args.get('notice_id')
    if not notice_id:
        return {'error': 'Missing notice_id parameter (use nid_str from notice list)'}, 400
    params = {
        'is_new_notice': request.args.get('is_new_notice', '1'),
        'is_mark_read': request.args.get('is_mark_read', '1'),
        'notice_id': notice_id,
        'count': request.args.get('count', '20'),
        'max_time': request.args.get('max_time', '0'),
        'min_time': request.args.get('min_time', '0'),
        'notice_type': request.args.get('notice_type', '0'),
    }
    return make_response(request_instance.getJSON('/aweme/v1/web/notice/digg/list/', params))


@api.route('/favorite/list/')
def get_favorite_list():
    """
    @desc: 获取某条作品通知（点赞通知）下的点赞用户列表（通知侧边栏点开「赞了你的作品」时使用）
    @url: /aweme/v1/web/favorite/list/
    @param: item_id 作品 ID（必填，来自通知列表的 aweme_id）
    @param: count 每页数量，默认 50（与网页端一致）
    @param: min_cursor / max_cursor 翻页游标，首次传 0
    """
    item_id = request.args.get('item_id')
    if not item_id:
        return {'error': 'Missing item_id parameter'}, 400
    params = {
        'item_id': item_id,
        'count': request.args.get('count', '50'),
        'min_cursor': request.args.get('min_cursor', '0'),
        'max_cursor': request.args.get('max_cursor', '0'),
    }
    return make_response(request_instance.getJSON('/aweme/v1/web/favorite/list/', params))


@api.route('/notice/del/', methods=['POST'])
def delete_notice():
    """
    @desc: 删除一条通知（⚠️ 写操作，请谨慎调用）
    @url: /aweme/v1/web/notice/del/
    @param: notice_id_str 通知 ID（必填）
    @param: action_type 删除动作类型，默认 0
    """
    notice_id = _body_param('notice_id_str')
    if not notice_id:
        return {'error': 'Missing notice_id_str parameter'}, 400
    data = {
        'action_type': _body_param('action_type', '0') or '0',
        'notice_id_str': notice_id,
    }
    return make_response(request_instance.getJSON('/aweme/v1/web/notice/del/', {}, data=data))