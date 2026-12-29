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

        def fake_getJSON(uri, params, data=None, live=None, web2=None, cache_ttl=None):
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
        instance.getJSON = lambda uri, params, data=None, live=None, web2=None, cache_ttl=None: ({}, 200)
        with mock.patch('utils.request.time.sleep'):
            data, code = instance.getJSONAuto('/aweme/v1/web/aweme/favorite/', {'sec_user_id': 'x'})
        self.assertEqual(data, {})
        self.assertEqual(code, 200)

    def test_get_json_auto_retries_after_empty_round(self):
        """第一轮两个域名都空时，应等待后补试一轮并返回有效数据"""
        calls = []

        def fake_getJSON(uri, params, data=None, live=None, web2=None, cache_ttl=None):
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
        Request._NEXT_URI_AT.clear()
        Request._NEXT_GLOBAL_AT = time.time() + 0.5
        try:
            with mock.patch('utils.request.time.sleep') as fake_sleep:
                instance._wait_for_slot('/aweme/v1/web/hot/search/list/')
            self.assertTrue(fake_sleep.called, '刚请求过其它接口时应等待全局间隔')
            self.assertGreaterEqual(fake_sleep.call_args[0][0], 0.4)
        finally:
            Request._NEXT_GLOBAL_AT = 0.0
            Request._NEXT_URI_AT.clear()

    def test_penalty_widens_interval_and_relax_recovers(self):
        """上游空响应时惩罚系数翻倍拉大间隔，成功后逐步回到 1"""
        Request._RATE_PENALTY = 1.0
        Request._NEXT_GLOBAL_AT = 0.0
        Request._NEXT_URI_AT.clear()
        instance = Request.__new__(Request)
        try:
            for _ in range(3):
                Request._penalize()
            self.assertAlmostEqual(Request._RATE_PENALTY, 8.0)
            # 拉大后的间隔：全局 0.15 * 8 = 1.2s
            with mock.patch('utils.request.time.sleep') as fake_sleep:
                instance._wait_for_slot('/aweme/v1/web/hot/search/list/')
            self.assertFalse(fake_sleep.called, '下一次请求的预约时刻尚未到达，首次调用不应等待')
            with mock.patch('utils.request.time.sleep') as fake_sleep:
                instance._wait_for_slot('/aweme/v1/web/hot/search/list/')
            self.assertGreaterEqual(fake_sleep.call_args[0][0], 1.2, '惩罚生效后应至少等待 1.2s')

            for _ in range(40):
                Request._relax()
            self.assertEqual(Request._RATE_PENALTY, 1.0, '连续成功后应恢复常态间隔')
        finally:
            Request._RATE_PENALTY = 1.0
            Request._NEXT_GLOBAL_AT = 0.0
            Request._NEXT_URI_AT.clear()

    def test_response_cache_hits_for_get_and_skips_write_uris(self):
        """GET 读接口在 TTL 内直接复用结果，写接口不缓存"""
        Request._RESPONSE_CACHE.clear()
        instance = Request.__new__(Request)
        instance.COOKIES = {}
        instance.HEADERS = {}
        instance.PARAMS = {}
        instance._cookie_version = 0
        calls = []

        class FakeResponse:
            status_code = 200
            text = '{"status_code": 0, "ok": true}'
            url = 'https://www.douyin.com/x'

            def json(self):
                return {'status_code': 0, 'ok': True}

        class FakeClient:
            def get(self, *args, **kwargs):
                calls.append(kwargs.get('params'))
                return FakeResponse()

        instance.client = FakeClient()
        instance.get_params = lambda params: dict(params)
        try:
            with mock.patch('utils.request.time.sleep'):
                first = instance.getJSON('/aweme/v1/web/hot/search/list/', {'cursor': '0'})
                second = instance.getJSON('/aweme/v1/web/hot/search/list/', {'cursor': '0'})
            self.assertEqual(first, second)
            self.assertEqual(len(calls), 1, '第二次应命中缓存，不再打上游')

            with mock.patch('utils.request.time.sleep'):
                instance.getJSON('/aweme/v1/web/danmaku/digg/', {'aweme_id': '1'})
                instance.getJSON('/aweme/v1/web/danmaku/digg/', {'aweme_id': '1'})
            self.assertEqual(len(calls), 3, '写接口不缓存，两次都要打上游')
        finally:
            Request._RESPONSE_CACHE.clear()

    def test_cache_key_ignores_locate_fields_and_host(self):
        """缓存键忽略 locate_query=false 时无影响的定位字段、空值，也不区分请求域名"""
        instance = Request.__new__(Request)
        base = {
            'sec_user_id': 'S', 'count': '24', 'max_cursor': '0', 'locate_query': 'false',
            'show_live_replay_strategy': '1', 'need_time_list': '0', 'time_list_query': '0',
            'publish_video_strategy_type': '2',
        }
        with_locate = dict(base, locate_item_id='7721648', locate_item_cursor='', forward_anchor_cursor=None)
        uri = '/aweme/v1/web/aweme/post/'

        key_plain = instance._cache_key(uri, base)
        key_locate = instance._cache_key(uri, with_locate)
        key_web2 = instance._cache_key(uri, with_locate, web2=True)
        self.assertEqual(key_plain, key_locate, '定位字段不应影响缓存键')
        self.assertEqual(key_plain, key_web2, '同一份 query 走不同域名应共用缓存')

        # 真正影响结果的参数必须区分：翻页游标不同就是不同缓存条目
        key_page2 = instance._cache_key(uri, dict(base, max_cursor='1792461600000'))
        self.assertNotEqual(key_plain, key_page2)

        # locate_query=true 时定位字段必须参与键
        key_locate_true = instance._cache_key(
            uri, dict(base, locate_query='true', locate_item_id='1'))
        key_locate_true2 = instance._cache_key(
            uri, dict(base, locate_query='true', locate_item_id='2'))
        self.assertNotEqual(key_locate_true, key_locate_true2)

    def test_prefetch_params_hit_frontend_cache_key(self):
        """主页预热用的参数要和前端真实请求构造出同一个缓存键，否则预热白做"""
        from api import user as user_api

        instance = Request.__new__(Request)
        uri = '/aweme/v1/web/aweme/post/'
        prefetch = user_api._post_params('SID')
        # 前端主页首屏实际带上的参数（含随机的 locate_item_id 和空值）
        frontend = {
            'sec_user_id': 'SID', 'count': '24', 'max_cursor': '0', 'locate_query': 'false',
            'locate_item_id': '7721648482746892133', 'show_live_replay_strategy': '1',
            'need_time_list': '0', 'time_list_query': '0', 'publish_video_strategy_type': '2',
            'forward_anchor_cursor': '', 'locate_item_cursor': None,
        }
        self.assertEqual(instance._cache_key(uri, prefetch), instance._cache_key(uri, frontend))


if __name__ == '__main__':
    unittest.main()
