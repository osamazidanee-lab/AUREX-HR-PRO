"""مستودع البيانات: موظفون، أقسام، ورديات. الحقول الحساسة تُشفَّر قبل الحفظ."""
import re
import threading
from . import crypto

# 100.37.1: قوائم JSON بالإعدادات (طلبات الجوال، التعاميم، التوقيعات، الجوالات المربوطة...) بتنقرأ وتتعدّل وتنكتب.
# قفل واحد للبرنامج كله حول «قراءة-تعديل-كتابة»، وقراءتها دايماً من القاعدة مباشرة (مش من نسخة الـ 15 ثانية) —
# قبل كان طلب من الجوال يكتب نسخة قديمة فوق قرار المدير (طلب معتمد يرجع «معلّق»، جوال ملغى ربطه يرجع).
SHARED_LOCK = threading.RLock()
_ACT = threading.local()                 # 100.41.0: مستخدم مؤقت لكل خيط (repo.acting) — لسجل التعديلات
SYSTEM_ACTOR = "النظام"                  # 100.41.0: فاعل المهام الآلية (السحب التلقائي، الجدولة...)


def _fit16(v, n):
    """100.41.0: نص بطول n وحدة UTF-16 بالأكثر (حجم NVARCHAR(n) على SQL Server)، مش n حرف بايثون."""
    v = str(v if v is not None else "")[:n]
    while len(v.encode("utf-16-le")) > 2 * n:
        v = v[:-1]
    return v


FRESH_KEYS = frozenset(("loan_pauses", "fix_list", "swap_list", "ask_list", "bc_list", "bc_reads", "esign_docs", "mobile_devices",
                        "mobile_emp_devices", "tg_links", "settlements", "deleted_codes", "emp_groups", "emp_pin_fails",
                        "app_emp_role", "app_emp_over", "archive_cut", "ot_appr_hist"))   # 100.39.1


def _chunks(ids, n=500):
    """100.39.1: تقسيم قائمة معرّفات لدفعات (SQL Server بيقبل لحد 2100 معامل بالطلب الواحد)."""
    ids = list(ids)
    return [ids[i:i + n] for i in range(0, len(ids), n)]


def _sig_tables(*tables):
    """100.37.1: كتابة داخل db.tx() (raw_x) ما بتمرّ على db.x — نخبّر الجوالات المنتظرة إن البيانات تغيّرت."""
    try:
        from .sqlsrv import _sig
        for t in tables:
            _sig(table=t)
    except Exception:
        pass


SENSITIVE_TEXT = ("phone", "national_id", "email", "bank_account", "bank_iban", "bank_accounts", "wallet_no")
SENSITIVE_NUM = ("hourly_rate", "base_salary", "allowances", "ot_rate")
EMP_COLS = ("code", "name_ar", "name_en", "dept_id", "job_title", "shift_id", "hire_date", "salary_type", "phone", "national_id", "email",
            "hourly_rate", "base_salary", "allowances", "auth_methods", "card_no", "device_uid", "notes", "active", "ot_rate", "pattern_id", "pattern_start",
            # بيانات شخصية/عائلية/وظيفية موسّعة (انظر schema.EMP_NEW2)
            "marital_status", "kids_count", "dependents_count", "wives_count", "education", "major", "religion", "birth_place", "nationality",
            "passport_no", "governorate", "region", "address", "emergency_name", "emergency_relation", "emergency_phone",
            "job_category", "last_promotion", "prev_job", "prev_employer", "appoint_type",
            # تواريخ انتهاء (انظر schema.EMP_NEW3) — لتنبيهات صفحة "متابعة الموظفين"
            "iqama_exp", "passport_exp", "contract_end",
            # بيانات البنك (مشفّرة) + صورة شخصية وصورة هوية (Base64 — انظر schema.EMP_NEW5)
            "bank_name", "bank_account", "bank_iban", "bank_address", "photo_b64", "id_photo_b64", "birth_date",
            # دوام وبيانات عمل (schema.EMP_NEW7)
            "rest_days", "gender", "blood_type", "work_location", "probation_end", "insurance_no", "work_nature",
            # توسعة 10.3 (schema.EMP_NEW8): أساسية/دوام/وظيفية/راتب/بنوك متعددة/بصمة
            "nickname", "mother_name", "phone2", "whatsapp", "notify_wa", "notify_mail", "daily_hours", "break_min", "late_grace", "early_grace", "absent_limit", "late_deduct", "count_break", "need_in", "need_out", "mobile_ok", "need_gps", "leave_annual", "leave_sick", "leave_emerg", "leave_carry", "carry_over", "alt_shifts", "grade", "manager_name", "cost_center", "confirm_date", "next_review", "permit_no", "permit_exp", "license_info", "skills", "languages", "career_log", "custody_note", "pay_cycle", "pay_day", "pay_method", "salary_from", "month_days", "allow_json", "deduct_json", "ot_weekday", "ot_holiday", "ot_cap", "ot_min", "commission_pct", "attend_bonus", "annual_bonus", "bank_accounts", "wallet_provider", "wallet_no", "bank_split", "fp_color", "fp_auto", "fp_fingers", "device_priv", "work_start", "work_end", "day_hours",
            # 100.37.3 (schema.EMP_NEW10): انتهاء الفحص الطبي
            "medical_exp")


def mobile_label(source):
    """تسمية مصدر البصمة إذا كانت من جوال الموظف (للأيقونة بالبرنامج)، وإلا نص فارغ."""
    src = str(source or "")
    if src == "mobile-offline":
        return "جوال (دون اتصال)"
    return "جوال" if src.startswith("mobile") else ""


class Repo:
    def __init__(self, db, master_key):
        self.db, self.f = db, crypto.Fields(master_key)
        from . import auditchain
        if master_key and not getattr(db, "audit_key", None):      # 100.30.1: سجل التدقيق يُوقَّع بمفتاح مشتق من مفتاح القاعدة
            auditchain.attach(db, master_key)
        self._dec_cache = {}
        self._lone_rest_init()

    def _lone_rest_init(self):
        """100.51.1: بصمة واحدة في يوم راحة الموظف لا تُحتسب يوم عمل — تسري من أول الشهر التالي لأول تشغيل لهذه النسخة،
        فرواتب الأشهر السابقة لا تتغيّر إطلاقاً."""
        from datetime import date
        from . import attendance
        try:
            r0 = self.db.one("SELECT v FROM meta WHERE k=?", ("cfg_lone_rest_from",))   # 100.53.0: قراءة مباشرة بلا تعبئة مخزن الإعدادات
            v = (r0 or {}).get("v") or ""
            if not v:
                t = date.today(); v = ("%04d-%02d-01" % ((t.year + 1, 1) if t.month == 12 else (t.year, t.month + 1)))
                try:                                        # الإعدادات انقرت للتو كلها: إدخال مباشر بلا رحلة فحص إضافية
                    self.db.insert("meta", {"k": "cfg_lone_rest_from", "v": v})
                    c = self.__dict__.get("_cfg")
                    if c is not None:
                        c[1]["lone_rest_from"] = v
                except Exception:                           # جهاز تاني سبقنا وحفظه: نقرأ قيمته
                    self.__dict__.pop("_cfg", None); v = self.setting("lone_rest_from", "") or v
            attendance.LONE_REST_FROM = date.fromisoformat(v)
        except Exception:
            pass

    # ---------------- أقسام
    # ألوان افتراضية مريحة للعين تُسند تلقائياً للأقسام الجديدة التي لا تحدد لوناً (دورية).
    DEPT_PALETTE = ("#9a6a3c", "#2563eb", "#16a34a", "#dc2626", "#0d9488", "#ca8a04", "#d946ef", "#0ea5e9", "#64748b", "#ec4899")

    def departments(self):
        rows = self.db.q("SELECT id,name_ar,name_en,manager,color FROM departments ORDER BY name_ar")
        for i, d in enumerate(rows):
            if not d.get("color"):
                d["color"] = self.DEPT_PALETTE[i % len(self.DEPT_PALETTE)]
        if self.scope:                                   # 100.18.0: مستخدم مقيّد بأقسام يرى أقسامه فقط
            rows = [d for d in rows if d["id"] in self.scope]
        return rows

    def add_department(self, name_ar, name_en="", manager="", color=""):
        if not name_ar.strip():
            raise ValueError("اسم القسم مطلوب")
        return self.db.insert("departments", {"name_ar": name_ar.strip(), "name_en": name_en.strip(), "manager": manager.strip(), "color": color.strip()})

    def delete_department(self, did):
        self.db.x("DELETE FROM departments WHERE id=?", (did,))

    # ---------------- ورديات
    def shifts(self):
        return self.db.q("SELECT id,name,start_t,end_t,grace_min,break_min,ot_mult,weekend,active FROM shifts ORDER BY name")

    def add_shift(self, name, start_t="08:00", end_t="16:00", grace_min=10, break_min=0, ot_mult=1.5, weekend="4,5"):
        if not name.strip():
            raise ValueError("اسم الوردية مطلوب")
        return self.db.insert("shifts", {"name": name.strip(), "start_t": start_t, "end_t": end_t, "grace_min": int(grace_min),
                                         "break_min": int(break_min), "ot_mult": float(ot_mult), "weekend": weekend})

    # ---------------- موظفون
    def _enc(self, d):
        out = dict(d)
        for k in SENSITIVE_TEXT + SENSITIVE_NUM:
            if k in out:
                out[k] = self.f.enc(k, out[k])
        return out

    def _dec(self, r):
        # ذاكرة مؤقتة لفك التشفير: نفس الصف الخام بالضبط يعطي نفس الناتج، فلا نفك تشفيره مرة ثانية.
        # أي تعديل على الموظف يغيّر الصف الخام فيُفك من جديد تلقائياً — لا خطر عرض بيانات قديمة.
        # 100.30.1 (5000 موظف): الصور (عشرات الكيلوبايتات لكل موظف) لا تُفك ولا تتغيّر بفك التشفير، فلا تدخل مفتاح الذاكرة
        # (كان حساب بصمة المفتاح يمرّ على كل صورة مع كل قراءة) — تُنسخ كما هي من الصف الخام بنفس موضعها.
        d = dict(r)
        ph = [c for c in self.PHOTO_COLS if c in d]
        try:
            key = tuple((k, v) for k, v in d.items() if k not in ph); hit = self._dec_cache.get(key)
        except TypeError:                                   # قيمة غير قابلة للتجزئة: بلا ذاكرة
            return self._dec_raw(r)
        if hit is None:
            if len(self._dec_cache) > 20000:
                self._dec_cache.clear()
            hit = self._dec_raw(d)
            for c in ph:
                hit[c] = None                               # لا نحتفظ بالصورة بالذاكرة؛ الموضع فقط
            self._dec_cache[key] = hit
        out = dict(hit)
        for c in ph:
            out[c] = d[c]
        return out

    def _dec_raw(self, r):
        r = dict(r)
        for k in SENSITIVE_TEXT:
            r[k] = self.f.dec(k, r.get(k, ""))
        for k in SENSITIVE_NUM:
            r[k] = self.f.dec_num(k, r.get(k, ""))
        r["name"] = r.get("name_ar") or r.get("name_en") or r.get("code")
        return r

    def next_code(self):
        """رقم الموظف التالي بالترتيب (1، 2، 3...) — يشمل المعطَّلين لأن رقمهم محجوز، وبغض النظر عن نطاق أقسام المستخدم."""
        nums = [int(r["code"]) for r in self.db.q("SELECT code FROM employees") if str(r["code"]).isdigit()]
        return str(max(nums) + 1 if nums else 1)

    def next_device_uid(self):
        """رقم البصمة التسلسلي التالي (مكان المستخدم داخل الجهاز، 1..65535): أكبر رقم مستعمل + 1، ويحجز أرقام الموظفين العددية
        التي تُستعمل رقماً للجهاز عند غياب device_uid. يرجع 0 إن امتلأ المدى."""
        used = set()
        for r in self.db.q("SELECT code, device_uid FROM employees"):
            u = int(r["device_uid"] or 0)
            if u:
                used.add(u)
            elif str(r["code"]).isdigit() and 0 < int(r["code"]) <= 65535:
                used.add(int(r["code"]))
        n = max(used) + 1 if used else 1
        if n > 65535:
            gaps = [i for i in range(1, 65536) if i not in used]
            n = gaps[0] if gaps else 0
        return n

    def renumber_device_uids(self):
        """يعيد ترقيم «رقم البصمة» لكل الموظفين بالترتيب 1، 2، 3... (حسب رقمهم الحالي ثم رقم الموظف) بلا فراغات.
        محلي فقط: بعده يجب «إرسال الموظفين» للجهاز. يرجع عدد من تغيّر رقمه."""
        rows = [dict(r) for r in self.db.q("SELECT id, code, device_uid FROM employees")]
        def key(r):
            u = int(r["device_uid"] or 0)
            c = int(r["code"]) if str(r["code"]).isdigit() else 10 ** 12
            return (u if u else 10 ** 9, c, str(r["code"]))
        rows.sort(key=key)
        changed = 0
        for n, r in enumerate(rows, 1):
            if int(r["device_uid"] or 0) != n:
                self.db.x("UPDATE employees SET device_uid=? WHERE id=?", (n, r["id"])); changed += 1
        return changed

    def add_employee(self, **kw):
        code = str(kw.get("code", "")).strip()
        if not code:
            raise ValueError("رقم الموظف مطلوب")
        if self.db.one("SELECT id FROM employees WHERE code=?", (code,)):
            raise ValueError("رقم الموظف مستخدم مسبقاً")
        kw["code"] = code
        if not int(kw.get("device_uid") or 0):          # رقم البصمة تسلسلي دائماً: التالي بالترتيب (لا يتبع رقم الموظف)
            kw["device_uid"] = self.next_device_uid()
        data = {k: kw[k] for k in EMP_COLS if k in kw}
        new_id = self.db.insert("employees", self._enc(data))
        self._undelete_code(code)                   # إضافة يدوية/استيراد بنفس رقم موظف محذوف سابقاً = يرجع يُسحب من الجهاز عادي
        if not kw.get("_nolog"):
            self.log_change("", "emp", new_id, new_id, "إضافة موظف", "", "%s (%s)" % (kw.get("name_ar") or kw.get("name_en") or "", code))
        return new_id

    def update_employee(self, eid, **kw):
        data = self._enc({k: kw[k] for k in EMP_COLS if k in kw and k != "code"})
        if not data:
            return
        sets = ",".join("%s=?" % k for k in data)
        self.db.x("UPDATE employees SET %s WHERE id=?" % sets, tuple(data.values()) + (eid,))

    def update_employees(self, rows):
        """100.41.0 (الأداء): نفس update_employee لدفعة [(id، {عمود: قيمة})] — أمر واحد (executemany) لكل مجموعة صفوف
        بنفس الأعمدة بدل رحلة للقاعدة لكل موظف (استيراد Excel، بدل الغلاء لكل الموظفين). يرجع [(id، الخطأ)] للي ما انحفظ:
        لو فشلت الدفعة كلها (قيمة غلط بصف واحد) بنعيدها صف صف حتى ما يضيع ولا تعديل سليم."""
        groups = {}
        for eid, kw in rows:
            data = self._enc({k: kw[k] for k in EMP_COLS if k in kw and k != "code"})
            if data:
                groups.setdefault(tuple(data), []).append((eid, tuple(data.values()) + (eid,)))
        failed = []
        for cols, vals in groups.items():
            sql = "UPDATE employees SET %s WHERE id=?" % ",".join("%s=?" % k for k in cols)
            for part in _chunks(vals):
                try:
                    self.db.many(sql, [v for _e, v in part])
                except Exception:
                    for eid, v in part:
                        try:
                            self.db.x(sql, v)
                        except Exception as e:
                            failed.append((eid, e))
        return failed

    def add_employees(self, rows, by=""):
        """100.41.0 (الأداء): إضافة دفعة موظفين [{code، ...}] برحلات قليلة لكل 500 موظف (فحص الأرقام، رقم البصمة،
        الإدخال، قراءة الأرقام الجديدة، سجل التعديلات) بدل ست رحلات لكل موظف. نفس قواعد add_employee بالضبط.
        يرجع ({الرقم: id}، [(الرقم، الخطأ)])."""
        out, failed, todo, seen = {}, [], [], set()
        for kw in rows:
            code = str(kw.get("code", "")).strip()
            if not code:
                failed.append(("", ValueError("رقم الموظف مطلوب"))); continue
            if code in seen:
                failed.append((code, ValueError("رقم الموظف مكرر بالملف"))); continue
            seen.add(code); todo.append(dict(kw, code=code))
        taken = set()
        for part in _chunks([kw["code"] for kw in todo]):
            taken |= {str(r["code"]) for r in self.db.q("SELECT code FROM employees WHERE code IN (%s)" % ",".join("?" * len(part)), tuple(part))}
        for kw in [k for k in todo if k["code"] in taken]:
            failed.append((kw["code"], ValueError("رقم الموظف مستخدم مسبقاً")))
        todo = [k for k in todo if k["code"] not in taken]
        if not todo:
            return out, failed
        used = set()                                     # نفس حساب next_device_uid بقراءة وحدة للدفعة كلها
        for r in self.db.q("SELECT code, device_uid FROM employees"):
            u = int(r["device_uid"] or 0)
            if u:
                used.add(u)
            elif str(r["code"]).isdigit() and 0 < int(r["code"]) <= 65535:
                used.add(int(r["code"]))
        used |= {int(k["device_uid"]) for k in todo if int(k.get("device_uid") or 0)}
        for kw in todo:
            if not int(kw.get("device_uid") or 0):
                n = max(used) + 1 if used else 1
                if n > 65535:
                    n = next((i for i in range(1, 65536) if i not in used), 0)
                kw["device_uid"] = n; used.add(n)
        groups = {}
        for kw in todo:
            data = self._enc({k: kw[k] for k in EMP_COLS if k in kw})
            groups.setdefault(tuple(data), []).append((kw, tuple(data.values())))
        done = []
        for cols, vals in groups.items():
            sql = "INSERT INTO employees(%s) VALUES(%s)" % (",".join(cols), ",".join("?" * len(cols)))
            for part in _chunks(vals):
                try:
                    self.db.many(sql, [v for _k, v in part]); done += [k for k, _v in part]
                except Exception:
                    for kw, v in part:                   # صف غلط بالدفعة: الباقي بينضاف عادي
                        try:
                            self.db.x(sql, v); done.append(kw)
                        except Exception as e:
                            failed.append((kw["code"], e))
        for part in _chunks([k["code"] for k in done]):
            for r in self.db.q("SELECT id, code FROM employees WHERE code IN (%s)" % ",".join("?" * len(part)), tuple(part)):
                out[str(r["code"])] = r["id"]
        if out:
            _sig_tables("employees")
            with SHARED_LOCK:                            # إضافة بنفس رقم موظف محذوف سابقاً = يرجع يُسحب من الجهاز عادي
                blocked = self.deleted_codes()
                if blocked & set(out):
                    self._set_json_setting("deleted_codes", sorted(blocked - set(out)))
            self.log_changes([("emp", out[k["code"]], out[k["code"]], "إضافة موظف", "", "%s (%s)" % (k.get("name_ar") or k.get("name_en") or "", k["code"]))
                              for k in done if k["code"] in out], by)
        return out, failed

    def editable(self, data):
        """100.41.0: التعديلات اللي مسموح لمستخدم الجلسة يكتبها بس — الحقل المخفي/المقنّع/للعرض ما بينكتب ولا بينمحى."""
        from . import fieldperms
        return fieldperms.editable(self.fields, data)

    def update_employee_code(self, eid, new_code):
        """تعديل رقم الموظف من داخل البرنامج (طلب المستخدم: "في تقارير الحضور بدي يكون رقم الموظف ...
        أني أعدله أنا يكون من البرنامج التعديل"). مفصول عن update_employee عمداً لأن رقم الموظف هو
        نفسه كود البصمة بالجهاز (ربط البصمات بسجل الموظف)، فلازم تحقّق صريح من عدم التكرار قبل أي تغيير."""
        new_code = str(new_code or "").strip()
        if not new_code:
            raise ValueError("رقم الموظف مطلوب")
        dup = self.db.one("SELECT id FROM employees WHERE code=? AND id<>?", (new_code, eid))
        if dup:
            raise ValueError("رقم الموظف مستخدم مسبقاً لموظف آخر")
        self.db.x("UPDATE employees SET code=? WHERE id=?", (new_code, eid))

    # ---------------- الرمز الشخصي لتسجيل الدخول/الخروج عبر صفحة الجوال (checkin)
    def set_employee_pin(self, eid, pin):
        """يحدِّد/يغيّر الرمز الشخصي (4-8 أرقام) — يُستعمل مرة واحدة لربط جوال الموظف بسجله، مشفَّر
        بنفس تجزئة كلمات سر المستخدمين (scrypt)، لا يُحفظ ولا يُعرض أبداً نصاً صريحاً."""
        from zkapp import security
        pin = (pin or "").strip()
        if not re.fullmatch(r"\d{4,8}", pin):
            raise ValueError("الرمز الشخصي يجب أن يكون من 4 إلى 8 أرقام")
        self.db.x("UPDATE employees SET pin_hash=? WHERE id=?", (security.hash_pw(pin), eid))

    def clear_employee_pin(self, eid):
        self.db.x("UPDATE employees SET pin_hash='' WHERE id=?", (eid,))

    def check_employee_pin(self, code, pin):
        """يبحث برقم الموظف (code) — صفحة الجوال لا تعرف المعرّف الداخلي — ويتحقق من الرمز الشخصي.
        يرجع معرّف الموظف (id) عند التطابق، أو None (رقم خاطئ، رمز خاطئ، موظف معطَّل، أو لا رمز مُعيَّن)."""
        from zkapp import security
        r = self.db.one("SELECT id, pin_hash, active FROM employees WHERE code=?", (str(code or "").strip(),))
        if not r or not r["active"] or not r["pin_hash"]:
            return None
        return r["id"] if security.check_pw(str(pin or ""), r["pin_hash"]) else None

    fields = None       # 100.41.0: درجات حقول المستخدم الحالي {حقل: درجة} (None = بلا قيد) — تُضبط عند الدخول من fieldperms.levels()
    scope = None        # مجموعة أقسام المستخدم الحالي (None = الكل) — تُضبط عند الدخول من perms.scope()

    @staticmethod
    def _code_key(r):
        """ترتيب طبيعي: الأرقام عددياً (1، 2، 10، 102) لا كنص (1، 10، 102، 2)، ثم الأكواد النصية."""
        c = str(r.get("code") or "")
        return (0, int(c), c) if c.isdigit() else (1, 0, c)

    # ---------------- 100.29.2 (فحص الأداء): صور الموظفين على SQL Server
    # الصورة الشخصية وصورة الهوية (Base64 حتى ~200KB لكل واحدة، وNVARCHAR يضاعفها على الشبكة) كانت تُنقل مع كل
    # SELECT * FROM employees — أي مع كل صفحة وكل تقرير وكل طلب من تطبيق الجوال: 500 موظف نصفهم بصور ≈ عشرات الميغابايت
    # في كل مرة عبر الشبكة. الآن على SQL Server 2016+ يُرسل السيرفر بصمة الصورة فقط (HASHBYTES)، والصورة نفسها تُجلب
    # مرة واحدة وتُحفظ بالذاكرة حسب بصمتها (محتوى ↔ بصمة)، فأي تعديل على الصورة يعطي بصمة جديدة فتُجلب من جديد تلقائياً.
    # النتيجة مطابقة حرفياً لـ SELECT * (نفس الأعمدة بنفس الترتيب ونفس القيم)، وأي تعذّر يرجع للطريقة القديمة.
    PHOTO_COLS = ("photo_b64", "id_photo_b64")
    _COLS_TTL = 300.0

    def _emp_columns(self):
        """أسماء أعمدة جدول الموظفين بترتيبها الحقيقي (نفس ترتيب SELECT *)."""
        import time as _t
        c = self.__dict__.get("_emp_cols")
        if c is None or _t.monotonic() - c[0] > self._COLS_TTL:
            if self.db.kind == "mssql":
                cols = [r["COLUMN_NAME"] for r in self.db.q("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='employees' "
                                                            "AND TABLE_SCHEMA=SCHEMA_NAME() ORDER BY ORDINAL_POSITION")]
            else:
                cols = [r["name"] for r in self.db.q("PRAGMA table_info(employees)")]
            c = self.__dict__["_emp_cols"] = (_t.monotonic(), cols)
        return c[1]

    def _photo_hash_ok(self):
        """البصمة السريعة فقط على SQL Server 2016+ (قبلها HASHBYTES محدود بـ 8000 بايت)."""
        ok = self.__dict__.get("_photo_ok")
        if ok is None:
            try:
                r = self.db.one("SELECT @@MICROSOFTVERSION / 16777216 AS v")
                ok = bool(r) and int(r["v"] or 0) >= 13
            except Exception:
                ok = False
            self.__dict__["_photo_ok"] = ok
        return ok

    @staticmethod
    def _photo_fp_sqlite(c):
        """100.37.2: بصمة الصورة على SQLite (ما فيها MD5): الطول بالبايت + 5 مقاطع من مواضع مختلفة من نص الصورة. صورتان
        مختلفتان بنفس الطول بالبايت ونفس الـ120 بايت بالمواضع الخمسة (ومنها وسط بيانات الصورة المضغوطة) غير ممكن عملياً.
        CAST AS BLOB: القص بالبايت مباشرة بدل عدّ الحروف من أول النص (أسرع ~3 مرات)."""
        b = "CAST([%s] AS BLOB)" % c
        return ("CAST(length({b}) AS TEXT) || ':' || hex(substr({b}, 1, 24)) || hex(substr({b}, length({b}) / 4 + 1, 24)) || "
                "hex(substr({b}, length({b}) / 2 + 1, 24)) || hex(substr({b}, (3 * length({b})) / 4 + 1, 24)) || hex(substr({b}, -24, 24))").format(b=b)

    @staticmethod
    def _photo_hash_sql(c):
        """بصمة الصورة على السيرفر: الطول بالبايت + MD5 (نص قصير بدل ~200KB)."""
        return "CAST(DATALENGTH([%s]) AS VARCHAR(20)) + ':' + CONVERT(VARCHAR(40), HASHBYTES('MD5', [%s]), 2)" % (c, c)

    def _emp_rows(self, where="", params=(), order=""):
        """= db.q("SELECT * FROM employees" + where + order, params) بنفس النتيجة، بلا نقل الصور كل مرة على SQL Server."""
        plain = "SELECT * FROM employees" + where + order
        mssql = self.db.kind == "mssql"
        if (mssql and not self._photo_hash_ok()) or (not mssql and self.__dict__.get("_photo_fp_off")):
            return self.db.q(plain, params)
        try:
            cols = self._emp_columns()
            pc = [c for c in self.PHOTO_COLS if c in cols]
            if not pc:
                return self.db.q(plain, params)
            # 100.37.2: على القاعدة المحلية (SQLite) كمان — كل قراءة للموظفين كانت تنشئ نسخة جديدة من كل الصور (~50KB لكل
            # موظف)، وكل صفحة تحتفظ بقائمتها ← 500 موظف = 25MB زيادة مع كل صفحة تنفتح (البرنامج يوصل 800MB).
            # هلق كل صورة نسخة وحدة بالذاكرة يتشاركها الكل، وتنقرأ من القاعدة بس لما تتغيّر.
            hx = self._photo_hash_sql if mssql else self._photo_fp_sqlite
            sel = ",".join(("%s AS [%s]" % (hx(c), c)) if c in pc else "[%s]" % c for c in cols)
            rows = self.db.q("SELECT %s FROM employees%s%s" % (sel, where, order), params)
        except Exception:
            if mssql:
                self.__dict__["_photo_ok"] = False
            else:
                self.__dict__["_photo_fp_off"] = True
            return self.db.q(plain, params)
        cache = self.__dict__.setdefault("_photo_cache", {})
        need = sorted({r["id"] for r in rows for c in pc if r.get(c) is not None and r[c] not in cache})
        if need:
            # 100.30.1: الحد كان 4000 صورة ثابتاً ← مع أكثر من 4000 صورة تُمسح الذاكرة وتُعاد كل مرة (نقل كل الصور كل قراءة).
            # الآن الحد يتّسع لكل صور الموظفين الحاليين (صورتان لكل صف) + هامش، ونُبقي فقط بصمات الصور المستعملة الآن.
            # الحد يتّسع لصور أكبر قائمة قُرئت (صورتان لكل صف) + هامش، والإخراج بالأقدم استعمالاً (LRU) لا مسح الكل.
            cap = self.__dict__["_photo_cap"] = max(self.__dict__.get("_photo_cap", 4000), 2 * len(rows) + 1000)
            over = len(cache) + len(need) * len(pc) - cap
            if over > 0:
                live = {r[c] for r in rows for c in pc if r.get(c) is not None}
                for h in [h for h in cache if h not in live][:over]:      # ترتيب الإدخال = الأقدم استعمالاً أولاً
                    del cache[h]
            for i in range(0, len(need), 400):
                part = need[i:i + 400]
                got = self.db.q("SELECT id, %s, %s FROM employees WHERE id IN (%s)" % (
                    ",".join("%s AS [h_%s]" % (hx(c), c) for c in pc), ",".join("[%s]" % c for c in pc), ",".join("?" * len(part))), part)
                for g in got:
                    for c in pc:
                        if g["h_" + c] is not None:
                            cache[g["h_" + c]] = g[c]
        for r in rows:
            for c in pc:
                h = r.get(c)
                if h is None:
                    continue
                v = cache.pop(h, None)
                if v is None:                       # تغيّرت/حُذفت بين الاستعلامين (نادر جداً): الطريقة القديمة كما هي
                    return self.db.q(plain, params)
                cache[h] = v                        # إلى آخر الترتيب: الأحدث استعمالاً (LRU)
                r[c] = v
        return rows

    def employees_unscoped(self, active_only=True):
        """كل الموظفين بغض النظر عن نطاق أقسام المستخدم — للعمليات الداخلية (سحب الجهاز، ربط البصمات)."""
        rows = self._emp_rows(" WHERE active=1" if active_only else "", (), " ORDER BY code")
        return sorted((self._dec(r) for r in rows), key=self._code_key)

    def employees(self, active_only=True):
        rows = sorted((self._dec(r) for r in self._emp_rows(" WHERE active=1" if active_only else "", (), " ORDER BY code")), key=self._code_key)
        return [r for r in rows if r.get("dept_id") in self.scope] if self.scope else rows

    def employee_names(self, active_only=False):
        """{id: الاسم} بنفس نطاق الأقسام ونفس قاعدة الاسم (العربي ثم الإنجليزي ثم الرقم) كما في employees() — 100.30.1:
        للصفحات التي تحتاج الأسماء فقط (الإجازات): استعلام أعمدة قليلة بلا الصور وبلا فك تشفير 5000 موظف."""
        rows = self.db.q("SELECT id, code, name_ar, name_en, dept_id FROM employees" + (" WHERE active=1" if active_only else ""))
        return {r["id"]: (r.get("name_ar") or r.get("name_en") or r.get("code")) for r in rows
                if not self.scope or r.get("dept_id") in self.scope}

    def emp_brief(self, active_only=True):
        """100.39.1: قائمة خفيفة للقوائم المنسدلة (رقم/اسم): نفس ترتيب ونطاق employees() ونفس قاعدة الاسم، بس 7 أعمدة
        بلا فك تشفير ولا صور — employees() بتقرأ 123 عمود لكل موظف (~50ms لكل 1500 موظف) وكانت تنادى بكل قائمة منسدلة."""
        rows = self.db.q("SELECT id, code, name_ar, name_en, dept_id, active, device_uid FROM employees" + (" WHERE active=1" if active_only else ""))
        out = []
        for r in rows:
            if self.scope and r.get("dept_id") not in self.scope:
                continue
            r = dict(r); r["name"] = r.get("name_ar") or r.get("name_en") or r.get("code")
            out.append(r)
        out.sort(key=self._code_key)
        return out

    def employee(self, eid):
        rows = self._emp_rows(" WHERE id=?", (eid,))
        r = rows[0] if rows else None
        e = self._dec(r) if r else None
        return None if e and self.scope and e.get("dept_id") not in self.scope else e


    # ---------------- بصمة الموظف حسب الجهاز (10.3): تلوين الموظفين حسب جهاز البصمة وتفاصيل أجهزته
    def device_palette(self):
        """لون ثابت لكل جهاز بصمة (حسب ترتيب رقمه)."""
        pal = ("#2563EB", "#10B981", "#F59E0B", "#EF4444", "#7C3AED", "#EC4899", "#0EA5E9", "#64748B")
        return {d["id"]: pal[i % len(pal)] for i, d in enumerate(self.db.q("SELECT id,name FROM devices ORDER BY id"))}

    def primary_devices(self, days=90):
        """{رقم الموظف(code): معرّف الجهاز الأكثر استعمالاً} خلال آخر days يوم — استعلام تجميعي واحد."""
        from datetime import date, timedelta
        since = (date.today() - timedelta(days=days)).strftime("%Y-%m-%d")
        best = {}
        for r in self.db.q("SELECT code, device_id, COUNT(*) AS c FROM punches WHERE ts>=? AND device_id IS NOT NULL GROUP BY code, device_id", (since,)):
            cur = best.get(r["code"])
            if not cur or r["c"] > cur[1]:
                best[r["code"]] = (r["device_id"], r["c"])
        return {k: v[0] for k, v in best.items()}

    def employee_devices(self, code):
        """الأجهزة التي سجّل عليها الموظف بصمات: الاسم، عدد البصمات، آخر بصمة."""
        return self.db.q("SELECT p.device_id, d.name AS device_name, COUNT(*) AS c, MAX(p.ts) AS last_ts FROM punches p "
                         "LEFT JOIN devices d ON d.id=p.device_id WHERE p.code=? GROUP BY p.device_id, d.name ORDER BY c DESC", (str(code),))

    def employee_last_punches(self, code, n=6):
        top, limit = ("TOP %d " % int(n), "") if self.db.kind == "mssql" else ("", " LIMIT %d" % int(n))
        return self.db.q("SELECT %sp.ts, p.source, p.status AS method, d.name AS device_name, p.device_id FROM punches p LEFT JOIN devices d ON d.id=p.device_id "
                         "WHERE p.code=? ORDER BY p.ts DESC%s" % (top, limit), (str(code),))

    def fp_color_of(self, e, primary, palette):
        """لون الموظف: اللون اليدوي إن وُجد وfp_auto=0، وإلا لون جهازه الرئيسي، وإلا رمادي."""
        if not e.get("fp_auto", 1) and e.get("fp_color"):
            return e["fp_color"]
        did = primary.get(e.get("code"))
        return palette.get(did, "#94A3B8") if did is not None else "#94A3B8"


    METHOD_CAT = {0: "password", 1: "finger", 2: "card", 15: "face", 25: "palm"}
    METHOD_AR = {"finger": "بصمة إصبع", "palm": "بصمة كف", "card": "بطاقة", "face": "وجه", "password": "كلمة سر", "manual": "يدوي", "other": "أخرى"}

    def method_label(self, method, source=""):
        """اسم طريقة التحقق لبصمة واحدة (إصبع/كف/بطاقة/وجه/كلمة سر) — اليدوي والجوال بأسمائهما."""
        src = str(source or "")
        if src.startswith("mobile"):
            return "جوال"
        if src in ("manual", "web", "edit"):
            return self.METHOD_AR["manual"]
        return self.METHOD_AR.get(self.METHOD_CAT.get(int(method or 0), "other"), "أخرى")

    def primary_methods(self, days=90):
        """{رقم الموظف: طريقة التحقق الأكثر استعمالاً (إصبع/بطاقة/وجه/كلمة سر/كف)} خلال آخر days يوم."""
        from datetime import date, timedelta
        since = (date.today() - timedelta(days=days)).strftime("%Y-%m-%d")
        cnt = {}
        for r in self.db.q("SELECT code, status AS method, source, COUNT(*) AS c FROM punches WHERE ts>=? GROUP BY code, status, source", (since,)):
            lab = self.method_label(r["method"], r["source"])
            cnt.setdefault(r["code"], {}); cnt[r["code"]][lab] = cnt[r["code"]].get(lab, 0) + r["c"]
        return {k: max(v.items(), key=lambda kv: kv[1])[0] for k, v in cnt.items()}

    def employee_method_stats(self, code):
        """عدد البصمات لكل طريقة تحقق للموظف (كل الفترة): {اسم الطريقة: العدد} مرتبة تنازلياً."""
        out = {}
        for r in self.db.q("SELECT status AS method, source, COUNT(*) AS c FROM punches WHERE code=? GROUP BY status, source", (str(code),)):
            lab = self.method_label(r["method"], r["source"]); out[lab] = out.get(lab, 0) + r["c"]
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))

    # ---------------- حذف الموظف من كل البرنامج (10.8.0)
    # طلب المستخدم: "أي حد أحذفه من هان ينحذف من كل شيء في البرنامج". الحذف القديم كان يمسح 6 جداول فقط
    # ويُبقي البصمات والإجازات والسلف والعقود والتعديلات وربط الجوال وتيليجرام وطلبات الجوال — فيبقى الموظف
    # ظاهراً بالتقارير وسجل البصمات، بل ويرجع تلقائياً مع أول سحب من جهاز البصمة (ensure_from_punches).
    EMP_TABLES = (("punches", "بصمة"), ("leaves", "إجازة"), ("loans", "سلفة"), ("adjustments", "تعديل راتب"), ("contracts", "عقد"),
                  ("emp_ledger", "حركة كشف حساب"), ("salary_changes", "زيادة راتب"),
                  ("hr_warnings", "إنذار"), ("hr_custody", "عهدة"), ("hr_reviews", "تقييم"), ("hr_files", "ملف مرفق"),
                  ("hr_loan_requests", "طلب سلفة"), ("errands", "مشوار"), ("ot_requests", "طلب إضافي"))
    EMP_JSON_LISTS = (("fix_list", "طلب تصحيح بصمة"), ("swap_list", "طلب تبديل وردية"), ("ask_list", "طلب للإدارة"), ("settlements", "مخالصة"))

    def _json_setting(self, k, default):
        import json
        try:
            v = json.loads(self.setting(k, "") or "null")
        except ValueError:
            return default
        return v if isinstance(v, type(default)) else default

    def _set_json_setting(self, k, v):
        import json
        self.set_setting(k, json.dumps(v, ensure_ascii=False))

    def employee_footprint(self, eids):
        """ما سيُحذف مع موظف أو أكثر: [(الوصف، العدد)] للأشياء الموجودة فعلاً فقط — يُعرض بنافذة تأكيد الحذف.
        استعلام COUNT واحد لكل جدول (بدفعات من 400 معرّف) مهما كان عدد الموظفين المحدَّدين."""
        ids = [int(eids)] if isinstance(eids, int) else [int(x) for x in eids]
        if not ids:
            return []
        codes, idset = [], set(ids)
        for i in range(0, len(ids), 400):
            part = ids[i:i + 400]
            codes += [str(r["code"]) for r in self.db.q("SELECT code FROM employees WHERE id IN (%s)" % ",".join("?" * len(part)), part)]
        out = []
        for t, label in self.EMP_TABLES:
            col, vals = ("code", codes) if t == "punches" else ("emp_id", ids)
            n = 0
            for i in range(0, len(vals), 400):
                part = vals[i:i + 400]
                if part:
                    n += self.db.one("SELECT COUNT(*) AS n FROM %s WHERE %s IN (%s)" % (t, col, ",".join("?" * len(part))), part)["n"]
            if n:
                out.append((label, n))
        for k, label in self.EMP_JSON_LISTS:
            n = sum(1 for x in self._json_setting(k, []) if isinstance(x, dict) and x.get("emp_id") in idset)
            if n:
                out.append((label, n))
        n = sum(1 for d in self._json_setting("mobile_emp_devices", {}).values() if isinstance(d, dict) and d.get("emp_id") in idset)
        if n:
            out.append(("جوال مربوط", n))
        n = sum(1 for v in self._json_setting("tg_links", {}).values() if v in idset)
        if n:
            out.append(("ربط تيليجرام", n))
        return out

    def delete_employee(self, eid):
        """يحذف الموظف وكل ما يخصّه من كل البرنامج: بصماته (بكل الأجهزة والجوال)، الإجازات، السلف، تعديلات
        الرواتب، العقود، ملفات الموارد البشرية، المشاوير، طلبات الجوال (تصحيح/تبديل/طلب للإدارة)، جوالاته
        المربوطة وأسرارها، ربط تيليجرام، تعاميمه الخاصة وقراءاته، وعضويته بمجموعات الموظفين.
        رقمه يُضاف لقائمة «المحذوفين» حتى لا يرجع تلقائياً مع سحب جهاز البصمة (upsert_users/ensure_from_punches/
        store_punches تتجاهله) إلى أن يُضاف موظف جديد بنفس الرقم يدوياً. سجل التدقيق (من فعل ماذا) يبقى كما هو.
        يرجع بيانات الموظف المحذوف (code/device_uid/name) لحذفه من أجهزة البصمة بعدها، أو None إن لم يوجد."""
        r = self.db.one("SELECT id, code, device_uid, name_ar, name_en FROM employees WHERE id=?", (eid,))
        if not r:
            return None
        code = str(r["code"])
        # 100.37.1: الحذف صار معاملة وحدة (كله أو ولا إشي) — قبل كان ~15 أمر منفصل، ولو انقطع السيرفر بالنص تنحذف
        # البصمات والإجازات والموظف يضل موجود. وكمان أيامه بالجدول الذكي (roster) ما كانت تنحذف.
        with self.db.tx():
            for t, _ in self.EMP_TABLES:
                if t == "punches":
                    self.raw_x("DELETE FROM punches WHERE code=?", (code,))
                else:
                    self.raw_x("DELETE FROM %s WHERE emp_id=?" % t, (eid,))
            self.raw_x("DELETE FROM roster WHERE emp_id=?", (eid,))
            self.raw_x("DELETE FROM employees WHERE id=?", (eid,))
        _sig_tables("punches", "employees")
        self.log_change("", "emp", eid, eid, "حذف موظف", "%s (%s)" % (r["name_ar"] or r["name_en"] or "", code), "")
        with SHARED_LOCK:
            return self._forget_employee_settings(eid, code, r)

    def _forget_employee_settings(self, eid, code, r):
        blocked = self.deleted_codes()
        if code not in blocked:
            self._set_json_setting("deleted_codes", sorted(blocked | {code}))
        for k, _ in self.EMP_JSON_LISTS:
            items = self._json_setting(k, [])
            keep = [x for x in items if not (isinstance(x, dict) and x.get("emp_id") == eid)]
            if len(keep) != len(items):
                self._set_json_setting(k, keep)
        devs = self._json_setting("mobile_emp_devices", {})
        gone = [did for did, d in devs.items() if isinstance(d, dict) and d.get("emp_id") == eid]
        if gone:
            for did in gone:
                devs.pop(did); self.set_secret("medev_" + did, "")
            self._set_json_setting("mobile_emp_devices", devs)
        from . import appctl                     # دور الموظف واستثناءاته بتطبيق الموظفين (10.9.0)
        appctl.forget_employee(self, eid)
        links = self._json_setting("tg_links", {})
        if eid in links.values():
            self._set_json_setting("tg_links", {k: v for k, v in links.items() if v != eid})
        bcs = self._json_setting("bc_list", [])
        keep = [b for b in bcs if not (isinstance(b, dict) and b.get("scope") == "emp" and str(b.get("target")) == str(eid))]
        if len(keep) != len(bcs):
            self._set_json_setting("bc_list", keep)
        reads = self._json_setting("bc_reads", {})
        if any(eid in (v or []) for v in reads.values()):
            self._set_json_setting("bc_reads", {k: [x for x in (v or []) if x != eid] for k, v in reads.items()})
        groups = self._json_setting("emp_groups", {})
        if any(eid in (v or []) for v in groups.values()):
            self._set_json_setting("emp_groups", {k: [x for x in (v or []) if x != eid] for k, v in groups.items()})
        return {"id": eid, "code": code, "device_uid": int(r["device_uid"] or 0), "name": r["name_ar"] or r["name_en"] or code}

    def deleted_codes(self):
        """أرقام الموظفين المحذوفين نهائياً — يتجاهلها السحب من أجهزة البصمة حتى لا يرجعوا تلقائياً."""
        return {str(c) for c in self._json_setting("deleted_codes", [])}

    def _undelete_code(self, code):
        blocked = self.deleted_codes()
        if str(code) in blocked:
            self._set_json_setting("deleted_codes", sorted(blocked - {str(code)}))


    # ---------------- تعديلات الأقسام والورديات
    def update_department(self, did, name_ar, name_en="", manager="", color=""):
        if not name_ar.strip():
            raise ValueError("اسم القسم مطلوب")
        self.db.x("UPDATE departments SET name_ar=?,name_en=?,manager=?,color=? WHERE id=?", (name_ar.strip(), name_en.strip(), manager.strip(), color.strip(), did))

    SHIFT_COLS = ("name", "start_t", "end_t", "grace_min", "break_min", "ot_mult", "weekend", "active")
    SHIFT_LABELS = {"name": "اسم الوردية", "start_t": "بداية الوردية", "end_t": "نهاية الوردية", "grace_min": "سماحية التأخير", "break_min": "الاستراحة",
                    "ot_mult": "معامل الإضافي", "weekend": "أيام العطلة", "active": "الوردية مفعّلة"}

    def update_shift(self, sid, by="", **kw):
        cols = [k for k in self.SHIFT_COLS if k in kw]
        if not cols:
            return
        old = self.db.one("SELECT * FROM shifts WHERE id=?", (sid,)) or {}
        self.db.x("UPDATE shifts SET %s WHERE id=?" % ",".join(c + "=?" for c in cols), tuple(kw[c] for c in cols) + (sid,))
        nm = old.get("name") or kw.get("name") or ""
        self.log_changes([("shift", sid, 0, "%s · %s" % (self.SHIFT_LABELS[c], nm), old.get(c), kw[c], {"op": "shift", "id": sid, "k": c, "v": old.get(c)})
                          for c in cols if old and self._chg_s(old.get(c)) != self._chg_s(kw[c])], by)        # كتابة وحدة لكل الحقول

    def delete_shift(self, sid, by=""):
        old = self.db.one("SELECT * FROM shifts WHERE id=?", (sid,))
        self.db.x("DELETE FROM shifts WHERE id=?", (sid,))
        if old:
            self.log_change(by, "shift", sid, 0, "حذف وردية", "%s (%s · %s)" % (old["name"], old["start_t"], old["end_t"]), "")

    def set_employee_active(self, eid, flag, by=""):
        self.set_employees_active([eid], flag, by)

    def set_employees_active(self, ids, flag, by=""):
        """100.39.1: تفعيل/تعطيل عدة موظفين بطلب واحد لكل 500 (كان طلب لكل موظف على خيط الواجهة)."""
        n, flip = 0, []
        for part in _chunks(list(ids)):
            try:                                         # 100.41.0: مين انتقل فعلاً من حالة لحالة (لسجل التعديلات)
                flip += [r["id"] for r in self.db.q("SELECT id FROM employees WHERE active<>? AND id IN (%s)" % ",".join("?" * len(part)), (1 if flag else 0, *part))]
            except Exception:
                pass
            n += self.db.x("UPDATE employees SET active=? WHERE id IN (%s)" % ",".join("?" * len(part)), (1 if flag else 0, *part)) or 0
        self.log_changes([("emp", eid, eid, "فعّال", 0 if flag else 1, 1 if flag else 0, {"op": "emp", "k": "active", "v": 0 if flag else 1}) for eid in flip], by)
        return n

    # ---------------- أجهزة
    def devices(self):
        rows = self.db.q("SELECT * FROM devices ORDER BY name")
        if self.scope:                                   # 100.18.0: مستخدم فرع مستقل يرى أجهزة فرعه فقط
            from . import workunits
            rows = workunits.scope_devices(workunits.load(self), self.scope, rows)
        return rows

    def device(self, did):
        return self.db.one("SELECT * FROM devices WHERE id=?", (did,))

    def set_device_interval(self, did, minutes):
        """فترة سحب خاصة لجهاز (دقائق؛ 0 = الفترة العامة)."""
        self.db.x("UPDATE devices SET sync_min=? WHERE id=?", (max(0, int(minutes)), did))

    def save_device(self, did, name, ip, port=4370, password=0, brand="zkteco", http_user="", http_pass="", punch_mode="attendance", name_lang="auto"):
        name, ip = name.strip(), ip.strip()
        brand = (brand or "zkteco").strip().lower()
        if brand not in ("zkteco", "hikvision", "dahua"):
            brand = "zkteco"
        punch_mode = (punch_mode or "attendance").strip().lower()
        if punch_mode not in ("attendance", "door"):
            punch_mode = "attendance"
        if brand == "dahua":
            punch_mode = "door"                      # 101.0.0: أجهزة Dahua لفتح الأبواب فقط
        name_lang = (name_lang or "auto").strip().lower()
        if name_lang not in ("auto", "ar", "en"):
            name_lang = "auto"
        if not name or not ip:
            raise ValueError("اسم الجهاز وعنوانه (IP) مطلوبان")
        data = {"name": name, "ip": ip, "port": int(port), "password": int(password or 0),
                "brand": brand, "http_user": (http_user or "").strip(), "http_pass": http_pass or "", "punch_mode": punch_mode, "name_lang": name_lang}
        if did:
            self.db.x("UPDATE devices SET name=?,ip=?,port=?,password=?,brand=?,http_user=?,http_pass=?,punch_mode=?,name_lang=? WHERE id=?",
                      (name, ip, data["port"], data["password"], brand, data["http_user"], data["http_pass"], punch_mode, name_lang, did)); return did
        return self.db.insert("devices", data)

    def delete_device(self, did):
        self.db.x("DELETE FROM devices WHERE id=?", (did,))

    def mark_synced(self, did, serial=""):
        from datetime import datetime
        self.db.x("UPDATE devices SET last_sync=?, serial=CASE WHEN ?='' THEN serial ELSE ? END WHERE id=?",
                  (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), serial, serial, did))

    # ---------------- بصمات
    HAND_SOURCES = ("manual", "manager-mobile", "mobile-fix")

    def add_punches(self, device_id, rows, source="sync", stats=None):
        """rows: [(code, 'YYYY-MM-DD HH:MM:SS', status, punch)] → عدد الجديد (يتجاهل المكرر).
        stats: قائمة اختيارية تُملأ بقيم punch للبصمات الجديدة فقط (لملخّص السحب حسب نوع الحركة)."""
        rows = [(str(c), t[:19], int(s or 0), int(p or 0)) for c, t, s, p in rows if c and t]
        if not rows:
            return 0
        if source in self.HAND_SOURCES:                  # 100.35.4: بصمة يدوية/تصحيح ما بتنزل على شهر رواتبه مقفلة
            for m in sorted({r[1][:7] for r in rows}):
                self.guard_open_month(m, "إضافة بصمة يدوية")
        if source not in self.HAND_SOURCES:              # 100.39.1: سحب الجهاز ما بيرجّع بصمات انأرشفت
            cut = self.setting("archive_cut", "")
            old = [r for r in rows if cut and r[1] < cut]
            if old:                                      # بس اللي موجودة فعلاً بالأرشيف (جهاز جديد ببصمات قديمة بتنضاف عادي)
                try:
                    arch = {(x["code"], x["ts"]) for x in self.db.q("SELECT code,ts FROM punches_archive WHERE device_id=? AND ts>=? AND ts<?",
                                                                   (device_id, min(r[1] for r in old), cut))}
                except Exception:
                    arch = set()
                rows = [r for r in rows if not (r[1] < cut and (r[0], r[1]) in arch)]
                if not rows:
                    return 0
        lo, hi = min(r[1] for r in rows), max(r[1] for r in rows)
        have = {(r["code"], r["ts"]) for r in self.db.q("SELECT code,ts FROM punches WHERE device_id=? AND ts>=? AND ts<=?", (device_id, lo, hi))}
        new, seen = [], set()
        for c, t, s, p in rows:
            if (c, t) in have or (c, t) in seen:
                continue
            seen.add((c, t)); new.append((device_id, c, t, s, p, source))
        if stats is not None:
            stats.extend(r[4] for r in new)
        try:
            return self.db.many("INSERT INTO punches(device_id,code,ts,status,punch,source) VALUES(?,?,?,?,?,?)", new)
        except Exception as ex:
            if type(ex).__name__ != "IntegrityError":    # sqlite3/pyodbc: سحب متزامن أدخل بعضها قبلنا
                raise
        # الدفعة تراجعت بالكامل: ندخلها صفاً صفاً متجاهلين المكرر (يعمل على SQLite وSQL Server)
        n = 0
        for row in new:
            try:
                n += max(0, self.db.x("INSERT INTO punches(device_id,code,ts,status,punch,source) SELECT ?,?,?,?,?,? WHERE NOT EXISTS "
                                      "(SELECT 1 FROM punches WHERE device_id=? AND code=? AND ts=?)", row + row[:3]))
            except Exception as ex:
                if type(ex).__name__ != "IntegrityError":
                    raise
        return n

    # ---------------- عقود العمل
    def contracts(self, emp_id=None):
        sql = "SELECT c.*,e.code AS ecode,e.name_ar,e.name_en FROM contracts c LEFT JOIN employees e ON e.id=c.emp_id"
        rows = self.db.q(sql + (" WHERE c.emp_id=?" if emp_id else "") + " ORDER BY c.id DESC", (emp_id,) if emp_id else ())
        for r in rows:
            r["name"] = r.get("name_ar") or r.get("name_en") or r.get("ecode") or ""
            r["salary"] = self.f.dec_num("salary", r.get("salary", ""))
        return rows

    def save_contract(self, cid, **kw):
        from datetime import datetime
        data = {k: kw[k] for k in ("emp_id", "no", "kind", "start_d", "end_d", "body", "status") if k in kw}
        if "salary" in kw:
            data["salary"] = self.f.enc("salary", kw["salary"])
        if cid:
            self.db.x("UPDATE contracts SET %s WHERE id=?" % ",".join("%s=?" % k for k in data), tuple(data.values()) + (cid,)); return cid
        data["created"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return self.db.insert("contracts", data)

    def delete_contract(self, cid):
        self.db.x("DELETE FROM contracts WHERE id=?", (cid,))

    PUNCH_COLS = "id,device_id,code,ts,status,punch,source"

    def punch_src(self, start, alias=""):
        """100.51.0: مصدر البصمات لمدى يبدأ من start: الجدول الأساسي، أو (لو المدى بيرجع لقبل حد الأرشفة) الجدول
        الأساسي + الأرشيف معاً — فكشوف وتقارير الأشهر المؤرشفة بتطلع عادي بلا «إرجاع الأرشيف».
        الأيام العادية (الشهر الحالي) ما بتلمس الأرشيف أبداً فبتضل بنفس السرعة."""
        plain = "punches" + (" " + alias if alias else "")
        cut = self.setting("archive_cut", "") or ""
        if not cut or str(start or "") >= cut:
            return plain
        if not self.__dict__.get("_arch_ok"):          # جدول الأرشيف موجود فعلاً؟ (مرة وحدة لكل تشغيل)
            try:
                self.db.q("SELECT id FROM punches_archive WHERE 1=0")
                self._arch_ok = True
            except Exception:
                return plain
        return "(SELECT %s FROM punches UNION ALL SELECT %s FROM punches_archive) %s" % (self.PUNCH_COLS, self.PUNCH_COLS, alias or "pu")

    def punches(self, start, end_excl):
        return self.db.q("SELECT code,ts,device_id,source FROM %s WHERE ts>=? AND ts<? ORDER BY ts" % self.punch_src(start), (start, end_excl))

    def punches_of(self, code, start, end_excl):
        """بصمات موظف واحد بمدى زمني (نفس أعمدة وترتيب punches) — تستعمل فهرس (code, ts)."""
        return self.db.q("SELECT code,ts,device_id,source FROM %s WHERE code=? AND ts>=? AND ts<? ORDER BY ts" % self.punch_src(start),
                         (str(code), start, end_excl))

    def recent_punches(self, n=12):
        # الحدّ داخل الاستعلام نفسه: تحميل جدول البصمات كاملاً كان يبطّئ لوحة التحكم مع تراكم السنين
        top, limit = ("TOP %d " % int(n), "") if self.db.kind == "mssql" else ("", " LIMIT %d" % int(n))
        return self.db.q("SELECT %scode,ts,device_id,source FROM punches ORDER BY ts DESC%s" % (top, limit))

    def punch_log(self, start, end_excl, emp_id=None, limit=500):
        """سجل بصمات مفصّل بأي مدى زمني (مش بالضرورة شهر كامل): كل بصمة مع اسم الموظف وقسمه واسم الجهاز،
        وتصنيف تلقائي حسب ترتيبها ضمن بصمات نفس الموظف بنفس اليوم — أول بصمة باليوم = دخول، آخر وحدة =
        خروج، وأي بصمة بينهما = "خروج بإذن ورجوع" (بصمتان متتاليتان بالنص = خروج ثم عودة، حسب طلب
        المستخدم: تتبّع الخروج بإذن والرجوع عن طريق البصمة نفسها بلا أي إدخال يدوي إضافي). يرجع الأحدث
        أولاً، بحد أقصى limit. emp_id قد تكون رقماً مفرداً أو قائمة/مجموعة معرّفات (لتقرير عدة موظفين
        محدَّدين معاً — طلب المستخدم: اختيار موظفين محدَّدين بدل موظف واحد أو الكل)."""
        sql = ("SELECT p.id,p.ts,p.punch,p.code,p.device_id,p.source,d.name AS device_name,e.id AS emp_id,e.name_ar,e.name_en,dep.name_ar AS dept_name "
               "FROM %s LEFT JOIN devices d ON d.id=p.device_id LEFT JOIN employees e ON e.code=p.code "
               "LEFT JOIN departments dep ON dep.id=e.dept_id WHERE p.ts>=? AND p.ts<?" % self.punch_src(start, "p"))
        params = [start, end_excl]
        if emp_id is not None:
            ids = list(emp_id) if isinstance(emp_id, (list, tuple, set)) else [emp_id]
            if ids:
                sql += " AND e.id IN (%s)" % ",".join("?" * len(ids)); params.extend(ids)
        sql += " ORDER BY p.ts"
        rows = self.db.q(sql, params)
        by_day = {}
        for r in rows:
            by_day.setdefault((r["code"], r["ts"][:10]), []).append(r)
        out = []
        for grp in by_day.values():
            n = len(grp)
            from . import punchkinds as PK
            for i, r in enumerate(grp):
                if int(r.get("punch") or 0) in PK.STATE_KIND:     # حالة صريحة من الجهاز/الإدخال اليدوي (استراحة، إذن، رجوع)
                    kind = PK.STATE_KIND[int(r["punch"])]
                elif i == 0:
                    kind = "in"
                elif i == n - 1:
                    kind = "out"
                else:
                    kind = "midout" if (i % 2) == 1 else "midin"  # فردي = خروج بإذن، زوجي = عودة من الإذن
                out.append({"id": r["id"], "ts": r["ts"], "code": r["code"], "emp_id": r["emp_id"],
                            "name": r["name_ar"] or r["name_en"] or r["code"], "dept": r["dept_name"] or "",
                            "device": mobile_label(r.get("source")) or r["device_name"] or "", "device_id": r["device_id"], "source": r.get("source") or "", "kind": kind})
        out.sort(key=lambda x: x["ts"], reverse=True)
        return out[:limit]

    def holidays(self):
        return self.db.q("SELECT id,day,name FROM holidays ORDER BY day")

    def add_holiday(self, day, name=""):
        self.guard_open_month(day, "إضافة عطلة")
        self.db.insert("holidays", {"day": day, "name": name})

    def delete_holiday(self, hid):
        r = self.db.one("SELECT day FROM holidays WHERE id=?", (hid,))
        if r:
            self.guard_open_month(r["day"], "حذف عطلة")
        self.db.x("DELETE FROM holidays WHERE id=?", (hid,))


    # ---------------- إعدادات عامة
    SETTINGS_TTL = 15.0

    def setting(self, k, default=""):
        """100.20.0: على SQL Server كل الإعدادات تُقرأ باستعلام واحد كل 15 ثانية (كانت رحلة شبكة لكل إعداد —
        عشرات الرحلات لكل صفحة). تغيير إعداد من هذا الجهاز يظهر فوراً، ومن جهاز آخر خلال 15 ثانية."""
        if self.db.kind == "mssql" and k in FRESH_KEYS:      # 100.37.1: قوائم مشتركة بتتعدّل من أكثر من مكان
            r = self.db.one("SELECT v FROM meta WHERE k=?", ("cfg_" + k,))
            c = self.__dict__.get("_cfg")
            if c is not None:
                if r:
                    c[1][k] = r["v"]
                else:
                    c[1].pop(k, None)
            return r["v"] if r else default
        if self.db.kind == "mssql":
            import time as _t
            c = self.__dict__.get("_cfg")
            if c is None or _t.monotonic() - c[0] > self.SETTINGS_TTL:
                try:
                    rows = self.db.q("SELECT k, v FROM meta WHERE k LIKE 'cfg[_]%'")
                    c = (_t.monotonic(), {str(r["k"])[4:]: r["v"] for r in rows})
                    self.__dict__["_cfg"] = c
                except Exception:
                    if c is None:
                        raise
            v = c[1].get(k)
            return default if v is None else v
        r = self.db.one("SELECT v FROM meta WHERE k=?", ("cfg_" + k,))
        return r["v"] if r else default

    def set_setting(self, k, v):
        if self.db.one("SELECT v FROM meta WHERE k=?", ("cfg_" + k,)):
            self.db.x("UPDATE meta SET v=? WHERE k=?", (str(v), "cfg_" + k))
        else:
            self.db.insert("meta", {"k": "cfg_" + k, "v": str(v)})
        c = self.__dict__.get("_cfg")
        if c is not None:
            c[1][k] = str(v)

    def set_settings(self, items):
        """100.41.0 (الأداء): عدة إعدادات بثلاث رحلات للقاعدة (قراءة الموجود + تحديث دفعة + إدخال دفعة) بدل رحلتين لكل إعداد."""
        items = {str(k): str(v) for k, v in dict(items).items()}
        if not items:
            return
        keys = ["cfg_" + k for k in items]
        have = set()
        for part in _chunks(keys):
            have |= {r["k"] for r in self.db.q("SELECT k FROM meta WHERE k IN (%s)" % ",".join("?" * len(part)), tuple(part))}
        upd = [(v, "cfg_" + k) for k, v in items.items() if "cfg_" + k in have]
        new = [("cfg_" + k, v) for k, v in items.items() if "cfg_" + k not in have]
        if upd:
            self.db.many("UPDATE meta SET v=? WHERE k=?", upd)
        if new:
            self.db.many("INSERT INTO meta(k, v) VALUES(?,?)", new)
        c = self.__dict__.get("_cfg")
        if c is not None:
            c[1].update(items)

    def backup_pw(self):
        """كلمة سر النسخ الاحتياطي (تُحفظ مشفّرة بمفتاح القاعدة ولا تدخل داخل النسخ نفسها)."""
        r = self.db.one("SELECT v FROM meta WHERE k=?", ("bkpw",))
        return self.f.dec("bkpw", r["v"]) if r and r["v"] else ""

    def set_backup_pw(self, pw):
        v = self.f.enc("bkpw", pw)
        if self.db.one("SELECT v FROM meta WHERE k=?", ("bkpw",)):
            self.db.x("UPDATE meta SET v=? WHERE k=?", (v, "bkpw"))
        else:
            self.db.insert("meta", {"k": "bkpw", "v": v})

    # أسرار (توكن البوت...) مشفّرة بمفتاح القاعدة وخارج النسخ الاحتياطي (لأن مفتاح القاعدة يختلف بين الأجهزة)
    def secret(self, name):
        r = self.db.one("SELECT v FROM meta WHERE k=?", ("sec_" + name,))
        try:
            return self.f.dec("sec_" + name, r["v"]) if r and r["v"] else ""
        except Exception:
            return ""

    def set_secret(self, name, value):
        v = self.f.enc("sec_" + name, value) if value else ""
        if self.db.one("SELECT v FROM meta WHERE k=?", ("sec_" + name,)):
            self.db.x("UPDATE meta SET v=? WHERE k=?", (v, "sec_" + name))
        else:
            self.db.insert("meta", {"k": "sec_" + name, "v": v})

    def ins_tax_hist(self):
        """100.37.2: سجل نسب التأمين والضريبة [[من_شهر، تأمين، ضريبة], ...] مرتّب بالشهر."""
        h = [r for r in self._json_setting("ins_tax_hist", []) if isinstance(r, list) and len(r) == 3]
        return sorted(h, key=lambda r: str(r[0]))

    def set_ins_tax(self, ins, tax, today=None):
        """100.37.2: حفظ نسب التأمين والضريبة. قبل كانت النسبة الجديدة تتطبّق على كل الأشهر حتى المقفلة — كشف شهر مقفل
        أو كشف حساب الموظف يطلع بأرقام غير اللي انصرفت. هلق التغيير بيسري من أول شهر مفتوح (الحالي أو بعده)، والأشهر
        القبل بتضل بنسبها القديمة."""
        from datetime import date
        ins, tax = round(float(ins), 2), round(float(tax), 2)
        with SHARED_LOCK:
            old = (round(self.num_setting("ins_pct", 0), 2), round(self.num_setting("tax_pct", 0), 2))
            if (ins, tax) != old:
                hist = self.ins_tax_hist() or [["0000-00", old[0], old[1]]]
                m = (today or date.today()).strftime("%Y-%m")
                for _ in range(120):                       # الشهر الحالي مقفل؟ التغيير من أول شهر مفتوح بعده
                    if not self.month_closed(m):
                        break
                    y, mo = int(m[:4]), int(m[5:7])
                    m = "%04d-%02d" % (y + mo // 12, mo % 12 + 1)
                hist = [r for r in hist if str(r[0]) < m] + [[m, ins, tax]]
                self._set_json_setting("ins_tax_hist", hist)
            self.set_setting("ins_pct", ins)
            self.set_setting("tax_pct", tax)

    def num_setting(self, k, default=0.0):
        try:
            return float(self.setting(k, default))
        except ValueError:
            return float(default)

    # ---------------- أنظمة التناوب
    # ---------------- 100.22.0: الجدول الذكي (وردية يوم محدد)
    def roster_map(self, a=None, b=None):
        """{emp_id: {iso: shift_id}} — 0 = راحة."""
        try:
            if a and b:
                rows = self.db.q("SELECT emp_id, day, shift_id FROM roster WHERE day>=? AND day<=?", (str(a), str(b)))
            else:
                rows = self.db.q("SELECT emp_id, day, shift_id FROM roster")
        except Exception:
            return {}
        out = {}
        for r in rows:
            out.setdefault(r["emp_id"], {})[str(r["day"])] = int(r["shift_id"] or 0)
        return out

    def save_roster(self, cells, clear_from=None, clear_to=None, emp_ids=None):
        """cells: [(emp_id, iso, shift_id)] — يستبدل أيام المدى للموظفين المعنيين.
        100.39.1: كان 3 طلبات للقاعدة لكل خانة (300 موظف × 7 أيام = 4500 طلب على خيط الواجهة — دقيقتين تجمّد على
        سيرفر بعيد). هلق: حذف واحد للمدى + حذف/إدخال دفعة واحدة، بنفس المعاملة ونفس النتيجة بالضبط."""
        days = [str(c[1]) for c in cells] + ([str(clear_from), str(clear_to)] if clear_from and clear_to else [])
        if days:
            self.guard_open_range(min(days), max(days), "تعديل جدول الدوام")
        final = {}                                       # آخر قيمة لنفس (الموظف، اليوم) هي اللي بتضل — متل الحذف/الإدخال المتتالي قبل
        for eid, iso, sid in cells:
            final[(eid, iso)] = int(sid or 0)
        with self.db.tx():
            covered = lambda k: False
            if clear_from and clear_to:
                a, b = str(clear_from), str(clear_to)
                ids = list(emp_ids or {c[0] for c in cells})
                for part in _chunks(ids):
                    self.raw_x("DELETE FROM roster WHERE day>=? AND day<=? AND emp_id IN (%s)" % ",".join("?" * len(part)), (a, b, *part))
                idset = set(ids)
                covered = lambda k: k[0] in idset and a <= str(k[1]) <= b
            rest = [k for k in final if not covered(k)]
            if rest:
                self.raw_many("DELETE FROM roster WHERE emp_id=? AND day=?", rest)
            if final:
                self.raw_many("INSERT INTO roster(emp_id, day, shift_id) VALUES(?,?,?)", [(e, d, v) for (e, d), v in final.items()])
        _sig_tables("roster")
        per = {}                                         # 100.41.0: سطر لكل موظف بسجل التعديلات (مش لكل خانة)
        for (e, d), v in final.items():
            per.setdefault(e, []).append(d)
        names = {x["id"]: x["name"] for x in self.shifts()} if per else {}
        items = []
        for e, ds in per.items():
            sids = {final[(e, d)] for d in ds}
            what = "، ".join(sorted({names.get(x, "راحة" if not x else str(x)) for x in sids}))[:120]
            items.append(("shift", 0, e, "جدول الدوام %s → %s" % (min(ds), max(ds)), "", "%d يوم: %s" % (len(ds), what)))
        self.log_changes(items)

    def raw_x(self, sql, params=()):
        cur = self.db.raw.cursor(); cur.execute(sql, tuple(params)); return cur.rowcount

    def raw_many(self, sql, rows):
        """100.39.1: دفعة صفوف على اتصال المعاملة (داخل db.tx()) — طلب واحد للسيرفر بدل طلب لكل صف."""
        rows = [tuple(r) for r in rows]
        if not rows:
            return 0
        cur = self.db.raw.cursor()
        if self.db.kind == "mssql":
            try:
                cur.fast_executemany = True
            except Exception:
                pass
        cur.executemany(sql, rows)
        return len(rows)

    def clear_roster(self, a, b, emp_ids=None):
        self.guard_open_range(str(a), str(b), "تعديل جدول الدوام")
        self.log_change("", "shift", 0, 0, "مسح جدول الدوام %s → %s" % (a, b), "", "%s" % (("%d موظف" % len(emp_ids)) if emp_ids else "كل الموظفين"))
        if emp_ids:
            for part in _chunks(list(emp_ids)):          # 100.39.1: طلب واحد لكل 500 موظف بدل طلب لكل موظف
                self.db.x("DELETE FROM roster WHERE day>=? AND day<=? AND emp_id IN (%s)" % ",".join("?" * len(part)), (str(a), str(b), *part))
        else:
            self.db.x("DELETE FROM roster WHERE day>=? AND day<=?", (str(a), str(b)))

    def patterns(self):
        out = []
        for r in self.db.q("SELECT id,name,cycle FROM patterns ORDER BY name"):
            r["cyc"] = [int(x) for x in str(r["cycle"]).split(",") if x.strip() != ""]; out.append(r)
        return out

    def save_pattern(self, pid, name, cycle):
        cyc = [int(x) for x in cycle]
        if not name.strip() or not cyc:
            raise ValueError("اسم النظام ودورة الأيام مطلوبان")
        txt = ",".join(str(x) for x in cyc)
        if pid:
            self.db.x("UPDATE patterns SET name=?,cycle=? WHERE id=?", (name.strip(), txt, pid)); return pid
        return self.db.insert("patterns", {"name": name.strip(), "cycle": txt})

    def delete_pattern(self, pid):
        self.db.x("UPDATE employees SET pattern_id=NULL WHERE pattern_id=?", (pid,)); self.db.x("DELETE FROM patterns WHERE id=?", (pid,))

    # ---------------- الإجازات
    LEAVE_KINDS = {"annual": ("سنوية", True), "sick": ("مرضية", True), "emergency": ("طارئة", True), "unpaid": ("بدون راتب", False), "other": ("أخرى", True)}

    def add_leave(self, emp_id, kind, start_d, end_d, note="", status="pending", by=""):
        from datetime import date, datetime
        a, b = date.fromisoformat(start_d), date.fromisoformat(end_d)
        if b < a:
            raise ValueError("تاريخ النهاية قبل البداية")
        if kind not in self.LEAVE_KINDS:
            raise ValueError("نوع إجازة غير معروف")
        if status == "approved":                         # 100.35.4: الطلب المعلّق ما بيأثر على الرواتب، المعتمد بيأثر
            self.guard_open_range(start_d, end_d, "تسجيل إجازة معتمدة")
        days = (b - a).days + 1
        if kind == "annual" and self.setting("leave_count", "work") != "calendar":
            days = self.leave_work_days(emp_id, a, b, days)
        lid = self.db.insert("leaves", {"emp_id": emp_id, "kind": kind, "start_d": start_d, "end_d": end_d, "days": days, "status": status,
                                        "note": note, "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "decided_by": by if status != "pending" else ""})
        self.log_change(by, "leave", lid, emp_id, "إضافة إجازة", "", self._leave_text({"kind": kind, "start_d": start_d, "end_d": end_d, "days": days, "status": status}),
                        meta={"op": "leave_add", "id": lid})
        return lid

    def leave_work_days(self, emp_id, a, b, fallback=None):
        """100.37.2: أيام الإجازة السنوية = أيام دوام الموظف بالفترة (بدون عطلته الأسبوعية حسب ورديته/تناوبه/دوامه الخاص/
        الجدول الذكي، وبدون العطل الرسمية). قبل كانت تنعدّ أيام تقويم: إجازة من الخميس للأحد تنخصم 4 أيام بدل يومين.
        لو ما قدرنا نحدّد الدوام (موظف محذوف، خطأ بالبيانات) نرجع لعدد أيام التقويم."""
        from datetime import timedelta
        from . import attendance as A
        cal = (b - a).days + 1
        try:
            e = self._employee_any(emp_id)
            if not e:
                return cal if fallback is None else fallback
            shifts = {s["id"]: s for s in self.shifts()}
            dflt = next((s for s in shifts.values() if s.get("active", 1)), None)
            hol = {h["day"] for h in self.holidays()}
            try:
                over = (self.roster_map(a.isoformat(), (b + timedelta(days=1)).isoformat()) or {}).get(emp_id)
            except Exception:
                over = None
            fn = A.resolver(e, shifts, {p["id"]: p for p in self.patterns()}, dflt, over)
            n, d = 0, a
            while d <= b:
                sh = fn(d)
                if sh is not None and d.isoformat() not in hol and not A.is_weekend(d, sh):
                    n += 1
                d += timedelta(days=1)
            return n
        except Exception:
            return cal if fallback is None else fallback

    def leaves(self, emp_id=None):
        sql = "SELECT * FROM leaves" + (" WHERE emp_id=?" if emp_id else "") + " ORDER BY start_d DESC"
        return self.db.q(sql, (emp_id,) if emp_id else ())

    LEAVE_STATUS = {"pending": "معلّقة", "approved": "معتمدة", "rejected": "مرفوضة"}

    def _leave_text(self, l):
        """100.37.3: وصف الإجازة بسطر واحد لسجل التعديلات."""
        kind = self.LEAVE_KINDS.get(l.get("kind"), (l.get("kind") or "",))[0]
        return "%s من %s إلى %s (%s يوم)، %s" % (kind, l.get("start_d", ""), l.get("end_d", ""), "%g" % float(l.get("days") or 0),
                                          self.LEAVE_STATUS.get(l.get("status"), l.get("status") or ""))

    def set_leave_status(self, lid, status, by=""):
        l = self.db.one("SELECT emp_id,kind,start_d,end_d,days,status FROM leaves WHERE id=?", (lid,))
        if l and "approved" in (status, l["status"]) and status != l["status"]:
            self.guard_open_range(l["start_d"], l["end_d"], "اعتماد أو رفض إجازة")
        self.db.x("UPDATE leaves SET status=?, decided_by=? WHERE id=?", (status, by, lid))
        if l and status != l["status"]:
            self.log_change(by, "leave", lid, l["emp_id"], "حالة الإجازة", self._leave_text(l), self._leave_text({**l, "status": status}),
                            meta={"op": "leave_status", "id": lid, "v": l["status"]})

    def delete_leave(self, lid, by=""):
        l = self.db.one("SELECT * FROM leaves WHERE id=?", (lid,))
        if l and l["status"] == "approved":
            self.guard_open_range(l["start_d"], l["end_d"], "حذف إجازة معتمدة")
        self.db.x("DELETE FROM leaves WHERE id=?", (lid,))
        if l:
            self.log_change(by, "leave", lid, l["emp_id"], "حذف إجازة", self._leave_text(l), "",
                            meta={"op": "leave_del", "row": {k: l.get(k) for k in ("emp_id", "kind", "start_d", "end_d", "days", "status", "note", "created", "decided_by")}})

    def leave_map(self, emp_id=None):
        """{emp_id: {YYYY-MM-DD: (kind, paid)}} للإجازات المعتمدة فقط.
        100.39.1: emp_id = إجازات موظف واحد بس (طلبات تطبيق الموظف — كانت تمشي على إجازات كل الشركة بكل طلب)."""
        from datetime import date, timedelta
        out = {}
        sql, args = "SELECT * FROM leaves WHERE status='approved'", ()
        if emp_id is not None:
            sql, args = sql + " AND emp_id=?", (emp_id,)
        for r in self.db.q(sql, args):
            d, end = date.fromisoformat(r["start_d"]), date.fromisoformat(r["end_d"])
            m = out.setdefault(r["emp_id"], {})
            while d <= end:
                m[d.isoformat()] = (r["kind"], self.LEAVE_KINDS.get(r["kind"], ("", True))[1]); d += timedelta(days=1)
        return out

    def _annual_year_days(self, r, year):
        """100.39.1: أيام إجازة سنوية من سنة معيّنة. إجازة بتقطع آخر السنة (27/12 → 7/1) كانت تنحسب كلها على سنة بدايتها؛
        هلق كل سنة بتاخذ أيام دوامها منها بس."""
        from datetime import date
        ya, yb = "%d-01-01" % year, "%d-12-31" % year
        a, b = str(r["start_d"])[:10], str(r.get("end_d") or r["start_d"])[:10]
        if ya <= a and b <= yb:
            return float(r["days"] or 0)
        lo, hi = max(a, ya), min(b, yb)
        if lo > hi:
            return 0.0
        try:
            da, db_, dl, dh = (date.fromisoformat(x) for x in (a, b, lo, hi))
        except ValueError:
            return float(r["days"] or 0) if ya <= a <= yb else 0.0
        if self.setting("leave_count", "work") == "calendar":    # 100.51.1: بنظام «أيام تقويمية» تنحسب أيام التقويم (كانت أيام الدوام فقط)
            return float((dh - dl).days + 1)
        part = ((dh - dl).days + 1) / max(1, (db_ - da).days + 1)
        return float(self.leave_work_days(r["emp_id"], dl, dh, fallback=round(float(r["days"] or 0) * part)))

    def _annual_rows(self, year, emp_id=None):
        sql = "SELECT emp_id, start_d, end_d, days FROM leaves WHERE kind='annual' AND status='approved' AND start_d<=? AND end_d>=?"
        p = ["%d-12-31" % year, "%d-01-01" % year]
        if emp_id is not None:
            sql += " AND emp_id=?"; p.append(emp_id)
        return self.db.q(sql, tuple(p))

    def annual_used_map(self, year):
        """{emp_id: أيام الإجازة السنوية المعتمدة بالسنة} لكل الموظفين باستعلام واحد (= used في annual_balance)."""
        out = {}
        for r in self._annual_rows(year):
            out[r["emp_id"]] = out.get(r["emp_id"], 0) + self._annual_year_days(r, year)
        return {k: (int(v) if float(v).is_integer() else v) for k, v in out.items()}

    def annual_balance(self, emp_id, year):
        ent = self.num_setting("annual_days", 21)
        used = sum(self._annual_year_days(r, year) for r in self._annual_rows(year, emp_id))
        used = int(used) if float(used).is_integer() else used
        return ent, used, ent - used

    # ---------------- السلف
    def add_loan(self, emp_id, amount, installment, start_month, note="", by=""):
        amount, installment = float(amount), float(installment)
        if amount <= 0 or installment <= 0:
            raise ValueError("المبلغ والقسط يجب أن يكونا أكبر من صفر")
        # 100.39.1: سلفة بتبدأ قبل شهر مقفل كانت تغيّر قسط ذاك الشهر — كل الأشهر من بدايتها لازم تكون مفتوحة
        self.guard_open_range(start_month, "9999-12", "تسجيل سلفة تبدأ")
        lid = self.db.insert("loans", {"emp_id": emp_id, "amount": self.f.enc("loan_amount", amount), "installment": self.f.enc("loan_inst", installment),
                                       "start_month": start_month, "note": note, "stopped": 0})
        self.log_change(by, "loan", lid, emp_id, "سلفة جديدة", "", self._loan_text({"amount": amount, "installment": installment, "start_month": start_month, "note": note}),
                        meta={"op": "loan_add", "id": lid})
        return lid

    @staticmethod
    def _loan_text(ln):
        """100.41.0: وصف السلفة بسطر واحد لسجل التعديلات."""
        amt, inst = float(ln.get("amount") or 0), float(ln.get("installment") or 0)
        n = int(-(-amt // inst)) if inst > 0 else 0
        t = "%g على %d أقساط (%g شهرياً) من %s" % (amt, n, inst, str(ln.get("start_month") or "")[:7])
        return t + (" — " + str(ln["note"])[:60] if ln.get("note") else "")

    def unlink_mobile(self, eid):
        """فكّ ربط هواتف موظف بتطبيق الموظفين (يُستعمل عند اعتماد المخالصة). يرجع عدد الأجهزة المفكوكة."""
        devs = self._json_setting("mobile_emp_devices", {})
        gone = [did for did, d in devs.items() if isinstance(d, dict) and d.get("emp_id") == eid]
        for did in gone:
            devs.pop(did); self.set_secret("medev_" + did, "")
        if gone:
            self._set_json_setting("mobile_emp_devices", devs)
        return len(gone)

    def loan_remaining(self, eid, month, loans=None):
        """المتبقي من سلف الموظف حتى شهر معيّن «YYYY-MM» (القسط × الأشهر المنقضية منذ البداية، محدود بأصل السلفة).
        loans: نتيجة self.loans() مقروءة مسبقاً (طباعة جماعية) بدل قراءتها وفك تشفيرها لكل موظف."""
        y, m = map(int, month.split("-")); left = 0.0
        for ln in (self.loans() if loans is None else loans):
            if ln["emp_id"] != eid:
                continue
            try:
                sy, sm = map(int, str(ln["start_month"])[:7].split("-"))
            except ValueError:
                continue
            # 100.37.1: نفس حساب الرواتب (loan_due) — الموقوفة وأشهر الإيقاف ما بتنحسب مسدّدة
            left += max(0.0, float(ln["amount"]) - self.loan_paid(ln, "%04d-%02d" % (y, m), inclusive=False))
        return round(left, 2)

    def add_settlement(self, rec):
        items = self._json_setting("settlements", [])
        items.append(rec); self._set_json_setting("settlements", items)   # 100.51.1: مخالصة نهاية الخدمة سجل دائم (كان بيضل آخر 500 بس)

    def settlements(self):
        return self._json_setting("settlements", [])

    def loans(self, emp_id=None):
        # 100.39.1: emp_id = سلف موظف واحد بس — بدل فك تشفير سلف كل الشركة بكل طلب من تطبيق الموظف
        out = []
        sql, args = "SELECT * FROM loans", ()
        if emp_id is not None:
            sql, args = sql + " WHERE emp_id=?", (emp_id,)
        for r in self.db.q(sql + " ORDER BY start_month DESC", args):
            r["amount"] = self.f.dec_num("loan_amount", r["amount"]); r["installment"] = self.f.dec_num("loan_inst", r["installment"]); out.append(r)
        pauses = self._json_setting("loan_pauses", {}) if out else {}          # 100.37.1: فترات الإيقاف السابقة لكل سلفة
        for r in out:
            r["pauses"] = [list(x) for x in pauses.get(str(r["id"]), []) if isinstance(x, (list, tuple)) and len(x) == 2]
        return out

    def stop_loan(self, lid, flag=True, by=""):
        from datetime import date
        self.guard_open_month(date.today().strftime("%Y-%m"), "إيقاف أو استئناف سلفة")
        now = date.today().strftime("%Y-%m")
        if not flag:                                     # 100.37.1: الاستئناف بيحفظ فترة الإيقاف — أشهرها ما بتنحسب مسدّدة ولا بتنخصم بأثر رجعي
            ln = next((x for x in self.db.q("SELECT id, stopped, stopped_month FROM loans WHERE id=?", (lid,))), None)
            if ln and ln["stopped"] and ln.get("stopped_month") and ln["stopped_month"] < now:
                with SHARED_LOCK:
                    pauses = self._json_setting("loan_pauses", {})
                    pauses.setdefault(str(lid), []).append([ln["stopped_month"], now])
                    self._set_json_setting("loan_pauses", pauses)
        cur = self.db.one("SELECT emp_id, stopped FROM loans WHERE id=?", (lid,))
        self.db.x("UPDATE loans SET stopped=?, stopped_month=? WHERE id=?", (1 if flag else 0, now if flag else "", lid))
        if cur and bool(cur["stopped"]) != bool(flag):
            self.log_change(by, "loan", lid, cur["emp_id"], "إيقاف السلفة" if flag else "استئناف السلفة", "شغّالة" if flag else "موقوفة",
                            "موقوفة من %s" % now if flag else "شغّالة", meta={"op": "loan_stop", "id": lid, "v": bool(cur["stopped"])})

    def delete_loan(self, lid, by=""):
        ln = next((x for x in self.loans() if x["id"] == lid), None)
        if ln:                                           # 100.35.4: سلفة انخصم منها قسط بشهر مقفل ما بتنحذف
            for m in self.closed_months():
                if self.loan_due(ln, m) > 0:
                    self.guard_open_month(m, "حذف سلفة انخصم منها")
        self.db.x("DELETE FROM loans WHERE id=?", (lid,))
        if ln:
            self.log_change(by, "loan", lid, ln["emp_id"], "حذف سلفة", self._loan_text(ln), "",
                            meta={"op": "loan_del", "row": {k: ln.get(k) for k in ("emp_id", "amount", "installment", "start_month", "note")}})
        with SHARED_LOCK:                                # 100.37.1: تنظيف فترات الإيقاف
            pauses = self._json_setting("loan_pauses", {})
            if pauses.pop(str(lid), None) is not None:
                self._set_json_setting("loan_pauses", pauses)

    @staticmethod
    def loan_due(loan, month):
        """القسط المستحق في شهر معيّن (0 قبل البداية/بعد السداد/عند الإيقاف) + المتبقي بعده."""
        if month < loan["start_month"]:
            return 0.0
        if loan["stopped"] and not (loan.get("stopped_month") and month < loan["stopped_month"]):
            return 0.0                                   # 100.35.3: الأشهر قبل الإيقاف بتضل مخصومة
        if Repo.loan_paused(loan, month):
            return 0.0                                   # 100.37.1: شهر ضمن فترة إيقاف سابقة
        ym = lambda m: int(m[:4]) * 12 + int(m[5:7]) - 1
        before = ym(month) - ym(loan["start_month"])
        for a, b in loan.get("pauses") or ():            # 100.37.1: أشهر الإيقاف ما بتنحسب أقساط مدفوعة
            lo, hi = max(ym(a), ym(loan["start_month"])), min(ym(b), ym(month))
            before -= max(0, hi - lo)
        left = loan["amount"] - loan["installment"] * before
        return round(max(0.0, min(loan["installment"], left)), 2)

    @staticmethod
    def loan_paused(loan, month):
        """100.37.1: هل الشهر ضمن فترة إيقاف سابقة [من، إلى)."""
        return any(a <= month < b for a, b in (loan.get("pauses") or ()))

    @staticmethod
    def loan_paid(loan, month, inclusive=True):
        """100.37.1: مجموع الأقساط المخصومة فعلاً من بداية السلفة حتى الشهر (نفس loan_due)."""
        st = str(loan["start_month"])[:7]; y, m = int(st[:4]), int(st[5:7]); total = 0.0
        while True:
            ms = "%04d-%02d" % (y, m)
            if ms > month or (ms == month and not inclusive):
                break
            total += Repo.loan_due(loan, ms)
            if total >= float(loan["amount"]) - 0.005:
                break
            m += 1
            if m > 12:
                y, m = y + 1, 1
        return round(min(total, float(loan["amount"])), 2)

    # ---------------- 100.33.0: كشف حساب الموظف (مدين = على الموظف · دائن = للموظف)
    def ledger_add(self, emp_id, day, memo="", ref="", debit=0.0, credit=0.0, by=""):
        from datetime import datetime
        debit, credit = round(float(debit or 0), 2), round(float(credit or 0), 2)
        if debit < 0 or credit < 0 or (not debit and not credit):
            raise ValueError("يجب أن يكون المبلغ أكبر من صفر (مدين أو دائن)")
        lid = self.db.insert("emp_ledger", {"emp_id": emp_id, "day": str(day)[:10], "memo": str(memo)[:200], "ref": str(ref)[:40],
                                            "debit": self.f.enc("led_debit", debit) if debit else "", "credit": self.f.enc("led_credit", credit) if credit else "",
                                            "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "by_user": by})
        self.log_change(by, "salary", lid, emp_id, "حركة كشف حساب", "", "%s %s %g · %s" % (str(day)[:10], "مدين" if debit else "دائن", debit or credit, str(memo)[:80]))
        return lid

    def ledger_delete(self, lid, by=""):
        r = self.db.one("SELECT * FROM emp_ledger WHERE id=?", (lid,))
        self.db.x("DELETE FROM emp_ledger WHERE id=?", (lid,))
        if r:
            dv, cv = self.f.dec_num("led_debit", r["debit"]), self.f.dec_num("led_credit", r["credit"])
            self.log_change(by, "salary", lid, r["emp_id"], "حذف حركة كشف حساب", "%s %s %g · %s" % (r["day"], "مدين" if dv else "دائن", dv or cv, r["memo"]), "")

    def ledger_manual(self, emp_id=None):
        sql = "SELECT * FROM emp_ledger" + (" WHERE emp_id=?" if emp_id else "") + " ORDER BY day, id"
        out = []
        for r in self.db.q(sql, (emp_id,) if emp_id else ()):
            r["debit"] = self.f.dec_num("led_debit", r["debit"]); r["credit"] = self.f.dec_num("led_credit", r["credit"]); out.append(r)
        return out

    def ledger(self, emp_id, upto=None, loans=None, manual=None):
        """حركات حساب موظف مرتّبة بالتاريخ: السلف (مدين يوم أخذها) وأقساطها المخصومة من الراتب لحد الشهر الحالي (دائن)،
        والحركات اليدوية/المستوردة. كل سطر: {day, memo, ref, debit, credit, bal, id(للحركة اليدوية فقط)}."""
        from datetime import date
        from .i18n import T
        upto = upto or date.today().isoformat(); um = upto[:7]
        rows = []
        for ln in (self.loans() if loans is None else loans):
            if ln["emp_id"] != emp_id:
                continue
            st = str(ln["start_month"])[:7]
            if st > um:
                continue                                     # سلفة بتبدأ بعد تاريخ الكشف
            rows.append({"day": st + "-01", "memo": T("سلفة") + ((" — " + ln["note"]) if ln.get("note") else ""), "ref": "SL-%d" % ln["id"],
                         "debit": round(float(ln["amount"]), 2), "credit": 0.0, "id": None})
            y, m = int(st[:4]), int(st[5:7])
            while "%04d-%02d" % (y, m) <= um:
                ms = "%04d-%02d" % (y, m); due = self.loan_due(ln, ms)   # 100.35.3: نفس حساب الرواتب — الموقوفة: بس الأقساط قبل شهر الإيقاف
                if due <= 0 and not self.loan_paused(ln, ms):
                    break
                if due > 0:                                  # 100.37.1: أشهر الإيقاف السابقة بلا قسط
                    rows.append({"day": ms + "-28", "memo": T("قسط سلفة من راتب %s") % ms, "ref": "SL-%d" % ln["id"], "debit": 0.0, "credit": due, "id": None})
                m += 1
                if m > 12:
                    y, m = y + 1, 1
        for r in (self.ledger_manual(emp_id) if manual is None else [x for x in manual if x["emp_id"] == emp_id]):
            if r["day"] <= upto:
                rows.append({"day": r["day"], "memo": r["memo"], "ref": r["ref"], "debit": r["debit"], "credit": r["credit"], "id": r["id"]})
        rows.sort(key=lambda r: (r["day"], 0 if r["debit"] else 1))
        bal = 0.0
        for r in rows:
            bal = round(bal + r["credit"] - r["debit"], 2); r["bal"] = bal
        return rows

    def ledger_balances(self, upto=None):
        """{emp_id: (إجمالي المدين، إجمالي الدائن)} لكل الموظفين."""
        loans = self.loans(); manual = self.ledger_manual(); out = {}
        ids = {ln["emp_id"] for ln in loans} | {r["emp_id"] for r in manual}
        for eid in ids:
            rows = self.ledger(eid, upto, loans, manual)
            out[eid] = (round(sum(r["debit"] for r in rows), 2), round(sum(r["credit"] for r in rows), 2))
        return out

    # ---------------- 100.33.0: الزيادات والترقيات
    def salary_change(self, emp_id, day, new_val, kind="raise", reason="", by=""):
        """يسجّل زيادة/ترقية؛ إذا تاريخها اليوم أو قبل بتنطبق فوراً على ملف الموظف، وإلا بتستنى يومها (apply_due_changes)."""
        from datetime import date, datetime
        e = self.employee(emp_id)
        if not e:
            raise ValueError("الموظف غير موجود")
        # 100.39.1: الزيادة بتسري من تاريخها لقدّام، فزيادة بأثر رجعي قبل شهر مقفل كانت تغيّر راتبه
        self.guard_open_range(str(day)[:7], "9999-12", "تسجيل زيادة تاريخها")
        field = "hourly_rate" if e.get("salary_type") == "hourly" else "base_salary"
        old = float(e.get(field) or 0); new_val = round(float(new_val), 2)
        if new_val < 0:
            raise ValueError("يجب أن يكون الراتب الجديد صفراً أو أكثر")
        cid = self.db.insert("salary_changes", {"emp_id": emp_id, "day": str(day)[:10], "old_val": self.f.enc("sal_old", old), "new_val": self.f.enc("sal_new", new_val),
                                                "kind": kind, "reason": str(reason)[:200], "applied": 0, "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "by_user": by})
        if str(day)[:10] <= date.today().isoformat():
            self.update_employee(emp_id, **{field: new_val}); self.db.x("UPDATE salary_changes SET applied=1 WHERE id=?", (cid,))
        self.log_change(by, "salary", cid, emp_id, "%s (%s)" % (self.CHG_LABELS.get(field, field), {"raise": "زيادة", "promotion": "ترقية"}.get(kind, kind)),
                        old, "%g من %s%s" % (new_val, str(day)[:10], (" — " + str(reason)[:60]) if reason else ""), reason=str(reason or "")[:300])
        return cid

    def salary_changes(self, emp_id=None):
        sql = "SELECT * FROM salary_changes" + (" WHERE emp_id=?" if emp_id else "") + " ORDER BY day, id"
        out = []
        for r in self.db.q(sql, (emp_id,) if emp_id else ()):
            r["old_val"] = self.f.dec_num("sal_old", r["old_val"]); r["new_val"] = self.f.dec_num("sal_new", r["new_val"]); out.append(r)
        return out

    def apply_due_changes(self, today=None):
        """الزيادات اللي إجا يومها: بتنكتب على ملف الموظف. يرجع عددها."""
        from datetime import date
        today = today or date.today().isoformat(); n = 0
        for r in self.salary_changes():
            if not r["applied"] and r["day"] <= today:
                e = self._employee_any(r["emp_id"])            # 100.35.3: مش حسب أقسام المستخدم — وإلا الزيادة بتضيع
                if not e:
                    continue
                field = "hourly_rate" if e.get("salary_type") == "hourly" else "base_salary"
                self.update_employee(r["emp_id"], **{field: r["new_val"]}); n += 1
                self.db.x("UPDATE salary_changes SET applied=1 WHERE id=?", (r["id"],))
        return n

    # ---------------- 100.33.0: إقفال رواتب الشهر
    CLOSE_STEPS = ("open", "reviewed", "approved", "paid", "closed")
    CLOSE_NAMES = {"open": "مفتوح", "reviewed": "تمت المراجعة", "approved": "معتمد", "paid": "مدفوع", "closed": "مقفل"}

    def payroll_state(self, month):
        r = self.db.one("SELECT * FROM payroll_close WHERE month=?", (month,))
        if not r:
            return {"month": month, "status": "open", "log": [], "snap": None}
        import json
        try:
            log = json.loads(r["log"] or "[]")
        except ValueError:
            log = []
        snap = None
        if r.get("snap"):
            try:
                snap = json.loads(self.f.dec("pay_snap", r["snap"]) or "null")
            except Exception:
                snap = None
        return {"month": month, "status": r["status"], "log": log, "snap": snap}

    def payroll_set_state(self, month, status, by="", note="", snap=None):
        import json
        from datetime import datetime
        if status not in self.CLOSE_STEPS:
            raise ValueError("حالة غير معروفة")
        cur = self.payroll_state(month)
        if cur.get("status") != status:
            self.log_change(by, "salary", 0, 0, "حالة رواتب شهر %s" % month, self.CLOSE_NAMES.get(cur.get("status"), cur.get("status") or ""),
                            self.CLOSE_NAMES.get(status, status), reason=str(note or "")[:300])
        log = cur["log"] + [{"t": datetime.now().strftime("%Y-%m-%d %H:%M"), "by": by, "status": status, "note": note}]
        if status != "closed":
            snap_txt = ""                                    # رجوع/فتح الشهر: اللقطة القديمة ما بتضل
        else:
            keep = snap if snap is not None else cur["snap"]
            snap_txt = self.f.enc("pay_snap", json.dumps(keep, ensure_ascii=False)) if keep is not None else ""
        if self.db.one("SELECT month FROM payroll_close WHERE month=?", (month,)):
            self.db.x("UPDATE payroll_close SET status=?, log=?, snap=? WHERE month=?", (status, json.dumps(log, ensure_ascii=False), snap_txt, month))
        else:
            try:
                self.db.insert("payroll_close", {"month": month, "status": status, "log": json.dumps(log, ensure_ascii=False), "snap": snap_txt})
            except Exception as ex:                      # 100.35.4: جهازين سجّلوا نفس الشهر بنفس اللحظة: نحدّث بدل ما نفشل
                if type(ex).__name__ != "IntegrityError":
                    raise
                self.db.x("UPDATE payroll_close SET status=?, log=?, snap=? WHERE month=?", (status, json.dumps(log, ensure_ascii=False), snap_txt, month))

    def month_closed(self, month):
        return self.payroll_state(month)["status"] == "closed"

    def guard_open_month(self, month, what="تعديل"):
        """100.35.3: الشهر المقفل ما بيتغيّر — ما بنسجّل عليه سلفة/زيادة/تعديل لحد ما يرجع يتفتح."""
        m = str(month or "")[:7]
        if len(m) == 7 and self.month_closed(m):
            from .i18n import T
            raise ValueError(T("رواتب شهر %s مقفلة، فلا يمكن %s فيه. افتح الشهر من «إقفال رواتب الشهر» أولاً.") % (m, T(what)))

    def closed_months(self):
        return [r["month"] for r in self.db.q("SELECT month FROM payroll_close WHERE status='closed' ORDER BY month")]

    def guard_open_range(self, a, b, what="تعديل"):
        """100.35.4: أي تعديل بيلمس يوم من شهر رواتبه مقفلة بيترفض (الإجازات، العطل، جدول الدوام)."""
        a, b = str(a)[:7], str(b)[:7]
        for m in self.closed_months():
            if a <= m <= b:
                self.guard_open_month(m, what)

    def record_salary_edit(self, emp_id, new_vals, by="", old=None):
        """100.35.4: تعديل الراتب من ملف الموظف بينحفظ بسجل الزيادات من أول الشهر الحالي، فالأشهر القديمة بتضل
        برواتبها وقتها (قبل كان التعديل يغيّر كل الأشهر حتى المقفلة).
        100.37.0: لو الراتب مش من الحقول المعدّلة ما في داعي نقرأ ملف الموظف من السيرفر أصلاً."""
        from datetime import date, datetime
        if not ({"hourly_rate", "base_salary", "salary_type"} & set(new_vals)):
            return None
        e = self._employee_any(emp_id)              # الراتب تغيّر: نقرأ القيمة الحالية من السيرفر (لو حدا عدّلها من جهاز تاني)
        if not e or ("salary_type" in new_vals and new_vals["salary_type"] != e.get("salary_type")):
            return None
        field = "hourly_rate" if e.get("salary_type") == "hourly" else "base_salary"
        if field not in new_vals:
            return None
        old, new = round(float(e.get(field) or 0), 2), round(float(new_vals[field] or 0), 2)
        if old == new:
            return None
        day = date.today().replace(day=1).isoformat()
        self.guard_open_month(day, "تعديل الراتب")
        return self.db.insert("salary_changes", {"emp_id": emp_id, "day": day, "old_val": self.f.enc("sal_old", old), "new_val": self.f.enc("sal_new", new),
                                                 "kind": "edit", "reason": "تعديل من ملف الموظف", "applied": 1, "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "by_user": by})

    def _employee_any(self, eid):
        rows = self._emp_rows(" WHERE id=?", (eid,))
        return self._dec(rows[0]) if rows else None

    def salary_at(self, e, a, b, changes=None):
        """100.35.3: الراتب (الأساسي أو سعر الساعة) لفترة [a..b] حسب سجل الزيادات: كل يوم بقيمته وقتها، والنتيجة
        متوسط الأيام. الزيادة ما بتغيّر الأشهر قبل تاريخها، وزيادة بنص الشهر بتنحسب بالتناسب."""
        from datetime import timedelta
        field = "hourly_rate" if e.get("salary_type") == "hourly" else "base_salary"
        cur = float(e.get(field) or 0)
        ch = sorted((c for c in (changes if changes is not None else self.salary_changes(e["id"])) if c["emp_id"] == e["id"]),
                    key=lambda c: (c["day"], c["id"]))
        if not ch:
            return cur
        def at(d):
            for c in ch:
                if c["day"] > d:
                    return float(c["old_val"])
            return cur
        tot, n, d = 0.0, 0, a
        while d <= b:
            tot += at(d.isoformat()); n += 1; d += timedelta(days=1)
        return round(tot / n, 4) if n else cur

    # ---------------- مكافآت / خصومات / ساعات إضافية يدوية
    def add_adjustment(self, emp_id, month, kind, amount=0.0, hours=0.0, note="", by=""):
        from datetime import datetime
        if kind not in ("bonus", "deduction", "overtime"):
            raise ValueError("نوع غير معروف")
        if float(amount) < 0 or float(hours) < 0:
            raise ValueError("القيم يجب ألا تكون سالبة")
        self.guard_open_month(month, "إضافة مكافأة أو خصم")
        aid = self.db.insert("adjustments", {"emp_id": emp_id, "month": month, "kind": kind, "hours": float(hours), "amount": self.f.enc("adj_amount", float(amount)),
                                             "note": note, "created": datetime.now().strftime("%Y-%m-%d %H:%M")})
        self.log_change(by, "ot" if kind == "overtime" else "adjust", aid, emp_id, "إضافة " + self.ADJ_NAMES[kind], "",
                        self._adj_text({"month": month, "kind": kind, "amount": amount, "hours": hours, "note": note}), meta={"op": "adj_add", "id": aid})
        return aid

    ADJ_NAMES = {"bonus": "مكافأة", "deduction": "خصم", "overtime": "ساعات إضافية"}

    def _adj_text(self, a):
        """100.41.0: وصف المكافأة/الخصم/الإضافي اليدوي بسطر واحد."""
        h, amt = float(a.get("hours") or 0), float(a.get("amount") or 0)
        t = "%s %s: %s" % (self.ADJ_NAMES.get(a.get("kind"), a.get("kind") or ""), str(a.get("month") or "")[:7], ("%g ساعة" % h) if h else "%g" % amt)
        return t + (" — " + str(a["note"])[:60] if a.get("note") else "")

    def add_adjustments(self, emp_ids, month, kind, amount=0.0, hours=0.0, note="", by=""):
        """100.39.1: نفس add_adjustment لعدة موظفين — فحص واحد للشهر ودفعة إدخال واحدة (كانت طلبين لكل موظف)."""
        from datetime import datetime
        if kind not in ("bonus", "deduction", "overtime"):
            raise ValueError("نوع غير معروف")
        if float(amount) < 0 or float(hours) < 0:
            raise ValueError("القيم يجب ألا تكون سالبة")
        self.guard_open_month(month, "إضافة مكافأة أو خصم")
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        rows = [(eid, month, kind, float(hours), self.f.enc("adj_amount", float(amount)), note, now) for eid in emp_ids]
        n = self.db.many("INSERT INTO adjustments(emp_id, month, kind, hours, amount, note, created) VALUES(?,?,?,?,?,?,?)", rows)
        txt = self._adj_text({"month": month, "kind": kind, "amount": amount, "hours": hours, "note": note})
        self.log_changes([("ot" if kind == "overtime" else "adjust", 0, eid, "إضافة " + self.ADJ_NAMES[kind], "", txt) for eid in emp_ids], by)
        return n

    def adjustments(self, month=None):
        out = []
        for r in self.db.q("SELECT * FROM adjustments" + (" WHERE month=?" if month else "") + " ORDER BY month DESC, id DESC", (month,) if month else ()):
            r["amount"] = self.f.dec_num("adj_amount", r["amount"]); out.append(r)
        return out

    def delete_adjustment(self, aid, by=""):
        r = self.db.one("SELECT * FROM adjustments WHERE id=?", (aid,))
        if r:
            self.guard_open_month(r["month"], "حذف مكافأة أو خصم")
        self.db.x("DELETE FROM adjustments WHERE id=?", (aid,))
        if r:
            r = dict(r, amount=self.f.dec_num("adj_amount", r["amount"]))
            self.log_change(by, "ot" if r["kind"] == "overtime" else "adjust", aid, r["emp_id"], "حذف " + self.ADJ_NAMES.get(r["kind"], r["kind"]), self._adj_text(r), "",
                            meta={"op": "adj_del", "row": {k: r.get(k) for k in ("emp_id", "month", "kind", "amount", "hours", "note")}})

    # ---------------- المستخدمون والتدقيق
    def users(self):
        return self.db.q("SELECT id,username,full_name,role,perms,perms_x,dept_scope,max_amount,login_hours,field_perms,active,created,last_login FROM users ORDER BY username")

    def add_user(self, username, full_name, password, role, perms, extra=None):
        from datetime import datetime
        from zkapp import security
        u = username.strip().lower()
        if not u or not u.replace("_", "").replace(".", "").isalnum():
            raise ValueError("اسم المستخدم: أحرف إنجليزية وأرقام فقط")
        if self.db.one("SELECT id FROM users WHERE username=?", (u,)):
            raise ValueError("اسم المستخدم مستخدم مسبقاً")
        bad = security.strong_enough(password, u)
        if bad:
            raise ValueError(bad)
        uid = self.db.insert("users", {"username": u, "full_name": full_name.strip(), "pass_hash": security.hash_pw(password), "role": role, "perms": perms,
                                       "created": datetime.now().strftime("%Y-%m-%d %H:%M")})
        self.set_user_extra(uid, extra)
        return uid

    USER_CONFLICT = "عُدّل هذا الحساب من جهاز آخر بعد فتح النافذة. أغلقها وافتحها من جديد لعرض أحدث نسخة."

    @staticmethod
    def _user_norm(k, v):
        if k == "active":
            return 1 if (v and str(v) not in ("0", "False")) else 0
        if k == "max_amount":
            try:
                return round(float(v or 0), 4)
            except (TypeError, ValueError):
                return 0.0
        return "" if v is None else str(v).strip() if k == "full_name" else str(v)

    def _raw_one(self, sql, params=()):
        cur = self.db.raw.cursor(); cur.execute(sql, tuple(params))
        rows = cur.fetchall()                       # كلها: مؤشر SQLite مفتوح بيضل ماسك قفل قراءة
        return dict(zip([c[0] for c in cur.description], rows[0])) if rows else None

    def _admins_left(self):
        """عدد مدراء النظام النشطين، داخل نفس المعاملة (SQL Server: بقفل قراءة حتى لا تتزامن عمليتان على آخر مدير)."""
        hint = " WITH (UPDLOCK, HOLDLOCK)" if self.db.kind == "mssql" else ""
        cur = self.db.raw.cursor()
        cur.execute("SELECT COUNT(*) FROM users%s WHERE active=1 AND (role='admin' OR perms='*')" % hint)
        rows = cur.fetchall()
        return int(rows[0][0] or 0) if rows else 0

    def _user_tx(self, work):
        """100.39.1: كتابة على المستخدمين بمعاملة وحدة، وبعدها نعدّ مدراء النظام النشطين بنفس المعاملة: لو صاروا صفر
        (مديرين نزّلوا بعض بنفس اللحظة من جهازين) بنتراجع — قبل كان الفحص قبل الكتابة بس فيضل البرنامج بلا مدير."""
        try:
            with self.db.tx():
                out = work()
                if self._admins_left() < 1:
                    raise ValueError("يجب أن يبقى مدير نظام نشط واحد على الأقل")
        except ValueError:
            raise
        except Exception as e:
            if "1205" in str(e) or "deadlock" in str(e).lower():          # SQL Server اختار هالعملية ضحية تعارض
                raise ValueError("تعارض مع تعديل من جهاز آخر في اللحظة نفسها، حاول مرة أخرى.") from e
            raise
        _sig_tables("users")
        return out

    def update_user(self, uid, full_name, role, perms, active, extra=None, orig=None):
        """extra: perms_x, dept_scope, max_amount, login_hours (اختياري).
        100.39.1: orig = نسخة الصف وقت فتح النافذة. بننكتب بس الحقول اللي غيّرها هالمستخدم، ولو حقل منها تغيّر بالقاعدة
        من جهاز تاني بعد فتح النافذة بنرفض (قبل كانت النافذة القديمة تكتب كل الأعمدة فوق تعديل المدير التاني).
        يرجع أسماء الحقول اللي انكتبت."""
        if not (active and (role == "admin" or perms == "*")):
            self._guard_admin(uid)
        new = {"full_name": full_name.strip(), "role": role, "perms": perms, "active": 1 if active else 0}
        ex = extra or {}
        new.update({k: ex[k] for k in ("perms_x", "dept_scope", "max_amount", "login_hours", "field_perms") if k in ex})
        nz = self._user_norm

        def work():
            cur = self._raw_one("SELECT * FROM users WHERE id=?", (uid,))
            if cur is None:
                raise ValueError("حُذف هذا الحساب من جهاز آخر.")
            if orig is None:
                keys = list(new)
            else:
                keys = [k for k in new if nz(k, new[k]) != nz(k, orig.get(k))]
                if any(nz(k, cur.get(k)) != nz(k, orig.get(k)) for k in keys):
                    raise ValueError(self.USER_CONFLICT)
            keys = [k for k in keys if nz(k, new[k]) != nz(k, cur.get(k))]
            if keys:
                self.raw_x("UPDATE users SET " + ",".join("%s=?" % k for k in keys) + " WHERE id=?", tuple(new[k] for k in keys) + (uid,))
            return keys
        return self._user_tx(work)

    def set_user_extra(self, uid, extra):
        ex = extra or {}
        keys = [k for k in ("perms_x", "dept_scope", "max_amount", "login_hours", "field_perms") if k in ex]
        if keys:
            self.db.x("UPDATE users SET " + ",".join("%s=?" % k for k in keys) + " WHERE id=?", tuple(ex[k] for k in keys) + (uid,))

    def set_password(self, uid, password):
        from zkapp import security
        u = self.db.one("SELECT username FROM users WHERE id=?", (uid,))
        bad = security.strong_enough(password, u["username"] if u else "")
        if bad:
            raise ValueError(bad)
        self.db.x("UPDATE users SET pass_hash=? WHERE id=?", (security.hash_pw(password), uid))

    def delete_user(self, uid):
        """100.39.1: الحذف بمعاملة مع فحص آخر مدير بعد الكتابة، وبعده بننسى «يغيّر كلمة السر أول ما يدخل» وبنلغي
        ربط جوالات المدير المرتبطة بالحساب — حساب جديد بنفس الاسم ما بيورثهم."""
        self._guard_admin(uid)
        row = self.db.one("SELECT username FROM users WHERE id=?", (uid,))
        self._user_tx(lambda: self.raw_x("DELETE FROM users WHERE id=?", (uid,)))
        if row:
            self.forget_user_links(row["username"])

    def forget_user_links(self, username):
        u = str(username or "").strip().lower()
        if not u:
            return 0
        n = 0
        try:
            if self.db.one("SELECT v FROM meta WHERE k=?", ("cfg_pwforce_" + u,)):
                self.db.x("DELETE FROM meta WHERE k=?", ("cfg_pwforce_" + u,))
                c = self.__dict__.get("_cfg")
                if c is not None:
                    c[1].pop("pwforce_" + u, None)
        except Exception:
            pass
        with SHARED_LOCK:
            devs = self._json_setting("mobile_devices", {})
            for did, d in devs.items():
                if isinstance(d, dict) and u in (str(d.get("account") or "").lower(), str(d.get("user") or "").lower()) and d.get("active", True):
                    d["active"] = False; d["account"] = ""; n += 1
                    try:
                        self.set_secret("mdev_" + did, "")
                    except Exception:
                        pass
            if n:
                self._set_json_setting("mobile_devices", devs)
        return n

    def _guard_admin(self, excluding):
        """يمنع إلغاء/حذف/تنزيل آخر مدير نظام نشط."""
        if not self.db.q("SELECT id FROM users WHERE active=1 AND (role='admin' OR perms='*') AND id<>?", (excluding,)):
            raise ValueError("يجب أن يبقى مدير نظام نشط واحد على الأقل")

    # 100.41.0: أسماء عامة كانت تنكتب بسجل التدقيق بدل الفاعل الحقيقي («mobile»، «auto»...). جوّا repo.acting(...)
    # بتنستبدل باسم الفاعل (حساب جوال المدير، «موظف: 100»، «تيليجرام: @x»، «النظام»).
    AUDIT_GENERIC = frozenset(("", "mobile", "auto", "system", "النظام", "تيليجرام"))

    def audit(self, user, what):
        from . import auditchain
        u = str(user or "")
        act = getattr(_ACT, "by", "")
        if act and (u in self.AUDIT_GENERIC or u.startswith("mobile:")):
            u = act
        elif not u and getattr(self, "_server_view", False) and threading.current_thread() is not threading.main_thread():
            u = SYSTEM_ACTOR
        auditchain.write(self.db, u, what)

    # ---------------- 100.37.3: سجل التعديلات بالقيمة القبلية والجديدة
    # القيمتين مشفّرتين بالقاعدة (نفس تشفير الرواتب والحسابات البنكية)، فسجل التدقيق العادي بيضل فيه
    # «مين وإمتى وشو» بس، والقيم نفسها بتنقرأ من البرنامج لمن عنده صلاحية سجل التدقيق.
    CHG_SKIP = ("pin_hash", "fp_fingers", "fp_color", "fp_auto", "career_log")
    CHG_PHOTO = ("photo_b64", "id_photo_b64")
    CHG_LABELS = {"name_ar": "الاسم", "name_en": "الاسم بالإنجليزي", "code": "رقم الموظف", "dept_id": "القسم", "shift_id": "الوردية", "job_title": "المسمى الوظيفي",
                  "hire_date": "تاريخ التعيين", "salary_type": "نوع الراتب", "base_salary": "الراتب الأساسي", "hourly_rate": "أجر الساعة", "allowances": "البدلات",
                  "ot_rate": "أجر ساعة الإضافي", "phone": "الهاتف", "national_id": "رقم الهوية", "email": "البريد", "active": "فعّال",
                  "bank_name": "البنك", "bank_account": "رقم الحساب", "bank_iban": "الآيبان", "bank_accounts": "الحسابات البنكية", "wallet_no": "رقم المحفظة",
                  "iqama_exp": "انتهاء الهوية / الإقامة", "passport_exp": "انتهاء الجواز", "permit_exp": "انتهاء تصريح العمل", "medical_exp": "انتهاء الفحص الطبي",
                  "contract_end": "انتهاء العقد", "probation_end": "نهاية التجربة", "card_no": "رقم الكرت", "device_uid": "رقم الجهاز", "pattern_id": "نمط الدوام",
                  "rest_days": "أيام الراحة", "work_start": "بداية الدوام الخاص", "work_end": "نهاية الدوام الخاص", "leave_annual": "رصيد الإجازة السنوية",
                  "leave_sick": "رصيد الإجازة المرضية", "photo_b64": "الصورة الشخصية", "id_photo_b64": "صورة الهوية", "notes": "ملاحظات", "mobile_ok": "البصمة من الجوال",
                  "need_gps": "البصمة بالموقع", "allow_json": "البدلات التفصيلية", "deduct_json": "الاقتطاعات الثابتة"}
    CHG_MONEY = ("base_salary", "hourly_rate", "allowances", "ot_rate", "allow_json", "deduct_json", "commission_pct", "attend_bonus", "annual_bonus")
    CHG_SHIFT = ("shift_id", "pattern_id", "pattern_start", "rest_days", "work_start", "work_end", "day_hours", "alt_shifts", "daily_hours", "break_min")
    CHG_SENS = ("phone", "national_id", "email", "bank_account", "bank_iban", "bank_accounts", "wallet_no", "passport_no", "insurance_no")

    @staticmethod
    def _chg_s(v):
        if v is None:
            return ""
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return str(v)[:1000]

    def _who(self, by=""):
        """100.41.0: مين عمل التعديل — المُمرَّر صراحةً، وإلا الفاعل المؤقت لهالخيط (acting)، وإلا مستخدم البرنامج.
        نسخة الخوادم (mobile.unscoped: الجوال، تيليجرام، المهام الآلية) على خيط غير خيط الواجهة ما بترجع أبداً لمستخدم
        سطح المكتب — بتكتب «النظام» لو ما حدا سمّى الفاعل."""
        who = by or getattr(_ACT, "by", "")
        if not who:
            if getattr(self, "_server_view", False) and threading.current_thread() is not threading.main_thread():
                who = SYSTEM_ACTOR
            else:
                who = getattr(self, "actor", "") or ""
        return str(who)[:60]

    @staticmethod
    def acting_now():
        """(الفاعل، الجهاز) المضبوطين لهالخيط أو ("", "")."""
        return getattr(_ACT, "by", "") or "", getattr(_ACT, "pc", "") or ""

    def acting(self, by, pc=None):
        """with repo.acting("sara", "جوال · Galaxy · 10.0.0.5"): كل تعديل وسطر تدقيق جوّا البلوك بينسب لهالفاعل وهالجهاز
        (خادم الجوال، تيليجرام، المهام الآلية). لكل خيط لحاله (threading.local) — خيوط الخادم ما بتلمس مستخدم سطح المكتب
        ولا بعض. بيتداخل: البلوك الداخلي بيغلب، وبيرجع القديم بالخروج. by فاضي = «النظام» (ما في رجوع صامت لمستخدم البرنامج)."""
        import contextlib

        @contextlib.contextmanager
        def ctx():
            old = (getattr(_ACT, "by", ""), getattr(_ACT, "pc", ""), getattr(_ACT, "depth", 0))
            _ACT.by = str(by or SYSTEM_ACTOR)[:60]
            _ACT.pc = str(pc or "")[:80] if pc is not None else old[1]
            _ACT.depth = old[2] + 1
            try:
                yield self
            finally:
                _ACT.by, _ACT.pc, _ACT.depth = old
        return ctx()

    @staticmethod
    def set_acting(by, pc=None):
        """تحديد الفاعل لباقي الطلب الحالي من جوّا بلوك acting (بعد التحقق من التوقيع مثلاً). البلوك الخارجي بيرجّع القديم.
        برّا أي بلوك ما بتعمل شي (ما بتعلق على الخيط للأبد)."""
        if not getattr(_ACT, "depth", 0):
            return
        _ACT.by = str(by or SYSTEM_ACTOR)[:60]
        if pc is not None:
            _ACT.pc = str(pc)[:80]

    def carry(self, fn):
        """دالة بتشتغل على خيط تاني (Thread/ThreadPoolExecutor) بنفس فاعل وجهاز هالخيط (threading.local ما بينتقل لحاله)."""
        by, pc = self.acting_now()
        if not by:
            return fn

        def run(*a, **kw):
            with self.acting(by, pc or None):
                return fn(*a, **kw)
        return run

    def _chg_row(self, by, entity, ref_id, emp_id, field, old, new, reason="", meta=None, undo_of=0, ts=None):
        import json
        from datetime import datetime
        from . import changelog
        ctx = changelog.undo_context()
        if ctx and not undo_of:                          # سطر مكتوب أثناء «تراجع» بياخد سببه ورقم السطر الأصلي
            reason, undo_of = reason or ctx[0], ctx[1]
            if not str(field).startswith("تراجع"):
                field = "تراجع: " + str(field)
        n16 = _fit16                                     # NVARCHAR(n) على SQL Server بيعدّ وحدات UTF-16 (الإيموجي = 2) — ما بنخلّي السطر يفشل
        return {"ts": ts or datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "usr": n16(self._who(by), 60), "pc": n16(getattr(_ACT, "pc", "") or changelog.pc_name(), 80), "entity": n16(entity, 20),
                "ref_id": int(ref_id or 0), "emp_id": int(emp_id or 0), "field": n16(field, 60),
                "old_val": self.f.enc("chg_old", self._chg_s(old)), "new_val": self.f.enc("chg_new", self._chg_s(new)),
                "reason": n16(str(reason or "").strip(), 300), "undo_of": int(undo_of or 0),
                "meta": self.f.enc("chg_meta", json.dumps(meta, ensure_ascii=False, default=str)) if meta else ""}

    def log_change(self, by, entity, ref_id, emp_id, field, old, new, reason="", meta=None, undo_of=0):
        """يسجّل تعديل واحد بقيمته القبلية والجديدة (+ الجهاز والسبب وبيانات التراجع، موقّع بسلسلة). فشل التسجيل ما بيوقف العملية.
        يرجع رقم السطر (0 لو فشل)."""
        from . import auditchain
        try:
            return auditchain.write_chg(self.db, self._chg_row(by, entity, ref_id, emp_id, field, old, new, reason, meta, undo_of)) or 0
        except Exception:
            return 0

    def log_changes(self, items, by=""):
        """100.41.0: دفعة تعديلات بطلب واحد. items: (entity, ref_id, emp_id, field, old, new[, meta[, reason]])."""
        from . import auditchain
        rows = []
        for it in items:
            it = tuple(it) + (None, "")[len(it) - 6:]           # meta وreason اختياريين
            rows.append(self._chg_row(by, it[0], it[1], it[2], it[3], it[4], it[5], it[7] or "", it[6]))
        if not rows:
            return 0
        try:
            return auditchain.write_chg_many(self.db, rows)
        except Exception:
            return 0

    def _chg_name(self, k, v, memo=None):
        """قيم مقروءة: اسم القسم والوردية بدل الرقم. memo (قاموس فارغ) = قراءة الأقسام والورديات مرة وحدة لدفعة كاملة."""
        try:
            if k in ("dept_id", "shift_id") and v:
                memo = {} if memo is None else memo
                if k not in memo:
                    memo[k] = {d["id"]: d["name_ar"] for d in self.departments()} if k == "dept_id" else {x["id"]: x["name"] for x in self.shifts()}
                return memo[k].get(int(v), v)
        except (TypeError, ValueError, KeyError):
            pass
        return v

    def _emp_edit_items(self, old, changes, memo=None):
        """سطور سجل التعديلات لتعديل ملف موظف واحد: ([سطر لـ log_changes]، [أسماء الحقول اللي تغيّرت فعلاً])."""
        items, names = [], []
        for k, v in changes.items():
            if k in self.CHG_SKIP:
                continue
            lbl = self.CHG_LABELS.get(k, k)
            meta = None
            if k in self.CHG_PHOTO:
                a, b = ("(صورة)" if old.get(k) else ""), ("(صورة)" if v else "")
            else:
                a, b = self._chg_name(k, old.get(k), memo), self._chg_name(k, v, memo)
                meta = {"op": "emp", "k": k, "v": old.get(k)}
            if self._chg_s(a) == self._chg_s(b):
                continue
            ent = "salary" if k in self.CHG_MONEY or k == "salary_type" else "shift" if k in self.CHG_SHIFT else "emp"
            items.append((ent, old.get("id"), old.get("id"), lbl, a, b, meta)); names.append(lbl)
        return items, names

    def log_emp_edit(self, old, changes, by=""):
        """يسجّل كل حقل تغيّر بملف الموظف (القيمة القبلية والجديدة) + سطر واحد بسجل التدقيق بأسماء الحقول.
        100.41.0 (الأداء): كل الحقول بكتابة وحدة (log_changes) — كانت رحلتين للقاعدة لكل حقل على خيط الواجهة."""
        if not old or not changes:
            return 0
        items, names = self._emp_edit_items(old, changes, {})
        if items:
            self.log_changes(items, by)
        if names:
            self.audit(self._who(by), "تعديل بيانات الموظف %s: %s" % (old.get("name_ar") or old.get("code") or "", "، ".join(names[:12]) + ("…" if len(names) > 12 else "")))
        return len(names)

    def log_emp_edits(self, pairs, by="", what=""):
        """100.41.0 (الأداء): نفس log_emp_edit لدفعة موظفين [(القديم، التعديلات)] — كتابة وحدة لسجل التعديلات لكل الدفعة
        وسطر واحد بسجل التدقيق (what) بدل سطرين للقاعدة لكل حقل وسطر تدقيق لكل موظف. يرجع عدد الحقول المسجّلة."""
        items, n_emp, memo = [], 0, {}
        for old, changes in pairs:
            if not old or not changes:
                continue
            it, _names = self._emp_edit_items(old, changes, memo)
            if it:
                items += it; n_emp += 1
        if items:
            self.log_changes(items, by)
        if n_emp and what:
            self.audit(self._who(by), "%s: %d موظف، %d حقل" % (what, n_emp, len(items)))
        return len(items)

    def log_manual_punch(self, code, ts, kind="", what="بصمة يدوية", by=""):
        """بصمة انضافت باليد (من البرنامج أو جوال المدير أو تصحيح معتمد): قبل = ما في، بعد = وقتها ونوعها."""
        try:
            r = self.db.one("SELECT id FROM employees WHERE code=?", (str(code),))
        except Exception:
            r = None
        self.log_change(by, "punch", 0, r["id"] if r else 0, what, "", ("%s %s" % (str(ts)[:16], kind or "")).strip(),
                        meta={"op": "punch_add", "code": str(code), "ts": str(ts)[:19]})

    def change_log(self, emp_id=None, n=1000, entity=None):
        """أحدث التعديلات أولاً، بالقيم مفكوكة واسم الموظف."""
        n = max(1, min(int(n), 5000)); where, args = [], []
        if emp_id:
            where.append("c.emp_id=?"); args.append(int(emp_id))
        if entity:
            where.append("c.entity=?"); args.append(entity)
        top, limit = ("TOP %d " % n, "") if self.db.kind == "mssql" else ("", " LIMIT %d" % n)
        sql = ("SELECT " + top + "c.*, e.name_ar AS emp_name, e.code AS emp_code FROM change_log c LEFT JOIN employees e ON e.id=c.emp_id"
               + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY c.id DESC" + limit)
        rows = self.db.q(sql, tuple(args))
        out = []
        for r in rows:
            try:
                r["old_val"] = self.f.dec("chg_old", r["old_val"]); r["new_val"] = self.f.dec("chg_new", r["new_val"])
            except Exception:
                r["old_val"] = r["new_val"] = "؟"
            out.append(r)
        return out

    # ---------------- 100.41.0: صفحة «سجل التعديلات» + تعديل/حذف البصمات بسبب إجباري
    def change_page(self, flt=None, before_id=0, n=200):
        from . import changelog
        return changelog.page(self, flt, before_id, n)

    def change_count(self, flt=None):
        from . import changelog
        return changelog.count(self, flt)

    def change_users(self):
        from . import changelog
        return changelog.users(self)

    def recent_changes(self, limit=8):
        """لودجت «آخر التعديلات» بالرئيسية: [{id, ts, usr, pc, entity, type, emp_id, emp_name, emp_code, field, old, new, reason, undo_of}]
        الأحدث أولاً. القيم مفكوكة: اخفِ الرواتب/الحساسة حسب صلاحية المستخدم بـ changelog.masker."""
        from . import changelog
        return changelog.recent(self, limit)

    def undo_change(self, cid, by="", can=None):
        from . import changelog
        return changelog.undo(self, cid, by, can)

    def change_verify(self, limit=20000):
        from . import changelog
        return changelog.verify(self, limit)

    @staticmethod
    def _punch_text(ts, punch):
        from . import punchkinds as PK
        nm = next((n for v, n, _ in PK.STATES if v == int(punch or 0)), "")
        return ("%s · %s" % (str(ts)[:16], nm)).strip(" ·")

    def _punch_scope(self, code):
        """مراجعة أمنية 100.41.0: مستخدم مقيّد بأقسام ما بيعدّل/بيحذف بصمة موظف من قسم تاني (ولا بصمة بلا موظف)."""
        if not self.scope:
            return
        e = self.db.one("SELECT dept_id FROM employees WHERE code=?", (str(code),))
        if not e or e["dept_id"] not in self.scope:
            raise ValueError("البصمة لموظف خارج أقسامك")

    def _punch_emp(self, code):
        r = self.db.one("SELECT id FROM employees WHERE code=?", (str(code),))
        return r["id"] if r else 0

    def edit_punch(self, pid, new_ts, new_punch=None, reason="", by="", undo_of=0):
        """تعديل وقت/نوع بصمة — السبب إجباري، والشهر لازم يكون مفتوح (القديم والجديد)."""
        from datetime import datetime
        reason = str(reason or "").strip()
        if not reason:
            raise ValueError("اكتب سبب التعديل: إجباري")
        p = self.db.one("SELECT * FROM punches WHERE id=?", (int(pid),))
        if not p:
            raise ValueError("البصمة غير موجودة")
        self._punch_scope(p["code"])
        try:
            new_ts = datetime.strptime(str(new_ts).strip()[:19], "%Y-%m-%d %H:%M:%S" if len(str(new_ts).strip()) > 16 else "%Y-%m-%d %H:%M").strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ValueError("وقت البصمة غير صالح")
        new_punch = int(p["punch"] or 0) if new_punch is None else int(new_punch)
        if new_ts == str(p["ts"])[:19] and new_punch == int(p["punch"] or 0):
            raise ValueError("لا يوجد تغيير")
        for m in sorted({str(p["ts"])[:7], new_ts[:7]}):
            self.guard_open_month(m, "تعديل بصمة")
        if self.db.one("SELECT id FROM punches WHERE device_id=? AND code=? AND ts=? AND id<>?", (p["device_id"], p["code"], new_ts, p["id"])):
            raise ValueError("في بصمة لنفس الموظف بنفس الوقت")
        self.db.x("UPDATE punches SET ts=?, punch=? WHERE id=?", (new_ts, new_punch, p["id"]))
        what = "تعديل بصمة" if not undo_of else "تراجع: تعديل بصمة"
        return self.log_change(by, "punch", p["id"], self._punch_emp(p["code"]), what, self._punch_text(p["ts"], p["punch"]), self._punch_text(new_ts, new_punch),
                               reason, None if undo_of else {"op": "punch_edit", "id": p["id"], "ts": str(p["ts"])[:19], "punch": int(p["punch"] or 0)}, undo_of)

    def delete_punch(self, pid, reason="", by="", undo_of=0):
        """حذف بصمة — السبب إجباري. البصمة كاملة بتنحفظ (مشفّرة) بالسجل حتى «تراجع» يرجّعها."""
        reason = str(reason or "").strip()
        if not reason:
            raise ValueError("اكتب سبب الحذف: إجباري")
        p = self.db.one("SELECT * FROM punches WHERE id=?", (int(pid),))
        if not p:
            raise ValueError("البصمة غير موجودة")
        self._punch_scope(p["code"])
        self.guard_open_month(str(p["ts"])[:7], "حذف بصمة")
        self.db.x("DELETE FROM punches WHERE id=?", (p["id"],))
        row = {k: p.get(k) for k in ("device_id", "code", "ts", "status", "punch", "source")}
        return self.log_change(by, "punch", p["id"], self._punch_emp(p["code"]), "حذف بصمة" if not undo_of else "تراجع: حذف بصمة",
                               self._punch_text(p["ts"], p["punch"]), "", reason, None if undo_of else {"op": "punch_del", "row": row}, undo_of)

    def restore_punch(self, row, reason="", by="", undo_of=0):
        """يرجّع بصمة محذوفة (تراجع عن الحذف)."""
        row = {k: row.get(k) for k in ("device_id", "code", "ts", "status", "punch", "source")}
        self._punch_scope(row["code"])
        self.guard_open_month(str(row["ts"])[:7], "استرجاع بصمة")
        if self.db.one("SELECT id FROM punches WHERE device_id=? AND code=? AND ts=?", (row["device_id"], row["code"], row["ts"])):
            raise ValueError("البصمة موجودة أصلاً")
        pid = self.db.insert("punches", {k: (v if v is not None else 0) for k, v in row.items()})
        return self.log_change(by, "punch", pid, self._punch_emp(row["code"]), "تراجع: حذف بصمة", "", self._punch_text(row["ts"], row["punch"]), reason, None, undo_of)

    def audit_verify(self, limit=5000):
        """100.30.1: فحص سلسلة سجل التدقيق المفتاحية (انظر auditchain.verify)."""
        from . import auditchain
        return auditchain.verify(self.db, limit=limit)

    def audit_page(self, offset=0, n=300):
        """100.30.1: صفحة من سجل التدقيق (الأحدث أولاً) — لا يُحمَّل السجل كاملاً أبداً."""
        n, offset = max(1, min(int(n), 5000)), max(0, int(offset))
        if self.db.kind == "mssql":
            return self.db.q("SELECT ts,usr,what FROM audit ORDER BY id DESC OFFSET %d ROWS FETCH NEXT %d ROWS ONLY" % (offset, n))
        return self.db.q("SELECT ts,usr,what FROM audit ORDER BY id DESC LIMIT %d OFFSET %d" % (n, offset))

    def audit_list(self, n=300):
        # 100.29.2: الحدّ داخل الاستعلام — كان يجلب سجل التدقيق كاملاً (مئات الآلاف من الصفوف عبر الشبكة) ليعرض أحدث 300
        n = int(n)
        if n == 0:
            return []
        if n < 0:                                    # 100.30.1: لا تحميل كامل للسجل (كان n<0 يجلب كل الصفوف)
            n = 300
        top, limit = ("TOP %d " % n, "") if self.db.kind == "mssql" else ("", " LIMIT %d" % n)
        return self.db.q("SELECT %sts,usr,what FROM audit ORDER BY id DESC%s" % (top, limit))
