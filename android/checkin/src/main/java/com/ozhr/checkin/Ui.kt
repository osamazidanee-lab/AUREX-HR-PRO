package com.ozhr.checkin

import android.app.Activity
import android.content.Context
import android.content.res.Configuration
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** هوية AUREX HR PRO: كحلي وأخضر مزرق، بوضعين نهاري وليلي حسب إعداد الجوال. */
object C {
    @Volatile var night = false
    private fun pick(l: Long, d: Long): Int = (if (night) d else l).toInt()
    val BG0: Int get() = pick(0xFFF4F6F8, 0xFF0B1520)
    val INK: Int get() = pick(0xFF17222D, 0xFFE8EEF4)
    val MUTED: Int get() = pick(0xFF55636F, 0xFF9FB1C2)
    val NAVY: Int get() = pick(0xFF0F2A43, 0xFF16304A)
    val CARD: Int get() = pick(0xFFFFFFFF, 0xFF142433)
    val EDGE: Int get() = pick(0xFFDCE2E8, 0xFF263B4F)
    val GREEN: Int get() = pick(0xFF0B625C, 0xFF8FE0C4)
    val GREEN_BG: Int get() = pick(0xFFE1F3F1, 0xFF123B36)
    val RED: Int get() = pick(0xFF9C2B27, 0xFFFFA39E)
    val RED_BG: Int get() = pick(0xFFFBE5E4, 0xFF3F1B1B)
    val BRONZE: Int get() = pick(0xFF0E7C74, 0xFF0E7C74)
    val PILL: Int get() = pick(0xFFCDEBE7, 0xFF1D4A4A)
    const val WHITE = Color.WHITE
    const val ON_NAVY = 0xFFB8C7D6.toInt()
    const val MINT = 0xFF5FD0C2.toInt()
}

fun Context.dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

/** يمنع لقطات الشاشة، ويضبط الوضع الليلي ولون شريط الحالة قبل بناء الواجهة. */
fun Activity.secureWindow() {
    window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
    C.night = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
    window.statusBarColor = C.NAVY
}

class GlassBackground(c: Context) : View(c) {
    override fun onDraw(cv: Canvas) { cv.drawColor(C.BG0) }
}

fun Context.glassRoot(content: View): FrameLayout = FrameLayout(this).apply {
    layoutDirection = View.LAYOUT_DIRECTION_RTL
    addView(GlassBackground(context), FrameLayout.LayoutParams(-1, -1)); addView(content, FrameLayout.LayoutParams(-1, -1))
}

fun Context.glass(radius: Int = 22, fill: Int = C.CARD): GradientDrawable = GradientDrawable().apply {
    setColor(fill); cornerRadius = dp(radius).toFloat(); setStroke(dp(1), C.EDGE)
}

fun Context.solid(color: Int, radius: Int = 16): GradientDrawable = GradientDrawable().apply { setColor(color); cornerRadius = dp(radius).toFloat() }

fun Context.text(t: String, size: Float = 14f, color: Int = C.INK, bold: Boolean = false): TextView = TextView(this).apply {
    text = t; textSize = size; setTextColor(color); if (bold) typeface = Typeface.DEFAULT_BOLD; textDirection = View.TEXT_DIRECTION_RTL
}

fun Context.headerBg(): GradientDrawable = GradientDrawable().apply {
    setColor(C.NAVY); val r = dp(28).toFloat(); cornerRadii = floatArrayOf(0f, 0f, 0f, 0f, r, r, r, r)
}

fun Context.logo(size: Int = 44): ImageView = ImageView(this).apply { setImageResource(R.drawable.ic_launcher); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size)) }

fun Context.header(title: String, sub: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(20), dp(24), dp(20), dp(22)); background = headerBg()
    addView(logo(46))
    addView(LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(12), 0)
        addView(text(title, 20f, C.WHITE, true)); if (sub.isNotEmpty()) addView(text(sub, 12.5f, C.ON_NAVY))
    })
}

fun Context.section(title: String, hint: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; setPadding(dp(22), dp(14), dp(22), dp(2))
    addView(text(title, 15f, C.INK, true)); if (hint.isNotEmpty()) addView(text(hint, 12f, C.MUTED))
}

fun Context.card(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = glass(20); setPadding(dp(16), dp(13), dp(16), dp(13))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
}

/** زر كبير مستدير. kind: 0 أساسي برونزي، 1 ثانوي زجاجي شفاف، 2 خطر (أحمر داكن)، 3 موافقة (أخضر داكن). */
fun Context.button(t: String, kind: Int = 0, onClick: () -> Unit): Button = Button(this).apply {
    text = t; isAllCaps = false; textSize = 15f; typeface = Typeface.DEFAULT_BOLD; stateListAnimator = null
    when (kind) {
        0 -> { setTextColor(C.WHITE); background = solid(C.BRONZE, 27) }
        1 -> { setTextColor(C.INK); background = glass(27) }
        2 -> { setTextColor(C.RED); background = solid(C.RED_BG, 16) }
        else -> { setTextColor(C.GREEN); background = solid(C.GREEN_BG, 16) }
    }
    layoutParams = LinearLayout.LayoutParams(-1, dp(54)).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
    setOnClickListener { onClick() }
}

fun Context.input(hint: String, password: Boolean = false): EditText = EditText(this).apply {
    this.hint = hint; setSingleLine(); setPadding(dp(16), 0, dp(16), 0); setTextColor(C.INK); setHintTextColor(C.MUTED); background = glass(16)
    inputType = if (password) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT
    layoutParams = LinearLayout.LayoutParams(-1, dp(52)).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
    textDirection = View.TEXT_DIRECTION_LTR; gravity = Gravity.START or Gravity.CENTER_VERTICAL
}
