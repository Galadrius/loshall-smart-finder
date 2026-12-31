# WORLD TAG A2 Bluetooth LE Protocol Specification

> **Document version:** 1.0  
> **Status:** Reverse-engineered; image uploading experimentally verified  
> **Device:** Loshall WORLD TAG A2  
> **Original Android application:** Eikon (`com.zhitong.xeink`)  
> **Analysed version:** 1.0.7  
> **Independent implementation:** Python and Bleak

## Evidence conventions

- **[Verified]** Observed or successfully reproduced on the tested physical WORLD TAG A2.
- **[Eikon 1.0.7]** Recovered through static analysis of the decompiled Android application; not necessarily independently exercised.
- **[Unconfirmed]** Interpretation, generalisation, or behaviour not yet established experimentally.

These labels distinguish observations from implementation guidance. Captured hexadecimal messages are included as recorded; fields not fully understood are not assigned definitive meanings.

## 1. Overview

WORLD TAG A2 is a Bluetooth tracking tag compatible with Google's Android Find Hub ecosystem and equipped with a four-colour e-paper display. Its display can be updated using BLE without the Eikon application. **[Verified]**

The protocol was reconstructed through:

1. BLE service discovery using Bleak.
2. Static analysis of Eikon 1.0.7 with JADX.
3. Examination of packet construction and image processing.
4. Independent Python implementation.
5. Successful uploads to physical hardware, including a device-reported completion status of `0` and photographic confirmation.

**[Verified]** A 200 × 200 four-colour image was transferred successfully without firmware modification.

## 2. Device identification

### 2.1 Advertising

| Item | Value | Evidence |
|---|---|---|
| Advertised name | `WORLD TAG A2` | [Verified] |
| Observed device address | `FF:FF:1A:E0:18:56` | [Verified; device-specific] |
| Advertised service UUID | `00002644-0000-1000-8000-00805f9b34fb` | [Verified] |
| Additional discovery filter UUID | `00003644-0000-1000-8000-00805f9b34fb` | [Eikon 1.0.7; not observed advertising] |

**Do not hardcode the observed Bluetooth address** in a general-purpose client.

### 2.2 Discoverability

**[Verified]** A short press of the physical button made the device discoverable. An earlier name-based scan without a press did not find it. **[Unconfirmed]** The advertising-mode duration is unknown.

### 2.3 NFC

**[Verified]** NXP TagInfo did not detect NFC on the tested device, although the same phone detected an unrelated NFC card. **[Unconfirmed]** This does not establish whether NFC hardware is absent. Display updates were demonstrated over BLE.

## 3. Bluetooth GATT interface

### 3.1 Main application service

Service UUID: `0000fff0-0000-1000-8000-00805f9b34fb`

| Characteristic | Full UUID | Properties | Descriptor | Function |
|---|---|---|---|---|
| FFF3 | `0000fff3-0000-1000-8000-00805f9b34fb` | Write; Write Without Response | WRITE | Commands and image data [Verified] |
| FFF4 | `0000fff4-0000-1000-8000-00805f9b34fb` | Notify | NOTIFY | Device responses [Verified] |
| FFF5 | `0000fff5-0000-1000-8000-00805f9b34fb` | Read; Notify | Verify | Purpose unknown [Unconfirmed] |

Subscribe to FFF4 **before** sending commands. Write to FFF3 without requesting a GATT write response:

```python
await client.write_gatt_char(WRITE_UUID, packet, response=False)
```

**[Eikon 1.0.7]** The application selects `BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE`.

### 3.2 Additional proprietary service

| Role | UUID |
|---|---|
| Service | `5833ff01-9b8b-5191-6142-22a4536ef123` |
| Write characteristic | `5833ff02-9b8b-5191-6142-22a4536ef123` |
| Notify characteristic | `5833ff03-9b8b-5191-6142-22a4536ef123` |

**[Verified]** This service was not needed for image uploads. **[Unconfirmed]** It might relate to configuration or firmware updates. **Do not send undocumented commands to it.**

### 3.3 MTU and chunk sizes

| Parameter | Value | Evidence |
|---|---|---|
| Requested MTU | 247 | [Eikon 1.0.7] |
| Observed Windows connection MTU | 247 | [Verified] |
| Maximum ATT attribute value at MTU 247 | 244 bytes | ATT MTU minus 3-byte ATT write overhead |
| Large image chunk | 200 bytes | [Eikon 1.0.7; Verified] |
| Fallback image chunk | 10 bytes | [Eikon 1.0.7] |
| Packet size, large/fallback | 210 / 20 bytes | Packet framing plus chunk |

**[Verified]** The independent implementation used 200-byte chunks with a reported MTU of 247.

## 4. Host command packet format

| Offset | Length | Description |
|---|---:|---|
| 0 | 1 | Header `0xBC` |
| 1 | 1 | Command ID |
| 2 | 2 | Command-specific index, big-endian |
| 4 | 2 | Randomisation bytes |
| 6 | 1 | Payload length |
| 7 | Variable | Payload |
| N−3 | 2 | CRC16, big-endian |
| N−1 | 1 | Terminator `0xAA` |

**[Eikon 1.0.7]** Identified multibyte integer fields in command construction use big-endian order.

| Command | ID | Purpose | Evidence |
|---|---|---|---|
| Screen-size query | `0x01` | Query screen information | [Verified] |
| Start image transfer | `0xA1` | Initialise image upload | [Verified] |
| Image-data packet | `0xA2` | Transfer image bytes | [Verified] |
| Start contacts transfer | `0xC1` | Initialise contacts-image upload | [Eikon 1.0.7] |
| Contacts-image packet | `0xC2` | Transfer contacts-image bytes | [Eikon 1.0.7] |

## 5. Packet randomisation and XOR

**[Eikon 1.0.7; Verified through interoperability]** The host packet encoder uses a conditional XOR transformation, **not cryptographic encryption**:

1. Generate two random bytes and write them at offsets 4 and 5.
2. If byte 4 is even, XOR bytes from offset 7 through the end of the payload with byte 5.
3. Calculate CRC16 over all bytes except the final three.
4. Write the CRC in big-endian order immediately before `0xAA`.

The command, index, randomisation and payload-length fields are not XOR-transformed.

```python
import secrets

def encode_packet(raw):
    packet = bytearray(raw)
    if len(packet) < 11:
        return bytes(packet)
    packet[4:6] = secrets.token_bytes(2)
    if packet[4] % 2 == 0:
        for i in range(7, len(packet) - 3):
            packet[i] ^= packet[5]
    checksum = crc16(packet[:-3])
    packet[-3:-1] = checksum.to_bytes(2, "big")
    return bytes(packet)
```

The caller must supply the packet header, command, index, length, payload, CRC placeholders and terminator before invoking this function.

## 6. CRC16

**[Eikon 1.0.7]** CRC-16/CCITT-FALSE parameters:

| Parameter | Value |
|---|---|
| Width | 16 bits |
| Polynomial | `0x1021` |
| Initial value | `0xFFFF` |
| Reflect input/output | No / No |
| Final XOR | `0x0000` |
| Wire byte order | Big-endian |

```python
def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc2 = (((crc >> 8) | (crc << 8)) & 0xFFFF) ^ byte
        crc3 = crc2 ^ ((crc2 & 0xFF) >> 4)
        crc4 = crc3 ^ ((crc3 << 12) & 0xFFFF)
        crc = crc4 ^ (((crc4 & 0xFF) << 5) & 0xFFFF)
    return crc & 0xFFFF
```

Standard check vector: ASCII `123456789` → `0x29B1`. **[Verified]** Packets produced with this algorithm were accepted by the physical tag.

## 7. Screen-size query

Command: `0x01`

Unencoded request, with zero CRC placeholders:

```text
BC 01 FF FF 00 00 04 00 00 00 00 00 00 AA
```

Apply the encoder before transmission.

**[Verified]** Captured response:

```text
CC 01 FF FF 2F 21 04 01 C8 00 C8 00 00 0C 00 21 99 55
```

The response has header `CC`, command ID `01`, and terminator `55`. The sequence `C8 00 C8 00` is **consistent with** two little-endian 16-bit values of 200. **[Unconfirmed]** The complete response layout has not been recovered. Successful image uploads separately establish the tested image dimensions as 200 × 200.

## 8. Image encoding

### 8.1 Dimensions and palette

**[Verified]** The tested display accepts a **200 × 200**, uncompressed, four-colour image: 40,000 pixels at 2 bits per pixel, yielding **10,000 bytes**.

| Colour | RGB | 2-bit value | Integer code |
|---|---|---|---:|
| Red | `FF0000` | `00` | 0 |
| Yellow | `FFFF00` | `01` | 1 |
| White | `FFFFFF` | `10` | 2 |
| Black | `000000` | `11` | 3 |

**[Eikon 1.0.7]** Mapping recovered from `ImageUtils.convertTo4Color()`. **[Verified]** Independently reproduced on the tag.

### 8.2 Packing

Four pixels per byte, most-significant pixel first:

```text
Pixels:   Black  White  Yellow  Red
Bits:       11     10      01    00
Byte:     11100100 = 0xE4
```

### 8.3 Pixel traversal and orientation

**[Eikon 1.0.7]** Two modes were found:

- **Standard:** row-major, left to right, top to bottom.
- **Model 4:** column-major, right to left, top to bottom.

**[Verified]** The tested WORLD TAG A2 uses row-major encoding, but the initial four-quadrant test appeared rotated 180° on the physical display. Reversing both axes corrected it.

**For this tested device, rotate the source image 180° before row-major packing.** Do not assume this correction applies to other devices.

### 8.4 Photo processing and physical bezel

**[Verified, later hardware investigation]** The tag renders the full image data, but its **black physical bezel overlaps the outer display pixels**. This is physical masking, **not missing BLE packets or image data**. A **4-pixel white margin on each side** was found to work best on the tested tag, leaving a maximum useful photo area of **192 × 192 pixels**.

Recommended photo pipeline:

1. Load PNG, JPEG, BMP or WebP; apply EXIF orientation where applicable.
2. Preserve aspect ratio and fit within a **192 × 192** box (4-pixel minimum margin per side).
3. Centre on a white **200 × 200** canvas, without cropping.
4. Quantise to black, white, red and yellow; optionally apply Floyd–Steinberg dithering.
5. Rotate 180° for the tested WORLD TAG A2.
6. Pack four pixels per byte, row-major.
7. Save a preview before uploading; require an explicit send option.

The **4-pixel margin is a practical image-layout preference**, not part of the BLE protocol. Calibration patterns can use the full 200 × 200 canvas to measure visible edges.

## 9. Image-transfer start (`0xA1`)

The start command payload contains one byte of chunk size followed by four bytes of total image length (big-endian).

```text
BC A1 FF FF 00 00 05 SS LL LL LL LL 00 00 AA
```

For 200-byte chunks and a 10,000-byte image:

- `SS = C8`
- `LL LL LL LL = 00 00 27 10`

```text
BC A1 FF FF 00 00 05 C8 00 00 27 10 00 00 AA
```

These are **unencoded** packet bytes; randomisation, conditional XOR and CRC are applied before sending.

**[Verified]** Captured acknowledgement:

```text
CC A1 FF FF 3E 08 05 C8 00 00 27 10 6D 9E 55
```

The response echoes the chunk size and image length.

## 10. Image-data packets (`0xA2`)

```text
BC A2 II II RR RR NN [IMAGE DATA] CRC CRC AA
```

| Field | Meaning |
|---|---|
| `II II` | Packet index, big-endian |
| `RR RR` | Randomisation bytes |
| `NN` | Payload length in bytes |
| Image data | Packed 2-bit pixels |
| CRC | Two-byte CRC16, big-endian |

Packet length is **10 + chunk length** (210 bytes for a 200-byte chunk).

**[Eikon 1.0.7; Verified]** Number ordinary packets from `0x0001`, then mark the **last** packet with index `0xFFFF`, even when it is a full-size chunk.

For 10,000 bytes split into 50 chunks:

| Image chunk | Packet index |
|---|---|
| 0 | `0x0001` |
| 1 | `0x0002` |
| … | … |
| 48 | `0x0031` (49) |
| 49 (final) | `0xFFFF` |

## 11. Transfer sequence

**[Verified]** Working transfer procedure:

1. Discover `WORLD TAG A2` (press its button if needed).
2. Connect and identify the FFF0 service.
3. Subscribe to notifications on FFF4.
4. Prepare the 10,000-byte image and split into 200-byte chunks.
5. Send `0xA1` to FFF3 using Write Without Response.
6. Wait for a decoded `CC A1` notification.
7. Send `0xA2` image chunks in order; mark the final packet `0xFFFF`.
8. Wait for decoded `CC F1` completion.
9. Read status at offset 7, then disconnect.

### 11.1 Timing

| Operation | Delay | Evidence |
|---|---|---|
| Initial image-data packet | 300 ms | [Eikon 1.0.7] |
| Subsequent packets, model 4 | 100 ms | [Eikon 1.0.7] |
| Subsequent packets, other models | 300 ms | [Eikon 1.0.7] |
| Final packet | 300 ms | [Eikon 1.0.7] |

**[Verified]** The independent Python client used approximately **300 ms between image-data writes** and completed a transfer. **[Unconfirmed]** The minimum reliable interval is unknown.

## 12. Completion and status (`0xF1`)

**[Eikon 1.0.7]** The decoded response uses `CC F1`, with a status byte at **offset 7**.

| Status | Interpretation |
|---|---|
| `0` | Success |
| `2` | Failure or abort condition |
| `5` | Low battery |
| `6` | Device busy |
| Other | Treated as failure |

**[Verified]** Captured successful completion:

```text
CC F1 FF FF 79 FF 01 00 FF 61 55
```

Byte at offset 7: `00` (**success**). The e-paper display refreshed with the uploaded image.

## 13. Notification decoding

Observed device responses begin with `0xCC` and end with `0x55`.

**[Eikon 1.0.7; Verified through interoperability]** Decode conditional XOR before examining the response identifier:

```python
def decode_notification(data):
    value = bytearray(data)
    if len(value) > 10 and value[4] % 2 == 0:
        for i in range(7, len(value) - 3):
            value[i] ^= value[5]
    return bytes(value)
```

| Response ID | Meaning |
|---|---|
| `0x01` | Screen information |
| `0xA1` | Image-transfer start acknowledgement |
| `0xC1` | Contacts-transfer start acknowledgement |
| `0xF1` | Transfer completion/status |

**[Unconfirmed]** Not all response fields have been decoded.

## 14. Client implementation checklist

Dependencies for a Python reference client: **Python 3**, **Bleak**, and **Pillow** (for photo input).

Suggested functional boundaries:

```python
crc16(data)
encode_packet(raw)
decode_notification(data)
encode_4colour(image)
upload_image(image_bytes)
```

Checklist:

- [ ] Discover/connect to the intended device; do not hardcode a device-specific BLE address.
- [ ] Subscribe to FFF4 before writing to FFF3.
- [ ] Validate the negotiated MTU and select an appropriate chunk size.
- [ ] Use 200 × 200, four-colour, 2-bpp encoding (10,000 bytes).
- [ ] Apply the tested device's 180° orientation correction.
- [ ] Use big-endian packet fields and CRC, with conditional XOR.
- [ ] Wait for `CC A1` before sending data.
- [ ] Use sequential indexes and `0xFFFF` for the final chunk.
- [ ] Wait for `CC F1` and verify status `0`.
- [ ] Save a local image preview and make upload opt-in.
- [ ] Allow a configurable photo safety margin (6 pixels recommended on the tested unit).

## 15. Experimental validation matrix

The following tests were reported successful on physical WORLD TAG A2 hardware.

| Test | Result |
|---|---|
| BLE discovery and GATT enumeration | Passed |
| Read device name and proprietary FFF5 | Passed |
| Subscribe to notifications | Passed |
| Independent screen-size query and response | Passed |
| MTU 247 connection | Passed |
| Start 10,000-byte image transfer | Passed |
| Receive `CC A1` acknowledgement | Passed |
| Send 50 image-data packets | Passed |
| Receive `CC F1` with status 0 | Passed |
| Physical display refresh | Passed |
| Four-colour mapping | Passed |
| 180° orientation correction | Passed |
| Bezel-overlap calibration | Observed; 4-pixel margin preferred |

## 16. Remaining uncertainties

1. **Device variants:** Other WORLD TAG models may differ in dimensions, palette, traversal, timings or commands.
2. **FFF5 verification characteristic:** Read returned:

   ```text
   EA 96 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00
   ```

   Descriptor: `Verify`. Precise purpose unknown; not needed for image upload.
3. **Additional service:** The function of `5833ff01-9b8b-5191-6142-22a4536ef123` remains unknown.
4. **Transfer robustness:** Interrupted transfers, connection loss, retries, minimum packet intervals, repeated updates and recovery were not systematically tested.
5. **Firmware compatibility:** Behaviour was reconstructed from Eikon 1.0.7 and tested on one device; compatibility with all later firmware and application versions is not guaranteed.
6. **Response layouts:** Several notification fields remain unidentified.
7. **Bezel dimensions:** The 4-pixel safety margin is empirically preferred on the tested physical unit; other housings may differ.

## 17. Conclusion

**[Verified]** The tested WORLD TAG A2 e-paper display can be updated independently of Eikon, without firmware modification, using:

- BLE FFF0 service, FFF3 writes and FFF4 notifications.
- CRC-16/CCITT-FALSE and conditional XOR payload obfuscation.
- Uncompressed 200 × 200, four-colour, 2-bpp images.
- Device-specific 180° orientation correction.
- `0xA1` transfer initialisation, sequential `0xA2` packets and final index `0xFFFF`.
- `0xF1` completion notification with status `0` for success.

The **physical bezel** masks some outer pixels; a **4-pixel photo margin** is recommended for the tested unit, but is **not** part of the BLE wire protocol.
