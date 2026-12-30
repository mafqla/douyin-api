# -*- coding: utf-8 -*-
"""bd-ticket-guard-client-data 纯算生成。

网页端在 `security-sdk/s_sdk_sign_data_key/web_protect` 里保存 ticket / ts_sign，
在 `security-sdk/s_sdk_crypt_sdk` 里保存 P-256 客户端密钥，在
`security-sdk/s_sdk_server_cert_key` 里保存服务端证书。请求前用客户端私钥与
服务端证书公钥做 ECDH，得到共享密钥后依次做：

1. HKDF-Extract: prk = HMAC-SHA256(32 字节全 0, shared_secret)
2. HKDF-Expand: key = HMAC-SHA256(prk, b"\x01")
3. sign_data = "ticket={ticket}&path={path}&timestamp={timestamp_sec}"
4. req_sign = Base64(HMAC-SHA256(key, sign_data))

最终把 ts_sign、req_content、req_sign、timestamp、t_trust 组成 JSON 再 Base64。
"""
import base64
import hashlib
import hmac
import json
import os
import threading
import time
from urllib.parse import unquote

# P-256 参数
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5


def _b64d(data):
    if isinstance(data, str):
        data = data.encode('ascii')
    return base64.b64decode(data + b'=' * (-len(data) % 4))


def _der_read_tlv(data, offset=0):
    """读取一个 DER TLV，返回 (tag, value_bytes, next_offset)。"""
    tag = data[offset]
    offset += 1
    length = data[offset]
    offset += 1
    if length & 0x80:
        size = length & 0x7F
        length = int.from_bytes(data[offset:offset + size], 'big')
        offset += size
    value = data[offset:offset + length]
    return tag, value, offset + length


def _parse_pkcs8_scalar(private_pem):
    lines = [line.strip() for line in private_pem.strip().splitlines()
             if line.strip() and not line.startswith('-----')]
    der = _b64d(''.join(lines))
    _, outer, _ = _der_read_tlv(der, 0)          # SEQUENCE
    pos = 0
    pos = _der_read_tlv(outer, pos)[2]            # INTEGER version
    pos = _der_read_tlv(outer, pos)[2]            # SEQUENCE algorithm
    _, inner_seq, _ = _der_read_tlv(outer, pos)   # OCTET STRING -> ECPrivateKey(SEQUENCE)
    _, inner, _ = _der_read_tlv(inner_seq, 0)     # ECPrivateKey content
    pos = 0
    pos = _der_read_tlv(inner, pos)[2]            # INTEGER version
    tag, scalar, _ = _der_read_tlv(inner, pos)    # OCTET STRING privateKey
    if tag != 0x04 or len(scalar) != 32:
        raise ValueError('Unexpected EC private key format')
    return int.from_bytes(scalar, 'big')


def _parse_cert_public_point(cert_pem):
    lines = [line.strip() for line in cert_pem.strip().splitlines()
             if line.strip() and not line.startswith('-----')]
    der = _b64d(''.join(lines))
    # SubjectPublicKeyInfo 的 BIT STRING 内是 0x04||X(32)||Y(32)
    marker = b'\x03\x42\x00\x04'
    idx = der.find(marker)
    if idx < 0:
        raise ValueError('Failed to locate P-256 public key in certificate')
    point = der[idx + 4:idx + 68]
    if len(point) != 64:
        raise ValueError('Invalid P-256 public key in certificate')
    x = int.from_bytes(point[:32], 'big')
    y = int.from_bytes(point[32:], 'big')
    return x, y


def _ec_add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % _P == 0:
            return None
        lam = (3 * x1 * x1 + _A) * pow(2 * y1, _P - 2, _P) % _P
    else:
        lam = (y2 - y1) * pow((x2 - x1) % _P, _P - 2, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    y3 = (lam * (x1 - x3) - y1) % _P
    return x3, y3


def _ec_mul(k, point):
    result = None
    addend = point
    while k:
        if k & 1:
            result = _ec_add(result, addend)
        addend = _ec_add(addend, addend)
        k >>= 1
    return result


def _ecdh_shared_secret(private_pem, cert_pem):
    scalar = _parse_pkcs8_scalar(private_pem)
    server_point = _parse_cert_public_point(cert_pem)
    shared_point = _ec_mul(scalar, server_point)
    if shared_point is None:
        raise ValueError('ECDH shared point is infinity')
    return shared_point[0].to_bytes(32, 'big')


def _derive_hmac_key(private_pem, cert_pem):
    shared = _ecdh_shared_secret(private_pem, cert_pem)
    prk = hmac.new(b'\x00' * 32, shared, hashlib.sha256).digest()
    return hmac.new(prk, b'\x01', hashlib.sha256).digest()


def _derive_public_key_b64(private_pem):
    """由客户端私钥推导 P-256 公钥，格式为 base64(0x04 || X || Y)。"""
    scalar = _parse_pkcs8_scalar(private_pem)
    point = _ec_mul(scalar, (_GX, _GY))
    if point is None:
        raise ValueError('Invalid P-256 private key')
    raw = b'\x04' + point[0].to_bytes(32, 'big') + point[1].to_bytes(32, 'big')
    return base64.b64encode(raw).decode('ascii')


def _validate_key_pair(material):
    """发送任何读/写请求前校对私钥与公钥，避免用错密钥触发风控注销。"""
    public_key = material.get('public_key_b64') or ''
    if public_key.startswith('pub.'):
        public_key = public_key[4:]
    if not public_key:
        raise ValueError('ticket guard public key is missing')
    derived = _derive_public_key_b64(material['private_key_pem'])
    if derived != public_key:
        raise ValueError(
            'ticket guard private key does not match public key; '
            'refresh config/bd_ticket_guard.json from the current browser profile')
    material['public_key_b64'] = public_key


def _decode_local_storage_value(value):
    """websign_env.json 的 localStorage 里保存的是 JSON 字符串，兼容直接对象。"""
    if isinstance(value, str):
        value = json.loads(value)
    if isinstance(value, dict) and 'data' in value and isinstance(value['data'], str):
        try:
            return json.loads(value['data'])
        except Exception:
            return value
    return value


class TicketGuardSigner(object):
    def __init__(self, material):
        self._ticket = material['ticket']
        self._ts_sign = material['ts_sign']
        self._public_key_b64 = material['public_key_b64']
        self._hmac_key = _derive_hmac_key(
            material['private_key_pem'], material['server_cert_pem'])

    def generate_headers(self, path, timestamp=None):
        ts = int(timestamp if timestamp is not None else time.time())
        sign_data = 'ticket=%s&path=%s&timestamp=%s' % (self._ticket, path, ts)
        req_sign = base64.b64encode(
            hmac.new(self._hmac_key, sign_data.encode('utf-8'), hashlib.sha256).digest()
        ).decode('ascii')
        payload = {
            'ts_sign': self._ts_sign,
            'req_content': 'ticket,path,timestamp',
            'req_sign': req_sign,
            'timestamp': ts,
            't_trust': 1,
        }
        client_data = base64.b64encode(
            json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        ).decode('ascii')
        return {
            'bd-ticket-guard-client-data': client_data,
            'bd-ticket-guard-ree-public-key': self._public_key_b64,
            'bd-ticket-guard-version': '2',
            'bd-ticket-guard-web-version': '2',
            'bd-ticket-guard-web-sign-type': '1',
        }


_LOCK = threading.Lock()
_SIGNER = None
_SIGNER_SIG = None


def _cookie_ticket_material(root):
    """从本地 config/cookie.json 读取当前会话的 ticket / ts_sign。

    bd_ticket_guard_ticket 与 bd_ticket_guard_tssign 会随浏览器登录态刷新，
    而客户端私钥/服务端证书在同一浏览器 profile 内保持不变；只覆盖动态票据，
    避免 Cookie 更新后仍用旧 ticket 签名导致写接口 403 并注销会话。
    """
    cookie_path = os.path.join(root, 'config', 'cookie.json')
    try:
        with open(cookie_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}

    ticket = ''
    raw_ticket = data.get('bd_ticket_guard_ticket') or data.get('_bd_ticket_crypt_cookie')
    if isinstance(raw_ticket, str) and raw_ticket:
        ticket = unquote(raw_ticket)

    ts_sign = ''
    raw_ts = data.get('bd_ticket_guard_tssign')
    if isinstance(raw_ts, str) and raw_ts:
        decoded = unquote(raw_ts)
        try:
            obj = json.loads(decoded)
            if isinstance(obj, dict):
                ts_sign = obj.get('value', '')
            elif isinstance(obj, str):
                ts_sign = obj
        except ValueError:
            ts_sign = decoded

    result = {}
    if ticket:
        result['ticket'] = ticket
    if isinstance(ts_sign, str) and ts_sign.startswith('ts.'):
        result['ts_sign'] = ts_sign
    return result


def _material_signature(root):
    sig = []
    for rel in ('config/cookie.json', 'config/bd_ticket_guard.json',
                'lib/reverse/websign_env.json'):
        try:
            st = os.stat(os.path.join(root, rel))
            sig.append((st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append(None)
    return tuple(sig)


def _default_material():
    """优先读独立的本机 ticket guard 密钥文件，其次读 websign_env.json。

    动态 ticket / ts_sign 始终以 config/cookie.json 中当前会话的值为准，
    私钥、证书和公钥沿用本地材料。
    """
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    custom = os.path.join(root, 'config', 'bd_ticket_guard.json')
    if os.path.exists(custom):
        with open(custom, 'r', encoding='utf-8') as f:
            data = json.load(f)
        material = {
            'ticket': data['ticket'],
            'ts_sign': data['ts_sign'],
            'private_key_pem': data['private_key_pem'],
            'server_cert_pem': data['server_cert_pem'],
            'public_key_b64': data['public_key_b64'],
        }
    else:
        env_path = os.path.join(root, 'lib', 'reverse', 'websign_env.json')
        with open(env_path, 'r', encoding='utf-8') as f:
            env = json.load(f)
        storage = env.get('localStorage') or {}
        crypt = _decode_local_storage_value(
            storage.get('security-sdk/s_sdk_crypt_sdk', {}))
        sign = _decode_local_storage_value(
            storage.get('security-sdk/s_sdk_sign_data_key/web_protect', {}))
        cert_info = _decode_local_storage_value(
            storage.get('security-sdk/s_sdk_server_cert_key', {}))
        cert_key = _decode_local_storage_value(
            storage.get('security-sdk/s_sdk_cert_key', {}))
        public_key = cert_key.get('data') if isinstance(cert_key, dict) else cert_key
        if isinstance(public_key, str) and public_key.startswith('pub.'):
            public_key = public_key[4:]
        if not (crypt.get('ec_privateKey') and sign.get('ticket') and sign.get('ts_sign')
                and cert_info.get('cert') and public_key):
            raise ValueError('ticket guard key material is incomplete')
        material = {
            'ticket': sign['ticket'],
            'ts_sign': sign['ts_sign'],
            'private_key_pem': crypt['ec_privateKey'],
            'server_cert_pem': cert_info['cert'],
            'public_key_b64': public_key,
        }

    cookie_material = _cookie_ticket_material(root)
    if not cookie_material.get('ticket') or not cookie_material.get('ts_sign'):
        raise ValueError(
            'config/cookie.json is missing bd_ticket_guard_ticket or '
            'bd_ticket_guard_tssign; refusing to sign with stale ticket material')
    material.update(cookie_material)
    _validate_key_pair(material)
    return material


def get_signer():
    global _SIGNER, _SIGNER_SIG
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    sig = _material_signature(root)
    with _LOCK:
        if _SIGNER is None or sig != _SIGNER_SIG:
            _SIGNER = TicketGuardSigner(_default_material())
            _SIGNER_SIG = sig
        return _SIGNER


def generate_ticket_guard_headers(path, timestamp=None):
    return get_signer().generate_headers(path, timestamp=timestamp)