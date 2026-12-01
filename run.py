"""Start BudgetWise v2: python run.py  (then open http://127.0.0.1:8020)."""

import os
import threading
import webbrowser

import uvicorn

PORT = int(os.getenv("BUDGETWISE_PORT", "8020"))

if __name__ == "__main__":
    if os.getenv("BUDGETWISE_NO_BROWSER") != "1":
        threading.Timer(
            1.5, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")
        ).start()
    print(
        f"BudgetWise v2 is running at http://127.0.0.1:{PORT}  (press Ctrl+C to stop)"
    )
    from bw import ai, devlog  # importing bw.ai is what reads the .env files

    for f in ai.ENV_FILES:
        print(f"Settings read from {f}")
    status = ai.status()
    print(
        f"AI coach: on ({status['model']})"
        if status["on"]
        else "AI coach: off. Add NRP_API_KEY and NRP_BASE_URL to a .env file to turn it on."
    )
    if devlog.enabled():
        print(f"Developer log: on. Every turn is written to {devlog.path()}")
    uvicorn.run("bw.api:app", host="127.0.0.1", port=PORT, log_level="warning")
