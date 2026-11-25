# ftv-youtube-pin

Start YouTube on an Amazon Fire TV, pick a profile and enter the parent PIN, all from the Mac.

## Quick start

1. Install `adb`: `brew install android-platform-tools`.
2. Put cinder in `~/git-own/cinder`. Set `CINDER` to use another path.
3. Allow ADB debugging on the Fire TV. The cinder README shows how.
4. Save the PIN in a private file:

   ```
   mkdir -p ~/.config/ftv-youtube-pin
   printf '1234' > ~/.config/ftv-youtube-pin/pin   # your real 4-digit PIN
   chmod 600 ~/.config/ftv-youtube-pin/pin
   ```

5. Run it:

   ```
   ./ftv-youtube-pin
   ```

The script picks the first profile, enters the PIN and prints PASS when the YouTube home screen is on screen.

You need Python 3. There are no extra packages.
Screen reading needs macOS with Swift (`xcode-select --install`). Without Swift the script still works, but it asks you questions instead.

## How the flow works

1. The script finds the Fire TV and wakes it with cinder.
2. It connects with `adb connect <ip>:5555`.
3. It stops YouTube and starts it again. A hung YouTube shows a gray screen until it is stopped.
4. It waits until the screen is settled: two screenshots in a row are the same.
5. It reads the text on the screenshot (OCR) and decides which screen it is.
6. It acts on that screen, waits again, and reads the next screen.
   It does this 4 times at most.

What the script does on each screen:

| Screen | How it is found (German or English text) | What the script does |
|---|---|---|
| Profile picker | "Als Gast ansehen", "Konto hinzufügen", "Watch as guest", "Add account", "Who's watching" | Selects the profile. Then it reads the next screen. |
| PIN screen | "Elterncode eingeben", "parent code", "Enter your PIN" | Checks the profile name, then sends the PIN. |
| Home screen | "Suche" or "Search", together with "Empfohlen", "Home" or "Recommended" | PASS. |
| Signed out | "Erste Schritte", "Get started", "Mit dem Smartphone anmelden", "Sign in" | REVIEW. Nothing is sent. |
| Unknown | none of the above | The script continues without screen reading (see below). |

The usual paths:

- Picker, then PIN screen, then home screen: PASS.
- PIN screen first (no picker), then home screen: PASS.
- Home screen first: PASS, with the note "No PIN was asked".
- Signed out: REVIEW (exit 3).
- The PIN screen comes back after the PIN: FAIL. The PIN is probably wrong.

Unknown screen:

- Before the PIN, the script asks you: "Is the PIN keypad on screen? [y/N]".
  `--yes` answers yes for you.
  With no terminal and no `--yes`, the PIN is not sent and the result is REVIEW.
- After the PIN, the script checks two things.
  YouTube must have the window focus.
  The screen must be different from the PIN screen.

Each run has its own folder: `~/Documents/ftv-youtube-pin/runs/<time>/`.
It holds one screenshot and one OCR text file per step, for example:

- `01-picker.png`, `01-picker.ocr.txt`
- `02-pin.png`, `02-pin.ocr.txt`
- `03-home.png`, `03-home.ocr.txt`

## Choosing a profile

- By default the script selects the first profile (the leftmost one).
- `--profile NAME` selects a profile by its name.
- `--profile-index N` selects profile N (1 = leftmost). It wins over `--profile`.
- `--list-profiles` starts YouTube, prints the profiles and stops. It sends no key and needs no PIN.

Example:

```
./ftv-youtube-pin --list-profiles
  Profile 1: 3dge Dase VIch...
  Profile 2: Kjell
  Profile 3: Tim
./ftv-youtube-pin --profile Kjell
```

Why the script reads the screenshot:

- YouTube on Fire TV draws its whole screen as one picture (OpenGL).
- So `adb` cannot read any text or button of YouTube. The UI dump is empty.
- The screenshot does show the text. The macOS Vision framework reads it.
- The helper is `ocr/ocr.swift`. The script compiles it once to `~/.cache/ftv-youtube-pin/`.

How the name match works:

- OCR is not perfect. It cuts long names ("...") and it misreads some letters.
- The script compares names word by word. Case does not matter.
- It treats letters that OCR often mixes up as the same: `3`=`e`, `0`=`o`, `1`=`I`=`|`=`l`.
  Upside-down letters count as normal letters: `Ǝ`=`e`, `Ɔ`=`c`, `Ɐ`=`a`.
- One word is enough. `--profile Alchemist` finds "Ǝdge Ɔase Ɐlchemist", even when OCR reads "3dge Dase VIch...".
- When no profile matches, or two profiles match equally well, the script stops with FAIL.
  It lists the names it read. It sends no key.

The check on the PIN screen:

- The PIN screen shows the full name of the account.
- With `--profile NAME`, this name must match NAME before any digit is sent.
- When it does not match, the script presses BACK, sends no PIN and stops with FAIL.

## Several Fire TVs

- `--device NAME` uses the Fire TV with this name in cinder (`cinder ip --name NAME`).
- `--ip IP` uses this address directly.
- With neither, the script asks `cinder ip`, then uses the device cinder saved last (`~/.config/cinder/last`).
- An older cinder does not know `--name`. The script then stops with a clear error.

## Options

| Option | Meaning | Default |
|---|---|---|
| `--profile NAME` | Select the profile with this name. `--profile-name` is the old name of this option. | first profile |
| `--profile-index N` | Select profile N (1 = leftmost). Wins over `--profile`. | none |
| `--list-profiles` | Print the profiles on the picker and stop. | off |
| `--device NAME` | Fire TV name in cinder. | none |
| `--ip IP` | Fire TV address. | `cinder ip`, then the cinder saved device |
| `--pin-file FILE` | File with the PIN. | see "PIN safety" |
| `--yes` | Unknown screen: send the PIN without the question. | off |
| `--show` | Unknown screen, macOS: open the screenshot before the question. | off |
| `--no-ocr` | Do not read the screen. Use the questions instead. | off |
| `--out DIR` | Run folder. | `~/Documents/ftv-youtube-pin/runs/<time>/` |
| `--wait SECONDS` | Minimum wait after YouTube starts. | 5 |
| `--settle-timeout SECONDS` | Maximum wait for a settled screen. | 60 |
| `--serial-port PORT` | ADB port. | 5555 |
| `--method keys\|taps\|dpad` | How to enter the PIN (see below). | `keys` |
| `--enter` | Send ENTER after the PIN. | off |
| `--layout ROWS` | Keypad rows for `dpad`. `_` is an empty cell. | `123,456,789,_0_` |
| `--start DIGIT` | Digit with the focus at the start, for `dpad`. | `1` |
| `--dry-run` | Print the commands only. The device is not used. | off |

PIN methods:

- `keys` sends one digit key per PIN digit. Each key fills one dot. This works on the Fire TV.
- `dpad` moves the focus with the arrow keys and presses the centre key.
  Use it only when the digit keys do not work.
  It moves rows first, then columns. It does not go around empty cells.
- `taps` taps the digit buttons from the UI dump.
  YouTube has no buttons in the UI dump, so this does not work for YouTube.
  It always uses the question path, without screen reading.

## Config file

The file `~/.config/ftv-youtube-pin/config` is optional.

- It has one `key=value` per line.
- Lines that start with `#` are comments.
- Options on the command line win over the config file.

```
profile=Alchemist
device=Living room
pin_file=~/.config/ftv-youtube-pin/pin
```

Allowed keys:

- `profile`: the profile name (the old key `profile_name` still works).
- `profile_index`: the profile number.
- `pin_file`: the PIN file.
- `device`: the Fire TV name in cinder.

Never put the PIN itself in this file.
An unknown key (for example `pin`) is an error.

## PIN safety

- The PIN is never in this repo.
- The script reads the PIN from the first source that exists:
  1. The file given with `--pin-file` (or `pin_file` in the config file).
  2. The environment variable `FTV_PIN`.
  3. The file `~/.config/ftv-youtube-pin/pin`.
- The PIN must be exactly 4 digits.
- The output never shows the PIN. It prints `****` and `<PIN step masked>`.
- The PIN is only sent on a screen that OCR reads as the PIN screen, or after you answer yes.
- With `--profile NAME`, the PIN is only sent when the PIN screen shows that profile.
- Make the PIN file private: `chmod 600 ~/.config/ftv-youtube-pin/pin`.

## Exit codes

| Code | Result | Meaning |
|---|---|---|
| 0 | PASS | The home screen is on screen. Also used by `--list-profiles` when it found the picker. |
| 1 | FAIL | Wrong profile, no match, PIN screen again after the PIN, or no home screen after 4 steps. |
| 2 | error | Bad PIN, bad option, bad config file, or `--profile NAME` without screen reading. |
| 3 | REVIEW | Signed out, no picker for `--list-profiles`, or the PIN was not sent after the question. |

## Known states

- **Gray screen that does not change.** YouTube can hang at start. The screen stays plain gray. Stopping the app first fixes this. The script always does this.
- **Signed-out YouTube.** YouTube shows a welcome page ("Erste Schritte") and then a sign-in screen. There is no PIN screen. The result is REVIEW. Sign in on the TV first.
- **No profile picker.** Some accounts go straight to the PIN screen. The script then sends the PIN at once.
- **No PIN screen.** A profile without a parent PIN goes straight to the home screen. The result is PASS with the note "No PIN was asked".

## Troubleshooting

- **"ADB ... is unauthorized".** Tap Allow on the TV, then run the script again.
- **"Screen reading: off".** Swift is missing. Run `xcode-select --install`, or use `--profile-index N` and answer the question.
- **"No profile matches".** Run `--list-profiles` and use one word of a name from the list, or use `--profile-index N`.
- **"The PIN screen is not for ...".** The profile order on the TV changed. Run `--list-profiles` again.
- **"The PIN screen is still there after the PIN".** Check the PIN file.
- **Wrong screen type.** Open the `NN-<screen>.ocr.txt` file of the step. It shows what OCR read.
- **"'cinder ip --name ...' gave no single address".** Check the device name in cinder, or update cinder.

## Tests

```
python3 -m unittest discover -s tests -v
```

- The tests use OCR texts from real screenshots (`tests/ocr/`). They need no device.
- One test runs the real OCR helper on the screenshots of the project folder. It is skipped when Swift or the screenshots are missing.
