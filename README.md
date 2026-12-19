# Sentry USB for Home Assistant

A Home Assistant integration for Sentry USB, the Raspberry Pi that acts as a
Tesla's dashcam drive, archives the footage to your NAS and reads the car's
status over Bluetooth.

The integration talks to the device over your local network. Nothing goes
through a cloud service.

## What you get

One device, **Sentry USB**, with these entities:

| Entity | Type | Unit | Notes |
| --- | --- | --- | --- |
| Battery level | Sensor | % | |
| Charge limit | Sensor | % | |
| Charging state | Sensor | | Disconnected, Stopped, Starting, Charging, Complete, No power, Calibrating |
| Range | Sensor | km | |
| Charger power | Sensor | kW | |
| Inside temperature | Sensor | °C | |
| Outside temperature | Sensor | °C | |
| Tire pressure front left, front right, rear left, rear right | Sensor | bar | |
| Odometer | Sensor | km | |
| Bluetooth link | Binary sensor | | Diagnostic. On while Sentry USB is connected to the car |
| Car data last updated | Sensor | Time | Diagnostic |
| Archive state | Sensor | | Diagnostic. Idle, Archiving, Failed |
| Last archive | Sensor | Time | Diagnostic |
| Storage free | Sensor | GB | Diagnostic |
| Storage used | Sensor | % | Diagnostic |
| Snapshots | Sensor | | Diagnostic |
| Update available | Binary sensor | | Diagnostic. The result of Sentry USB's last update check |
| Check for updates | Button | | Diagnostic. Asks Sentry USB to check for a new release now |
| Installed version | Sensor | | Diagnostic |
| CPU temperature | Sensor | °C | Diagnostic. Needs Sentry USB v2026.50.5, as do the rows below |
| Fan speed | Sensor | rpm | Diagnostic. Only on boards with a fan |
| Supply voltage | Sensor | V | Diagnostic. Only on boards that measure it (Pi 5) |
| Uptime | Sensor | h | Diagnostic |
| Storage total, Storage reserve | Sensor | GB | Diagnostic. The reserve is the space Sentry USB keeps free for recording |
| Storage health | Sensor | | Diagnostic. Healthy, Warning, Problem |
| Cleanup state | Sensor | | Diagnostic |
| USB state | Sensor | | Diagnostic. The USB link to the car, for example configured |
| Drives active | Binary sensor | | Diagnostic. On while the car has the drives |
| Last camera write | Sensor | s | Diagnostic. Time since the car last wrote dashcam footage |
| Wi-Fi signal | Sensor | dBm | Diagnostic |
| Wi-Fi download rate, Wi-Fi upload rate | Sensor | Mbit/s | Diagnostic |
| Wi-Fi network, Wi-Fi address | Sensor | | Diagnostic. Left out of downloaded diagnostics |

Distances, temperatures and tire pressures are shown in the units you chose
in Sentry USB's settings, for example miles, °F and psi, and follow a later
change there. To use a different unit for one entity, pick it in that
entity's settings in Home Assistant; your choice there is kept.

The car entities are created when car access (Bluetooth) is set up on your
Sentry USB. Without it you get the entities about the device itself.

### Controls

With Sentry USB v2026.50.4 or newer, the integration can also change a few
things on the car. Each group is off until you turn it on in Sentry USB under
Settings › Integrations › Home Assistant; its entities then appear by
themselves, and go away again when you turn it off.

| Entity | Type | Needs | Notes |
| --- | --- | --- | --- |
| Charge limit | Number | Control charging | 50 to 100% |
| Charging | Switch | Control charging | Starts and stops charging. Needs the car awake with the cable connected |
| Charging current | Number | Control charging | Amps, up to what the car allows on this charger. Needs the car awake with the cable connected |
| Charge port | Cover | Control charging | Opens and closes the charge port |
| Climate | Climate | Control climate | On, off and the temperature, 15 to 28 °C |
| Sentry Mode | Switch | Control Sentry Mode | |

Sentry USB sends each command to the car over Bluetooth, so the car has to be
in range of it. A sleeping car is woken first, which can take up to half a
minute. If the car does not take a command, Home Assistant shows Sentry USB's
reason.

### What is not included

- **The car's location.** It is not part of the data the integration reads.
- **Locks.** The integration cannot lock or unlock the car, and it changes
  nothing on Sentry USB itself. **Check for updates** asks Sentry USB to
  check for a new release; that installs nothing.
- **Footage.** Clips stay on Sentry USB and your NAS.

## When the car is away

Sentry USB is on your Wi-Fi only while the car is at home. Each time the car
drives away, the entities become **Unavailable**, and they come back by
themselves, usually within half a minute of the car returning. This is normal
and needs no action.

While the car is at home, Home Assistant asks Sentry USB for its status every
30 seconds. To change that, open the gear on the integration's page and set
**Polling interval** (5 to 3600 seconds). The car values are the ones Sentry USB
last read over Bluetooth, so polling faster than it reads the car shows nothing
new; **Car data last updated** shows how old they are.

## Updates

**Update available** shows the result of Sentry USB's last update check. How
often Sentry USB checks by itself is set in its own settings, under Update
Preferences. Press **Check for updates** to have it check now. Updates are
installed from the Sentry USB web interface.

## Requirements

- Sentry USB v2026.50.1 or newer, with the Home Assistant integration turned
  on in Sentry USB under Settings › Integrations. It is on by default. The
  controls need v2026.50.4 or newer.
- Home Assistant 2026.10 or newer.
- Home Assistant and Sentry USB on the same network.

## Installation

Install with [HACS](https://www.hacs.xyz/) as a custom repository:

1. In Home Assistant, open **HACS**.
2. Open the menu in the top right corner and choose **Custom repositories**.
3. Enter `https://github.com/Sentry-Six/Sentry-USB-Home-Assistant`, choose the
   type **Integration** and select **Add**.
4. Find **Sentry USB** in HACS, select **Download**, then restart Home
   Assistant.

To install by hand instead, copy the folder `custom_components/sentryusb`
into the `custom_components` folder of your Home Assistant configuration and
restart Home Assistant.

## Setup

With the car at home, Sentry USB appears by itself under
**Settings → Devices & services → Discovered**. Select it and confirm.

If it does not appear, select **Add integration**, search for **Sentry USB**
and enter its address, for example `sentryusb.local`, or its IP address.

### Signing in

If your Sentry USB has a web login, Home Assistant asks for that username and
password once.

- Home Assistant sends them to your Sentry USB a single time. Sentry USB
  answers with an access key, and Home Assistant saves that key. Your
  password is not saved.
- The key only works for the Home Assistant integration: it reads the status
  and can ask Sentry USB to check for updates. It cannot be used to sign in
  to the Sentry USB web interface.
- Changing your Sentry USB password cancels the key. Home Assistant then
  asks you to sign in again.

A Sentry USB without a web login needs no sign-in.

## Troubleshooting

**Sentry USB is not discovered.**
Check that the car is at home and Sentry USB is on your Wi-Fi, and that the
Home Assistant integration is turned on in Sentry USB under Settings › Integrations. A Sentry
USB with the integration turned off, or with a version older than v2026.50.1,
is not offered under Discovered. After turning it on, add it by address as
described under Setup.

**"The Home Assistant integration is turned off on this Sentry USB."**
Turn the integration on in Sentry USB under Settings › Integrations, then try again. If you
turn it off after setup, the entities become unavailable and the Home
Assistant log says that the integration is turned off. Turning it on again
brings them back without signing in again.

**"Failed to connect."**
Sentry USB could not be reached at that address. Check that the car is at
home and the address is correct.

**"Invalid authentication."**
The username or password is not the one of your Sentry USB web interface.

**"Too many failed sign-in attempts."**
Sentry USB locks sign-in for a few minutes after several wrong attempts, the
same as its web interface. Wait a few minutes, then try again.

**The entities are unavailable while the car is at home.**
Open the Sentry USB web interface to check that the device is running. If
your router gave it a new address, Home Assistant picks the new one up the
next time Sentry USB announces itself, which it does each time it joins the
Wi-Fi.

**Car entities are missing.**
They are created when car access is set up on Sentry USB. After you set it up,
the integration reloads by itself and adds them.

For anything else, download the diagnostics from the integration's page
(the access key and the address are removed from the file) and open an issue
at <https://github.com/Sentry-Six/Sentry-USB-Home-Assistant/issues>.

## Removing the integration

1. Open **Settings → Devices & services → Sentry USB**.
2. Open the menu of the entry and select **Delete**.
3. To remove the files as well, open HACS, find **Sentry USB** and select
   **Remove**, then restart Home Assistant.

## Development

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

## License

The code is under the [Apache License 2.0](LICENSE).

The Sentry Six logo in `custom_components/sentryusb/brand/` is a Sentry Six
trademark and is excluded from that license.
