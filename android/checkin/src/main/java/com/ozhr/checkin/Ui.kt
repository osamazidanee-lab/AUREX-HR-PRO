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

/** AUREX الموظف: أخضر مزرق وأزرق وملوّن، بوضعين نهاري وليلي. */
object C {
    @Volatile var night = false
    private fun pick(l: Long, d: Long): Int = (if (night) d else l).toInt()
    val BG0: Int get() = pick(0xFFF2F8FF, 0xFF0A1424)
    val INK: Int get() = pick(0xFF14223F, 0xFFEAF2FF)
    val MUTED: Int get() = pick(0xFF6A7A99, 0xFFA3B4D4)
    val NAVY: Int get() = pick(0xFF5B8CFF, 0xFF3A63D6)
    val NAVY2: Int get() = pick(0xFF37D9C0, 0xFF1FA891)
    val CARD: Int get() = pick(0xFFFFFFFF, 0xFF132038)
    val EDGE: Int get() = pick(0xFFE1ECFA, 0xFF22385A)
    val GREEN: Int get() = pick(0xFF047857, 0xFF6EE7B7)
    val GREEN_BG: Int get() = pick(0xFFD1FAE5, 0xFF0F3D30)
    val RED: Int get() = pick(0xFFBE123C, 0xFFFDA4AF)
    val RED_BG: Int get() = pick(0xFFFFE4E9, 0xFF45121F)
    val BRONZE: Int get() = pick(0xFF4F7CFF, 0xFF9DB8FF)
    val PILL: Int get() = pick(0xFFE6EEFF, 0xFF1F3260)
    const val WHITE = Color.WHITE
    const val ON_NAVY = 0xFFEAF3FF.toInt()
    const val MINT = 0xFF99F6E4.toInt()
}

/** تدرّج لوني من زاوية لزاوية. */
fun Context.grad(from: Int, to: Int, radius: Int = 24): GradientDrawable = GradientDrawable(GradientDrawable.Orientation.TL_BR, intArrayOf(from, to)).apply {
    cornerRadius = dp(radius).toFloat()
}

fun Context.dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

/** يمنع لقطات الشاشة، ويضبط الوضع الليلي ولون شريط الحالة قبل بناء الواجهة. */
fun Activity.secureWindow() {
    if (!BuildConfig.DEBUG) window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
    C.night = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
    window.statusBarColor = C.BG0
    if (!C.night) window.decorView.systemUiVisibility = window.decorView.systemUiVisibility or View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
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
    orientation = GradientDrawable.Orientation.TL_BR; colors = if (C.night) intArrayOf(0xFF12264A.toInt(), 0xFF0E2F3C.toInt()) else intArrayOf(0xFFD6E8FF.toInt(), 0xFFDDF6EE.toInt(), 0xFFF4E6FF.toInt()); val r = dp(32).toFloat(); cornerRadii = floatArrayOf(0f, 0f, 0f, 0f, r, r, r, r)
}

fun Context.logo(size: Int = 44): ImageView = ImageView(this).apply { setImageResource(R.drawable.ic_launcher); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size)) }

fun Context.header(title: String, sub: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(20), dp(30), dp(20), dp(30)); background = headerBg()
    addView(logo(46))
    addView(LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(12), 0)
        addView(text(title, 22f, C.INK, true)); if (sub.isNotEmpty()) addView(text(sub, 12.5f, C.MUTED))
    })
}

fun Context.section(title: String, hint: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; setPadding(dp(22), dp(14), dp(22), dp(2))
    addView(text(title, 17f, C.INK, true)); if (hint.isNotEmpty()) addView(text(hint, 12f, C.MUTED))
}

fun Context.card(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = solid(C.CARD, 24); elevation = dp(3).toFloat(); setPadding(dp(18), dp(15), dp(18), dp(15))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(7), dp(16), dp(7)) }
}

/** زر كبير مستدير. kind: 0 أساسي برونزي، 1 ثانوي زجاجي شفاف، 2 خطر (أحمر داكن)، 3 موافقة (أخضر داكن). */
fun Context.button(t: String, kind: Int = 0, onClick: () -> Unit): Button = Button(this).apply {
    text = t; isAllCaps = false; textSize = 15f; typeface = Typeface.DEFAULT_BOLD; stateListAnimator = null
    when (kind) {
        0 -> { setTextColor(C.WHITE); background = grad(C.NAVY, C.NAVY2, 28) }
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

/** زر إجراء كبير ملوّن: عنوان ووصف قصير. */
fun Context.tile(title: String, hint: String, from: Long, to: Long, onClick: () -> Unit): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = grad(from.toInt(), to.toInt(), 26); elevation = dp(4).toFloat()
    setPadding(dp(22), dp(18), dp(22), dp(18))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(7), dp(16), dp(7)) }
    addView(text(title, 19f, C.WHITE, true)); addView(text(hint, 12.5f, C.WHITE).apply { setPadding(0, dp(3), 0, 0) })
    isClickable = true; isFocusable = true; setOnClickListener { onClick() }
}
