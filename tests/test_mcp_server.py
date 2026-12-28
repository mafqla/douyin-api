# -*- coding: utf-8 -*-
"""MCP server 单元测试（mock 上游 HTTP，不依赖真实服务）。"""
import json
import unittest
from unittest.mock import patch

import mcp_server


class TestMcpServer(unittest.TestCase):
    def test_initialize(self):
        resp = mcp_server.handle_message({
            'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
            'params': {'protocolVersion': '2024-11-05'},
        })
        self.assertEqual(resp['id'], 1)
        self.assertEqual(resp['result']['protocolVersion'], '2024-11-05')
        self.assertEqual(resp['result']['serverInfo']['name'], 'douyin-api')
        self.assertIn('tools', resp['result']['capabilities'])

    def test_notification_returns_none(self):
        self.assertIsNone(mcp_server.handle_message({
            'jsonrpc': '2.0', 'method': 'notifications/initialized',
        }))

    def test_tools_list(self):
        resp = mcp_server.handle_message({
            'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list',
        })
        names = {t['name'] for t in resp['result']['tools']}
        self.assertTrue({
            'douyin_video_detail', 'douyin_user_profile', 'douyin_search',
            'douyin_notice_count', 'douyin_notice_list', 'douyin_get',
        }.issubset(names))
        for tool in resp['result']['tools']:
            self.assertEqual(tool['inputSchema']['type'], 'object')

    def test_call_video_detail(self):
        with patch.object(mcp_server, 'api_get', return_value=(
            '{"status_code": 0, "aweme_detail": {"aweme_id": "123"}}', False
        )) as m:
            resp = mcp_server.call_tool('douyin_video_detail', {'aweme_id': '123'})
        self.assertFalse(resp['isError'])
        self.assertIn('aweme_detail', resp['content'][0]['text'])
        m.assert_called_once_with('/aweme/detail/', {'aweme_id': '123'})

    def test_call_notice_list_group_mapping(self):
        with patch.object(mcp_server, 'api_get', return_value=('{"status_code": 0}', False)) as m:
            resp = mcp_server.call_tool('douyin_notice_list', {
                'notice_group': 'diggs', 'count': 5, 'is_mark_read': '0',
            })
        self.assertFalse(resp['isError'])
        path, params = m.call_args.args
        self.assertEqual(path, '/notice/')
        self.assertEqual(params['notice_group'], '3')
        self.assertEqual(params['count'], 5)
        self.assertEqual(params['is_mark_read'], '0')

    def test_call_generic_get(self):
        with patch.object(mcp_server, 'api_get', return_value=('{"status_code": 0}', False)) as m:
            resp = mcp_server.call_tool('douyin_get', {
                'path': '/aweme/v1/web/hot/search/list/',
                'params': {'a': '1'},
            })
        self.assertFalse(resp['isError'])
        m.assert_called_once_with('/aweme/v1/web/hot/search/list/', {'a': '1'})

    def test_unknown_tool(self):
        resp = mcp_server.call_tool('not_exists', {})
        self.assertTrue(resp['isError'])
        self.assertIn('未知工具', resp['content'][0]['text'])

    def test_api_get_builds_url_and_handles_error(self):
        captured = {}

        def fake_http_get(url):
            captured['url'] = url
            return '{"status_code": 0}', False

        with patch.object(mcp_server, '_http_get', side_effect=fake_http_get):
            body, err = mcp_server.api_get('/aweme/detail/', {'aweme_id': '123', 'x': None})
        self.assertFalse(err)
        self.assertEqual(
            captured['url'],
            mcp_server._base_url() + '/aweme/v1/web/aweme/detail/?aweme_id=123',
        )
        self.assertEqual(json.loads(body)['status_code'], 0)

    def test_format_result_marks_status_error(self):
        text, is_error = mcp_server._format_result('{"status_code": 5, "status_msg": "fail"}')
        self.assertTrue(is_error)
        self.assertIn('status_msg', text)


if __name__ == '__main__':
    unittest.main()