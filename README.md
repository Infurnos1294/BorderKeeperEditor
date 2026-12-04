# Border Keeper Character Editor

Windows save editor for **Border Keeper 1.1**. Edit or create characters, customize outfits, save presets, and preview changes in 3D.

## Install

1. Download `BorderKeeperEditor-Windows-x64.zip` from [Releases](https://github.com/Infurnos1294/BorderKeeperEditor/releases).
2. Extract the `BorderKeeperEditor` folder next to `Border Keeper.exe`.
3. Double-click `BorderKeeperEditor.exe`. No Python installation is required.

To run from source, install Python 3.9 or newer with Tcl/Tk, place the source folder in the same location, and run `Start-Editor.cmd`.

See the [detailed setup and editing guide](GUIDE.md) for character settings, 3D preview, and save recovery.

## Use

- Select a character or click **New character**.
- Click **Turn on 3D**. Drag to rotate and scroll to zoom. The first launch may take a few minutes.
- Close the game, then click **Write to save**. The editor creates a backup. Use **Save a copy** to keep a separate edited save.

The 3D preview uses your installed game files and the Windows .NET Framework 4 C# compiler.

## Build the Windows executable

On Windows, install Python with Tcl/Tk, then run these commands in PowerShell from the source folder.

```powershell
python -m pip install pyinstaller==6.22.3
.\build-windows.ps1
```

The executable is created at `dist/BorderKeeperEditor.exe`.
