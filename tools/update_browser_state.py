# -*- coding: utf-8 -*-
"""更新 config/browser_state.json 里的浏览器设备级参数（webid / s_v_web_id）。

什么时候需要跑：
  重新登录/换浏览器/清过站点数据后，如果接口又出现返回 {} 的情况，
  在浏览器里打开抖音（我的喜欢等页面），F12 -> Network 随便复制一条
  www-hj.douyin.com 的请求 URL，然后：

    python tools/update_browser_state.py "<粘贴完整请求URL>"

  或者直接指定 webid：

    python tools/update_browser_state.py --webid REDACTED_WEBID

  也可以通过环境变量 / 参数指定 s_v_web_id。只提供 URL 时会自动从 URL 的
  query 里解析 webid、verifyFp/fp（写入 s_v_web_id）。

更新后重启服务（或等下次请求）即生效，无需重新导出 cookie。
"""
import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).parent.parent
STATE_PATH = ROOT / "config" / "browser_state.json"


def main():
    parser = argparse.ArgumentParser(description="更新浏览器设备级参数 webid / s_v_web_id")
    parser.add_argument("url", nargs="?", default="", help="浏览器里复制的请求 URL（www-hj.douyin.com 等）")
    parser.add_argument("--webid", default="", help="直接指定 webid")
    parser.add_argument("--s-v-web-id", dest="s_v_web_id", default="", help="直接指定 s_v_web_id (verifyFp)")
    args = parser.parse_args()

    state = {}
    if STATE_PATH.exists():
        try:
            state = json.loads(STATE_PATH.read_text(encoding="utf-8")) or {}
        except Exception:
            state = {}

    changed = []
    if args.url:
        q = parse_qs(urlparse(args.url).query)
        webid = (q.get("webid") or [""])[0].strip()
        fp = (q.get("verifyFp") or q.get("fp") or [""])[0].strip()
        if webid:
            state["webid"] = webid
            changed.append(f"webid={webid}")
        if fp:
            state["s_v_web_id"] = fp
            changed.append(f"s_v_web_id={fp}")
    if args.webid:
        state["webid"] = args.webid.strip()
        changed.append(f"webid={args.webid.strip()}")
    if args.s_v_web_id:
        state["s_v_web_id"] = args.s_v_web_id.strip()
        changed.append(f"s_v_web_id={args.s_v_web_id.strip()}")

    if not changed:
        print("没有解析到 webid。请粘贴包含 webid=... 的浏览器请求 URL，或用 --webid 指定。")
        sys.exit(1)

    state["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    state["source"] = "tools/update_browser_state.py"
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已更新", STATE_PATH)
    for c in changed:
        print("  ", c)


if __name__ == "__main__":
    main()