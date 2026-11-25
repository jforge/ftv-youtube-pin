# ftv-youtube-pin

This script starts YouTube on an Amazon Fire TV Cube.
Then it enters the parent PIN.
It saves screenshots and UI dumps of each run.
It prints PASS or FAIL at the end.

## What you need

- `adb` on the Mac (`brew install android-platform-tools`).
- cinder in `~/git-own/cinder`. Set `CINDER` to use another path.
- ADB debugging allowed on the Cube. See the cinder README.
- Python 3. No extra packages.

## The PIN

The PIN is never in this repo.
The script reads it from the first source that exists:

1. The file given with `--pin-file`.
2. The environment variable `FTV_PIN`.
3. The file `~/.config/ftv-youtube-pin/pin`.

The PIN must be exactly 4 digits.
The output always masks the PIN.
Make the PIN file private: `chmod 600 ~/.config/ftv-youtube-pin/pin`.

## Run

```
./ftv-youtube-pin
```

The script does these steps:

1. It runs `cinder wake`. cinder finds the Cube and saves its address.
2. It runs `adb connect <ip>:5555`.
   If the TV asks, tap Allow, then run the script again.
3. It starts YouTube and waits 5 seconds.
4. It saves a screenshot and a UI dump (`before.png`, `before.xml`).
5. It enters the PIN.
6. It saves a screenshot and a UI dump again (`after.png`, `after.xml`).
7. It checks that YouTube has the window focus. Then it prints PASS (exit 0) or FAIL (exit 1).

## Options

- `--ip IP`: use this address. Default: the cinder saved device (`~/.config/cinder/last`).
- `--serial-port PORT`: the ADB port. Default 5555.
- `--wait SECONDS`: the wait after YouTube starts. Default 5.
- `--out DIR`: the run folder. Default `~/Documents/ftv-youtube-pin/runs/<time>/`.
- `--method keys|taps|dpad`: how to enter the PIN. Default `keys`.
- `--enter`: send ENTER after the PIN.
- `--layout`: the keypad rows for `dpad`. Default `123,456,789,_0_`. `_` is an empty cell.
- `--start DIGIT`: the digit that has focus at the start, for `dpad`. Default `1`.
- `--dry-run`: print the commands only. It does not use the device.

## PIN methods

- `keys` sends one digit key per PIN digit.
  YouTube on Fire TV draws its screen with OpenGL.
  So the UI dump has no keypad buttons, and this method is the default.
- `taps` taps the digit buttons it finds in the UI dump.
  It stops with an error when the dump has no digit buttons.
- `dpad` moves the focus with the arrow keys and presses the centre key.
  It moves rows first, then columns.
  It does not go around empty cells.

## Tests

```
python3 -m unittest discover -s tests -v
```
