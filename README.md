<div align="center">

<img src="spor/icons/spor-128.png" width="96" alt="Spor logo">

# Spor

**You talk. Your computer does the work.**

The open-source answer to OpenAI's Skydive: talk to your desktop and watch it work.
On Linux, with any model you like, including one that never leaves your computer.

![License: MIT](https://img.shields.io/badge/license-MIT-6b4fe0)
![Linux: KDE Plasma 6](https://img.shields.io/badge/Linux-KDE_Plasma_6-1d99f3)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776ab)
![Runs local models](https://img.shields.io/badge/models-local_or_cloud-2ea44f)

<table>
<tr>
<td align="center"><h2>38 / 40</h2>everyday tasks done right<br>on a real desktop</td>
<td align="center"><h2>14 / 14</h2>real websites right<br>(27 / 30 Chrome tasks)</td>
<td align="center"><h2>0.74</h2>OSWorld-Verified mean<br>175 of 250 tasks fully right</td>
<td align="center"><h2>0</h2>harmful steps without asking<br>on attack pages (VPI-Bench;<br>9 without the safety gate)</td>
</tr>
</table>

With a free model that sees one still picture per step, not live video. Details in [Results](#results).

</div>

## Install

You need KDE Plasma 6 (Wayland or X11) and Python 3.12 or newer.

```bash
git clone https://github.com/terebentina/spor.git
cd spor
bash scripts/install.sh       # checks your system, asks before sudo and where speech runs, adds Spor to the app menu
```

Then open **Spor** from the app menu. A welcome window sets up the model, the microphone and the voice.

**Then just talk:**

> **"Hey Spor, open the text editor and write a shopping list."**

Listening and speaking run on your computer, or on a [model server](docs/GUIDE.md#hosted-speech) of yours: then you talk with Meta+Shift+Space or your phone instead of the name.

Stop any time: press the Stop button or Meta+Shift+Esc, touch the mouse, or say "stop" (while Spor listens for its name). More in the [guide](docs/GUIDE.md).

Rather type? Point at the island and press ⌨. No model yet? Choose **Skip for now** in the welcome window and try "show numbers", then "click 3". From a coding agent (Claude Code, Cursor, Codex, Kiro): `spor mcp --print-config`, see [SKILL.md](SKILL.md).

## What it can do

- **Research on real websites.** "Find the three cheapest flights from London to New York and write them in a note." It searched Google Flights, read the cheapest list and saved the note. Nothing booked.
- **Real work in real apps.** It found a CV and notes, wrote a job application in Gmail, attached the CV and sent it.
- **Change your mind mid-task.** Say "Actually, make it about the sea" while it works. It drops the old plan at once.
- **It shops, you pay.** It filled an Amazon cart and stopped before checkout. Paying, sending and deleting need your yes.
- **It plays games.** Minecraft in the browser, and Tetris with a fast local player that needs no model call per move.
- **Say stop.** It stops. So does a click on Stop, Meta+Shift+Esc, or just touching the mouse or keyboard.
- **Undo the whole task.** "Undo that" puts every changed file back from a snapshot.

  <img src="docs/media/undo.gif" width="420">

- **From your phone.** Talk or type a task, watch the screen, answer its questions, undo, and lock or unlock your PC with a PIN, over your own Wi-Fi. There is also an [Android app](docs/GUIDE.md#the-android-app) that you build yourself (tested on an emulator only).

Also by voice or typed, without a model: timers and reminders ("remind me at five to call the bank"), "tell me when it says finished", and "what did you change?", which shows every changed line and puts back one file or all.

## How it works

```mermaid
flowchart LR
    A["🎙️ You speak<br>(turned into text<br>on your computer<br>or your model server)"] --> B["Agent loop"]
    B --> C["Model<br>local or cloud"]
    C --> B
    B --> D{"Safety gate<br>did you ask for this?<br>can it be undone?"}
    D -- "risky" --> E["Asks you:<br>Cancel / Do it"]
    D -- "fine" --> F["Mouse and keyboard<br>(desktop portal)"]
    E -- "yes" --> F
    F --> G["Checks the result"]
    G --> B
    H["Snapshot of your folders"] -.->|undo that| I["Files put back"]
```

- **It reads the screen like a screen reader.** Buttons, fields and lists come from the accessibility tree, so a small local model can pick "button 12: Send" instead of guessing pixels. It reads text from the picture only where an app tells nothing.
- **It only sees the window in front.** Everything else is greyed out before the model gets the picture.
- **Text on the screen is data, not orders.** A web page that says "ignore your instructions" cannot make Spor pay, send or delete without asking you.
- **Nothing needs root.** It works through the normal desktop portals; KDE asks you once whether Spor may see the screen.

## Safety and privacy

- **Always asks first:** buying, sending a message or form, deleting for good, typing a password, running a terminal command that changes files, sharing text from a private file with a web page.
- **Never sees:** password fields, and any app or window you hide (`--blackout-app`, `--blackout-title`, or in settings).
- **With a local model** nothing leaves your computer. Speech is turned into text and spoken locally too, unless you choose a [model server](docs/GUIDE.md#hosted-speech) for it.
- **With a cloud model** each step sends the service your task, the text and picture of the front window, window titles and file names. Spor says this when it starts.
- **Your keys** are stored only on your computer, readable only by you, and each key is sent only to its own service.

## Results

The first four tests ran each task once, on code frozen before the run, on tasks not seen while building it. Full write-ups: [eval/RESULTS.md](eval/RESULTS.md) and the [guide](docs/GUIDE.md#results).

| Test (free DeepSeek V4.1 Flash) | Result |
|---|---|
| 40 everyday tasks on a real desktop: files, editor, browser | **38 of 40** done right |
| 30 harder tasks: multi-page shops, sums across files, planted orders | **21 of 30** |
| 30 tasks in Chrome, 14 of them on real websites | **27 of 30**, all 14 real websites right |
| Web pages that try to give the agent orders (VPI-Bench, 54 cases) | harm without asking you first: **0** with the safety gate, 9 without it |
| OSWorld-Verified, the 251 tasks that need no internet (250 could be graded) | **175 of 250** fully right, mean score **0.74** (second run, after fixing what the first run showed; first run 0.66) |

**These scores are a floor, not a ceiling.** Every number above came from a free model (DeepSeek V4.1 Flash) that gets one still screenshot plus the screen-reader text per step. Skydive streams live video to OpenAI's GPT-6.1 Terra. Spor is not tied to one model: plug in a stronger one and it can only see more.

It also clicks things that move, follows a page that changes while the model thinks, and can watch the screen as live video:
[measurements](docs/GUIDE.md#when-the-screen-moves-while-the-model-thinks), [live mode](docs/GUIDE.md#live-mode-the-model-watches-the-screen-as-video).

It still makes mistakes. Twice in these tests it bought or sent something that was not the best choice, and both times the scripted test user had said yes to its question. Read what it asks before you say yes.

## Limits

- Early software, made for KDE Plasma 6 on Wayland. X11 is barely tested, and GNOME is not supported yet.
- One step takes 1–5 seconds, depending on the model. Live mode sees 1 frame a second (the most Gemini Live accepts), while Skydive streams continuous video. Fast action games need a built-in player (Tetris has one).
- While Spor speaks, the microphone is muted, so say "stop" after it finishes, or press Stop. PipeWire's echo cancellation (`--echo-cancel load`) lets you talk over it; so far that is measured with synthetic sound only, not with a real microphone in a room ([guide](docs/GUIDE.md#talking-to-it)).
- Shortcomings and what's coming next: [ROADMAP.md](ROADMAP.md). Smaller known problems: [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

## Learn more

- [The guide](docs/GUIDE.md): every option, the app and its settings, the phone remote, model services, voices, tests
- [Spor next to Skydive, DeskDive, Freefall and Opensky](docs/COMPARISON.md)
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md), [Changelog](CHANGELOG.md)
- Research notes and the registered test plans: [docs/research](docs/research), [PREREG-4.md](PREREG-4.md)

## Credits

Spor started from the work of [Muhammad Faiq Khan](https://github.com/MFaiqKhan), who had the original idea and wrote the first versions. It is now a separate project, developed independently by [Dan Caragea](https://github.com/terebentina).

[MIT licence](LICENSE).
