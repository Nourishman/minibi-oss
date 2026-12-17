"""自定义 SQL 数据集的模板渲染：{参数} 替换 + 其他报表工具的可选块 [ ... ] 展平。

设计要点（全部字符串感知，绝不改动字符串字面量内部）：
- `{参数名}`：执行时替换为参数值——数字裸写、字符串加单引号（'' 转义）；跳过 ODBC 转义（{fn、{d 等）
- 跨行 `[ ... ]`：识别为旧报表工具的"可选块"模板语法，仅去掉方括号保留条件本身；
  单行方括号视为 T-SQL 方括号标识符，原样保留
"""
from __future__ import annotations

import re

from .sql_guard import strip_comments

# 参数名：字母/数字/下划线/中文，1~50 位
_PARAM_RE = re.compile(r"\{([A-Za-z0-9_\u3400-\u4dbf\u4e00-\u9fff]{1,50})\}")
# ODBC 转义前缀（{fn ...} {d '...'} {ts '...'} {oj ...} {call ...} 等），不视为参数
_ODBC_ESCAPES = ("fn", "d", "t", "ts", "oj", "call", "escape", "limit", "guid")


def sql_literal(value) -> str:
    if value is None:
        raise ValueError("SQL 参数取值不能为空")
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _skip_string(sql: str, i: int) -> int:
    """sql[i] 必须是单引号，返回对应闭引号的下标；字符串未闭合时返回 len(sql)。"""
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


_PROC_PREFIX = re.compile(r"^\s*\(?\s*(EXEC|EXECUTE|CALL)\b", re.IGNORECASE)


def is_proc_statement(source: str) -> bool:
    """判断自定义 SQL 是否为存储过程执行语句（EXEC / EXECUTE / CALL 开头）。"""
    if not source:
        return False
    return bool(_PROC_PREFIX.match(strip_comments(source)))


def validate_proc_statement(source: str) -> str:
    """校验存储过程执行语句：仅允许单条 EXEC / EXECUTE / CALL。"""
    cleaned = strip_comments(source)
    body = cleaned.rstrip().rstrip(";").rstrip()
    if not body:
        raise ValueError("存储过程语句为空")
    if ";" in body:
        raise ValueError("存储过程语句仅允许单条执行")
    if not _PROC_PREFIX.match(body):
        raise ValueError("存储过程语句必须以 EXEC / EXECUTE / CALL 开头")
    return body


def flatten_exec_brackets(sql: str) -> str:
    """存储过程语句的参数模板展平：去掉包住参数/参数列表的方括号。

    例：EXEC dbo.P [ {T1},{T2} ] -> EXEC dbo.P  {T1},{T2}
    仅处理内容包含逗号或参数占位的方括号对；方括号标识符（如表名）不受影响。
    """
    out: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            end = _skip_string(sql, i)
            out.append(sql[i : end + 1])
            i = end + 1
            continue
        if ch == "[":
            close = _find_outside_strings(sql, i + 1, "]")
            if close != -1:
                inner = sql[i + 1 : close]
                if "," in inner or "{" in inner or "\n" in inner:
                    out.append(" ")
                    out.append(inner)
                    out.append(" ")
                    i = close + 1
                    continue
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def render_proc_statement(source: str, values: dict) -> str:
    """渲染存储过程执行语句：展平方括号参数模板 + 替换参数。"""
    return _substitute_params(flatten_exec_brackets(source), values or {})


def _find_outside_strings(sql: str, start: int, stop_chars: str) -> int:
    """从 start 起找第一个属于 stop_chars 的字符（跳过字符串字面量），找不到返回 -1。"""
    i, n = start, len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            i = _skip_string(sql, i) + 1
            continue
        if ch in stop_chars:
            return i
        i += 1
    return -1


def extract_params(source: str) -> list[str]:
    """提取 SQL 中出现的参数名（按出现顺序去重，字符串内不识别）。

    兼容两种占位写法：`{参数名}` 与 `${参数名}`。"""
    names: list[str] = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if ch == "'":
            i = _skip_string(source, i) + 1
            continue
        if ch == "$" and source[i + 1 : i + 2] == "{":
            m = _PARAM_RE.match(source, i + 1)
            if m and m.group(1).lower() not in _ODBC_ESCAPES:
                if m.group(1) not in names:
                    names.append(m.group(1))
                i = m.end()
                continue
            i += 1
            continue
        if ch == "{":
            m = _PARAM_RE.match(source, i)
            if m and m.group(1).lower() not in _ODBC_ESCAPES:
                if m.group(1) not in names:
                    names.append(m.group(1))
                i = m.end()
                continue
            i += 1
            continue
        i += 1
    return names


def _flatten_template_blocks(sql: str) -> str:
    out: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            end = _skip_string(sql, i)
            out.append(sql[i : end + 1])
            i = end + 1
            continue
        if ch == "[":
            close = _find_outside_strings(sql, i + 1, "]")
            if close != -1 and "\n" in sql[i + 1 : close]:
                # 跨行可选块：保留内容，去掉成对方括号
                out.append(" ")
                out.append(sql[i + 1 : close])
                out.append(" ")
                i = close + 1
                continue
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _substitute_params(sql: str, values: dict) -> str:
    out: list[str] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            end = _skip_string(sql, i)
            out.append(sql[i : end + 1])
            i = end + 1
            continue
        if ch == "$" and sql[i + 1 : i + 2] == "{":
            m = _PARAM_RE.match(sql, i + 1)
            if m and m.group(1).lower() not in _ODBC_ESCAPES:
                name = m.group(1)
                if name not in values or values[name] is None or values[name] == "":
                    raise ValueError(f"SQL 参数 {{{name}}} 缺少取值，请先填写参数值")
                out.append(sql_literal(values[name]))
                i = m.end()
                continue
            out.append(ch)
            i += 1
            continue
        if ch == "{":
            m = _PARAM_RE.match(sql, i)
            if m and m.group(1).lower() not in _ODBC_ESCAPES:
                name = m.group(1)
                if name not in values or values[name] is None or values[name] == "":
                    raise ValueError(f"SQL 参数 {{{name}}} 缺少取值，请先填写参数值")
                out.append(sql_literal(values[name]))
                i = m.end()
                continue
            out.append(ch)
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def strip_top_level_order_by(sql: str) -> str:
    """去掉最外层的 ORDER BY 子句（SQL Server 派生表中不允许 ORDER BY）。
    仅当 ORDER BY 位于括号深度 0 且不在字符串内时才移除。"""
    depth = 0
    i, n = 0, len(sql)
    last = -1
    while i < n:
        ch = sql[i]
        if ch == "'":
            i = _skip_string(sql, i) + 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and sql[i : i + 8].upper() == "ORDER BY":
            last = i
            i += 8
            continue
        i += 1
    if last == -1:
        return sql
    return sql[:last].rstrip()


def render_dataset_sql(source: str, values: dict) -> str:
    """渲染自定义 SQL：展平模板块 + 替换参数。"""
    return _substitute_params(_flatten_template_blocks(source), values or {})
