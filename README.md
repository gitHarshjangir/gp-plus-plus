# GP++

**Run a whole Windows PC with a game controller and your voice.** Lean back, hold a button, speak, and your prompt is typed into Claude,
ChatGPT or any other program. A cheap USB gamepad is enough.

![The controller of GP++ comes together, part by part](media/hero.webp)

**[Download for Windows](https://github.com/gitHarshjangir/gp-plus-plus/releases/latest)**. It is free, nothing has to be installed, and
nothing you say leaves your PC.

## What it does

- **Mouse, keys and windows.** Move, click, drag, scroll, copy, paste, undo, and switch programs and tabs, all from the controller.
- **Speak to type.** Hold R2 and talk, in English or Hinglish. It is understood on your own PC, without the internet.
- **Spoken commands.** "open Chrome", "new tab", "volume up", "search google for react hooks", and your own.
- **A round menu that fits the program in front.** Eight actions for Claude, ChatGPT, Antigravity, YouTube, File Explorer and browsers, and
  a general set for everything else.
- **Yes or no to AI apps.** When one asks for permission, hold a button for half a second to say yes, this one time. A tap sends nothing.
- **A setup that learns your controller** button by button, and a practice page with 15 small tasks.

![The home page of GP++](media/home.jpg)

![The round menu in Claude, in YouTube, and the one for Windows itself](media/round-menus.jpg)

| ![Setup asks for one button at a time](media/setup.jpg) | ![The voice page with its list of commands](media/voice.jpg) |
|---|---|
| The setup asks for one button at a time | Every spoken command, to switch on and off |

## Get it

1. Download the zip from the [latest release](https://github.com/gitHarshjangir/gp-plus-plus/releases/latest) (about 330 MB) and unzip it.
2. Plug in a controller and double-click `GP++.exe`. Speaking works right away, that one file is all it needs.

Windows will say "Windows protected your PC", because the program is not signed. Choose `More info`, then `Run anyway`. If you would rather
not, you can [make the EXE yourself](#test-and-build) from the code.

Optional, for about half as many wrong words: [gp-plus-plus-voice.zip](https://github.com/gitHarshjangir/gp-plus-plus/releases/download/v0.8.0/gp-plus-plus-voice.zip) (1 GB)
holds a large speech model for `Careful listening`. Unzip it and move the folder `voice` next to `GP++.exe`.

It is made for 64-bit Windows 11. Windows 10 has not been tried.

## Controllers

| Controller | What to expect |
|---|---|
| Cheap USB gamepad (`0079:0006`, sold under many names) | Tested, the one GP++ was made with |
| Xbox and everything that says it is one (XInput), by cable or Bluetooth | Should work at once, without setup. Not tested on a real one |
| Other USB and Bluetooth gamepads, PlayStation too | Should work after the setup of 20 buttons, once. Not tested |
| Nintendo Switch Pro by cable | Probably not: it stays silent until a special program wakes it up |

Tried another one? Please [open an issue](https://github.com/gitHarshjangir/gp-plus-plus/issues) and say how it went.

## Is it safe?

- GP++ does not go online. It opens a page in your browser when you ask for one, and that is all.
- The mic is only open while you hold the button. Nothing you say or type is saved.
- It moves the mouse and presses keys for you, as programs for remote control do. Some virus scanners distrust that.
- It never says yes to an AI app on its own, and never chooses "Always allow".
- Whatever is pressed is always let go again: when the controller is unplugged, on pause, and when GP++ closes.

What GP++ remembers is in `%APPDATA%\GP++`:

| File | What is in it |
|---|---|
| `controllers.json` | The setup of each controller. Delete it and the setup is asked for again |
| `settings.json` | Language, sound, mouse speed, and whether you have practiced |
| `commands.json` | Your own commands and saved prompts, and the commands you switched off |
| `apps.json` | Buttons you put into a round menu, and icons you gave a name |
| `log.txt` | What the controller and the setup did, to find out why something went wrong. What you say or write is never in it |

## Language

The tile `Language` on the home page switches between English and Hinglish, everywhere at once. Spoken commands are understood in both,
whichever one is shown: "open Chrome" and "Chrome kholo" both work.

Another language needs one file in `gpp/assets/languages` and no code: copy `english.json`, translate the words, and it appears in the
tile. `tests/test_text.py` says what is missing. The voice models write English and Hinglish only, so commands in a third language
would need another model as well.

## Sound

Moving, pressing, opening and going back can be heard, and so can everything that has worked or gone wrong. In the round menu each of the
eight places has a note of its own, and a soft double tone says that an AI app is asking for permission. The tile `Sound` on the home page
goes from `On` to `Soft` to `Off`. Clicks and keys that go to other programs are silent.

## Running the PC

Choose `Drive this PC` on the home page. The window of GP++ goes down and a small, almost transparent bar appears at the top of the screen.

| Control | Alone | While holding L2 |
|---|---|---|
| Left stick | Mouse | Slow mouse |
| Right stick | Scroll (up, down, left, right) | Volume |
| On the right, bottom button | Click, hold to drag | Right click |
| On the right, left button | Enter. When an AI app asks, hold it for half a second: yes | New line (Shift+Enter) |
| On the right, right button | Esc. When an AI app asks: no | Backspace, hold to go on |
| On the right, top button | Round menu | Saved prompts |
| Arrow buttons | Arrow keys | Up copy, down paste, left undo, right redo |
| L1 / R1 | Previous / next app | Previous / next tab |
| R2 | Hold: speak to type. Tap: take back what was said last | Hold: spoken command |
| L3 / R3 | Double click / middle click | R3: mute |
| Left middle button | The touch keyboard of Windows | Select all |
| Right middle button | Tap: what every button does in this app. Hold 1 second: pause or go on | |

- Whatever is pressed is always let go again: when the controller is unplugged, on pause, when the Analog light goes out, and when GP++ closes.
- It does not work in windows that run as admin, in UAC questions and on the login screen. Windows prevents that for security; the bar says so.
- Steam and some games read the controller themselves. Hold START for 1 second to pause GP++ then.
- Closing the window of GP++ also stops driving the PC.

## Different in every app

The bar shows the name of the app in front, and in a browser the name of the website (YouTube, Gmail, ...).

**Round menu** (top button on the right): 8 quick actions, different in every app. Choose with the left stick or the arrows, the bottom button
does it, the right one goes back, the top one closes. Three things are in the same place in every app: `Prompts` below, `PC menu` below
left (Start menu, window left/right/maximize/minimize, desktop, screenshot, lock), `All buttons` on the left.

| App | Its own actions in the round menu |
|---|---|
| Claude | New chat, Model, Schedule, Library, Call or mute |
| ChatGPT (app) | New chat, Effort, Find a chat, Changes, Terminal |
| Antigravity | New chat, Model, Find a chat, Terminal, Proceed |
| YouTube | Full screen, Next video, Faster, Slower, Search, Captions. The Enter button plays and pauses, the arrows go 5 seconds back and on |
| File Explorer | New folder, Rename, Search, New tab, Folder up, Back |
| Browser | New tab, Search, Refresh, Close tab, Back |
| All others | New tab, Search, Save, Close, Undo |

**All buttons:** a list of every button in the app. A golden frame in the app shows which one the line stands for. The bottom button
presses it, the Enter button puts it into the round menu or takes it out. L1/R1 jump 8 lines. If a button only has an icon and is missing
or has no name, choose `Point at an icon button yourself` at the end of the list: take the mouse to it, press, and say or choose a name.
GP++ remembers it, also when the window changes its size.

**Yes or no:** when Claude, ChatGPT or Antigravity asks for permission, the bar shows "Hold: Allow once". Only holding the Enter button for
half a second says yes; a tap sends nothing, and the Esc button says no. GP++ only ever chooses permission for this one time, never
"Always allow", and never presses anything on its own. Claude accepts some permissions only from a real mouse click; the bar then tells you
to click it. If the button of the question has been scrolled out of sight, it has to be shown first.

Known gap: some questions of Claude have no "Allow once" button, only "Deny" and "Always allow". GP++ does not recognise those yet, and
the Enter button sends a plain Enter there. If the bar does not show "Hold: ...", answer with the mouse.

**Saved prompts** (L2 + top button): your own texts. Choose one and it is written into the text box; you send it. The last line of the
list makes a new one.

A new app needs one JSON file in `gpp/assets/apps` and no code.

## Speaking

- Hold **R2**, wait until the bar says "Speak", speak, let go. The text is written where the cursor is. You send it.
- The text appears at once. With the large model from the optional download, wrong words also correct themselves after 3 to 5 seconds. If you
  type or click meanwhile, nothing is changed any more. `Careful listening` on the page **Voice** switches this off and saves 1 GB of memory.
- Hold **L2 + R2** and say "open Chrome", "new tab", "volume up", "search google for react hooks".
- With Claude, ChatGPT or Antigravity in front, "new chat", "change model", "change effort" and "change permission" work too.
- The page **Voice** has the whole list. Switch commands off there, or add your own: write a text, open an app or a website.
- Everything is understood on this PC, without the internet. The mic is only open while you hold the button, and nothing you say is saved.
- A command only runs when what you said really sounds like one in the list. Commands that close something have to be even clearer.
- If another window comes up while you speak, the text is not written into the wrong place. Go to the right one and tap R2.

## How the setup works

- The sticks are asked for first. Cheap USB controllers (`0079:0006`) only have them while their Analog light is on, and plugging in turns it off. The setup notices that at the very first step.
- How it knows: a real stick passes through values in the middle, but without the light the reading jumps from the middle straight to the edge (`7f` to `ff`).
- A wrong button is explained and nothing is set. If the same button is pressed again it is taken as meant, and the control it was taken from is asked for again.
- Leaving halfway keeps what was done.
- Xbox-style controllers (XInput) need no setup.

## Run it from the code

With Python 3.14 (64-bit), in the folder of this repository:

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m gpp
```

For the voice, put the folder `voice` from [gp-plus-plus-voice.zip](https://github.com/gitHarshjangir/gp-plus-plus/releases/download/v0.8.0/gp-plus-plus-voice.zip) into `dist`.

## Which file does what

| File | Job |
|---|---|
| `gpp/app.py` | The window: which page is open when, how the camera moves |
| `gpp/text.py`, `gpp/assets/languages/*.json` | Every word, in every language: the interface and the spoken commands |
| `gpp/scene.py`, `gpp/shaders.py` | Draws the 3D controller, the room, and the glass that words stand on |
| `gpp/sound.py` | Plays the sounds, through the sound engine of Windows (XAudio2) |
| `gpp/assets/Main.qml` and the files it uses (`Tiles`, `Strip`, `Marker`, `Note`, `Slide`) | The interface above that: text, tiles, animation |
| `gpp/assets/Look.qml` | Colours, letters and measures for all pages |
| `gpp/assets/Voice.qml`, `Make.qml`, `Play.qml` | The voice page, making an own command, the practice page |
| `gpp/overlay.py`, `gpp/assets/Pill.qml`, `Hints.qml`, `Ring.qml`, `Rows.qml` | Over other programs: the bar, the list of buttons, the round menu, lists, the golden frame |
| `gpp/hid.py` | Reads the real controller directly from Windows (HID and XInput) |
| `gpp/pad.py` | Logic of the setup, noticing the Analog light, saving the setup |
| `gpp/control.py` | Which button does what (`LAYOUT`), mouse speed, dragging, repeating, pausing |
| `gpp/drive.py` | A thread of its own that reads the controller and runs `control.py`, whatever the window is doing |
| `gpp/send.py` | Sends real mouse and keys to Windows, looks at the window in front |
| `gpp/touch.py` | Opens the touch keyboard of Windows |
| `gpp/mic.py`, `gpp/voice.py` | Opens the mic, cuts speech into sentences, understands them on threads of their own |
| `gpp/ear.py` | The quick listener: speech to text (whisper.cpp), and choosing the right command from the list |
| `gpp/scribe.py` | The careful listener: the large model (CTranslate2), half the mistakes |
| `gpp/typist.py` | Writes text, and later changes only the part that was wrong |
| `gpp/commands.py`, `gpp/speech.py`, `gpp/doer.py`, `gpp/programs.py` | Which command was meant, what happens with it, carrying it out, finding the programs of this PC |
| `gpp/apps.py`, `gpp/assets/apps/*.json` | Which app is in front and what differs there: one file for each. Reads and writes `apps.json` |
| `gpp/front.py` | Everything for the app in front: its name, round menu, lists, yes or no |
| `gpp/menu.py` | What the stick and the buttons mean while a menu is open |
| `gpp/uia.py`, `gpp/eyes.py`, `gpp/focus.py` | Reads and presses buttons of other apps, notices questions, remembers icons |
| `gpp/practice.py` | The 15 practice tasks: what each needs and when it is done |
| `gpp/decals.py` | The marks on the buttons and the GP++ logo |
| `gpp/fakepad.py`, `gpp/fakeapp.py`, `gpp/selftest.py` | Tests the whole app without a real controller and without other programs |
| `tools/build_models.py` | Makes the 3D shapes (`gpp/assets/models.npz`), with real measures and with how much light reaches each point |
| `tools/build_studio.py` | Works out the light of a photo studio for them (`gpp/assets/studio.npz`) |
| `tools/build_sounds.py` | Makes every sound (`gpp/assets/sounds.npz`); none is recorded or taken from anywhere |
| `tools/build_exe.py`, `tools/gpp.spec`, `tools/hooks/` | Makes `dist\GP++.exe` |
| `tools/put_inside.py` | Puts the small speech model into it |
| `tools/pack.py`, `licenses/` | Packs the EXE and the voice files for a release, each with the licences it needs |

## Test and build

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.venv\Scripts\python.exe -m unittest discover -s tests -t .
.venv\Scripts\python.exe tools\build_exe.py
dist\GP++.exe --self-test build\selftest
```

The last command runs the whole app with a pretend controller, puts pictures of the real screen into `build\selftest` and the result into
`result.json`. The window stays on top meanwhile, so do not lock the screen. The practice and driving parts move the real mouse and press
real keys, only inside windows of GP++ itself; do not touch the mouse then. To run one part, write `setup`, `practice`, `drive` or `voice`
after the folder. For `voice`, start it from the project folder (the recordings are in `tests/voice`, made with the voices of Windows).

## How it was made

GP++ was made by talking. [gitHarshjangir](https://github.com/gitHarshjangir) had the idea, made the decisions and tested it with a real
controller. [Claude Code](https://claude.com/claude-code), the coding agent of Anthropic, wrote the code and made the 3D controller and the
sounds.

## Licence

MIT, see [LICENSE](LICENSE). What GP++ is built on, and under which licences, is in [THIRD-PARTY.md](THIRD-PARTY.md).
