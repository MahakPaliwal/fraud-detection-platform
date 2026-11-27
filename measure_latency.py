import asyncio
import json
import time

import requests
import websockets

API = "http://127.0.0.1:8000"
WS = "ws://127.0.0.1:8000/ws"
HEADERS = {"x-api-key": "key-bank-b-456"}


async def main():
    with open("sample_transactions.json") as f:
        txn = json.load(f)[0]
    txn = {k: v for k, v in txn.items() if k != "Class"}

    async with websockets.connect(WS) as ws:
        await asyncio.sleep(0.5)  # let the server finish subscribing

        async def receive():
            msg = await ws.recv()
            return time.perf_counter(), msg

        recv_task = asyncio.create_task(receive())
        loop = asyncio.get_running_loop()

        t0 = time.perf_counter()
        resp = await loop.run_in_executor(
            None, lambda: requests.post(f"{API}/predict", json=txn, headers=HEADERS)
        )
        t_resp = time.perf_counter()

        try:
            t_msg, _ = await asyncio.wait_for(recv_task, timeout=10)
        except asyncio.TimeoutError:
            print("No alert was pushed. This sample was not flagged as fraud.")
            return

    data = resp.json()
    print(f"status: {resp.status_code}, cached explanation: {data.get('explanation_cached')}")
    print(f"POST /predict returned after:        {(t_resp - t0) * 1000:.0f} ms")
    print(f"alert arrived over WebSocket after:  {(t_msg - t0) * 1000:.0f} ms")


asyncio.run(main())