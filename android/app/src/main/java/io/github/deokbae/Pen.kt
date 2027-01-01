package io.github.deokbae

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.util.TypedValue
import kotlin.math.ceil

/** 갈무리 글꼴로 글을 그린다. 11의 배수 크기에서 가장 또렷하다. maxWidth는 dp */
class Pen(private val context: Context, maxWidth: Int) {
    private val metrics = context.resources.displayMetrics
    private val limit = (maxWidth * metrics.density).toInt().coerceAtLeast(1)
    private val font = context.resources.getFont(R.font.galmuri)

    fun write(words: String, size: Float, color: Int): Bitmap {
        val paint = TextPaint(TextPaint.ANTI_ALIAS_FLAG)
        paint.typeface = font
        paint.color = context.getColor(color)
        paint.textSize = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, size, metrics)
        val width = words.lines().maxOf { ceil(paint.measureText(it)).toInt() }.coerceIn(1, limit)
        val layout = StaticLayout.Builder.obtain(words, 0, words.length, paint, width)
            .setAlignment(Layout.Alignment.ALIGN_CENTER)
            .setLineSpacing(0f, 1.2f)
            .setMaxLines(4)
            .setEllipsize(android.text.TextUtils.TruncateAt.END)
            .build()
        val picture = Bitmap.createBitmap(metrics, width, layout.height, Bitmap.Config.ARGB_8888)
        layout.draw(Canvas(picture))
        return picture
    }
}
