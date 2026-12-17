"""NL2SQL 只读防护：剥离注释、校验仅允许 SELECT/WITH、禁止多语句。

注释剥离是字符串感知的：字符串字面量内部的 `--`、`/* */` 不会被误删
（否则会破坏引号配对，导致 SQL Server 报"标识符太长"等离奇错误）。
"""
import re

_FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|EXEC|EXECUTE|CALL|MERGE|GRANT|REVOKE|"
    r"ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|HANDLER|LOCK|UNLOCK|OUTFILE|DUMPFILE|COPY|COMMENT)\b",
    re.IGNORECASE,
)


def _skip_string(sql: str, i: int) -> int:
    """sql[i] 为单引号，返回对应闭引号下标（'' 转义）；未闭合返回 len(sql)。"""
    n = len(sql)
    i += 1
    while i < n:
        if sql[i] == "'":
            if sql[i + 1 : i + 2] == "'":
                i += 2
                continue
            return i
        i += 1
    return n


def strip_comments(sql: str) -> str:
    out: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            end = _skip_string(sql, i)
            out.append(sql[i : end + 1])
            i = end + 1
            continue
        if ch == "-" and sql[i : i + 2] == "--":
            j = sql.find("\n", i)
            if j == -1:
                break
            out.append(" ")
            i = j  # 保留换行符
            continue
        if ch == "/" and sql[i : i + 2] == "/*":
            j = sql.find("*/", i + 2)
            i = n if j == -1 else j + 2
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out).strip()


def validate_select(sql: str) -> str:
    """校验并清洗只读 SQL，非法则抛 ValueError。"""
    if not sql or not sql.strip():
        raise ValueError("SQL 为空")
    cleaned = strip_comments(sql)
    body = cleaned.rstrip().rstrip(";").rstrip()
    if ";" in body:
        raise ValueError("出于安全考虑，仅允许执行单条 SELECT 查询")
    first = re.match(r"^\s*\(?\s*(SELECT|WITH)\b", body, re.IGNORECASE)
    if not first:
        raise ValueError("仅允许 SELECT / WITH 开头的只读查询")
    m = _FORBIDDEN.search(body)
    if m:
        raise ValueError(f"检测到不允许的关键字：{m.group(1).upper()}")
    return body


def looks_like_select(sql: str) -> bool:
    try:
        validate_select(sql)
        return True
    except ValueError:
        return False
