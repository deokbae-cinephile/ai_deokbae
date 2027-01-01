package io.github.deokbae

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import java.net.HttpURLConnection
import java.net.URL
import java.time.LocalDateTime
import kotlin.concurrent.thread
import org.json.JSONException
import org.json.JSONObject

/** 홈 화면 위젯: 얼굴과 덕배의 한마디, 위 귀퉁이에 날씨와 할 일. 어디를 눌러도 앱이 열리며 바로 듣는다 */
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

    /** 크기를 바꾸면 줄도 다시 나눈다 */
    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle) = show(context)

    companion object {
        private fun saved(context: Context) = context.getSharedPreferences("widget", Context.MODE_PRIVATE)

        /** 맥에서 오늘을 받아 그린다. 맥이 꺼져 있으면 마지막으로 받은 것을 둔다. 먼저 물은 답이 나중 것을 덮지 않게 한 번에 하나씩 한다 */
        @Synchronized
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
            return Today(
                List(events.length()) { events.getJSONObject(it) }.map { Event(it.getString("date"), it.optString("time"), it.getString("name")) },
                (0 until todos.length()).count { !todos.getJSONObject(it).getBoolean("done") },
                json.optJSONObject("weather")?.let(::weather),
            )
        }

        private fun weather(json: JSONObject): Weather {
            val hours = json.getJSONArray("hours")
            return Weather(
                json.getString("date"),
                json.getInt("low"),
                json.getInt("high"),
                json.optInt("rain"),
                json.getString("sky"),
                List(hours.length()) { hours.getJSONObject(it) }.map { Hour(it.getInt("hour"), it.getInt("temp"), it.getString("sky")) },
            )
        }

        private fun show(context: Context) {
            val now = LocalDateTime.now()
            val manager = AppWidgetManager.getInstance(context)
            val widget = ComponentName(context, TodayWidget::class.java)
            val views = RemoteViews(context.packageName, R.layout.widget)
            val today = saved(context).getString("today", null)?.let { runCatching { parse(it) }.getOrNull() }
            val words = today?.let { say(it, now) } ?: context.getString(R.string.widget_waiting)
            // 위젯이 여러 개면 가장 좁은 것에 맞춰 줄을 바꾼다
            val width = manager.getAppWidgetIds(widget).map { manager.getAppWidgetOptions(it).getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH) }.filter { it > 0 }.minOrNull() ?: 300
            val pen = Pen(context, width - 28)
            views.setImageViewBitmap(R.id.say, pen.write(words, 22f, R.color.ink))
            val sky = today?.let { skyNow(it, now) }
            views.setViewVisibility(R.id.weather, if (sky == null) View.INVISIBLE else View.VISIBLE)
            if (sky != null) {
                views.setImageViewBitmap(R.id.temp, pen.write(context.getString(R.string.degree, sky.temp), 33f, R.color.ink))
                views.setImageViewBitmap(R.id.sky, pen.write(sky.sky, 14f, R.color.soft))
            }
            val todos = count(today?.openTodos ?: 0)
            views.setViewVisibility(R.id.todo, if (today == null) View.INVISIBLE else View.VISIBLE)
            views.setImageViewBitmap(R.id.count, pen.write(todos, 33f, R.color.ink))
            views.setImageViewBitmap(R.id.todo_name, pen.write(context.getString(R.string.todo), 14f, R.color.soft))
            // 그림으로 그린 글을 화면 낭독기가 읽을 수 있게 한다
            val read = listOfNotNull(words, sky?.let { "${it.sky} ${it.temp}도" }, today?.let { "할 일 ${it.openTodos}개" }, context.getString(R.string.speak))
            views.setContentDescription(android.R.id.background, read.joinToString(". "))
            val open = Intent(context, MainActivity::class.java).setAction(MainActivity.LISTEN)
            views.setOnClickPendingIntent(
                android.R.id.background,
                PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE),
            )
            manager.updateAppWidget(widget, views)
        }
    }
}
