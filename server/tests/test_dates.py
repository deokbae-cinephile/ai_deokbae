from datetime import date

import pytest

from deokbae import dates

D = date.fromisoformat


@pytest.mark.parametrize(
    "lunar, solar",
    [((2026, 1, 1), "2026-02-17"), ((2026, 8, 15), "2026-09-25"), ((2027, 1, 1), "2027-02-07"), ((2027, 8, 15), "2027-09-15")],
)
def test_설과_추석이_맞다(lunar, solar):
    assert dates.lunar_to_solar(*lunar) == D(solar)


def test_음력_30일이_없는_달은_마지막_날로_본다():
    # 2026년 음력 2월은 29일까지다
    assert dates.lunar_to_solar(2026, 2, 30) == dates.lunar_to_solar(2026, 2, 29) == D("2026-04-16")


def test_음력_섣달_기념일은_양력으로_이듬해에_온다():
    assert list(dates.anniversary(12, 1, True, D("2027-01-01"), D("2027-01-31"))) == [D("2027-01-08")]


def test_윤달이_있는_해에도_기념일은_한_번이다():
    # 2028년에는 윤5월이 있다
    assert len(list(dates.anniversary(5, 5, True, D("2028-01-01"), D("2028-12-31")))) == 1


@pytest.mark.parametrize("year, day", [(2027, "2027-02-28"), (2028, "2028-02-29")])
def test_양력_2월_29일(year, day):
    assert list(dates.anniversary(2, 29, False, date(year, 1, 1), date(year, 12, 31))) == [D(day)]


@pytest.mark.parametrize(
    "repeat, expected",
    [
        ("", []),
        ("매일", ["2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29"]),
        ("평일", ["2026-12-28", "2026-12-29"]),
        ("매주", ["2026-12-27"]),
    ],
)
def test_되풀이(repeat, expected):
    assert [d.isoformat() for d in dates.repeated(D("2026-12-20"), repeat, D("2026-12-26"), D("2026-12-29"))] == expected


def test_매월_31일은_짧은_달의_마지막_날로_온다():
    assert list(dates.repeated(D("2026-01-31"), "매월", D("2026-02-01"), D("2026-04-30"))) == [
        D("2026-02-28"),
        D("2026-03-31"),
        D("2026-04-30"),
    ]


def test_첫날_전에는_되풀이하지_않는다():
    assert list(dates.repeated(D("2027-01-05"), "매일", D("2027-01-01"), D("2027-01-06"))) == [D("2027-01-05"), D("2027-01-06")]


def test_읽기_좋은_날짜와_시각():
    today = D("2026-12-25")
    assert [dates.spoken(D(d), today) for d in ("2026-12-25", "2026-12-26", "2026-12-27", "2026-12-28", "2027-01-08", "2027-10-02")] == [
        "오늘",
        "내일",
        "모레",
        "12월 28일 월요일",
        "1월 8일 금요일",
        "2027년 10월 2일 토요일",
    ]
    assert [dates.spoken_time(t) for t in ("", "00:00", "12:30", "19:05")] == ["", "오전 12시", "오후 12시 30분", "오후 7시 5분"]
