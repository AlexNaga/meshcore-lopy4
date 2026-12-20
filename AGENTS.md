# AGENTS.md — AI Agent Instructions for meshcore-lopy4

This file tells AI coding agents how to build, flash, and manage the
MeshCore LoPy4 firmware in this repository.

## Repository

- Fork of [meshcore-dev/MeshCore](https://github.com/meshcore-dev/MeshCore)
- Custom board variant: `variants/pycom_lopy4_SX1276/` (Pycom FiPy/LoPy4 on Expansion Board 3)
- Detailed hardware docs: `variants/pycom_lopy4_SX1276/README.md`

## Build

```bash
pip install platformio  # if not installed
pio run -e pycom_lopy4_sx1276_companion_radio_usb
```

Output: `.pio/build/pycom_lopy4_sx1276_companion_radio_usb/firmware.bin`

The USB build includes BLE, USB-CDC companion protocol, and WiFi OTA support.

## Flash — Remote via Proxmox host

The LoPy4 runs inside **LXC container 108** on **proxmox-home**, connected
via `/dev/ttyACM0` (USB-CDC through the Expansion Board 3's PIC16LF1459).
MeshMonitor talks to it through ser2net on port 5555.

**Flashing must be done from the proxmox-home host, NOT from inside the LXC.**
The PIC's bootloader entry requires direct USB access.

### Step-by-step

```bash
# 1. Copy firmware to proxmox-home
tailscale ssh root@proxmox-home "cat > /tmp/firmware.bin" < \
  .pio/build/pycom_lopy4_sx1276_companion_radio_usb/firmware.bin

# 2. Stop ser2net in LXC 108 (releases serial port)
tailscale ssh root@proxmox-home "pct exec 108 -- systemctl stop ser2net"

# 3. Enter ESP32 bootloader via PIC
#    Run from proxmox-home host, NOT the LXC.
#    The script uses 5-bit serial to command the PIC to hold GPIO0 low
#    and reset the ESP32.
tailscale ssh root@proxmox-home "python3 /path/to/tools/pycom_bootloader_enter.py /dev/ttyACM0"

# 4. Flash (immediately after step 3)
tailscale ssh root@proxmox-home "esptool --chip esp32 --port /dev/ttyACM0 \
  --baud 115200 --before no-reset --after no-reset \
  write-flash 0x10000 /tmp/firmware.bin"

# 5. Exit bootloader and reboot
tailscale ssh root@proxmox-home "python3 /path/to/tools/pycom_bootloader_exit.py /dev/ttyACM0"

# 6. Restart ser2net in LXC 108
tailscale ssh root@proxmox-home "pct exec 108 -- systemctl start ser2net"
```

### PIC bootloader — critical notes

The Expansion Board 3 uses a **PIC16LF1459** (USB VID:PID `04D8:EF98`) as
its USB-to-serial bridge. Standard esptool DTR/RTS auto-reset does NOT work.

The PIC is controlled via **5-bit serial** at 115200 baud using `CMD_MAGIC`
(0x02) register read-modify-write commands. The correct bootloader entry
sequence requires **three** GPIO operations:

1. **RA5 low** (GPIO0 → bootloader select): TRISA bit 5 output, PORTA bit 5 low
2. **RC0 low** (required for PIC serial bridge): TRISC bit 0 output, PORTC bit 0 low
3. **RC5 toggle** (ESP32 reset): TRISC bit 5 output, PORTC bit 5 low → wait 200ms → high

**RC0 is critical.** Without it, the PIC does not bridge USB serial to the
ESP32's UART0 in bootloader mode and esptool gets "No serial data received."
This was the original Pycom `enter_pycom_programming_mode()` sequence but was
missing from early versions of our scripts.

### If flashing fails

- Verify PIC responds: open port at 115200/5-bit, send `0x11` (FW_VER),
  expect 2 bytes back
- If esptool says "No serial data received": RC0 is probably not being set low
- If device is stuck: power-cycle USB from proxmox-home with
  `uhubctl -l 3-2 -p 3 -a off && sleep 3 && uhubctl -l 3-2 -p 3 -a on`,
  then reboot LXC 108: `pct reboot 108`
- The `/dev/ttyACM0` bind mount into LXC 108 can lose permissions after USB
  reconnect. A udev rule on proxmox-home auto-rebinds it, but if it fails,
  `pct reboot 108` fixes it.

## OTA updates (after first flash)

The USB companion build includes WiFi OTA. From MeshMonitor's device console:

```
start ota
```

Then connect to the **MeshCore-OTA** WiFi hotspot and upload firmware at
`http://192.168.4.1/update`. Note: this requires WiFi access to the device's
hotspot, which may not be available when the LoPy4 is in a remote LXC.

## MeshMonitor integration

- **API base**: `http://100.69.93.119:8081`
- **API token**: stored in `/tmp/.meshmonitor_token` (Bearer auth)
- **LoPy4 source ID**: `a37c1a34-54b2-4fa4-9d9d-164fce22b43f`
- **RAK4631-Stugan source ID**: `5e14bff5-9302-4de7-af33-32578892b5e9`
- **Virtual Node ports**: LoPy4 = 5000, RAK4631 = 5001

### Useful API calls

```bash
TOKEN=$(cat /tmp/.meshmonitor_token)
SRC="a37c1a34-54b2-4fa4-9d9d-164fce22b43f"

# Check device status
curl -s -H "Authorization: Bearer $TOKEN" \
  "http://100.69.93.119:8081/api/sources/$SRC/meshcore/status"

# Send CLI command
curl -s -H "Authorization: Bearer $TOKEN" \
  -X POST "http://100.69.93.119:8081/api/sources/$SRC/meshcore/cli" \
  -H 'Content-Type: application/json' \
  -d '{"command":"ver"}'

# Send flood advert
curl -s -H "Authorization: Bearer $TOKEN" \
  -X POST "http://100.69.93.119:8081/api/sources/$SRC/meshcore/advert" \
  -H 'Content-Type: application/json' \
  -d '{"mode":"flood"}'

# Reboot device (requires confirm:true)
curl -s -H "Authorization: Bearer $TOKEN" \
  -X POST "http://100.69.93.119:8081/api/sources/$SRC/meshcore/cli" \
  -H 'Content-Type: application/json' \
  -d '{"command":"reboot","confirm":true}'

# Check channels in DB
tailscale ssh root@meshcore-home "docker cp meshmonitor-meshmonitor-1:/data/meshmonitor.db /tmp/meshmonitor.db && \
  sqlite3 /tmp/meshmonitor.db 'SELECT id, name, psk FROM channels WHERE sourceId = \"$SRC\";'"
```

## Infrastructure

| Host | Tailscale IP | Role |
|---|---|---|
| proxmox-home | 100.66.193.80 | Proxmox host, USB device access, flashing |
| meshcore-home | 100.69.93.119 | LXC 108 on proxmox-home, runs MeshMonitor + ser2net |
| proxmox-stugan | 100.74.198.65 | Remote Proxmox, RAK4631 connected via USB + ser2net |

## Syncing from upstream

```bash
cd /tmp/meshcore-lopy4
git remote add upstream https://github.com/meshcore-dev/MeshCore.git
git fetch upstream main
git rebase upstream/main
git push --force origin main
```

The LoPy4 variant commits sit on top of upstream. Rebase keeps history clean.

## Key files

| File | Purpose |
|---|---|
| `variants/pycom_lopy4_SX1276/platformio.ini` | Build envs (BLE, USB+OTA) |
| `variants/pycom_lopy4_SX1276/README.md` | Full hardware docs, PIC protocol, pin mapping |
| `variants/pycom_lopy4_SX1276/FiPYBoard.h` | Board class (battery, deep sleep, manufacturer name) |
| `variants/pycom_lopy4_SX1276/target.h` | Radio and peripheral declarations |
| `variants/pycom_lopy4_SX1276/target.cpp` | Radio init and board instantiation |
| `tools/pycom_bootloader_enter.py` | PIC → ESP32 bootloader entry |
| `tools/pycom_bootloader_exit.py` | PIC → ESP32 normal boot exit |
| `src/helpers/BaseChatMesh.cpp` | getChannel() Public fallback fix |
| `examples/companion_radio/MyMesh.cpp` | Post-loadChannels Public re-assert fix |
