package com.ozhr.mobile

import android.app.Activity
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RadialGradient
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

/** نظام التصميم الداكن (زجاجي-مالي الطابع): خلفية خضراء-سوداء عميقة، وبطاقتان لونيتان رئيسيتان —
 * ليموني (LIME) وبنفسجي فاتح (LAVENDER) — فوق بطاقات زجاجية داكنة شبه شفافة. */
object C {
    const val BG0 = 0xFF0F2A43.toInt(); const val BG1 = 0xFF13324F.toInt()               // خلفية الشاشة
    const val INK = 0xFFF4F6F8.toInt(); const val MUTED = 0xFFA9BACB.toInt()               // نص فاتح / نص ثانوي
    const val DARKTXT = 0xFF08201F.toInt()                                                 // نص داكن فوق الألوان الفاتحة (ليموني/بنفسجي)
    const val LIME = 0xFF5FD0C2.toInt(); const val LAVENDER = 0xFFCDEBE7.toInt()           // اللونان المميزان
    const val CARD = 0xE61B3D5C.toInt(); const val EDGE = 0x1FFFFFFF.toInt()               // بطاقة زجاجية داكنة وحدّها
    const val GREEN = 0xFF7CFFB0.toInt(); const val GREEN_BG = 0xFF13311F.toInt()          // موجود/موافقة
    const val RED = 0xFFFF8A8A.toInt(); const val RED_BG = 0xFF3A1414.toInt()              // غائب/رفض
    const val AMBER = 0xFFFFC56B.toInt(); const val AMBER_BG = 0xFF3A2B0E.toInt()          // متأخر
    const val LAV_BG = 0xFF1B3D5C.toInt()                                                  // انصرف (تدرّج بنفسجي داكن)
    const val WHITE = Color.WHITE
}

fun Context.dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

/** يمنع لقطات الشاشة وصورة التطبيق في قائمة التطبيقات الأخيرة. */
fun Activity.secureWindow() { window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE) }

/** خلفية داكنة: تدرّج أخضر-أسود عميق + كرات توهّج ليموني/بنفسجي ناعمة خلف البطاقات الزجاجية. */
class GlassBackground(c: Context) : View(c) {
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)
    override fun onDraw(cv: Canvas) {
        val w = width.toFloat(); val h = height.toFloat()
        p.shader = LinearGradient(0f, 0f, w * 0.25f, h, intArrayOf(C.BG1, C.BG0, 0xFF0A1E31.toInt()), null, Shader.TileMode.CLAMP)
        cv.drawRect(0f, 0f, w, h, p)
        fun blob(x: Float, y: Float, r: Float, col: Int) {
            p.shader = RadialGradient(x, y, r, col, col and 0x00FFFFFF, Shader.TileMode.CLAMP); cv.drawCircle(x, y, r, p)
        }
        blob(w * 0.1f, h * 0.06f, w * 0.65f, 0x1F5FD0C2.toInt()); blob(w * 0.95f, h * 0.4f, w * 0.75f, 0x1F0E7C74.toInt()); blob(w * 0.15f, h * 0.92f, w * 0.8f, 0x1A5FD0C2.toInt())
    }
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
fun Context.gradient(r: Int = 16): GradientDrawable = GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, intArrayOf(C.LIME, C.LAVENDER)).apply { cornerRadius = dp(r).toFloat() }

fun Context.text(t: String, size: Float = 14f, color: Int = C.INK, bold: Boolean = false): TextView = TextView(this).apply {
    text = t; textSize = size; setTextColor(color); if (bold) typeface = Typeface.DEFAULT_BOLD; textDirection = View.TEXT_DIRECTION_RTL
}

fun Context.icon(res: Int, tint: Int, size: Int = 22): ImageView = ImageView(this).apply {
    setImageResource(res); setColorFilter(tint); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
}

/** زر أيقونة دائري داكن بزاوية الشاشة (رجوع / قائمة) — يطابق الزوايا الدائرية بتصميم المرجع. */
fun Context.circleIcon(res: Int, tint: Int = C.INK, size: Int = 40, onClick: (() -> Unit)? = null): FrameLayout = FrameLayout(this).apply {
    background = solid(0x40FFFFFF.toInt(), size / 2)
    layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
    addView(icon(res, tint, (size * 0.5).toInt()).apply { layoutParams = FrameLayout.LayoutParams(dp((size * 0.5).toInt()), dp((size * 0.5).toInt()), Gravity.CENTER) })
    isClickable = onClick != null; onClick?.let { setOnClickListener { it() } }
}

/** شعار OZ: شارة داكنة صغيرة بحرفين ليمونيين، بدل الشارة المتدرجة بالتصميم القديم. */
fun Context.logo(size: Int = 44): TextView = text("OZ", size * 0.34f, C.LIME, true).apply {
    gravity = Gravity.CENTER; background = solid(0x40FFFFFF.toInt(), size / 3); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
}

/** رأس الصفحة الكلاسيكي (شعار + عنوان + سطر فرعي) — تستعمله شاشتا القفل والربط. */
fun Context.header(title: String, sub: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(20), dp(40), dp(20), dp(10))
    addView(logo(46))
    addView(LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, 0, 0)
        addView(text(title, 22f, C.INK, true)); if (sub.isNotEmpty()) addView(text(sub, 12.5f, C.MUTED))
    })
}

/** شريط علوي بأسلوب الصورة المرجعية: دائرة يمين (رجوع أو الشعار) وعنوان بالمنتصف ودائرة يسار (قائمة سريعة). */
fun Context.topBar(title: String, showBack: Boolean, onBack: () -> Unit, onMenu: () -> Unit): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(18), dp(34), dp(18), dp(8))
    addView(if (showBack) circleIcon(R.drawable.ic_home, C.INK, 42) { onBack() } else logo(42))
    addView(text(title, 19f, C.INK, true).apply { layoutParams = LinearLayout.LayoutParams(0, -2, 1f); setPadding(dp(12), 0, dp(12), 0) })
    addView(circleIcon(R.drawable.ic_gear, C.INK, 42) { onMenu() })
}

fun Context.section(title: String, hint: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; setPadding(dp(22), dp(14), dp(22), dp(2))
    addView(text(title, 15f, C.INK, true)); if (hint.isNotEmpty()) addView(text(hint, 12f, C.MUTED))
}

fun Context.card(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = glass(); elevation = dp(3).toFloat(); setPadding(dp(16), dp(13), dp(16), dp(13))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
}

/** زر كبير مستدير بأسلوب "Withdraw / Deposit" بالصورة المرجعية: تعبئة لونية صريحة ونص داكن فوقها.
 * kind: 0 أساسي ليموني، 1 ثانوي زجاجي شفاف (حدّ فاتح)، 2 خطر (أحمر داكن)، 3 موافقة (أخضر داكن)، 4 بنفسجي مميّز. */
fun Context.button(t: String, kind: Int = 0, onClick: () -> Unit): Button = Button(this).apply {
    text = t; isAllCaps = false; textSize = 15f; typeface = Typeface.DEFAULT_BOLD; stateListAnimator = null
    when (kind) {
        0 -> { setTextColor(C.DARKTXT); background = solid(C.LIME, 16); elevation = dp(2).toFloat() }                                   // أساسي ليموني
        1 -> { setTextColor(C.INK); background = glass(16) }                                                                              // ثانوي زجاجي
        2 -> { setTextColor(C.RED); background = solid(C.RED_BG, 16) }                                                                   // خطر
        3 -> { setTextColor(C.GREEN); background = solid(C.GREEN_BG, 16) }                                                               // موافقة
        else -> { setTextColor(C.DARKTXT); background = solid(C.LAVENDER, 16); elevation = dp(2).toFloat() }                             // بنفسجي مميّز
    }
    layoutParams = LinearLayout.LayoutParams(-1, dp(50)).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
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

fun Context.row(vararg v: View): LinearLayout = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; v.forEach { addView(it) } }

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
        p.color = progress; cv.drawArc(r, -90f, 360f * (percent / 100f), false, p)
    }
}

/** بطاقة الدونات الكاملة: مربّع كبير بلون مميّز، نسبة بالمنتصف، وعنوان فوق مثل "Monthly Limit". */
fun Context.ringCard(title: String, percent: Int, sub: String, bg: Int = C.LAVENDER, trackOnBg: Int = 0x332A1F40, progressOnBg: Int = C.DARKTXT): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = solid(bg, 26); setPadding(dp(20), dp(18), dp(20), dp(18))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
    addView(row(text(title, 15.5f, C.DARKTXT, true), spacer(), icon(R.drawable.ic_chart, C.DARKTXT, 20)))
    addView(FrameLayout(context).apply {
        layoutParams = LinearLayout.LayoutParams(dp(168), dp(168)).apply { gravity = Gravity.CENTER; topMargin = dp(14); bottomMargin = dp(10) }
        addView(RingView(context, percent, trackOnBg, progressOnBg), FrameLayout.LayoutParams(-1, -1))
        addView(text("$percent%", 30f, C.DARKTXT, true).apply { layoutParams = FrameLayout.LayoutParams(-2, -2, Gravity.CENTER) })
    })
    addView(text(sub, 13f, C.DARKTXT).apply { gravity = Gravity.CENTER })
}
