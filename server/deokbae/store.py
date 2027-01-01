"""대화 기록·설정·알림 기록을 두는 SQLite. 문서 원본은 vault에 있고 여기에는 앱이 쓰는 기록만 둔다"""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from . import config

SCHEMA = """
create table if not exists messages (
  id integer primary key, role text not null, text text not null, spoken integer not null default 0,
  cards text not null default '[]', created text not null);
create table if not exists feedback (
  message_id integer primary key, kind text not null, correct text not null default '', question text not null, answer text not null, created text not null,
  question_id integer not null default 0);
create table if not exists settings (name text primary key, value text not null);
create table if not exists reminders (
  id integer primary key, text text not null, at text not null, repeat text not null default '', done integer not null default 0,
  first text not null default '');
create table if not exists sent (key text primary key, at text not null);
create table if not exists devices (endpoint text primary key, p256dh text not null, auth text not null, seen text not null);
create table if not exists cache (name text primary key, value text not null, at text not null);
"""
# 이미 만든 DB에 나중에 더한 칸
ADDED = (("reminders", "first text not null default ''"), ("feedback", "question_id integer not null default 0"))
_lock = threading.RLock()


@contextmanager
def db():
    """한 번에 하나씩 쓰고, 오류가 나면 되돌린다"""
    with _lock:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        con = sqlite3.connect(config.DATA_DIR / "deokbae.db")
        con.row_factory = sqlite3.Row
        try:
            con.executescript(SCHEMA)
            for name, column in ADDED:
                if column.split()[0] not in {r["name"] for r in con.execute(f"pragma table_info({name})")}:
                    con.execute(f"alter table {name} add column {column}")
            with con:
                yield con
        finally:
            con.close()


def now() -> datetime:
    """지금 시각 (테스트에서 바꾼다)"""
    return datetime.now()


def stamp() -> str:
    return now().isoformat(timespec="seconds")


def add_message(role: str, text: str, spoken: bool = False, cards: list | None = None) -> int:
    with db() as con:
        cur = con.execute(
            "insert into messages (role, text, spoken, cards, created) values (?, ?, ?, ?, ?)",
            (role, text, int(spoken), json.dumps(cards or [], ensure_ascii=False), stamp()),
        )
        return int(cur.lastrowid or 0)


def messages(before: int = 0, query: str = "", limit: int = 40) -> list[dict]:
    """대화를 오래된 순으로. before보다 앞의 것, query가 든 것만"""
    where, args = ["1"], []
    if before:
        where.append("id < ?")
        args.append(before)
    if query:
        where.append("instr(lower(text), lower(?)) > 0")
        args.append(query)
    with db() as con:
        rows = con.execute(f"select * from messages where {' and '.join(where)} order by id desc limit ?", (*args, limit)).fetchall()  # noqa: S608
        wrong = {r["message_id"] for r in con.execute("select message_id from feedback")}
    return [{**dict(r), "spoken": bool(r["spoken"]), "cards": json.loads(r["cards"]), "wrong": r["id"] in wrong} for r in reversed(rows)]


def delete_message(message_id: int) -> bool:
    with db() as con:
        con.execute("delete from feedback where message_id = ? or question_id = ?", (message_id, message_id))
        return con.execute("delete from messages where id = ?", (message_id,)).rowcount > 0


def add_feedback(message_id: int, kind: str, correct: str) -> bool:
    """틀렸다고 표시한 답을 물음과 함께 모은다 (대화를 지워도 물음과 답은 남지 않게 delete_message가 함께 지운다)"""
    with db() as con:
        answer = con.execute("select * from messages where id = ? and role = 'assistant'", (message_id,)).fetchone()
        if not answer:
            return False
        asked = con.execute(
            "select id, text from messages where id < ? and role = 'user' order by id desc limit 1", (message_id,)
        ).fetchone()
        con.execute(
            "insert or replace into feedback values (?, ?, ?, ?, ?, ?, ?)",
            (message_id, kind, correct, asked["text"] if asked else "", answer["text"], stamp(), asked["id"] if asked else 0),
        )
        return True


def feedback() -> list[dict]:
    with db() as con:
        return [dict(r) for r in con.execute("select * from feedback order by message_id")]


DEFAULTS: dict[str, Any] = {
    # 사용자의 이름. 답에서 이 이름으로 부르는 말을 빼는 데만 쓴다 (덕배는 호칭을 붙이지 않는다)
    "my_name": "",
    "tone": "친한 형처럼 편하고 담담하게, 짧게",
    "voice": "Deokbae",
    "mute": False,
    "briefing": "08:00",
    "evening": "21:00",
    # 알림에 제목만 보인다 (휴대폰 잠금 화면)
    "private_push": False,
    "place": "",
    "lat": None,
    "lon": None,
    # 앱을 열어 둔 동안 "덕배형"을 듣는다
    "wake": False,
    # 나가기 전에 알리기, 잠금 화면에서도 듣기
    "leave": True,
    "locked": True,
    # 길 안내에 쓸 앱과 답할 모델(비우면 기본 모델)
    "navi": "네이버 지도",
    "model": "",
    # 앱을 쓸 때의 마지막 위치 [위도, 경도]. 약 1km로 줄여 하나만 두고 덮어쓴다
    "here": None,
    "here_at": "",
    # 휴대폰 앱이 알림을 마지막으로 받아 간 때
    "phone_seen": "",
}


def settings() -> dict[str, Any]:
    with db() as con:
        saved = {r["name"]: json.loads(r["value"]) for r in con.execute("select * from settings")}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


def save_settings(values: dict[str, Any]) -> None:
    with db() as con:
        for name, value in values.items():
            if name in DEFAULTS:
                con.execute("insert or replace into settings values (?, ?)", (name, json.dumps(value, ensure_ascii=False)))


def cached(name: str) -> tuple[Any, str] | None:
    """마지막으로 받은 바깥 정보와 받은 시각"""
    with db() as con:
        row = con.execute("select * from cache where name = ?", (name,)).fetchone()
    return (json.loads(row["value"]), row["at"]) if row else None


def cache(name: str, value: Any) -> None:
    with db() as con:
        con.execute("insert or replace into cache values (?, ?, ?)", (name, json.dumps(value, ensure_ascii=False), stamp()))
