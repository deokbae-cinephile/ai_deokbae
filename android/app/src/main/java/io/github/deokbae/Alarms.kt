package io.github.deokbae

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.net.Uri
import java.time.LocalDateTime
import java.time.ZoneId
import kotlin.concurrent.thread
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

/** 맥에서 받은 알림을 휴대폰에 미리 맞춰 둔다. 맥이 꺼져도 울린다 */
object Alarms {
    private const val MOST = 100 // 한 앱이 맞출 수 있는 알람 수(500)보다 넉넉히 적게
    private const val SNOOZE_MINUTES = 10L

    private fun kept(context: Context) = context.getSharedPreferences("alarms", Context.MODE_PRIVATE)

    /** 새로 받아 다시 맞춘다. 받지 못하면 지난번 것을 그대로 둔다 */
    @Synchronized
    fun refresh(context: Context) {
        val fresh = try {
            val body = JSONObject(Server.get("/api/alarms"))
            kept(context).edit().putBoolean("locked", body.optBoolean("locked", true)).apply()
            body.getJSONArray("alarms")
        } catch (_: java.io.IOException) {
            return
        } catch (_: JSONException) {
            return
        }
        val old = list(context)
        kept(context).edit().putString("list", fresh.toString()).apply()
        for (i in 0 until old.length()) cancel(context, old.getJSONObject(i))
        arrange(context)
    }

    /** 잠금 화면에서도 들을지. 맥의 설정을 알림과 함께 받아 둔다 */
    fun listensWhenLocked(context: Context) = kept(context).getBoolean("locked", true)

    private fun list(context: Context) = JSONArray(kept(context).getString("list", "[]"))

    /** 받아 둔 것 가운데 앞으로 올 것을 맞춘다. 휴대폰을 다시 켰을 때도 부른다 */
    fun arrange(context: Context) {
        val all = list(context)
        val now = LocalDateTime.now()
        (0 until all.length()).map(all::getJSONObject).filter { LocalDateTime.parse(it.getString("at")) > now }.take(MOST).forEach { set(context, it, LocalDateTime.parse(it.getString("at"))) }
    }

    private fun set(context: Context, alarm: JSONObject, at: LocalDateTime) {
        val manager = context.getSystemService(AlarmManager::class.java)
        val time = at.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        val ring = pending(context, alarm)
        if (manager.canScheduleExactAlarms()) manager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, time, ring)
        else manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, time, ring)
    }

    private fun cancel(context: Context, alarm: JSONObject) = context.getSystemService(AlarmManager::class.java).cancel(pending(context, alarm))

    private fun pending(context: Context, alarm: JSONObject): PendingIntent {
        // 알람마다 주소를 다르게 해야 서로 덮어쓰지 않는다
        val intent = Intent(context, AlarmReceiver::class.java).setData(Uri.fromParts("alarm", alarm.getString("id"), null)).putExtra("alarm", alarm.toString())
        return PendingIntent.getBroadcast(context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }

    /** 브리핑은 그때 새로 받고, 받지 못하면 미리 받아 둔 글을 쓴다 */
    fun ring(context: Context, alarm: JSONObject) {
        val kind = alarm.getString("kind")
        val daily = alarm.optBoolean("read")
        val body = if (!daily) alarm.getString("body") else try {
            JSONObject(Server.get("/api/briefing/$kind", 8000)).getString("text")
        } catch (_: java.io.IOException) {
            alarm.getString("body")
        } catch (_: JSONException) {
            alarm.getString("body")
        }
        show(context, alarm, body)
    }

    private fun show(context: Context, alarm: JSONObject, body: String) {
        val manager = context.getSystemService(NotificationManager::class.java)
        val kind = alarm.getString("kind")
        val daily = alarm.optBoolean("read")
        val channel = if (daily) "daily" else "alarm"
        manager.createNotificationChannel(
            NotificationChannel(channel, context.getString(if (daily) R.string.channel_daily else R.string.channel_alarm), NotificationManager.IMPORTANCE_HIGH),
        )
        val id = alarm.getString("id")
        val open = Intent(context, MainActivity::class.java).setAction(if (daily) MainActivity.READ else MainActivity.TODAY).setData(Uri.fromParts("open", id, null)).putExtra("kind", kind)
        val notice = Notification.Builder(context, channel)
            .setSmallIcon(R.drawable.ic_mono)
            .setColor(context.getColor(R.color.soft))
            .setContentTitle(alarm.getString("title"))
            .setContentText(body)
            .setStyle(Notification.BigTextStyle().bigText(body))
            .setCategory(if (daily) Notification.CATEGORY_STATUS else Notification.CATEGORY_REMINDER)
            .setAutoCancel(true)
            .setContentIntent(PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
        val way = alarm.optString("open")
        if (way.isNotEmpty()) {
            val go = Intent(Intent.ACTION_VIEW, Uri.parse(way))
            val press = PendingIntent.getActivity(context, 0, go, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            notice.addAction(Notification.Action.Builder(null, context.getString(R.string.guide), press).build())
        }
        if (!daily) {
            val later = Intent(context, AlarmReceiver::class.java).setAction(LATER).setData(Uri.fromParts("later", id, null)).putExtra("alarm", alarm.toString())
            val press = PendingIntent.getBroadcast(context, 0, later, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            notice.addAction(Notification.Action.Builder(null, context.getString(R.string.later), press).build())
        }
        manager.notify(id, 1, notice.build())
    }

    fun later(context: Context, alarm: JSONObject) {
        context.getSystemService(NotificationManager::class.java).cancel(alarm.getString("id"), 1)
        set(context, alarm, LocalDateTime.now().plusMinutes(SNOOZE_MINUTES))
    }

    const val LATER = "io.github.deokbae.LATER"
}

class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val alarm = JSONObject(intent.getStringExtra("alarm") ?: return)
        if (intent.action == Alarms.LATER) return Alarms.later(context, alarm)
        val pending = goAsync()
        thread {
            try {
                Alarms.ring(context, alarm)
            } finally {
                pending.finish()
            }
        }
    }
}

/** 휴대폰을 다시 켜거나 시각을 바꾸면 알람이 지워지므로 다시 맞춘다 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action in setOf(Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED, Intent.ACTION_TIMEZONE_CHANGED, Intent.ACTION_TIME_CHANGED)) Alarms.arrange(context)
    }
}
