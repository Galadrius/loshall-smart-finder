# SPDX-License-Identifier: BSD-3-Clause
#
# Copyright (c) 2026, [Your Name or GitHub Username]
#
# WORLD TAG A2 BLE Image Uploader
#
# Independently developed Bluetooth LE image uploader for the
# Loshall WORLD TAG A2 four-colour e-paper display.
#
# Protocol reverse-engineered from Eikon for Android 1.0.7
# and verified through testing on physical hardware.
#
# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the repository root for details.
#
# This project is not affiliated with or endorsed by
# Loshall or the manufacturer of the device.

import asyncio
import argparse
import secrets
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFont

TARGET = "WORLD TAG A2"

WRITE_UUID = "0000fff3-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000fff4-0000-1000-8000-00805f9b34fb"

def crc16(data):
    crc = 0xFFFF

    for b in data:
        c = (((crc >> 8) | (crc << 8)) & 0xFFFF) ^ b
        c ^= (c & 255) >> 4
        c ^= (c << 12) & 0xFFFF
        crc = c ^ (((c & 255) << 5) & 0xFFFF)

    return crc & 0xFFFF

def encode_packet(command, index, payload):
    raw = bytearray([0xBC, command])
    raw += index.to_bytes(2, "big")
    raw += bytes([0, 0, len(payload)])
    raw += payload
    raw += bytes([0, 0, 0xAA])

    raw[4:6] = secrets.token_bytes(2)

    if raw[4] % 2 == 0:
        for i in range(7, len(raw) - 3):
            raw[i] ^= raw[5]

    checksum = crc16(raw[:-3])
    raw[-3:-1] = checksum.to_bytes(2, "big")

    return bytes(raw)

PALETTE = [(0, 0, 0), (255, 255, 255), (255, 0, 0), (255, 255, 0)]
CODES = [3, 2, 0, 1]  # Original tag codes: black, white, red, yellow

def calibration_pattern():
    """Concentric one-pixel square rings, with offset labels on each side."""
    im = Image.new("RGB", (200, 200), "white")
    draw = ImageDraw.Draw(im)
    # Each ring is at the specified distance from the physical image edge.
    offsets = (0, 2, 4, 6, 8, 10, 12, 16, 20)
    colors = ("black", "red", "black", "red", "black", "red", "black", "red", "black")
    for n, color in zip(offsets, colors):
        draw.rectangle((n, n, 199-n, 199-n), outline=color, width=1)
    # A clear center marker, orientation marks and reference text.
    draw.line((96, 100, 104, 100), fill="black")
    draw.line((100, 96, 100, 104), fill="black")
    draw.text((66, 88), "TOP", fill="black")
    draw.text((56, 109), "200 x 200", fill="black")
    draw.text((43, 125), "0 2 4 6 8 10", fill="black")
    return im

def prepare_photo(path, margin=10):
    with Image.open(path) as source:
        source = ImageOps.exif_transpose(source)
        source.thumbnail((200 - 2*margin, 200 - 2*margin), Image.Resampling.LANCZOS)
        rgba = source.convert("RGBA")
        white = Image.new("RGBA", rgba.size, "white")
        white.alpha_composite(rgba)
        photo = white.convert("RGB")
    canvas = Image.new("RGB", (200, 200), "white")
    canvas.paste(photo, ((200-photo.width)//2, (200-photo.height)//2))
    return canvas

def quantize(canvas, dither=False):
    pixels = [list(map(float, canvas.getpixel((x, y)))) for y in range(200) for x in range(200)]
    indices = []
    for y in range(200):
        for x in range(200):
            i = y*200+x
            old = pixels[i]
            k = min(range(4), key=lambda k: sum(w*(old[c]-PALETTE[k][c])**2
                       for c,w in enumerate((0.30, 0.59, 0.11))))
            indices.append(k)
            if dither:
                errors = [old[c]-PALETTE[k][c] for c in range(3)]
                for dx,dy,f in ((1,0,7/16),(-1,1,3/16),(0,1,5/16),(1,1,1/16)):
                    xx,yy=x+dx,y+dy
                    if 0<=xx<200 and 0<=yy<200:
                        target=pixels[yy*200+xx]
                        for c in range(3):
                            target[c]=max(0,min(255,target[c]+f*errors[c]))
    preview=Image.new("RGB",(200,200))
    preview.putdata([PALETTE[k] for k in indices])
    return indices, preview

def pack_image(indices, order="row"):
    result=bytearray(10000)
    if order=="row":
        coords=((x,y) for y in range(200) for x in range(200))
    else:
        coords=((x,y) for x in range(199,-1,-1) for y in range(200))
    for i,(x,y) in enumerate(coords):
        result[i//4] |= CODES[indices[y*200+x]] << (6-2*(i%4))
    return bytes(result)

def decode_notification(data):
    value = bytearray(data)

    if len(value) > 10 and value[4] % 2 == 0:
        for i in range(7, len(value) - 3):
            value[i] ^= value[5]

    return bytes(value)

async def main(args, image):
    if not args.send:
        print("DRY RUN: preview only; no Bluetooth connection.")
        return
    from bleak import BleakScanner, BleakClient
    print("Scanning for WORLD TAG A2...")
    print("Press the tag button if necessary.")

    devices = await BleakScanner.discover(timeout=15)

    device = next(
        (d for d in devices if d.name == TARGET),
        None
    )

    if device is None:
        print("Tag not found.")
        return

    print("Found:", device.name)
    print("Address:", device.address)

    start_ack = asyncio.Event()
    completed = asyncio.Event()

    status = {"code": None}

    def notification_handler(sender, data):
        decoded = decode_notification(data)

        print(
            "Notification:",
            decoded.hex(" ")
        )

        if len(decoded) < 2 or decoded[0] != 0xCC:
            return

        if decoded[1] == 0xA1:
            start_ack.set()

        elif decoded[1] == 0xF1 and len(decoded) > 7:
            status["code"] = decoded[7]
            completed.set()

    async with BleakClient(device, timeout=20) as client:
        print("Connected.")

        await client.start_notify(
            NOTIFY_UUID,
            notification_handler
        )

        mtu = client.mtu_size

        # 210-byte packet requires ATT MTU >= 213
        chunk_size = 200 if mtu >= 213 else 10

        print("Reported MTU:", mtu)
        print("Chunk size:", chunk_size)

        chunks = [
            image[i:i + chunk_size]
            for i in range(0, len(image), chunk_size)
        ]

        print("Image size:", len(image))
        print("Number of chunks:", len(chunks))

        # Start image transfer
        start_payload = (
            bytes([chunk_size]) +
            len(image).to_bytes(4, "big")
        )

        start_packet = encode_packet(
            0xA1,
            0xFFFF,
            start_payload
        )

        print("Sending A1 start command...")

        await client.write_gatt_char(
            WRITE_UUID,
            start_packet,
            response=False
        )

        try:
            await asyncio.wait_for(
                start_ack.wait(),
                timeout=12
            )
        except asyncio.TimeoutError:
            print("No A1 acknowledgement received.")
            return

        print("A1 acknowledged. Sending image...")

        for i, chunk in enumerate(chunks):
            if i == len(chunks) - 1:
                index = 0xFFFF
            else:
                index = i + 1

            packet = encode_packet(
                0xA2,
                index,
                chunk
            )

            await asyncio.sleep(0.3)

            await client.write_gatt_char(
                WRITE_UUID,
                packet,
                response=False
            )

            if (i + 1) % 25 == 0:
                print(
                    f"Sent {i + 1}/{len(chunks)} packets"
                )

            if completed.is_set():
                break

        print("Waiting for completion...")

        if not completed.is_set():
            try:
                await asyncio.wait_for(
                    completed.wait(),
                    timeout=45
                )
            except asyncio.TimeoutError:
                print("No completion notification.")

        if completed.is_set():
            print("Completion status:", status["code"])

        await client.stop_notify(NOTIFY_UUID)

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description="Four-colour photo upload and display-edge calibration")
    parser.add_argument("photo", nargs="?", type=Path, help="PNG, JPEG, BMP or WebP photograph")
    parser.add_argument("--calibrate", action="store_true", help="Generate concentric border calibration pattern")
    parser.add_argument("--margin", type=int, default=4, help="Photo safety margin in pixels per side (default: 6)")
    parser.add_argument("--dither", action="store_true", help="Floyd-Steinberg photo dithering")
    parser.add_argument("--no-rotate", action="store_true", help="Disable default 180-degree rotation")
    parser.add_argument("--preview", type=Path, help="Output preview PNG path")
    parser.add_argument("--order", choices=["row", "column"], default="row")
    parser.add_argument("--send", action="store_true", help="Upload to tag")
    args=parser.parse_args()
    if not 0<=args.margin<=99:
        parser.error("--margin must be between 0 and 99")
    if not args.calibrate and args.photo is None:
        parser.error("Provide a photograph or --calibrate")
    try:
        if args.calibrate:
            canvas=calibration_pattern()
            # Calibration is exact, with no dithering or margin; orientation correction still applies.
            dither=False
        else:
            canvas=prepare_photo(args.photo,args.margin)
            dither=args.dither
        if not args.no_rotate:
            canvas=canvas.transpose(Image.Transpose.ROTATE_180)
        indices,preview=quantize(canvas,dither)
        preview_path=args.preview or (Path("calibration_preview.png") if args.calibrate
                      else args.photo.with_name(args.photo.stem+"_preview.png"))
        preview.save(preview_path)
        print("Preview saved:",preview_path)
        image=pack_image(indices,args.order)
        assert len(image)==10000
    except (OSError,ValueError) as exc:
        parser.error(str(exc))
    asyncio.run(main(args,image))
