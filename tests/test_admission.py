import asyncio

import httpx
from starlette.responses import PlainTextResponse

from voiceguard.api import RequestBounds


def test_waiting_room_rejects_overflow_then_drains():
    async def exercise():
        entered = asyncio.Event()
        release = asyncio.Event()
        running = 0
        peak = 0

        async def service(scope, receive, send):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            entered.set()
            await release.wait()
            await PlainTextResponse("done")(scope, receive, send)
            running -= 1

        app = RequestBounds(service, capacity=1)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://local"
        ) as client:
            active = asyncio.create_task(client.get("/"))
            await entered.wait()
            waiting = [asyncio.create_task(client.get("/")) for _ in range(48)]
            await asyncio.sleep(0)
            assert (await client.get("/")).status_code == 503
            release.set()
            assert all(r.status_code == 200 for r in await asyncio.gather(active, *waiting))
            assert peak == 1
            assert (await client.get("/")).status_code == 200

    asyncio.run(exercise())


def test_queued_request_has_a_deadline():
    async def exercise():
        started = asyncio.Event()
        done = asyncio.Event()

        async def service(scope, receive, send):
            started.set()
            await done.wait()
            await PlainTextResponse("done")(scope, receive, send)

        app = RequestBounds(service, capacity=1)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://local"
        ) as client:
            active = asyncio.create_task(client.get("/"))
            await started.wait()
            try:
                response = await asyncio.wait_for(client.get("/"), timeout=4)
                assert response.status_code == 503 and "queue timed out" in response.text
            finally:
                done.set()
                assert (await active).status_code == 200

    asyncio.run(exercise())
