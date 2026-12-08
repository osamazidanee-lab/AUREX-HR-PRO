package com.ozhr.mobile

import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat

/** قفل التطبيق: إنشاء كلمة سر أول مرة، ثم كلمة السر أو البصمة في كل مرة. 10 محاولات خاطئة تمسح الربط. */
class LockActivity : AppCompatActivity() {
    private lateinit var store: Store
    private lateinit var msg: TextView

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); secureWindow(); store = Store(this)
        val setup = !store.hasPin
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; setPadding(0, dp(70), 0, dp(30)) }
        col.addView(logo(84))
        col.addView(text(if (setup) "أنشئ كلمة سر للتطبيق" else "التطبيق مقفل", 24f, C.INK, true).apply { setPadding(0, dp(16), 0, dp(4)) })
        col.addView(text(if (setup) "ستُطلب عند كل فتح للتطبيق (6 أحرف على الأقل)" else "أدخل كلمة السر أو استخدم البصمة", 13f, C.MUTED).apply { gravity = Gravity.CENTER; setPadding(dp(24), 0, dp(24), dp(14)) })
        val pw = input("كلمة السر", true); val pw2 = input("أعد كتابة كلمة السر", true)
        msg = text("", 13f, C.RED, true).apply { gravity = Gravity.CENTER; setPadding(dp(20), dp(6), dp(20), dp(6)) }
        col.addView(pw); if (setup) col.addView(pw2); col.addView(msg)
        col.addView(button(if (setup) "حفظ ومتابعة" else "فتح") {
            val p = pw.text.toString()
            if (setup) {
                when {
                    p.length < 6 -> msg.text = "كلمة السر أقصر من 6 أحرف"
                    p != pw2.text.toString() -> msg.text = "كلمتا السر غير متطابقتين"
                    else -> { store.savePin(p); Session.unlocked = true; Session.bgAt = 0; offerBiometric() }
                }
            } else tryUnlock(p, pw)
        })
        if (!setup && store.biometric) col.addView(button("فتح بالبصمة", 1) { biometric() })
        col.addView(text("بياناتك مشفّرة بمفتاح داخل هذا الجهاز ولا تُنسخ", 12f, C.MUTED).apply { gravity = Gravity.CENTER; setPadding(0, dp(18), 0, 0) })
        setContentView(glassRoot(ScrollView(this).apply { addView(col) }))
        if (!setup && store.biometric) biometric()
    }

    private fun tryUnlock(p: String, field: EditText) {
        val wait = store.lockedForMs()
        if (wait > 0) { msg.text = "انتظر ${wait / 1000} ثانية قبل المحاولة"; return }
        if (store.checkPin(p)) { store.put("fails", "0"); Session.unlocked = true; Session.bgAt = 0; finish(); return }
        field.setText("")
        val n = store.failed()
        if (n >= 10) { store.wipe(); Session.unlocked = false; finishAffinity(); return }
        msg.text = "كلمة السر خاطئة (${10 - n} محاولات متبقية)"
    }

    private fun bioOk() = BiometricManager.from(this).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS

    private fun biometric() {
        if (!bioOk()) { msg.text = "البصمة غير متاحة على هذا الجهاز"; return }
        val prompt = BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(r: BiometricPrompt.AuthenticationResult) { store.put("fails", "0"); Session.unlocked = true; Session.bgAt = 0; finish() }
        })
        prompt.authenticate(BiometricPrompt.PromptInfo.Builder().setTitle("فتح AUREX HR PRO").setSubtitle("المس مستشعر البصمة")
            .setNegativeButtonText("استخدم كلمة السر").setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG).build())
    }

    private fun offerBiometric() {
        if (!bioOk()) { finish(); return }
        AlertDialog.Builder(this).setTitle("تفعيل البصمة").setMessage("هل تريد فتح التطبيق بالبصمة بدل كتابة كلمة السر؟")
            .setPositiveButton("نعم") { _, _ -> store.put("bio", "1"); finish() }.setNegativeButton("لاحقاً") { _, _ -> finish() }.setCancelable(false).show()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() { moveTaskToBack(true) }          // لا يمكن تجاوز القفل بزر الرجوع
}
