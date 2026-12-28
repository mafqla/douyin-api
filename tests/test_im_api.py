# -*- coding: utf-8 -*-
"""私信（IM）接口单元测试（mock 上游请求，不依赖真实 Cookie / 网络）。"""
import json
import unittest
from unittest.mock import patch

from app import app
from api import im as im_api


def _wrap_envelope(cmd, body, self_uid=''):
    raw = im_api._pb_v(1, cmd) + im_api._pb_ld(4, b'OK') + im_api._pb_ld(6, body)
    if self_uid:
        raw += im_api._pb_ld(13, str(self_uid))
    return raw


def _build_init_response(self_uid, peer_uid, peer_sec, conv_id, text='hi',
                         msg_type=7, timestamp_ms=1700000000000):
    core = (
        im_api._pb_ld(1, conv_id)
        + im_api._pb_v(2, 12345)
        + im_api._pb_v(3, 1)
        + im_api._pb_ld(4, b'ticket')
    )
    participant = im_api._pb_v(1, int(peer_uid)) + im_api._pb_ld(5, peer_sec)
    core += im_api._pb_ld(6, im_api._pb_ld(1, participant))
    content = json.dumps({'text': text}, ensure_ascii=False)
    ext_entry = im_api._pb_ld(1, 's:server_message_create_time') + im_api._pb_ld(
        2, str(timestamp_ms)
    )
    msg = (
        im_api._pb_v(6, msg_type)
        + im_api._pb_v(7, int(peer_uid))
        + im_api._pb_ld(8, content)
        + im_api._pb_ld(9, ext_entry)
        + im_api._pb_ld(14, peer_sec)
    )
    wrapper = im_api._pb_ld(1, core) + im_api._pb_ld(2, msg)
    body2043 = im_api._pb_ld(1, wrapper)
    body = im_api._pb_ld(2043, body2043)
    return _wrap_envelope(2043, body, self_uid=self_uid)


def _build_create_response(conv_id):
    core = (
        im_api._pb_ld(1, conv_id)
        + im_api._pb_v(2, 888)
        + im_api._pb_v(3, 1)
        + im_api._pb_ld(4, b'TICKET')
    )
    body609 = im_api._pb_ld(1, core) + im_api._pb_v(5, 0)
    body = im_api._pb_ld(609, body609)
    return _wrap_envelope(609, body)


def _build_history_response(self_uid, messages, next_cursor=0, has_more=False):
    """messages: list of dict(type, sender, text, ts, index, card)."""
    raw_messages = b''
    for item in messages:
        if item.get('card'):
            content = json.dumps(item['card'], ensure_ascii=False)
        else:
            content = json.dumps({'text': item.get('text', '')}, ensure_ascii=False)
        msg = (
            im_api._pb_ld(1, item.get('conv_id', '0:1:1000001:2000002'))
            + im_api._pb_v(3, item.get('msg_id', 100))
            + im_api._pb_v(4, int(item.get('index', 1672502401730000)))
            + im_api._pb_v(6, int(item.get('type', 7)))
            + im_api._pb_v(7, int(item.get('sender', 2000002)))
            + im_api._pb_ld(8, content)
            + im_api._pb_v(10, int(item.get('ts_ms', 1700000000000)))
            + im_api._pb_v(17, int(item.get('seq', 1)))
        )
        raw_messages += im_api._pb_ld(1, msg)
    body301 = (
        raw_messages
        + im_api._pb_v(2, int(next_cursor))
        + im_api._pb_v(3, 1 if has_more else 0)
    )
    body = im_api._pb_ld(301, body301)
    return _wrap_envelope(301, body, self_uid=self_uid)


class TestImAPI(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_conversations_requires_login(self):
        with patch.object(im_api, '_is_logged_in', return_value=False), \
                patch.object(im_api, '_im_post_bytes') as mock_post:
            resp = self.client.get('/aweme/v1/web/im/conversations/')
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertEqual(data['status_code'], 8)
            self.assertEqual(data['conversations'], [])
            mock_post.assert_not_called()

    def test_conversations_parses_protobuf(self):
        raw = _build_init_response(
            self_uid='1000001',
            peer_uid='2000002',
            peer_sec='SEC_PEER',
            conv_id='0:1:1000001:2000002',
            text='hello',
        )
        hydrated = {
            'SEC_PEER': {
                'uid': '2000002',
                'sec_uid': 'SEC_PEER',
                'nickname': 'Alice',
                'avatar': 'https://example.com/a.jpg',
                'unique_id': 'alice',
                'short_id': '1',
            }
        }
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)) as mock_post, \
                patch.object(im_api, '_hydrate_users', return_value=hydrated):
            resp = self.client.get('/aweme/v1/web/im/conversations/?count=10')
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertEqual(data['status_code'], 0)
            self.assertEqual(data['self_uid'], '1000001')
            self.assertEqual(data['has_more'], False)
            self.assertEqual(len(data['conversations']), 1)
            conv = data['conversations'][0]
            self.assertEqual(conv['conversation_id'], '0:1:1000001:2000002')
            self.assertEqual(conv['conversation_short_id'], '12345')
            self.assertEqual(conv['peer_uid'], '2000002')
            self.assertEqual(conv['peer_sec_uid'], 'SEC_PEER')
            self.assertEqual(conv['nickname'], 'Alice')
            self.assertEqual(conv['avatar'], 'https://example.com/a.jpg')
            self.assertEqual(conv['last_message'], 'hello')
            self.assertEqual(conv['last_time'], 1700000000)
            self.assertEqual(mock_post.call_args.args[0], im_api.INIT_MESSAGE_URL)
            payload = mock_post.call_args.args[1]
            decoded = im_api._pb_fields(payload)
            self.assertEqual(decoded[1][0], 2043)
            self.assertEqual(decoded[6][0], 1)  # 读请求 inbox_type=1

    def test_conversations_fallback_nickname(self):
        raw = _build_init_response(
            self_uid='1000001',
            peer_uid='2000002',
            peer_sec='',
            conv_id='0:1:1000001:2000002',
        )
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)), \
                patch.object(im_api, '_hydrate_users', return_value={}):
            resp = self.client.get('/aweme/v1/web/im/conversations/')
            conv = resp.get_json()['conversations'][0]
            self.assertEqual(conv['nickname'], '用户0002')
            self.assertEqual(conv['avatar'], '')

    def test_contacts_requires_login(self):
        with patch.object(im_api, '_is_logged_in', return_value=False), \
                patch.object(im_api, '_im_get_json') as mock_get:
            resp = self.client.get('/aweme/v1/web/im/contacts/')
            self.assertEqual(resp.get_json()['status_code'], 8)
            self.assertEqual(resp.get_json()['users'], [])
            mock_get.assert_not_called()

    def test_contacts_filters_keyword_and_maps_fields(self):
        upstream = {
            'status_code': 0,
            'followings': [
                {
                    'uid': 2,
                    'sec_uid': 'SEC_A',
                    'nickname': 'Alice',
                    'unique_id': 'alice_dy',
                    'short_id': '11',
                    'avatar_thumb': {'url_list': ['https://example.com/a.jpg']},
                    'follow_status': 1,
                    'follower_status': 1,
                },
                {'uid': 3, 'sec_uid': 'SEC_B', 'nickname': 'Bob', 'unique_id': 'bob'},
            ],
            'has_more': True,
            'max_time': 999,
        }
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_get_self_profile', return_value={'uid': '1', 'sec_uid': 'SELF'}), \
                patch.object(im_api, '_im_get_json', return_value=(upstream, 200)) as mock_get:
            resp = self.client.get('/aweme/v1/web/im/contacts/?keyword=ali')
            data = resp.get_json()
            self.assertEqual(data['status_code'], 0)
            self.assertEqual(len(data['users']), 1)
            user = data['users'][0]
            self.assertEqual(user['uid'], '2')
            self.assertEqual(user['nickname'], 'Alice')
            self.assertEqual(user['avatar'], 'https://example.com/a.jpg')
            self.assertTrue(data['has_more'])
            args, _ = mock_get.call_args
            self.assertEqual(args[0], '/aweme/v1/web/user/following/list/')
            self.assertEqual(args[1]['sec_user_id'], 'SELF')

    def test_create_conversation_requires_target_uid(self):
        with patch.object(im_api, '_im_post_bytes') as mock_post:
            resp = self.client.post('/aweme/v1/web/im/conversation/create/', json={})
            self.assertEqual(resp.status_code, 400)
            self.assertIn('to_user_id', resp.get_json()['status_msg'])
            mock_post.assert_not_called()

    def test_create_conversation_requires_login(self):
        with patch.object(im_api, '_is_logged_in', return_value=False):
            resp = self.client.post(
                '/aweme/v1/web/im/conversation/create/',
                json={'to_user_id': '2000002'},
            )
            self.assertEqual(resp.get_json()['status_code'], 8)

    def test_create_conversation_success(self):
        raw = _build_create_response('0:1:1000001:2000002')
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_get_self_profile', return_value={'uid': '1000001', 'sec_uid': 'SELF'}), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)) as mock_post:
            resp = self.client.post(
                '/aweme/v1/web/im/conversation/create/',
                json={'to_user_id': '2000002'},
            )
            data = resp.get_json()
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(data['status_code'], 0)
            self.assertEqual(data['conversation']['conversation_id'], '0:1:1000001:2000002')
            self.assertEqual(data['conversation']['conversation_short_id'], '888')
            self.assertEqual(data['conversation']['ticket'], 'TICKET')

            url, payload = mock_post.call_args.args
            self.assertEqual(url, im_api.CREATE_CONVERSATION_URL)
            env = im_api._pb_fields(payload)
            self.assertEqual(env[1][0], 609)
            self.assertEqual(env[6][0], 0)  # 建会 inbox_type 必须为 0
            body = im_api._pb_fields(env[8][0])
            b609 = im_api._pb_fields(body[609][0])
            self.assertEqual(b609[1][0], 1)  # conversation_type=1
            participants = [int(v) for v in b609[2]]
            self.assertEqual(participants, [2000002, 1000001])

    def test_create_conversation_upstream_error(self):
        raw = (
            im_api._pb_v(1, 609)
            + im_api._pb_v(3, 4)
            + im_api._pb_ld(4, 'INVALID_REQUEST'.encode())
        )
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_get_self_profile', return_value={'uid': '1000001', 'sec_uid': 'SELF'}), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)):
            resp = self.client.post(
                '/aweme/v1/web/im/conversation/create/',
                json={'to_user_id': '2000002'},
            )
            data = resp.get_json()
            self.assertEqual(data['status_code'], 4)
            self.assertEqual(data['status_msg'], 'INVALID_REQUEST')

    def test_create_conversation_rejects_self(self):
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_get_self_profile', return_value={'uid': '1000001', 'sec_uid': 'SELF'}):
            resp = self.client.post(
                '/aweme/v1/web/im/conversation/create/',
                json={'to_user_id': '1000001'},
            )
            self.assertEqual(resp.status_code, 400)


    def test_conversations_uses_remark_name_and_filters_temp_and_formats_preview(self):
        def wrapper(peer_uid, peer_sec, conv_id, msg_type, content):
            core = (
                im_api._pb_ld(1, conv_id)
                + im_api._pb_v(2, 12345)
                + im_api._pb_v(3, 1)
            )
            if peer_sec:
                part = im_api._pb_v(1, int(peer_uid)) + im_api._pb_ld(5, peer_sec)
                core += im_api._pb_ld(6, im_api._pb_ld(1, part))
            msg = (
                im_api._pb_v(6, msg_type)
                + im_api._pb_v(7, int(peer_uid))
                + im_api._pb_ld(8, json.dumps(content, ensure_ascii=False))
                + im_api._pb_v(10, 1700000000000)
            )
            return im_api._pb_ld(1, core) + im_api._pb_ld(2, msg)

        temp = wrapper(
            '3000003', 'SEC_TEMP', '0:1:1000001:3000003', 1,
            {'tips': '对方回复或关注你之前，只能发送一条文字消息。请礼貌发言'},
        )
        video = wrapper('2000002', 'SEC_PEER', '0:1:1000001:2000002', 8, {'content_title': 'v'})
        multiline = wrapper('2000004', 'SEC_FOUR', '0:1:1000001:2000004', 7, {'text': '第一代:[a]\n  第二代:[b]'})
        self_chat = wrapper(
            '1000001', 'SEC_SELF', '0:1:1000001:1000001', 7, {'text': '第一代:[a]'},
        )
        body2043 = im_api._pb_ld(1, temp) + im_api._pb_ld(1, video) + im_api._pb_ld(1, multiline) + im_api._pb_ld(1, self_chat)
        raw = _wrap_envelope(2043, im_api._pb_ld(2043, body2043), self_uid='1000001')
        hydrated = {
            'SEC_PEER': {'nickname': 'nick', 'remark_name': '备注名', 'avatar': 'https://example.com/a.jpg'},
            'SEC_FOUR': {'nickname': '小明', 'remark_name': '', 'avatar': ''},
            'SEC_SELF': {'nickname': '\ue000  自己', 'remark_name': '', 'avatar': 'https://example.com/self.jpg'},
            'SEC_TEMP': {'nickname': '临时', 'remark_name': '', 'avatar': ''},
        }
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)), \
                patch.object(im_api, '_hydrate_users', return_value=hydrated):
            data = self.client.get('/aweme/v1/web/im/conversations/').get_json()
        self.assertEqual(data['status_code'], 0)
        self.assertEqual(len(data['conversations']), 3)
        names = {c['peer_uid']: c for c in data['conversations']}
        self.assertNotIn('3000003', names)
        self.assertEqual(names['2000002']['nickname'], '备注名')
        self.assertEqual(names['2000002']['last_message'], '分享[视频]')
        self.assertEqual(names['2000004']['last_message'], '第一代:[a] 第二代:[b]')
        self.assertEqual(names['1000001']['nickname'], '')
        self.assertTrue(names['1000001']['is_self'])

    def test_conversations_init_body_sets_latest_flag(self):
        raw = _build_init_response('1000001', '2000002', 'SEC_PEER', '0:1:1000001:2000002')
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)) as mock_post, \
                patch.object(im_api, '_hydrate_users', return_value={}):
            self.client.get('/aweme/v1/web/im/conversations/')
        payload = mock_post.call_args.args[1]
        env = im_api._pb_fields(payload)
        body = im_api._pb_fields(env[8][0])
        b2043 = im_api._pb_fields(body[2043][0])
        self.assertEqual(b2043[4][0], 1)

    def test_messages_requires_login(self):
        with patch.object(im_api, '_is_logged_in', return_value=False):
            resp = self.client.get(
                '/aweme/v1/web/im/messages/?conversation_id=0:1:1:2&conversation_short_id=123'
            )
            self.assertEqual(resp.get_json()['status_code'], 8)

    def test_messages_validates_params(self):
        with patch.object(im_api, '_is_logged_in', return_value=True):
            resp = self.client.get('/aweme/v1/web/im/messages/')
            self.assertEqual(resp.status_code, 400)

    def test_messages_parses_history_and_payload(self):
        raw = _build_history_response(
            '1000001',
            [
                {'type': 7, 'sender': 1000001, 'text': 'hello', 'ts_ms': 1700000001000,
                 'index': 1672502401730000, 'seq': 10},
                {'type': 8, 'sender': 2000002, 'index': 1672502401740000, 'seq': 11,
                 'card': {'itemId': '999', 'content_title': '标题', 'content_name': '作者',
                          'cover_url': {'url_list': ['https://example.com/cover.jpg']}}},
                {'type': 50001, 'sender': 1000001, 'text': 'cmd', 'index': 1672502401750000, 'seq': 12},
            ],
            next_cursor=1672502401730000,
            has_more=True,
        )
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)) as mock_post:
            resp = self.client.get(
                '/aweme/v1/web/im/messages/?conversation_id=0:1:1000001:2000002'
                '&conversation_short_id=12345&cursor=0&count=30'
            )
            data = resp.get_json()
        self.assertEqual(data['status_code'], 0)
        self.assertEqual(data['self_uid'], '1000001')
        self.assertEqual(len(data['messages']), 2)
        self.assertEqual(data['messages'][0]['text'], 'hello')
        self.assertTrue(data['messages'][0]['is_self'])
        self.assertEqual(data['messages'][1]['card']['title'], '标题')
        self.assertEqual(data['messages'][1]['card']['cover'], 'https://example.com/cover.jpg')
        self.assertEqual(data['next_cursor'], '1672502401730000')
        self.assertTrue(data['has_more'])

        url, payload = mock_post.call_args.args
        self.assertEqual(url, im_api.HISTORY_MESSAGE_URL)
        env = im_api._pb_fields(payload)
        self.assertEqual(env[1][0], 301)
        body = im_api._pb_fields(env[8][0])
        b301 = im_api._pb_fields(body[301][0])
        self.assertEqual(im_api._pb_str(b301[1][0]), '0:1:1000001:2000002')
        self.assertEqual(b301[3][0], 12345)
        self.assertEqual(b301[5][0], 0)
        self.assertEqual(b301[6][0], 30)

    def test_send_message_validation_and_payload(self):
        with patch.object(im_api, '_is_logged_in', return_value=True):
            resp = self.client.post('/aweme/v1/web/im/message/send/', json={})
            self.assertEqual(resp.status_code, 400)
        raw = im_api._pb_v(1, 100) + im_api._pb_ld(4, b'OK')
        with patch.object(im_api, '_is_logged_in', return_value=True), \
                patch.object(im_api, '_im_post_bytes', return_value=(raw, 200)) as mock_post:
            resp = self.client.post('/aweme/v1/web/im/message/send/', json={
                'conversation_id': '0:1:1000001:2000002',
                'conversation_short_id': '12345',
                'conversation_type': 1,
                'ticket': 'TICKET',
                'text': 'hi',
            })
            data = resp.get_json()
            self.assertEqual(data['status_code'], 0)
            self.assertEqual(data['message']['text'], 'hi')
            url, payload = mock_post.call_args.args
            self.assertEqual(url, im_api.SEND_MESSAGE_URL)
            env = im_api._pb_fields(payload)
            self.assertEqual(env[1][0], 100)
            body = im_api._pb_fields(env[8][0])
            b100 = im_api._pb_fields(body[100][0])
            self.assertEqual(im_api._pb_str(b100[1][0]), '0:1:1000001:2000002')
            self.assertEqual(b100[6][0], 7)


if __name__ == '__main__':
    unittest.main()