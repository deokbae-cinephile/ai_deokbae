package io.github.deokbae

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDate
import kotlin.concurrent.thread
import org.json.JSONException
import org.json.JSONObject

/** 홈 화면 위젯: 왼쪽에 얼굴, 오른쪽에 오늘. 어디를 눌러도 앱이 열리며 바로 듣는다 */
class TodayWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        show(context)
        val pending = goAsync()
        thread {
            try {
                refresh(context)
            } finally {
                pending.finish()
            }
        }
    }

    companion object {
        private fun saved(context: Context) = context.getSharedPreferences("widget", Context.MODE_PRIVATE)

        /** 맥에서 오늘을 받아 그린다. 맥이 꺼져 있으면 마지막으로 받은 것을 둔다 */
        fun refresh(context: Context) {
            val connection = URL("${BuildConfig.URL}/api/today").openConnection() as HttpURLConnection
            try {
                connection.connectTimeout = 4000
                connection.readTimeout = 5000
                val body = connection.inputStream.bufferedReader().use { it.readText() }
                parse(body)
                saved(context).edit().putString("today", body).apply()
            } catch (_: java.io.IOException) {
            } catch (_: JSONException) {
            } finally {
                connection.disconnect()
            }
            show(context)
        }

        private fun parse(body: String): Today {
            val json = JSONObject(body)
            val events = json.getJSONArray("events")
            val todos = json.getJSONArray("todos")
            val sky = json.optJSONObject("weather")
            return Today(
                List(events.length()) { events.getJSONObject(it) }.map { Event(it.getString("date"), it.optString("time"), it.getString("name")) },
                (0 until todos.length()).count { !todos.getJSONObject(it).getBoolean("done") },
                sky?.let { "${it.getString("sky")} ${it.getInt("low")}~${it.getInt("high")}도" },
            )
        }

        private fun show(context: Context) {
            val now = LocalDate.now()
            val views = RemoteViews(context.packageName, R.layout.widget)
            views.setTextViewText(R.id.date, title(now))
            val text = saved(context).getString("today", null)?.let { body -> runCatching { lines(parse(body), now).joinToString("\n") }.getOrNull() }
            views.setTextViewText(R.id.lines, text ?: context.getString(R.string.widget_waiting))
            val open = Intent(context, MainActivity::class.java).setAction(MainActivity.LISTEN)
            views.setOnClickPendingIntent(
                android.R.id.background,
                PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE),
            )
            AppWidgetManager.getInstance(context).updateAppWidget(ComponentName(context, TodayWidget::class.java), views)
        }
    }
}
