package com.ozhr.mobile

import android.app.Activity
import android.content.Context
import android.content.res.Configuration
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView

/** AUREX المدير: بنفسجي وملوّن، بوضعين نهاري وليلي. */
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
    val LIME: Int get() = pick(0xFF4F7CFF, 0xFF9DB8FF)
    val LAVENDER: Int get() = pick(0xFF1D4ED8, 0xFF93C5FD)
    val DARKTXT: Int get() = pick(0xFFFFFFFF, 0xFF17102E)
    val AMBER: Int get() = pick(0xFF92400E, 0xFFFCD34D)
    val AMBER_BG: Int get() = pick(0xFFFEF3C7, 0xFF3F2D07)
    val LAV_BG: Int get() = pick(0xFFDBEAFE, 0xFF1B2A4D)
    val PILL: Int get() = pick(0xFFE6EEFF, 0xFF1F3260)
    const val WHITE = Color.WHITE
    const val ON_NAVY = 0xFFEAF3FF.toInt()
    const val MINT = 0xFF6EE7B7.toInt()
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

/** بطاقة ثنائية اللون (ليموني ← بنفسجي)، تُستعمل للتمييز: المجموع الصافي، نسبة الحضور، إلخ. */
fun Context.gradient(r: Int = 16): GradientDrawable = solid(C.LAVENDER, r)

fun Context.text(t: String, size: Float = 14f, color: Int = C.INK, bold: Boolean = false): TextView = TextView(this).apply {
    text = t; textSize = size; setTextColor(color); if (bold) typeface = Typeface.DEFAULT_BOLD; textDirection = View.TEXT_DIRECTION_RTL
}

fun Context.icon(res: Int, tint: Int, size: Int = 22): ImageView = ImageView(this).apply {
    setImageResource(res); setColorFilter(tint); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
}

/** زر أيقونة دائري داكن بزاوية الشاشة (رجوع / قائمة) — يطابق الزوايا الدائرية بتصميم المرجع. */
fun Context.circleIcon(res: Int, tint: Int = C.INK, size: Int = 40, onClick: (() -> Unit)? = null): FrameLayout = FrameLayout(this).apply {
    background = solid(C.CARD, size / 2); elevation = dp(3).toFloat()
    layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
    addView(icon(res, tint, (size * 0.5).toInt()).apply { layoutParams = FrameLayout.LayoutParams(dp((size * 0.5).toInt()), dp((size * 0.5).toInt()), Gravity.CENTER) })
    isClickable = onClick != null; onClick?.let { setOnClickListener { it() } }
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

/** الشريط العلوي: رأس كحلي بزوايا سفلية، مع العنوان وسطر فرعي. */
fun Context.topBar(title: String, sub: String, showBack: Boolean, onBack: () -> Unit, onMenu: () -> Unit): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(18), dp(20), dp(18), dp(20)); background = headerBg()
    addView(if (showBack) circleIcon(R.drawable.ic_home, C.INK, 44) { onBack() } else logo(44))
    addView(LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(12), 0); layoutParams = LinearLayout.LayoutParams(0, -2, 1f)
        addView(text(title, 20f, C.INK, true)); addView(text(sub, 12f, C.MUTED))
    })
    addView(circleIcon(R.drawable.ic_gear, C.INK, 44) { onMenu() })
}

fun Context.section(title: String, hint: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; setPadding(dp(22), dp(14), dp(22), dp(2))
    addView(text(title, 17f, C.INK, true)); if (hint.isNotEmpty()) addView(text(hint, 12f, C.MUTED))
}

fun Context.card(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = solid(C.CARD, 24); elevation = dp(3).toFloat(); setPadding(dp(18), dp(15), dp(18), dp(15))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(7), dp(16), dp(7)) }
}

/** زر كبير مستدير بأسلوب "Withdraw / Deposit" بالصورة المرجعية: تعبئة لونية صريحة ونص داكن فوقها.
 * kind: 0 أساسي ليموني، 1 ثانوي زجاجي شفاف (حدّ فاتح)، 2 خطر (أحمر داكن)، 3 موافقة (أخضر داكن)، 4 بنفسجي مميّز. */
fun Context.button(t: String, kind: Int = 0, onClick: () -> Unit): Button = Button(this).apply {
    text = t; isAllCaps = false; textSize = 15f; typeface = Typeface.DEFAULT_BOLD; stateListAnimator = null
    when (kind) {
        0 -> { setTextColor(C.WHITE); background = grad(C.NAVY, C.NAVY2, 28) }                                   // أساسي ليموني
        1 -> { setTextColor(C.INK); background = glass(26) }                                                                              // ثانوي زجاجي
        2 -> { setTextColor(C.RED); background = solid(C.RED_BG, 26) }                                                                   // خطر
        3 -> { setTextColor(C.GREEN); background = solid(C.GREEN_BG, 26) }                                                               // موافقة
        else -> { setTextColor(C.WHITE); background = grad(0xFF1D4ED8.toInt(), 0xFF0369A1.toInt(), 28) }                             // بنفسجي مميّز
    }
    layoutParams = LinearLayout.LayoutParams(-1, dp(52)).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
    setOnClickListener { onClick() }
}

fun Context.input(hint: String, password: Boolean = false): EditText = EditText(this).apply {
    this.hint = hint; setSingleLine(); setPadding(dp(16), 0, dp(16), 0); setTextColor(C.INK); setHintTextColor(C.MUTED); background = glass(16)
    inputType = if (password) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT
    layoutParams = LinearLayout.LayoutParams(-1, dp(52)).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
    textDirection = View.TEXT_DIRECTION_LTR; gravity = Gravity.START or Gravity.CENTER_VERTICAL
}

fun Context.chip(t: String, fg: Int, bgc: Int): TextView = text(t, 12f, fg, true).apply { background = solid(bgc, 20); setPadding(dp(11), dp(4), dp(11), dp(4)) }

/** شريحة تصفية قابلة للنقر (مختارة = تعبئة ليمونية بنص داكن). */
fun Context.filterChip(t: String, on: Boolean, click: () -> Unit): TextView = text(t, 13f, if (on) C.DARKTXT else C.INK, true).apply {
    background = if (on) solid(C.LIME, 20) else glass(20); setPadding(dp(14), dp(7), dp(14), dp(7)); setOnClickListener { click() }
    layoutParams = LinearLayout.LayoutParams(-2, -2).apply { setMargins(dp(4), dp(4), dp(4), dp(4)) }
}

fun Context.row(vararg v: View): LinearLayout = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; isBaselineAligned = false; v.forEach { addView(it) } }

fun Context.spacer(): View = View(this).apply { layoutParams = LinearLayout.LayoutParams(0, 1, 1f) }

fun ViewGroup.addAll(vararg v: View) { v.forEach { addView(it) } }

/** رسالة توضيحية عند عدم وجود بيانات. */
fun Context.empty(icon: Int, title: String, hint: String): LinearLayout = card().apply {
    gravity = Gravity.CENTER; setPadding(dp(20), dp(28), dp(20), dp(28))
    addView(icon(icon, C.LIME, 36)); addView(text(title, 15f, C.INK, true).apply { gravity = Gravity.CENTER; setPadding(0, dp(8), 0, 0) })
    addView(text(hint, 12.5f, C.MUTED).apply { gravity = Gravity.CENTER })
}

/** مؤشر دائري (دونات) بنسبة مئوية بالمنتصف — بنفس أسلوب بطاقة "Monthly Limit" بالصورة المرجعية. */
class RingView(c: Context, private var percent: Int, private val track: Int, private val progress: Int) : View(c) {
    private val p = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeCap = Paint.Cap.ROUND }
    fun setPercent(v: Int) { percent = v.coerceIn(0, 100); invalidate() }
    override fun onDraw(cv: Canvas) {
        val stroke = context.dp(14).toFloat(); val pad = stroke / 2 + context.dp(2)
        val r = RectF(pad, pad, width - pad, height - pad)
        p.strokeWidth = stroke; p.color = track; cv.drawArc(r, -90f, 360f, false, p)
        p.shader = android.graphics.SweepGradient(width / 2f, height / 2f, intArrayOf(C.NAVY, C.NAVY2, C.NAVY), null)
        cv.save(); cv.rotate(-90f, width / 2f, height / 2f); cv.drawArc(r, 0f, 360f * (percent / 100f), false, p); cv.restore(); p.shader = null
    }
}

/** بطاقة الدونات: تدرّج لوني ونسبة كبيرة بالمنتصف. */
fun Context.ringCard(title: String, percent: Int, sub: String): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = solid(C.CARD, 28); elevation = dp(4).toFloat(); setPadding(dp(20), dp(18), dp(20), dp(18))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(8), dp(16), dp(8)) }
    addView(row(text(title, 16f, C.INK, true), spacer(), icon(R.drawable.ic_chart, C.NAVY, 22)))
    addView(FrameLayout(context).apply {
        layoutParams = LinearLayout.LayoutParams(dp(168), dp(168)).apply { gravity = Gravity.CENTER; topMargin = dp(14); bottomMargin = dp(10) }
        addView(RingView(context, percent, C.EDGE, C.NAVY), FrameLayout.LayoutParams(-1, -1))
        addView(text("$percent%", 32f, C.INK, true).apply { layoutParams = FrameLayout.LayoutParams(-2, -2, Gravity.CENTER) })
    })
    addView(text(sub, 13f, C.MUTED).apply { gravity = Gravity.CENTER })
}

/** أيقونة داخل دائرة ملوّنة. */
fun Context.badge(res: Int, fg: Int, bg: Int, size: Int = 42): FrameLayout = FrameLayout(this).apply {
    background = solid(bg, size / 2); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
    addView(icon(res, fg, size / 2), FrameLayout.LayoutParams(dp(size / 2), dp(size / 2), Gravity.CENTER))
}
