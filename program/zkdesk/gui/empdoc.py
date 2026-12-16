# -*- coding: utf-8 -*-
"""100.39.1 — رسم «ملف الموظف الكامل» (التصميم المعتمد: ترويسة كحلي وذهبي، شريط الصورة والـ QR، أقسام مرقّمة، تذييل كحلي).

نفس الرسم لكل المخارج: معاينة النافذة، PDF، الطابعة والصورة — كل صفحة بتنرسم بـ QPainter فوق QTextDocument مقسّم صفحات،
والترويسة والتذييل والعلامة المائية والختم بينرسموا فوقها (عشان يطلعوا بكل صفحة وبمكانهم بالضبط)."""
import base64
import html as _html
from datetime import datetime

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (QColor, QFont, QImage, QPageLayout, QPageSize, QPainter, QPainterPath, QPen, QTextDocument, QTextOption)

from .. import empexport as X

PX = 96.0                     # وحدة الرسم: بكسل 96 نقطة/إنش (مثل QTextDocument)
HEAD1, HEAD2, FOOT, SIDE = 118, 70, 40, 36

EN = {
    "ملف موظف — بطاقة شاملة": "Employee file — full record", "تابع ملف الموظف": "Employee file (continued)", "تاريخ الإصدار": "Issued",
    "أصدره": "Issued by", "رقم الملف": "File no.", "الرقم الوظيفي": "Employee no.", "الحالة": "Status", "الفرع": "Branch", "امسح للتحقق": "Scan to verify",
    "صفحة %d من %d": "Page %d of %d", "سري — للاستخدام الداخلي": "Confidential — internal use", "معتمد": "APPROVED", "لا يوجد": "None",
    "لا توجد سجلات بالفترة": "No records in this period", "الشهر": "Month", "سري": "CONFIDENTIAL",
}


def tr(s, lang):
    if lang != "en" or not s:
        return s
    if s in EN:
        return EN[s]
    try:
        from ..i18n import T
        return T(s, "en")
    except Exception:
        return s


_RTL = [True]


def _cells(cells):
    """QTextDocument ما بيقلب أعمدة الجداول بالعربي — بنرتّبها بأنفسنا (أول خلية = يمين الصفحة)."""
    cells = list(cells)
    return "".join(reversed(cells) if _RTL[0] else cells)


def esc(v):
    from .pdf import ltr
    return ltr(_html.escape(str(v)))


def palette(cfg):
    """ألوان الملف: كحلي وذهبي البرنامج (أو لوحة الزبون)، أو أبيض وأسود للطباعة الاقتصادية."""
    if not cfg.get("color", 1):
        return dict(navy="#111111", navy2="#333333", gold="#555555", gold2="#DDDDDD", gold_txt="#222222", cream="#F4F4F4", line="#BBBBBB",
                    zebra="#F7F7F7", ink="#111111", muted="#555555", paper="#FFFFFF", ok="#111111", lt="#111111", ab="#111111", ex="#111111")
    try:
        from . import theme
        navy, navy2, gold = theme.PAL[0], theme.PAL[1], theme.PAL[2]
    except Exception:
        navy, navy2, gold = "#0B1430", "#1B2A5E", "#B8901F"
    from .theme import mix
    return dict(navy=navy, navy2=navy2, gold=mix(gold, "#FFD966", 0.25), gold2=mix(gold, "#FFFFFF", 0.45), gold_txt=mix(gold, "#000000", 0.25),
                cream="#FBF7EA", line=mix(gold, "#FFFFFF", 0.62), zebra="#FBF7EA", ink="#1A2240", muted="#6B7493", paper="#FFFDF7",
                ok="#15803D", lt="#B45309", ab="#B91C1C", ex="#1D4ED8")


def page_size(cfg):
    ps = {"A4": QPageSize.A4, "A5": QPageSize.A5, "Letter": QPageSize.Letter}.get(cfg.get("paper", "A4"), QPageSize.A4)
    s = QPageSize(ps).size(QPageSize.Inch)
    w, h = s.width() * PX, s.height() * PX
    if cfg.get("orient") == "landscape":
        w, h = h, w
    return QSizeF(w, h)


def page_size_obj(cfg):
    return QPageSize({"A4": QPageSize.A4, "A5": QPageSize.A5, "Letter": QPageSize.Letter}.get(cfg.get("paper", "A4"), QPageSize.A4))


def _photo(meta, size=220):
    img = QImage()
    if meta.get("photo"):
        try:
            img.loadFromData(QByteArray(base64.b64decode(meta["photo"])))
        except Exception:
            img = QImage()
    return None if img.isNull() else img.scaled(size, int(size * 1.18), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)


def _initials_img(name, P, w=110, h=130):
    img = QImage(w * 2, h * 2, QImage.Format_ARGB32); img.fill(QColor("#DFE5F5"))
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    parts = [x for x in str(name or "").split() if x]
    txt = "".join(x[0] for x in (parts[:1] + parts[-1:] if len(parts) > 1 else parts)) or "؟"
    f = QFont("Cairo"); f.setPixelSize(int(h * 0.62)); f.setBold(True); p.setFont(f); p.setPen(QColor("#5D6788"))
    p.drawText(QRectF(0, 0, w * 2, h * 2), Qt.AlignCenter, txt); p.end()
    return img


def _qr_img(payload, P):
    try:
        import qrcode
        q = qrcode.QRCode(border=1); q.add_data(payload); q.make(fit=True)
        m = q.get_matrix(); n = len(m); sc = max(2, 240 // n)
        img = QImage(n * sc, n * sc, QImage.Format_RGB32); img.fill(QColor("white"))
        p = QPainter(img); p.setPen(Qt.NoPen); p.setBrush(QColor(P["ink"]))
        for y, row in enumerate(m):
            for x, d in enumerate(row):
                if d:
                    p.drawRect(x * sc, y * sc, sc, sc)
        p.end(); return img
    except Exception:
        return None


# ------------------------------------------------------------------ HTML المحتوى
class Built:
    """المستند المقسّم + كل ما يلزم لرسم الطبقات فوقه."""
    def __init__(self, doc, size, cfg, P, meta, head, issued, n_pages):
        self.doc, self.size, self.cfg, self.P, self.meta, self.head, self.issued, self.n = doc, size, cfg, P, meta, head, issued, n_pages


def _sec_head(num, title, P, note=""):
    a_far = "left" if _RTL[0] else "right"; a_near = "right" if _RTL[0] else "left"
    nt = ("<td align='%s' valign='bottom'><span style='font-size:9pt;color:%s'>%s</span></td>" % (a_far, P["muted"], esc(note))) if note else "<td></td>"
    badge = ("<td width='30' valign='middle'><table cellspacing='0' cellpadding='3'><tr><td bgcolor='%s' align='center' width='22'>"
             "<span style='color:%s;font-size:9pt;font-weight:800'>%s</span></td></tr></table></td>" % (P["navy"], P["gold2"] if P["navy"] != "#111111" else "#FFFFFF", num))
    ttl = "<td valign='middle' align='%s'><span style='font-size:12.5pt;font-weight:800;color:%s'>&nbsp;&nbsp;%s</span></td>" % (a_near, P["gold_txt"], esc(title))
    return ("<table width='100%%' cellspacing='0' cellpadding='0' style='margin-top:10px'><tr>%s</tr></table>"
            "<table width='100%%' cellspacing='0' cellpadding='0' style='margin-bottom:6px'><tr><td bgcolor='%s' style='font-size:1.5pt'>&nbsp;</td></tr></table>"
            % (_cells([badge, ttl, nt]), P["line"]))


def _kv(pairs, P, cols=3):
    if not pairs:
        return ""
    w = int(100 / cols); out = ["<table width='100%' cellspacing='0' cellpadding='3'>"]
    for i in range(0, len(pairs), cols):
        row = ["<td width='%d%%' valign='top'><span style='font-size:8.5pt;color:%s'>%s</span><br><span style='font-size:10.5pt;font-weight:700;color:%s'>%s</span></td>"
               % (w, P["muted"], esc(lbl), P["ink"], esc(val) if val not in ("", None) else "—") for lbl, val in pairs[i:i + cols]]
        row += ["<td width='%d%%'></td>" % w for _ in range(cols - len(pairs[i:i + cols]))]
        out.append("<tr>%s</tr>" % _cells(row))
    out.append("</table>"); return "".join(out)


def _table(heads, rows, P, tones=None, empty="لا توجد سجلات بالفترة"):
    if not rows:
        return "<p style='color:%s;font-size:9pt;margin:4px 0'>%s</p>" % (P["muted"], esc(empty))
    al = "right" if _RTL[0] else "left"
    h = _cells("<th bgcolor='%s' align='%s'><span style='color:%s;font-size:9pt;font-weight:800'>%s</span></th>" % (P["navy"], al, P["gold2"] if P["navy"] != "#111111" else "#FFFFFF", esc(x)) for x in heads)
    body = []
    for i, r in enumerate(rows):
        tone = (tones or [None] * len(rows))[i]
        cells = []
        for j, c in enumerate(r):
            col = P.get(tone, P["ink"]) if (tone and j == len(r) - 1) else P["ink"]
            cells.append("<td align='%s'%s><span style='font-size:9pt;color:%s'>%s</span></td>" % (al, " bgcolor='%s'" % P["zebra"] if i % 2 else "", col, esc(c)))
        body.append("<tr>%s</tr>" % _cells(cells))
    return ("<table width='100%%' cellspacing='0' cellpadding='5' border='0'><thead><tr>%s</tr></thead>%s</table>" % (h, "".join(body)))


def _tiles(items, P):
    if not items:
        return ""
    cells = _cells("<td align='center' width='%d%%' style='border:1px solid %s' bgcolor='#FFFFFF'>"
                    "<span style='font-size:16pt;font-weight:800;color:%s'>%s</span><br><span style='font-size:8.5pt;color:%s'>%s</span></td>"
                    % (int(100 / len(items)), P["line"], P["ink"] if P["navy"] == "#111111" else col, esc(v), P["muted"], esc(lbl)) for v, lbl, col in items)
    return "<table width='100%%' cellspacing='6' cellpadding='7'><tr>%s</tr></table>" % cells


def _docs(files, contracts, P, lang):
    items = [("PDF" if n.lower().endswith(".pdf") else ("IMG" if n.lower().rsplit(".", 1)[-1] in ("png", "jpg", "jpeg", "bmp", "webp") else "FILE"), n) for n, _, _ in files]
    items += [("DOC", c) for c in contracts]
    if not items:
        return "<p style='color:%s;font-size:9pt'>%s</p>" % (P["muted"], tr("لا يوجد", lang))
    tone = {"PDF": ("#B91C1C", "#FEE2E2"), "IMG": ("#1D4ED8", "#DBEAFE"), "DOC": ("#8A6A12", "#FBF3DC"), "FILE": ("#475569", "#F1F5F9")}
    out, cols = ["<table width='100%' cellspacing='6' cellpadding='6'>"], 3
    for i in range(0, len(items), cols):
        row = []
        for k, n in items[i:i + cols]:
            fg, bg = tone[k] if P["navy"] != "#111111" else ("#111111", "#EEEEEE")
            row.append("<td width='33%%' style='border:1px solid %s' bgcolor='#FFFFFF'><span style='background-color:%s;color:%s;font-size:7.5pt;font-weight:800'>&nbsp;%s&nbsp;</span>"
                       "&nbsp;<span style='font-size:9pt;color:%s'>%s</span></td>" % (P["line"], bg, fg, k, P["ink"], esc(n)))
        row += ["<td width='33%'></td>" for _ in range(cols - len(items[i:i + cols]))]
        out.append("<tr>%s</tr>" % _cells(row))
    out.append("</table>"); return "".join(out)


def _sigs(names, P):
    if not names:
        return ""
    cells = _cells("<td align='center' width='%d%%'><span style='color:%s'>- - - - - - - - - - - - - - - - - -</span><br><span style='font-size:9.5pt;color:%s'>%s</span></td>"
                    % (int(100 / len(names)), P["gold"], P["muted"], esc(n)) for n in names)
    return "<table width='100%%' cellspacing='10' cellpadding='4' style='margin-top:22px'><tr>%s</tr></table>" % cells


def body_html(data, cfg, can, issued, by, lang):
    P = palette(cfg); meta = data["emp"]; S = data["sections"]; L = lambda s: tr(s, lang)
    _RTL[0] = lang != "en"
    money_hide = bool(cfg.get("hide_money")); mask_ids = bool(cfg.get("mask_ids"))
    parts = []
    # شريط الصورة والاسم والـ QR
    photo = ""
    if cfg.get("photo", 1):
        photo = "<td width='96' valign='middle'><img src='aurex://photo' width='92' height='108'></td>"
    qr = ""
    if cfg.get("qr", 1):
        qr = ("<td width='100' align='center' valign='middle'><img src='aurex://qr' width='80' height='80'><br>"
              "<span style='font-size:7.5pt;color:%s'>%s</span></td>" % (P["muted"], L("امسح للتحقق")))
    lines = ["<span style='font-size:18pt;font-weight:800;color:%s'>%s</span>" % (P["ink"], esc(meta["name"]))]
    sub = " · ".join(x for x in ("%s: %s" % (L("الرقم الوظيفي"), meta["code"]), L(meta["dept"]), L(meta["job"])) if x and not x.endswith(": "))
    lines.append("<span style='font-size:10pt;color:%s'>%s</span>" % (P["muted"], esc(sub)))
    st_bg, st_fg = ("#DCFCE7", "#15803D") if meta["active"] else ("#FEE2E2", "#B91C1C")
    lines.append("<span style='font-size:10pt;color:%s'>%s: </span><span style='background-color:%s;color:%s;font-size:9pt;font-weight:700'>&nbsp;%s&nbsp;</span>"
                 % (P["muted"], L("الحالة"), st_bg, st_fg, esc(L(meta["status"]))))
    if meta.get("branch"):
        lines.append("<span style='font-size:10pt;color:%s'>%s: %s</span>" % (P["muted"], L("الفرع"), esc(meta["branch"])))
    stamp_gap = "<td width='120'></td>" if cfg.get("stamp", 1) else ""
    parts.append("<table width='100%%' cellspacing='0' cellpadding='10' bgcolor='%s'><tr>%s</tr></table>"
                 % (P["cream"], _cells([photo, "<td valign='middle'>%s</td>" % "<br>".join(lines), stamp_gap, qr])))
    num = 0
    for sec in cfg["order"]:
        if not X.visible(cfg, sec, can):
            continue
        num += 1
        key, title, _ic, kind, _f, _p, _d = X.SEC[sec]
        on = cfg["fields"][sec]; fl = [f for f in X.field_list(sec, can) if on.get(f[0])]
        d = S.get(sec) or {}
        digits = str(num) if lang == "en" else str(num).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
        note = ""
        if sec in ("att_sum", "att_log", "errands"):
            note = "%s → %s" % (meta["a"].isoformat(), meta["b"].isoformat())
        elif sec == "salary" and d.get("month"):
            note = "%s %s" % (L("الشهر"), d["month"])
        if sec == "sigs":
            parts.append(_sigs([L(lbl) for k, lbl, *_ in fl], P)); num -= 1
            continue
        parts.append(_sec_head(digits, L(title), P, note))
        if kind == "kv":
            kv = d.get("kv", {}); pairs = []
            for k, lbl, *_ in fl:
                if k == "_table" or k in d.get("_hidden", ()):          # 100.41.0: حقل مخفي عن هالمستخدم = ما بيطلع ولا عنوانه
                    continue
                v = kv.get(k, "")
                if money_hide and k in X.MONEY.get(sec, ()):
                    v = "••••" if v else v
                elif mask_ids and k in X.MASK and v:
                    v = X.mask(v)
                pairs.append((L(lbl), L(v) if isinstance(v, str) and v in ("شهري", "بالساعة", "على رأس عمله", "معطّل") else v))
            parts.append(_kv(pairs, P))
            if on.get("_table") and d.get("table"):
                heads, rows = d["table"]
                if money_hide and sec == "salary":
                    rows = [[r[0], "••••", "••••", r[3], r[4]] for r in rows]
                parts.append(_table([L(h) for h in heads], rows, P, empty=L("لا توجد سجلات بالفترة")))
        elif kind == "tiles":
            tiles = [(v, L(lbl), col) for k, v, lbl, col in d.get("tiles", []) if on.get(k)]
            parts.append(_tiles(tiles, P))
        elif kind == "table":
            rows = d.get("rows", [])
            parts.append(_table([L(lbl) for k, lbl, *_ in fl], [[r.get(k, "") for k, *_ in fl] for r in rows], P,
                                [r.get("_tone") for r in rows], empty=L("لا توجد سجلات بالفترة")))
        elif kind == "docs":
            parts.append(_docs(d.get("files", []) if on.get("files") else [], d.get("contracts", []) if on.get("contracts") else [], P, lang))
    dirx = "ltr" if lang == "en" else "rtl"
    return ("<html dir='%s'><body style='font-family:Cairo;font-size:10pt;color:%s'>%s</body></html>" % (dirx, P["ink"], "".join(parts))), P


def build(data, cfg, can, issued=None, by="", company=None):
    """يبني المستند المقسّم لصفحات لموظف واحد."""
    issued = issued or datetime.now(); lang = cfg.get("lang", "ar")
    html, P = body_html(data, cfg, can, issued, by, lang)
    size = page_size(cfg)
    doc = QTextDocument(); doc.setDocumentMargin(0)
    opt = QTextOption(); opt.setTextDirection(Qt.LeftToRight if lang == "en" else Qt.RightToLeft); doc.setDefaultTextOption(opt)
    f = QFont("Cairo"); f.setPointSizeF(10); doc.setDefaultFont(f)
    meta = data["emp"]
    ph = _photo(meta) if cfg.get("photo", 1) else None
    doc.addResource(QTextDocument.ImageResource, QUrl("aurex://photo"), ph if ph is not None else _initials_img(meta["name"], P))
    if cfg.get("qr", 1):
        q = _qr_img(X.verify_payload(meta, cfg, issued, by), P)
        if q is not None:
            doc.addResource(QTextDocument.ImageResource, QUrl("aurex://qr"), q)
    doc.setHtml(html)
    fr = doc.rootFrame().frameFormat()
    fr.setTopMargin(HEAD2 + 12); fr.setBottomMargin(FOOT + 14); fr.setLeftMargin(SIDE); fr.setRightMargin(SIDE)
    doc.rootFrame().setFrameFormat(fr)
    # الصفحة الأولى ترويستها أطول: مسافة بأول المستند بفرق الارتفاع
    from PySide6.QtGui import QTextCursor, QTextBlockFormat
    cur = QTextCursor(doc); cur.movePosition(QTextCursor.Start)
    bf = cur.blockFormat(); bf.setTopMargin(HEAD1 - HEAD2 + 6); cur.setBlockFormat(bf)
    doc.setPageSize(size)
    _keep_heads(doc, size, {tr(X.SEC[k][1], lang) for k in X.SEC})
    c = company or {}
    head = dict(name=c.get("name") or "AUREX HR PRO", logo=c.get("logo") or "", by=by, lang=lang, footer=c.get("footer") or "IT-OSAMA ZIDAN · AUREX HR PRO")
    return Built(doc, size, cfg, P, meta, head, issued, max(1, doc.pageCount()))


def _keep_heads(doc, size, titles):
    """عنوان قسم بآخر الصفحة بلا محتوى تحته بينزل لأول الصفحة اللي بعدها (QTextDocument ما بيعرف page-break-after:avoid)."""
    from PySide6.QtGui import QTextFormat, QTextTable
    h = size.height(); lay = doc.documentLayout(); limit = h - (FOOT + 14) - 130
    for fr in doc.rootFrame().childFrames():
        if not isinstance(fr, QTextTable) or fr.rows() != 1 or fr.columns() < 2:
            continue
        txt = "".join(fr.cellAt(0, j).firstCursorPosition().block().text() for j in range(fr.columns()))
        if not any(t and t in txt for t in titles):
            continue
        top = lay.frameBoundingRect(fr).top()
        if top - int(top // h) * h > limit:
            f = fr.format(); f.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore); fr.setFormat(f)


# ------------------------------------------------------------------ رسم صفحة
def _font(px, bold=False):
    f = QFont("Cairo"); f.setPixelSize(int(px)); f.setBold(bold); return f


def paint_page(p, b, i):
    """يرسم الصفحة i (من 0) من Built على الرسّام p بوحدات 96 نقطة/إنش (الرسّام لازم يكون متحجّم للجهاز قبلها)."""
    w, h = b.size.width(), b.size.height(); P = b.P; cfg = b.cfg; lang = b.head["lang"]; L = lambda s: tr(s, lang)
    rtl = lang != "en"
    p.save(); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.fillRect(QRectF(0, 0, w, h), QColor(P["paper"]))
    # العلامة المائية
    if cfg.get("watermark", 1):
        p.save(); p.translate(w / 2, h * 0.47); p.rotate(-30)
        p.setFont(_font(min(w, h) * 0.17, True)); c = QColor(P["gold"]); c.setAlpha(18); p.setPen(c)
        p.drawText(QRectF(-w, -h * 0.12, 2 * w, h * 0.24), Qt.AlignCenter, "AUREX")
        p.setFont(_font(min(w, h) * 0.06, True)); c.setAlpha(26); p.setPen(c)
        p.drawText(QRectF(-w, h * 0.09, 2 * w, h * 0.1), Qt.AlignCenter, "%s · %s" % ("سري", "CONFIDENTIAL"))
        p.restore()
    # المحتوى
    p.save(); p.translate(0, -i * h)
    b.doc.drawContents(p, QRectF(0, i * h, w, h)); p.restore()
    # الترويسة
    hh = HEAD1 if i == 0 else HEAD2
    if P["navy"] == "#111111":
        p.fillRect(QRectF(0, 0, w, hh), QColor("#111111"))
    else:
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(0, 0, w, hh); g.setColorAt(0, QColor(P["navy"])); g.setColorAt(1, QColor(P["navy2"])); p.fillRect(QRectF(0, 0, w, hh), g)
    p.fillRect(QRectF(0, hh, w, 4.5), QColor(P["gold"]))
    r = (hh - 28) if i == 0 else (hh - 22)
    cx = (w - SIDE - r / 2) if rtl else (SIDE + r / 2); cy = hh / 2
    logo_drawn = False
    if b.head.get("logo"):
        img = QImage(b.head["logo"])
        if not img.isNull():
            p.save(); path = QPainterPath(); path.addEllipse(QPointF(cx, cy), r / 2, r / 2); p.setClipPath(path)
            p.fillRect(QRectF(cx - r / 2, cy - r / 2, r, r), QColor("#FFFFFF"))
            p.drawImage(QRectF(cx - r / 2 + 4, cy - r / 2 + 4, r - 8, r - 8), img.scaled(int(r * 3), int(r * 3), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            p.restore(); logo_drawn = True
    p.setPen(QPen(QColor(P["gold"]), 2.5)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(cx, cy), r / 2, r / 2)
    if not logo_drawn:
        p.setFont(_font(r * 0.42, True)); p.setPen(QColor(P["gold2"])); p.drawText(QRectF(cx - r / 2, cy - r / 2, r, r), Qt.AlignCenter, (b.head["name"] or "A")[0].upper())
    tw = w * 0.55; tx = (cx - r / 2 - 14 - tw) if rtl else (cx + r / 2 + 14)
    al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter
    if i == 0:
        p.setFont(_font(23, True)); p.setPen(QColor("#FFFFFF")); p.drawText(QRectF(tx, cy - 32, tw, 34), al, b.head["name"])
        p.setFont(_font(14)); p.setPen(QColor(P["gold2"])); p.drawText(QRectF(tx, cy + 4, tw, 26), al, L("ملف موظف — بطاقة شاملة"))
        info = ["%s: %s" % (L("تاريخ الإصدار"), b.issued.strftime("%Y/%m/%d — %H:%M"))]
        if b.head.get("by"):
            info.append("%s: %s" % (L("أصدره"), b.head["by"]))
        info.append("%s: %s" % (L("رقم الملف"), X.file_no(b.meta, b.issued.date())))
        p.setFont(_font(12.5)); p.setPen(QColor("#C7D0EA"))
        ix = SIDE if rtl else w - SIDE - w * 0.33
        for k, line in enumerate(info):
            p.drawText(QRectF(ix, cy - 34 + k * 22, w * 0.33, 22), (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter, "‎" + line if not rtl else line)
    else:
        p.setFont(_font(18, True)); p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(tx, cy - 24, tw, 28), al, "%s — %s" % (b.meta["name"], b.meta["code"]))
        p.setFont(_font(12.5)); p.setPen(QColor(P["gold2"])); p.drawText(QRectF(tx, cy + 2, tw, 22), al, L("تابع ملف الموظف"))
        p.setFont(_font(12.5)); p.setPen(QColor("#C7D0EA"))
        p.drawText(QRectF(SIDE if rtl else w - SIDE - 200, 0, 200, hh), (Qt.AlignLeft if rtl else Qt.AlignRight) | Qt.AlignVCenter, b.issued.strftime("%Y/%m/%d"))
    # الختم (الصفحة الأولى، بين الاسم والـ QR)
    if i == 0 and cfg.get("stamp", 1):
        sr = 46; sx = (SIDE + (110 if cfg.get("qr", 1) else 0) + 64) if rtl else (w - SIDE - (110 if cfg.get("qr", 1) else 0) - 64); sy = HEAD1 + 18 + 56
        p.save(); p.translate(sx, sy); p.rotate(-14)
        c = QColor(P["gold"]); c.setAlpha(170); p.setPen(QPen(c, 2.6)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(0, 0), sr, sr)
        c.setAlpha(110); p.setPen(QPen(c, 1)); p.drawEllipse(QPointF(0, 0), sr - 5, sr - 5)
        p.setPen(QColor(P["gold_txt"])); p.setFont(_font(11.5, True))
        p.drawText(QRectF(-sr, -sr * 0.62, 2 * sr, sr * 0.5), Qt.AlignCenter, "AUREX")
        p.drawText(QRectF(-sr, -sr * 0.2, 2 * sr, sr * 0.4), Qt.AlignCenter, "HR PRO")
        p.setFont(_font(12.5, True)); p.drawText(QRectF(-sr, sr * 0.14, 2 * sr, sr * 0.5), Qt.AlignCenter, L("معتمد"))
        p.restore()
    # التذييل
    fy = h - FOOT
    p.fillRect(QRectF(0, fy, w, FOOT), QColor(P["navy"])); p.fillRect(QRectF(0, fy - 3, w, 3), QColor(P["gold"]))
    p.setFont(_font(11)); p.setPen(QColor("#C7D0EA"))
    third = (w - 2 * SIDE) / 3
    page_txt = L("صفحة %d من %d") % (i + 1, b.n)
    left, right = (page_txt, b.head["footer"]) if rtl else (b.head["footer"], page_txt)
    p.drawText(QRectF(SIDE, fy, third, FOOT), Qt.AlignLeft | Qt.AlignVCenter, left)
    if cfg.get("watermark", 1):
        p.drawText(QRectF(SIDE + third, fy, third, FOOT), Qt.AlignCenter, L("سري — للاستخدام الداخلي"))
    p.drawText(QRectF(SIDE + 2 * third, fy, third, FOOT), Qt.AlignRight | Qt.AlignVCenter, right)
    p.restore()


# ------------------------------------------------------------------ المخارج
def page_image(b, i, scale=1.0):
    w, h = b.size.width(), b.size.height()
    img = QImage(int(w * scale), int(h * scale), QImage.Format_RGB32); img.fill(QColor("white"))
    p = QPainter(img); p.scale(scale, scale); paint_page(p, b, i); p.end()
    return img


def _paint_all(dev, builts, dpi):
    p = QPainter(dev); first = True
    for b in builts:
        for i in range(b.n):
            if not first:
                dev.newPage()
            first = False
            p.save(); p.scale(dpi / PX, dpi / PX); paint_page(p, b, i); p.restore()
    p.end()


def write_pdf(path, builts, password=""):
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPdfWriter
    cfg = builts[0].cfg
    w = QPdfWriter(path); w.setResolution(300); w.setTitle("AUREX HR PRO — %s" % builts[0].meta["name"]); w.setCreator("AUREX HR PRO")
    w.setPageLayout(QPageLayout(page_size_obj(cfg), QPageLayout.Landscape if cfg.get("orient") == "landscape" else QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    _paint_all(w, builts, w.resolution())
    if password:
        encrypt(path, password)


def can_encrypt():
    try:
        import pypdf  # noqa: F401
        return True
    except Exception:
        return False


def encrypt(path, password):
    from pypdf import PdfReader, PdfWriter
    rd = PdfReader(path); wr = PdfWriter()
    for pg in rd.pages:
        wr.add_page(pg)
    wr.add_metadata(rd.metadata or {})
    wr.encrypt(user_password=password, owner_password=None, algorithm="AES-256")
    with open(path, "wb") as f:
        wr.write(f)


def print_to(printer, builts):
    from PySide6.QtCore import QMarginsF
    cfg = builts[0].cfg
    printer.setFullPage(True)
    printer.setPageLayout(QPageLayout(page_size_obj(cfg), QPageLayout.Landscape if cfg.get("orient") == "landscape" else QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    _paint_all(printer, builts, printer.resolution())


def stacked_image(b, scale=2.0, gap=24):
    """كل صفحات الموظف بصورة وحدة طويلة (صفحة تحت صفحة)."""
    w, h = b.size.width(), b.size.height()
    img = QImage(int(w * scale), int((h * b.n + gap * (b.n - 1)) * scale), QImage.Format_RGB32); img.fill(QColor("#E9E4D6"))
    p = QPainter(img); p.scale(scale, scale)
    for i in range(b.n):
        p.save(); p.translate(0, i * (h + gap)); p.setClipRect(QRectF(0, 0, w, h)); paint_page(p, b, i); p.restore()
    p.end(); return img
