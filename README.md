# Anthem AVM 70 / MRX x40 for Home Assistant

Local control of Anthem 8K receivers over the network (TCP port 14999). No cloud.
Developed against an AVM 70 on firmware HD.80/00.04.

Home Assistant's built-in **Anthem A/V Receivers** integration covers power,
volume, mute and source. This one adds sound modes, tone, balance, speaker
levels, room correction, Dolby post-processing, lip sync, signal information,
front panel brightness, zone 2 and the remote's buttons.

## Entities

| Entity | What it does |
|---|---|
| Media player: Main zone, Zone 2 | Power, volume, mute, source (main zone: sound mode) |
| Number | Volume in dB, bass, treble, balance, speaker levels, lip sync, panel brightness |
| Select | Input (main zone and zone 2), sound mode, Dolby post-processing |
| Switch | Anthem Room Correction |
| Sensor | Audio format, audio rate, sample rate, video resolution |
| Remote | Remote buttons via `remote.send_command` |

On the device page, tone, balance, speaker levels, room correction and panel
brightness are listed under *Configuration*. The device page sorts entities by
name; to choose the order, use a dashboard (`examples/dashboard.yaml`).

Room correction, Dolby post-processing and lip sync are stored **per input** on
the receiver. These entities show and change the main zone's current input.

**Zone 2** appears as its own device, linked to the receiver, so it stays off the main device page. It is optional. If you don't use it, open the integration's **Configure** button and turn off *Show Zone 2*; its entities are removed.

Front wide, back, height and LFE levels are disabled by default. Enable the ones
your speaker layout uses.

## Install

**Through the Marketplace (HACS):** open the Marketplace, add
`https://github.com/seanosulliv/anthem-avm` as a custom repository in the
*Integration* category, then download it. Restart Home Assistant.

**By hand:** copy `custom_components/anthem_avm` into the `custom_components`
folder of your Home Assistant configuration and restart.

Then go to Settings > Devices & services > Add integration > **Anthem AVM 70 /
MRX x40**, enter the receiver's IP address and keep port 14999. Give the
receiver a fixed IP address in your router.

It can run beside the built-in integration. Once you are happy, you can remove
the built-in one to avoid duplicate media players.

## Phone and browser

The Home Assistant iPhone app and web interface show the same entities.
`examples/dashboard.yaml` is a ready-made dashboard with separate Main zone,
Remote and Zone 2 views. Create a dashboard, open its raw configuration editor,
paste it, and replace `avm_70_xxxxxx` with your names.

## Remote buttons

```yaml
action: remote.send_command
target:
  entity_id: remote.avm_70_xxxxxx_remote
data:
  command: [setup, down, select]
```

Keys: `0`-`9`, `power_on`, `power_off`, `setup`, `input`, `mode`, `dim`,
`level`, `info`, `up`, `down`, `left`, `right`, `select`, `page_up`,
`page_down`, `volume_up`, `volume_down`, `mute`, `last`, `tone`, `bass`,
`treble`, `lip_sync`, `balance`, `dynamics`, `clear`, `preset`.

## Development

The icon is drawn by `tools/make_icon.py` (no dependencies) into
`custom_components/anthem_avm/brand/`.

```bash
python3 -m unittest discover tests
```

```bash
python3 tests/live_readonly.py <receiver-ip>
```

The protocol client (`protocol.py`) does not depend on Home Assistant. The
command set was taken from the receiver's own web interface.
