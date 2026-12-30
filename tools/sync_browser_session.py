# -*- coding: utf-8 -*-
"""把日常浏览器当前登录会话同步到本地后端。

使用步骤：
1. 日常 Edge 打开 https://www.douyin.com/user/self?showTab=like
2. F12 -> Network，筛选 favorite，刷新后点开 favorite 请求，
   复制 Request Headers 里的 Cookie 值保存到 .tmp/browser_cookie.txt
3. 在 Console 执行：
   copy(JSON.stringify(Object.fromEntries(Object.entries(localStorage).filter(([k]) =>
     k.startsWith('security-sdk/') || k.startsWith('__tea_cache_tokens')))))
   把复制内容保存到 .tmp/browser_local_storage.json
4. 运行：
   .venv\\Scripts\\python.exe tools\\sync_browser_session.py
"""
import argparse
import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).parent.parent


def main():
    parser = argparse.ArgumentParser(description='同步浏览器当前登录会话到后端')
    parser.add_argument('--cookie-file', default=str(ROOT / '.tmp' / 'browser_cookie.txt'))
    parser.add_argument('--ls-file', default=str(ROOT / '.tmp' / 'browser_local_storage.json'))
    parser.add_argument('--url', default='http://127.0.0.1:3010/aweme/v1/web/passport/browser/sync/')
    args = parser.parse_args()

    ck_path = Path(args.cookie_file)
    if not ck_path.exists():
        print(f'找不到 Cookie 文件：{ck_path}')
        sys.exit(1)
    cookie_text = ck_path.read_text(encoding='utf-8').strip()
    if not cookie_text:
        print('Cookie 文件为空')
        sys.exit(1)

    local_storage = {}
    ls_path = Path(args.ls_file)
    if ls_path.exists() and ls_path.read_text(encoding='utf-8').strip():
        try:
            local_storage = json.loads(ls_path.read_text(encoding='utf-8'))
        except Exception as e:
            print(f'localStorage JSON 解析失败：{e}')
            sys.exit(1)

    payload = {'cookies': cookie_text, 'localStorage': local_storage}
    try:
        res = httpx.post(args.url, json=payload, timeout=30)
        print('HTTP', res.status_code)
        print(res.text[:1000])
    except Exception as e:
        print(f'请求后端失败：{e}')
        print('请确认后端 3010 端口已启动')
        sys.exit(1)


if __name__ == '__main__':
    main()