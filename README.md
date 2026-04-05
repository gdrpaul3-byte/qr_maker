# qr_maker

Offline QR code generator that writes both PNG and SVG outputs from a single URL input.

## Files

- `make_qr.py`: interactive CLI script
- `tests/test_make_qr.py`: unit tests
- `requirements.txt`: runtime dependency list

## Setup

```powershell
python -m pip install -r requirements.txt
```

## Run

```powershell
python make_qr.py
```

The script asks for:

1. a URL
2. an optional file name

If you leave the file name blank, it derives one automatically from the URL and writes both `.png` and `.svg` files.

## Test

```powershell
python -m unittest discover -s tests -v
```

## Notes

- Non-code outputs were separated from this repo and moved to the sibling folder `../outputs/qr_maker/`.
- Generated image and 3D files are ignored by Git to keep the repository clean.
