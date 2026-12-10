# -*- coding: utf-8 -*-
"""إعدادات قاعدة البيانات (منطق بلا واجهة، قابل للاختبار): الفتح التلقائي، التحقق من كلمة السر، تغييرها، ومعلومات القاعدة.
كلمة السر تُدخل أول مرة فقط وتُحفظ بـ DPAPI (انظر vault.py)؛ كل تعديل حسّاس بعدها يُطلب فيه إدخالها من جديد."""
import json
import os

from . import crypto, dbpass, vault

ASK_FLAG = "ask_pw.flag"


def _flag():
    return os.path.join(vault._dir(), ASK_FLAG)


def ask_always():
    """True: يطلب البرنامج كلمة سر القاعدة عند كل تشغيل (بدل الفتح التلقائي)."""
    return os.path.exists(_flag())


def set_ask_always(on, pw=None):
    """تفعيل: يمسح الكلمة المحفوظة ويطلبها عند كل تشغيل. إيقاف: يعيد حفظها (تحتاج pw) فيفتح تلقائياً."""
    if on:
        os.makedirs(os.path.dirname(_flag()), exist_ok=True)
        open(_flag(), "w").write("1")
        vault.forget("dbpass")
        return True
    try:
        os.remove(_flag())
    except FileNotFoundError:
        pass
    return bool(pw) and vault.remember("dbpass", pw)


def verify(key_file, pw):
    """هل كلمة سر القاعدة صحيحة؟"""
    try:
        dbpass.unlock(key_file, pw or "")
        return True
    except (crypto.BadKey, ValueError, OSError, KeyError):
        return False


def silent_unlock(key_file):
    """الفتح التلقائي: مفتاح البيانات من الكلمة المحفوظة، أو None إن لم تُحفظ/كانت قديمة/طُلب السؤال عند كل تشغيل."""
    if ask_always() or not dbpass.exists(key_file):
        return None
    pw = vault.recall("dbpass")
    if not pw:
        return None
    try:
        return dbpass.unlock(key_file, pw)
    except (crypto.BadKey, ValueError, OSError, KeyError):
        return None


def change_password(key_file, old, new):
    """يغيّر كلمة السر ويحدّث الكلمة المحفوظة إن كانت مفعّلة. يرمي ValueError/crypto.BadKey."""
    remembered = bool(vault.recall("dbpass"))
    dbpass.change(key_file, old, new)
    if remembered and not ask_always():
        vault.remember("dbpass", new)


def info(repo, conn_file):
    """ملخص للعرض: نوع القاعدة، الموضع، الحجم، والأعداد."""
    out = {"kind": "SQL Server", "where": "", "size_mb": 0.0, "employees": 0, "punches": 0}
    try:
        cfg = json.load(open(conn_file, encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if cfg.get("kind") == "sqlite":
        p = os.path.join(os.path.dirname(conn_file), cfg.get("file", "zkdata.db"))
        out.update(kind="SQLite (مدمجة)", where=p)
        try:
            out["size_mb"] = os.path.getsize(p) / 1048576.0
        except OSError:
            pass
    else:
        out.update(where="%s / %s" % (cfg.get("server", ""), cfg.get("database", "")))
        try:
            r = repo.db.one("SELECT SUM(CAST(size AS BIGINT))*8/1024.0 AS mb FROM sys.database_files")
            out["size_mb"] = float(r["mb"] or 0) if r else 0.0
        except Exception:
            pass
    for k, t in (("employees", "employees"), ("punches", "punches")):
        try:
            r = repo.db.one("SELECT COUNT(*) AS c FROM %s" % t)
            out[k] = int(r["c"] or 0) if r else 0
        except Exception:
            pass
    return out
