package com.ozhr.checkin

import android.app.TimePickerDialog
import android.content.Intent
import android.net.ConnectivityManager
import android.net.Network
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputFilter
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.util.Calendar
import java.util.Locale

/** دوامي: دائرة دخول ودائرة خروج، خروج بإذن والعودة منه، سجل اليوم، وحساب. تعمل دون اتصال (تُحفظ وتُرسل تلقائياً). */
class MainActivity : AppCompatActivity() {
    private lateinit var store: Store
    private lateinit var content: LinearLayout
    private lateinit var msg: TextView
    private lateinit var tabs: LinearLayout
    private lateinit var root: FrameLayout
    private var tab = 0
    private var busy = false
    private var blocked = false
    private var inForm = false
    private var day: JSONObject? = null
    private var lastEs = ""
    private var net: ConnectivityManager.NetworkCallback? = null
    private val ui = Handler(Looper.getMainLooper())
    private val poll = Runnable { refreshStatus() }
    private val back = object : OnBackPressedCallback(false) { override fun handleOnBackPressed() { closeForm() } }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); secureWindow(); store = Store(this)
        val guardMsg = Guard.check(this)
        if (guardMsg != null) {
            blocked = true
            val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(90), 0, 0) }
            col.addView(text(guardMsg, 15f, C.RED, true).apply { gravity = Gravity.CENTER; setPadding(dp(24), 0, dp(24), 0) })
            setContentView(glassRoot(ScrollView(this).apply { addView(col) }))
            return
        }
        if (!store.paired) { startActivity(Intent(this, PairActivity::class.java)); finish(); return }
        onBackPressedDispatcher.addCallback(this, back)
        build()
        watchNetwork()
    }

    override fun onResume() {
        super.onResume()
        if (blocked || !::store.isInitialized) return
        if (!store.paired) { startActivity(Intent(this, PairActivity::class.java)); finish(); return }
        if (!Session.ok()) {                       // مقفل: لا يظهر شيء قبل الرمز/البصمة
            root.visibility = View.INVISIBLE
            startActivity(Intent(this, LockActivity::class.java)); return
        }
        root.visibility = View.VISIBLE
        syncThenRefresh()
    }

    override fun onPause() {
        super.onPause(); ui.removeCallbacks(poll)
        if (!blocked && ::root.isInitialized) root.visibility = View.INVISIBLE   // لا تظهر البيانات في قائمة التطبيقات الأخيرة
    }

    override fun onDestroy() {
        super.onDestroy()
        net?.let { try { (getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager).unregisterNetworkCallback(it) } catch (e: Exception) {} }
    }

    // ---------------------------------------------------------------- الهيكل
    private fun build() {
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 0, 0, dp(20)) }
        page.addView(ScrollView(this).apply { addView(content) }, LinearLayout.LayoutParams(-1, 0, 1f))
        msg = text("", 13f, C.MUTED, true).apply { gravity = Gravity.CENTER; setPadding(dp(16), dp(4), dp(16), dp(6)) }
        page.addView(msg)
        tabs = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; background = solid(C.CARD, 0); elevation = dp(8).toFloat(); setPadding(0, dp(6), 0, dp(6)) }
        page.addView(tabs, LinearLayout.LayoutParams(-1, -2))
        root = glassRoot(page)
        setContentView(root)
        drawTabs(); render()
    }

    private fun drawTabs() {
        tabs.removeAllViews()
        listOf("🏠" to "الرئيسية", "🕘" to "السجل", "👤" to "حسابي").forEachIndexed { i, (ic, nm) ->
            val v = LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(0, dp(4), 0, dp(4))
                addView(text(ic, 22f).apply { gravity = Gravity.CENTER; alpha = if (i == tab) 1f else 0.45f })
                addView(text(nm, 11f, if (i == tab) C.NAVY else C.MUTED, i == tab).apply { gravity = Gravity.CENTER })
                setOnClickListener { if (!inForm) { tab = i; drawTabs(); render() } }
            }
            tabs.addView(v, LinearLayout.LayoutParams(0, -2, 1f))
        }
    }

    private fun render() {
        content.removeAllViews()
        content.addView(header("دوامي", store.get("name") ?: ""))
        queueBanner()
        when (tab) { 0 -> day?.let { home(it) } ?: content.addView(card().apply { addView(text("جارٍ التحميل...", 14f, C.MUTED)) }); 1 -> log(); else -> account() }
    }

    private fun queueBanner() {
        val n = Outbox.size(store)
        if (n > 0) content.addView(card().apply {
            background = solid(C.RED_BG, 18)
            addView(text("📴 $n تسجيل محفوظ على الجوال دون اتصال", 14f, C.RED, true))
            addView(text("سيُرسل تلقائياً للكمبيوتر فور توفر الاتصال بالشبكة أو الإنترنت.", 12f, C.MUTED).apply { setPadding(0, dp(3), 0, 0) })
        })
    }

    // ---------------------------------------------------------------- الرئيسية
    private fun hero(title: String, sub: String, from: Long, to: Long) = card().apply {
        background = grad(from.toInt(), to.toInt(), 28); setPadding(dp(22), dp(18), dp(22), dp(18)); gravity = Gravity.CENTER
        addView(android.widget.TextClock(context).apply { format12Hour = "HH:mm"; format24Hour = "HH:mm"; textSize = 40f; setTextColor(C.WHITE); typeface = android.graphics.Typeface.DEFAULT_BOLD; gravity = Gravity.CENTER })
        addView(text(title, 19f, C.WHITE, true).apply { gravity = Gravity.CENTER })
        if (sub.isNotEmpty()) addView(text(sub, 13f, C.WHITE).apply { gravity = Gravity.CENTER; setPadding(0, dp(4), 0, 0) })
    }

    private fun circles(vararg c: CircleButton) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER; setPadding(0, dp(14), 0, dp(6))
        c.forEach { addView(it, LinearLayout.LayoutParams(-2, -2).apply { setMargins(dp(4), 0, dp(4), 0) }) }
    }

    private fun note(title: String, sub: String, color: Int = C.INK) = card().apply {
        addView(text(title, 16f, color, true))
        if (sub.isNotEmpty()) addView(text(sub, 13f, C.MUTED).apply { setPadding(0, dp(4), 0, 0) })
    }

    private fun home(s: JSONObject) {
        val state = s.optString("state").ifEmpty { when (s.optInt("count")) { 0 -> "none"; 1 -> "in"; else -> "out" } }
        val er = s.optJSONObject("errand")
        val es = er?.optString("status") ?: ""
        val info = if (er == null) "" else "${er.optString("kind_label")} — ${er.optString("place")} · الرجوع المتوقع ${er.optString("expected")}"
        val inBtn = CircleButton(this, "👆", "دخول", 0xFF16B891.toInt(), 0xFF0EA5C6.toInt()) { punch("تسجيل دخول", true) }
        val outBtn = CircleButton(this, "👋", "خروج", 0xFFF2556F.toInt(), 0xFFF97394.toInt()) { punch("تسجيل خروج", false) }
        when {
            es == "out" -> {
                content.addView(hero("أنت خارج بإذن منذ ${er!!.optString("out")}", info, 0xFFF59E0B, 0xFFF97316))
                content.addView(circles(CircleButton(this, "↩", "عودة من الإذن", 0xFF16B891.toInt(), 0xFF0EA5C6.toInt()) { confirm("العودة من الإذن") { send("/api/v1/checkin/errand/back", null, "أهلاً برجوعك ✅", queue = true) } }))
            }
            state == "none" -> {
                content.addView(hero("صباح العمل 👋", "لم تسجّل دخولك اليوم", 0xFF7A8BFF, 0xFF5B8CFF))
                outBtn.on = false
                content.addView(circles(inBtn, outBtn))
            }
            state == "in" -> {
                content.addView(hero("أنت على رأس عملك ✅", "الدخول الساعة ${s.optString("first")}", 0xFF16B891, 0xFF0EA5C6))
                inBtn.on = false
                content.addView(circles(inBtn, outBtn))
                when (es) {
                    "pending" -> {
                        content.addView(note("طلب الإذن بانتظار موافقة المدير ⏳", info))
                        content.addView(button("إلغاء الطلب", 1) { send("/api/v1/checkin/errand/cancel", null, "أُلغي الطلب") })
                        ui.postDelayed(poll, 15_000)
                    }
                    "approved" -> {
                        content.addView(note("وافق المدير على الإذن ✅", info, C.GREEN))
                        content.addView(circles(CircleButton(this, "🚪", "بدء الخروج", 0xFFF59E0B.toInt(), 0xFFF97316.toInt()) { confirm("بدء الخروج بإذن") { send("/api/v1/checkin/errand/start", null, "بدأ الخروج بإذن", queue = true) } }))
                        content.addView(button("إلغاء الإذن", 1) { send("/api/v1/checkin/errand/cancel", null, "أُلغي الإذن") })
                    }
                    else -> {
                        if (es == "rejected") content.addView(note("رُفض طلب الإذن", info, C.RED))
                        if (es == "done") content.addView(note("آخر إذن: من ${er!!.optString("out")} إلى ${er.optString("back")}", info))
                        content.addView(tile("🚪  طلب خروج بإذن", "عمل أو خاص — يوافق عليه المدير", 0xFFF59E0B, 0xFFF97316) { openForm() })
                    }
                }
            }
            else -> {
                content.addView(hero("انتهى دوامك اليوم 🌙", "الدخول ${s.optString("first")} · الخروج ${s.optString("last")}", 0xFF5B8CFF, 0xFF8B7CFF))
                if (es == "done") content.addView(note("آخر إذن: من ${er!!.optString("out")} إلى ${er.optString("back")}", info))
                inBtn.on = false; outBtn.on = false
                content.addView(circles(inBtn, outBtn))
                content.addView(text("سجّلت دخولك وخروجك اليوم — مرة واحدة فقط", 12f, C.MUTED).apply { gravity = Gravity.CENTER })
            }
        }
        if (es == "pending") ui.postDelayed(poll, 15_000)
    }

    // ---------------------------------------------------------------- السجل
    private fun log() {
        content.addView(section("سجل اليوم", "الدخول والخروج والأذونات"))
        val ev = day?.optJSONArray("events")
        if (ev == null || ev.length() == 0) { content.addView(note("لا توجد حركات اليوم", "")); return }
        for (i in 0 until ev.length()) {
            val e = ev.getJSONObject(i)
            val (ic, col) = when (e.optString("k")) { "in" -> "🟢" to C.GREEN; "out" -> "🔴" to C.RED; "errand_out" -> "🚪" to C.NAVY; else -> "↩" to C.GREEN }
            content.addView(card().apply {
                orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
                addView(text(ic, 24f).apply { setPadding(0, 0, dp(12), 0) })
                addView(LinearLayout(context).apply {
                    orientation = LinearLayout.VERTICAL
                    addView(text(e.optString("label"), 15f, col, true))
                    if (e.optBoolean("off")) addView(text("📴 سُجّل دون اتصال — يراجعه المدير", 11.5f, C.MUTED))
                }, LinearLayout.LayoutParams(0, -2, 1f))
                addView(text(e.optString("t"), 18f, C.INK, true))
            })
        }
    }

    // ---------------------------------------------------------------- حسابي
    private fun account() {
        content.addView(card().apply {
            addView(text(store.get("name") ?: "", 18f, C.INK, true))
            addView(text("هذا الجوال مرتبط بحسابك فقط", 12.5f, C.MUTED).apply { setPadding(0, dp(3), 0, 0) })
            addView(text(if (bioOk()) "🔐 الحماية: بصمتك/وجهك أو رمزك السري" else "🔐 الحماية: رمزك السري (4 أرقام)", 12.5f, C.GREEN).apply { setPadding(0, dp(8), 0, 0) })
        })
        content.addView(button("تغيير الرمز السري", 1) { Pin.clear(store); Session.lock(); startActivity(Intent(this, LockActivity::class.java)) })
        content.addView(button("إرسال المحفوظ الآن", 1) { msg.text = "جارٍ الإرسال..."; syncThenRefresh() })
        content.addView(button("إلغاء ربط هذا الجوال", 2) { unlink() })
    }

    // ---------------------------------------------------------------- نموذج الإذن
    private fun openForm() {
        inForm = true; back.isEnabled = true; msg.text = ""; ui.removeCallbacks(poll)
        content.removeAllViews()
        var kind = "work"; var expected = ""
        content.addView(header("طلب خروج بإذن", store.get("name") ?: ""))
        content.addView(section("نوع الخروج", "العمل يُحسب من الدوام، والخاص يُخصم من ساعاتك"))
        lateinit var work: Button; lateinit var priv: Button
        fun pick(k: String) {
            kind = k
            work.background = if (k == "work") solid(C.NAVY, 27) else glass(27); work.setTextColor(if (k == "work") C.WHITE else C.INK)
            priv.background = if (k == "private") solid(C.NAVY, 27) else glass(27); priv.setTextColor(if (k == "private") C.WHITE else C.INK)
        }
        work = button("مشوار عمل", 1) { pick("work") }; priv = button("مشوار خاص", 1) { pick("private") }
        content.addView(work); content.addView(priv); pick("work")
        fun field(hint: String, max: Int) = input(hint).apply { textDirection = View.TEXT_DIRECTION_RTL; filters = arrayOf(InputFilter.LengthFilter(max)) }
        val place = field("الجهة (إلى أين؟)", 100); content.addView(place)
        lateinit var time: Button
        time = button("وقت الرجوع المتوقع: اختر", 1) {
            val now = Calendar.getInstance()
            TimePickerDialog(this, { _, h, m -> expected = String.format(Locale.US, "%02d:%02d", h, m); time.text = "وقت الرجوع المتوقع: $expected" }, (now.get(Calendar.HOUR_OF_DAY) + 1) % 24, 0, true).show()
        }
        content.addView(time)
        val reason = field("السبب (اختياري)", 200); content.addView(reason)
        content.addView(button("إرسال الطلب") {
            val p = place.text.toString().trim()
            if (p.isEmpty()) msg.text = "اكتب جهة الخروج"
            else if (expected.isEmpty()) msg.text = "اختر وقت الرجوع المتوقع"
            else send("/api/v1/checkin/errand", JSONObject().put("kind", kind).put("place", p).put("expected", expected).put("note", reason.text.toString().trim()), "أُرسل الطلب للمدير")
        })
        content.addView(button("رجوع", 1) { closeForm() })
    }

    private fun closeForm() { inForm = false; back.isEnabled = false; msg.text = ""; render(); refreshStatus() }

    // ---------------------------------------------------------------- الحالة والتزامن
    private fun refreshStatus() {
        ui.removeCallbacks(poll)
        Thread {
            try {
                val api = Api.from(store) ?: return@Thread
                val s = JSONObject(api.json("POST", "/api/v1/checkin_status"))
                runOnUiThread { applyStatus(s) }
            } catch (e: Exception) {
                runOnUiThread { if (day != null && (e as? ApiEx)?.code != 0 && e is ApiEx) msg.text = e.message ?: "" else if (Outbox.size(store) > 0 || day == null) msg.text = "لا يوجد اتصال الآن — تعمل دون اتصال" ; if (day == null) { day = JSONObject().put("state", "none"); if (!inForm) render() }; ui.postDelayed(poll, 20_000) }
            }
        }.start()
    }

    private fun applyStatus(s: JSONObject) {
        val es = s.optJSONObject("errand")?.optString("status") ?: ""
        if (lastEs == "pending" && es == "approved") Sounds.approved(this)
        else if (lastEs == "pending" && es == "rejected") Sounds.alert(this)
        lastEs = es
        day = s
        if (!inForm) { render() }
    }

    /** يرسل المحفوظ دون اتصال أولاً ثم يحدّث الحالة. */
    private fun syncThenRefresh() {
        Thread {
            val r = Outbox.flush(store)
            runOnUiThread {
                if (r.sent > 0) { msg.text = "أُرسل ${r.sent} تسجيل محفوظ ✅"; Sounds.approved(this) }
                if (r.rejected.isNotEmpty()) msg.text = "رفض الكمبيوتر تسجيلاً: ${r.rejected.first()} — راجع المدير"
                if (r.left > 0) SyncWorker.schedule(this)
                refreshStatus()
            }
        }.start()
    }

    private fun watchNetwork() {
        try {
            val cm = getSystemService(CONNECTIVITY_SERVICE) as ConnectivityManager
            val cb = object : ConnectivityManager.NetworkCallback() { override fun onAvailable(n: Network) { if (Session.ok() && Outbox.size(store) > 0) runOnUiThread { syncThenRefresh() } } }
            cm.registerDefaultNetworkCallback(cb); net = cb
        } catch (e: Exception) { /* المحاولة الدورية تكفي */ }
    }

    // ---------------------------------------------------------------- التأكيد والإرسال
    private fun bioOk() = BiometricManager.from(this).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS

    /** تأكيد الهوية قبل كل تسجيل: بصمة/وجه الجهاز، وإن لم تتوفر فالرمز السري. */
    private fun confirm(title: String, then: () -> Unit) {
        if (busy) return
        if (!bioOk()) { askPin(then); return }
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(r: BiometricPrompt.AuthenticationResult) { then() }
            override fun onAuthenticationError(code: Int, m: CharSequence) { if (code != BiometricPrompt.ERROR_USER_CANCELED && code != BiometricPrompt.ERROR_NEGATIVE_BUTTON) msg.text = m.toString() }
        })
        prompt.authenticate(BiometricPrompt.PromptInfo.Builder().setTitle(title).setSubtitle("المس مستشعر البصمة أو انظر للكاميرا")
            .setNegativeButtonText("إلغاء").setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG).build())
    }

    private fun askPin(then: () -> Unit) {
        val et = input("الرمز السري (4 أرقام)", true).apply { inputType = android.text.InputType.TYPE_CLASS_NUMBER or android.text.InputType.TYPE_NUMBER_VARIATION_PASSWORD; filters = arrayOf(InputFilter.LengthFilter(Pin.LEN)) }
        AlertDialog.Builder(this).setTitle("أكّد بالرمز السري").setView(et)
            .setPositiveButton("تأكيد") { _, _ ->
                when (Pin.check(store, et.text.toString())) {
                    true -> then()
                    null -> { startActivity(Intent(this, PairActivity::class.java)); finish() }
                    false -> msg.text = if (Pin.waitMs(store) > 0) "محاولات كثيرة — انتظر قليلاً" else "رمز خاطئ"
                }
            }.setNegativeButton("إلغاء", null).show()
    }

    private fun punch(title: String, isIn: Boolean) = confirm(title) { send("/api/v1/checkin", null, if (isIn) "تم تسجيل الدخول" else "تم تسجيل الخروج", queue = true, isIn = isIn) }

    /** queue=true: عند انقطاع الاتصال يُحفظ بوقت الجوال ويُرسل لاحقاً تلقائياً. */
    private fun send(path: String, data: JSONObject?, done: String, queue: Boolean = false, isIn: Boolean = false) {
        if (busy) return
        busy = true; msg.text = "جارٍ الإرسال..."; ui.removeCallbacks(poll)
        Thread {
            try {
                val api = Api.from(store) ?: throw Exception("غير مرتبط")
                val r = JSONObject(api.json("POST", path, data))
                runOnUiThread {
                    busy = false; inForm = false; back.isEnabled = false
                    msg.text = if (r.has("time")) "$done الساعة ${r.optString("time")} ✅" else done
                    if (path == "/api/v1/checkin") (if (isIn) Sounds.punchIn(this) else Sounds.punchOut(this)) else if (path.endsWith("/back")) Sounds.punchIn(this) else if (path.endsWith("/start")) Sounds.punchOut(this)
                    applyStatus(r); if (Outbox.size(store) > 0) syncThenRefresh()
                }
            } catch (e: Exception) {
                val offline = e !is ApiEx || e.code == 0
                if (offline && queue) {
                    val t = Outbox.now(); Outbox.add(store, path, t); SyncWorker.schedule(this)
                    runOnUiThread {
                        busy = false
                        if (path == "/api/v1/checkin") (if (isIn) Sounds.punchIn(this) else Sounds.punchOut(this)) else Sounds.punchOut(this)
                        msg.text = "$done الساعة ${t.substring(11, 16)} — محفوظ على الجوال وسيُرسل تلقائياً 📴"
                        day = (day ?: JSONObject()).also { d ->
                            if (path == "/api/v1/checkin") { if (d.optString("state", "none") == "none") d.put("state", "in").put("first", t.substring(11, 16)) else d.put("state", "out").put("last", t.substring(11, 16)) }
                        }
                        render()
                    }
                } else runOnUiThread {
                    busy = false; msg.text = (e as? ApiEx)?.message ?: "تعذّر الإرسال: ${e.message}"
                    if (!inForm) refreshStatus()
                }
            }
        }.start()
    }

    private fun unlink() {
        AlertDialog.Builder(this).setTitle("إلغاء الربط").setMessage("سيتوقف هذا الجوال عن تسجيل الحضور حتى يُفعَّل من جديد برمز QR جديد من البرنامج. أي تسجيل محفوظ لم يُرسل سيضيع. متابعة؟")
            .setPositiveButton("نعم") { _, _ -> store.wipe(); startActivity(Intent(this, PairActivity::class.java)); finish() }
            .setNegativeButton("لا", null).show()
    }
}
