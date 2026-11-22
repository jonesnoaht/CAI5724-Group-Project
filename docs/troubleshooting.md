# Troubleshooting

## The page does not open on this computer

This computer is not on the `jonesnoaht` MagicDNS suffix. Use `http://10.200.2.218:8094/`. A request to `http://100.116.158.55:8094` from this computer times out even when classmates on that tailnet can open it.

## The tailnet name returns 404 on port 80

Port 80 answers only when the request host is `nixos-1` or `nixos-1.tail3ccf11.ts.net`. The raw IP on port 80 is not that host. Use port 8094.

## Intake did not fill a field that is in the file

The uploader reads `.txt`, `.pdf`, and `.docx` text. It does not read FHIR JSON or C-CDA XML. Save a plain-text note first. The mock reader also skips a fact it does not recognize, including a procedure name, a lab name, and an incidental organ word. An empty field in that case is the expected result.

To match against a complete fictional profile, use **Select a loaded vignette profile** instead of auto-fill. That control loads the authored profile. It does not parse the note.

## Matching fails after a profile is saved

The embedding package is not installed. A live similarity rank fails. That failure is separate from intake. A saved profile can still be complete.
