/**
 * x-secsdk-web-signature 常驻签名服务（供 Python 端复用同一 node 进程）
 *
 * 与 sign_websign.js 的区别：进程不退出，按行循环处理请求，省掉每次请求的 node 启动
 * 与 secsdk 补环境初始化开销（单次约 0.28s）。
 *
 * 协议：stdin 每行一个 JSON
 *   {"id": 1, "url": "https://www.douyin.com/...?a=1"}
 * stdout 每行输出
 *   __WEBSIGN_RESULT__{"id":1,"uifid":"...","timestamp":"...","signature":"...","ok":true}
 */
const path = require('path');
const readline = require('readline');

// secsdk 补环境里会删除 global.process，先抓住真实引用
const realProcess = process;
const ws = require(path.join(__dirname, 'secsdk/websign_index.js'));
if (typeof global.process === 'undefined') global.process = realProcess;

const stdout = realProcess.stdout;

function parseParam(url, key) {
    const m = String(url).match(new RegExp('[?&]' + key.replace(/[-]/g, '\\$&') + '=([^&]+)'));
    return m ? m[1] : '';
}

const rl = readline.createInterface({ input: realProcess.stdin });

rl.on('line', (line) => {
    const text = (line || '').trim();
    if (!text) return;
    let req = {};
    let res = { id: null, ok: false };
    try {
        req = JSON.parse(text);
    } catch (e) {
        return;
    }
    res.id = req.id === undefined ? null : req.id;
    try {
        if (req.cookie && ws.set_cookie) ws.set_cookie(req.cookie);
        const signed = ws.web_sign(req.url || '');
        res = {
            id: res.id,
            signed_url: signed,
            uifid: parseParam(signed, 'uifid'),
            timestamp: parseParam(signed, 'timestamp'),
            signature: parseParam(signed, 'x-secsdk-web-signature'),
            ok: !!parseParam(signed, 'x-secsdk-web-signature'),
        };
    } catch (e) {
        res = { id: res.id, ok: false, error: String((e && e.stack) || e) };
    }
    if (typeof global.process === 'undefined') global.process = realProcess;
    stdout.write('__WEBSIGN_RESULT__' + JSON.stringify(res) + '\n');
});

// 父进程退出后 stdin 会关闭，这里主动退出，避免留下孤儿 node 进程
rl.on('close', () => realProcess.exit(0));
