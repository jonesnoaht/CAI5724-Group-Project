# Troubleshooting

## The phone cannot open the app

Open `https://nixos-1.tail3ccf11.ts.net:8443/` with Tailscale connected to `jonesnoaht.github`. `https://nixos-1.tail3ccf11.ts.net/` is these docs. `nixos.tailb91843.ts.net` is a different tailnet.

## The health check is not ok

On this computer, open `http://10.200.2.218:8094/_stcore/health`. The running app returns `ok`. If that request fails, the Streamlit process on port 8094 inside the `jonesnoaht` namespace is down. Start it with the command in [Open the app](quickstart.md).

## Matching cannot run

The warning names `missing_matching_inputs`. Fill the named fields on **Patient workspace** and save again. Search radius is the control on **Matching**.

## Find matching trials returns an empty list

Read the sentence on the page. It names the gap: no stored studies, none list this diagnosis, or none inside the radius. The closest id, when the page prints one, is the nearest study outside the radius.

A study inside the radius with no stored eligibility statements is named on the page. That gap is a missing embedding, not a lower similarity rank.

## The Records tab lists the wrong note

Records shows the active profile's authored file, or an upload stored for this profile. Select that profile again from **Profile start** before you upload. An upload stores the note. It leaves the saved field values as they were.

## Conflict review says Review pending

Choose **Scan the ingested note**. The scan reads the stored note. It leaves the saved profile fields as saved.
