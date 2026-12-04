# Border Keeper Editor Guide

This guide covers Border Keeper 1.1 with editor v1.0.2 or newer. The ready-to-run Windows build includes everything the editor needs to start.

## Set up the editor

1. [Download the current Windows x64 ZIP](https://github.com/Infurnos1294/BorderKeeperEditor/releases/latest/download/BorderKeeperEditor-Windows-x64.zip).
2. Extract its `BorderKeeperEditor` folder next to `Border Keeper.exe`.
3. Open `BorderKeeperEditor.exe`. Use the language selector in the top bar to switch between English and Russian.
4. The editor opens `Border Keeper_Data/Saves/border.json` automatically when it finds it. Use **Open save…** to select a different save or a backup.

To update an existing installation, close the editor and replace its executable with the one from the ZIP. Keep `editor-settings.json` in that folder to carry over your language and presets.

## Edit or create a character

Select an entry under **Characters** to edit it. Use **New character…** to create a draft phone contact. Fill in the name, **Race**, **Body type**, and **Body shape**, then choose **Create draft**. The **Start from** menu lets you start from scratch, copy the selected character's appearance, or use a saved preset.

| What you want to change | Where to change it |
| --- | --- |
| Visual build and proportions | **Profile → Body shape**. Try **Petite** or **Shortstack** for a more compact build when available for the selected race and body type. |
| Hair, face, eyes, skin, or other genes | **Appearance**. Run **Check compatibility** after changing the race or body type. |
| Name, personality, faction, or gagged state | **Profile**. |
| Visitor weight and other contact details | **Contact**. The game uses a saved contact weight when it builds the visitor's inspection record. |
| Statuses, flags, or interests | **Advanced**. |

Use **Body shape** to change how tall the character looks. The game calculates `detailedData.height` during character generation and copies it into exported cards. For recorded height, weapons, abilities, and other shared save fields, open **JSON → Edit full JSON…**. Regular edits preserve these values.

Use **Discard draft** to remove a draft before writing it. **Reset changes** restores the selected character's last saved values.

## Set up clothing and presets

Open **Clothing**. Choose a **Game outfit** and click **Try on**, or set each **Item** and **Palette** individually. A dash in **Item** clears that slot. A dash in **Palette** uses the item's base material. When a color looks wrong, try one of the matching palettes at the top of the list.

For the player character, **On-duty uniform** controls the outfit the game puts on at the start of a shift. Update that field too if your custom look should use a different on-duty outfit.

Use **Presets… → Save current look…** to reuse a look on another character or select it when creating a draft. The editor stores your presets and language in `editor-settings.json` beside the executable. Copy that file to keep these settings when moving to another folder.

## Configure contacts and flags

| Setting | What it does |
| --- | --- |
| **Contact → Trust toward the player** | Long-term relationship with the player. The editor accepts values from −100 to +100. The save stores it in the `You` entry in `relationships`. |
| **Contact → Recent treatment** | Temporary mood modifier from −40 to +40. It gradually fades after the last visit. |
| **Advanced → Flags** | Game-managed identifiers. An empty list is normal. Use known IDs from the save and enter one per line. Some `trackstat_*` flags refer to a specific character ID. |

In Border Keeper 1.1, taking a photo with the in-person phone camera triggers the visitor's departure regardless of trust. **Ask for a photo** in messages is a separate action. Higher trust and a better contact mood improve the chance of agreement.

## Use the live 3D preview

1. Select a character and click **Turn on 3D**. If prompted, select the folder containing `Border Keeper.exe`.
2. Drag to rotate and scroll to zoom. Switch between **Full body** and **Portrait**, and choose a **Pose** or **Expression**.
3. Edit appearance or clothing while the preview is running. Look changes appear after a short delay. Preview poses and expressions apply in the preview window.

The first launch prepares a separate Unity copy in `.unity-preview` and may take a few minutes. The preview needs the installed game files and the Windows .NET Framework 4 C# compiler. Building the cache can use several gigabytes when Windows falls back to copying game assets.

## Write, export, or restore a save

- **Write to save** updates the open save and creates a timestamped `border.json.before-editor-*.bak` alongside it. Close the game first so it cannot overwrite the edit on exit.
- **Save a copy…** writes a complete save to a separate file when you choose a new destination.
- Use **JSON → View and copy JSON** for the selected character's raw record. To add a draft manually, also open **View contact JSON**. Add the character record to `phoneBook` and its linked contact record to `contacts`, preserving their shared ID.
- To roll back, close the game and editor, keep a separate copy of the current save, then copy the desired backup into the Saves folder under the name `border.json`.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| A character stops speaking or reacting | Run **Check compatibility**. Make sure **Appearance** has compatible **Face style**, **Eyes**, **Brows**, and **Mouth** genes. Some eyes also need **Sclera** for the pupil layer. |
| A selected item looks wrong or is missing | Check the **Item** and **Palette** columns, then run **Check compatibility** to look for duplicate slots or invalid palettes. |
| The preview stays on the loading screen | Allow time for the first load, then use **Stop 3D** and start it again. The latest `unity.log` is in the preview session folder inside `.unity-preview`. |
| The editor says the save changed after opening | Close the game, reopen the current save, and reapply your edits. |
