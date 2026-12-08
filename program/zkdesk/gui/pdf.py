"""قالب مستندات PDF والطباعة: رأس بشعار الشركة (من «بيانات الشركة»)، شريط عنوان، جداول، توقيعات."""
import html as _html
import re
from datetime import datetime
from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

# ألوان خفيفة: خلفيات فاتحة ونص داكن (مريحة للعين وموفّرة للحبر)
NAVY, BLUE, SOFT, LINE, GREY = "#1E40AF", "#BFD7FF", "#F5F9FF", "#DCE7F7", "#64748B"
HEAD, ZEBRA, TOTAL, BAND = "#E6F0FF", "#FAFCFF", "#EEF5FF", "#F0F6FF"
_NUM = re.compile(r"\+?\d+(?:[-/:]\d+)+(?: \d{2}:\d{2})?")


def ltr(text):
    """يمنع انقلاب التواريخ وأرقام الهواتف داخل النص العربي (علامة اتجاه حول كل منها)."""
    return _NUM.sub("\u200e\\g<0>\u200e", text)


def esc(v):
    return ltr(_html.escape(str(v)))


def company():
    """بيانات الشركة المحفوظة + مسار الشعار."""
    from . import pages
    repo = pages._ACTIVE_REPO
    info = {k: (repo.setting("company_" + k, "") if repo else "") or "" for k in ("name", "address", "phone", "email", "tax_no")}
    try:
        from .sys_pages import company_logo_path
        info["logo"] = company_logo_path() or ""
    except Exception:
        info["logo"] = ""
    return info


def header(c, fallback_name=""):
    name = c["name"] or fallback_name
    lines = [c["address"], "  |  ".join(x for x in (c["phone"], c["email"]) if x), "الرقم الضريبي / السجل: %s" % c["tax_no"] if c["tax_no"] else ""]
    text = "<span style='font-size:18pt;font-weight:700;color:%s'>%s</span>" % (NAVY, esc(name))
    text += "".join("<br><span style='font-size:8.5pt;color:%s'>%s</span>" % (GREY, esc(x)) for x in lines if x)
    logo = "<img src='%s' height='64'>" % QUrl.fromLocalFile(c["logo"]).toString() if c["logo"] else ""
    return ("<table width='100%%' cellspacing='0' cellpadding='4'><tr><td width='65%%' align='right'>%s</td><td width='35%%' align='left'>%s</td></tr></table>"
            "<table width='100%%' cellspacing='0' cellpadding='0'><tr><td bgcolor='%s' style='font-size:3pt'>&nbsp;</td></tr></table>") % (text, logo, BLUE)


def band(title, sub=""):
    return ("<br><table width='100%%' cellspacing='0' cellpadding='9'><tr><td bgcolor='%s' align='center'><span style='font-size:15pt;font-weight:700;color:%s'>%s</span>%s</td></tr></table><br>"
            % (BAND, NAVY, esc(title), "<br><span style='font-size:9pt;color:%s'>%s</span>" % (GREY, esc(sub)) if sub else ""))


def info(pairs, per_row=2):
    """مربعات «العنوان: القيمة»."""
    out = "<table width='100%' cellspacing='2' cellpadding='5'>"
    for i in range(0, len(pairs), per_row):
        chunk = pairs[i:i + per_row]
        out += "<tr>" + "<td></td>" * (per_row - len(chunk))
        for k, v in reversed(chunk):
            out += "<td bgcolor='%s' align='right'><span style='color:%s;font-size:8.5pt'>%s</span><br><b>%s</b></td>" % (SOFT, GREY, esc(k), esc(v if v != "" else "—"))
        out += "</tr>"
    return out + "</table><br>"


def table(headers, rows, total_last=False, pad=6):
    out = "<table width='100%%' border='1' cellspacing='0' cellpadding='%d' style='border-color:%s;border-style:solid'><thead><tr>" % (pad, LINE)
    out += "".join("<th bgcolor='%s' style='color:%s'>%s</th>" % (HEAD, NAVY, esc(h)) for h in reversed(headers)) + "</tr></thead>"
    for i, r in enumerate(rows):
        total = total_last and i == len(rows) - 1
        bg = TOTAL if total else (ZEBRA if i % 2 else "#FFFFFF")
        out += "<tr>" + "".join("<td bgcolor='%s' align='center'>%s</td>" % (bg, "<b>%s</b>" % esc(c) if total else esc(c)) for c in reversed(list(r))) + "</tr>"
    return out + "</table>"


def highlight(label, value):
    return ("<br><table width='100%%' cellspacing='0' cellpadding='9'><tr><td bgcolor='#ECFDF5' align='center'><span style='color:#047857;font-size:11pt'>%s</span>"
            "<br><span style='color:#065F46;font-size:20pt;font-weight:700'>%s</span></td></tr></table>") % (esc(label), esc(value))


def signatures(names):
    cells = "".join("<td align='center'><b>%s</b><br><br>..............................</td>" % esc(n) for n in reversed(names))
    return "<br><table width='100%%' cellpadding='6'><tr>%s</tr></table>" % cells


def page(title, body, sub="", fallback_name=""):
    stamp = ltr(datetime.now().strftime("%Y-%m-%d %H:%M"))
    foot = ("<table width='100%%' cellpadding='4'><tr><td bgcolor='%s' align='center'><span style='color:%s;font-size:8pt'>طُبع في %s — AUREX HR PRO — Osama Zidan IT &amp; Communication Technology</span></td></tr></table>"
            % (SOFT, GREY, stamp))
    return ("<html dir='rtl'><body style='font-family:Segoe UI;font-size:10pt;color:#1E293B'>%s%s%s%s</body></html>"
            % (header(company(), fallback_name), band(title, sub), body, foot))


def document(html):
    d = QTextDocument(); d.setHtml(html); return d


def write(path, html, landscape=False):
    w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); w.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)
    w.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
    document(html).print_(w)


def letter(html):
    """خطاب hrx.letter_html برأس الشركة وشريط العنوان نفسيهما."""
    c = company()
    html = ltr(html).replace("<h2 align='center'>%s</h2>" % _html.escape(c["name"]), header(c), 1)
    return re.sub(r"<h1 align='center'>(.*?)</h1>", lambda m: band(_html.unescape(m.group(1))), html, count=1)
