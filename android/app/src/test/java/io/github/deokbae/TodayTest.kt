package io.github.deokbae

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Test

class TodayTest {
    private val day = LocalDate.of(2027, 1, 1)

    @Test
    fun `오늘 일정과 남은 할 일을 적는다`() {
        val today = Today(
            listOf(Event("2027-01-01", "15:00", "치과"), Event("2027-01-01", "09:30", "회의"), Event("2027-01-02", "", "생일")),
            2,
            "맑음 -3~4도",
        )
        assertEquals(listOf("일정  오전 9시 30분 회의 외 1건", "할 일  2개 남음", "날씨  맑음 -3~4도"), lines(today, day))
    }

    @Test
    fun `없으면 없다고 적고 날씨를 모르면 뺀다`() {
        assertEquals(listOf("일정  없음", "할 일  없음"), lines(Today(listOf(Event("2027-01-02", "", "생일")), 0, null), day))
    }

    @Test
    fun `시각과 날짜를 말하듯 적는다`() {
        assertEquals(listOf("오전 12시", "오후 12시 5분"), listOf("00:00", "12:05").map(::clock))
        assertEquals("1월 1일 금요일", title(day))
    }
}
