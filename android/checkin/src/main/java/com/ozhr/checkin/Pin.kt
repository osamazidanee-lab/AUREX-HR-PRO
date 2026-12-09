package com.ozhr.checkin

import android.os.SystemClock
import java.security.SecureRandom
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.PBEKeySpec

/** الرمز السري من 4 أرقام: يُخزَّن مشتقّاً (PBKDF2 + ملح) داخل التخزين المشفّر بمفتاح الجهاز. المحاولات الخاطئة
 * تُبطئ ثم تُلغي الربط (يحتاج رمز QR جديداً) حتى لا يُخمَّن الرمز. */
object Pin {
    const val LEN = 4
    private const val ITER = 120_000

    private fun derive(pin: String, salt: String): String {
        val f = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
        val b = f.generateSecret(PBEKeySpec(pin.toCharArray(), salt.toByteArray(), ITER, 256)).encoded
        return b.joinToString("") { "%02x".format(it) }
    }

    fun has(s: Store): Boolean = !s.get("pinh").isNullOrEmpty()

    fun set(s: Store, pin: String) {
        val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }
        s.put("pins", salt); s.put("pinh", derive(pin, salt)); s.put("pinf", "0"); s.put("pinu", "0")
    }

    fun clear(s: Store) { s.put("pinh", ""); s.put("pins", ""); s.put("pinf", "0") }

    fun fails(s: Store): Int = s.get("pinf")?.toIntOrNull() ?: 0

    /** الانتظار المتبقي بالمللي ثانية بعد محاولات خاطئة متتالية (5 فأكثر). */
    fun waitMs(s: Store): Long {
        val until = s.get("pinu")?.toLongOrNull() ?: 0L
        val now = System.currentTimeMillis()
        return if (until > now) until - now else 0L
    }

    /** يتحقق من الرمز: true صحيح، false خاطئ (ويسجّل المحاولة). عند 10 أخطاء يُمسح الربط ويرجع null. */
    fun check(s: Store, pin: String): Boolean? {
        if (waitMs(s) > 0) return false
        val salt = s.get("pins") ?: return false
        val ok = derive(pin, salt) == s.get("pinh")
        if (ok) { s.put("pinf", "0"); return true }
        val n = fails(s) + 1
        s.put("pinf", n.toString())
        if (n >= 10) { s.wipe(); return null }
        if (n >= 5) s.put("pinu", (System.currentTimeMillis() + 60_000L * (n - 4)).toString())
        return false
    }
}

/** جلسة الفتح: يبقى التطبيق مفتوحاً دقيقتين بعد الرمز/البصمة، ثم يُقفل عند العودة إليه. */
object Session {
    private const val KEEP_MS = 120_000L
    @Volatile private var at = 0L
    fun ok(): Boolean = at != 0L && SystemClock.elapsedRealtime() - at < KEEP_MS
    fun mark() { at = SystemClock.elapsedRealtime() }
    fun lock() { at = 0L }
}
