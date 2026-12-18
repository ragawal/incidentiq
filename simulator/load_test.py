
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx
from dotenv import load_dotenv

# Load configuration from the project root .env file.
load_dotenv()

API_URL = "http://localhost:8000/checkout"

# Default values if configuration is missing.
TOTAL_REQUESTS = int(os.getenv("TOTAL_REQUESTS", "12"))
CONNECTION_HOLD_SECONDS = float(
    os.getenv("CONNECTION_HOLD_SECONDS", "3")
)

def send_checkout(request_id):
    payload = {
        "customer_id": f"customer-{request_id}",
        "amount": 99.99,
    }

    try:
        response = httpx.post(
            API_URL,
            params={"hold_seconds": CONNECTION_HOLD_SECONDS},
            json=payload,
            timeout=10,
        )

        return {
            "request": request_id,
            "status": response.status_code,
            "response": response.text,
        }

    except httpx.RequestError as exc:
        return {
            "request": request_id,
            "status": "ERROR",
            "response": str(exc),
        }


if __name__ == "__main__":
    print(f"Sending {TOTAL_REQUESTS} concurrent checkout requests...")

    with ThreadPoolExecutor(max_workers=TOTAL_REQUESTS) as executor:
        futures = [
            executor.submit(send_checkout, i)
            for i in range(TOTAL_REQUESTS)
        ]

        for future in as_completed(futures):
            result = future.result()
            print(
                f"Request {result['request']}: "
                f"HTTP {result['status']} - {result['response']}"
            )
