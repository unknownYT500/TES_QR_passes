# TES QR Entry Pass Generator

Generates deterministic, print-ready PNG entry passes with QR codes from a registrations CSV list, plus a bonus CLI script and standalone web page to verify scanned ticket IDs.

## Features
- **Deterministic & unique ticket IDs**: Derived via SHA-256 of the event and normalized email (`TES-2026-XXXXXXXXXX`), so every person gets a unique ID that stays identical across reruns.
- **CSV cleanup & deduplication**: Skips blank/incomplete rows and deduplicates registrants by email (case- and whitespace-insensitive).
- **Clean pass design**: Displays attendee name (auto-scaled for long names), event, year, branch, ticket ID, and a high-contrast QR code encoding the ticket ID.
- **Bonus verification tools**:
  - `verify_pass.py`: CLI and interactive ticket ID checker (also supports decoding a pass PNG directly via `--image` when OpenCV is installed).
  - `verify.html`: Offline-capable web page automatically synced with `passes/manifest.json`.

## Setup

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

## Generate Entry Passes

```bash
python generate_passes.py
```

Optional flags:

```bash
python generate_passes.py --input registrations.csv --output passes --event "TES Tech Summit 2026" --venue "Main Auditorium • Dec 20, 2026"
```

Outputs:
- `passes/<ticket_id>_<name>.png` — one PNG entry pass per unique registrant
- `passes/manifest.json` — ticket registry used for verification
- Updates the embedded ticket list inside `verify.html`

## Verify a Scanned Ticket ID (Bonus)

**CLI:**

```bash
python verify_pass.py TES-2026-XXXXXXXXXX
```

Or run interactive desk mode:

```bash
python verify_pass.py
```

**Browser:**

Open `verify.html` in any browser and enter or paste a scanned ticket ID (or pass `?id=TES-2026-0CB3716DB5` in the URL).

## Screenshots

### Sample Generated Passes

![Ishaan Gupta Entry Pass](screenshots/pass_1_ishaan_gupta.png)
![Ananya Iyer Entry Pass](screenshots/pass_2_ananya_iyer.png)
![Vikramaditya Rajagopalan Entry Pass](screenshots/pass_3_vikramaditya_rajagopalan.png)

### Bonus Ticket Verifier (`verify.html`)

![QR Entry Pass Verifier](screenshots/verifier_web_valid.png)

## Run Tests

```bash
pytest
```
