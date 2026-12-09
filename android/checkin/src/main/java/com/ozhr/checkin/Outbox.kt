package com.ozhr.checkin

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.concurrent.TimeUnit

/** نتيجة محاولة إرسال المحفوظ: عدد ما أُرسل، ما رفضه الكمبيوتر (برسالة)، وما تبقّى. */
class FlushResult(val sent: Int, val rejected: List<String>, val left: Int)

/** صندوق التسجيلات دون اتصال: دخول/خروج/بدء إذن/عودة تُحفظ بالجوال بوقت الضغط، وتُرسل بالترتيب عند توفر الاتصال.
 * التكرار آمن: الكمبيوتر لا يسجّل نفس (الموظف، الوقت) مرتين. */
object Outbox {
    private const val KEY = "outbox"
    private val lock = Any()

    fun now(): String = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date())

    fun list(s: Store): JSONArray = try { JSONArray(s.get(KEY) ?: "[]") } catch (e: Exception) { JSONArray() }

    fun size(s: Store): Int = list(s).length()

    fun add(s: Store, path: String, t: String) = synchronized(lock) {
        val a = list(s)
        a.put(JSONObject().put("id", UUID.randomUUID().toString()).put("path", path).put("t", t))
        s.put(KEY, a.toString())
    }

    /** يرسل بالترتيب ويتوقف عند أول تعذّر اتصال. ما يرفضه الكمبيوتر (طلب غير صالح) يُحذف مع رسالة حتى لا يعلق الباقي. */
    fun flush(s: Store): FlushResult = synchronized(lock) { flushLocked(s) }

    private fun flushLocked(s: Store): FlushResult {
        val a = list(s)
        if (a.length() == 0) return FlushResult(0, emptyList(), 0)
        val api = Api.from(s) ?: return FlushResult(0, emptyList(), a.length())
        var sent = 0
        val rejected = ArrayList<String>()
        val keep = JSONArray()
        var stopped = false
        for (i in 0 until a.length()) {
            val e = a.getJSONObject(i)
            if (stopped) { keep.put(e); continue }
            try {
                api.json("POST", e.getString("path"), JSONObject().put("t", e.getString("t")))
                sent++
            } catch (x: ApiEx) {
                if (x.code in 400..499 && x.code != 401 && x.code != 429) rejected.add(x.message ?: "رُفض") else { keep.put(e); stopped = true }
            } catch (x: Exception) { keep.put(e); stopped = true }
        }
        s.put(KEY, keep.toString())
        return FlushResult(sent, rejected, keep.length())
    }
}

/** يعيد المحاولة بالخلفية حتى والتطبيق مغلق: يتكرر بتأخير متزايد حتى يصل الكمبيوتر. */
class SyncWorker(ctx: Context, p: WorkerParameters) : Worker(ctx, p) {
    override fun doWork(): Result {
        val s = Store(applicationContext)
        if (!s.paired) return Result.success()
        val r = Outbox.flush(s)
        if (r.sent > 0) Sounds.approved(applicationContext)
        return if (r.left > 0) Result.retry() else Result.success()
    }

    companion object {
        fun schedule(c: Context) {
            val req = OneTimeWorkRequestBuilder<SyncWorker>().setBackoffCriteria(BackoffPolicy.LINEAR, 30, TimeUnit.SECONDS).build()
            WorkManager.getInstance(c.applicationContext).enqueueUniqueWork("outbox", ExistingWorkPolicy.REPLACE, req)
        }
    }
}
