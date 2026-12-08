package com.ozhr.checkin

import android.os.Build
import android.os.Bundle
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import org.json.JSONObject

/** تفعيل تطبيق حضور الموظف: مسح رمز QR يولّده المدير من البرنامج لهذا الموظف تحديداً (صالح 10 دقائق
 * ولمرة واحدة) — مسح الرمز نفسه هو التفويض، بلا حاجة لكتابة أي رمز شخصي يدوياً. */
class PairActivity : AppCompatActivity() {
    private lateinit var status: TextView
    @Volatile private var running = false

    private val scan = registerForActivityResult(ScanContract()) { r -> r.contents?.let { start(it) } }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); secureWindow()
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 0, 0, dp(30)) }
        col.addView(header("تفعيل جوال الحضور", "خطوة واحدة لمرة واحدة"))
        col.addView(card().apply {
            addView(text("كيف تفعّل؟", 15f, C.INK, true))
            addView(text("اطلب من المدير فتح «ربط الجوال» بالبرنامج، واختيار اسمك، وتوليد رمز QR — ثم امسحه من هنا مباشرة.", 13f, C.MUTED).apply { setPadding(0, dp(6), 0, 0) })
        })
        col.addView(button("📷  مسح رمز التفعيل") {
            scan.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE).setPrompt("وجّه الكاميرا نحو الرمز بشاشة الكمبيوتر").setBeepEnabled(false).setOrientationLocked(false))
        })
        status = text("", 14f, C.MUTED, true).apply { gravity = android.view.Gravity.CENTER; setPadding(dp(20), dp(12), dp(20), 0) }
        col.addView(status)
        setContentView(glassRoot(ScrollView(this).apply { addView(col) }))
    }

    private fun start(payload: String) {
        if (running) return
        val j = try { JSONObject(payload) } catch (e: Exception) { status.text = "رمز غير صالح"; return }
        val port = j.optInt("p"); val token = j.optString("ec"); val fp = j.optString("f")
        val hosts = listOf(j.optString("h"), j.optString("x")).filter { it.isNotEmpty() }
        if (hosts.isEmpty() || port == 0 || token.isEmpty() || fp.length != 64) { status.text = "رمز التفعيل ناقص أو غير مخصّص لجوال الحضور"; return }
        running = true; status.text = "جاري الاتصال بالكمبيوتر..."
        Thread {
            try {
                val api = Api(hosts, port, fp)
                val r = JSONObject(api.json("POST", "/api/v1/pair/emp/qr", JSONObject().put("token", token).put("dev", Build.MODEL ?: "جوال").put("cert", Guard.certHash(this)), signed = false))
                val store = Store(this)
                store.put("host", hosts[0]); store.put("xhost", if (hosts.size > 1) hosts[1] else ""); store.put("port", port.toString()); store.put("fp", fp)
                store.put("device", r.getString("emp_device_id")); store.put("secret", r.getString("secret")); store.put("name", r.optString("name"))
                runOnUiThread { running = false; finish() }
            } catch (e: Exception) {
                runOnUiThread { status.text = "تعذّر التفعيل: ${(e as? ApiEx)?.message ?: e.message}"; running = false }
            }
        }.start()
    }
}
