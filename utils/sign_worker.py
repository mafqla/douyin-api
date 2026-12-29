# -*- coding: utf-8 -*-
"""常驻 Node 签名进程封装。

背景：a_bogus / x-secsdk-web-signature 都要靠 node 跑 JSVMP 补环境算出来。每次请求都
``subprocess.run(['node', ...])`` 的话，光进程启动 + 环境初始化就 0.3s 左右，接口一多
就明显变慢。这里改成常驻进程 + 行协议（stdin/stdout 各一行 JSON），单个请求的签名开销
降到几十毫秒。

协议约定见 ``lib/runtime/sign_server_*.js``：
  - 请求：一行 JSON，带自增 ``id``；
  - 响应：一行 ``<PREFIX>{...}``，用 ``id`` 对应。
"""
import json
import os
import queue
import subprocess
import threading

from loguru import logger


class NodeSignWorker:
    """一个常驻 node 进程，线程安全地串行处理签名请求。"""

    def __init__(self, script_path: str, prefix: str, timeout: float = 20.0):
        self.script_path = os.path.abspath(script_path)
        self.prefix = prefix
        self.timeout = timeout
        self._proc = None
        self._queue = None
        self._lock = threading.Lock()
        self._seq = 0
        self._broken_reason = ''

    # ---------- 进程生命周期 ----------
    def _alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self, env_extra: dict = None):
        env = os.environ.copy()
        for key, value in (env_extra or {}).items():
            if value:
                env[key] = value
        self._proc = subprocess.Popen(
            ['node', self.script_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=os.path.dirname(self.script_path),
            env=env,
            text=True,
            encoding='utf-8',
            bufsize=1,
        )
        self._queue = queue.Queue()
        reader = threading.Thread(
            target=self._read_loop, args=(self._proc, self._queue), daemon=True)
        reader.start()

    def _read_loop(self, proc, bucket):
        try:
            for line in proc.stdout:
                idx = line.find(self.prefix)
                if idx == -1:
                    continue
                try:
                    bucket.put(json.loads(line[idx + len(self.prefix):]))
                except json.JSONDecodeError:
                    continue
        except Exception as exc:  # noqa: BLE001
            logger.error(f'node 签名进程读取失败: {exc}')
        finally:
            bucket.put(None)  # 进程结束标记，唤醒等待方

    def stop(self):
        proc = self._proc
        self._proc = None
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass

    # ---------- 调用 ----------
    def call(self, payload: dict, env_extra: dict = None) -> dict:
        """发送一次签名请求，失败时重启进程并重试一次。"""
        with self._lock:
            for attempt in range(2):
                if not self._alive():
                    try:
                        self._start(env_extra)
                    except Exception as exc:  # noqa: BLE001
                        logger.error(f'启动 node 签名进程失败: {exc}')
                        return {}
                self._seq += 1
                payload = dict(payload, id=self._seq)
                try:
                    self._proc.stdin.write(json.dumps(payload) + '\n')
                    self._proc.stdin.flush()
                    result = self._queue.get(timeout=self.timeout)
                    if result is None:
                        raise RuntimeError('node 签名进程已退出')
                    if result.get('id') != self._seq:
                        # 进程重启后残留的旧响应，丢掉再取一条
                        result = self._queue.get(timeout=self.timeout)
                        if result is None or result.get('id') != self._seq:
                            raise RuntimeError('node 签名响应不匹配')
                    return result
                except queue.Empty:
                    logger.error(f'node 签名超时({self.timeout}s): {self.script_path}')
                except Exception as exc:  # noqa: BLE001
                    logger.error(f'node 签名调用失败: {exc}')
                self.stop()
            return {}
