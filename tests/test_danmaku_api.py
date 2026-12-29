# -*- coding: utf-8 -*-
"""弹幕相关接口单元测试（mock 上游请求，不依赖真实 Cookie / 网络，不发送真实弹幕）。"""
import unittest
from unittest.mock import patch

from app import app
from api import video as video_api


class TestDanmakuAPI(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def _mock_getjson(self, payload=None, status=200):
        payload = payload if payload is not None else {'status_code': 0}
        patcher = patch.object(
            video_api.request_instance, 'getJSON', return_value=(payload, status)
        )
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    # ==================== list ====================

    def test_list_missing_item_id(self):
        mock = self._mock_getjson()
        resp = self.client.get('/aweme/v1/web/danmaku/list/')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('item_id', resp.get_json()['error'])
        mock.assert_not_called()

    def test_list_params(self):
        mock = self._mock_getjson({'status_code': 0, 'danmaku_list': []})
        resp = self.client.get(
            '/aweme/v1/web/danmaku/list/?item_id=123&offset=20&count=10'
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/danmaku/list/')
        self.assertEqual(params['item_id'], '123')
        self.assertEqual(params['group_id'], '123')
        self.assertEqual(params['offset'], '20')
        self.assertEqual(params['count'], '10')
        self.assertEqual(params['app_name'], 'aweme_pc')
        self.assertEqual(params['format'], 'json')

    # ==================== get_v2 ====================

    def test_get_v2_missing_item_id(self):
        mock = self._mock_getjson()
        resp = self.client.get('/aweme/v1/web/danmaku/get_v2/')
        self.assertEqual(resp.status_code, 400)
        mock.assert_not_called()

    def test_get_v2_default_params(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'danmaku_list': [{'danmaku_id': '1', 'text': '测试'}],
            'total': 10,
        })
        resp = self.client.get('/aweme/v1/web/danmaku/get_v2/?item_id=123')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['total'], 10)
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/danmaku/get_v2/')
        self.assertEqual(params['item_id'], '123')
        self.assertEqual(params['group_id'], '123')
        self.assertEqual(params['duration'], '60000')
        self.assertEqual(params['start_time'], '0')
        self.assertEqual(params['end_time'], '60000')
        self.assertEqual(params['has_total'], '0')
        self.assertEqual(params['total'], '0')
        self.assertEqual(params['format'], 'json')
        self.assertEqual(params['app_name'], 'aweme_pc')

    def test_get_v2_segment_params(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'danmaku_list': [],
            'start_time': 32000,
            'end_time': 64000,
        })
        resp = self.client.get(
            '/aweme/v1/web/danmaku/get_v2/'
            '?item_id=123&duration=346000&start_time=32000&end_time=64000'
            '&has_total=0&total=10'
        )
        self.assertEqual(resp.status_code, 200)
        _, params = mock.call_args.args[:2]
        self.assertEqual(params['duration'], '346000')
        self.assertEqual(params['start_time'], '32000')
        self.assertEqual(params['end_time'], '64000')
        self.assertEqual(params['total'], '10')

    # ==================== conf ====================

    def test_conf_get_missing_aweme_id(self):
        mock = self._mock_getjson()
        resp = self.client.get('/aweme/v1/web/danmaku/conf/get/')
        self.assertEqual(resp.status_code, 400)
        mock.assert_not_called()

    def test_conf_get_params(self):
        mock = self._mock_getjson({'status_code': 0, 'conf_list': []})
        resp = self.client.get(
            '/aweme/v1/web/danmaku/conf/get/?aweme_id=123&conf_end_type=4'
            '&hardware_concurrency=8'
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/danmaku/conf/get/')
        self.assertEqual(params['aweme_id'], '123')
        self.assertEqual(params['conf_end_type'], '4')
        self.assertEqual(params['hardware_concurrency'], '8')

    def test_conf_set_missing_item_id(self):
        mock = self._mock_getjson()
        resp = self.client.post(
            '/aweme/v1/web/danmaku/conf/set/', data={'opacity': 80}
        )
        self.assertEqual(resp.status_code, 400)
        mock.assert_not_called()

    def test_conf_set_forwards_form_fields(self):
        mock = self._mock_getjson({'status_code': 0})
        resp = self.client.post(
            '/aweme/v1/web/danmaku/conf/set/',
            data={
                'item_id': '123',
                'opacity': '80',
                'font_size': '2',
                'speed': '3',
                'region': '5',
                'simplified_mode_switch': '0',
                'switch': 'true',
            },
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        data = mock.call_args.kwargs['data']
        self.assertEqual(url, '/aweme/v1/web/danmaku/conf/set/')
        self.assertEqual(params['item_id'], '123')
        self.assertEqual(params['conf_end_type'], '4')
        self.assertEqual(data['opacity'], '80')
        self.assertEqual(data['font_size'], '2')
        self.assertEqual(data['speed'], '3')
        self.assertEqual(data['region'], '5')
        self.assertEqual(data['switch'], 'true')

    def test_conf_set_accepts_json(self):
        mock = self._mock_getjson({'status_code': 0})
        resp = self.client.post(
            '/aweme/v1/web/danmaku/conf/set/',
            json={'item_id': '123', 'font_size': 3, 'switch': False},
        )
        self.assertEqual(resp.status_code, 200)
        data = mock.call_args.kwargs['data']
        self.assertEqual(data['font_size'], 3)
        self.assertEqual(data['switch'], False)

    # ==================== post_v2 ====================

    def test_post_missing_item_id(self):
        mock = self._mock_getjson()
        resp = self.client.post(
            '/aweme/v1/web/danmaku/post_v2/', data={'text': 'hello'}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('item_id', resp.get_json()['error'])
        mock.assert_not_called()

    def test_post_missing_text(self):
        mock = self._mock_getjson()
        resp = self.client.post(
            '/aweme/v1/web/danmaku/post_v2/', data={'item_id': '123', 'text': '  '}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('text', resp.get_json()['error'])
        mock.assert_not_called()

    def test_post_forwards_form_fields(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'danmaku_id': '999',
            'status_msg': '',
        })
        resp = self.client.post(
            '/aweme/v1/web/danmaku/post_v2/',
            data={
                'item_id': '123',
                'offset_time': '15320',
                'text': '  测试弹幕  ',
                'user_id': 'u1',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['danmaku_id'], '999')
        url, params = mock.call_args.args[:2]
        data = mock.call_args.kwargs['data']
        self.assertEqual(url, '/aweme/v1/web/danmaku/post_v2/')
        self.assertEqual(params['item_id'], '123')
        self.assertEqual(params['offset_time'], '15320')
        self.assertEqual(params['text'], '测试弹幕')
        self.assertEqual(params['user_id'], 'u1')
        self.assertEqual(data, params)

    def test_post_accepts_json(self):
        mock = self._mock_getjson({'status_code': 0, 'danmaku_id': '1000'})
        resp = self.client.post(
            '/aweme/v1/web/danmaku/post_v2/',
            json={
                'item_id': '123',
                'offset_time': 1000,
                'text': 'json 弹幕',
                'user_id': 'u1',
            },
        )
        self.assertEqual(resp.status_code, 200)
        _, params = mock.call_args.args[:2]
        self.assertEqual(params['offset_time'], '1000')
        self.assertEqual(params['text'], 'json 弹幕')
        self.assertEqual(params['user_id'], 'u1')


# ==================== digg ====================

    def test_digg_missing_params(self):
        mock = self._mock_getjson()
        resp = self.client.get('/aweme/v1/web/danmaku/digg/?danmaku_id=1')
        self.assertEqual(resp.status_code, 400)
        mock.assert_not_called()

    def test_digg_forwards_params(self):
        mock = self._mock_getjson({'status_code': 0})
        resp = self.client.get(
            '/aweme/v1/web/danmaku/digg/?danmaku_id=99&aweme_id=123&action_type=1'
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/danmaku/digg/')
        self.assertEqual(params['danmaku_id'], '99')
        self.assertEqual(params['aweme_id'], '123')
        self.assertEqual(params['action_type'], '1')
        self.assertEqual(params['enter_from'], 'video_detail')
        self.assertEqual(params['previous_page'], 'video_detail')
        self.assertIsNone(mock.call_args.kwargs.get('data'))

    # ==================== delete_v2 ====================

    def test_delete_missing_danmaku_id(self):
        mock = self._mock_getjson()
        resp = self.client.post('/aweme/v1/web/danmaku/delete_v2/', data={})
        self.assertEqual(resp.status_code, 400)
        mock.assert_not_called()

    def test_delete_forwards_form_fields(self):
        mock = self._mock_getjson({'status_code': 0})
        resp = self.client.post(
            '/aweme/v1/web/danmaku/delete_v2/',
            json={'danmaku_id': '99', 'user_type': 1},
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        data = mock.call_args.kwargs['data']
        self.assertEqual(url, '/aweme/v1/web/danmaku/delete_v2/')
        self.assertEqual(params['danmaku_id'], '99')
        self.assertEqual(params['user_type'], '1')
        self.assertEqual(params['app_name'], 'aweme_pc')
        self.assertEqual(params['format'], 'json')
        self.assertEqual(data, params)

    # ==================== report ====================

    def test_report_missing_reason(self):
        mock = self._mock_getjson()
        resp = self.client.post(
            '/aweme/v1/web/danmaku/report/', data={'danmaku_id': '99'}
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('reason', resp.get_json()['error'])
        mock.assert_not_called()

    def test_report_forwards_payload(self):
        mock = self._mock_getjson({'status_code': 0})
        resp = self.client.post(
            '/aweme/v1/web/danmaku/report/',
            json={
                'danmaku_id': '99',
                'aweme_id': '123',
                'reason': '垃圾广告',
                'content': '引流广告',
                'danmaku_user_id': 'u1',
            },
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        data = mock.call_args.kwargs['data']
        self.assertEqual(url, '/aweme/v1/report/submit/')
        self.assertEqual(params, {})
        self.assertEqual(data['object_id'], '99')
        self.assertEqual(data['report_type'], 'danmaku')
        self.assertEqual(data['reason'], '垃圾广告')
        self.assertEqual(data['reason_text'], '引流广告')
        self.assertEqual(data['app_id'], '6383')
        report_data = __import__('json').loads(data['report_data'])
        self.assertEqual(report_data['aweme_id'], '123')
        self.assertEqual(report_data['danmaku_user_id'], 'u1')
        self.assertEqual(report_data['object_type'], 'danmaku')


if __name__ == '__main__':
    unittest.main()
