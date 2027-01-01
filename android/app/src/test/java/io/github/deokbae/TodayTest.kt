package io.github.deokbae

import java.time.LocalDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class TodayTest {
    private val dentist = Event("2027-01-01", "15:00", "치과")
    private val dinner = Event("2027-01-01", "18:30", "저녁 약속")
    private val birthday = Event("2027-01-02", "", "친구 생일")
    private val cold = Weather("2027-01-01", -12, -3, 0, "맑음", listOf(Hour(0, -12, "맑음"), Hour(12, -3, "구름 조금")))

    private fun at(hour: Int) = LocalDateTime.of(2027, 1, 1, hour, 0)

    @Test
    fun `다음 일정과 챙길 것을 말한다`() {
        assertEquals("오후 3시에 치과 있어.\n추우니까 따뜻하게 입어.", say(Today(listOf(dentist), 0, cold), at(13)))
        assertEquals("오후 3시에 치과 있어.\n비 온다니까 우산 챙겨.", say(Today(listOf(dinner, dentist), 0, cold.copy(rain = 80)), at(13)))
        assertEquals("오후 3시에 치과 있어.\n그 뒤로 1건 더 있어.", say(Today(listOf(dinner, dentist), 0, cold), at(13)))
    }

    @Test
    fun `지난 일정은 말하지 않고 밤에는 내일을 말한다`() {
        assertEquals("오후 6시 30분에 저녁 약속 있어.\n늦지 않게 챙겨.", say(Today(listOf(dentist, dinner), 0, null), at(16)))
        assertEquals("오늘 일정은 다 끝났어.\n편하게 보내.", say(Today(listOf(dentist), 0, null), at(16)))
        assertEquals("내일 친구 생일 있어.\n푹 쉬어.", say(Today(listOf(dentist, birthday), 0, cold), at(21)))
    }

    @Test
    fun `일정이 없어도 말이 있다`() {
        assertEquals("오늘은 일정 없어.\n느긋하게 시작해.", say(Today(emptyList(), 0, null), at(8)))
    }

    @Test
    fun `지금 시각의 날씨를 고르고 어제 받은 것은 쓰지 않는다`() {
        assertEquals(Hour(12, -3, "구름 조금"), skyNow(Today(emptyList(), 0, cold), at(14)))
        assertNull(skyNow(Today(emptyList(), 0, cold), at(14).plusDays(1)))
        assertEquals("오늘은 일정 없어.\n편하게 보내.", say(Today(listOf(dentist), 0, cold), at(14).plusDays(1)))
    }

    @Test
    fun `할 일이 없으면 줄로 보인다`() {
        assertEquals(listOf("-", "2"), listOf(0, 2).map(::count))
    }

    @Test
    fun `시각을 말하듯 적는다`() {
        assertEquals(listOf("오전 12시", "오후 12시 5분"), listOf("00:00", "12:05").map(::clock))
    }
}
