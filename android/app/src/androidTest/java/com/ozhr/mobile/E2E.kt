package com.ozhr.mobile

import android.content.Intent
import android.util.Base64
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import org.json.JSONObject
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** يمر على كل تبويبات تطبيق المدير ويوافق على إذن المشوار، مقابل سيرفر تجريبي. */
class E2E {
    private val ins = InstrumentationRegistry.getInstrumentation()
    private val ctx = ins.targetContext
    private val device = UiDevice.getInstance(ins)

    private fun see(t: String) {
        for (i in 0 until 5) {
            if (device.wait(Until.hasObject(By.textContains(t)), if (i == 0) 15000L else 1500L)) return
            device.swipe(device.displayWidth / 2, device.displayHeight * 3 / 4, device.displayWidth / 2, device.displayHeight / 3, 20)
        }
        shot("missing")
        assertTrue("لم يظهر: $t", false)
    }

    private fun tap(t: String) { see(t); device.findObject(By.textContains(t)).click(); device.waitForIdle() }

    private fun tab(name: String) {
        assertTrue("تبويب $name", device.wait(Until.hasObject(By.text(name)), 10000))
        // اسم التبويب يتكرر في العنوان العلوي: الأسفل هو زر الشريط
        device.findObjects(By.text(name)).maxByOrNull { it.visibleCenter.y }!!.click(); device.waitForIdle()
    }

    private fun shot(n: String) { Thread.sleep(800); device.takeScreenshot(File(ctx.filesDir, "mgr-$n.png")) }

    @Test fun b_allScreensAndApprove() {
        val j = JSONObject(String(Base64.decode(InstrumentationRegistry.getArguments().getString("cfg"), Base64.DEFAULT)))
        val s = Store(ctx)
        for (k in listOf("host", "port", "fp", "device", "secret")) s.put(k, j.getString(k))
        s.put("notify", "0"); s.savePin("123456"); Session.unlocked = true
        ctx.startActivity(Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
        see("موجودون الآن"); shot("1-home")
        tab("الموظفون"); see("محمود خليل"); shot("2-employees")
        tap("محمود خليل"); see("الحضور هذا الشهر"); shot("3-employee-card")
        tab("الطلبات"); see("إذن مشوار بانتظار"); see("إجازة"); shot("4-requests")
        tab("الطلبات"); tap("موافقة"); see("طلب إجازة بانتظار"); Thread.sleep(2000)
        assertTrue("بقي طلب المشوار", !device.hasObject(By.textContains("إذن مشوار بانتظار"))); shot("5-approved")
        tab("التقارير"); see("نسبة الحضور"); shot("6-reports")
        tab("الإعدادات"); see("متصل بالكمبيوتر"); shot("7-settings")
    }
}
