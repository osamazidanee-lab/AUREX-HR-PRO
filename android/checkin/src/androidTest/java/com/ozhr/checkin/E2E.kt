package com.ozhr.checkin

import android.content.Intent
import android.util.Base64
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.uiautomator.By
import androidx.test.uiautomator.UiDevice
import androidx.test.uiautomator.Until
import org.json.JSONObject
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File

/** فحص شاشات تطبيق الموظف مقابل سيرفر تجريبي (البصمة تُتجاوز بإرسال الطلب مباشرة من الاختبار). */
class E2E {
    private val ins = InstrumentationRegistry.getInstrumentation()
    private val ctx = ins.targetContext
    private val device = UiDevice.getInstance(ins)

    @Before fun setUp() {
        val j = JSONObject(String(Base64.decode(InstrumentationRegistry.getArguments().getString("cfg"), Base64.DEFAULT)))
        val s = Store(ctx)
        for (k in listOf("host", "port", "fp", "device", "secret", "name")) s.put(k, j.getString(k))
    }

    private fun open() {
        ctx.startActivity(Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
        device.waitForIdle()
    }

    private fun see(t: String) {
        for (i in 0 until 5) {
            if (device.wait(Until.hasObject(By.textContains(t)), if (i == 0) 15000L else 1500L)) return
            device.swipe(device.displayWidth / 2, device.displayHeight * 3 / 4, device.displayWidth / 2, device.displayHeight / 3, 20)
        }
        shot("missing")
        assertTrue("لم يظهر: $t", false)
    }

    private fun tap(t: String) { see(t); device.findObject(By.textContains(t)).click(); device.waitForIdle() }

    private fun shot(n: String) { Thread.sleep(800); device.takeScreenshot(File(ctx.filesDir, "emp-$n.png")) }

    private fun api(path: String) { Api.from(Store(ctx))!!.json("POST", path) }

    @Test fun a_checkinAndAskErrand() {
        open(); see("لم تسجّل حضورك"); shot("1-not-checked-in")
        api("/api/v1/checkin"); open(); see("على رأس عملك"); shot("2-working")
        tap("طلب إذن مشوار"); see("مشوار خاص")
        device.findObject(By.textContains("الجهة")).text = "البلدية"
        tap("وقت الرجوع المتوقع")
        assertTrue(device.wait(Until.hasObject(By.res("android", "button1")), 5000))
        device.findObject(By.res("android", "button1")).click(); device.waitForIdle()
        shot("3-form")
        tap("إرسال الطلب"); see("بانتظار موافقة المدير"); shot("4-pending")
    }

    @Test fun c_errandAndCheckout() {
        open(); see("وافق المدير"); shot("5-approved")
        api("/api/v1/checkin/errand/start"); open(); see("أنت في مشوار"); shot("6-out")
        api("/api/v1/checkin/errand/back"); open(); see("آخر مشوار"); shot("7-back")
        Thread.sleep(61_000)          // الخروج يُحتسب بعد دقيقة على الأقل من الحضور
        api("/api/v1/checkin"); open(); see("انتهى دوامك"); shot("8-done")
    }
}
