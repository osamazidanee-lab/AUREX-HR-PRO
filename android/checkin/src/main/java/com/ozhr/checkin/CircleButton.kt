package com.ozhr.checkin

import android.content.Context
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.Shader
import android.graphics.Typeface
import android.view.MotionEvent
import android.view.View
import android.view.animation.AccelerateDecelerateInterpolator
import android.animation.ValueAnimator

/** دائرة كبيرة (دخول/خروج/عودة): حلقة خارجية نابضة وتدرّج لوني ورمز وكلمة. معطّلة = رمادية. */
class CircleButton(c: Context, private val icon: String, private val label: String, private val c1: Int, private val c2: Int, private val onTap: () -> Unit = {}) : View(c) {
    private val p = Paint(Paint.ANTI_ALIAS_FLAG)
    private var pulse = 0f
    private var down = false
    private val anim = ValueAnimator.ofFloat(0f, 1f).apply {
        duration = 1800; repeatCount = ValueAnimator.INFINITE; repeatMode = ValueAnimator.REVERSE; interpolator = AccelerateDecelerateInterpolator()
        addUpdateListener { pulse = it.animatedValue as Float; invalidate() }
    }
    var on: Boolean = true
        set(v) { field = v; isEnabled = v; if (v) anim.start() else anim.cancel(); invalidate() }

    init { setLayerType(LAYER_TYPE_SOFTWARE, null); isClickable = true; isFocusable = true; contentDescription = label; anim.start() }
    override fun onDetachedFromWindow() { super.onDetachedFromWindow(); anim.cancel() }
    override fun onAttachedToWindow() { super.onAttachedToWindow(); if (on) anim.start() }

    override fun onMeasure(w: Int, h: Int) { val s = context.dp(176); setMeasuredDimension(s, s) }

    override fun onTouchEvent(e: MotionEvent): Boolean {
        if (!isEnabled) return false
        when (e.action) { MotionEvent.ACTION_DOWN -> { down = true; invalidate() }
            MotionEvent.ACTION_UP -> { down = false; invalidate(); performClick() }
            MotionEvent.ACTION_CANCEL -> { down = false; invalidate() } }
        return true
    }

    override fun performClick(): Boolean { super.performClick(); onTap(); return true }

    override fun onDraw(cv: Canvas) {
        val cx = width / 2f; val cy = height / 2f; val r = width * 0.36f
        val a = if (on) c1 else 0xFFB8C2D6.toInt(); val b = if (on) c2 else 0xFF98A4BC.toInt()
        if (on) {  // حلقات النبض
            p.style = Paint.Style.STROKE; p.strokeWidth = context.dp(3).toFloat(); p.shader = null
            p.color = (a and 0x00FFFFFF) or ((70 * (1f - pulse)).toInt() shl 24); cv.drawCircle(cx, cy, r + context.dp(10) + pulse * context.dp(14), p)
            p.color = (a and 0x00FFFFFF) or (40 shl 24); cv.drawCircle(cx, cy, r + context.dp(8), p)
        }
        p.style = Paint.Style.FILL
        p.shader = RadialGradient(cx - r * 0.3f, cy - r * 0.4f, r * 1.6f, intArrayOf(b, a), null, Shader.TileMode.CLAMP)
        val rr = if (down) r * 0.95f else r
        p.setShadowLayer(context.dp(14).toFloat(), 0f, context.dp(6).toFloat(), (a and 0x00FFFFFF) or (90 shl 24)); setLayerType(LAYER_TYPE_SOFTWARE, p)
        cv.drawCircle(cx, cy, rr, p); p.clearShadowLayer(); p.shader = null
        p.color = 0xFFFFFFFF.toInt(); p.textAlign = Paint.Align.CENTER; p.typeface = Typeface.DEFAULT_BOLD
        p.textSize = context.dp(44).toFloat(); cv.drawText(icon, cx, cy - context.dp(2), p)
        p.textSize = context.dp(17).toFloat(); cv.drawText(label, cx, cy + context.dp(32), p)
    }
}
