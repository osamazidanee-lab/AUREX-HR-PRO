package com.ozhr.mobile

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Debug
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.io.File
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec

fun sha256Hex(b: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

/** مفتاح AES داخل Android Keystore (غير قابل للتصدير): كل ما يُخزَّن مشفّر به، فنسخ ملفات التطبيق إلى جهاز آخر لا يفيد. */
object Vault {
    private const val ALIAS = "ozhr_vault_v1"

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        g.init(
            KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256).build()
        )
        return g.generateKey()
    }

    fun enc(plain: String): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, key())
        return Base64.encodeToString(c.iv + c.doFinal(plain.toByteArray(Charsets.UTF_8)), Base64.NO_WRAP)
    }

    fun dec(s: String): String? = try {
        val b = Base64.decode(s, Base64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, b, 0, 12))
        String(c.doFinal(b, 12, b.size - 12), Charsets.UTF_8)
    } catch (e: Exception) { null }
}

/** التخزين المحلي: كل قيمة مشفّرة بمفتاح الجهاز. */
class Store(ctx: Context) {
    private val p = ctx.applicationContext.getSharedPreferences("oz", Context.MODE_PRIVATE)
    fun get(k: String): String? = p.getString(k, null)?.let { Vault.dec(it) }
    fun put(k: String, v: String) { p.edit().putString(k, Vault.enc(v)).apply() }
    fun del(k: String) { p.edit().remove(k).apply() }
    fun wipe() { p.edit().clear().apply() }

    val paired: Boolean get() = get("secret") != null && get("device") != null
    val hasPin: Boolean get() = get("pin") != null
    val biometric: Boolean get() = get("bio") == "1"
    val fails: Int get() = get("fails")?.toIntOrNull() ?: 0

    fun savePin(pw: String) {
        val salt = ByteArray(16).also { SecureRandom().nextBytes(it) }
        put("pin", Base64.encodeToString(salt, Base64.NO_WRAP) + ":" + Base64.encodeToString(hash(pw, salt), Base64.NO_WRAP))
        put("fails", "0")
    }

    fun checkPin(pw: String): Boolean {
        val parts = get("pin")?.split(":") ?: return false
        val salt = Base64.decode(parts[0], Base64.NO_WRAP)
        return MessageDigest.isEqual(hash(pw, salt), Base64.decode(parts[1], Base64.NO_WRAP))
    }

    private fun hash(pw: String, salt: ByteArray): ByteArray =
        SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(PBEKeySpec(pw.toCharArray(), salt, 150_000, 256)).encoded

    fun failed(): Int { val n = fails + 1; put("fails", n.toString()); put("last_fail", System.currentTimeMillis().toString()); return n }
    fun lockedForMs(): Long {
        val n = fails
        if (n < 3) return 0
        val wait = minOf(300_000L, 5_000L shl (n - 3))
        val last = get("last_fail")?.toLongOrNull() ?: return 0
        return maxOf(0L, last + wait - System.currentTimeMillis())
    }
}

/** حالة القفل في الذاكرة فقط: إغلاق التطبيق أو قتل العملية يقفله من جديد. */
object Session {
    @Volatile var unlocked = false
    @Volatile var bgAt = 0L
    const val AUTO_LOCK_MS = 30_000L
}

object Guard {
    /** هل نسخة التطبيق موقّعة بالشهادة الرسمية؟ (نسخة معدّلة/معاد توقيعها تُرفض). */
    fun certHash(ctx: Context): String {
        val pm = ctx.packageManager
        val sigs = if (Build.VERSION.SDK_INT >= 28) {
            pm.getPackageInfo(ctx.packageName, PackageManager.GET_SIGNING_CERTIFICATES).signingInfo.apkContentsSigners
        } else {
            @Suppress("DEPRECATION") pm.getPackageInfo(ctx.packageName, PackageManager.GET_SIGNATURES).signatures
        }
        return sigs.firstOrNull()?.let { sha256Hex(it.toByteArray()) } ?: ""
    }

    fun signatureOk(ctx: Context): Boolean = BuildConfig.DEBUG || certHash(ctx) == BuildConfig.EXPECTED_CERT

    fun rooted(): Boolean {
        if (BuildConfig.DEBUG) return false
        val paths = arrayOf("/system/bin/su", "/system/xbin/su", "/sbin/su", "/system/app/Superuser.apk", "/data/local/bin/su", "/data/local/xbin/su")
        return Build.TAGS?.contains("test-keys") == true || paths.any { File(it).exists() }
    }

    fun tampered(): Boolean = !BuildConfig.DEBUG && (Debug.isDebuggerConnected() || Debug.waitingForDebugger())

    /** يرجع رسالة المنع أو null إن كان كل شيء سليماً. */
    fun check(ctx: Context): String? = when {
        !signatureOk(ctx) -> "نسخة التطبيق غير رسمية أو معدّلة. ثبّت النسخة الأصلية من مدير النظام."
        rooted() -> "الجهاز مكسور الحماية (Root) — غير مسموح لحماية بيانات الشركة."
        tampered() -> "تم اكتشاف أداة فحص/تعديل على التطبيق."
        else -> null
    }
}
