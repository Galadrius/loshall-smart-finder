# Loshall Smart Finder: WORLD TAG A2 BLE Image Uploader

Reverse-engineered Bluetooth Low Energy (BLE) image uploading for the **Loshall WORLD TAG A2** four-colour e-paper tracking tag, without using the Eikon Android app.

> **Project status:** Working on one tested WORLD TAG A2. The upload protocol, four-colour encoding and 180° orientation correction have been tested on physical hardware. Compatibility with other models or firmware versions is not established.

## Features

- Upload **PNG, JPEG, BMP or WebP** photos to the 200 × 200 e-paper display.
- Preserve aspect ratio, centre the image and fill unused space with white rather than cropping.
- Convert to **black, white, red and yellow**, with optional Floyd–Steinberg dithering.
- Apply the tested tag's **180° orientation correction** automatically.
- Generate a local **PNG preview** before sending anything.
- Keep uploading opt-in via `--send` (no BLE connection in preview-only mode).
- Generate a **calibration pattern** to inspect visible display edges.
- Set a configurable photo margin to account for the physical bezel.

## Hardware and compatibility

| Item | Tested configuration |
|---|---|
| Device | Loshall WORLD TAG A2 |
| Display | 200 × 200, four-colour e-paper |
| Connection | Bluetooth Low Energy |
| Tested client | Python with Bleak |
| Reference app analysed | Eikon for Android 1.0.7 |

The **black bezel physically covers some outer display pixels**. The full 200 × 200 image is transmitted, but **`--margin 6`** was found to give the best visible result on the tested unit. That leaves up to **188 × 188 pixels** for the photograph. This is a physical fit adjustment, not a protocol limitation.

## Quick start

### 1. Install Python and dependencies

Use Python 3 with a working Bluetooth adapter. From the repository directory:

```powershell
python -m pip install -r requirements.txt
```

For a virtual environment (optional):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On Linux or macOS, activate with `source .venv/bin/activate` instead. BLE support and permissions depend on the operating system and adapter.

### 2. Preview a photograph (no upload)

```powershell
python ble_upload_photo_calibrate.py "photo.jpg" --dither --margin 6
```

The script saves `photo_preview.png` next to the input photo. **Nothing is sent** without `--send`.

### 3. Upload after inspecting the preview

Press the tag's physical button briefly if it is not discoverable, then run:

```powershell
python ble_upload_photo_calibrate.py "photo.jpg" --dither --margin 6 --send
```

**Note:** The tested script's default photo margin is **10 pixels**. Pass **`--margin 6`** explicitly to use the margin established by calibration. If you later change the script's default to 6, you can omit the option.

### 4. Generate a calibration image

```powershell
python ble_upload_photo_calibrate.py --calibrate
```

This saves `calibration_preview.png` in the current directory. To display it on the tag:

```powershell
python ble_upload_photo_calibrate.py --calibrate --send
```

Calibration deliberately uses the full 200 × 200 area rather than the photo safety margin. The pattern has concentric rings at known distances from the image edge. The 180° correction is applied by default.

## Command-line options

| Option | Purpose |
|---|---|
| `photo` | Input PNG, JPEG, BMP or WebP path; not needed with `--calibrate` |
| `--send` | Actually transmit to the tag; otherwise preview only |
| `--dither` | Enable Floyd–Steinberg dithering for photographs |
| `--margin N` | Minimum white margin per side for photos; **4 recommended** for tested hardware |
| `--calibrate` | Generate the full-size border calibration pattern |
| `--preview PATH` | Save the preview at a specified path |
| `--no-rotate` | Disable the default 180° correction |
| `--order row` | Row-major pixel order (default and tested mode) |
| `--order column` | Alternative column-major packing; not verified for this tag |

Examples:

```powershell
# Preview without dithering
python ble_upload_photo_calibrate.py "portrait.webp" --margin 4

# Save preview under a custom filename
python ble_upload_photo_calibrate.py "portrait.webp" --dither --margin 4 --preview "portrait_tag.png"

# Compare with full-bleed output (preview only)
python ble_upload_photo_calibrate.py "portrait.webp" --margin 0
```

## How uploading works

1. Fit the photo inside the display's safe area and place it on a white 200 × 200 canvas.
2. Convert to the four supported colours; optionally dither.
3. Rotate 180° and encode four 2-bit pixels per byte (10,000 bytes total).
4. Connect over BLE, subscribe to notifications and send the transfer-start command.
5. Send numbered image chunks, with the special final packet index.
6. Check the device's completion notification.

For packet structures, GATT UUIDs, CRC, captured responses, evidence levels and unresolved questions, see **[WORLD_TAG_A2_BLE_PROTOCOL.md](WORLD_TAG_A2_BLE_PROTOCOL.md)**.

## Images

The [`img/`](img/) folder is intended for photos of the **device**, **packaging** and a **test image displayed on the tag**.

- `img/world-tag-a2-packaging.png`
- `img/world-tag-a2-display-test.png`

## Repository files

```text
loshall-smart-finder/
├── README.md
├── WORLD_TAG_A2_BLE_PROTOCOL.md
├── ble_upload_photo_calibrate.py
├── requirements.txt
└── img/
    └── [...].png
```

## Limitations and safety

- Tested against one physical WORLD TAG A2; other variants may differ.
- BLE discovery may require pressing the tag button.
- Uploading changes the image on the tag; **always inspect the preview first**.
- No guarantee is made about interrupted transfers, recovery, long-term reliability or firmware compatibility.
- The additional undocumented proprietary BLE service is **not** required for uploading and should not be probed with arbitrary commands.
- This is an independent interoperability project, **not affiliated with or endorsed by Loshall, Eikon or the device manufacturer**.

## Credits and protocol research

Protocol details were reconstructed from **Eikon for Android 1.0.7** using JADX, and validated through Python/Bleak experiments and physical display tests. See the protocol specification for attribution, captured messages and open questions.

## License

**No license has been selected yet.** Add a `LICENSE` file before offering reuse rights to others. Publishing source on GitHub does not by itself grant an open-source license.
