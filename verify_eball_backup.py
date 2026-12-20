"""Compare a raw or hex backup with AimKing's bundled default offline."""
import argparse
import base64
import hashlib
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="raw 208-byte backup")
    source.add_argument("--hex", help="hexadecimal backup")
    args = parser.parse_args()
    try:
        data = args.file.read_bytes() if args.file else bytes.fromhex(args.hex)
        if len(data) != 208:
            parser.error(f"expected 208 bytes, got {len(data)}")
        smali = Path(__file__).resolve().parent / (
            "v5work/smali2/com/hj/assistpro/activity/WelcomeActivity.smali"
        )
        line = smali.read_text(encoding="utf-8").splitlines()[2031].strip()
        prefix = 'const-string v1, "'
        if not line.startswith(prefix) or not line.endswith('"'):
            parser.error("unexpected literal at WelcomeActivity.smali line 2032")
        inner = base64.b64decode(line[len(prefix):-1], validate=True)
        default = base64.b64decode(inner, validate=True)
        if len(inner) != 280 or len(default) != 208:
            parser.error("unexpected bundled default length")
    except (OSError, ValueError, IndexError) as error:
        parser.error(str(error))
    print("SHA-256", hashlib.sha256(data).hexdigest())
    print("Matches bundled default", "yes" if data == default else "no")


if __name__ == "__main__":
    main()
