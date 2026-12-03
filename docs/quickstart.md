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

## Testing logins

These accounts are in the local patient store. They are for this demo, not for a public site.

| Who | Username | Secret | What opens |
| --- | --- | --- | --- |
| Patient | `patient` | `patient-pass-1` | Record `CTH-01` |
| Second patient | `other.patient` | `patient-pass-2` | Record `CTH-02` |
| Provider | `provider` | `provider-pass-1` | Both records |

In the sidebar, use **Sign in as patient** or **Sign in as provider**. A patient secret in the provider form is refused, and the reverse.

## Visit shell

A saved profile opens when that login is accepted. Authored record details are labeled fields. Edits and uploaded notes stay in the patient store.

Find matching trials reads the saved store. The Matching page lists stored studies in pages and opens an NCT lookup. It does not start a corpus download.

After one trial is kept, a typed question and a spoken question use the same Navigator answer path. Browser speech recognition fills the question. Browser speech synthesis speaks the answer. The page shows that text and its sources. A denied microphone leaves the typed question usable.

FHIR, C-CDA, a private Qdrant index, pill-bottle photos, and a full visit export are partial. The stored trial set is the recruiting-cancer download, not every study on ClinicalTrials.gov.

## Check that it is up

1. On this computer, open `http://10.200.2.218:8094/_stcore/health`.
2. Read the response.

Expected result: the body is `ok`.

## If you have to start it again

The user service `cthome-demo.service` starts the page inside the `jonesnoaht` namespace:

```bash
systemctl --user restart cthome-demo.service
```

Leave the host proxy at `https://nixos.tailb91843.ts.net/` on port 19119. Port 80 on `nixos-1` already proxies to `127.0.0.1:8094`. HTTPS port 8443 on `nixos-1` proxies to the same app.
