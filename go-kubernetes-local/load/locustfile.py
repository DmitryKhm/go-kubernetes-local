"""200 users x 2.5 tasks/sec = target 500 RPS (one HTTP call per task)."""
import random
from datetime import datetime, timezone
from locust import HttpUser, task, constant_throughput

class IoTUser(HttpUser):
    wait_time = constant_throughput(2.5)

    @task
    def ingest(self):
        z = random.gauss(0, 1)
        self.client.post('/ingest', name='/ingest', json={
            'stream': 'bench',
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'cpu': max(0, min(100, 50 + 2*z)),
            'rps': max(0, 500 + 20*z)
        }, timeout=3)
