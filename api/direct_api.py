from flask import Blueprint
from utils.request import Request

# 创建直接访问API蓝图，不带前缀
direct_api = Blueprint('direct_api', __name__)

request_instance = Request()

"""
直接访问API接口 - 无前缀版本
"""


@direct_api.route('/webcast/web/feed/follow/')
def get_live_feed_follow():
    """
    @desc: 获取直播关注feed
    @param: scene (默认值: aweme_pc_follow_top)
    @url: 实际访问路径: /webcast/web/feed/follow/ (无前缀)
    """
    from flask import request

    scene = request.args.get('scene')
    if not scene:
        # 如果没有提供scene参数，默认使用aweme_pc_follow_top
        scene = 'aweme_pc_follow_top'

    url = '/webcast/web/feed/follow/'
    params = {
        'scene': scene
    }
    from . import make_response
    return make_response(request_instance.getJSON(url, params))


# 登录接口无前缀别名（与抖音上游 passport 路径一致）
from .login import (
    get_passport_qrcode_impl,
    check_qrconnect_impl,
    get_passport_account_info_impl,
    send_passport_code_impl,
    passport_sms_login_impl,
)


@direct_api.route('/passport/web/get_qrcode/')
def direct_get_passport_qrcode():
    return get_passport_qrcode_impl()


@direct_api.route('/passport/web/check_qrconnect/')
def direct_check_passport_qrconnect():
    return check_qrconnect_impl()


@direct_api.route('/passport/account/info/v2/')
def direct_get_passport_account_info():
    return get_passport_account_info_impl()


@direct_api.route('/passport/web/send_code/', methods=['POST'])
def direct_send_passport_sms_code():
    return send_passport_code_impl()


@direct_api.route('/passport/web/sms_login/', methods=['POST'])
def direct_passport_sms_login():
    return passport_sms_login_impl()