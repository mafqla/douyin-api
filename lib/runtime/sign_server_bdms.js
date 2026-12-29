/**
 * a_bogus 常驻签名服务（供 Python 端复用同一 node 进程）
 *
 * 与 sign_cli.js 的区别：进程不退出，按行循环处理请求，省掉每次请求的 node 启动
 * 与 JSVMP 环境初始化开销（单次约 0.35s）。
 *
 * 协议：stdin 每行一个 JSON
 *   {"id": 1, "url": "...", "uifid": "...", "method": "GET", "body": "", "ua": ""}
 * stdout 每行输出
 *   __SIGN_RESULT__{"id":1,"a_bogus":"...","ok":true}
 * 出错：{"id":1,"a_bogus":"","ok":false,"error":"..."}
 */
const path = require('path');
const readline = require('readline');

// bdms 补环境时会改写/删除 global.process，先抓住真实引用
const realProcess = process;
const { get_a_bogus } = require(path.join(__dirname, 'bdms/index.js'));
if (typeof global.process === 'undefined') global.process = realProcess;

const stdout = realProcess.stdout;
const defaultUa = realProcess.env.BDMS_UA || '';
const rl = readline.createInterface({ input: realProcess.stdin });

rl.on('line', (line) => {
    const text = (line || '').trim();
    if (!text) return;
    let req = {};
    let res = { id: null, a_bogus: '', ok: false };
    try {
        req = JSON.parse(text);
    } catch (e) {
        return; // 无法解析的行直接忽略，避免污染协议
    }
    res.id = req.id === undefined ? null : req.id;
    try {
        const ua = req.ua || defaultUa;
        const aBogus = get_a_bogus(
            req.url || '',
            req.uifid || '',
            req.method || 'GET',
            req.body || '',
            ua,
        );
        res = { id: res.id, a_bogus: aBogus || '', ok: !!aBogus };
    } catch (e) {
        res = { id: res.id, a_bogus: '', ok: false, error: String((e && e.stack) || e) };
    }
    if (typeof global.process === 'undefined') global.process = realProcess;
    stdout.write('__SIGN_RESULT__' + JSON.stringify(res) + '\n');
});

// 父进程退出后 stdin 会关闭，这里主动退出，避免留下孤儿 node 进程
rl.on('close', () => realProcess.exit(0));
