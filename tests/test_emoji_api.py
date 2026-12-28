# -*- coding: utf-8 -*-
"""表情相关接口单元测试（mock 上游请求，不依赖真实 Cookie / 网络）。"""
import unittest
from unittest.mock import patch

from app import app
from api import common_api


class TestEmojiAPI(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def _mock_getjson(self, payload=None, status=200):
        payload = payload if payload is not None else {'status_code': 0}
        patcher = patch.object(
            common_api.request_instance, 'getJSON', return_value=(payload, status)
        )
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    def test_emoji_list(self):
        mock = self._mock_getjson({'status_code': 0, 'emoji_list': [{'origin_uri': 'a'}]})
        resp = self.client.get('/aweme/v1/web/emoji/list/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['emoji_list'], [{'origin_uri': 'a'}])
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/emoji/list')
        self.assertEqual(params['channel'], 'channel_pc_web')

    def test_emoticon_trending_defaults(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'emoticon_data': {'stickers': [{'id': 1}], 'has_more': False},
        })
        resp = self.client.get('/aweme/v1/web/im/resources/emoticon/trending')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['emoticon_data']['stickers'], [{'id': 1}])
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/im/resources/emoticon/trending')
        self.assertEqual(params['cursor'], '0')
        self.assertEqual(params['count'], '80')

    def test_emoticon_trending_custom_params(self):
        mock = self._mock_getjson({'status_code': 0, 'emoticon_data': {'stickers': []}})
        resp = self.client.get(
            '/aweme/v1/web/im/resources/emoticon/trending?cursor=20&count=20'
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        self.assertEqual(params['cursor'], '20')
        self.assertEqual(params['count'], '20')

    def test_custom_sticker_list_defaults(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'custom_sticker_page_list': {'resources': [{'stickers': [{'id': 2}]}]},
        })
        resp = self.client.get('/aweme/v1/web/im/resource/list/aggregation')
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(
            data['custom_sticker_page_list']['resources'][0]['stickers'],
            [{'id': 2}],
        )
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/im/resource/list/aggregation')
        self.assertEqual(params['aid'], 1128)
        self.assertEqual(params['app_id'], 1128)
        self.assertEqual(params['scenes'], 'CUSTOM_STICKER_PAGE')
        self.assertEqual(params['custom_cursor'], '0')
        self.assertEqual(params['custom_page_size'], '20')

    def test_custom_sticker_list_custom_params(self):
        mock = self._mock_getjson({'status_code': 0, 'custom_sticker_page_list': {}})
        resp = self.client.get(
            '/aweme/v1/web/im/resource/list/aggregation?custom_cursor=20&custom_page_size=10'
        )
        self.assertEqual(resp.status_code, 200)
        url, params = mock.call_args.args[:2]
        self.assertEqual(params['custom_cursor'], '20')
        self.assertEqual(params['custom_page_size'], '10')

    def test_emoticon_search_requires_keyword(self):
        mock = self._mock_getjson()
        resp = self.client.get('/aweme/v1/web/im/resource/emoticon/search')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('keyword', resp.get_json()['error'])
        mock.assert_not_called()

    def test_emoticon_search(self):
        mock = self._mock_getjson({
            'status_code': 0,
            'emoticon_data': {'sticker_list': [{'id': '3'}]},
        })
        resp = self.client.get(
            '/aweme/v1/web/im/resource/emoticon/search?keyword=%E5%BC%80%E5%BF%83&cursor=15'
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data['emoticon_data']['sticker_list'], [{'id': '3'}])
        url, params = mock.call_args.args[:2]
        self.assertEqual(url, '/aweme/v1/web/im/resource/emoticon/search')
        self.assertEqual(params['aid'], 1128)
        self.assertEqual(params['app_id'], 1128)
        self.assertEqual(params['keyword'], '开心')
        self.assertEqual(params['cursor'], '15')
        self.assertEqual(params['need_effect'], 0)


if __name__ == '__main__':
    unittest.main()