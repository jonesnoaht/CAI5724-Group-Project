# Run the demo

Use this when you want the Streamlit page on this computer.

## Before you start

- The app checkout is `/home/noahtjones/.hermes/worktrees/close-to-home-frontend`.
- Python dependencies are already in that checkout's `.venv`.
- The page runs inside the `jonesnoaht` network namespace so classmates on that tailnet can open it.
- Do not change the host proxy at `https://nixos.tailb91843.ts.net/`. That proxy stays on port 19119.

## Start the page

1. Bring the namespace loopback interface up. The tailnet proxy targets `127.0.0.1:8094`, and that interface has come up down after a restart.
2. Start Streamlit from the frontend checkout on `0.0.0.0:8094` inside the namespace.
3. Open `http://10.200.2.218:8094/` on this computer.

Expected result: the health check at `/_stcore/health` returns `ok`.

Classmates on the `jonesnoaht` tailnet use `http://100.116.158.55:8094`. The name `nixos-1.tail3ccf11.ts.net` does not resolve on this computer.
