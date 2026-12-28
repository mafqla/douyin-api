# -*- coding: utf-8 -*-
"""登录接口单元测试（mock 上游，不发送真实短信/不触发真实登录）。"""
import unittest
from unittest.mock import MagicMock, patch

from app import app
from api import login as login_api


class TestLoginAPI(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def _mock_passport(self, payload=None):
        payload = payload if payload is not None else {
            'data': {'error_code': 0, 'is_frontier': False, 'qrcode': 'x', 'token': 't'}
        }
        patcher = patch.object(login_api.request_instance, 'get_passport',
                               return_value=(payload, 200))
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    def test_get_qrcode_uses_anonymous_session(self):
        mock = self._mock_passport()
        resp = self.client.get('/aweme/v1/web/passport/web/get_qrcode/')
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.get_json()['data']['is_frontier'])
        self.assertFalse(mock.call_args.kwargs.get('use_cookie', True))

    def test_check_qrconnect_requires_token_and_anonymous(self):
        mock = self._mock_passport()
        resp = self.client.get('/aweme/v1/web/passport/web/check_qrconnect/')
        self.assertEqual(resp.status_code, 400)
        mock.assert_not_called()

        resp = self.client.get('/aweme/v1/web/passport/web/check_qrconnect/?token=abc')
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(mock.call_args.kwargs.get('use_cookie', True))

    def test_account_info_uses_current_cookie(self):
        mock = self._mock_passport({'data': {'name': 'demo'}})
        resp = self.client.get('/aweme/v1/web/passport/account/info/v2/')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(mock.call_args.kwargs.get('use_cookie', True))

    def test_send_code_and_sms_login_require_params(self):
        mock = self._mock_passport()
        resp = self.client.post('/aweme/v1/web/passport/web/send_code/', json={})
        self.assertEqual(resp.status_code, 400)
        resp = self.client.post('/aweme/v1/web/passport/web/sms_login/', json={'mobile': '13800000000'})
        self.assertEqual(resp.status_code, 400)
        mock.assert_not_called()

    def test_send_code_anonymous_post(self):
        mock = self._mock_passport({'data': {'error_code': 0}})
        resp = self.client.post('/aweme/v1/web/passport/web/send_code/', json={'mobile': '13800000000'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock.call_args.kwargs.get('method'), 'POST')
        self.assertFalse(mock.call_args.kwargs.get('use_cookie', True))

    def test_sms_login_anonymous_post(self):
        mock = self._mock_passport({'data': {'error_code': 0}})
        resp = self.client.post('/aweme/v1/web/passport/web/sms_login/',
                                json={'mobile': '13800000000', 'code': '123456'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock.call_args.kwargs.get('method'), 'POST')
        self.assertFalse(mock.call_args.kwargs.get('use_cookie', True))


class TestPassportAnonymousCookies(unittest.TestCase):
    def test_get_passport_anonymous_does_not_send_session_cookie(self):
        from utils.request import Request
        req = Request()
        req.COOKIES['sessionid'] = 'dummy-session'
        req.LOGIN_COOKIES = {'passport_csrf_token': 'csrf-anon'}

        fake_resp = MagicMock()
        fake_resp.cookies = {}
        fake_resp.text = '{"data": {"error_code": 0}}'
        fake_resp.json.return_value = {'data': {'error_code': 0}}
        fake_resp.status_code = 200

        with patch.object(req.client, 'get', return_value=fake_resp) as get_mock:
            data, code = req.get_passport('/passport/web/get_qrcode/', use_cookie=False)

        self.assertEqual(code, 200)
        self.assertEqual(data['data']['error_code'], 0)
        sent_cookies = get_mock.call_args.kwargs['cookies']
        self.assertNotIn('sessionid', sent_cookies)
        self.assertEqual(sent_cookies, {'passport_csrf_token': 'csrf-anon'})


if __name__ == '__main__':
    unittest.main()