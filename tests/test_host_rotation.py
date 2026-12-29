"""域名轮换与失效切换的单元测试（不发真实请求）"""
import time
import unittest
from unittest import mock

from utils.request import Request


class TestHostRotation(unittest.TestCase):
    """测试 Request 在 www / www-hj(web2) 之间的轮换与冷却逻辑"""

    def setUp(self):
        """每个用例重置类级状态，避免相互影响"""
        Request._HOST_CURSOR.clear()
        Request._HOST_BLOCK_UNTIL.clear()
        Request._HOST_OK.clear()

    def tearDown(self):
        Request._HOST_CURSOR.clear()
        Request._HOST_BLOCK_UNTIL.clear()
        Request._HOST_OK.clear()

    def test_cursor_alternates_between_hosts(self):
        """同一接口连续两次请求应轮换域名"""
        uri = '/aweme/v1/web/aweme/post/'
        first = Request._host_candidates(uri)
        second = Request._host_candidates(uri)
        self.assertEqual(first, ['www', 'web2'])
        self.assertEqual(second, ['web2', 'www'])

    def test_failed_host_is_skipped_in_cooldown(self):
        """某域名返回空数据后，冷却期内不再优先使用"""
        uri = '/aweme/v1/web/aweme/favorite/'
        Request._mark_host_failed(uri, 'www')
        self.assertEqual(Request._host_candidates(uri), ['web2'])

    def test_both_hosts_cooldown_still_returns_one(self):
        """两个域名都在冷却时，仍然返回一个可尝试的域名（避免接口直接失败）"""
        uri = '/aweme/v1/web/locate/post/'
        Request._mark_host_failed(uri, 'www')
        Request._mark_host_failed(uri, 'web2')
        with mock.patch('utils.request.time.sleep'):
            self.assertEqual(len(Request._host_candidates(uri)), 1)

    def test_mark_ok_clears_cooldown(self):
        """域名恢复成功后要清掉冷却记录"""
        uri = '/aweme/v1/web/aweme/post/'
        Request._HOST_BLOCK_UNTIL[(uri, 'web2')] = time.time() + 100
        Request._mark_host_ok(uri, 'web2')
        self.assertNotIn((uri, 'web2'), Request._HOST_BLOCK_UNTIL)
        self.assertIn('web2', Request._HOST_OK)

    def test_response_ok_detects_empty_body(self):
        """200 + 空 body / 非 200 视为该域名不可用；status_code 非 0 属于上游业务错误，不算域名问题"""
        self.assertFalse(Request._response_ok(({}, 200)))
        self.assertFalse(Request._response_ok(({'status_code': 0}, 500)))
        # 参数/Uid 错误不是域名失效，不应触发切换
        self.assertTrue(Request._response_ok(({'status_code': 2, 'status_msg': 'UserId不合法'}, 200)))
        self.assertTrue(Request._response_ok(({'status_code': 0, 'aweme_list': []}, 200)))
        # 传 validator 时以 validator 为准（如 profile/other 必须带 user）
        self.assertFalse(Request._response_ok(
            ({'status_code': 2, 'status_msg': 'UserId不合法'}, 200),
            validator=lambda d: bool(d.get('user'))))
        self.assertTrue(Request._response_ok(
            ({'status_code': 2, 'user': {'nickname': 'x'}}, 200),
            validator=lambda d: bool(d.get('user'))))

    def test_get_json_auto_falls_back_to_second_host(self):
        """第一个域名返回空数据时，应自动换另一个域名并返回有效结果"""
        calls = []
        instance = Request.__new__(Request)  # 跳过 __init__（不读 cookie / 不初始化签名）

        def fake_getJSON(uri, params, data=None, live=None, web2=None):
            calls.append(web2)
            if web2:
                return ({'status_code': 0, 'aweme_list': [{'aweme_id': '1'}]}, 200)
            return ({}, 200)

        instance.getJSON = fake_getJSON
        with mock.patch('utils.request.time.sleep'):
            data, code = instance.getJSONAuto('/aweme/v1/web/aweme/post/', {'sec_user_id': 'x'})

        self.assertEqual(code, 200)
        self.assertEqual(len(data.get('aweme_list')), 1)
        self.assertEqual(calls, [False, True])  # 先 www（web2=False），失败后切 web2（True）
        self.assertIn(('/aweme/v1/web/aweme/post/', 'www'), Request._HOST_BLOCK_UNTIL)

    def test_get_json_auto_returns_last_result_when_both_fail(self):
        """两个域名都失败时返回最后一次结果，交给接口层提示"""
        instance = Request.__new__(Request)
        instance.getJSON = lambda uri, params, data=None, live=None, web2=None: ({}, 200)
        with mock.patch('utils.request.time.sleep'):
            data, code = instance.getJSONAuto('/aweme/v1/web/aweme/favorite/', {'sec_user_id': 'x'})
        self.assertEqual(data, {})
        self.assertEqual(code, 200)

    def test_get_json_auto_retries_after_empty_round(self):
        """第一轮两个域名都空时，应等待后补试一轮并返回有效数据"""
        calls = []

        def fake_getJSON(uri, params, data=None, live=None, web2=None):
            calls.append(web2)
            if len(calls) >= 3:  # 第一轮两次都空，补试时成功
                return ({'status_code': 0, 'aweme_list': [{'aweme_id': '2'}]}, 200)
            return ({}, 200)

        instance = Request.__new__(Request)
        instance.getJSON = fake_getJSON
        with mock.patch('utils.request.time.sleep'):
            data, code = instance.getJSONAuto('/aweme/v1/web/aweme/post/', {'sec_user_id': 'x'})

        self.assertEqual(code, 200)
        self.assertEqual(len(data.get('aweme_list')), 1)
        self.assertEqual(len(calls), 3)

    def test_throttle_applies_across_different_uris(self):
        """不同接口连续请求也要满足全局最小间隔，避免多接口连发被风控"""
        instance = Request.__new__(Request)
        Request._LAST_URI_AT.clear()
        Request._LAST_REQUEST_AT = time.time()
        try:
            with mock.patch('utils.request.time.sleep') as fake_sleep:
                instance._wait_for_slot('/aweme/v1/web/hot/search/list/')
            self.assertTrue(fake_sleep.called, '刚请求过其它接口时应等待全局间隔')
        finally:
            Request._LAST_REQUEST_AT = 0.0
            Request._LAST_URI_AT.clear()


if __name__ == '__main__':
    unittest.main()
