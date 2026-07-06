"""SSE용 인메모리 이벤트 버스.

회차(schedule)별로 SSE 구독자(asyncio.Queue)를 관리하고, 좌석 상태 변경을
구독자들에게 전파한다. 단일 프로세스 개발 환경 전제(멀티 워커/Postgres로 가면
Redis pub/sub 등으로 교체 필요 - database.py 스왑과 유사).

발행(publish)은 동기(스레드풀에서 도는 FastAPI sync 엔드포인트)에서도 호출할 수
있도록 스레드 안전하게 구현한다. 3단계 hold/주문 로직이 이 모듈을 import해서
좌석 상태가 바뀔 때 seat_update를 쏜다.
"""

import asyncio
import json
from typing import Any


class SeatEventBus:
    """회차별 SSE 구독자를 관리하고 이벤트를 전파하는 인메모리 버스."""

    def __init__(self) -> None:
        # schedule_id -> 구독자 큐 집합
        self._subs: dict[int, set[asyncio.Queue]] = {}
        # 발행을 스레드 안전하게 넘기기 위한 이벤트 루프 참조(첫 구독 시 확보)
        self._loop: asyncio.AbstractEventLoop | None = None

    def subscribe(self, schedule_id: int) -> asyncio.Queue:
        """해당 회차의 이벤트를 받을 큐를 등록한다.

        Args:
            schedule_id: 구독할 회차 PK.

        Returns:
            이 구독자 전용 asyncio.Queue. 이벤트 dict가 들어온다.
        """
        self._loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        self._subs.setdefault(schedule_id, set()).add(queue)
        return queue

    def unsubscribe(self, schedule_id: int, queue: asyncio.Queue) -> None:
        """구독을 해제한다. 연결 종료 시 호출한다.

        Args:
            schedule_id: 구독 중이던 회차 PK.
            queue: subscribe가 돌려준 큐.
        """
        subs = self._subs.get(schedule_id)
        if not subs:
            return
        subs.discard(queue)
        if not subs:
            self._subs.pop(schedule_id, None)

    def _deliver(self, schedule_id: int, event: dict[str, Any]) -> None:
        """이벤트를 해당 회차의 모든 구독자 큐에 넣는다(이벤트 루프 스레드에서 실행).

        Args:
            schedule_id: 대상 회차 PK.
            event: 전송할 이벤트 dict.
        """
        for queue in self._subs.get(schedule_id, set()):
            queue.put_nowait(event)

    def publish(self, schedule_id: int, event: dict[str, Any]) -> None:
        """이벤트를 회차 구독자들에게 전파한다. 동기 코드에서도 안전하게 호출 가능.

        아직 구독자가 없어 이벤트 루프가 확보되지 않았으면 아무 일도 하지 않는다.
        (SSE 클라이언트는 (재)연결 시 스냅샷으로 재동기화되므로 유실돼도 무방)

        Args:
            schedule_id: 대상 회차 PK.
            event: 전송할 이벤트 dict.
        """
        loop = self._loop
        if loop is None:
            return
        loop.call_soon_threadsafe(self._deliver, schedule_id, event)


bus = SeatEventBus()


def sse_format(data: dict[str, Any]) -> str:
    """dict를 SSE data 프레임 문자열로 직렬화한다.

    Args:
        data: 이벤트 payload. JSON으로 직렬화된다.

    Returns:
        "data: {...}\\n\\n" 형태의 SSE 프레임 문자열.
    """
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def broadcast_seat_update(schedule_id: int, seat_id: int, status: str) -> None:
    """좌석 상태 변경을 구독자에게 전파한다. hold/주문 로직에서 호출한다.

    Args:
        schedule_id: 좌석이 속한 회차 PK.
        seat_id: 상태가 바뀐 좌석 PK.
        status: 새 상태. AVAILABLE | HELD | SOLD.
    """
    bus.publish(schedule_id, {"type": "seat_update", "seat_id": seat_id, "status": status})
