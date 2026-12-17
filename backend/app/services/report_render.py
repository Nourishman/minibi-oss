"""订阅推送的报表附件生成：Excel / PDF / 图表 PNG。取数复用 chart_query。"""
import io
import re
from datetime import datetime

from ..models import Dataset
from .chart_query import run_chart_request

EXCEL_ROW_LIMIT = 5000
PDF_ROW_LIMIT = 30


def fetch_dashboard_data(db, items: list[dict], limit: int = EXCEL_ROW_LIMIT, params_by_ds: dict | None = None) -> dict:
    """逐组件取数，返回 {item_i: {title,type,subtype,dimensions,measures,columns,rows,error?}}。
    params_by_ds: {dataset_id: {参数名: 值}}，用于参数化 SQL/存储过程数据集。"""
    out: dict = {}
    for it in items or []:
        if it.get("type") == "text" or not it.get("datasetId"):
            continue
        ds = db.get(Dataset, it["datasetId"])
        if not ds:
            continue
        data = it.get("data") or {}
        entry = {
            "title": it.get("title") or it["i"],
            "type": it.get("type"),
            "subtype": it.get("subtype"),
            "dimensions": data.get("dimensions") or [],
            "measures": data.get("measures") or [],
        }
        try:
            res = run_chart_request(
                ds,
                entry["dimensions"],
                entry["measures"],
                data.get("filters"),
                data.get("sorts"),
                limit,
                (params_by_ds or {}).get(it["datasetId"]),
            )
            entry.update(columns=res["columns"], rows=res["rows"], aliases=res.get("aliases"))
        except Exception as exc:  # noqa: BLE001 单个组件失败不影响整份订阅
            entry.update(columns=[], rows=[], error=str(exc))
        out[it["i"]] = entry
    return out


def _safe_sheet(name: str, used: set) -> str:
    base = re.sub(r"[\\/?*\[\]:]", "_", str(name or "数据"))[:28] or "数据"
    n, i = base, 2
    while n in used:
        n = f"{base}_{i}"
        i += 1
    used.add(n)
    return n


def build_xlsx(dash_name: str, data_map: dict, watermark: str = "") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "摘要"
    ws.append(["报表", dash_name, "生成时间", datetime.now().strftime("%Y-%m-%d %H:%M")])
    ws.append([])
    used = {"摘要"}
    for entry in data_map.values():
        if entry["type"] == "text":
            continue
        sheet = wb.create_sheet(_safe_sheet(entry["title"], used))
        if entry.get("error"):
            sheet.append(["取数失败", entry["error"]])
            continue
        sheet.append(list(entry["columns"]))
        for r in entry["rows"]:
            sheet.append([r.get(c) for c in entry["columns"]])
    if watermark:
        # 每个工作表顶部插入合并的水印行（灰色斜体）
        wm_font = Font(color="999999", italic=True, size=9)
        for s in wb.worksheets:
            s.insert_rows(1)
            s["A1"] = watermark
            s["A1"].font = wm_font
            s.merge_cells(f"A1:{get_column_letter(max(s.max_column, 4))}1")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _cjk_font_name():
    """注册一个系统中文字体供 PDF 使用；无可用字体返回 None。"""
    import os

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    candidates = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simsun.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                pdfmetrics.registerFont(TTFont("CJK", p, subfontIndex=0))
                return "CJK"
            except Exception:  # noqa: BLE001
                continue
    return None


def build_pdf(dash_name: str, data_map: dict, watermark: str = "") -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font = _cjk_font_name()
    if not font:
        raise ValueError("服务器缺少中文字体，无法生成 PDF 附件（Windows 需 msyh/simsun，Linux 需 Noto CJK）")
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1cjk", parent=styles["Title"], fontName=font, fontSize=16)
    h2 = ParagraphStyle("h2cjk", parent=styles["Heading2"], fontName=font, fontSize=12)
    normal = ParagraphStyle("ncjk", parent=styles["Normal"], fontName=font, fontSize=9)

    def _draw_wm(canvas, _doc):
        if not watermark:
            return
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#888888"))
        canvas.setFillAlpha(0.08)
        canvas.setFont(font, 11)
        w, h = A4
        for y in range(40, int(h), 130):
            for x in range(-60, int(w), 240):
                canvas.saveState()
                canvas.translate(x, y)
                canvas.rotate(24)
                canvas.drawString(0, 0, watermark)
                canvas.restoreState()
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=dash_name, onPage=_draw_wm)
    story = [Paragraph(f"{dash_name} · 经营日报", h1), Paragraph(f"生成时间：{datetime.now():%Y-%m-%d %H:%M}", normal), Spacer(1, 6 * mm)]
    for entry in data_map.values():
        if entry["type"] == "text":
            continue
        story.append(Paragraph(entry["title"], h2))
        if entry.get("error"):
            story.append(Paragraph(f"取数失败：{entry['error']}", normal))
            story.append(Spacer(1, 4 * mm))
            continue
        if not entry["rows"]:
            story.append(Paragraph("暂无数据", normal))
            story.append(Spacer(1, 4 * mm))
            continue
        head = [str(c) for c in entry["columns"]]
        body = [[("" if r.get(c) is None else str(r.get(c))) for c in entry["columns"]] for r in entry["rows"][:PDF_ROW_LIMIT]]
        t = Table([head] + body, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, -1), font),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2f5cf6")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cccccc")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f7fa")]),
                ]
            )
        )
        story.append(t)
        if len(entry["rows"]) > PDF_ROW_LIMIT:
            story.append(Paragraph(f"…仅展示前 {PDF_ROW_LIMIT} 行，共 {len(entry['rows'])} 行", normal))
        story.append(Spacer(1, 5 * mm))
    doc.build(story)
    return buf.getvalue()


def _pick_mpl_font():
    from matplotlib import font_manager

    names = {f.name.lower() for f in font_manager.fontManager.ttflist}
    for fam in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC"):
        if fam.lower() in names:
            return fam
    return None


def build_pngs(data_map: dict, watermark: str = "") -> list[tuple[str, bytes]]:
    """每个图表组件生成一张 PNG（柱/条/折线/饼按子类型简化绘制），可选平铺水印。"""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fam = _pick_mpl_font()
    if fam:
        plt.rcParams["font.sans-serif"] = [fam]
    plt.rcParams["axes.unicode_minus"] = False

    out: list[tuple[str, bytes]] = []
    for entry in data_map.values():
        if entry["type"] != "chart" or entry.get("error") or not entry["rows"]:
            continue
        dims, meas = entry["dimensions"], entry["measures"]
        if not dims or not meas:
            continue
        al = entry.get("aliases") or {}
        k0 = next((a["alias"] for a in al.get("dimensions", []) if a["field"] == dims[0]["field"]), dims[0]["field"])
        m0 = meas[0]
        km = next((a["alias"] for a in al.get("measures", []) if a["field"] == m0["field"] and a["agg"] == m0["agg"]), m0.get("alias") or m0["field"])
        rows = entry["rows"][:12]
        names = [str(r.get(k0) if r.get(k0) is not None else "-") for r in rows]
        vals = [float(r.get(km) or 0) for r in rows]
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=110)
        sub = entry.get("subtype") or "bar"
        if sub in ("pie", "rose"):
            ax.pie(vals, labels=names, autopct="%1.1f%%", textprops={"fontsize": 9})
            ax.set_title(entry["title"], fontsize=12)
        elif sub in ("line", "area"):
            ax.plot(names, vals, marker="o", linewidth=2)
            if sub == "area":
                ax.fill_between(range(len(names)), vals, alpha=0.2)
            ax.set_xticks(range(len(names)))
            ax.set_xticklabels(names, rotation=30, ha="right", fontsize=8)
            ax.set_title(entry["title"], fontsize=12)
            ax.grid(alpha=0.3)
        else:
            ax.bar(names, vals, color="#2f5cf6")
            ax.set_xticklabels(names, rotation=30, ha="right", fontsize=8)
            ax.set_title(entry["title"], fontsize=12)
            ax.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        if watermark:
            for fy in (0.2, 0.55, 0.9):
                for fx in (0.22, 0.55, 0.88):
                    fig.text(fx, fy, watermark, alpha=0.12, color="gray", fontsize=9, rotation=20, ha="center", va="center")
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        plt.close(fig)
        out.append((f"{entry['title']}.png", buf.getvalue()))
    return out
