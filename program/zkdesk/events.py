# -*- coding: utf-8 -*-
"""100.21.0 — سجل أحداث النظام لجوال المدير (إشعارات فورية):
server   : توقف SQL ورجوعه، جهاز فرعي انقطع، بطء الشبكة، الصيانة الليلية والتلقائية
security : محاولات دخول خاطئة/قفل حساب، بورت جديد انفتح على السيرفر، جوال جديد/عنوان خارجي جديد، تلاعب
devices  : جهاز بصمة لا يرد، نتيجة «سحب البصمات الآن»
backup   : نتيجة النسخة الاحتياطية
الجوال يسأل كل 45 ثانية عن الجديد (since) ويُشعِر حسب صلاحياته وإعداداته."""
import json
import threading
from datetime import datetime

KEY = "mgr_events"
MAX = 200
KINDS = ("server", "security", "devices", "backup", "approvals")
PERM_OF = {"server": "server", "security": "security", "devices": "devices", "backup": "server",
           "approvals": "approvals"}   # 101.1.0: ما بتطلع بالصلاحيات: mobile.approval_events بيعطيها لمين بيقدر يقرّر بس
_lock = threading.Lock()
_pending = []                      # أحداث لم تُحفظ (القاعدة كانت متوقفة) — تُحفظ مع أول حدث ينجح


def _load(repo):
    try:
        return json.loads(repo.setting(KEY, "[]") or "[]")
    except (ValueError, TypeError):
        return []


def push(repo, kind, title, text="", now=None, ref=None):
    """يضيف حدثاً. لا يرمي أخطاء أبداً (التنبيه لا يجب أن يكسر العمل)."""
    if kind not in KINDS:
        kind = "server"
    ev = {"kind": kind, "title": str(title)[:120], "text": str(text)[:400], "ts": (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")}
    if ref is not None:
        ev["ref"] = ref                                    # 101.1.0: رقم الشي المرتبط (طلب الموافقة)
    with _lock:
        _pending.append(ev)
        try:
            cur = _load(repo)
            nid = (cur[-1]["id"] if cur else 0)
            for e in _pending:
                nid += 1; e["id"] = nid; cur.append(e)
            cur = cur[-MAX:]
            repo.set_setting(KEY, json.dumps(cur, ensure_ascii=False))
            _pending.clear()
            try:                                           # 100.36.0: إشعار جديد ← جوال المدير يعرف فوراً
                from . import livesig
                livesig.bump()
            except Exception:
                pass
            return nid
        except Exception:
            del _pending[:-50]
            return None


def since(repo, since_id=0, perms=None):
    """الأحداث بعد since_id، المسموحة لصلاحيات الجوال فقط."""
    try:
        sid = int(since_id or 0)
    except (TypeError, ValueError):
        sid = 0
    out = []
    for e in _load(repo):
        if e.get("id", 0) <= sid:
            continue
        if perms is not None and PERM_OF.get(e.get("kind"), "server") not in perms:
            continue
        out.append(e)
    return out


def last_id(repo):
    cur = _load(repo)
    return cur[-1]["id"] if cur else 0
