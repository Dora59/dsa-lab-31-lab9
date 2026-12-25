"""Нагрузка на сервис: python load.py (около 2 минут)."""
import json
import random
import time
import urllib.request

URL = "http://localhost:8000"


def post(path, body=None):
    data = json.dumps(body).encode() if body else b""
    request = urllib.request.Request(
        URL + path, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)


for i in range(60):
    order = post("/orders", {"drink": random.choice(["espresso", "cappuccino", "tea"]),
                             "quantity": random.randint(1, 10)})
    print("создан  ", order["id"], order["drink"], order["total"], flush=True)
    if i % 2 == 0:
        post(f"/orders/{order['id']}/complete")
        print("выполнен", order["id"], flush=True)
    time.sleep(1.5)
