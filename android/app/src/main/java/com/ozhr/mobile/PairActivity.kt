package com.ozhr.mobile

import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import org.json.JSONObject
import java.util.UUID

/** الربط بالكمبيوتر: مسح QR (أو لصق نص الربط) ثم انتظار موافقة المدير على الكمبيوتر. */
class PairActivity : AppCompatActivity() {
    private lateinit var status: TextView
    @Volatile private var running = false

    private val scan = registerForActivityResult(ScanContract()) { r -> r.contents?.let { start(it) } }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b); secureWindow()
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 0, 0, dp(30)) }
        col.addView(header("الربط بالكمبيوتر", "خطوة واحدة لمرة واحدة"))
        col.addView(card().apply {
            addView(text("كيف تربط؟", 15f, C.INK, true))
            addView(text("1) على الكمبيوتر افتح AUREX HR PRO ← «ربط الجوال».\n2) فعّل الربط واضغط «إنشاء كود ربط».\n3) امسح الرمز الظاهر من هنا.\n4) وافق على الطلب في الكمبيوتر.", 13f, C.MUTED).apply { setPadding(0, dp(6), 0, 0) })
        })
        col.addView(button("📷  مسح رمز QR") {
            scan.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE).setPrompt("وجّه الكاميرا نحو الرمز في شاشة الكمبيوتر").setBeepEnabled(false).setOrientationLocked(false))
        })
        col.addView(section("أو الصق نص الربط", "الظاهر تحت الرمز في البرنامج"))
        val paste = input("نص الربط"); col.addView(paste)
        col.addView(button("بدء الربط", 1) { start(paste.text.toString().trim()) })
        status = text("", 14f, C.LAVENDER, true).apply { gravity = Gravity.CENTER; setPadding(dp(20), dp(12), dp(20), 0) }
        col.addView(status)
        setContentView(glassRoot(ScrollView(this).apply { addView(col) }))
    }

    private fun start(payload: String) {
        if (running) return
        val j = try { JSONObject(payload) } catch (e: Exception) { status.text = "نص الربط غير صالح"; return }
        val port = j.optInt("p"); val code = j.optString("c"); val fp = j.optString("f")
        val hosts = listOf(j.optString("h"), j.optString("x")).filter { it.isNotEmpty() }
        if (hosts.isEmpty() || port == 0 || code.length != 8 || fp.length != 64) { status.text = "نص الربط ناقص"; return }
        running = true; status.text = "جاري الاتصال بالكمبيوتر..."
        Thread {
            try {
                val store = Store(this)
                val dev = store.get("inst") ?: UUID.randomUUID().toString().also { store.put("inst", it) }
                val api = Api(hosts, port, fp)
                val r = JSONObject(api.json("POST", "/api/v1/pair", JSONObject().put("code", code).put("name", Build.MODEL ?: "جوال").put("dev", dev).put("cert", Guard.certHash(this)), signed = false))
                ui("بانتظار موافقتك على الكمبيوتر...")
                val end = System.currentTimeMillis() + 180_000
                while (System.currentTimeMillis() < end) {
                    Thread.sleep(2000)
                    val s = JSONObject(api.json("POST", "/api/v1/pair/status", JSONObject().put("pair_id", r.getString("pair_id")).put("poll", r.getString("poll")), signed = false))
                    when (s.optString("status")) {
                        "approved" -> {
                            store.put("host", hosts[0]); store.put("xhost", if (hosts.size > 1) hosts[1] else ""); store.put("port", port.toString()); store.put("fp", fp)
                            store.put("device", s.getString("device_id")); store.put("secret", s.getString("secret"))
                            runOnUiThread { running = false; finish() }
                            return@Thread
                        }
                        "rejected" -> { ui("رُفض طلب الربط من الكمبيوتر"); running = false; return@Thread }
                    }
                }
                ui("انتهت المهلة دون موافقة"); running = false
            } catch (e: Exception) { ui("تعذّر الربط: ${e.message}"); running = false }
        }.start()
    }

    private fun ui(m: String) = runOnUiThread { status.text = m }
}
