"""Validate a frozen backend before launch or publication."""
import hashlib
import json
from pathlib import Path


def validate_backend(player):
    backend = Path(player).resolve().parent / 'Backend'
    manifest_path = backend / 'backend-manifest.json'
    if not manifest_path.is_file():
        raise RuntimeError('当前构建缺少已锁定版本的本地服务，未启动游戏。请恢复配套 Backend 快照。')
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        files = manifest.get('files') if isinstance(manifest, dict) else None
        if not isinstance(files, dict) or 'launch.py' not in files:
            raise ValueError('Backend 清单未包含启动文件')
        for name, digest in files.items():
            path = (backend / name).resolve()
            if (not path.is_relative_to(backend) or not path.is_file()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
                raise ValueError('本地服务文件已改变：' + name)
    except (OSError, TypeError, ValueError) as error:
        raise RuntimeError('当前构建的 Backend 快照不完整或已改变，请恢复配套快照。\n' + str(error)) from error
    return backend
