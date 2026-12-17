"""SQL 示例训练库：沉淀「问题 → SQL」示例对，问数时自动召回注入提示词（越问越准）。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import SqlExample
from ..schemas import SqlExampleIn, SqlExamplePatch
from ..services.llm.db_tools import find_similar_examples

router = APIRouter(prefix="/sql-examples", tags=["sql-examples"])


def _serialize(row: SqlExample) -> dict:
    return {
        "id": row.id,
        "question": row.question,
        "sql_text": row.sql_text,
        "datasource_id": row.datasource_id,
        "remark": row.remark,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("")
def list_examples(
    keyword: str = Query("", max_length=100),
    datasource_id: int | None = Query(None),
    limit: int = Query(100),
    db: Session = Depends(get_db),
):
    q = db.query(SqlExample)
    if datasource_id:
        q = q.filter((SqlExample.datasource_id == datasource_id) | (SqlExample.datasource_id.is_(None)))
    rows = q.order_by(SqlExample.id.desc()).limit(max(1, min(limit, 500))).all()
    if keyword:
        kw = keyword.lower()
        rows = [
            r
            for r in rows
            if kw in r.question.lower() or kw in r.sql_text.lower() or kw in (r.remark or "").lower()
        ]
    return [_serialize(r) for r in rows]


@router.post("")
def create_example(data: SqlExampleIn, db: Session = Depends(get_db)):
    row = SqlExample(
        question=data.question.strip(),
        sql_text=data.sql_text.strip(),
        datasource_id=data.datasource_id,
        remark=data.remark,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.put("/{example_id}")
def update_example(example_id: int, data: SqlExamplePatch, db: Session = Depends(get_db)):
    row = db.get(SqlExample, example_id)
    if not row:
        raise HTTPException(404, "示例不存在")
    for k in ("question", "sql_text", "datasource_id", "remark"):
        v = getattr(data, k)
        if v is not None:
            setattr(row, k, v)
    db.commit()
    db.refresh(row)
    return _serialize(row)


@router.delete("/{example_id}")
def delete_example(example_id: int, db: Session = Depends(get_db)):
    row = db.get(SqlExample, example_id)
    if not row:
        raise HTTPException(404, "示例不存在")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/search")
def search_examples(body: dict, db: Session = Depends(get_db)):
    """按问题文本检索相似示例（供调试与前端预览注入效果）。"""
    question = str(body.get("question") or "")
    datasource_id = body.get("datasource_id")
    rows = find_similar_examples(db, question, datasource_id)
    return [_serialize(r) for r in rows]
