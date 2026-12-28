# -*- coding: utf-8 -*-
"""本地 .env 读写工具（无第三方依赖）。

敏感配置（Cookie、webid、s_v_web_id 等）统一放在项目根目录 .env 中，
.env 已被 .gitignore 忽略，禁止提交到 Git。
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / '.env'
_LINE_RE = re.compile(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$')


def _parse_value(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
        quote = raw[0]
        body = raw[1:-1]
        if quote == '"':
            body = (body.replace('\\n', '\n').replace('\\r', '\r')
                    .replace('\\t', '\t').replace('\\"', '"').replace('\\\\', '\\'))
        return body
    # 未加引号时去掉行尾注释
    idx = raw.find(' #')
    if idx != -1:
        raw = raw[:idx].rstrip()
    return raw


def _quote_value(value: str) -> str:
    value = '' if value is None else str(value)
    escaped = (value.replace('\\', '\\\\').replace('"', '\\"')
               .replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t'))
    return f'"{escaped}"'


def load_env(path=None, override: bool = False) -> dict:
    """读取 .env 并写入 os.environ（默认不覆盖已有环境变量）。"""
    env_path = Path(path) if path else ENV_PATH
    loaded = {}
    if not env_path.exists():
        return loaded
    try:
        lines = env_path.read_text(encoding='utf-8').splitlines()
    except Exception:
        return loaded
    for line in lines:
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        m = _LINE_RE.match(line)
        if not m:
            continue
        key, value = m.group(1), _parse_value(m.group(2))
        loaded[key] = value
        if override or key not in os.environ:
            os.environ[key] = value
    return loaded


def set_env_values(values: dict, path=None) -> None:
    """更新或追加 .env 中的键值，并同步当前进程环境变量。"""
    env_path = Path(path) if path else ENV_PATH
    lines = []
    if env_path.exists():
        try:
            lines = env_path.read_text(encoding='utf-8').splitlines()
        except Exception:
            lines = []
    remaining = {k: '' if v is None else str(v) for k, v in values.items()}
    new_lines = []
    for line in lines:
        m = _LINE_RE.match(line)
        if m and m.group(1) in remaining:
            key = m.group(1)
            new_lines.append(f'{key}={_quote_value(remaining.pop(key))}')
        else:
            new_lines.append(line)
    for key, value in remaining.items():
        new_lines.append(f'{key}={_quote_value(value)}')
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text('\n'.join(new_lines).rstrip('\n') + '\n', encoding='utf-8')
    for k, v in values.items():
        os.environ[k] = '' if v is None else str(v)


load_env()