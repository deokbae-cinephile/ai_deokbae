package io.github.deokbae

import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

/** 위젯에 적을 오늘의 글. 맥에서 받은 값만 넣고 계산은 여기서 한다 */
data class Event(val date: String, val time: String, val name: String)

data class Today(val events: List<Event>, val openTodos: Int, val weather: String?)

fun title(date: LocalDate): String = date.format(DateTimeFormatter.ofPattern("M월 d일 EEEE", Locale.KOREAN))

/** '15:00' → '오후 3시', '09:30' → '오전 9시 30분' */
fun clock(time: String): String {
    val (hour, minute) = time.split(":").map { it.toInt() }
    val half = if (hour < 12) "오전" else "오후"
    return "$half ${if (hour % 12 == 0) 12 else hour % 12}시" + if (minute > 0) " ${minute}분" else ""
}

fun lines(today: Today, date: LocalDate): List<String> {
    val mine = today.events.filter { it.date == date.toString() }.sortedBy { it.time }
    val first = mine.firstOrNull()?.let { if (it.time.isBlank()) it.name else "${clock(it.time)} ${it.name}" }
    return listOfNotNull(
        "일정  " + if (first == null) "없음" else if (mine.size > 1) "$first 외 ${mine.size - 1}건" else first,
        "할 일  " + if (today.openTodos > 0) "${today.openTodos}개 남음" else "없음",
        today.weather?.let { "날씨  $it" },
    )
}
