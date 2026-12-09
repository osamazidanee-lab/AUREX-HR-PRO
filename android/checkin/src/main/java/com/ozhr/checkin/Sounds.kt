package com.ozhr.checkin

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer

/** أصوات التطبيق: نغمة لكل حدث، وتتبع صوت الإشعارات في الجوال (لا تعمل بوضع الصامت). */
object Sounds {
    fun play(ctx: Context, res: Int) {
        try {
            val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            val attrs = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
            val mp = MediaPlayer.create(ctx.applicationContext, res, attrs, am.generateAudioSessionId()) ?: return
            mp.setOnCompletionListener { it.release() }
            mp.start()
        } catch (e: Exception) { /* الصوت إضافة لا غنى عنها: أي فشل لا يمنع التسجيل */ }
    }

    fun punchIn(c: Context) = play(c, R.raw.punch_in)
    fun punchOut(c: Context) = play(c, R.raw.punch_out)
    fun approved(c: Context) = play(c, R.raw.approved)
    fun alert(c: Context) = play(c, R.raw.alert)
}
