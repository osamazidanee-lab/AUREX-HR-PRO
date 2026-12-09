package com.ozhr.checkin

import android.content.Intent
import android.os.Bundle
import android.view.Gravity
import android.widget.Button
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import android.os.Handler
import android.os.Looper

/** قفل التطبيق: بصمة/وجه الموظف نفسه أو رمز من 4 أرقام. أول مرة يُطلب إنشاء الرمز (مرتين). لا يفتح التطبيق لأحد غيره. */
class LockActivity : AppCompatActivity() {
    private lateinit var store: Store
    private lateinit var title: TextView
    private lateinit var hint: TextView
    private lateinit var dots: TextView
    private val buf = StringBuilder()
    private var first: String? = null     // الإدخال الأول وقت إنشاء الرمز
    private val h = Handler(Looper.getMainLooper())
    private var cooldown: Runnable? = null

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); secureWindow(); store = Store(this)
        if (!store.paired) { startActivity(Intent(this, PairActivity::class.java)); finish(); return }
        val setup = !Pin.has(store)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; setPadding(dp(24), dp(70), dp(24), dp(20)) }
        col.addView(logo(72))
        title = text(if (setup) "أنشئ رمزك السري" else "أدخل رمزك", 22f, C.INK, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(16), 0, 0) }
        hint = text(if (setup) "4 أرقام لا يعرفها غيرك — تحمي دوامك من أي شخص آخر" else (store.get("name") ?: ""), 13f, C.MUTED).apply { gravity = Gravity.CENTER; setPadding(0, dp(6), 0, dp(10)) }
        dots = text("○ ○ ○ ○", 30f, C.NAVY, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(10), 0, dp(16)) }
        col.addView(title); col.addView(hint); col.addView(dots)
        val g = GridLayout(this).apply { columnCount = 3; layoutDirection = android.view.View.LAYOUT_DIRECTION_LTR }
        val keys = listOf("1", "2", "3", "4", "5", "6", "7", "8", "9", if (!setup && bioOk()) "👆" else "", "0", "⌫")
        for (k in keys) {
            val bt = Button(this).apply {
                text = k; textSize = 24f; isAllCaps = false; setTextColor(C.INK); background = if (k.isEmpty()) null else glass(40); stateListAnimator = null
                isEnabled = k.isNotEmpty()
                setOnClickListener { key(k) }
            }
            g.addView(bt, GridLayout.LayoutParams().apply { width = dp(84); height = dp(70); setMargins(dp(8), dp(6), dp(8), dp(6)) })
        }
        col.addView(g)
        setContentView(glassRoot(col))
        if (!setup && bioOk()) bio()
    }

    override fun onBackPressed() { Session.lock(); finishAffinity() }

    private fun bioOk() = BiometricManager.from(this).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS

    private fun bio() {
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(r: BiometricPrompt.AuthenticationResult) { open() }
            override fun onAuthenticationError(code: Int, m: CharSequence) { /* يبقى الرمز متاحاً */ }
        })
        prompt.authenticate(BiometricPrompt.PromptInfo.Builder().setTitle("فتح دوامي").setSubtitle("بصمتك أو وجهك")
            .setNegativeButtonText("استعمل الرمز").setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG).build())
    }

    private fun open() { Session.mark(); finish() }

    private fun draw() { dots.text = (0 until Pin.LEN).joinToString(" ") { if (it < buf.length) "●" else "○" } }

    private fun key(k: String) {
        if (Pin.waitMs(store) > 0) { waitNote(); return }
        when (k) {
            "👆" -> { bio(); return }
            "⌫" -> if (buf.isNotEmpty()) buf.deleteCharAt(buf.length - 1)
            else -> if (buf.length < Pin.LEN) buf.append(k)
        }
        draw()
        if (buf.length == Pin.LEN) done()
    }

    private fun done() {
        val v = buf.toString(); buf.clear()
        if (!Pin.has(store)) {                       // إنشاء الرمز: إدخالان متطابقان
            val f = first
            if (f == null) { first = v; title.text = "أعد إدخال الرمز"; draw(); return }
            if (f == v) { Pin.set(store, v); open() }
            else { first = null; title.text = "أنشئ رمزك السري"; hint.text = "الرمزان غير متطابقين — حاول مجدداً"; hint.setTextColor(C.RED); draw() }
            return
        }
        when (Pin.check(store, v)) {
            true -> open()
            null -> { startActivity(Intent(this, PairActivity::class.java)); finish() }   // 10 أخطاء: مُسح الربط
            false -> {
                hint.setTextColor(C.RED)
                hint.text = if (Pin.waitMs(store) > 0) "محاولات كثيرة — انتظر" else "رمز خاطئ (${Pin.fails(store)})"
                draw(); if (Pin.waitMs(store) > 0) waitNote()
            }
        }
    }

    private fun waitNote() {
        cooldown?.let { h.removeCallbacks(it) }
        val r = object : Runnable { override fun run() {
            val s = Pin.waitMs(store) / 1000
            if (s > 0) { hint.text = "انتظر $s ثانية قبل المحاولة"; h.postDelayed(this, 1000) } else { hint.text = store.get("name") ?: ""; hint.setTextColor(C.MUTED) }
        } }
        cooldown = r; r.run()
    }
}
