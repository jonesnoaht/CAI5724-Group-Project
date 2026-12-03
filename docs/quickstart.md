# Open the app

Use this when you want the running Streamlit visit.

The app and these docs are different addresses on the same tailnet node.

- App: `https://nixos-1.tail3ccf11.ts.net:8443/`
- These docs: `https://nixos-1.tail3ccf11.ts.net/`

## Before you start

- Tailscale on the phone is connected to `jonesnoaht.github`.
- The app process is already running inside the `jonesnoaht` namespace, from `/home/noahtjones/CAI5724-Group-Project/streamlit_app.py`, on `0.0.0.0:8094`.
- On this computer, open `http://10.200.2.218:8094/`.
- Classmates on that tailnet open `https://nixos-1.tail3ccf11.ts.net:8443/`. The older app address `http://nixos-1.tail3ccf11.ts.net/` still opens the same page.
- These docs: `https://nixos-1.tail3ccf11.ts.net/`.

## Visit shell on this branch

Patient login and provider login are different. A patient sees only that patient's saved profile. A provider sees the saved profiles. There is no role selector that grants provider. A saved profile opens when it is selected. Authored record details are labeled fields.

Find matching trials reads the saved store. The Matching page lists stored studies in pages and opens an NCT lookup. It does not start a corpus download.

After one trial is kept, a typed question and a spoken question use the same answer path. Browser speech recognition fills the question. Browser speech synthesis speaks the answer. The page shows that text and its sources. A denied microphone leaves the typed question usable.

FHIR, C-CDA, a private Qdrant index, pill-bottle photos, and a full visit export are partial.

## Check that it is up

1. On this computer, open `http://10.200.2.218:8094/_stcore/health`.
2. Read the response.

Expected result: the body is `ok`. That check returned 200 on 2 December 2026.

## If you have to start it again

The process that is running now uses this command inside the `jonesnoaht` namespace, after loopback is up:

```bash
cd /home/noahtjones/CAI5724-Group-Project
CLOSE_TO_HOME_PIN_DNS=1 \
  /home/noahtjones/.hermes/worktrees/close-to-home-frontend/.venv/bin/streamlit run \
  streamlit_app.py \
  --server.port 8094 \
  --server.address 0.0.0.0 \
  --server.headless true \
  --browser.gatherUsageStats false
```

Leave the host proxy at `https://nixos.tailb91843.ts.net/` on port 19119. Port 80 on `nixos-1` already proxies to `127.0.0.1:8094`.
