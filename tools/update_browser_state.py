# -*- coding: utf-8 -*-
"""更新 .env 里的浏览器设备级参数（DOUYIN_WEBID / DOUYIN_S_V_WEB_ID）。

什么时候需要跑：
  重新登录/换浏览器/清过站点数据后，如果接口又出现返回 {} 的情况，
  在浏览器里打开抖音（我的喜欢等页面），F12 -> Network 随便复制一条
  www-hj.douyin.com 的请求 URL，然后：

    python tools/update_browser_state.py "<粘贴完整请求URL>"

  或者直接指定 webid：

    python tools/update_browser_state.py --webid <你的webid>

  也可以通过环境变量 / 参数指定 s_v_web_id。只提供 URL 时会自动从 URL 的
  query 里解析 webid、verifyFp/fp（写入 DOUYIN_S_V_WEB_ID）。

更新后重启服务（或等下次请求）即生效，无需重新导出 cookie。
"""
import argparse
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.env import set_env_values


def main():
    parser = argparse.ArgumentParser(description="更新 .env 中的浏览器设备级参数 webid / s_v_web_id")
    parser.add_argument("url", nargs="?", default="", help="浏览器里复制的请求 URL（www-hj.douyin.com 等）")
    parser.add_argument("--webid", default="", help="直接指定 webid")
    parser.add_argument("--s-v-web-id", dest="s_v_web_id", default="", help="直接指定 s_v_web_id (verifyFp)")
    args = parser.parse_args()

    updates = {}
    changed = []
    if args.url:
        q = parse_qs(urlparse(args.url).query)
        webid = (q.get("webid") or [""])[0].strip()
        fp = (q.get("verifyFp") or q.get("fp") or [""])[0].strip()
        if webid:
            updates["DOUYIN_WEBID"] = webid
            changed.append("DOUYIN_WEBID=***")
        if fp:
            updates["DOUYIN_S_V_WEB_ID"] = fp
            changed.append("DOUYIN_S_V_WEB_ID=***")
    if args.webid:
        updates["DOUYIN_WEBID"] = args.webid.strip()
        changed.append("DOUYIN_WEBID=***")
    if args.s_v_web_id:
        updates["DOUYIN_S_V_WEB_ID"] = args.s_v_web_id.strip()
        changed.append("DOUYIN_S_V_WEB_ID=***")

    if not changed:
        print("没有解析到 webid。请粘贴包含 webid=... 的浏览器请求 URL，或用 --webid 指定。")
        sys.exit(1)

    set_env_values(updates)
    print("已更新 .env：")
    for c in changed:
        print("  ", c)


if __name__ == "__main__":
    main()