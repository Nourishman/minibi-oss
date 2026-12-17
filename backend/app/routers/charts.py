"""图表数据 API：把图表配置翻译为聚合 SQL 执行；存储过程结果在本地内存库聚合。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Dataset, User
from ..schemas import ChartRequest
from ..services import perm
from ..services.auth import get_current_user
from ..services.chart_query import cache_key, cache_lookup, cache_store, run_chart_request

router = APIRouter(prefix="/charts", tags=["charts"])


def require_data_view(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """数据查询需要「报表中心」或「数据集」菜单权限，防止未授权用户直接调接口取数。"""
    if user.role == "admin":
        return user
    p = perm.get_perm(db, user)
    if "dashboards" in p["menus"] or "datasets" in p["menus"]:
        return user
    raise HTTPException(status_code=403, detail="无权限查询数据，请联系管理员授权")


@router.post("/data")
def chart_data(req: ChartRequest, _user: User = Depends(require_data_view), db: Session = Depends(get_db)):
    dataset = db.get(Dataset, req.dataset_id)
    if not dataset:
        raise HTTPException(404, "数据集不存在")
    # 同步策略：realtime 直连；cache 准实时 TTL 缓存；daily 离线 T+1 按日快照；nocache 强制绕过
    strategy = dataset.sync_strategy or "realtime"
    key = None
    if strategy != "realtime" and not req.nocache:
        key = cache_key(
            dataset.id, req.dimensions, req.measures, req.filters, req.sorts, req.limit, req.params, daily=(strategy == "daily")
        )
        hit = cache_lookup(db, key, strategy, dataset.cache_ttl or 5)
        if hit:
            out = dict(hit)
            out["cached"] = True
            out["strategy"] = strategy
            return out
    try:
        result = run_chart_request(
            dataset, req.dimensions, req.measures, req.filters, req.sorts, req.limit, req.params
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        from .datasets import _friendly_db_error

        raise HTTPException(400, _friendly_db_error(exc))
    if key:
        cache_store(
            db,
            key,
            dataset.id,
            {
                "columns": result.get("columns"),
                "rows": result.get("rows"),
                "aliases": result.get("aliases"),
                "row_count": result.get("row_count"),
                "truncated": result.get("truncated"),
            },
        )
        result["strategy"] = strategy
    return result
