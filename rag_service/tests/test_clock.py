"""KST 기준 오늘 날짜 테스트."""

from datetime import date, datetime, timezone

import pytest

from rag_service import clock


def test_today_uses_kst(monkeypatch: pytest.MonkeyPatch) -> None:
    """UTC로는 아직 전날인 15:30이어도 KST 날짜(다음 날)를 돌려준다."""

    class FixedDatetime(datetime):
        """`now(tz)`가 UTC 2026-12-11 15:30을 해당 시간대로 바꿔 돌려주는 고정 시계."""

        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            """고정 시각을 `tz`로 변환한다."""
            return datetime(2026, 12, 11, 15, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(clock, "datetime", FixedDatetime)
    assert clock.today() == date(2026, 12, 12)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
