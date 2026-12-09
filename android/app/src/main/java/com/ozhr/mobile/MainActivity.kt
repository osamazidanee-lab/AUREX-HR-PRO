package com.ozhr.mobile

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Calendar

class MainActivity : AppCompatActivity() {
    private lateinit var store: Store
    private lateinit var content: LinearLayout
    private lateinit var titleBox: LinearLayout
    private lateinit var navItems: List<LinearLayout>
    private var tab = 0
    private var gen = 0
    private var filter = "all"
    private var month = Calendar.getInstance().let { "%04d-%02d".format(it.get(Calendar.YEAR), it.get(Calendar.MONTH) + 1) }
    private val names = listOf("الرئيسية", "الموظفون", "الطلبات", "التقارير", "الإعدادات")
    private val subs = listOf("من حضر ومن غاب الآن", "ابحث وافتح بطاقة أي موظف", "إجازات ومشاوير تنتظر موافقتك", "الرواتب والحضور لكل شهر", "الأمان والربط والتحديث")
    private val icons = listOf(R.drawable.ic_home, R.drawable.ic_users, R.drawable.ic_inbox, R.drawable.ic_chart, R.drawable.ic_gear)

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); secureWindow(); store = Store(this)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        titleBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(4), 0, dp(24)) }
        val scroll = ScrollView(this).apply { addView(content); isFillViewport = true; layoutParams = LinearLayout.LayoutParams(-1, 0, 1f) }
        val nav = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; background = solid(C.CARD, 30); elevation = dp(8).toFloat(); setPadding(dp(6), dp(6), dp(6), dp(6))
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(14), dp(4), dp(14), dp(14)) }
        }
        navItems = names.mapIndexed { i, n ->
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(0, dp(8), 0, dp(6)); layoutParams = LinearLayout.LayoutParams(0, -2, 1f)
                addView(icon(icons[i], C.MUTED, 22).apply { layoutParams = LinearLayout.LayoutParams(dp(56), dp(30)); setPadding(0, dp(4), 0, dp(4)) }); addView(text(n, 11f, C.MUTED, true).apply { gravity = Gravity.CENTER })
                setOnClickListener { select(i) }
            }
        }
        navItems.forEach { nav.addView(it) }
        root.addAll(titleBox, scroll, nav)
        setContentView(glassRoot(root))
    }

    private fun showHeader(i: Int) {
        titleBox.removeAllViews()
        titleBox.addView(topBar(names[i], subs[i], showBack = i != 0, onBack = { select(0) }, onMenu = { select(4) }))
    }

    override fun onStart() {
        super.onStart()
        if (Session.unlocked && Session.bgAt > 0 && System.currentTimeMillis() - Session.bgAt > Session.AUTO_LOCK_MS) Session.unlocked = false
    }

    override fun onStop() { super.onStop(); if (Session.unlocked) Session.bgAt = System.currentTimeMillis() }

    override fun onResume() { super.onResume(); gate() }

    private fun gate() {
        Guard.check(this)?.let { m ->
            AlertDialog.Builder(this).setTitle("لا يمكن تشغيل التطبيق").setMessage(m).setCancelable(false).setPositiveButton("إغلاق") { _, _ -> finishAffinity() }.show(); return
        }
        if (!store.paired) { startActivity(Intent(this, PairActivity::class.java)); return }
        if (!store.hasPin || !Session.unlocked) { Session.bgAt = 0; startActivity(Intent(this, LockActivity::class.java)); return }
        Session.bgAt = 0
        if (Build.VERSION.SDK_INT >= 33 && !Notifier.allowed(this) && Notifier.enabled(store) && !asked) {
            asked = true; requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 7)
        }
        Notifier.start(this)
        select(tab)
    }

    private var asked = false
    override fun onRequestPermissionsResult(r: Int, p: Array<out String>, g: IntArray) { super.onRequestPermissionsResult(r, p, g); Notifier.start(this) }

    private fun select(i: Int) {
        tab = i; gen++
        navItems.forEachIndexed { k, v ->
            val on = k == i; val col = if (on) C.LIME else C.MUTED
            v.getChildAt(0).background = if (on) grad(C.NAVY, C.NAVY2, 15) else null
            (v.getChildAt(0) as android.widget.ImageView).setColorFilter(if (on) C.WHITE else C.MUTED); (v.getChildAt(1) as TextView).setTextColor(col)
        }
        showHeader(i); content.removeAllViews()
        when (i) { 0 -> home(); 1 -> employees(); 2 -> requests(); 3 -> reports(); else -> settings() }
    }

    private fun load(path: String, render: (String) -> Unit) {
        val my = gen; content.removeAllViews()
        content.addView(card().apply { addView(text("جاري تحميل البيانات من الكمبيوتر...", 14f, C.MUTED, true)) })
        val api = Api.from(store) ?: return
        Thread {
            try {
                val s = api.json("GET", path)
                runOnUiThread { if (my == gen) { content.removeAllViews(); render(s) } }
            } catch (e: Exception) {
                runOnUiThread {
                    if (my == gen) {
                        content.removeAllViews()
                        content.addView(card().apply {
                            addView(row(icon(R.drawable.ic_cross, C.RED, 24), text("  تعذّر الاتصال بالكمبيوتر", 15f, C.RED, true)))
                            addView(text(e.message ?: "", 13f, C.MUTED).apply { setPadding(0, dp(6), 0, 0) })
                            addView(text("تأكد أن برنامج AUREX HR PRO مفتوح على الكمبيوتر وأن «ربط الجوال» مفعّل.", 12f, C.MUTED))
                        })
                        content.addView(button("إعادة المحاولة") { select(tab) })
                    }
                }
            }
        }.start()
    }

    /** مربّع رقم ملوّن بتدرّج، والنص أبيض. */
    private fun stat(label: String, hint: String, value: Int, from: Long, to: Long, ic: Int): LinearLayout = card().apply {
        layoutParams = LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(5), dp(6), dp(5), dp(6)) }
        val c = from.toInt(); val pastel = android.graphics.Color.rgb(255 - (255 - android.graphics.Color.red(c)) * 15 / 100, 255 - (255 - android.graphics.Color.green(c)) * 15 / 100, 255 - (255 - android.graphics.Color.blue(c)) * 15 / 100)
        background = solid(if (C.night) C.CARD else pastel, 24); setPadding(dp(12), dp(14), dp(12), dp(14))
        addView(badge(ic, C.WHITE, c, 38))
        addView(text(value.toString(), 34f, c, true).apply { setPadding(0, dp(6), 0, 0) })
        addView(text(label, 13f, C.INK, true)); addView(text(hint, 11f, C.MUTED))
    }

    private fun home() = load("/api/v1/now") { s ->
        val j = JSONObject(s)
        val inside = j.optInt("inside")
        val total = inside + j.optInt("left") + j.optInt("absent")
        content.addView(LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; background = solid(C.CARD, 28); elevation = dp(4).toFloat(); setPadding(dp(18), dp(20), dp(18), dp(20))
            layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(8), dp(16), dp(4)) }
            addView(android.widget.FrameLayout(context).apply {
                layoutParams = LinearLayout.LayoutParams(dp(104), dp(104))
                addView(RingView(context, if (total > 0) 100 * inside / total else 0, C.EDGE, C.NAVY), android.widget.FrameLayout.LayoutParams(-1, -1))
                addView(text(inside.toString(), 28f, C.INK, true), android.widget.FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
            })
            addView(LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL; setPadding(dp(16), 0, dp(16), 0)
                addView(text("موجودون الآن", 18f, C.INK, true))
                addView(text("من $total بين حاضر ومنصرف وغائب", 12.5f, C.MUTED))
                addView(text("آخر تحديث ${j.optString("time")} — ${j.optString("date")}", 11.5f, C.MUTED))
            })
        })
        content.addView(LinearLayout(this).apply { setPadding(dp(10), 0, dp(10), 0)
            addAll(stat("غائبون", "لم يبصموا", j.optInt("absent"), 0xFFF0475F, 0xFFF0475F, R.drawable.ic_cross), stat("متأخرون", "بعد المهلة", j.optInt("late"), 0xFFF29A1F, 0xFFF29A1F, R.drawable.ic_clock), stat("انصرفوا", "أنهوا الدوام", j.optInt("left"), 0xFF1C9BD6, 0xFF1C9BD6, R.drawable.ic_exit)) })
        listBlock("الغائبون اليوم", "لم تُسجَّل لهم بصمة", j.optJSONArray("absent_list"), R.drawable.ic_cross, C.RED) { o -> o.optString("name") to "رقم ${o.optString("code")}" }
        listBlock("المتأخرون", "بصموا بعد وقت الدوام", j.optJSONArray("late_list"), R.drawable.ic_clock, C.AMBER) { o -> o.optString("name") to "بصم ${o.optString("first")} — تأخير ${o.optInt("late")} دقيقة" }
        if (j.optInt("absent") == 0 && j.optInt("late") == 0) content.addView(empty(R.drawable.ic_check, "كل شيء على ما يرام", "لا غياب ولا تأخير حتى الآن"))
        checkUpdate()
    }

    private fun listBlock(title: String, hint: String, a: JSONArray?, ic: Int, col: Int, f: (JSONObject) -> Pair<String, String>) {
        if (a == null || a.length() == 0) return
        content.addView(section(title, hint))
        for (i in 0 until a.length()) { val (n, d) = f(a.getJSONObject(i)); content.addView(card().apply { addView(row(badge(ic, col, if (col == C.RED) C.RED_BG else C.AMBER_BG), LinearLayout(context).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(12), 0); addView(text(n, 14.5f, C.INK, true)); addView(text(d, 12f, C.MUTED)) })) }) }
    }

    private fun employees() = load("/api/v1/employees") { s ->
        val a = JSONArray(s); val list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val q = input("🔍  ابحث بالاسم أو الرقم"); val chips = LinearLayout(this).apply { setPadding(dp(12), 0, dp(12), 0) }
        var qtext = ""
        fun label(st: String) = when (st) { "in" -> Triple("موجود", C.GREEN, C.GREEN_BG); "late" -> Triple("متأخر", C.AMBER, C.AMBER_BG)
            "absent" -> Triple("غائب", C.RED, C.RED_BG); "left" -> Triple("انصرف", C.LAVENDER, C.LAV_BG); else -> Triple("لا حركة", C.MUTED, 0x1FFFFFFF.toInt()) }
        fun fill() {
            list.removeAllViews(); var n = 0
            for (i in 0 until a.length()) {
                val o = a.getJSONObject(i); val st = o.optString("state")
                if (filter == "present" && st != "in" && st != "late" && st != "left") continue
                if (filter == "absent" && st != "absent") continue
                if (filter == "late" && st != "late") continue
                if (qtext.isNotEmpty() && !(o.optString("name").contains(qtext) || o.optString("code").contains(qtext))) continue
                n++; val (lab, col, bgc) = label(st)
                list.addView(card().apply {
                    addView(row(logoLetter(o.optString("name")), LinearLayout(context).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(8), 0); layoutParams = LinearLayout.LayoutParams(0, -2, 1f)
                        addView(text(o.optString("name"), 14.5f, C.INK, true)); addView(text("رقم ${o.optString("code")} · ${o.optString("job")}".trim(' ', '·'), 12f, C.MUTED)) }, chip(lab, col, bgc)))
                    setOnClickListener { employeeCard(o.getInt("id")) }
                })
            }
            if (n == 0) list.addView(empty(R.drawable.ic_users, "لا نتائج", "غيّر البحث أو التصفية"))
        }
        fun chipsRow() {
            chips.removeAllViews()
            listOf("all" to "الكل", "present" to "حضروا", "absent" to "غائبون", "late" to "متأخرون").forEach { (k, t) -> chips.addView(filterChip(t, filter == k) { filter = k; chipsRow(); fill() }) }
        }
        q.addTextChangedListener(object : android.text.TextWatcher {
            override fun afterTextChanged(e: android.text.Editable?) { qtext = e.toString().trim(); fill() }
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        content.addAll(q, chips, list); chipsRow(); fill()
    }

    private fun logoLetter(n: String, size: Int = 46, textSize: Float = 18f): TextView = text(n.take(1), textSize, C.WHITE, true).apply {
        val tones = listOf(0xFF6D28D9 to 0xFF9333EA, 0xFF0369A1 to 0xFF1D4ED8, 0xFF047857 to 0xFF0F766E, 0xFFC2410C to 0xFFB45309, 0xFFBE185D to 0xFFBE123C)
        val (a, b) = tones[Math.floorMod(n.hashCode(), tones.size)]
        gravity = Gravity.CENTER; background = grad(a.toInt(), b.toInt(), size / 2); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
    }

    /** بطاقة الموظف بأسلوب شاشة "Deposit" بالصورة المرجعية: صورة رمزية مركزية كبيرة، ثم زرّان لونيّان
     * للتنقل بين الأشهر، وأخيراً قائمة "حركات" الحضور والسلف بنفس شكل قائمة Transactions. */
    private fun employeeCard(id: Int) {
        gen++
        load("/api/v1/employees/$id?month=$month") { s ->
            val j = JSONObject(s)
            content.addView(button("→  رجوع إلى الموظفين", 1) { select(1) })
            content.addView(LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(0, dp(10), 0, dp(6))
                addView(logoLetter(j.optString("name"), 76, 28f))
                addView(text(j.optString("name"), 19f, C.INK, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(10), 0, 0) })
                addView(text("رقم ${j.optString("code")} · شهر ${j.optString("month")}", 12.5f, C.MUTED).apply { gravity = Gravity.CENTER })
            })
            content.addView(row(
                button("‹  الشهر السابق", 4) { shiftMonth(-1); employeeCard(id) }.apply { layoutParams = LinearLayout.LayoutParams(0, dp(48), 1f).apply { setMargins(dp(10), dp(6), dp(6), dp(6)) } },
                button("الشهر التالي  ›", 0) { shiftMonth(1); employeeCard(id) }.apply { layoutParams = LinearLayout.LayoutParams(0, dp(48), 1f).apply { setMargins(dp(6), dp(6), dp(10), dp(6)) } }))
            content.addView(section("الحضور هذا الشهر", "أيام الدوام والغياب والتأخر"))
            fun line(ic: Int, k: String, v: String) = content.addView(card().apply { addView(row(icon(ic, C.LAVENDER, 18), text("  $k", 14f, C.MUTED), spacer(), text(v, 14.5f, C.INK, true))) })
            line(R.drawable.ic_check, "أيام الدوام", "${j.optInt("days_worked")} من ${j.optInt("work_days")}"); line(R.drawable.ic_cross, "أيام الغياب", j.optInt("absent").toString())
            line(R.drawable.ic_clock, "أيام التأخر", j.optInt("late_days").toString()); line(R.drawable.ic_exit, "أيام الإجازة", j.optInt("leave_days").toString())
            line(R.drawable.ic_clock, "ساعات العمل", j.optDouble("hours").toString()); line(R.drawable.ic_clock, "الإضافي (ساعة)", j.optDouble("ot_hours").toString())
            content.addView(section("السلف والرواتب", "مبالغ هذا الشهر"))
            line(R.drawable.ic_link, "سلف جديدة", "${j.optInt("loans_new_count")} بقيمة ${j.optDouble("loans_new_amount")}")
            line(R.drawable.ic_link, "قسط الشهر", j.optDouble("loan_installment").toString()); line(R.drawable.ic_link, "المتبقي من السلف", j.optDouble("loan_remaining").toString())
            content.addView(card().apply { background = gradient(22); addView(row(text("صافي الراتب", 14.5f, C.DARKTXT, true), spacer(), text(j.optDouble("net").toString(), 28f, C.DARKTXT, true))) })
        }
    }

    private fun requests() = load("/api/v1/requests") { s ->
        val a = JSONArray(s)
        errands(a.length() == 0)
        if (a.length() > 0) content.addView(section("${a.length()} طلب إجازة بانتظار قرارك", "اضغط موافقة أو رفض — يُحدَّث الكمبيوتر فوراً"))
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i); val id = o.getInt("id")
            content.addView(card().apply {
                addView(row(icon(R.drawable.ic_exit, C.LAVENDER, 22), text("  إجازة ${o.optString("kind")}", 15.5f, C.INK, true), spacer(), chip("بانتظار", C.AMBER, C.AMBER_BG)))
                addView(text(o.optString("emp"), 14.5f, C.INK, true).apply { setPadding(0, dp(8), 0, 0) })
                addView(text("من ${o.optString("start")} إلى ${o.optString("end")} (${o.optInt("days")} يوم)", 13f, C.MUTED))
                if (o.optString("note").isNotEmpty()) addView(text("ملاحظة: " + o.optString("note"), 12.5f, C.MUTED))
                addView(row(button("✓  موافقة", 3) { decide(id, "approve") }.apply { layoutParams = LinearLayout.LayoutParams(0, dp(46), 1f).apply { setMargins(dp(4), dp(8), dp(4), dp(8)) } },
                    button("✕  رفض", 2) { decide(id, "reject") }.apply { layoutParams = LinearLayout.LayoutParams(0, dp(46), 1f).apply { setMargins(dp(4), dp(8), dp(4), dp(8)) } }))
            })
        }
    }

    private fun decide(id: Int, act: String, what: String = "requests") {
        val api = Api.from(store) ?: return
        Thread {
            try { api.json("POST", "/api/v1/$what/$id", JSONObject().put("action", act)); runOnUiThread { select(2) } }
            catch (e: Exception) { runOnUiThread { Toast.makeText(this, e.message ?: "فشل", Toast.LENGTH_LONG).show() } }
        }.start()
    }

    /** أذونات المشاوير أعلى تبويب الطلبات: المعلّقة بزرّي موافقة/رفض، ثم من هم في مشوار الآن. */
    private fun errands(noLeaves: Boolean) {
        val my = gen; val api = Api.from(store) ?: return
        Thread {
            val j = try { JSONObject(api.json("GET", "/api/v1/errands")) } catch (e: Exception) { null }
            runOnUiThread {
                if (my != gen) return@runOnUiThread
                val pending = j?.optJSONArray("pending") ?: JSONArray()
                val out = j?.optJSONArray("out") ?: JSONArray()
                var at = 0
                if (j == null) content.addView(card().apply { addView(text("تعذّر تحميل المشاوير — حدّث برنامج الكمبيوتر أو أعد المحاولة", 13f, C.MUTED)) }, at++)
                if (pending.length() > 0) content.addView(section("${pending.length()} إذن مشوار بانتظار قرارك"), at++)
                for (i in 0 until pending.length()) {
                    val o = pending.getJSONObject(i); val id = o.getInt("id")
                    content.addView(card().apply {
                        addView(row(icon(R.drawable.ic_exit, C.LAVENDER, 22), text("  ${o.optString("kind_label")}", 15.5f, C.INK, true), spacer(), chip("بانتظار", C.AMBER, C.AMBER_BG)))
                        addView(text(o.optString("emp"), 14.5f, C.INK, true).apply { setPadding(0, dp(8), 0, 0) })
                        addView(text("إلى ${o.optString("place")} · الرجوع المتوقع ${o.optString("expected")}", 13f, C.MUTED))
                        if (o.optString("note").isNotEmpty()) addView(text("السبب: " + o.optString("note"), 12.5f, C.MUTED))
                        addView(row(button("✓  موافقة", 3) { decide(id, "approve", "errands") }.apply { layoutParams = LinearLayout.LayoutParams(0, dp(46), 1f).apply { setMargins(dp(4), dp(8), dp(4), dp(8)) } },
                            button("✕  رفض", 2) { decide(id, "reject", "errands") }.apply { layoutParams = LinearLayout.LayoutParams(0, dp(46), 1f).apply { setMargins(dp(4), dp(8), dp(4), dp(8)) } }))
                    }, at++)
                }
                if (out.length() > 0) content.addView(section("في مشوار الآن"), at++)
                for (i in 0 until out.length()) {
                    val o = out.getJSONObject(i)
                    content.addView(card().apply {
                        addView(text(o.optString("emp"), 14.5f, C.INK, true))
                        addView(text("${o.optString("kind_label")} إلى ${o.optString("place")} · خرج ${o.optString("out")} · المتوقع ${o.optString("expected")}", 12.5f, C.MUTED))
                    }, at++)
                }
                if (noLeaves && j != null && pending.length() == 0 && out.length() == 0)
                    content.addView(empty(R.drawable.ic_inbox, "لا توجد طلبات", "طلبات الإجازة وأذونات المشاوير تظهر هنا"))
            }
        }.start()
    }

    /** ينقل `month` شهراً للأمام أو الخلف فقط (بلا تنقّل بين التبويبات) — تستعمله شاشتا التقارير وبطاقة الموظف. */
    private fun shiftMonth(d: Int) {
        val c = Calendar.getInstance().apply { set(month.substring(0, 4).toInt(), month.substring(5).toInt() - 1, 1); add(Calendar.MONTH, d) }
        month = "%04d-%02d".format(c.get(Calendar.YEAR), c.get(Calendar.MONTH) + 1)
    }

    private fun shift(d: Int) { shiftMonth(d); select(3) }

    private fun reports() = load("/api/v1/reports/monthly?month=$month") { s ->
        val j = JSONObject(s)
        content.addView(card().apply { addView(row(
            text("‹ السابق", 14f, C.LIME, true).apply { setPadding(dp(8), dp(8), dp(8), dp(8)); setOnClickListener { shift(-1) } }, spacer(),
            text(month, 19f, C.INK, true), spacer(),
            text("التالي ›", 14f, C.LIME, true).apply { setPadding(dp(8), dp(8), dp(8), dp(8)); setOnClickListener { shift(1) } })) })
        val e = j.optJSONArray("employees") ?: JSONArray()
        var days = 0; var absent = 0
        for (i in 0 until e.length()) { val o = e.getJSONObject(i); days += o.optInt("days"); absent += o.optInt("absent") }
        val pct = if (days + absent > 0) (100.0 * days / (days + absent)).toInt() else 0
        // بطاقة الدونات: نسبة الحضور الشهرية، بنفس أسلوب بطاقة "Monthly Limit" بالصورة المرجعية
        content.addView(ringCard("نسبة الحضور الشهرية", pct, "$days يوم دوام مقابل $absent يوم غياب لكل الموظفين"))
        content.addView(LinearLayout(this).apply { setPadding(dp(10), 0, dp(10), 0); isBaselineAligned = false
            addAll(LinearLayout(this@MainActivity).apply {
                orientation = LinearLayout.VERTICAL; background = grad(0xFF047857.toInt(), 0xFF0F766E.toInt()); setPadding(dp(16), dp(14), dp(16), dp(14))
                layoutParams = LinearLayout.LayoutParams(0, -1, 1f).apply { setMargins(dp(5), dp(6), dp(5), dp(6)) }
                addView(row(icon(R.drawable.ic_chart, C.WHITE, 22), text("  صافي الرواتب", 13.5f, C.WHITE, true)))
                addView(text(j.optDouble("total_net").toString(), 24f, C.WHITE, true).apply { setPadding(0, dp(4), 0, 0) })
                addView(text("إجمالي هذا الشهر", 11.5f, C.WHITE))
            }, stat("الموظفون", "لهم كشف هذا الشهر", e.length(), 0xFF4F7CFF, 0xFF4F7CFF, R.drawable.ic_users)) })
        content.addView(section("كشف الرواتب", "صافي كل موظف بعد الخصومات والأقساط"))
        val p = j.optJSONArray("payroll") ?: JSONArray()
        if (p.length() == 0) content.addView(empty(R.drawable.ic_chart, "لا بيانات لهذا الشهر", "جرّب شهراً آخر"))
        for (i in 0 until p.length()) { val o = p.getJSONObject(i); content.addView(card().apply { addView(row(text(o.optString("name"), 14.5f, C.INK, true), spacer(), text(o.optDouble("net").toString(), 15f, C.GREEN, true))) }) }
        content.addView(section("ملخص الحضور", "أيام الدوام والغياب والتأخير والإضافي"))
        for (i in 0 until e.length()) { val o = e.getJSONObject(i); content.addView(card().apply { addView(text(o.optString("name"), 14.5f, C.INK, true)); addView(text("دوام ${o.optInt("days")} · غياب ${o.optInt("absent")} · تأخير ${o.optInt("late_min")} د · إضافي ${o.optDouble("ot")} س", 12.5f, C.MUTED)) }) }
    }

    private fun settings() {
        content.addView(card().apply {
            addView(row(icon(R.drawable.ic_link, C.GREEN, 22), text("  متصل بالكمبيوتر", 15f, C.INK, true)))
            addView(text("${store.get("host")}:${store.get("port")}" + (store.get("xhost")?.takeIf { it.isNotEmpty() }?.let { " · خارجي: $it" } ?: ""), 12.5f, C.MUTED).apply { textDirection = View.TEXT_DIRECTION_LTR; setPadding(0, dp(4), 0, 0) })
            addView(text("نسخة التطبيق ${BuildConfig.VERSION_NAME}", 12.5f, C.MUTED))
        })
        content.addView(section("الأمان", "كلمة السر والبصمة وقفل التطبيق"))
        content.addView(button(if (store.biometric) "إيقاف الفتح بالبصمة" else "تفعيل الفتح بالبصمة", 1) { store.put("bio", if (store.biometric) "0" else "1"); select(4) })
        content.addView(button("تغيير كلمة السر", 1) { changePin() })
        content.addView(button("🔒  قفل التطبيق الآن") { Session.unlocked = false; gate() })
        content.addView(section("الإشعارات الصوتية", "تنبيه بصوت عند تأخر موظف أو وصول طلب جديد"))
        content.addView(button(if (Notifier.enabled(store)) "🔔  الإشعارات مفعّلة — اضغط للإيقاف" else "🔕  الإشعارات متوقفة — اضغط للتفعيل", 1) {
            if (Notifier.enabled(store)) { store.put("notify", "0"); Notifier.stop(this) } else { store.put("notify", "1"); asked = false; gate(); Notifier.start(this) }
            select(4)
        })
        content.addView(button("🔊  تجربة صوت الإشعار", 1) {
            if (!Notifier.allowed(this)) Toast.makeText(this, "اسمح بالإشعارات من إعدادات الجوال للتطبيق", Toast.LENGTH_LONG).show()
            else Notifier.alert(this, 102, "تجربة الإشعار", "إذا سمعت الصوت فالتنبيهات تعمل")
        })
        content.addView(section("تفصيل الإشعارات", "لكل نوع تنبيه صوته وأهميته الخاصة من إعدادات النظام"))
        content.addView(button("إعدادات إشعارات طلبات الإجازة", 1) { openChannelSettings(Notifier.REQUESTS) })
        content.addView(button("إعدادات إشعارات الحضور والانصراف", 1) { openChannelSettings(Notifier.ATTENDANCE) })
        content.addView(text("ملاحظة: لا تُغلق التطبيق من قائمة التطبيقات الأخيرة، وفي بعض الأجهزة (شاومي/سامسونج/هواوي) اسمح للتطبيق بالعمل في الخلفية وبدون توفير البطارية.", 12f, C.MUTED))
        content.addView(section("البطارية", "استثناء التطبيق من توفير الطاقة يمنع إغلاق المراقبة والتنبيهات بالخلفية"))
        if (Notifier.batteryUnrestricted(this)) content.addView(row(icon(R.drawable.ic_check, C.GREEN, 20), text("  التطبيق مستثنى من توفير الطاقة", 13.5f, C.GREEN, true)).apply { setPadding(dp(16), dp(4), dp(16), dp(8)) })
        else content.addView(button("استثناء التطبيق من توفير الطاقة", 1) {
            try { startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName"))) }
            catch (e: Exception) { startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)) }
        })
        content.addView(section("التحديث", "يُحمَّل من الكمبيوتر مباشرة"))
        content.addView(button("فحص التحديثات", 1) { checkUpdate(true) })
        content.addView(section("إلغاء الربط", "يمسح بيانات الربط من هذا الجوال فقط"))
        content.addView(button("إلغاء الربط ومسح البيانات", 2) {
            AlertDialog.Builder(this).setTitle("إلغاء الربط").setMessage("سيُمسح الربط من هذا الجوال ويلزم ربطه من جديد. متابعة؟")
                .setPositiveButton("نعم") { _, _ -> Notifier.stop(this); store.wipe(); Session.unlocked = false; gate() }.setNegativeButton("لا", null).show()
        })
    }

    /** يفتح شاشة إعدادات قناة إشعار محدّدة بنظام أندرويد (الصوت/الاهتزاز/الأهمية لكل نوع تنبيه لوحده). */
    private fun openChannelSettings(channel: String) {
        Notifier.channels(this)
        try { startActivity(Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_CHANNEL_ID, channel).putExtra(Settings.EXTRA_APP_PACKAGE, packageName)) }
        catch (e: Exception) { startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName)) }
    }

    private fun changePin() {
        val old = EditText(this).apply { hint = "كلمة السر الحالية"; inputType = 129 }
        val nw = EditText(this).apply { hint = "كلمة السر الجديدة (6 أحرف+)"; inputType = 129 }
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(8), dp(20), 0); addAll(old, nw) }
        AlertDialog.Builder(this).setTitle("تغيير كلمة السر").setView(box).setPositiveButton("حفظ") { _, _ ->
            if (!store.checkPin(old.text.toString())) Toast.makeText(this, "كلمة السر الحالية خاطئة", Toast.LENGTH_LONG).show()
            else if (nw.text.length < 6) Toast.makeText(this, "كلمة السر قصيرة", Toast.LENGTH_LONG).show()
            else { store.savePin(nw.text.toString()); Toast.makeText(this, "تم التغيير", Toast.LENGTH_SHORT).show() }
        }.setNegativeButton("إلغاء", null).show()
    }

    private fun newer(a: String, b: String): Boolean {
        val x = a.split(".").map { it.toIntOrNull() ?: 0 }; val y = b.split(".").map { it.toIntOrNull() ?: 0 }
        for (i in 0 until maxOf(x.size, y.size)) { val p = x.getOrElse(i) { 0 }; val q = y.getOrElse(i) { 0 }; if (p != q) return p > q }
        return false
    }

    private fun checkUpdate(manual: Boolean = false) {
        val api = Api.from(store) ?: return
        Thread {
            try {
                val j = JSONObject(api.json("GET", "/api/v1/app/version")); val v = j.optString("version"); val sha = j.optString("sha256")
                runOnUiThread {
                    if (v.isNotEmpty() && newer(v, BuildConfig.VERSION_NAME) && sha.isNotEmpty()) {
                        content.addView(card().apply {
                            addView(row(icon(R.drawable.ic_link, C.LAVENDER, 22), text("  تحديث متاح: النسخة $v", 15f, C.INK, true)))
                            addView(text("يُحمَّل من الكمبيوتر مباشرة ويُثبَّت بضغطة واحدة.", 12.5f, C.MUTED))
                            addView(button("تحديث الآن") { download(sha) })
                        })
                    } else if (manual) Toast.makeText(this, "أنت على أحدث نسخة", Toast.LENGTH_SHORT).show()
                }
            } catch (e: Exception) { if (manual) runOnUiThread { Toast.makeText(this, e.message ?: "فشل الفحص", Toast.LENGTH_LONG).show() } }
        }.start()
    }

    private fun download(sha: String) {
        val api = Api.from(store) ?: return
        Toast.makeText(this, "جاري تحميل التحديث...", Toast.LENGTH_SHORT).show()
        Thread {
            try {
                val bytes = api.call("GET", "/api/v1/app/apk")
                if (sha256Hex(bytes) != sha) throw ApiEx(0, "ملف التحديث تالف")
                val f = File(File(cacheDir, "updates").apply { mkdirs() }, "AUREX_HR_PRO.apk"); f.writeBytes(bytes)
                runOnUiThread { install(f) }
            } catch (e: Exception) { runOnUiThread { Toast.makeText(this, e.message ?: "فشل التحميل", Toast.LENGTH_LONG).show() } }
        }.start()
    }

    private fun install(f: File) {
        if (!packageManager.canRequestPackageInstalls()) {
            Toast.makeText(this, "اسمح بتثبيت التطبيقات من هذا المصدر ثم أعد الضغط على تحديث", Toast.LENGTH_LONG).show()
            startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName"))); return
        }
        val uri = FileProvider.getUriForFile(this, "$packageName.files", f)
        startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}
