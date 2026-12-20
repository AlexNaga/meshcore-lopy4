# Pycom LoPy4 (SX1276) — MeshCore Companion

MeshCore companion firmware for the Pycom LoPy4 on Expansion Board 3.x.

## Hardware

- **Module:** Pycom FiPy / LoPy4 (ESP32-D0WDQ6)
- **Radio:** Semtech SX1276 (LoRa 868/915 MHz)
- **Expansion Board:** Pycom Expansion Board 3.0 or 3.1
- **USB bridge:** PIC16LF1459 on the expansion board (USB VID:PID `04D8:EF98`)

## Build environments

| Environment | Interface | OTA | Use case |
|---|---|---|---|
| `pycom_lopy4_sx1276_companion_radio_ble` | BLE | No | Phone app over Bluetooth |
| `pycom_lopy4_sx1276_companion_radio_usb` | USB-CDC + BLE | Yes | MeshMonitor via ser2net, future OTA updates |

## Building

```bash
# Install PlatformIO
pip install platformio

# Build USB companion (recommended for headless/server setups)
pio run -e pycom_lopy4_sx1276_companion_radio_usb

# Build BLE-only companion
pio run -e pycom_lopy4_sx1276_companion_radio_ble
```

The firmware binary is at `.pio/build/<env>/firmware.bin`.

## Flashing

The Pycom Expansion Board 3 uses a PIC16LF1459 as its USB-to-serial bridge. Unlike standard ESP32 dev boards, esptool's automatic DTR/RTS reset does **not** work — the PIC uses a proprietary protocol. There are two ways to flash.

### Method 1: PIC bootloader script (remote / headless)

This method requires no physical access. It talks to the PIC over serial to pull GPIO0 low and reset the ESP32 into download mode.

**Requirements:** Python 3 with `pyserial` installed.

```bash
# 1. Stop anything using the serial port (e.g. ser2net)
sudo systemctl stop ser2net

# 2. Enter bootloader mode via PIC
python3 tools/pycom_bootloader_enter.py /dev/ttyACM0

# 3. Flash (must use --before no-reset since PIC already handled it)
esptool --chip esp32 --port /dev/ttyACM0 --baud 115200 \
  --before no-reset --after no-reset \
  write-flash 0x10000 .pio/build/pycom_lopy4_sx1276_companion_radio_usb/firmware.bin

# 4. Exit bootloader and reboot into new firmware
python3 tools/pycom_bootloader_exit.py /dev/ttyACM0

# 5. Restart ser2net
sudo systemctl start ser2net
```

### Method 2: Manual GPIO0 jumper (physical access)

1. Connect **P2 (GPIO0) to GND** on the expansion board
2. Press the **reset button**
3. Release both — the ESP32 is now in download mode
4. Flash with esptool:
   ```bash
   esptool --chip esp32 --port /dev/ttyACM0 --baud 115200 \
     write-flash 0x10000 firmware.bin
   ```
5. Remove the P2-to-GND jumper and press reset again

### OTA updates (after first flash with USB env)

The `pycom_lopy4_sx1276_companion_radio_usb` build includes WiFi OTA support. After the first flash, future updates can be done over the air:

1. In MeshMonitor or meshcore-cli, run: `start ota`
2. Connect to the **MeshCore-OTA** WiFi hotspot
3. Open `http://192.168.4.1/update` in a browser
4. Upload the new (non-merged) `firmware.bin`
5. The device reboots automatically

## PIC bootloader protocol details

The PIC16LF1459 on Expansion Board 3 (USB VID:PID `04D8:EF98`) exposes a command interface over USB-CDC serial at **115200 baud with 5-bit framing** (`bytesize=serial.FIVEBITS`).

### Commands

| Byte | Command | Description |
|---|---|---|
| `0x00` | PEEK | Read a PIC register (3 bytes: cmd, addr_lo, addr_hi) |
| `0x01` | POKE | Write a PIC register (4 bytes: cmd, addr_lo, addr_hi, value) |
| `0x02` | MAGIC | Atomic read-modify-write (6 bytes: cmd, addr_lo, addr_hi, AND, OR, XOR) |
| `0x10` | HW_VER | Read hardware version (returns 2 bytes) |
| `0x11` | FW_VER | Read firmware version (returns 2 bytes) |
| `0x12` | PROD_ID | Read product ID (returns 2 bytes) |

### Key PIC registers

| Register | Address | Relevant bits |
|---|---|---|
| TRISA | `0x08C` | Bit 5 = RA5 direction (0=output, 1=input) |
| PORTA | `0x00C` | Bit 5 = RA5 value → **ESP32 GPIO0** |
| TRISC | `0x08E` | Bit 0 = RC0 direction → **PIC UART bridge**, Bit 5 = RC5 direction → **ESP32 EN/Reset** |
| PORTC | `0x00E` | Bit 0 = RC0 value → **PIC UART bridge**, Bit 5 = RC5 value → **ESP32 EN/Reset** |

### Bootloader entry sequence

1. Set RA5 as output, drive low → GPIO0 = GND (selects bootloader on next reset)
2. Set RC0 as output, drive low → PIC bridges USB serial to ESP32 UART (required for esptool communication)
3. Set RC5 as output, drive low → EN = GND (hold ESP32 in reset)
4. Wait 200ms
5. Drive RC5 high → EN released (ESP32 boots with GPIO0 low = bootloader)
6. Wait 500ms, then flash with esptool `--before no-reset`

> **Note:** Without step 2 (RC0 low), the PIC does not route USB serial data to the ESP32 UART and esptool fails with "No serial data received."

### Normal boot sequence (after flashing)

1. Drive RA5 high → GPIO0 = VCC (normal execution mode)
2. Release RC0 (set as input / hi-Z) → PIC returns to normal serial bridge mode
3. Toggle RC5 low→high → reset ESP32
4. ESP32 boots normally from flash

### Reference

Protocol derived from [Pycom's pypic.py](https://github.com/pycom/pycom-micropython-sigfox/blob/Dev/esp32/tools/fw_updater/pypic.py) (GNU GPL v3).

## ser2net configuration

For headless operation with MeshMonitor, expose the USB-CDC serial port over TCP using ser2net:

```yaml
# /etc/ser2net.yaml
connection: &meshcore-lopy4
  accepter: tcp,5555
  connector: serialdev,/dev/ttyACM0,115200n81,local
  enable: on
  options:
    kickolduser: true
```

Then configure MeshMonitor with transport `tcp`, host `172.17.0.1` (Docker bridge), port `5555`.

## Pin mapping

| Function | ESP32 GPIO | LoPy4 Pin | Notes |
|---|---|---|---|
| LoRa NSS | 18 | P18 | SPI chip select |
| LoRa SCK | 5 | P5 | SPI clock |
| LoRa MISO | 19 | P19 | SPI data in |
| LoRa MOSI | 27 | P27 | SPI data out |
| LoRa DIO0/1/2 | 23 | P23 | All DIOs bridged |
| LoRa RESET | NC | — | Not connected |
| NeoPixel | 0 | P2 | Also GPIO0 (boot select) |
| Battery ADC | 36 | P16 | Via voltage divider |
| Antenna select | 21 | P12 | External/internal antenna |
| I2C SDA | 12 | P11 | |
| I2C SCL | 13 | P10 | |
