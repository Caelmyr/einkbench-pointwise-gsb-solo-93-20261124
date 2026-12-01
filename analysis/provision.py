"""Clean end-to-end provisioning: demo batch, one report, one warranty card."""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:19899/ink"


def call(path, method="GET", payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as response:
        return json.load(response)


for _ in range(30):
    try:
        call("/health")
        break
    except OSError:
        time.sleep(0.5)

batch = call("/demo", "POST")
batch_id = batch["id"]
frame = next(f for f in batch["frames"] if f["wait"] == 240 and f["pattern"] == "Checks B")
zones = batch["settings"]["zones"]
settings = {"capture": frame["id"], "limit": 8, "delay": 400, "map_gain": 5, "zones": zones}

batch = call(f"/batches/{batch_id}/settings", "PUT", {"revision": batch["revision"], "settings": settings})
batch = call(f"/batches/{batch_id}/reports", "POST",
             {"revision": batch["revision"], "name": "B-240ms warranty review", "settings": settings})
report = batch["reports"][-1]

right_index = next(i for i, z in enumerate(zones) if z["name"] == "Right field")
card = call(f"/batches/{batch_id}/reports/{report['id']}/cards", "POST", {"zone": right_index})

print("BATCH", batch_id)
print("REPORT", report["id"], report["name"])
print("CARD", card["id"])
print(json.dumps(card, ensure_ascii=False, indent=2))
