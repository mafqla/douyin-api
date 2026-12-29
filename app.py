import threading

from flask import Flask
from api import api as api_blueprint
from api.direct_api import direct_api as direct_blueprint
from flask_cors import CORS

app = Flask(__name__)
app.register_blueprint(api_blueprint, url_prefix='/aweme/v1/web')
# 精选页面使用/aweme/v2/web
app.register_blueprint(api_blueprint, url_prefix='/aweme/v2/web', name='api_v2')
# 注册无前缀的直播API蓝图
app.register_blueprint(direct_blueprint)

CORS(app, origins='*', supports_credentials=True)  # 解决跨域问题

from push_service import init_push_service

push_manager = init_push_service(app)


def _prewarm_sign_workers():
    """后台预热常驻 node 签名进程，避免首个请求承担 ~0.4s 的启动开销。"""
    from utils.request import Request

    request_instance = Request()
    url = f'{request_instance.HOST}/aweme/v1/web/notice/count/'
    workers = {}
    for kind in ('bdms', 'websign'):
        worker = Request._get_sign_worker(kind)
        if worker is not None:
            workers[kind] = worker
    if 'bdms' in workers:
        workers['bdms'].call({'url': url, 'uifid': '', 'method': 'GET', 'body': '',
                              'ua': request_instance.HEADERS.get('User-Agent', '')})
    if 'websign' in workers:
        workers['websign'].call({'url': url})


threading.Thread(target=_prewarm_sign_workers, name='prewarm-signers', daemon=True).start()


@app.route('/')
def hello_world():  # put application's code here
    return 'Hello World!'


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=3010)
