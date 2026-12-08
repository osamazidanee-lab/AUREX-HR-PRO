package com.ozhr.checkin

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
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

fun sha256Hex(b: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

/** مفتاح AES داخل Android Keystore (غير قابل للتصدير): سرّ الجهاز وبياناته مشفّرة به، فنسخ ملفات
 * التطبيق إلى جهاز آخر لا يفيد. نفس آلية تطبيق المدير. */
object Vault {
    private const val ALIAS = "ozhr_checkin_vault_v1"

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

/** التخزين المحلي: سرّ الجهاز ومعلومات الاتصال، كل قيمة مشفّرة بمفتاح الجهاز. */
class Store(ctx: Context) {
    private val p = ctx.applicationContext.getSharedPreferences("oc", Context.MODE_PRIVATE)
    fun get(k: String): String? = p.getString(k, null)?.let { Vault.dec(it) }
    fun put(k: String, v: String) { p.edit().putString(k, Vault.enc(v)).apply() }
    fun wipe() { p.edit().clear().apply() }

    val paired: Boolean get() = get("secret") != null && get("device") != null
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
