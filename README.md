# Border Keeper Character Editor

Edit or create characters in **Border Keeper 1.1**, customize outfits, save appearance presets, and preview changes with the game's 3D models. The editor supports English and Russian.

**[Download for Windows x64](https://github.com/Infurnos1294/BorderKeeperEditor/releases/latest/download/BorderKeeperEditor-Windows-x64.zip)** · [Release notes](https://github.com/Infurnos1294/BorderKeeperEditor/releases/latest) · [Editor guide](GUIDE.md)

## Quick start

1. Extract the `BorderKeeperEditor` folder next to `Border Keeper.exe`.
2. Launch `BorderKeeperEditor.exe`. The Windows build runs without a Python installation and opens the default save automatically when it finds it.
3. Select a character or click **New character…**. Use **Profile → Body shape** to adjust the model's proportions, or **Turn on 3D** to preview changes.
4. Close the game before clicking **Write to save**. The editor creates a backup. Use **Save a copy…** to export a separate file.

Already installed? Close the editor and replace `BorderKeeperEditor.exe` in your existing editor folder. Your presets and language are stored in `editor-settings.json`.

The 3D preview uses the installed game files and the Windows .NET Framework 4 C# compiler. First launch can take a few minutes. See the [editor guide](GUIDE.md) for contact settings, troubleshooting, and restoring a backup.

## Developer setup

Install Python 3.9 or newer with Tcl/Tk. To run from source, place the source folder next to `Border Keeper.exe` and run `Start-Editor.cmd`. To build the executable, run these commands in PowerShell from the source folder.

```powershell
python -m pip install pyinstaller==6.22.3
.\build-windows.ps1
```

The executable is created at `dist/BorderKeeperEditor.exe`.

## Report a problem

Include the editor version, game version, and steps to reproduce. For a preview problem, include the relevant error from `unity.log`. [GitHub Issues](https://github.com/Infurnos1294/BorderKeeperEditor/issues)
