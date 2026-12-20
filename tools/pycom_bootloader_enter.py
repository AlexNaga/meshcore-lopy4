#!/usr/bin/env python3
"""Put a Pycom LoPy4 (on Expansion Board 3) into ESP32 bootloader mode.

Talks to the PIC16LF1459 USB-serial bridge to pull GPIO0 low and reset
the ESP32. After running this, flash with:

    esptool --chip esp32 --port /dev/ttyACM0 --baud 115200 \
        --before no-reset --after no-reset \
        write-flash 0x10000 firmware.bin

Protocol reference: https://github.com/pycom/pycom-micropython-sigfox/blob/Dev/esp32/tools/fw_updater/pypic.py
"""

import serial
import struct
import sys
import time

CMD_MAGIC = 0x02
CMD_FW_VER = 0x11
CMD_PROD_ID = 0x12

TRISA_ADDR = 0x08C
PORTA_ADDR = 0x00C
TRISC_ADDR = 0x08E
PORTC_ADDR = 0x00E


def magic_write(port, addr, _and=0xFF, _or=0, _xor=0):
    port.write(bytearray([CMD_MAGIC, addr & 0xFF, (addr >> 8) & 0xFF,
                           _and & 0xFF, _or & 0xFF, _xor & 0xFF]))
    time.sleep(0.02)


def mask_bits(port, addr, mask):
    magic_write(port, addr, _and=mask)


def set_bits(port, addr, bits):
    magic_write(port, addr, _or=bits)


def send_cmd(port, cmd, num_read=1):
    port.write(bytearray([cmd]))
    r = port.read(2)
    if not r:
        raise Exception("PIC not responding")
    if num_read == 2:
        return r[0] + 256 * r[1]
    return r[0]


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} /dev/ttyACM0")
        sys.exit(1)

    device = sys.argv[1]
    port = serial.Serial(device, baudrate=115200, bytesize=serial.FIVEBITS, timeout=1)
    time.sleep(0.1)
    port.reset_input_buffer()

    fw = send_cmd(port, CMD_FW_VER, 2)
    pid = send_cmd(port, CMD_PROD_ID, 2)
    print(f"PIC detected: Product ID={pid} FW=0.0.{fw}")

    print("Pulling GPIO0 low (RA5)...")
    mask_bits(port, TRISA_ADDR, ~(1 << 5) & 0xFF)
    mask_bits(port, PORTA_ADDR, ~(1 << 5) & 0xFF)

    print("Driving RC0 low (PIC serial bridge to ESP32 UART)...")
    mask_bits(port, TRISC_ADDR, ~(1 << 0) & 0xFF)
    mask_bits(port, PORTC_ADDR, ~(1 << 0) & 0xFF)

    print("Resetting ESP32 (RC5 toggle)...")
    mask_bits(port, TRISC_ADDR, ~(1 << 5) & 0xFF)
    mask_bits(port, PORTC_ADDR, ~(1 << 5) & 0xFF)
    time.sleep(0.2)
    set_bits(port, PORTC_ADDR, 1 << 5)
    time.sleep(0.1)
    set_bits(port, TRISC_ADDR, 1 << 5)

    time.sleep(0.5)
    port.read(100)
    print("ESP32 is in bootloader mode. Flash with:")
    print(f"  esptool --chip esp32 --port {device} --baud 115200 \\")
    print(f"      --before no-reset --after no-reset \\")
    print(f"      write-flash 0x10000 firmware.bin")
    port.close()


if __name__ == "__main__":
    main()
