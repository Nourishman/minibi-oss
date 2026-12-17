"""订阅推送：邮件 SMTP / 企微机器人 Webhook 发送 + 后台定时调度。"""
import base64
import hashlib
import logging
import smtplib
import threading
import time
from datetime import datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import httpx

from ..database import SessionLocal
from ..models import Dashboard, Subscription, SystemSetting
from ..utils.crypto import decrypt
from . import report_render
from .history import preheat_daily, snapshot_dashboards

log = logging.getLogger("minibi.push")


def get_smtp_config(db) -> dict:
    row = db.get(SystemSetting, 1)
    cfg = dict(row.smtp or {}) if row else {}
    if cfg.get("pass"):
        cfg["pass"] = decrypt(cfg["pass"]) or ""
    return cfg


def send_email(cfg: dict, subject: str, html: str, attachments: list[tuple[str, bytes]], to_addrs: list[str]) -> None:
    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = cfg.get("sender") or cfg.get("user")
    msg["To"] = ", ".join(to_addrs)
    msg.attach(MIMEText(html, "html", "utf-8"))
    for name, data in attachments:
        part = MIMEApplication(data)
        part.add_header("Content-Disposition", "attachment", filename=("utf-8", "", name))
        msg.attach(part)
    port = int(cfg.get("port") or (465 if cfg.get("ssl") else 25))
    if cfg.get("ssl"):
        server = smtplib.SMTP_SSL(cfg["host"], port, timeout=30)
    else:
        server = smtplib.SMTP(cfg["host"], port, timeout=30)
        try:
            server.ehlo()
            server.starttls()
        except Exception:  # noqa: BLE001 服务器不支持 STARTTLS 时按明文继续（内网场景）
            pass
    try:
        if cfg.get("user") and cfg.get("pass"):
            server.login(cfg["user"], cfg["pass"])
        server.sendmail(msg["From"], to_addrs, msg.as_string())
    finally:
        try:
            server.quit()
        except Exception:  # noqa: BLE001
            pass


WECOM_IMAGE_LIMIT = 6  # 企微机器人限频约 20 条/分钟，摘要+图片控制在安全范围


def send_wecom(webhook: str, markdown: str, images: list[tuple[str, bytes]]) -> list[str]:
    """企微机器人：markdown 摘要 + 每个图表组件一张图片（Webhook 不支持文件附件，明细走邮件/MiniBI）。"""
    msgs = []
    r = httpx.post(webhook, json={"msgtype": "markdown", "markdown": {"content": markdown[:4000]}}, timeout=15)
    r.raise_for_status()
    body = r.json()
    if body.get("errcode"):
        raise ValueError(f"企微返回错误：{body.get('errmsg')}")
    msgs.append("markdown 摘要已发送")
    for name, data in images[:WECOM_IMAGE_LIMIT]:
        r2 = httpx.post(
            webhook,
            json={"msgtype": "image", "image": {"base64": base64.b64encode(data).decode(), "md5": hashlib.md5(data).hexdigest()}},
            timeout=20,
        )
        r2.raise_for_status()
        b2 = r2.json()
        if b2.get("errcode"):
            raise ValueError(f"企微图片发送失败：{b2.get('errmsg')}")
        msgs.append(f"图片 {name} 已发送")
    return msgs


def _summary_html(dash_name: str, data_map: dict) -> str:
    rows_html = []
    for entry in data_map.values():
        if entry["type"] == "text":
            continue
        if entry.get("error"):
            rows_html.append(f"<p><b>{entry['title']}</b>：取数失败（{str(entry['error'])[:120]}）</p>")
            continue
        n = len(entry["rows"])
        first = ""
        if entry["type"] == "kpi" and entry["rows"]:
            m0 = entry["measures"][0] if entry["measures"] else None
            if m0:
                al = entry.get("aliases") or {}
                key = next((a["alias"] for a in al.get("measures", []) if a["field"] == m0["field"] and a["agg"] == m0["agg"]), None)
                if key:
                    first = f"：{entry['rows'][0].get(key)}"
        rows_html.append(f"<p><b>{entry['title']}</b>{first}（{n} 行）</p>")
    return (
        f"<h3>{dash_name} · 经营日报</h3>"
        f"<p>生成时间：{datetime.now():%Y-%m-%d %H:%M}</p>"
        + "".join(rows_html)
        + "<p style='color:#888;font-size:12px'>—— 本邮件由 MiniBI 订阅推送自动发送，详见附件。</p>"
    )


def _wecom_markdown(dash_name: str, data_map: dict) -> str:
    lines = [f"## {dash_name} · 经营日报", f"> 生成时间：{datetime.now():%Y-%m-%d %H:%M}"]
    for entry in data_map.values():
        if entry["type"] == "text":
            continue
        if entry.get("error"):
            lines.append(f"{entry['title']}：取数失败（{str(entry['error'])[:50]}）")
            continue
        lines.append(f"**{entry['title']}**：{len(entry['rows'])} 行")
    lines.append("完整数据见附件邮件或登录 MiniBI 查看")
    return "\n".join(lines)


def resolve_watermark(db, username: str) -> str:
    """水印文字：admin 配置，支持 {user}/{date}/{datetime} 动态 token；未启用返回空串。"""
    row = db.get(SystemSetting, 1)
    wm = (row.watermark or {}) if row else {}
    text = str(wm.get("text") or "").strip()
    if not wm.get("enabled") or not text:
        return ""
    now = datetime.now()
    return (
        text.replace("{user}", username or "")
        .replace("{datetime}", now.strftime("%Y-%m-%d %H:%M"))
        .replace("{date}", now.strftime("%Y-%m-%d"))
    ).strip()


def send_dingtalk(webhook: str, secret: str, title: str, markdown_text: str) -> None:
    """钉钉自定义机器人：markdown 消息；配置了加签密钥时按 HMAC-SHA256 签名。"""
    import base64
    import hashlib
    import hmac
    import time
    import urllib.parse

    url = webhook
    if secret:
        ts = str(round(time.time() * 1000))
        string_to_sign = f"{ts}\n{secret}"
        hmac_code = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        url += f"{'&' if '?' in url else '?'}timestamp={ts}&sign={sign}"
    r = httpx.post(
        url,
        json={"msgtype": "markdown", "markdown": {"title": title, "text": markdown_text[:5000]}},
        timeout=15,
    )
    r.raise_for_status()
    body = r.json()
    if body.get("errcode"):
        raise ValueError(f"钉钉返回错误：{body.get('errmsg')}")


def send_feishu(webhook: str, secret: str, title: str, markdown_text: str) -> None:
    """飞书自定义机器人：卡片(markdown)消息；配置了签名校验时带 timestamp+sign。"""
    import base64
    import hashlib
    import hmac
    import time

    payload: dict = {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "text": title}},
            "elements": [{"tag": "markdown", "content": markdown_text[:4000]}],
        },
    }
    if secret:
        ts = str(int(time.time()))
        payload["timestamp"] = ts
        payload["sign"] = base64.b64encode(
            hmac.new(f"{ts}\n{secret}".encode("utf-8"), digestmod=hashlib.sha256).digest()
        ).decode("utf-8")
    r = httpx.post(webhook, json=payload, timeout=15)
    r.raise_for_status()
    body = r.json()
    if body.get("code") not in (0, None) or body.get("StatusCode") not in (0, None):
        raise ValueError(f"飞书返回错误：{body.get('msg') or body.get('StatusMessage')}")


def _resolve_date_token(v: str) -> str:
    """把动态日期 token 解析为 YYYY-MM-DD，便于日报每天自动用当期区间。"""
    from datetime import date, timedelta

    s = (v or "").strip()
    today = date.today()
    month_start = today.replace(day=1)
    next_month = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
    tokens = {
        "{today}": today,
        "{yesterday}": today - timedelta(days=1),
        "{month_start}": month_start,
        "{month_end}": next_month - timedelta(days=1),
        "{last_month_start}": (month_start - timedelta(days=1)).replace(day=1),
        "{last_month_end}": month_start - timedelta(days=1),
        "{year_start}": today.replace(month=1, day=1),
    }
    d = tokens.get(s)
    return d.isoformat() if d else v


def run_subscription(sub_id: int) -> str:
    """执行一次订阅推送，返回状态描述（成功/失败原因）。"""
    db = SessionLocal()
    try:
        sub = db.get(Subscription, sub_id)
        if not sub:
            return "订阅不存在"
        dash = db.get(Dashboard, sub.dashboard_id)
        if not dash:
            return "报表不存在"
        # 安全：执行前复核订阅人查看权限（权限可能被收回）
        from ..models import User as _User
        from ..services import perm as _perm

        owner = db.get(_User, sub.owner_id)
        if owner and owner.role != "admin":
            p = _perm.get_perm(db, owner)
            has_view = any(
                e.get("id") == dash.id and e.get("view") for e in (p.get("dashboard_perms") or [])
            )
            if not has_view:
                sub.last_status = "已跳过：订阅人失去该报表查看权限"
                db.commit()
                return sub.last_status
        import json

        try:
            layout = json.loads(dash.layout or "{}")
        except json.JSONDecodeError:
            layout = {}
        items = layout.get("items") or []
        params_by_ds: dict = {}
        for e in sub.params or []:
            if e.get("dataset_id") and e.get("name"):
                params_by_ds.setdefault(int(e["dataset_id"]), {})[e["name"]] = _resolve_date_token(e.get("value") or "")
        data_map = report_render.fetch_dashboard_data(db, items, params_by_ds=params_by_ds)
        if not data_map:
            return "报表没有可推送的数据组件"

        formats = sub.formats or []
        attachments: list[tuple[str, bytes]] = []
        images: list[tuple[str, bytes]] = []
        stamp = datetime.now().strftime("%Y%m%d")
        from ..models import User as _User

        owner = db.get(_User, sub.owner_id)
        wm_text = resolve_watermark(db, owner.username if owner else "")
        if "excel" in formats:
            attachments.append((f"{dash.name}-{stamp}.xlsx", report_render.build_xlsx(dash.name, data_map, wm_text)))
        if "pdf" in formats:
            attachments.append((f"{dash.name}-{stamp}.pdf", report_render.build_pdf(dash.name, data_map, wm_text)))
        if "png" in formats:
            images = report_render.build_pngs(data_map, wm_text)
            attachments.extend(images)

        sent: list[str] = []
        if "email" in (sub.channels or []):
            cfg = get_smtp_config(db)
            if not cfg.get("host"):
                raise ValueError("未配置邮件服务器（系统设置 → 邮件推送）")
            to_addrs = [a.strip() for a in (sub.emails or "").replace(";", ",").split(",") if a.strip()]
            if not to_addrs:
                raise ValueError("未填写收件邮箱")
            send_email(cfg, f"{dash.name} · 经营日报 {datetime.now():%m-%d}", _summary_html(dash.name, data_map), attachments, to_addrs)
            sent.append(f"邮件→{','.join(to_addrs)}")
        md_text = _wecom_markdown(dash.name, data_map)
        if "wecom" in (sub.channels or []):
            if not sub.webhook:
                raise ValueError("未填写企微 Webhook")
            sent.extend(send_wecom(sub.webhook, md_text, images))
        if "dingtalk" in (sub.channels or []):
            if not sub.dingtalk_webhook:
                raise ValueError("未填写钉钉 Webhook")
            send_dingtalk(sub.dingtalk_webhook, sub.dingtalk_secret or "", f"{dash.name} · 经营日报", md_text)
            sent.append("钉钉摘要已发送")
        if "feishu" in (sub.channels or []):
            if not sub.feishu_webhook:
                raise ValueError("未填写飞书 Webhook")
            send_feishu(sub.feishu_webhook, sub.feishu_secret or "", f"{dash.name} · 经营日报", md_text)
            sent.append("飞书卡片已发送")
        if not sent:
            return "未选择推送渠道"
        status = "推送成功：" + "；".join(sent) + f"（附件 {len(attachments)} 个）"
        sub.last_status = status[:500]
        db.commit()
        return status
    except Exception as exc:  # noqa: BLE001
        status = f"推送失败：{exc}"
        try:
            sub = db.get(Subscription, sub_id)
            if sub:
                sub.last_status = status[:500]
                db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
        log.warning("subscription %s %s", sub_id, status)
        return status
    finally:
        db.close()


# ---------- 后台定时调度：对齐检查 daily/weekly 触发点 ----------
_started = False


def start_scheduler() -> None:
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, daemon=True, name="minibi-scheduler").start()


def _loop() -> None:
    while True:
        time.sleep(15)
        try:
            _tick()
        except Exception:  # noqa: BLE001
            log.exception("scheduler tick error")


def _tick() -> None:
    now = datetime.now()
    db = SessionLocal()
    try:
        # —— 每日作业：T+1 快照定时预热 + 指标历史追加（聚合级增量） ——
        row = db.get(SystemSetting, 1)
        dj = dict(row.daily_job or {}) if row else {}
        dj_hh, dj_mm = str(dj.get("time") or "06:30").split(":")[:2]
        today = now.strftime("%Y-%m-%d")
        if (now.hour, now.minute) == (int(dj_hh), int(dj_mm)) and dj.get("last_date") != today:
            ids = [int(i) for i in (dj.get("dashboard_ids") or []) if str(i).strip().lstrip("-").isdigit()] or None
            warmed = preheat_daily(db, ids) if dj.get("preheat") else 0
            snapped = snapshot_dashboards(db, ids)
            dj["last_date"] = today
            if row:
                row.daily_job = dj
                db.commit()
            log.info("daily job done: preheated=%s snapshots=%s", warmed, snapped)

        subs = db.query(Subscription).filter_by(enabled=True).all()
        for s in subs:
            sch = s.schedule or {}
            hh, mm = (sch.get("time") or "08:30").split(":")[:2]
            if (now.hour, now.minute) != (int(hh), int(mm)):
                continue
            if sch.get("type") == "weekly" and now.weekday() != int(sch.get("weekday") or 0):
                continue
            today = now.strftime("%Y-%m-%d")
            if s.last_run == today:
                continue
            s.last_run = today  # 先落库防重发，再异步执行
            db.commit()
            log.info("subscription %s triggered", s.id)
            threading.Thread(target=run_subscription, args=(s.id,), daemon=True).start()
    finally:
        db.close()
