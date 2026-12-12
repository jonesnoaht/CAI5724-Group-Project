# Close to Home: Clinical Trial Matching & Patient Education

AI Design Project — CAI 5724 (University of Florida)

## Team
- Noah Jones (Med coding experience)
- Cameron Wilson (Low coding — FDA Oncology Center of Excellence / USPHS)
- Guynacci Bonhomme (Low coding)
- James Jobczynski (Low coding — Baptist Health)

## Problem
Community and rural oncologists lack a point-of-care way to match a specific patient to open clinical trials. Eligibility screening is a manual 30+ minute chart-review task per patient per trial. Meanwhile, patient-facing trial materials are written at Flesch-Kincaid grade 16–19, far above the recommended grade 6–8. This prototype addresses both sides: **ranking trials for an individual patient with criterion-by-criterion reasoning**, and **plain-language explanations** for patients.

## System (4 AI modules)
1. **Intake Extraction** — turns free-text/form input into a structured patient profile, flagging missing fields.
2. **Trial Ranking** — pre-filters recruiting U.S. oncology trials via the ClinicalTrials.gov API, scores eligibility with embeddings + fixed numeric checks, outputs met / not-met / uncertain flags per criterion.
3. **Plain-Language Explanation** — clinician and patient-facing summaries; patient version targets grade ≤8 readability with an automatic rewrite loop.
4. **Ad-hoc Answers** — cited, grounded Q&A with guardrails so patient answers never add unselected trials.

## Data (all public / de-identified / synthetic)
- ClinicalTrials.gov API — https://clinicaltrials.gov/api-info
- mCODE / TrialGPT synthetic oncology benchmark
- NCI Dictionary of Cancer Terms (English + Spanish)

**Brand assets**: `src/assets/close-to-home-logo.png` — logo displayed in header and sidebar.

## Getting started (local development)

```bash
# 1. Create a virtual environment
python -m venv .venv
source .venv/bin/activate   # macOS/Linux
# .venv\Scripts\activate    # Windows

# 2. Install dependencies
pip install -r requirements.txt
# Includes streamlit-antd-components for Ant Design UI cards, badges, and stat cards
# Includes streamlit-folium for the trial location map
# Logo: src/assets/close-to-home-logo.png (navy/orange brand palette)

# 3. Copy the config template and add your keys
cp config.example.yaml config.yaml
# Edit config.yaml with your settings (LLM API key, search radius, etc.)

# 4. Run the matching MVP notebook
# open notebooks/01_matching_mvp.ipynb in Jupyter, or run:
python -m src.clinicaltrials_client --fetch-sample

# 5. Launch the Streamlit demo
streamlit run streamlit_app.py
```

## Public demo

> [!NOTE]
> **For the coding agent deploying this demo**
>
> Publish only `public_demo.py`. It uses 15 fictional patients and 33 trial records. The order and criterion labels are the project's reference examples, independent of the live ranker. Answers use saved fields, straight-line distances and reference counts. There are no accounts, uploads, patient writes or live model calls in this entry point.
>
> 1. Use a separate, clean checkout and an unprivileged account with no access to the private patient store, service secrets, or NaviGator keys. Run the commands in [Hydrascale](#hydrascale) so they execute in namespace `ns-jonesnoaht` on node `nixos-1`. Use Python 3.13 and uv.
>
>    ```bash
>    uv sync --locked
>    uv run --locked pytest -q tests/test_public_demo.py
>    uv run --locked streamlit run public_demo.py \
>      --server.address=127.0.0.1 --server.port=8095 --server.headless=true \
>      --server.fileWatcherType=none --client.toolbarMode=minimal \
>      --client.showErrorDetails=none --browser.gatherUsageStats=false
>    ```
>
> 2. Leave the server running. From a second terminal in the same namespace, check that the health response is `ok`, that the page shows **Public demo**, and that port 10000 is unused. Keep the private app on 8094 and the existing Serve routes on 443 and 8443 private. Never forward the repository directory, class docs or `streamlit_app.py`.
>
>    ```bash
>    sudo -n hydrascale exec jonesnoaht -- curl -fsS http://127.0.0.1:8095/_stcore/health
>    sudo -n hydrascale tailscale jonesnoaht -- serve status
>    sudo -n hydrascale tailscale jonesnoaht -- funnel status
>    ```
>
> 3. When public access is authorized, confirm [Funnel prerequisites](https://tailscale.com/docs/features/tailscale-funnel) including MagicDNS, HTTPS and permission for this node. The following command makes the demo available to anyone on the internet until stopped.
>
>    ```bash
>    sudo -n hydrascale tailscale jonesnoaht -- funnel --https=10000 http://127.0.0.1:8095
>    ```
>
> 4. Open the printed HTTPS URL on a phone with Tailscale off. Choose CTH-04 and **Discuss this trial**. Ask “Who sponsors this study?” twice, try Replay, deny microphone access and try typing. Switch cases and confirm the old answer clears. Visitors should see no private sign-in, uploads or patient records. Browser speech recognition may use a remote service. Use fictional details only.
>
> 5. End the foreground Funnel with Ctrl+C. To remove a remaining route, run `sudo -n hydrascale tailscale jonesnoaht -- funnel --https=10000 off`. Check `sudo -n hydrascale tailscale jonesnoaht -- funnel status` and verify the external URL has closed before stopping Streamlit. Leave all other routes intact. See the [Funnel command reference](https://tailscale.com/docs/reference/tailscale-cli/funnel).

## Hydrascale

The class demo node is Hydrascale tailnet `jonesnoaht`, namespace `ns-jonesnoaht`, node `nixos-1` (`100.116.158.55`, `nixos-1.tail3ccf11.ts.net`). That is not the host tailnet `nixos` (`100.95.41.78`).

`hydrascale exec` changes the network namespace only. A bare `tailscale` inside that exec uses the host daemon socket and can print `Logged out` while `nixos-1` is logged in. Status, Serve, and Funnel for this node use `hydrascale tailscale`.

```bash
sudo -n hydrascale status
sudo -n hydrascale tailscale jonesnoaht -- status
sudo -n hydrascale exec jonesnoaht -- ip link set lo up
sudo -n hydrascale exec jonesnoaht -- /run/current-system/sw/bin/bash -lc 'cd "$1" && exec uv run --locked streamlit run public_demo.py --server.address=127.0.0.1 --server.port=8095 --server.headless=true --server.fileWatcherType=none --client.toolbarMode=minimal --client.showErrorDetails=none --browser.gatherUsageStats=false' _ /path/to/clean-checkout
sudo -n hydrascale exec jonesnoaht -- curl -fsS http://127.0.0.1:8095/_stcore/health
sudo -n hydrascale tailscale jonesnoaht -- funnel --https=10000 http://127.0.0.1:8095
sudo -n hydrascale tailscale jonesnoaht -- funnel --https=10000 off
```

`/bin/bash` is absent inside the exec. Use `/run/current-system/sw/bin/bash`. The exec keeps the caller’s working directory, so the command must `cd` to the clean checkout. Bring `lo` up before a `127.0.0.1` bind. Do not `tailscale serve reset`. Leave the private app on 8094 and the existing Serve routes on 443 and 8443 unchanged.

## Git workflow (build locally, push to branch)
```bash
git checkout -b bionic/dev-phase-1
# ... make changes ...
git add .
git commit -m "Phase 1: matching MVP foundation"
git push origin bionic/dev-phase-1
```

## Documentation

The docs site source is `docs/` with `mkdocs.yml` and `.readthedocs.yaml`. Build it locally with:

```bash
nix-shell -p 'python312.withPackages (ps: [ ps.mkdocs ps.mkdocs-material ])' --run 'mkdocs build -d /tmp/close-to-home-mkdocs-site'
```

Read the Docs builds that same config when this branch is connected to a project. Connecting the GitHub repository is a separate step on readthedocs.org.

The visit walkthrough is `docs/provider-walkthrough.md`. The running page radio is **Patient workspace**, **Matching**, and **About & Safety**. Screenshots in `docs/images/` are from an earlier Provider Dashboard.

## Visit shell

Class app: `https://nixos-1.tail3ccf11.ts.net:8443/`. Class docs: `https://nixos-1.tail3ccf11.ts.net/`.

The page has a patient login and a provider login. A patient sees only that patient's saved profile. A provider sees the saved profiles. There is no role selector that grants provider. Authored record details are labeled editable fields. A saved profile opens when it is selected.

Find matching trials uses the saved store. The Matching page includes a paginated list of stored studies and an NCT lookup. The page does not start a corpus download.

After selecting one trial, type a question or press **Start Listening**. Edit the transcript and press **Get answer**, or turn on **Automatically ask after speaking**. Replay and stop work in the browser. Phase, sponsor, ID, title and nearest-site questions use the selected record directly. Other supported questions use a question-specific evidence excerpt and a cited NaviGator answer. Checked answers are cached only in the current session. Voice cannot edit records, flags or the kept selection. Use fictional details only because a browser may send audio to its speech service.

Partial in this checkout: FHIR and C-CDA intake, a private Qdrant index, prose-criterion labeling, the curator explanation store, pill-bottle photos, visual page retrieval, a full visit export, and TrialGPT or mCODE evaluation numbers.

## UX flow review

The visit review lives in `ux_review/`. It checks the keep gate, invented intake defaults, and contrast. It does not call a model.

```bash
./.venv/bin/python -m ux_review
```

Read `ux_review/README.md` before changing patient-facing screens. A blocking finding is a failed change even if the screen looks better.
