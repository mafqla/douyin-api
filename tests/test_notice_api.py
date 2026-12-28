# -*- coding: utf-8 -*-
"""通知接口单元测试（mock 上游请求，不依赖真实 Cookie / 网络）。"""
import unittest
from unittest.mock import patch

from app import app
from api import notice as notice_api


class TestNoticeAPI(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def _mock_getjson(self, payload=None, status=200):
        payload = payload if payload is not None else {'status_code': 0}
        patcher = patch.object(notice_api.request_instance, 'getJSON', return_value=(payload, status))
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    def test_notice_count(self):
        mock = self._mock_getjson({'status_code': 0, 'notice_count': []})
        resp = self.client.get('/aweme/v1/web/notice/count/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['status_code'], 0)
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/notice/count/')
        self.assertEqual(params['is_new_notice'], '1')
        self.assertEqual(params['need_social_count'], '1')

    def test_notice_list_group_alias_and_backfill(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'notice_list': [],
            'notice_list_v2': [{'nid_str': '1001'}],
        })
        resp = self.client.get(
            '/aweme/v1/web/notice/?notice_group=diggs&count=5&min_time=0&max_time=0&is_mark_read=0'
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['notice_list'], [{'nid_str': '1001'}])
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/notice/')
        self.assertEqual(params['notice_group'], '3')
        self.assertEqual(params['count'], '5')
        self.assertEqual(params['is_mark_read'], '0')
        self.assertEqual(params['min_time'], '0')
        self.assertEqual(params['max_time'], '0')

    def test_notice_list_defaults_and_keep_existing(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'notice_list': [{'nid_str': 'old'}],
            'notice_list_v2': [{'nid_str': 'new'}],
        })
        resp = self.client.get('/aweme/v1/web/notice/')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['notice_list'], [{'nid_str': 'old'}])
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/notice/')
        self.assertEqual(params['notice_group'], '700')
        self.assertEqual(params['count'], '10')
        self.assertEqual(params['is_new_notice'], '1')
        self.assertEqual(params['is_mark_read'], '1')

    def test_notice_detail_requires_id(self):
        mock = self._mock_getjson()
        resp = self.client.get('/aweme/v1/web/notice/detail/')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('notice_id_str', resp.get_json()['error'])
        mock.assert_not_called()

    def test_notice_detail(self):
        mock = self._mock_getjson({'status_code': 0, 'notice_list_v2': []})
        resp = self.client.get('/aweme/v1/web/notice/detail/?notice_id_str=123456')
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/notice/detail/')
        self.assertEqual(params['notice_id_str'], '123456')

    def test_notice_digg_list_requires_notice_id(self):
        mock = self._mock_getjson()
        resp = self.client.get('/aweme/v1/web/notice/digg/list/')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('notice_id', resp.get_json()['error'])
        mock.assert_not_called()

    def test_notice_digg_list(self):
        mock = self._mock_getjson({'status_code': 0, 'digg_list': []})
        resp = self.client.get(
            '/aweme/v1/web/notice/digg/list/?notice_id=123456&count=20&max_time=0&min_time=0'
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/notice/digg/list/')
        self.assertEqual(params['notice_id'], '123456')
        self.assertEqual(params['count'], '20')
        self.assertEqual(params['max_time'], '0')
        self.assertEqual(params['min_time'], '0')

    def test_notice_delete_requires_id(self):
        mock = self._mock_getjson()
        resp = self.client.post('/aweme/v1/web/notice/del/', json={})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('notice_id_str', resp.get_json()['error'])
        mock.assert_not_called()

    def test_notice_delete(self):
        mock = self._mock_getjson({'status_code': 0})
        resp = self.client.post(
            '/aweme/v1/web/notice/del/',
            json={'notice_id_str': '123456', 'action_type': '0'},
        )
        self.assertEqual(resp.status_code, 200)
        args, kwargs = mock.call_args
        self.assertEqual(args[0], '/aweme/v1/web/notice/del/')
        self.assertEqual(args[1], {})
        self.assertEqual(kwargs['data'], {'action_type': '0', 'notice_id_str': '123456'})

    def test_notice_delete_form(self):
        mock = self._mock_getjson({'status_code': 0})
        resp = self.client.post(
            '/aweme/v1/web/notice/del/',
            data={'notice_id_str': '123456', 'action_type': '3'},
        )
        self.assertEqual(resp.status_code, 200)
        kwargs = mock.call_args.kwargs
        self.assertEqual(kwargs['data'], {'action_type': '3', 'notice_id_str': '123456'})


if __name__ == '__main__':
    unittest.main()