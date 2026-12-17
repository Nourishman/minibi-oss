"""LLM 分析服务：NL2SQL / 智能解读 / 趋势分析 / 异常检测 / 对话。

未配置 API Key 时自动进入「模拟模式」：NL2SQL 走内置规则，解读/趋势/异常基于真实数据统计生成模板结论，
保证系统开箱可用；接口返回中带 mock 标记以便前端提示。
"""
from __future__ import annotations

import json
import math
import statistics

from ...models import DataSource
from ..engine_manager import get_columns, list_objects, preview_object, run_select
from ..sql_guard import validate_select
from .db_tools import build_examples_block, find_similar_examples
from . import client, prompts


# ---------------------------------------------------------------- 统计工具

def analyze_series(rows: list[dict], label_key: str, value_key: str) -> dict:
    """对 (标签, 数值) 序列做趋势与异常统计，供 LLM 提示词与模拟模式共用。"""
    labels = [str(r.get(label_key)) for r in rows]
    values = [float(r.get(value_key) or 0) for r in rows]
    n = len(values)
    if n == 0:
        return {"n": 0, "flagged": []}
    total = sum(values)
    mean = total / n
    std = statistics.pstdev(values) if n > 1 else 0.0
    slope = 0.0
    if n >= 2:
        xs = list(range(n))
        mx = sum(xs) / n
        denom = sum((x - mx) ** 2 for x in xs) or 1
        slope = sum((x - mx) * (v - mean) for x, v in zip(xs, values)) / denom
    first, last = values[0], values[-1]
    change_pct = ((last - first) / abs(first) * 100) if first else None
    max_i = max(range(n), key=lambda i: values[i])
    min_i = min(range(n), key=lambda i: values[i])

    def pct(p: float) -> float:
        if n == 1:
            return values[0]
        k = (n - 1) * p
        f = int(k)
        c = min(f + 1, n - 1)
        return values_sorted[f] + (k - f) * (values_sorted[c] - values_sorted[f])

    values_sorted = sorted(values)
    q1, q3 = pct(0.25), pct(0.75)
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    flagged = []
    for i, v in enumerate(values):
        z = (v - mean) / std if std else 0.0
        if abs(z) >= 2.0 or v < lo or v > hi:
            flagged.append({"label": labels[i], "value": round(v, 4), "z": round(z, 2)})
    return {
        "n": n,
        "label_key": label_key,
        "value_key": value_key,
        "total": round(total, 4),
        "mean": round(mean, 4),
        "slope": round(slope, 4),
        "first": round(first, 4),
        "last": round(last, 4),
        "change_pct": round(change_pct, 2) if change_pct is not None else None,
        "max": {"label": labels[max_i], "value": round(values[max_i], 4)},
        "min": {"label": labels[min_i], "value": round(values[min_i], 4)},
        "flagged": flagged,
    }


def _rows_to_text(rows: list[dict], max_rows: int = 60) -> str:
    if not rows:
        return "（无数据）"
    cols = list(rows[0].keys())
    lines = [" | ".join(cols)]
    for r in rows[:max_rows]:
        lines.append(" | ".join(str(r.get(c)) for c in cols))
    if len(rows) > max_rows:
        lines.append(f"...（其余 {len(rows) - max_rows} 行省略）")
    return "\n".join(lines)


# ---------------------------------------------------------------- NL2SQL

def build_schema_context(ds: DataSource) -> str:
    parts: list[str] = []
    try:
        objs = list_objects(ds, "table", limit=10)["items"] + list_objects(ds, "view", limit=5)["items"]
    except Exception as exc:  # noqa: BLE001
        return f"（读取元数据失败：{exc}）"
    for o in objs[:15]:
        try:
            cols = get_columns(ds, o["name"], o["kind"])
        except Exception:  # noqa: BLE001
            continue
        kind_label = "视图" if o["kind"] == "view" else "表"
        col_text = ", ".join(f"{c['name']}({c['type']})" for c in cols[:30])
        parts.append(f"[{kind_label}] {o['name']}: {col_text}")
        try:
            prev = preview_object(ds, o["name"], o["kind"], limit=2)
            for r in prev["rows"][:2]:
                parts.append("    样例: " + json.dumps(r, ensure_ascii=False, default=str)[:300])
        except Exception:  # noqa: BLE001
            pass
    return "\n".join(parts) if parts else "（该数据源暂无表或视图）"


_MOCK_SQL_RULES = [
    ("利润", 'SELECT region AS region, category AS category, ROUND(SUM(profit), 2) AS total_profit FROM sales_records GROUP BY region, category ORDER BY total_profit DESC'),
    ("月", 'SELECT STRFTIME(\'%Y-%m\', order_date) AS month, ROUND(SUM(sales_amount), 2) AS total_sales FROM sales_records GROUP BY month ORDER BY month'),
    ("趋势", 'SELECT STRFTIME(\'%Y-%m\', order_date) AS month, ROUND(SUM(sales_amount), 2) AS total_sales FROM sales_records GROUP BY month ORDER BY month'),
    ("品类", 'SELECT category AS category, ROUND(SUM(sales_amount), 2) AS total_sales FROM sales_records GROUP BY category ORDER BY total_sales DESC'),
    ("产品", 'SELECT product AS product, ROUND(SUM(sales_amount), 2) AS total_sales FROM sales_records GROUP BY product ORDER BY total_sales DESC'),
    ("渠道", 'SELECT channel AS channel, ROUND(SUM(sales_amount), 2) AS total_sales FROM sales_records GROUP BY channel ORDER BY total_sales DESC'),
    ("省份", 'SELECT province AS province, ROUND(SUM(sales_amount), 2) AS total_sales FROM sales_records GROUP BY province ORDER BY total_sales DESC'),
    ("地区", 'SELECT region AS region, ROUND(SUM(sales_amount), 2) AS total_sales FROM sales_records GROUP BY region ORDER BY total_sales DESC'),
]


def _mock_chart_suggestion(sql: str) -> dict:
    if "month" in sql:
        return {"type": "line", "x": "month", "y": ["total_sales"]}
    if "GROUP BY region, category" in sql:
        return {"type": "bar", "x": "region", "y": ["total_profit"]}
    return {"type": "bar", "x": "region", "y": ["total_sales"]}


def _mock_nl2sql(ds: DataSource, question: str, limit: int) -> dict:
    sql = None
    for kw, s in _MOCK_SQL_RULES:
        if kw in question:
            sql = s
            break
    if sql is None:
        sql = _MOCK_SQL_RULES[-1][1]
    result = run_select(ds, sql, limit)
    return {
        "sql": sql,
        "explanation": f"【模拟模式】基于问题关键词匹配内置查询：{sql[:80]}…。配置大模型 API Key 后可获得任意问题的精准 NL2SQL。",
        "chart": _mock_chart_suggestion(sql),
        "columns": result["columns"],
        "rows": result["rows"],
        "truncated": result["truncated"],
        "elapsed_ms": result["elapsed_ms"],
        "mock": True,
    }


def nl2sql(ds: DataSource, question: str, limit: int = 200, db=None) -> dict:
    limit = max(10, min(int(limit), 2000))
    if client.is_mock():
        return _mock_nl2sql(ds, question, limit)

    schema = build_schema_context(ds)
    examples_block = build_examples_block(find_similar_examples(db, question, None))
    messages = [
        {"role": "system", "content": prompts.NL2SQL_SYSTEM},
        {"role": "user", "content": f"数据库对象与样例数据：\n{schema}\n{examples_block}\n\n用户问题：{question}"},
    ]
    content = client.chat(messages, json_mode=True)
    # 容错：剥掉可能的 markdown 围栏
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        content = content[content.find("{"): content.rfind("}") + 1]
    parsed = json.loads(content)
    sql = (parsed.get("sql") or "").strip()
    explanation = parsed.get("explanation", "")
    chart = parsed.get("chart") or {}
    if not sql:
        return {"sql": "", "explanation": explanation or "该问题无法用当前数据源回答", "chart": chart,
                "columns": [], "rows": [], "mock": False, "truncated": False, "elapsed_ms": 0}
    sql = validate_select(sql)  # 只读防护
    result = run_select(ds, sql, limit)
    return {
        "sql": sql,
        "explanation": explanation,
        "chart": chart,
        "columns": result["columns"],
        "rows": result["rows"],
        "truncated": result["truncated"],
        "elapsed_ms": result["elapsed_ms"],
        "mock": False,
    }


# ---------------------------------------------------------------- 智能解读

def insight(title: str, chart_type: str, dimensions: list, measures: list, columns: list, rows: list) -> dict:
    user = (
        f"图表标题：{title}\n图表类型：{chart_type}\n"
        f"维度：{json.dumps(dimensions, ensure_ascii=False)}\n"
        f"度量：{json.dumps(measures, ensure_ascii=False)}\n"
        f"查询结果：\n{_rows_to_text(rows)}"
    )
    if client.is_mock():
        return {"text": _mock_insight(dimensions, measures, rows), "mock": True}
    try:
        text = client.chat([{"role": "system", "content": prompts.INSIGHT_SYSTEM},
                            {"role": "user", "content": user}])
        return {"text": text, "mock": False}
    except RuntimeError as exc:
        return {"text": f"大模型调用失败，以下为内置统计解读：\n\n{_mock_insight(dimensions, measures, rows)}\n\n（错误信息：{exc}）",
                "mock": True, "error": True}


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    return f"{v:,}"


def _mock_insight(dimensions: list, measures: list, rows: list) -> str:
    if not rows:
        return "当前查询没有返回数据，请检查过滤条件或数据集配置。"
    m_keys = [m.get("alias") or f"{m.get('agg')}_{m.get('field')}" for m in (measures or [])]
    if not m_keys:
        m_keys = [c for c in rows[0] if isinstance(rows[0][c], (int, float))][:1]
    if not m_keys:
        return f"共返回 {len(rows)} 行明细数据。"
    key = m_keys[0]
    lines = [f"**总体**：共 {len(rows)} 行，{key} 合计 {_fmt(sum(float(r.get(key) or 0) for r in rows))}，"
             f"平均 {_fmt(sum(float(r.get(key) or 0) for r in rows) / len(rows))}。"]
    dim_keys = [d.get("field") for d in (dimensions or [])][:1]
    if dim_keys and dim_keys[0] in rows[0]:
        dk = dim_keys[0]
        top = max(rows, key=lambda r: float(r.get(key) or 0))
        bottom = min(rows, key=lambda r: float(r.get(key) or 0))
        total = sum(float(r.get(key) or 0) for r in rows) or 1
        lines.append(f"**最高**：{top.get(dk)} 为 {_fmt(float(top.get(key) or 0))}，"
                     f"占比 {float(top.get(key) or 0) / total * 100:.1f}%。")
        lines.append(f"**最低**：{bottom.get(dk)} 为 {_fmt(float(bottom.get(key) or 0))}。")
    if len(m_keys) > 1:
        k2 = m_keys[1]
        lines.append(f"**{k2}** 合计 {_fmt(sum(float(r.get(k2) or 0) for r in rows))}。")
    lines.append("\n> 提示：当前为模拟模式解读。在「系统设置」中配置大模型 API Key 后可获得更深入的智能分析。")
    return "\n- ".join([lines[0]] + lines[1:]) if len(lines) > 1 else lines[0]


# ---------------------------------------------------------------- 趋势分析

def trend(rows: list[dict], label_key: str, value_key: str) -> dict:
    stats = analyze_series(rows, label_key, value_key)
    if client.is_mock():
        return {"stats": stats, "text": _mock_trend(stats), "mock": True}
    try:
        text = client.chat([
            {"role": "system", "content": prompts.TREND_SYSTEM},
            {"role": "user", "content": f"时间序列统计量（JSON）：\n{json.dumps(stats, ensure_ascii=False)}\n\n原始数据（前 60 行）：\n{_rows_to_text(rows)}"},
        ])
        return {"stats": stats, "text": text, "mock": False}
    except RuntimeError as exc:
        return {"stats": stats, "text": f"大模型调用失败，以下为内置统计解读：\n\n{_mock_trend(stats)}\n\n（错误信息：{exc}）",
                "mock": True, "error": True}


def _mock_trend(s: dict) -> str:
    if not s.get("n"):
        return "没有可用于趋势分析的数据。"
    direction = "上升" if s["slope"] > 0 else ("下降" if s["slope"] < 0 else "平稳")
    lines = [
        f"**总体趋势**：序列呈{direction}趋势，从 {s['first']} 变化到 {s['last']}"
        + (f"（变化 {s['change_pct']}%）。" if s["change_pct"] is not None else "。"),
        f"**极值**：最高点 {s['max']['label']}（{s['max']['value']}），最低点 {s['min']['label']}（{s['min']['value']}）。",
        f"**均值**：{s['mean']}，合计 {s['total']}。",
    ]
    if s.get("flagged"):
        fl = ", ".join(f"{f['label']}" for f in s["flagged"][:5])
        lines.append(f"**注意**：{fl} 等点偏离明显，建议结合业务大促/政策核实。")
    lines.append("\n> 提示：当前为模拟模式分析。配置大模型 API Key 后可获得更深入的智能解读。")
    return "\n- ".join([lines[0]] + lines[1:]) if len(lines) > 1 else lines[0]


# ---------------------------------------------------------------- 异常检测

def anomaly(rows: list[dict], label_key: str, value_key: str) -> dict:
    stats = analyze_series(rows, label_key, value_key)
    if client.is_mock():
        return {"stats": stats, "text": _mock_anomaly(stats), "mock": True}
    try:
        text = client.chat([
            {"role": "system", "content": prompts.ANOMALY_SYSTEM},
            {"role": "user", "content": f"统计量（含异常标记）：\n{json.dumps(stats, ensure_ascii=False)}\n\n原始数据：\n{_rows_to_text(rows)}"},
        ])
        return {"stats": stats, "text": text, "mock": False}
    except RuntimeError as exc:
        return {"stats": stats, "text": f"大模型调用失败，以下为内置统计解读：\n\n{_mock_anomaly(stats)}\n\n（错误信息：{exc}）",
                "mock": True, "error": True}


def _mock_anomaly(s: dict) -> str:
    if not s.get("flagged"):
        return "未检测到显著异常点（所有点均在 Z-Score 2σ / IQR 1.5 倍范围内）。"
    lines = [f"**检测到 {len(s['flagged'])} 个异常点**（判定规则：|Z|≥2 或超出 IQR 1.5 倍范围）："]
    for f in s["flagged"][:8]:
        lines.append(
            f"- **{f['label']}**：取值 {f['value']}，偏离均值 {f['z']} 个标准差。"
            f"可能原因：大促/集中出货导致的需求激增；统计口径调整；数据录入或同步错误。"
        )
    lines.append("\n**建议**：先核对异常日原始数据与业务动作（活动、价格、渠道），再确认是否为数据质量问题。")
    lines.append("\n> 提示：当前为模拟模式分析。配置大模型 API Key 后可获得更深入的智能解读。")
    return "\n".join(lines)


# ---------------------------------------------------------------- 对话（模拟模式下的内置知识库）

_KB_OVERVIEW = """### 你好，我是 MiniBI 智能助手

当前处于**模拟模式**（未配置大模型 API Key），我可以基于内置知识库为你介绍系统功能。

**本系统（MiniBI）的核心功能：**

| 模块 | 能做什么 |
| --- | --- |
| 数据源管理 | 连接 MySQL / PostgreSQL / SQL Server / SQLite；浏览表、视图、存储过程并预览数据 |
| 数据集 | 基于表 / 视图 / 存储过程 / 自定义 SQL 建模，支持 {参数} 占位与默认值 |
| 报表中心 | 拖拽式搭建看板：折线、柱状、面积、饼图、KPI 指标卡、数据表、文本 |
| 智能分析 | 配置大模型后可用：NL2SQL 自然语言查数、图表解读、趋势分析、异常检测 |
| 外观品牌 | 自定义项目名称与图标，亮色 / 暗色 / 跟随系统皮肤 |

你可以问我：「怎么连接数据库」「如何创建数据集」「SQL 参数怎么用」「怎么配置大模型」「报表编辑器怎么用」等。

> 配置大模型后（系统设置 → 填 Base URL 与 API Key → 测试连接），我可以回答任意数据问题、生成 SQL 并解读图表。"""

_KB_DATASOURCE = """### 数据源管理怎么用

1. 左侧菜单进入「数据源管理」→ 右上角「新建数据源」
2. 选择类型并填写连接信息：
   - MySQL（默认端口 3306）、PostgreSQL（5432）、SQL Server（1433，需系统安装 ODBC Driver 17/18）
   - SQLite：填数据库文件路径即可
3. 点「测试连接」验证，保存后可点「浏览」查看库里的表 / 视图 / 存储过程（大数据量的库支持关键字过滤）

存储过程：浏览抽屉的「存储过程」页签中，输入参数可直接执行并预览结果集，还能保存为数据集。
提示：表很多（万级）时在搜索框输入表名关键字即可，服务端过滤、秒回。"""

_KB_DATASET = """### 如何创建数据集

进入「数据集」→「新建数据集」，支持四种类型：

1. 物理表 / 视图：选数据源后搜索选择对象
2. 存储过程：选择过程并填参数
3. 自定义 SQL：写只读 SELECT（安全防护会拦截增删改）

SQL 参数（占位符）——像这样写：

    SELECT * FROM sales WHERE order_date >= {ksrq} AND order_date < {jsrq}

- 保存后系统自动识别参数名，在对话框里填默认值（管理员兜底）
- 报表编辑器右侧「SQL 参数占位」可临时改值，图表实时刷新并随报表保存
- 查看页顶部参数栏可随时改参数点「查询」刷新全板
- 从其他报表工具迁移的跨行 [可选块] 会自动展平；字符串参数自动加引号"""

_KB_EDITOR = """### 报表编辑器怎么用

「报表中心」→ 新建或打开报表，进入编辑器：

1. 添加图表：从左侧组件库把 折线图 / 柱状图 / 面积图 / 饼图 / 指标卡 / 数据表 / 文本 拖到画布
2. 配置数据：点击组件 → 右侧「数据」页签 → 选数据集 → 加维度（可按年/季/月/日聚合时间）→ 加度量（求和/平均/计数等）→ 可加过滤、排序
3. 修改名称：双击组件标题（或悬停点编辑按钮）直接重命名；度量可填「显示名」改图例文字
4. 样式：右侧「样式」页签改配色、图例、环形/堆叠/条形等
5. 保存：点顶部「保存」；「预览」查看全屏效果

带参数的数据集会在右侧出现「SQL 参数占位」输入框，填值后图表即时出数。"""

_KB_LLM = """### 如何配置大模型（解锁全部 AI 能力）

进入「系统设置」，填写任意 OpenAI 兼容服务：

- OpenAI：https://api.openai.com/v1（模型如 gpt-4o-mini）
- DeepSeek：https://api.deepseek.com/v1（模型如 deepseek-chat）
- 通义千问：https://dashscope.aliyuncs.com/compatible-mode/v1（模型如 qwen-plus）
- Kimi：https://api.moonshot.cn/v1（模型如 moonshot-v1-8k）
- 文心 v2：https://qianfan.baidubce.com/v2（模型如 ernie-4.0-8k-latest）

填 Base URL + API Key + 模型名 → 保存 → 点「测试连接」。

配置成功后可用：AI 助手任意问答、NL2SQL（AI 助手页切换）、图表右上角 AI 按钮的解读 / 趋势分析 / 异常检测。当前若显示模拟模式横幅，说明尚未配置成功。"""

_KB_TROUBLE = """### 常见问题排查

1. 大模型问答没输出 / 报错：到「系统设置」点【测试连接】；检查 Base URL 是否以 /v1 结尾、API Key 是否有效、模型名是否正确；中转服务需支持 /chat/completions
2. 数据库连不上：SQL Server 需安装 ODBC Driver 17/18；点数据源列表的【测试连接】看具体报错
3. 报表提示「SQL 参数缺少取值」：编辑器右侧「SQL 参数占位」填值，或在数据集里配置默认值
4. 提示「对象名无效」：表不在当前数据源指向的库里——确认连接的数据库是否正确，或用 库名.dbo.表名 跨库引用
5. 界面卡顿：大库选表请用搜索框（服务端过滤，支持万表级目录）"""

_KB_APPEARANCE = """### 外观与品牌

「系统设置 → 外观与品牌」中可自定义：

- 项目名称：实时更新侧边栏与浏览器标签页
- 项目图标：上传图片或粘贴 URL
- 皮肤模式：亮色 / 暗色 / 跟随系统，图表配色同步切换"""


def mock_chat_reply(question: str) -> str:
    q = (question or "").strip()
    topics: list[str] = []
    if any(k in q for k in ("数据源", "连接", "数据库", "mysql", "sqlserver", "sql server", "postgresql", "存储过程", "视图", "odbc", "选表")):
        topics.append(_KB_DATASOURCE)
    if any(k in q for k in ("数据集", "sql", "参数", "占位", "建模")):
        topics.append(_KB_DATASET)
    if any(k in q for k in ("报表", "看板", "编辑器", "拖拽", "布局", "改名", "重命名", "标题", "图例", "显示名")):
        topics.append(_KB_EDITOR)
    if any(k in q for k in ("大模型", "llm", "api", "key", "配置", "openai", "deepseek", "通义", "文心", "模型", "智能", "nl2sql")):
        topics.append(_KB_LLM)
    if any(k in q for k in ("报错", "错误", "失败", "无法", "问题", "排查", "不显示", "卡", "没有输出", "看不到", "怎么办")):
        topics.append(_KB_TROUBLE)
    if any(k in q for k in ("皮肤", "暗色", "主题", "外观", "图标", "名称")):
        topics.append(_KB_APPEARANCE)

    if not topics or any(k in q for k in ("功能", "能做什么", "介绍", "帮助", "系统", "做什么")):
        topics.insert(0, _KB_OVERVIEW)

    body = "\n\n---\n\n".join(topics[:2])
    return body + "\n\n> 当前为模拟模式回复。在「系统设置」配置大模型后，我可以回答任意问题并直接分析你的数据。"
