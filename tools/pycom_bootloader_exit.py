#!/usr/bin/env python3
"""Exit ESP32 bootloader mode and reboot into normal firmware.

Run this after flashing with esptool to release GPIO0 and reset the ESP32.

Protocol reference: https://github.com/pycom/pycom-micropython-sigfox/blob/Dev/esp32/tools/fw_updater/pypic.py
"""

import serial
import sys
import time

CMD_MAGIC = 0x02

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


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} /dev/ttyACM0")
        sys.exit(1)

    device = sys.argv[1]
    port = serial.Serial(device, baudrate=115200, bytesize=serial.FIVEBITS, timeout=1)
    time.sleep(0.1)

    print("Releasing GPIO0 (RA5 high)...")
    mask_bits(port, TRISA_ADDR, ~(1 << 5) & 0xFF)
    set_bits(port, PORTA_ADDR, 1 << 5)

    print("Releasing RC0 (input / hi-Z)...")
    set_bits(port, TRISC_ADDR, 1 << 0)

    print("Resetting ESP32 into normal boot...")
    mask_bits(port, TRISC_ADDR, ~(1 << 5) & 0xFF)
    mask_bits(port, PORTC_ADDR, ~(1 << 5) & 0xFF)
    time.sleep(0.2)
    set_bits(port, PORTC_ADDR, 1 << 5)
    time.sleep(0.1)
    set_bits(port, TRISC_ADDR, 1 << 5)

    print("ESP32 rebooting with new firmware.")
    port.close()


if __name__ == "__main__":
    main()
