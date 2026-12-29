"""WebSocket 实时消息推送服务。

浏览器登录后连接 ``/ws/push``，后端在服务端按固定间隔读取上游通知计数与私信会话摘要，
仅在数据发生变化时向已连接客户端广播事件，避免浏览器端高频轮询上游。

事件类型：
- ``connected``: 握手成功
- ``notice_count``: 通知/侧边栏计数变化；``has_new`` 表示有分组计数增加
- ``message``: 私信会话摘要变化且最新消息来自对方；``has_new`` 为 True
- ``heartbeat``: 保活
"""

import json
import os
import queue
import threading
import time

from flask_sock import Sock
from loguru import logger
from simple_websocket import ConnectionClosed

from api import im as im_api
from utils.request import Request


WS_PUSH_PATH = '/ws/push'
NOTICE_POLL_INTERVAL = max(5.0, float(os.getenv('WS_NOTICE_POLL_INTERVAL', '15')))
IM_POLL_INTERVAL = max(5.0, float(os.getenv('WS_IM_POLL_INTERVAL', '20')))
HEARTBEAT_INTERVAL = max(10.0, float(os.getenv('WS_HEARTBEAT_INTERVAL', '25')))
CLIENT_QUEUE_SIZE = 64


def _extract_data(result):
    """兼容 Request.getJSON 返回 (data, status) 与纯 dict 两种形式。"""
    if isinstance(result, tuple):
        return result[0] if result else {}
    return result or {}


def _to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class PushManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._clients = {}
        self._client_seq = 0
        self._poller_started = False
        self._last_notice_poll = 0.0
        self._last_im_poll = 0.0
        self._last_heartbeat = time.time()
        self._notice_signature = None
        self._notice_items = []
        self._im_signature = None
        self._im_conversations = []

    # ---------- 客户端管理 ----------
    def register(self, ws):
        with self._lock:
            self._client_seq += 1
            client_id = self._client_seq
            client_queue = queue.Queue(maxsize=CLIENT_QUEUE_SIZE)
            self._clients[client_id] = client_queue
        self._ensure_poller()
        return client_id, client_queue

    def unregister(self, client_id):
        with self._lock:
            self._clients.pop(client_id, None)

    def has_clients(self):
        with self._lock:
            return bool(self._clients)

    def _broadcast(self, payload):
        message = json.dumps(payload, ensure_ascii=False)
        with self._lock:
            queues = list(self._clients.values())
        for client_queue in queues:
            try:
                client_queue.put_nowait(message)
            except queue.Full:
                # 队列满时丢弃最旧的推送，保证最新状态可以送达。
                try:
                    client_queue.get_nowait()
                except queue.Empty:
                    pass
                try:
                    client_queue.put_nowait(message)
                except queue.Full:
                    pass

    def handle_websocket(self, ws):
        client_id, client_queue = self.register(ws)
        try:
            ws.send(json.dumps({'type': 'connected', 'ts': int(time.time() * 1000)}))
            if self._notice_items:
                ws.send(json.dumps({
                    'type': 'notice_count',
                    'notice_count': self._notice_items,
                    'changed_groups': [],
                    'has_new': False,
                    'ts': int(time.time() * 1000),
                }, ensure_ascii=False))

            while True:
                try:
                    outbound = client_queue.get(timeout=0.2)
                    ws.send(outbound)
                    continue
                except queue.Empty:
                    pass

                if not ws.connected:
                    break

                raw = ws.receive(timeout=0.2)
                if not raw:
                    continue
                if isinstance(raw, bytes):
                    raw = raw.decode('utf-8', errors='ignore')
                try:
                    event = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                if isinstance(event, dict) and event.get('type') == 'ping':
                    ws.send(json.dumps({'type': 'pong', 'ts': int(time.time() * 1000)}))
        except (ConnectionClosed, OSError, RuntimeError):
            pass
        except Exception as exc:  # pragma: no cover - 单连接异常不影响其他客户端
            logger.debug(f'WebSocket 连接结束: {exc}')
        finally:
            self.unregister(client_id)

    # ---------- 轮询 ----------
    def _ensure_poller(self):
        with self._lock:
            if self._poller_started:
                return
            self._poller_started = True
        thread = threading.Thread(target=self._poll_loop, name='ws-push-poller', daemon=True)
        thread.start()

    def _poll_loop(self):
        while True:
            if not self.has_clients():
                time.sleep(1.0)
                continue

            now = time.time()
            if now - self._last_heartbeat >= HEARTBEAT_INTERVAL:
                self._last_heartbeat = now
                self._broadcast({'type': 'heartbeat', 'ts': int(now * 1000)})

            if now - self._last_notice_poll >= NOTICE_POLL_INTERVAL:
                self._last_notice_poll = now
                self._poll_notices()

            if now - self._last_im_poll >= IM_POLL_INTERVAL:
                self._last_im_poll = now
                self._poll_im()

            time.sleep(0.5)

    def _poll_notices(self):
        try:
            request_instance = Request()
            result = request_instance.getJSON(
                '/aweme/v1/web/notice/count/',
                {'is_new_notice': '1', 'need_social_count': '1'},
            )
            data = _extract_data(result)
            if not isinstance(data, dict) or data.get('status_code') != 0:
                return
            raw_items = data.get('notice_count')
            if not isinstance(raw_items, list):
                return

            items = []
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                items.append({
                    'group': _to_int(item.get('group')),
                    'count': _to_int(item.get('count')),
                    'dot_count': _to_int(item.get('dot_count')),
                })
            signature = json.dumps(items, sort_keys=True, ensure_ascii=False)
            if self._notice_signature is None:
                self._notice_signature = signature
                self._notice_items = items
                return
            if signature == self._notice_signature:
                return

            previous = {
                item['group']: (item['count'], item['dot_count'])
                for item in self._notice_items
            }
            changed_groups = []
            has_new = False
            for item in items:
                prev_count, prev_dot = previous.get(item['group'], (0, 0))
                if (prev_count, prev_dot) != (item['count'], item['dot_count']):
                    changed_groups.append(item['group'])
                if item['count'] > prev_count:
                    has_new = True

            self._notice_signature = signature
            self._notice_items = items
            self._broadcast({
                'type': 'notice_count',
                'notice_count': items,
                'changed_groups': changed_groups,
                'has_new': has_new,
                'ts': int(time.time() * 1000),
            })
        except Exception as exc:
            logger.warning(f'WebSocket 轮询通知计数失败: {exc}')

    def _poll_im(self):
        try:
            result = im_api.query_im_conversations(count=20, hydrate=False)
            if not isinstance(result, dict) or result.get('status_code') != 0:
                return
            raw_conversations = result.get('conversations') or []
            self_uid = result.get('self_uid') or ''
            conversations = []
            for item in raw_conversations:
                if not isinstance(item, dict):
                    continue
                conversations.append({
                    'conversation_id': item.get('conversation_id') or '',
                    'conversation_short_id': item.get('conversation_short_id'),
                    'conversation_type': item.get('conversation_type', 1),
                    'peer_uid': item.get('peer_uid') or '',
                    'peer_sec_uid': item.get('peer_sec_uid') or '',
                    'last_message': item.get('last_message') or '',
                    'last_sender_uid': item.get('last_sender_uid') or '',
                    'last_time': _to_int(item.get('last_time')),
                })
            signature = json.dumps(conversations, sort_keys=True, ensure_ascii=False)
            if self._im_signature is None:
                self._im_signature = signature
                self._im_conversations = conversations
                return
            if signature == self._im_signature:
                return

            previous = {item['conversation_id']: item for item in self._im_conversations}
            changed = []
            has_new = False
            for item in conversations:
                old = previous.get(item['conversation_id'])
                if old and old.get('last_time') == item['last_time'] and old.get('last_message') == item['last_message']:
                    continue
                changed.append(item)
                if item.get('last_sender_uid') and item.get('last_sender_uid') != self_uid:
                    has_new = True

            self._im_signature = signature
            self._im_conversations = conversations
            if not changed:
                return
            self._broadcast({
                'type': 'message',
                'conversations': changed,
                'self_uid': self_uid,
                'has_new': has_new,
                'ts': int(time.time() * 1000),
            })
        except Exception as exc:
            logger.warning(f'WebSocket 轮询私信会话失败: {exc}')


def init_push_service(app):
    manager = PushManager()
    sock = Sock(app)

    @sock.route(WS_PUSH_PATH)
    def ws_push(ws):
        manager.handle_websocket(ws)

    app.extensions['ws_push'] = manager
    return manager
