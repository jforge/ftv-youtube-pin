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

## Config file

The file `~/.config/ftv-youtube-pin/config` is optional.
It has one `key=value` per line. Lines that start with `#` are comments.
Options on the command line win over the config file.

```
profile_index=1
profile_name=Alchemist
pin_file=~/.config/ftv-youtube-pin/pin
```

Allowed keys: `profile_index`, `profile_name`, `pin_file`.
Never put the PIN itself in this file. An unknown key (for example `pin`) is an error.

## Run

```
./ftv-youtube-pin --profile-index 1
```

Profile 1 is the leftmost profile in the picker (here: the Alchemist profile).

On the Cube, YouTube shows these screens after a fresh start:

1. The profile picker ("Who's watching").
2. The PIN screen of the chosen profile ("Elterncode eingeben", 4 dots and a keypad).
3. The home screen of that profile. It opens by itself after the 4th digit.

The script does these steps:

1. It finds the Cube address: `--ip`, else `cinder ip` (when cinder has this command
   and prints one address), else the cinder saved device.
   Then it runs `cinder wake --ip <ip>`.
2. It runs `adb connect <ip>:5555`.
   If the TV asks, tap Allow, then run the script again.
3. It stops YouTube (`am force-stop`) and starts it again.
4. It waits 5 seconds. Then it takes a screenshot every 2 seconds.
   It stops when two screenshots in a row are the same (the screen is settled).
   It stops after 60 seconds at most.
5. With `--profile-index N`: it saves the picker (`picker.png`, `picker.xml`).
   It presses LEFT 6 times (focus on the first profile), RIGHT N-1 times, then CENTER.
   It waits until the screen is settled and saves `pin.png` and `pin.xml`.
   Without `--profile-index`: it saves the settled screen as `before.png` and `before.xml`.
6. It asks: "Is the PIN keypad on screen? [y/N]".
   - Answer `y` to send the PIN.
   - Any other answer skips the PIN. The result is REVIEW (exit 3).
   - `--yes` sends the PIN without the question.
   - With no terminal and no `--yes`, the PIN is not sent. The result is REVIEW (exit 3).
7. It enters the PIN. Then it waits until the screen is settled again.
8. It saves a screenshot and a UI dump again (`after.png`, `after.xml`).
9. It prints PASS (exit 0) only when both are true:
   - YouTube has the window focus.
   - `after.png` is different from the PIN screen (`pin.png` or `before.png`).
   Otherwise it prints FAIL (exit 1). It always prints the reason.

Exit codes: 0 PASS, 1 FAIL, 2 bad PIN or bad option, 3 REVIEW.

## Options

- `--ip IP`: use this address. Default: `cinder ip`, else the cinder saved device
  (`~/.config/cinder/last`).
- `--profile-index N`: pick profile N in the picker (1 = leftmost). Default: from the config
  file, else no profile step.
- `--profile-name NAME`: a label for the output only. The script does not read the screen.
- `--pin-file FILE`: the PIN file. Default: from the config file, else see "The PIN".
- `--serial-port PORT`: the ADB port. Default 5555.
- `--wait SECONDS`: the minimum wait after YouTube starts. Default 5.
- `--settle-timeout SECONDS`: the maximum wait for a settled screen. Default 60.
- `--yes`: send the PIN without the question.
- `--show`: on macOS, open the PIN screen (`pin.png` or `before.png`) before the question.
- `--out DIR`: the run folder. Default `~/Documents/ftv-youtube-pin/runs/<time>/`.
- `--method keys|taps|dpad`: how to enter the PIN. Default `keys`.
- `--enter`: send ENTER after the PIN.
- `--layout`: the keypad rows for `dpad`. Default `123,456,789,_0_`. `_` is an empty cell.
- `--start DIGIT`: the digit that has focus at the start, for `dpad`. Default `1`.
- `--dry-run`: print the commands only. It does not use the device.

## PIN methods

- `keys` sends one digit key per PIN digit.
  This works on the "Elterncode eingeben" screen: each key fills one dot.
  YouTube on Fire TV draws its screen with OpenGL.
  So the UI dump has no keypad buttons, and this method is the default.
  The screenshot does show the YouTube screen.
- `taps` taps the digit buttons it finds in the UI dump.
  It stops with an error when the dump has no digit buttons.
- `dpad` moves the focus with the arrow keys and presses the centre key.
  Use it only as a fallback when the digit keys do not work.
  It moves rows first, then columns.
  It does not go around empty cells.

## Known states

- **Gray screen that does not change.** YouTube can hang at start.
  The screen stays plain gray.
  Stopping the app first fixes this. The script always does this.
- **Signed-out YouTube.** YouTube shows a welcome page and then a sign-in screen.
  There is no PIN prompt.
  Answer `N` at the question. The result is REVIEW.

## Tests

```
python3 -m unittest discover -s tests -v
```
