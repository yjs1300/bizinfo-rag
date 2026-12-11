"""앱 전체가 쓰는 오늘 날짜."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

_KST = ZoneInfo("Asia/Seoul")


def today() -> date:
    """한국 표준시(KST) 기준 오늘 날짜를 돌려준다.

    Docker(UTC) 안에서도 마감일 비교가 어긋나지 않게 시스템 시간대를 쓰지 않는다.

    Returns:
        KST 기준 오늘 날짜.
    """
    return datetime.now(_KST).date()
