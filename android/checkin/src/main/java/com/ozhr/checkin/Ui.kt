package com.ozhr.checkin

import android.app.Activity
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.Shader
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView

/** نفس نظام التصميم الزجاجي-الداكن المستعمل بتطبيق المدير، لكن بلمسة برونزية (AUREX HR PRO) بدل
 * الليموني/البنفسجي — ليبقى شكل تطبيق الحضور مألوفاً للموظف لكن مميَّزاً بالألوان. */
object C {
    const val BG0 = 0xFF0F2A43.toInt(); const val BG1 = 0xFF13324F.toInt()
    const val INK = 0xFFF4F6F8.toInt(); const val MUTED = 0xFF5FD0C2.toInt()
    const val DARKTXT = 0xFF2a1f14.toInt()
    const val BRONZE = 0xFF9a6a3c.toInt(); const val BRONZE_D = 0xFF5c3e22.toInt()
    const val CARD = 0xE62a1f14.toInt(); const val EDGE = 0x1FFFFFFF.toInt()
    const val GREEN = 0xFF7CFFB0.toInt(); const val GREEN_BG = 0xFF13311F.toInt()
    const val RED = 0xFFFF8A8A.toInt(); const val RED_BG = 0xFF3A1414.toInt()
    const val WHITE = Color.WHITE
}

fun Context.dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

/** يمنع لقطات الشاشة وصورة التطبيق في قائمة التطبيقات الأخيرة. */
fun Activity.secureWindow() { window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE) }

class GlassBackground(c: Context) : View(c) {
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)
    override fun onDraw(cv: Canvas) {
        val w = width.toFloat(); val h = height.toFloat()
        p.shader = LinearGradient(0f, 0f, w * 0.25f, h, intArrayOf(C.BG1, C.BG0, 0xFF0A1E31.toInt()), null, Shader.TileMode.CLAMP)
        cv.drawRect(0f, 0f, w, h, p)
        fun blob(x: Float, y: Float, r: Float, col: Int) {
            p.shader = RadialGradient(x, y, r, col, col and 0x00FFFFFF, Shader.TileMode.CLAMP); cv.drawCircle(x, y, r, p)
        }
        blob(w * 0.1f, h * 0.06f, w * 0.65f, 0x3D9a6a3c.toInt()); blob(w * 0.95f, h * 0.4f, w * 0.75f, 0x4Dc9a06e.toInt())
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

fun Context.text(t: String, size: Float = 14f, color: Int = C.INK, bold: Boolean = false): TextView = TextView(this).apply {
    text = t; textSize = size; setTextColor(color); if (bold) typeface = Typeface.DEFAULT_BOLD; textDirection = View.TEXT_DIRECTION_RTL
}

/** شعار صغير بحرفين فوق خلفية برونزية داكنة. */
fun Context.logo(size: Int = 44): TextView = text("AX", size * 0.3f, C.INK, true).apply {
    gravity = Gravity.CENTER; background = solid(0x40FFFFFF.toInt(), size / 3); layoutParams = LinearLayout.LayoutParams(dp(size), dp(size))
}

fun Context.header(title: String, sub: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(20), dp(40), dp(20), dp(10))
    addView(logo(46))
    addView(LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, 0, 0)
        addView(text(title, 22f, C.INK, true)); if (sub.isNotEmpty()) addView(text(sub, 12.5f, C.MUTED))
    })
}

fun Context.section(title: String, hint: String = ""): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; setPadding(dp(22), dp(14), dp(22), dp(2))
    addView(text(title, 15f, C.INK, true)); if (hint.isNotEmpty()) addView(text(hint, 12f, C.MUTED))
}

fun Context.card(): LinearLayout = LinearLayout(this).apply {
    orientation = LinearLayout.VERTICAL; background = glass(); elevation = dp(3).toFloat(); setPadding(dp(16), dp(13), dp(16), dp(13))
    layoutParams = LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(16), dp(6), dp(16), dp(6)) }
}

/** زر كبير مستدير. kind: 0 أساسي برونزي، 1 ثانوي زجاجي شفاف، 2 خطر (أحمر داكن)، 3 موافقة (أخضر داكن). */
fun Context.button(t: String, kind: Int = 0, onClick: () -> Unit): Button = Button(this).apply {
    text = t; isAllCaps = false; textSize = 15f; typeface = Typeface.DEFAULT_BOLD; stateListAnimator = null
    when (kind) {
        0 -> { setTextColor(C.INK); background = solid(C.BRONZE, 16); elevation = dp(2).toFloat() }
        1 -> { setTextColor(C.INK); background = glass(16) }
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
