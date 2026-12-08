package com.ozhr.mobile

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.RingtoneManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject

object Notifier {
    // ثلاث قنوات منفصلة بدل قناة واحدة: يتحكم المستخدم بكل نوع تنبيه لوحده من إعدادات النظام.
    const val REQUESTS = "requests_v2"     // طلبات إجازة جديدة (مع زرّي موافقة/رفض مباشرة من الإشعار)
    const val ATTENDANCE = "attendance_v2" // تأخر/انصراف موظفين
    const val WATCH = "watch_v1"           // إشعار صامت يُبقي المراقبة تعمل بالخلفية

    fun channels(c: Context) {
        if (Build.VERSION.SDK_INT < 26) return
        val nm = c.getSystemService(NotificationManager::class.java)
        val snd = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        fun alertChannel(id: String, name: String, desc: String) = NotificationChannel(id, name, NotificationManager.IMPORTANCE_HIGH).apply {
            description = desc
            setSound(snd, AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            enableVibration(true); vibrationPattern = longArrayOf(0, 300, 150, 300)
            lockscreenVisibility = Notification.VISIBILITY_PRIVATE
        }
        nm.createNotificationChannel(alertChannel(REQUESTS, "طلبات الإجازة", "طلب إجازة جديد بانتظار موافقتك — مع إمكانية الموافقة أو الرفض من الإشعار مباشرة"))
        nm.createNotificationChannel(alertChannel(ATTENDANCE, "تنبيهات الحضور", "تأخر موظف أو انصرافه — بصوت واهتزاز"))
        nm.createNotificationChannel(NotificationChannel(WATCH, "المراقبة في الخلفية", NotificationManager.IMPORTANCE_MIN).apply { description = "إشعار صامت يُبقي التنبيهات تعمل"; setShowBadge(false) })
    }

    fun allowed(c: Context) = Build.VERSION.SDK_INT < 33 || ContextCompat.checkSelfPermission(c, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    fun open(c: Context): PendingIntent =
        PendingIntent.getActivity(c, 0, Intent(c, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    /** إشعار عادي بصوت على إحدى قناتي التنبيه. الوصف عام عند شاشة القفل. */
    fun alert(c: Context, channel: String, id: Int, title: String, body: String, actions: List<NotificationCompat.Action> = emptyList()) {
        if (!allowed(c)) return
        channels(c)
        val b = NotificationCompat.Builder(c, channel).setSmallIcon(R.drawable.ic_launcher).setContentTitle(title).setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body)).setPriority(NotificationCompat.PRIORITY_HIGH).setDefaults(Notification.DEFAULT_ALL)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE).setAutoCancel(true).setContentIntent(open(c))
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .setPublicVersion(NotificationCompat.Builder(c, channel).setSmallIcon(R.drawable.ic_launcher).setContentTitle("AUREX HR PRO").setContentText("لديك تنبيه جديد").build())
        actions.forEach { b.addAction(it) }
        c.getSystemService(NotificationManager::class.java).notify(id, b.build())
    }

    /** إشعار بسيط (توافقاً مع الاستعمال القديم لتجربة الصوت). */
    fun alert(c: Context, id: Int, title: String, body: String) = alert(c, ATTENDANCE, id, title, body)

    fun enabled(s: Store) = s.get("notify") != "0"

    /** هل التطبيق مستثنى من توفير الطاقة؟ يُستعمل لإظهار زر الاستثناء فقط عند الحاجة. */
    fun batteryUnrestricted(c: Context): Boolean {
        if (Build.VERSION.SDK_INT < 23) return true
        val pm = c.getSystemService(PowerManager::class.java) ?: return true
        return pm.isIgnoringBatteryOptimizations(c.packageName)
    }

    fun online(c: Context): Boolean {
        val cm = c.getSystemService(ConnectivityManager::class.java) ?: return true
        val net = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(net) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    }

    fun start(c: Context) {
        val s = Store(c)
        if (!s.paired || !enabled(s) || !allowed(c)) return
        try { ContextCompat.startForegroundService(c, Intent(c, WatchService::class.java)) } catch (_: Exception) {}
    }

    fun stop(c: Context) { c.stopService(Intent(c, WatchService::class.java)) }
}

/** يموافق أو يرفض طلب إجازة مباشرة من زرّي إشعار "طلبات الإجازة"، بلا حاجة لفتح التطبيق. */
class NotifyActionReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) {
        val id = i.getIntExtra("id", -1); val act = i.getStringExtra("act") ?: return
        if (id < 0) return
        c.getSystemService(NotificationManager::class.java).cancel(i.getIntExtra("nid", id))
        val what = i.getStringExtra("what") ?: "requests"
        val store = Store(c); val api = Api.from(store) ?: return
        Thread {
            try { api.json("POST", "/api/v1/$what/$id", JSONObject().put("action", act)) } catch (_: Exception) {}
        }.start()
    }
}

class WatchService : Service() {
    @Volatile private var run = false
    private var th: Thread? = null
    private var wake: PowerManager.WakeLock? = null

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, f: Int, id: Int): Int {
        Notifier.channels(this)
        val n = NotificationCompat.Builder(this, Notifier.WATCH).setSmallIcon(R.drawable.ic_launcher).setContentTitle("AUREX HR PRO يراقب التنبيهات")
            .setContentText("متصل بالكمبيوتر").setOngoing(true).setPriority(NotificationCompat.PRIORITY_MIN).setContentIntent(Notifier.open(this)).build()
        try {
            if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC) else startForeground(1, n)
        } catch (e: Exception) { stopSelf(); return START_NOT_STICKY }
        if (!run) { run = true; th = Thread { loop() }.also { it.isDaemon = true; it.start() } }
        return START_STICKY
    }

    override fun onDestroy() { run = false; th?.interrupt(); wake?.let { if (it.isHeld) it.release() }; super.onDestroy() }

    private fun loop() {
        val st = Store(this)
        var first = true
        while (run) {
            try {
                // تخطّي المحاولة إن لم يكن هناك اتصال بالإنترنت — يوفّر البطارية ويتجنّب أخطاء اتصال متكررة
                if (!st.paired || !Notifier.enabled(st)) { stopSelf(); return }
                if (Notifier.online(this)) {
                    val api = Api.from(st)
                    if (api != null) withWakeLock { check(st, api, first); first = false }
                }
            } catch (_: InterruptedException) { return } catch (_: Exception) {}
            try { Thread.sleep(45_000) } catch (_: InterruptedException) { return }
        }
    }

    /** يُبقي المعالج مستيقظاً أثناء طلب الشبكة فقط، حتى لا يقطع نظام توفير الطاقة الفحص في منتصفه. */
    private fun withWakeLock(body: () -> Unit) {
        val pm = getSystemService(PowerManager::class.java)
        val wl = pm?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "OZ_HR:watch")
        try { wl?.acquire(20_000L); wake = wl; body() } finally { wl?.let { if (it.isHeld) it.release() } }
    }

    private fun seen(st: Store, k: String): MutableSet<String> = (st.get(k) ?: "").split("|").filter { it.isNotEmpty() }.toMutableSet()

    private fun check(st: Store, api: Api, first: Boolean) {
        // طلبات جديدة — بزرّي موافقة/رفض مباشرة من الإشعار
        val reqs = JSONArray(api.json("GET", "/api/v1/requests"))
        val old = seen(st, "n_req"); val cur = mutableSetOf<String>()
        var fresh = 0; var who = ""; var freshId = -1
        for (i in 0 until reqs.length()) { val o = reqs.getJSONObject(i); val id = o.optString("id"); cur.add(id)
            if (id !in old) { fresh++; who = o.optString("emp") + " — " + o.optString("kind"); freshId = o.optInt("id") } }
        st.put("n_req", cur.joinToString("|"))
        if (fresh > 0 && !first) {
            val actions = if (fresh == 1 && freshId >= 0) listOf(
                NotificationCompat.Action(0, "✓ موافقة", actionIntent(freshId, "approve", 200)),
                NotificationCompat.Action(0, "✕ رفض", actionIntent(freshId, "reject", 201))
            ) else emptyList()
            Notifier.alert(this, Notifier.REQUESTS, 100, if (fresh == 1) "طلب جديد بانتظار موافقتك" else "$fresh طلبات جديدة", if (fresh == 1) who else "افتح التطبيق لمراجعتها", actions)
        }
        // أذونات مشاوير جديدة (في try حتى لا يتعطل الباقي مع برنامج كمبيوتر أقدم)
        try {
            val er = JSONObject(api.json("GET", "/api/v1/errands")).optJSONArray("pending") ?: JSONArray()
            val seenE = seen(st, "n_errand"); val curE = mutableSetOf<String>()
            var n = 0; var name = ""; var eid = -1
            for (i in 0 until er.length()) { val o = er.getJSONObject(i); val id = o.optString("id"); curE.add(id)
                if (id !in seenE) { n++; name = o.optString("emp") + " — " + o.optString("kind_label") + " إلى " + o.optString("place"); eid = o.optInt("id") } }
            st.put("n_errand", curE.joinToString("|"))
            if (n > 0 && !first) {
                val actions = if (n == 1 && eid >= 0) listOf(
                    NotificationCompat.Action(0, "✓ موافقة", actionIntent(eid, "approve", 202, "errands", 104)),
                    NotificationCompat.Action(0, "✕ رفض", actionIntent(eid, "reject", 203, "errands", 104))
                ) else emptyList()
                Notifier.alert(this, Notifier.REQUESTS, 104, if (n == 1) "طلب إذن مشوار" else "$n طلبات مشاوير", if (n == 1) name else "افتح التطبيق لمراجعتها", actions)
            }
        } catch (_: Exception) {}
        // متأخرون جدد اليوم
        val now = JSONObject(api.json("GET", "/api/v1/now"))
        val day = now.optString("date"); val oldL = seen(st, "n_late_" + day); val curL = mutableSetOf<String>()
        val late = now.optJSONArray("late_list") ?: JSONArray()
        val lateNames = mutableListOf<String>()
        for (i in 0 until late.length()) { val o = late.getJSONObject(i); val k = o.optString("name"); curL.add(k); if (k !in oldL) lateNames.add(o.optString("name")) }
        st.put("n_late_" + day, curL.joinToString("|"))
        if (lateNames.isNotEmpty() && !first) Notifier.alert(this, Notifier.ATTENDANCE, 101, if (lateNames.size == 1) "تأخر موظف" else "تأخر ${lateNames.size} موظفين", lateNames.take(4).joinToString("، "))
        // انصرافات جديدة اليوم (ميزة جديدة: متابعة الانصراف مثل التأخر تماماً)
        val oldO = seen(st, "n_left_" + day); val curO = mutableSetOf<String>()
        val left = now.optJSONArray("left_list") ?: JSONArray()
        val leftNames = mutableListOf<String>()
        for (i in 0 until left.length()) { val o = left.getJSONObject(i); val k = o.optString("name"); curO.add(k); if (k !in oldO) leftNames.add(o.optString("name")) }
        st.put("n_left_" + day, curO.joinToString("|"))
        if (leftNames.isNotEmpty() && !first) Notifier.alert(this, Notifier.ATTENDANCE, 103, if (leftNames.size == 1) "انصرف موظف" else "انصرف ${leftNames.size} موظفين", leftNames.take(4).joinToString("، "))
    }

    private fun actionIntent(id: Int, act: String, reqCode: Int, what: String = "requests", nid: Int = 100): PendingIntent {
        val i = Intent(this, NotifyActionReceiver::class.java).putExtra("id", id).putExtra("act", act).putExtra("what", what).putExtra("nid", nid)
        return PendingIntent.getBroadcast(this, reqCode, i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, i: Intent) { if (i.action == Intent.ACTION_BOOT_COMPLETED) Notifier.start(c) }
}
