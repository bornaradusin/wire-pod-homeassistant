# WallyOS for Home Assistant

Message, announce, control, sensors, settings and WallyOS updates for Vector robots in Home Assistant. Needs [this wire-pod build](https://github.com/bornaradusin/wire-pod) (based on kercre123's [wire-pod](https://github.com/kercre123/wire-pod)), the server that runs Vector's voice and connection on your own network; works best with [WallyOS](https://github.com/bornaradusin/WallyOS) 1.3.4 or later.

WallyOS adds the screen messages, the settings, the update and the asleep and temperature sensors. Vectors on other firmware work too, with messages spoken aloud and the battery sensors.

<p align="right">
  <a href="https://www.buymeacoffee.com/bornaradusin">
    <img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" width="140">
  </a>
</p>

## Requirements

- [This wire-pod build](https://github.com/bornaradusin/wire-pod/wiki/Install), version 1.2.0 or later (the **Home Assistant** page in its menu); 1.5.1 or later for the command buttons, volume, eye colour, stats and camera
- Home Assistant 2026.10 or later

## Install

**Marketplace:** add this repository as a custom repository (category Integration), install **WallyOS**, then restart Home Assistant.

**By hand:** copy `custom_components/wallyos` into your Home Assistant `config/custom_components/` folder and restart Home Assistant.

## Set up

1. On wire-pod's page, open **Home Assistant** and press **Make a key**. Copy the key; it is shown once.
2. In Home Assistant, go to **Settings → Devices & services**. WallyOS usually finds wire-pod by itself; press **Add**. If it doesn't, press **Add integration**, search for **WallyOS** and enter wire-pod's address (port 8080).
3. Paste the access key.

Each robot becomes a device. New robots appear by themselves, and robots removed from wire-pod are removed here too.

Upgrading from 1.0.x (named wire-pod): the integration's id changed. Delete the old wire-pod integration under **Settings → Devices & services**, remove `custom_components/wirepod`, restart, then add WallyOS. Automations that use `wirepod.announce` or `wirepod_button_pressed` need the new names.

To remove the integration, delete it under **Settings → Devices & services**, then remove the key on wire-pod's Home Assistant page.

## What you get per robot

| Entity | What it does |
|---|---|
| Message (notify) | Shows the text on his screen (WallyOS), or he says it. |
| Announce (notify) | He says "Announcement from Home Assistant" and the text. |
| Battery, Battery voltage | Battery level (from the voltage) and the voltage itself. While the battery is full it is switched off on the charger and isn't measured: Battery shows no number then, and the voltage is the last real reading. |
| Battery status | Full, Charging, Normal or Low. |
| Battery temperature | Battery temperature (WallyOS). |
| CPU temperature | Temperature of the robot's processor, the hottest of its sensors (WallyOS 1.3.4 or later). |
| Head temperature | Temperature in the robot's head. Added once the robot reports it (WallyOS). |
| Charging, On charger | From the robot, updated live. |
| Asleep | While he sleeps (WallyOS). |
| Touched, Picked up | Live, while he is touched or held. |
| Back button (select) | What one press does: Listen, Home Assistant action, Mute, or Time and weather (WallyOS). |
| Back lights (select) | The light pack: WallyOS, Original, Colourful, Ocean, Purple, Red, Rainbow, Night glow or Custom (WallyOS). |
| Habitat mode (switch) | Habitat mode on or off (WallyOS 1.3.5 or later). |
| Bedtime (switch), Bedtime, Wake-up time (time) | When he goes to sleep and wakes up. Setting one time while there is no bedtime uses 22:00 to 07:00 for the other; turning the switch off removes the bedtime (WallyOS 1.3.6 or later). |
| Restart, Power off (buttons) | Restart him, or power him off; his back button turns him on again (WallyOS 1.3.6 or later). |
| WallyOS (update) | His WallyOS version and the newest release. **Install** starts the update: he downloads and installs it, then restarts by himself on the new version, with the progress shown. Before WallyOS 1.3.7 it only shows the versions; he updates by himself overnight. |
| Scan lines (select) | Off, Faint, Light or Normal (WallyOS 1.3.7, wire-pod 1.2.6). |
| Face overlay (select), Face overlay opacity | A picture inside his eyes and how strongly it shows. Your own picture appears once it is uploaded on wire-pod's robot page (WallyOS 1.3.7, wire-pod 1.2.6). |
| Explore, Dance, Fetch cube, Go to charger, Go to sleep, Listen (buttons) | The same as asking him out loud, like the buttons on wire-pod's robot page. |
| Volume | 0 (mute) to 5. |
| Eye colour (select) | The seven colours he comes with. Custom shows while wire-pod's page set a colour of your own. |
| Camera | A picture from his camera. Off until you enable the entity: a dashboard that shows it keeps switching his camera on. |
| Time switched on, Time petted, Distance driven, Wake word reactions | His lifetime statistics, refreshed about every half hour. They stay while he is off. |
| Test features (switch) | Shows the Test features section on wire-pod's robot page. |

The Home Assistant action for the back button is chosen on wire-pod's robot page (Button & lights). wire-pod lists your scripts, scenes and switches; a press runs the script or scene, or toggles the switch. Each press also fires the event `wallyos_button_pressed` with the robot's serial, for your own automations.

The colours and patterns for **Custom** are set on wire-pod's robot page.

Settings appear only for robots that have them. Restart, Power off, the update's Install and the WallyOS update entity need wire-pod 1.2.6 or later (1.2.7 recommended). The buttons from Explore to Listen, Volume, Eye colour, Camera and the lifetime statistics work on any Vector, WallyOS or not, and need a wire-pod that offers them. The settings are read from what wire-pod already knows; the robot itself is asked only when you change one, press a button, look through his camera, or for his statistics, at most every half hour.

### Action: wallyos.announce

```yaml
action: wallyos.announce
data:
  device_id: <robot device>
  message: Dinner is ready
  urgent: false
```

`urgent` wakes a sleeping robot and doesn't wait for quiet hours.

Message and Announce show the time of the last text sent, so they read "Unknown" until the first one.

**Send one by hand:** in **Developer tools → Actions**, pick **Notify: Send a notification message**, choose the robot's Message or Announce entity and type the text.

### Example

```yaml
automation:
  - alias: Doorbell on Vector
    triggers:
      - trigger: state
        entity_id: binary_sensor.doorbell
        to: "on"
    actions:
      - action: notify.send_message
        target:
          entity_id: notify.vector_announce
        data:
          message: Someone is at the door
```

## How it works

wire-pod pushes changes to Home Assistant as they happen (local push); Home Assistant also checks every 5 minutes. Messages wait while he is listening or answering, and non-urgent ones wait during quiet hours (23:00 to 07:00) and while he sleeps.

## Known limits

- Without WallyOS, messages and announcements are spoken, and the temperatures, Asleep and the settings aren't available.
- The robot must be on the same network as wire-pod.
- Sensors are unavailable while the robot is off or away.

## Troubleshooting

- **"The access key doesn't match":** make a new key on wire-pod's Home Assistant page; Home Assistant asks for it.
- **wire-pod isn't found:** add it by address. mDNS has to reach Home Assistant from wire-pod's computer.
- **Download diagnostics** on the integration page; the key and addresses are removed.

## Credits

[wire-pod](https://github.com/kercre123/wire-pod) by kercre123. Light packs from Anki, WireOS (kercre123, Switch-modder), Viccyware (The Viccyware Group), purplOS and redOS (froggitti), RainbOS (gamingtimevr) and ClaudOS (claudix29).

Not affiliated with Anki or Digital Dream Labs. MIT License.
