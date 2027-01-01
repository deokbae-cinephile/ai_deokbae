import pytest

from deokbae import words

NAMES = {"벵에돔": [], "김철수": [], "별빛 방파제": ["별빛 방 파제"], "여서도": []}


@pytest.mark.parametrize(
    "heard, right",
    [
        ("빙해동 낚시 가자", "벵에돔 낚시 가자"),
        ("김철스한테 전화해 줘", "김철수한테 전화해 줘"),
        ("별빛 방 파제에서 만나", "별빛 방파제에서 만나"),
        ("여서도 날씨", "여서도 날씨"),
    ],
)
def test_소리가_비슷한_말을_목록의_낱말로_고친다(heard, right):
    assert words.fix(heard, NAMES) == right


@pytest.mark.parametrize("text", ["냉장고에 우유랑 계란 사기", "어머니 생신이 언제야", "여기서 기다려", "김치찌개 먹자", "벌써 일곱 시네"])
def test_다른_말은_건드리지_않는다(text):
    assert words.fix(text, NAMES) == text


@pytest.mark.parametrize(
    "heard, rest",
    [
        ("덕배형", ""),
        ("덕대형, 내일 비 와?", "내일 비 와?"),
        ("덕배 형 불 꺼 줘", "불 꺼 줘"),
        ("덕분에 살았어", None),
        ("떡볶이 먹자", None),
        ("", None),
        ("오늘 덕배형 말이지", None),
    ],
)
def test_덕배형으로_시작할_때만_부른_것으로_본다(heard, rest):
    assert words.wake(heard) == rest


def test_덕배의_이름을_잘못_적으면_고친다():
    assert words.fix("덕대형 고마워. 역시 떡배야", {}) == "덕배형 고마워. 역시 덕배야"
