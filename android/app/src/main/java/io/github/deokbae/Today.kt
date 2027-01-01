package io.github.deokbae

import java.time.LocalDateTime

/** 위젯에 보일 오늘. 맥에서 받은 값을 담고, 덕배의 한마디는 지금 시각에 맞춰 여기서 만든다 */
data class Event(val date: String, val time: String, val name: String)

data class Hour(val hour: Int, val temp: Int, val sky: String)

data class Weather(val date: String, val low: Int, val high: Int, val rain: Int, val sky: String, val hours: List<Hour>)

data class Today(val events: List<Event>, val openTodos: Int, val weather: Weather?)

/** '15:00' → '오후 3시', '09:30' → '오전 9시 30분' */
fun clock(time: String): String {
    val (hour, minute) = time.split(":").map { it.toInt() }
    val half = if (hour < 12) "오전" else "오후"
    return "$half ${if (hour % 12 == 0) 12 else hour % 12}시" + if (minute > 0) " ${minute}분" else ""
}

/** 할 일 수. 없으면 숫자 대신 줄 하나로 보인다 */
fun count(todos: Int): String = if (todos == 0) "-" else todos.toString()

/** 지금의 날씨. 어제 받은 것이면 쓰지 않는다 */
fun skyNow(today: Today, now: LocalDateTime): Hour? =
    today.weather?.takeIf { it.date == now.toLocalDate().toString() }?.hours?.let { all -> all.lastOrNull { it.hour <= now.hour } ?: all.firstOrNull() }

/** 덕배의 한마디: 가장 먼저 알아야 할 일정 하나와, 챙길 것 하나. 부르는 말은 넣지 않는다 */
fun say(today: Today, now: LocalDateTime): String {
    val date = now.toLocalDate()
    val clockNow = "%02d:%02d".format(now.hour, now.minute)
    val left = today.events.filter { it.date == date.toString() && (it.time.isBlank() || it.time >= clockNow) }.sortedBy { it.time.ifBlank { "99" } }
    val tomorrow = today.events.filter { it.date == date.plusDays(1).toString() }.sortedBy { it.time.ifBlank { "99" } }
    val late = now.hour >= 20
    fun told(day: String, event: Event) = if (event.time.isBlank()) "$day ${event.name} 있어." else "${if (day == "오늘") "" else "$day "}${clock(event.time)}에 ${event.name} 있어."
    val plan = when {
        left.isNotEmpty() -> told("오늘", left.first())
        late && tomorrow.isNotEmpty() -> told("내일", tomorrow.first())
        today.events.any { it.date == date.toString() } -> "오늘 일정은 다 끝났어."
        else -> "오늘은 일정 없어."
    }
    return "$plan\n${care(today, now, left.size, late)}"
}

private fun care(today: Today, now: LocalDateTime, left: Int, late: Boolean): String {
    val weather = today.weather?.takeIf { it.date == now.toLocalDate().toString() }
    return when {
        late && left == 0 -> "푹 쉬어."
        weather != null && "눈" in weather.sky -> "눈 온다니까 조심히 다녀."
        weather != null && weather.rain >= 60 -> "비 온다니까 우산 챙겨."
        left > 1 -> "그 뒤로 ${left - 1}건 더 있어."
        weather != null && weather.low <= -5 -> "추우니까 따뜻하게 입어."
        weather != null && weather.high >= 31 -> "더우니까 물 자주 마셔."
        left == 1 -> "늦지 않게 챙겨."
        now.hour < 11 -> "느긋하게 시작해."
        else -> "편하게 보내."
    }
}
