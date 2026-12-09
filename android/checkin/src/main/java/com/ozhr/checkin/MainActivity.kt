package com.ozhr.checkin

import android.app.TimePickerDialog
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputFilter
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.activity.OnBackPressedCallback
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.util.Calendar
import java.util.Locale

/** الشاشة الرئيسية: حضور، طلب إذن مشوار، بدء المشوار، الرجوع منه، وخروج. ما يظهر من أزرار يحدده
 * الكمبيوتر (state + errand)، وكل تسجيل يحتاج بصمة/وجه الجهاز نفسه. */
class MainActivity : AppCompatActivity() {
    private lateinit var store: Store
    private lateinit var body: LinearLayout
    private lateinit var msg: TextView
    private var busy = false
    private var blocked = false
    private var inForm = false
    private var day: JSONObject? = null
    private val timer = Handler(Looper.getMainLooper())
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
    }

    override fun onResume() {
        super.onResume()
        if (blocked || !::store.isInitialized) return
        if (!store.paired) { startActivity(Intent(this, PairActivity::class.java)); finish(); return }
        if (::msg.isInitialized) refreshStatus()
    }

    override fun onPause() { super.onPause(); timer.removeCallbacks(poll) }

    private fun build() {
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 0, 0, dp(30)) }
        col.addView(header("دوامي", store.get("name") ?: ""))
        col.addView(android.widget.TextClock(this).apply {
            format12Hour = "HH:mm"; format24Hour = "HH:mm"; textSize = 52f; setTextColor(C.INK); typeface = android.graphics.Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER; setPadding(0, dp(14), 0, dp(4))
        })
        body = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        body.addView(card().apply { addView(text("جارٍ التحميل...", 14f, C.MUTED)) })
        col.addView(body)
        msg = text("", 13f, C.MUTED, true).apply { gravity = Gravity.CENTER; setPadding(dp(20), dp(8), dp(20), 0) }
        col.addView(msg)
        col.addView(button("تحديث", 1) { msg.text = ""; refreshStatus() })
        col.addView(button("إلغاء ربط هذا الجوال", 1) { unlink() })
        setContentView(glassRoot(ScrollView(this).apply { addView(col) }))
        refreshStatus()
    }

    private fun refreshStatus() {
        timer.removeCallbacks(poll)
        Thread {
            try {
                val api = Api.from(store) ?: return@Thread
                val s = JSONObject(api.json("POST", "/api/v1/checkin_status"))
                runOnUiThread { show(s) }
            } catch (e: Exception) {
                runOnUiThread { msg.text = (e as? ApiEx)?.message ?: "تعذّر تحديث الحالة" }
            }
        }.start()
    }

    private fun note(title: String, sub: String, color: Int = C.INK) = card().apply {
        addView(text(title, 16f, color, true))
        if (sub.isNotEmpty()) addView(text(sub, 13f, C.MUTED).apply { setPadding(0, dp(4), 0, 0) })
    }

    /** بطاقة الحالة الملوّنة أعلى الشاشة. */
    private fun hero(title: String, sub: String, from: Long, to: Long) = card().apply {
        background = grad(from.toInt(), to.toInt(), 28); setPadding(dp(22), dp(20), dp(22), dp(20)); gravity = Gravity.CENTER
        addView(text(title, 21f, C.WHITE, true).apply { gravity = Gravity.CENTER })
        if (sub.isNotEmpty()) addView(text(sub, 13.5f, C.WHITE).apply { gravity = Gravity.CENTER; setPadding(0, dp(5), 0, 0) })
    }

    private fun big(label: String, from: Long, to: Long, onClick: () -> Unit) = button(label, 0, onClick).apply {
        textSize = 20f; elevation = dp(10).toFloat(); setCompoundDrawablesWithIntrinsicBounds(0, R.drawable.ic_fingerprint, 0, 0); compoundDrawablePadding = dp(6); setPadding(0, dp(48), 0, dp(48))
        background = grad(from.toInt(), to.toInt()).apply { shape = android.graphics.drawable.GradientDrawable.OVAL; setStroke(dp(10), C.PILL) }
        layoutParams = LinearLayout.LayoutParams(dp(224), dp(224)).apply { gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(20); bottomMargin = dp(14) }
    }

    /** يرسم الشاشة حسب حالة اليوم وحالة المشوار. */
    private fun show(s: JSONObject) {
        day = s
        timer.removeCallbacks(poll)
        if (inForm) return
        body.removeAllViews()
        val state = s.optString("state").ifEmpty { when (s.optInt("count")) { 0 -> "none"; 1 -> "in"; else -> "out" } }
        val er = s.optJSONObject("errand")
        val es = er?.optString("status") ?: ""
        val info = if (er == null) "" else "${er.optString("kind_label")} — ${er.optString("place")} · الرجوع المتوقع ${er.optString("expected")}"
        when {
            es == "out" -> {
                body.addView(hero("أنت في مشوار منذ ${er!!.optString("out")}", info, 0xFFC2410C, 0xFFB45309))
                body.addView(big("رجعت من\nالمشوار", 0xFF047857, 0xFF0F766E) { confirm("الرجوع من المشوار") { send("/api/v1/checkin/errand/back", null, "أهلاً برجوعك ✅") } })
            }
            state == "none" -> {
                body.addView(hero("صباح العمل 👋", "لم تسجّل حضورك اليوم", 0xFF6D28D9, 0xFF1D4ED8))
                body.addView(big("👆\nتسجيل حضور", 0xFF047857, 0xFF1D4ED8) { punch("تسجيل حضور", "تم تسجيل الحضور") })
            }
            state == "in" -> {
                body.addView(hero("أنت على رأس عملك ✅", "الحضور الساعة ${s.optString("first")}", 0xFF047857, 0xFF0F766E))
                when (es) {
                    "pending" -> {
                        body.addView(note("طلب المشوار بانتظار موافقة المدير", info))
                        body.addView(button("إلغاء الطلب", 1) { send("/api/v1/checkin/errand/cancel", null, "أُلغي الطلب") })
                        timer.postDelayed(poll, 15_000)
                    }
                    "approved" -> {
                        body.addView(note("وافق المدير على المشوار ✅", info, C.GREEN))
                        body.addView(tile("🚗  بدء المشوار", "اضغط لحظة خروجك", 0xFFC2410C, 0xFFB45309) { confirm("بدء المشوار") { send("/api/v1/checkin/errand/start", null, "بدأ المشوار") } })
                        body.addView(button("إلغاء المشوار", 1) { send("/api/v1/checkin/errand/cancel", null, "أُلغي المشوار") })
                    }
                    else -> {
                        if (es == "rejected") body.addView(note("رُفض طلب المشوار", info, C.RED))
                        if (es == "done") body.addView(note("آخر مشوار: من ${er!!.optString("out")} إلى ${er.optString("back")}", info))
                        body.addView(tile("🚗  طلب إذن مشوار", "عمل أو خاص — يوافق عليه المدير", 0xFFC2410C, 0xFFB45309) { openForm() })
                    }
                }
                body.addView(tile("👋  تسجيل خروج", "إنهاء دوام اليوم", 0xFFBE123C, 0xFFBE185D) { punch("تسجيل خروج", "تم تسجيل الخروج") })
            }
            else -> {
                body.addView(hero("انتهى دوامك اليوم 🌙", "الحضور ${s.optString("first")} · الخروج ${s.optString("last")}", 0xFF1D4ED8, 0xFF6D28D9))
                if (es == "done") body.addView(note("آخر مشوار: من ${er!!.optString("out")} إلى ${er.optString("back")}", info))
                body.addView(button("تسجيل جديد (تصحيح وقت الخروج)", 1) { punch("تسجيل خروج", "تم تسجيل الوقت") })
            }
        }
    }

    private fun openForm() {
        inForm = true; back.isEnabled = true; msg.text = ""; timer.removeCallbacks(poll)
        body.removeAllViews()
        var kind = "work"
        var expected = ""
        body.addView(section("طلب إذن مشوار", "مشوار العمل يُحسب من الدوام، والخاص يُخصم من ساعاتك"))
        lateinit var work: Button
        lateinit var private_: Button
        fun pick(k: String) {
            kind = k
            work.background = if (k == "work") solid(C.BRONZE, 27) else glass(27); work.setTextColor(if (k == "work") C.BG0 else C.INK)
            private_.background = if (k == "private") solid(C.BRONZE, 27) else glass(27); private_.setTextColor(if (k == "private") C.BG0 else C.INK)
        }
        work = button("مشوار عمل", 1) { pick("work") }
        private_ = button("مشوار خاص", 1) { pick("private") }
        body.addView(work); body.addView(private_); pick("work")
        fun field(hint: String, max: Int) = input(hint).apply {
            textDirection = View.TEXT_DIRECTION_RTL; filters = arrayOf(InputFilter.LengthFilter(max))
        }
        val place = field("الجهة (إلى أين؟)", 100)
        body.addView(place)
        lateinit var time: Button
        time = button("وقت الرجوع المتوقع: اختر", 1) {
            val now = Calendar.getInstance()
            TimePickerDialog(this, { _, h, m ->
                expected = String.format(Locale.US, "%02d:%02d", h, m); time.text = "وقت الرجوع المتوقع: $expected"
            }, (now.get(Calendar.HOUR_OF_DAY) + 1) % 24, 0, true).show()
        }
        body.addView(time)
        val reason = field("السبب (اختياري)", 200)
        body.addView(reason)
        body.addView(button("إرسال الطلب") {
            val p = place.text.toString().trim()
            if (p.isEmpty()) msg.text = "اكتب جهة المشوار"
            else if (expected.isEmpty()) msg.text = "اختر وقت الرجوع المتوقع"
            else send("/api/v1/checkin/errand", JSONObject().put("kind", kind).put("place", p).put("expected", expected).put("note", reason.text.toString().trim()), "أُرسل الطلب للمدير")
        })
        body.addView(button("رجوع", 1) { closeForm() })
    }

    private fun closeForm() {
        inForm = false; back.isEnabled = false; msg.text = ""
        day?.let { show(it) }
        refreshStatus()
    }

    private fun bioOk() = BiometricManager.from(this).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS

    /** يطلب بصمة/وجه الجهاز ثم ينفّذ. */
    private fun confirm(title: String, then: () -> Unit) {
        if (busy) return
        if (!bioOk()) { msg.text = "البصمة غير متاحة على هذا الجهاز — فعّلها من إعدادات الجوال"; return }
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(r: BiometricPrompt.AuthenticationResult) { then() }
            override fun onAuthenticationError(code: Int, m: CharSequence) { msg.text = m.toString() }
        })
        prompt.authenticate(
            BiometricPrompt.PromptInfo.Builder().setTitle(title).setSubtitle("المس مستشعر البصمة أو انظر للكاميرا لتأكيد هويتك")
                .setNegativeButtonText("إلغاء").setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG).build()
        )
    }

    private fun punch(title: String, done: String) = confirm(title) { send("/api/v1/checkin", null, done) }

    private fun send(path: String, data: JSONObject?, done: String) {
        if (busy) return
        busy = true; msg.text = "جارٍ الإرسال..."; timer.removeCallbacks(poll)
        Thread {
            try {
                val api = Api.from(store) ?: throw Exception("غير مرتبط")
                val r = JSONObject(api.json("POST", path, data))
                runOnUiThread {
                    busy = false; inForm = false; back.isEnabled = false
                    msg.text = if (r.has("time")) "$done الساعة ${r.optString("time")} ✅" else done
                    show(r)
                }
            } catch (e: Exception) {
                runOnUiThread {
                    busy = false; msg.text = (e as? ApiEx)?.message ?: "تعذّر الإرسال: ${e.message}"
                    if (!inForm) refreshStatus()
                }
            }
        }.start()
    }

    private fun unlink() {
        AlertDialog.Builder(this).setTitle("إلغاء الربط").setMessage("سيتوقف هذا الجوال عن تسجيل الحضور حتى يُفعَّل من جديد برمز QR جديد من البرنامج. متابعة؟")
            .setPositiveButton("نعم") { _, _ -> store.wipe(); startActivity(Intent(this, PairActivity::class.java)); finish() }
            .setNegativeButton("لا", null).show()
    }
}
