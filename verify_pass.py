"""Verify scanned QR entry pass ticket IDs against the generated manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFAULT_MANIFEST = Path("passes") / "manifest.json"


def load_manifest(manifest_path: Path) -> dict:
    """Load ticket manifest JSON from disk."""
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"Manifest not found at '{manifest_path}'. Run generate_passes.py first."
        )
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def verify_ticket_id(ticket_id: str, manifest: dict) -> tuple[bool, dict | None]:
    """Check whether a ticket ID exists in the manifest."""
    normalized = ticket_id.strip().upper()
    if not normalized:
        return False, None
    tickets = manifest.get("tickets", {})
    record = tickets.get(normalized)
    if record is None:
        return False, None
    return True, {"ticket_id": normalized, **record}


def decode_qr_from_image(image_path: Path) -> str:
    """Optionally decode a QR code from an image file using OpenCV."""
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV (opencv-python) is required to decode QR images directly."
        ) from exc

    img = cv2.imread(str(image_path))
    if img is None:
        raise ValueError(f"Could not read image file: '{image_path}'")
    detector = cv2.QRCodeDetector()
    data, _, _ = detector.detectAndDecode(img)
    if not data:
        raise ValueError(f"No QR code found in '{image_path}'")
    return data.strip()


def print_result(is_valid: bool, queried_id: str, record: dict | None) -> None:
    """Pretty-print verification outcome."""
    if is_valid and record is not None:
        print(f"VALID   | {record['ticket_id']}")
        print(f"  Name  : {record['name']}")
        print(f"  Event : {record['event']}")
        print(f"  Year  : {record['year']}  |  Branch: {record['branch']}")
        print(f"  Email : {record['email']}")
    else:
        print(f"INVALID | '{queried_id}' is not a registered ticket ID.")


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Verify whether a scanned QR ticket ID is valid."
    )
    parser.add_argument(
        "ticket_id",
        nargs="?",
        help="Scanned ticket ID to verify (e.g. TES-2026-1A2B3C4D5E)",
    )
    parser.add_argument(
        "-m",
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help=f"Path to manifest.json (default: {DEFAULT_MANIFEST})",
    )
    parser.add_argument(
        "--image",
        type=Path,
        help="Optional pass image path to decode QR and verify (requires OpenCV)",
    )
    return parser.parse_args()


def main() -> int:
    """CLI entrypoint."""
    args = parse_args()
    try:
        manifest = load_manifest(args.manifest)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.image is not None:
        try:
            queried_id = decode_qr_from_image(args.image)
        except (RuntimeError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        is_valid, record = verify_ticket_id(queried_id, manifest)
        print_result(is_valid, queried_id, record)
        return 0 if is_valid else 1

    if args.ticket_id:
        is_valid, record = verify_ticket_id(args.ticket_id, manifest)
        print_result(is_valid, args.ticket_id, record)
        return 0 if is_valid else 1

    # Interactive mode when no ticket_id is passed
    total = len(manifest.get("tickets", {}))
    print(f"Loaded {total} valid passes for '{manifest.get('event', 'Event')}'.")
    print("Enter or scan a ticket ID (or type 'quit' to exit):")
    while True:
        try:
            entered = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if entered.lower() in {"q", "quit", "exit"}:
            break
        if not entered:
            continue
        is_valid, record = verify_ticket_id(entered, manifest)
        print_result(is_valid, entered, record)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
