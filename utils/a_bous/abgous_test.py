import pprint
import requests
import subprocess
from functools import partial

subprocess.Popen = partial(subprocess.Popen, encoding='utf-8')  # 这三行代码需要放在导入execjs之前

import execjs
import urllib.parse

headers = {
    'accept': 'application/json, text/plain, */*',
    'accept-language': 'zh-CN,zh;q=0.9,en-GB;q=0.8,en-US;q=0.7,en;q=0.6',
    'cache-control': 'no-cache',
    'cookie': 'REDACTED',
    'pragma': 'no-cache',
    'priority': 'u=1, i',
    'referer': 'https://www.douyin.com/user/MS4wLjABAAAA_REDACTED',
    'sec-ch-ua': '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
}

params = {
    'device_platform': 'webapp',
    'aid': '6383',
    'channel': 'channel_pc_web',
    'sec_user_id': 'MS4wLjABAAAA_REDACTED',  # 博主主页网址后半段路径就是ID
    # 'sec_user_id': 'MS4wLjABAAAA_REDACTED',
    'max_cursor': '0',
    'locate_query': 'false',
    'show_live_replay_strategy': '1',
    'need_time_list': '1',
    'time_list_query': '0',
    'whale_cut_token': '',
    'cut_version': '1',
    'count': '18',
    'publish_video_strategy_type': '2',
    'update_version_code': '170400',
    'pc_client_type': '1',
    'version_code': '290100',
    'version_name': '29.1.0',
    'cookie_enabled': 'true',
    'screen_width': '1847',
    'screen_height': '1039',
    'browser_language': 'zh-CN',
    'browser_platform': 'Win32',
    'browser_name': 'Chrome',
    'browser_version': '125.0.0.0',
    'browser_online': 'true',
    'engine_name': 'Blink',
    'engine_version': '125.0.0.0',
    'os_name': 'Windows',
    'os_version': '10',
    'cpu_core_num': '8',
    'device_memory': '8',
    'platform': 'PC',
    'downlink': '10',
    'effective_type': '4g',
    'round_trip_time': '100',
    'webid': '7373962654656054793',
    'msToken': '_oAmCBg7EMDOt3T-1POfW1n6--0o-ASOEdZTCHgmLXSXk0HXBgM6rhfeUL7gQJFKgYt65DHDHpMzBx7IXRNj8sROdxFESJVCc_jDEcVIG1Pje7cJv29tel5uzx5GgFM=',
    'verifyFp': 'verify_REDACTED',
    'fp': 'verify_REDACTED',
}
search_headers = {
    'accept': 'application/json, text/plain, */*',
    'accept-language': 'zh-CN,zh;q=0.9,en-GB;q=0.8,en-US;q=0.7,en;q=0.6',
    'cache-control': 'no-cache',
    'cookie': 'REDACTED',
    'pragma': 'no-cache',
    'priority': 'u=1, i',
    'referer': 'https://www.douyin.com/aweme/v1/web/general/search/single',
    'sec-ch-ua': '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-origin',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
}
search = {
    'device_platform': 'webapp',
    'aid': '6383',
    'channel': 'channel_pc_web',
    'search_channel': 'aweme_general',
    'enable_history': '1',
    'keyword': '国防部官方发布第一条抖音',
    'search_source': 'hot_search_board',
    'query_correct_type': '1',
    'is_filter_search': '0',
    'from_group_id': '',
    'offset': '0',
    'count': '15',
    'need_filter_settings': 1,
    'list_type': 'single',
    'update_version_code': '170400',
    'pc_client_type': '1',
    'version_code': '190600',
    'version_name': '19.6.0',
    'cookie_enabled': 'true',
    'screen_width': '1707',
    'screen_height': '1067',
    'browser_language': 'zh-CN',
    'browser_platform': 'Win32',
    'browser_name': 'Edge',
    'browser_version': '122.0.0.0',
    'browser_online': 'true',
    'engine_name': 'Blink',
    'engine_version': '122.0.0.0',
    'os_name': 'Windows',
    'os_version': '10',
    'cpu_core_num': '12',
    'device_memory': '8',
    'platform': 'PC',
    'downlink': '6.85',
    'effective_type': '4g',
    'round_trip_time': '200',
    'webid': '7321238709821998642',
    'msToken': '4LwDZ9tanGaUfZ7S4pJzPIY9iikffBIT4v46RIkkVMfBx_8yFZEo_DAH3Oa1X3P1iOVXou3JFrIl5Jv7XranNRbbEYjUJ_msKTVJKoqjfjXtCF3276X398Zfe1Dt1YXg3-8='
}
params_str = urllib.parse.urlencode(search)
# print(params_str)
a_bogus = execjs.compile(open('douyin.js').read()).call('get_a_bogus', params_str)
search['a_bogus'] = a_bogus
# response = requests.get('https://www.douyin.com/aweme/v1/web/aweme/post/', params=params, headers=headers)

response = requests.get('https://www.douyin.com/aweme/v1/web/general/search/single/', params=search,
                        headers=search_headers)
pprint.pprint(response.json())
# print(response.json())
