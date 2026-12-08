package com.ozhr.checkin

import android.content.Intent
import android.os.Bundle
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import org.json.JSONObject

/** الشاشة الرئيسية: بطاقة حالة (عدد مرات التسجيل اليوم، أول/آخر وقت) + زر واحد كبير يفتح بصمة/وجه
 * الجهاز نفسه (لا رمز شخصي) قبل إرسال بصمة الحضور — مطابق تماماً لتجربة صفحة /checkin على الويب،
 * لكن كتطبيق مستقل بأيقونته الخاصة وتفعيل بمسح QR بدل كتابة رقم ورمز. */
class MainActivity : AppCompatActivity() {
    private lateinit var store: Store
    private lateinit var statusCard: LinearLayout
    private lateinit var msg: TextView
    private var busy = false
    private var blocked = false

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
        build()
    }

    override fun onResume() {
        super.onResume()
        if (blocked || !::store.isInitialized) return
        if (!store.paired) { startActivity(Intent(this, PairActivity::class.java)); finish(); return }
        if (::msg.isInitialized) refreshStatus()
    }

    private fun build() {
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 0, 0, dp(30)) }
        col.addView(header("تسجيل الحضور", store.get("name") ?: ""))
        col.addView(android.widget.TextClock(this).apply {
            format12Hour = "HH:mm"; format24Hour = "HH:mm"; textSize = 52f; setTextColor(C.INK); typeface = android.graphics.Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER; setPadding(0, dp(14), 0, dp(4))
        })
        statusCard = card().apply { addView(text("جارٍ التحميل...", 14f, C.MUTED)) }
        col.addView(statusCard)
        col.addView(button("👆\nسجّل ببصمتك") { onPunch() }.apply {
            textSize = 18f
            background = android.graphics.drawable.GradientDrawable().apply { shape = android.graphics.drawable.GradientDrawable.OVAL; setColor(C.BRONZE); setStroke(dp(12), C.PILL) }
            layoutParams = LinearLayout.LayoutParams(dp(220), dp(220)).apply { gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(18); bottomMargin = dp(12) }
        })
        msg = text("", 13f, C.MUTED, true).apply { gravity = Gravity.CENTER; setPadding(dp(20), dp(8), dp(20), 0) }
        col.addView(msg)
        col.addView(text("يُسجَّل الوقت تلقائياً كدخول أو خروج حسب ترتيبه بنفس اليوم — لا حاجة لاختيار نوع التسجيل.", 12f, C.MUTED).apply { gravity = Gravity.CENTER; setPadding(dp(24), dp(10), dp(24), 0) })
        col.addView(button("إلغاء ربط هذا الجوال", 1) { unlink() })
        setContentView(glassRoot(ScrollView(this).apply { addView(col) }))
        refreshStatus()
    }

    private fun refreshStatus() {
        Thread {
            try {
                val api = Api.from(store) ?: return@Thread
                val s = JSONObject(api.json("POST", "/api/v1/checkin_status"))
                runOnUiThread { showStatus(s) }
            } catch (e: Exception) {
                runOnUiThread { msg.text = (e as? ApiEx)?.message ?: "تعذّر تحديث الحالة" }
            }
        }.start()
    }

    private fun showStatus(s: JSONObject) {
        statusCard.removeAllViews()
        statusCard.addView(text("مرات التسجيل اليوم: ${s.optInt("count")}", 15f, C.INK, true))
        if (s.optString("first").isNotEmpty()) statusCard.addView(text("أول تسجيل: ${s.optString("first")}", 13f, C.MUTED))
        if (s.optString("last").isNotEmpty()) statusCard.addView(text("آخر تسجيل: ${s.optString("last")}", 13f, C.MUTED))
    }

    private fun bioOk() = BiometricManager.from(this).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS

    private fun onPunch() {
        if (busy) return
        if (!bioOk()) { msg.text = "البصمة غير متاحة على هذا الجهاز — فعّلها من إعدادات الجوال"; return }
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(r: BiometricPrompt.AuthenticationResult) { doCheckin() }
            override fun onAuthenticationError(code: Int, m: CharSequence) { msg.text = m.toString() }
        })
        prompt.authenticate(
            BiometricPrompt.PromptInfo.Builder().setTitle("تسجيل حضور").setSubtitle("المس مستشعر البصمة أو انظر للكاميرا لتأكيد هويتك")
                .setNegativeButtonText("إلغاء").setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG).build()
        )
    }

    private fun doCheckin() {
        busy = true; msg.text = "جارٍ التسجيل..."
        Thread {
            try {
                val api = Api.from(store) ?: throw Exception("غير مرتبط")
                val r = JSONObject(api.json("POST", "/api/v1/checkin"))
                runOnUiThread { msg.text = "تم تسجيل الحضور الساعة ${r.optString("time")} ✅"; busy = false; showStatus(r) }
            } catch (e: Exception) {
                runOnUiThread { msg.text = (e as? ApiEx)?.message ?: "تعذّر التسجيل: ${e.message}"; busy = false }
            }
        }.start()
    }

    private fun unlink() {
        AlertDialog.Builder(this).setTitle("إلغاء الربط").setMessage("سيتوقف هذا الجوال عن تسجيل الحضور حتى يُفعَّل من جديد برمز QR جديد من البرنامج. متابعة؟")
            .setPositiveButton("نعم") { _, _ -> store.wipe(); startActivity(Intent(this, PairActivity::class.java)); finish() }
            .setNegativeButton("لا", null).show()
    }
}
