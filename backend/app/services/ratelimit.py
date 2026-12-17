"""简易内存限流：按 IP+场景 的滑动窗口计数（单进程部署适用）。

用于登录/注册等易被暴力尝试的接口；超过阈值返回 429。
"""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_BUCKETS: dict[str, deque] = defaultdict(deque)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def check_rate_limit(key: str, limit: int, window_sec: int) -> None:
    """超阈值直接拒绝（不计数）。"""
    _evict(key, window_sec)
    if len(_BUCKETS[key]) >= limit:
        raise HTTPException(status_code=429, detail="操作过于频繁，请稍后再试")


def record_failure(key: str) -> None:
    """记录一次失败尝试（成功不记录，避免误伤正常用户）。"""
    _BUCKETS[key].append(time.time())


def _evict(key: str, window_sec: int) -> None:
    now = time.time()
    q = _BUCKETS[key]
    while q and q[0] < now - window_sec:
        q.popleft()
