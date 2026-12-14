"""Generate deterministic QR entry passes from a registrations CSV file."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import qrcode
from PIL import Image, ImageDraw, ImageFont

DEFAULT_EVENT = "TES Tech Summit 2026"
DEFAULT_VENUE = "Main Auditorium  •  Dec 20, 2026"
DEFAULT_INPUT = Path("registrations.csv")
DEFAULT_OUTPUT_DIR = Path("passes")
DEFAULT_MANIFEST = DEFAULT_OUTPUT_DIR / "manifest.json"
DEFAULT_VERIFY_HTML = Path("verify.html")

CARD_WIDTH = 1060
CARD_HEIGHT = 500
DIVIDER_X = 700


@dataclass(frozen=True)
class Registration:
    """Cleaned registration entry."""

    name: str
    email: str
    year: str
    branch: str
    event: str
    ticket_id: str


@dataclass
class ParseStats:
    """Summary of CSV parsing and deduplication."""

    total_rows: int = 0
    valid_count: int = 0
    skipped_blank: int = 0
    skipped_incomplete: int = 0
    skipped_duplicates: int = 0


def normalize_whitespace(value: str) -> str:
    """Collapse surrounding and repeated internal whitespace."""
    return " ".join(value.strip().split())


def make_ticket_id(email: str, event: str) -> str:
    """Generate a deterministic, unique ticket ID from normalized email and event.

    Rerunning the script with the same email and event always yields the exact
    same ticket ID.
    """
    normalized_key = f"{normalize_whitespace(event).lower()}|{email.strip().lower()}"
    digest = hashlib.sha256(normalized_key.encode("utf-8")).hexdigest().upper()
    return f"TES-2026-{digest[:10]}"


def format_year_label(year: str) -> str:
    """Format year string cleanly for pass display."""
    cleaned = year.strip()
    ordinals = {"1": "1st Year", "2": "2nd Year", "3": "3rd Year", "4": "4th Year"}
    return ordinals.get(cleaned, f"Year {cleaned}" if cleaned.isdigit() else cleaned)


def slugify(value: str) -> str:
    """Create a filesystem-safe lowercase slug from a name."""
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "attendee"


def load_registrations(
    csv_path: Path, event: str
) -> tuple[list[Registration], ParseStats]:
    """Load, clean, and deduplicate registrations from CSV."""
    stats = ParseStats()
    registrations: list[Registration] = []
    seen_emails: set[str] = set()
    seen_ticket_ids: set[str] = set()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV file '{csv_path}' is empty or missing a header row.")

        normalized_fields = {
            name.strip().lower(): name for name in reader.fieldnames if name
        }
        required = {"name", "email", "year"}
        missing_cols = required - set(normalized_fields.keys())
        if missing_cols:
            raise ValueError(
                f"CSV missing required columns: {', '.join(sorted(missing_cols))}"
            )

        for row in reader:
            stats.total_rows += 1
            cleaned_row = {
                (k.strip().lower() if k else ""): (v or "").strip()
                for k, v in row.items()
                if k is not None
            }

            if all(value == "" for value in cleaned_row.values()):
                stats.skipped_blank += 1
                continue

            name = normalize_whitespace(cleaned_row.get("name", ""))
            email = cleaned_row.get("email", "").strip().lower()
            year = normalize_whitespace(cleaned_row.get("year", ""))
            branch = normalize_whitespace(cleaned_row.get("branch", "")).upper() or "N/A"

            if not name or not email or not year:
                stats.skipped_incomplete += 1
                continue

            if email in seen_emails:
                stats.skipped_duplicates += 1
                continue

            ticket_id = make_ticket_id(email=email, event=event)
            if ticket_id in seen_ticket_ids:
                raise RuntimeError(
                    f"Ticket ID collision detected for {email}: {ticket_id}"
                )

            seen_emails.add(email)
            seen_ticket_ids.add(ticket_id)
            registrations.append(
                Registration(
                    name=name,
                    email=email,
                    year=year,
                    branch=branch,
                    event=event,
                    ticket_id=ticket_id,
                )
            )

    stats.valid_count = len(registrations)
    return registrations, stats


def _load_font(candidates: Iterable[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Try loading a TrueType font from candidate paths, falling back safely."""
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_candidates: list[str],
    max_width: int,
    start_size: int,
    min_size: int = 20,
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Scale font size down until text fits within max_width."""
    for size in range(start_size, min_size - 1, -2):
        font = _load_font(font_candidates, size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
    return _load_font(font_candidates, min_size)


def build_qr_image(payload: str, target_size: int = 270) -> Image.Image:
    """Create a crisp black-on-white QR code image with a generous quiet zone."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")
    return qr_img.resize((target_size, target_size), Image.Resampling.NEAREST)


def _draw_pill(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: str,
    outline: str,
    text_fill: str,
    radius: int,
) -> None:
    """Draw a rounded pill with centered text."""
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=outline, width=2)
    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    tx = x0 + (x1 - x0 - text_w) // 2 - bbox[0]
    ty = y0 + (y1 - y0 - text_h) // 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=text_fill)


def render_pass(reg: Registration, venue: str = DEFAULT_VENUE) -> Image.Image:
    """Render an entry pass PNG image for a single registration."""
    sans_bold = [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ]
    sans_regular = [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ]
    mono_bold = [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\courbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Courier New Bold.ttf",
    ]

    margin = 20
    inner_w = CARD_WIDTH - 2 * margin
    inner_h = CARD_HEIGHT - 2 * margin
    rel_divider_x = DIVIDER_X - margin

    # Draw card interior first, then mask to clean rounded corners
    card = Image.new("RGB", (inner_w, inner_h), "#0F172A")
    draw = ImageDraw.Draw(card)

    # Right stub white panel
    draw.rectangle([rel_divider_x, 0, inner_w, inner_h], fill="#FFFFFF")

    # Left accent stripe (clipped cleanly by card mask)
    draw.rectangle([0, 0, 12, inner_h], fill="#38BDF8")

    # Top society badge + pass tag
    badge_font = _load_font(sans_bold, 14)
    tag_font = _load_font(sans_bold, 14)
    _draw_pill(
        draw,
        box=(42, 30, 292, 64),
        text="TES  •  TECHNICAL SOCIETY",
        font=badge_font,
        fill="#1E293B",
        outline="#38BDF8",
        text_fill="#38BDF8",
        radius=17,
    )
    draw.text((555, 39), "ENTRY PASS", font=tag_font, fill="#94A3B8")

    # Event title & venue
    event_font = _fit_text(
        draw, reg.event, sans_bold, max_width=600, start_size=34, min_size=22
    )
    venue_font = _load_font(sans_regular, 18)
    draw.text((42, 88), reg.event, font=event_font, fill="#F8FAFC")
    draw.text((42, 134), venue, font=venue_font, fill="#94A3B8")

    # Horizontal rule
    draw.line([(42, 178), (rel_divider_x - 38, 178)], fill="#1E293B", width=2)

    # Attendee Name
    label_font = _load_font(sans_bold, 13)
    draw.text((42, 200), "ATTENDEE", font=label_font, fill="#64748B")
    name_font = _fit_text(
        draw, reg.name, sans_bold, max_width=590, start_size=40, min_size=22
    )
    draw.text((42, 222), reg.name, font=name_font, fill="#FFFFFF")

    # Metadata columns: YEAR, BRANCH, STATUS
    meta_value_font = _load_font(sans_bold, 22)
    draw.text((42, 306), "YEAR", font=label_font, fill="#64748B")
    draw.text((42, 328), format_year_label(reg.year), font=meta_value_font, fill="#E2E8F0")

    draw.text((230, 306), "BRANCH", font=label_font, fill="#64748B")
    draw.text((230, 328), reg.branch, font=meta_value_font, fill="#E2E8F0")

    draw.text((420, 306), "STATUS", font=label_font, fill="#64748B")
    status_font = _load_font(sans_bold, 15)
    _draw_pill(
        draw,
        box=(420, 326, 565, 360),
        text="CONFIRMED",
        font=status_font,
        fill="#064E3B",
        outline="#10B981",
        text_fill="#34D399",
        radius=10,
    )

    # Footer note on left panel
    footer_font = _load_font(sans_regular, 15)
    draw.text(
        (42, 408),
        "Present this QR pass at check-in  •  Non-transferable",
        font=footer_font,
        fill="#64748B",
    )

    # Perforated divider line
    for y in range(24, inner_h - 24, 18):
        draw.line([(rel_divider_x, y), (rel_divider_x, y + 9)], fill="#CBD5E1", width=3)

    # Right QR stub
    stub_center_x = (rel_divider_x + inner_w) // 2
    qr_size = 276
    qr_img = build_qr_image(reg.ticket_id, target_size=qr_size)
    qr_x = stub_center_x - qr_size // 2
    qr_y = 34
    card.paste(qr_img, (qr_x, qr_y))

    stub_label_font = _load_font(sans_bold, 12)
    ticket_font = _load_font(mono_bold, 20)
    hint_font = _load_font(sans_regular, 13)

    _draw_centered(draw, stub_center_x, 328, "TICKET ID", stub_label_font, "#64748B")
    _draw_centered(draw, stub_center_x, 350, reg.ticket_id, ticket_font, "#0F172A")
    _draw_centered(draw, stub_center_x, 392, "Scan QR to verify entry", hint_font, "#94A3B8")

    # Apply rounded-rectangle mask with semicircular ticket notches
    mask = Image.new("L", (inner_w, inner_h), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle([0, 0, inner_w - 1, inner_h - 1], radius=24, fill=255)
    notch_r = 16
    mask_draw.ellipse(
        [rel_divider_x - notch_r, -notch_r, rel_divider_x + notch_r, notch_r],
        fill=0,
    )
    mask_draw.ellipse(
        [
            rel_divider_x - notch_r,
            inner_h - notch_r,
            rel_divider_x + notch_r,
            inner_h + notch_r,
        ],
        fill=0,
    )

    canvas = Image.new("RGB", (CARD_WIDTH, CARD_HEIGHT), "#E2E8F0")
    canvas.paste(card, (margin, margin), mask)
    return canvas


def _draw_centered(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    fill: str,
) -> None:
    """Draw text horizontally centered around center_x."""
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    draw.text((center_x - text_width // 2, y), text, font=font, fill=fill)


def write_manifest(
    manifest_path: Path,
    registrations: list[Registration],
    stats: ParseStats,
    event: str,
) -> dict:
    """Write ticket lookup manifest JSON for verification."""
    manifest_data = {
        "event": event,
        "stats": asdict(stats),
        "tickets": {
            reg.ticket_id: {
                "name": reg.name,
                "email": reg.email,
                "year": reg.year,
                "branch": reg.branch,
                "event": reg.event,
            }
            for reg in registrations
        },
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
    return manifest_data


def sync_verify_html(verify_html_path: Path, manifest_data: dict) -> None:
    """Update embedded ticket registry in verify.html if the file exists."""
    if not verify_html_path.exists():
        return
    html = verify_html_path.read_text(encoding="utf-8")
    start_marker = "<!-- EMBEDDED_MANIFEST_START -->"
    end_marker = "<!-- EMBEDDED_MANIFEST_END -->"
    if start_marker in html and end_marker in html:
        before = html.split(start_marker, 1)[0]
        after = html.split(end_marker, 1)[1]
        payload = json.dumps(manifest_data, indent=2)
        replacement = (
            f"{start_marker}\n"
            f'  <script id="embedded-manifest" type="application/json">\n{payload}\n  </script>\n'
            f"  {end_marker}"
        )
        verify_html_path.write_text(before + replacement + after, encoding="utf-8")


def generate_all_passes(
    csv_path: Path,
    output_dir: Path,
    event: str = DEFAULT_EVENT,
    venue: str = DEFAULT_VENUE,
    manifest_path: Path | None = None,
    verify_html_path: Path | None = DEFAULT_VERIFY_HTML,
) -> tuple[list[Path], ParseStats, dict]:
    """Generate QR pass PNGs and manifest from a registrations CSV."""
    registrations, stats = load_registrations(csv_path, event=event)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Remove previously generated pass PNGs so stale passes from old CSVs don't linger
    for old_png in output_dir.glob("TES-2026-*.png"):
        old_png.unlink()

    generated_paths: list[Path] = []
    for reg in registrations:
        img = render_pass(reg, venue=venue)
        filename = f"{reg.ticket_id}_{slugify(reg.name)}.png"
        out_path = output_dir / filename
        img.save(out_path, format="PNG")
        generated_paths.append(out_path)

    target_manifest = manifest_path or (output_dir / "manifest.json")
    manifest_data = write_manifest(target_manifest, registrations, stats, event=event)
    if verify_html_path is not None:
        sync_verify_html(verify_html_path, manifest_data)

    return generated_paths, stats, manifest_data


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Generate deterministic QR entry passes from registrations CSV."
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help="Path to registrations CSV file (default: registrations.csv)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory to write pass PNGs and manifest.json (default: passes)",
    )
    parser.add_argument(
        "-e",
        "--event",
        type=str,
        default=DEFAULT_EVENT,
        help=f'Event title shown on passes (default: "{DEFAULT_EVENT}")',
    )
    parser.add_argument(
        "-v",
        "--venue",
        type=str,
        default=DEFAULT_VENUE,
        help=f'Venue and date subtitle (default: "{DEFAULT_VENUE}")',
    )
    return parser.parse_args()


def main() -> int:
    """CLI entrypoint."""
    args = parse_args()
    paths, stats, _ = generate_all_passes(
        csv_path=args.input,
        output_dir=args.output,
        event=args.event,
        venue=args.venue,
    )
    print(f"Event: {args.event}")
    print(f"Total CSV rows read: {stats.total_rows}")
    print(f"Skipped blank rows: {stats.skipped_blank}")
    print(f"Skipped incomplete rows: {stats.skipped_incomplete}")
    print(f"Skipped duplicate emails: {stats.skipped_duplicates}")
    print(f"Generated {len(paths)} unique QR entry passes in '{args.output}'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
