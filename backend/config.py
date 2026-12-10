"""Shared limits for uploads, analysis and local previews."""

import os


def tiling_limit_points() -> int:
    value = os.environ.get('MINE_MAX_TILING_POINTS', '50000000')
    try:
        limit = int(value)
    except ValueError as error:
        raise ValueError('MINE_MAX_TILING_POINTS must be a positive integer') from error
    if limit <= 0:
        raise ValueError('MINE_MAX_TILING_POINTS must be a positive integer')
    return limit


def upload_limit_bytes() -> int:
    value = os.environ.get('MINE_MAX_UPLOAD_MIB', '2048')
    try:
        limit = int(value)
    except ValueError as error:
        raise ValueError('MINE_MAX_UPLOAD_MIB must be a positive integer (MiB)') from error
    if limit <= 0:
        raise ValueError('MINE_MAX_UPLOAD_MIB must be a positive integer (MiB)')
    return limit * 1024**2


def format_size_limit(value: int) -> str:
    if value >= 1024**3:
        return f'{value / 1024**3:g} GiB'
    if value >= 1024**2:
        return f'{value / 1024**2:g} MiB'
    return f'{value} bytes'
