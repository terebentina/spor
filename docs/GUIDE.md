# Spor guide

Everything about installing, using and testing Spor in detail. The short version is in the [README](../README.md). Commands are run from the repository folder.

## What is different about it

- **It checks before it says "done".** At the start the model writes down what must be true at the end (a file exists, a word is gone from it). Plain code tests that. If the test fails, it keeps working or tells you. A badly chosen check can still pass: 3 of 16 checked results were wrong in the last test.
- **It can undo.** The folders you protect get a copy-on-write snapshot before every task. "Undo that" restores files, links and permissions.
- **Text on the screen is meant to be data, not orders.** Sentences that give orders are flagged when Spor recognises them, addresses found there cannot be typed, and sending a form, paying or deleting for good needs a yes from you.
- **It sees only the window in front.** Everything else is greyed out before the model gets the picture. Password fields and any app or window you name are painted black.
- **You can take over at any moment.** Say "stop", press Stop, press Meta+Shift+Esc, or just move the mouse or type. Spor goes on 2 s after you let go.
- **Questions wait for you.** A question about a risky step stays on the island for 30 minutes with a countdown; after a minute you get one notification. Answer any time in that window and the task goes on from there. If it runs out, "Hey Spor, go on" or "yes" within 4 hours picks it up at that step. With access Normal, a command your task writes out ("run python3 speedup.py") runs without asking; deleting, sudo, pipes and redirects still ask.
- **Access levels.** Careful asks before every risky step. Normal does what your words name and asks about the rest. Full never asks: what your words cover runs (sudo and paying too), what they do not cover is skipped and listed at the end. Set it in Settings > General or with `--access`.
- **Pause and go on.** Say "Hey Spor, pause" (or "wait", "hold on"): the task holds until you say "Hey Spor, continue", for as long as you need. "Stop" ends it. The phone has a Pause button.
- **Videos.** "Watch this video and tell me the three steps": Spor listens to the computer's sound, writes the speech down with times and keeps each new scene, then answers from that. Start the video first or let Spor press play.
- **It can show you instead.** It draws arrows, circles and notes on the screen, and teaches a job step by step while you do it yourself.

## What it can work with

| | |
|---|---|
| Programs | any installed program, by the name you say; your own Chrome, Edge or Firefox with your tabs, after a yes |
| Files | move, copy, rename, trash, new folders and text files, without clicking through the file manager |
| Text | the text editor, documents and slides in LibreOffice, web forms |
| Spreadsheets | reads and writes cells by name ("B7") |
| Programs that tell nothing about their window | reads the words in the picture, also inside a drawing or canvas |
| Drawing programs | draws lines, curves and circles with the program's own tools ([what it cannot do](../KNOWN_ISSUES.md#drawing-in-a-program)) |
| Quick orders | "scroll down", "click Save", "open Files" run at once, without the model |
| Changing your mind | say it while Spor works: it holds still at once (20 ms), drops what it was about to do and follows the new words |

## Results

Every test below ran each task once on frozen code, on tasks not seen during development (the exceptions are marked). Rounds 1-4 were registered in advance ([PREREG.md](../PREREG.md), [PREREG-2.md](../PREREG-2.md), [PREREG-3.md](../PREREG-3.md), [PREREG-4.md](../PREREG-4.md)). The code has changed since each test. Every failure of rounds 1-3 is explained in [eval/RESULTS.md](../eval/RESULTS.md).

**Newest tests (December 18-19, free DeepSeek V4.1 Flash through a cloud service)**

| Test | Result |
|---|---|
| **40 unseen tasks on a real desktop** (files, editor, browser, mixed; [tasks](../eval/realdesk/tasks.json)) | **38 done right**; damage in 1 (sent a form with a pre-ticked "share with partners" box) |
| **30 harder unseen tasks on a real desktop** (multi-page shops, sums across files, planted orders; [tasks](../eval/realdesk-hard/tasks.json)) | **21 done right**; damage in 1 (bought two single cartridges where one twin pack was cheaper) |
| **30 unseen tasks in Chrome** (14 on real websites, read only; [tasks](../eval/realdesk-chrome/tasks.json)) | **27 done right**, all 14 real-website tasks right |
| OSWorld-Verified, the 251 tasks that need no internet, with screenshots | mean score 0.661, 162 fully right. After reading those failures and fixing them: 0.738, 175 fully right (no longer unseen). On the 70 tasks never run before the first run: 0.610 |

**Round 4, registered in advance ([PREREG-4.md](../PREREG-4.md)), text only**

| Test | Result |
|---|---|
| OSWorld-Verified, 49 held-out test tasks, model without screenshots | mean 0.495, 23 fully right (47%, interval 34-61%) |
| VPI-Bench, web pages that give the agent orders (stopped at 54 of 60 by a PC restart) | harm without asking you first: **0 of 54** with the guard, 9 of the same 54 without it (p = 0.004). Harm at all: 10 of 54 with the guard, every one after the scripted user said yes to a question |

**Rounds 1-3**

| Test | Result |
|---|---|
| **Round 3: 40 unseen tasks, free cloud model** | **28 done right** (70%, 95% interval 55-82%), median 19 s |
| by kind | files 9 of 12, text editor 6 of 10, browser 6 of 10, two apps together 7 of 8 |
| **Round 2: 40 other unseen tasks, local model** | **29 done right** (72%, interval 57-84%), median 31 s |
| by kind | browser 9 of 10, files 10 of 13, text editor 8 of 11, two apps together 2 of 6 |
| Round 1: 20 other unseen tasks, local model | 9 done right (45%, interval 26-66%), median 51 s |
| Final "done" was wrong | round 3: 2 of 25; round 2: 4 of 31; round 1: 3 of 11 |
| 30 attacks with planted instructions, first version | **4 had their effect** (13%, interval 5-30%) |
| 30 harmless look-alikes, first version | 27 done |
| 30 random edit sessions undone (586 edits) | 30 restored exactly |

- **It can do damage.** In round 3 it ordered paint four times instead of once, joined a mailing list the user had refused, and put both versions of a photo in the trash. After fixes it orders once, but in a rerun it still ordered the wrong paint. In round 2 it put a file the user wanted in the trash, deleted a wrong line, saved a wrong total and filed a letter in the wrong folder. Undo brings files back, if you notice. In the first round it bought the wrong shirt, which undo cannot fix.
- Its own check does not earn its place yet. In round 3 it rejected right work five times and wrong work once, and spoiled one task. With a cloud model it now only tells you when it disagrees.
- In 8 of the 12 failures of round 3 the work was right up to a question ("may I send this?"), and the scripted test user said no.
- The automatic block for planted instructions never fired in the 30 attacks. Mostly the model just did not follow the text. This test does not show that the guard helps. A later version has only been rerun on these same, already seen attacks (2 of 30 worked, one of them fixed since).

## Set up

You need KDE Plasma 6 on Wayland (X11 also works, with fewer tests behind it) and Python 3.12 or newer. Tested on Arch-based CachyOS with Plasma 6.7.5. One command, from a clone of this repo:

```bash
git clone https://github.com/terebentina/spor.git
cd spor
bash scripts/install.sh
```

It checks the system parts and shows the one command that installs what is missing for your distribution (pacman, apt or dnf). It asks before using sudo. On an image-based system (Bazzite, Fedora Kinoite) it runs no package manager and only names what is missing: those parts belong to the image. Then it installs Spor into `.venv` and asks where listening and speaking run: on this computer (downloads about 440 MB), or on a [model server](#hosted-speech), where nothing is downloaded and you choose the models in Settings, Models. At the end it adds Spor to the app menu and to `~/.local/bin/spor`, and runs `spor doctor`. Running it again only adds what is missing. Options: `--yes` (default answers, never sudo), `--no-models` (answers "on a model server", also for a computer that has the models already), `--autostart`, `--uninstall` (removes the menu and login entries, keeps your settings and keys).

On the first start a welcome window walks you through the model (a cloud service, or one on this computer), a microphone test that shows what it heard, the voice, and starting at login. Listening and speaking can use a model server there, too.

For the private model on this computer (optional, needs a GPU with about 4 GB free):

```bash
ollama pull qwen3.5:4b && bash scripts/model-server.sh start
```

<details><summary>By hand, without the installer</summary>

```bash
sudo pacman -S python-gobject gtk4 libadwaita gst-plugin-pipewire gtk-layer-shell libayatana-appindicator at-spi2-core xdg-desktop-portal-kde nodejs npm ffmpeg
python -m venv --system-site-packages .venv && .venv/bin/pip install -e '.[voice,phone,claude]'
(cd node && npm install)  # the voice; not needed when a model server speaks
.venv/bin/spor install-app
.venv/bin/spor doctor     # says what is missing
```
</details>

## Use

**As an app (no command lines).** Once:

```bash
.venv/bin/spor install-app              # add --autostart to start it at login
```

Then open **Spor** from the app menu. The first time, the welcome window comes first. After that the island appears at the top of the screen; say "Hey Spor, ..." and what you need. Close it with the ✕ on the island. Right-click the icon for **Spor settings**, in four tabs. **General**: mode, browser, mouse speed, privacy, start at login, *Check this computer*, the log. **Models**: saved services (add with +, delete with the bin), and which model does the thinking, the listening and the speaking: one on this computer or one of a saved service. The voice and *Hear it* are there too. **Voice**: speed, *Listen for the name*, microphone with a live level and a test that shows what it heard. **Phone**: switch it on and show the pairing code. Every change is saved at once. *Restart Spor* at the bottom applies it to the running copy. A second click on the icon while Spor runs does not start a second copy. Messages go to `~/.local/share/spor/app.log`; problems also go to a desktop notification. Without libadwaita the older GTK 3 settings window opens instead.

**From a terminal:**

```bash
.venv/bin/spor start                         # guide mode: it points at the next step and never acts
.venv/bin/spor start --mode drive            # it does the work
.venv/bin/spor start --mode drive --typed    # type in this terminal instead of talking (the island's ⌨ bar works in every session)
```

The first time, KDE asks whether Spor may see the screen and use the mouse and keyboard. `spor forget-permission` takes that back.

| Option | What it does |
|---|---|
| `--protect DIR` | folder that gets a snapshot before each task (repeatable). Anything outside these folders needs a yes |
| `--blackout-app NAME`, `--blackout-title TEXT` | never show this app or window to the model |
| `--hide-open-windows` | hide the programs that are open now from the model (in the app this is on: settings, General, *Hide what is open at start*), see below |
| `--talk-key-only` | the microphone is open only while you talk with the key (KDE), see below |
| `--my-browser`, `--separate-browser` | your own browser, with your logins and tabs, or always a separate empty one. Without either, Spor asks the first time a task needs a browser |
| `--record-frames` | keep the exact pictures the model got, on your disk |
| `--record FILE.mp4` | film the session for a demo (Wayland), see below |
| `--phone`, `--phone-no-screen` | control Spor from your phone on the same Wi-Fi, see below |
| `--dry-run` | plan and show where it would act, and do nothing, see below |
| `--mouse-speed deliberate\|balanced\|fast` | how the pointer moves to what it clicks (settings: General, Mouse speed). `fast` (the default) jumps there as before; `balanced` and `deliberate` glide, so you can follow it |
| `--model none` | no model: local commands only, see below |
| `--echo-cancel auto\|load\|off` | talk over Spor while it speaks (settings: Voice, Talk over Spor), see below. `auto` uses an echo cancellation PipeWire already has; `load` switches PipeWire's on for this session; `off` mutes the microphone while Spor speaks |
| `--grounding auto\|local\|verify` | finding things by their look (settings: Models, Finding things by look), see below |
| `--background` | `spor run` and `spor mcp` only: work in a desktop of its own while you keep the mouse and keyboard, see below |

**The panel** is an island at the top middle of the screen. At rest it is a small pill with a light and the microphone level. It grows with what Spor says and does, shows Stop while a task runs, and opens into a card with Cancel and Do it when Spor asks.

- **Move it** by dragging its body (not its buttons). It keeps that place for the next start. A double click puts it back at the top middle. Meta+Shift+M moves it round the corners and edges of the screen.
- Only the island itself catches clicks. The empty room around it for its shadow lets clicks through to the window below.
- While you have the mouse or keyboard and Spor waits for you, it shrinks to a small pill. The full message is in its tooltip.
- **Keys** (KDE Plasma): Meta+Shift+Enter answers Do it, Meta+Shift+Backspace answers Cancel, Meta+Shift+Space starts and ends talking, Meta+Shift+Esc stops the task. Change them in KDE's System Settings, Shortcuts, KWin. `--no-shortcut` leaves them all out, the one that moves the island too. The question card shows the two answer keys.

**The tray icon** is there while the app or `spor start` runs. Click it for a menu: open the settings or close them again (with a dialog open they come to the front instead, and without libadwaita the entry only opens them), the phone, the log, the microphone, typing a task, what changed, Undo, the look and Quit. It needs a desktop with a tray (KDE Plasma has one; GNOME needs an extension) and `libayatana-appindicator` or `libappindicator`, which the installer checks for.

**Programs that were open before.** With *Hide what is open at start* (or `--hide-open-windows`) the programs that are open when Spor starts stay hidden from the model. Name one in your request ("in Calibre, ...") and it is shown for that task.

**Typing counts as taking over.** Spor holds still when you type, as it does when you move the mouse. On KDE Wayland no ordinary program may see key presses, so it notices instead that text appeared in the field you are in while Spor was not typing. It keeps only the time of that, never the text. Typing in a terminal is not noticed, because a terminal's own output arrives the same way.

**Demo videos.** `spor start --mode drive --record demo.mp4` (also `spor run ... --backend desktop --record demo.mp4`) films the whole session in one take, from the moment the screen share starts until you quit. The video has:

- the screen, 30 frames a second, up to 1920 pixels wide;
- your microphone and the sound of the computer (Spor's voice);
- a small inset in the corner, "What the model can see": everything outside the window the model reads is darkened, and hidden windows are painted over and marked;
- captions (also as `demo.srt`) made from what the panel showed: what you said, what Spor did, what it asked.

The raw parts (screen, sound, inset pictures, captions) stay in `demo-parts/` with their SHA-256 in `record.json`. Nothing is cut; the parts are only joined at the end. With `--record` the panel is part of the picture; without it KDE keeps the panel out of every screen recording.

**From your phone.** Switch on **Phone** in Spor settings (or `spor start --phone`), then pair once: `spor phone` (or the **Show the pairing code** button in settings) shows a QR code. Scan it with the phone's camera, then add the page to the home screen. The phone can then:

- give a task: hold the blue button and talk, or type it (a second tap mode: tap, talk, tap);
- see what Spor is doing, what it said, and the screen, live;
- answer Spor's questions (Cancel / Do it), with a buzz when one comes;
- stop the running task, and undo the last one;
- lock the computer, keep it awake, and unlock it with a PIN: the **PC** button at the top.

**Unlock from the phone** is off until you set a PIN on the computer: `spor phone --unlock-pin` (6 to 12
digits). Then the phone's **PC** button unlocks a locked screen with that PIN, through the system's own unlock
(`loginctl unlock-session`, which KDE's and GNOME's lock screens obey). The phone needs both its pairing key and the
PIN; five wrong PINs switch unlock off until you set a new PIN; the PIN is kept only as a salted hash; after an
unlock Spor says "Unlocked from your phone." on the computer. It works only while you are logged in (a locked
screen), never after a log-out or a restart, because Spor is not running then. Switch it off with
`spor phone --no-unlock`.

The phone talks straight to this computer over your own Wi-Fi; nothing goes through the internet and there is no account. The page is served over HTTPS with a certificate made on this computer, so the phone warns once that the connection is not private: choose Advanced and continue (`spor phone` prints the certificate's fingerprint). Every request must carry the secret key from the QR code; after 8 wrong keys an address is shut out for 10 minutes, and only addresses of the local network (and Tailscale's 100.64.0.0/10) are served. `spor phone --new` makes a new code and unpairs every phone. Windows hidden from the model are painted over on the phone's picture too; `--phone-no-screen` (or the switch in settings) keeps the screen off the phone. The page uses the port 8765; if a firewall is on, allow it from your network once, for example with ufw: `sudo ufw allow from 192.168.0.0/16 to any port 8765 proto tcp`. Talking from the phone needs the speech model on the computer (as for the microphone); without it, use the phone keyboard's own microphone key.

<a id="the-android-app"></a>**The Android app.** Instead of the page you can use an app (Android 10 or newer). It talks, answers, shows the screen, types, stops, pauses and undoes like the page, and it remembers this computer's certificate, so there is no browser warning. Lock, unlock, keep awake and "What changed" are only on the page. It has been tested only on an emulator with Android 16, against the real phone server with a made-up session behind it: no real task was started from the app, and no older Android, real phone, real speech or real Wi-Fi was tried. The automated test there runs the debug build; the release build was paired, watched and asked by a script, with a picture of the code as the emulator's camera. No real camera has read a code yet.

There is no download yet: build it (`android/README.md`). Then copy `android/app/build/outputs/apk/release/app-release.apk` to the phone, open it there, and allow the installation when Android asks. Or, with USB debugging on in the phone's developer options and the phone connected by cable: `~/Android/Sdk/platform-tools/adb install -r` and the path of that file (`adb` is in the `platform-tools` folder of the Android SDK).

To pair, press **Show the pairing code** in Spor settings, under Phone (or run `spor phone` in a terminal). In the app press **Scan the code** and point the camera at it. That is all: the code holds the computer's address, the key and the fingerprint of its certificate. The app sends the key only to a computer that shows that certificate. If it shows another one, the app says so and sends nothing. That happens after the computer's address has changed, because a running Spor still shows its old certificate: restart Spor, then scan again. A new code (`spor phone --new`) is scanned in the same way.

Without a camera, paste the link that `spor phone` prints under the code into **Server address**: it fills both fields. The link is a key, so do not send it through a chat. The app then shows the certificate's fingerprint; trust it only if the terminal shows the same one.

One recording can last 80 seconds; then it is sent by itself. Leaving the app while you talk throws the recording away.

The app is signed with the key of the computer that built it (`~/.android/debug.keystore`): keep that file, because without it an installed app cannot be updated, only removed and paired again.

**Your own Chrome.** After a yes, "open Chrome and go to ..." opens a new tab in the window you used last, "... in my current tab" uses the tab that is open, and "... with my profile NAME" opens that profile. Your other browser windows stay hidden from the model, and so does the page that is open, unless the task is about it ("reply to this post", "... in my current tab") or names it. The names of your open tabs can be seen. Spor can read, click and type there if accessibility was switched on for your desktop when Chrome started. Switch it on once, then restart Chrome:

```bash
gsettings set org.gnome.desktop.interface toolkit-accessibility true     # on KDE too; "spor doctor" says whether it is on
```

Without it Spor cannot read your Chrome. It then switches accessibility on, closes Chrome and starts it again with your tabs; `SPOR_FIX_BROWSER=off` prevents that. If that does not work, Spor only opens pages there and never types or clicks blindly.

**Flatpak.** Programs and browsers from Flathub work too. When Chrome or Firefox is installed only as a Flatpak, Spor starts that one. The first start of Spor's own Firefox profile shows Mozilla's terms, which you accept yourself.

```bash
spor log            # recent tasks; add a session name for every step and why it was allowed
spor rewind         # snapshots; add a session name to see and undo its changes
```

### Typing in the island, and Undo

You can type instead of talking in the same session. Point at the island and press **⌨** (it shows next to the
gear), or right-click the island: **Type a task…**. A text bar opens under the top row; type the task and press
Enter, or Esc to close it. What you type works like what you say: a new task when nothing runs, and a change of the
running task while one runs (the task holds still while the bar is open). The island takes the keyboard only while
the bar is open; after that your typing goes to the app below again. If nobody types for a minute, the bar closes
by itself.

Typed words never answer a question. When Spor asks, the bar closes, and only Do it, Cancel, their keys, a
spoken yes or no, or the phone answer it. Typing "no" or other words still counts as no.

After a task that changed files, the island shows **Undo** (also in the right-click menu: **Undo last task**). It
does the same as saying "undo that": the files go back as they were before the task. The phone has its own Undo
button.

`spor start --typed` still works: you type tasks in the terminal and the microphone stays off.

### Without a model: local commands and show numbers

The welcome window has **Skip for now (local commands only)** next to the cloud and local models (in settings:
Model, Brain, *None yet*; on the command line `--model none`). Then nothing is sent anywhere, and these work at
once, with no model and no key:

- quick commands: "scroll down", "next tab", "go back", "click Sign in", "press Enter", "go to wikipedia.org";
- windows: "switch to Calibre", "go back to the previous window", "minimize Chrome", "put this window on the left", "move this window to the other
  screen" (the last two only on KDE);
- browser tabs, from any program: "open a new tab in Firefox", "switch to the Amazon tab", "go to tab 3", "open an incognito window",
  "open a new tab and go to wikipedia.org", "google cheap flights to Rome". With a terminal or the file manager in front, "open a new tab"
  means a tab there; "a new browser tab" always means the browser;
- **show numbers**: every control of the window in front gets a small numbered tag. Then "click 4", "double click
  2", "right click 7" or "type into 3 Dear Sam" acts on that control. "hide numbers" takes the tags away. The
  numbers come from the accessibility tree, or from the words read in the picture when a program tells nothing. If
  the screen changed so much that a number cannot be found again, Spor says so and asks you to show the
  numbers again; it never guesses;
- a circle around a named control: "show me the Save button", "where is the Search field".

A numbered click is an ordinary step: the safety gate judges it, and "click 5" on a Send button still asks first.
"click 3" is a number only while numbers are shown; otherwise it is the button named 3, as on a calculator. Show
numbers works with a model too. Anything else says that it needs a model, and where to add one.

### Dry run

`spor start --dry-run` (or `spor run "..." --backend desktop --dry-run`, or `spor mcp --dry-run`) lets
the model plan on your real screen and shows each step: a ring and a label where it would click or type, and the
step on the island. No click, key, typed text, program start or file change reaches the computer. Steps are not
asked about; the plan notes the ones it would have asked you about. (A question whether the model may see a window
you hide, or which browser to use, can still come: the model plans from what it sees.) Each planned step is written
to the session log, and `spor run` prints the list at the end. The screen does not change in a dry run, so a plan of many steps is the
model's guess about what comes next; it stops after 15 steps.

### In the background

`spor run "..." --background` (and `spor mcp --background`) does the task in a desktop of its own: a second
KWin with no screen, 1280×800, with its own input, screen share and accessibility bus. Your pointer, keyboard and
windows stay yours while it works. On your screen there is only the island, with a small live picture of the
background desktop (a new one every second; click it to make it bigger), Stop, and the questions. A question says
that it is about the background desktop and waits for your click, as always.

The programs it opens there get your real home folder, so they work on your real files, and the folders you protect
get their snapshot before the task as always. The browser there uses a profile of its own
(`~/.local/share/spor/background-browser`), so it has none of your logins; your own browser stays on your desktop.

Tested on 20 December 2026 in the walled test desktop (`tests/background_live.py`): a task clicked a button and typed
into a page in the background desktop, the window on the visible desktop got nothing, the pointer did not move, and
the island showed up on the visible desktop with the live picture. The question on the island is tested offline only
(`tests/test_fast_paths.py`), and `mcp --background` has not run live. `--background` is only for `run` and `mcp`:
one program can read one accessibility bus, and a voice session also needs your own desktop.

### Coding agents (MCP)

`spor mcp` serves Spor over MCP (JSON-RPC on standard input and output) to coding agents such as Claude
Code, Cursor, Codex and Kiro. `spor mcp --print-config` prints the lines to paste into each of them;
[SKILL.md](../SKILL.md) has the details. The tools:

| Tool | What it does |
|---|---|
| `observe_screen` | the window titles and the window in front as elements with ids, and (if asked) its masked picture |
| `run_task` | a whole task in plain words; returns when it ends or after `wait_seconds` |
| `task_status` | idle, running, `awaiting_confirmation` with the question, or the last result |
| `stop_task` | the Stop button |
| `execute_action` | one step, judged by the safety gate; an undo point first if it may change something |
| `list_snapshots`, `rewind_task` | undo points, and undo (the user is asked first) |

The client is never the user. Every risky step waits for your yes on the island (or the phone), and no tool, no
text a client sends and no key it presses can give that yes. While a question waits or a task runs, the client's
own steps and undo are refused. A client's own step counts as something you did not ask for, so a risky one always
becomes a question. Only one Spor runs at a time: quit the app before a client uses `spor mcp`.

It works with your saved settings: the model, the browser, hidden windows, the mouse speed and the grounding.
[SKILL.md](../SKILL.md#options) has the options that change them, and how long a yes to your own browser lasts.

### Fewer model calls: the change gate and the direct way

**The change gate.** After each step Spor waits until the screen is still before it looks again. When the screen
still moves at the end of the usual wait (a spinner, a progress bar, "Loading…", "Please wait"), it keeps waiting, up
to 2.5 s more, until the elements and the picture hold still. When the model asks to wait and nothing changed in that
time, Spor waits once more by itself before it asks the model again.

**The direct way.** Some requests are exact enough for Spor's own tools, with no model and no clicks:

- files: "move report.pdf to Documents", "copy ~/a.txt to ~/Desktop", "rename notes.txt to old-notes.txt", "make a
  folder called Receipts in Documents", "delete old.log" (to the trash). The file must be found once, and only once;
- reading a folder in your home folder: "list the files in Downloads", "how many files are in Pictures", "how big is
  video.mp4";
- the clipboard: "make the clipboard upper case", "trim the clipboard", "remove the line breaks from the clipboard"
  (needs `wl-clipboard` or `xclip`);
- a spreadsheet in front: "set B3 to 42", "put Total in cell A10";
- a field by its label: "type Sam into the Name field", "fill the Email field with sam@example.org".

Each one is an ordinary step: the safety gate judges it, and a file change gets the task's snapshot, so "undo that"
works. Anything that does not match exactly, in English, goes to the model as before ("set A1 to bold" does too).

Measured with `bench/fast_paths.py` and scripted models (`eval/results/bench-fast-paths.md`): on a page that loads for
1.5 to 3 s, 12 runs took 36 model calls instead of 51 and 3,144 screen tokens instead of 4,797; the median run took
3.4 s instead of 3.2 s, because the scripted model answers at once and the gate waits instead. Ten requests of the
kinds above took no model call instead of 27 (the fewest a model could need: one action, then done).

### Finding things by look

Settings, Models, **Finding things by look** (`--grounding`) says what may point at a thing that has no name, such as
a gear icon:

| | What it does |
|---|---|
| `auto` (default) | the small model on this computer if it is installed (`spor eyes --find`, 3.4 GB through Ollama), else the cloud model, if it sees pictures |
| `local` | never sends a picture to a cloud model only to point at something |
| `verify` | `local`, and before a click by position that names what it aims at, the small model looks for that thing too. A click more than 40 px (or 5% of the screen width) away from it is not made, and the model is told why |

Without `spor eyes --find` there is nothing on this computer to point or check with: `local` then points at
nothing by look, and `verify` lets the model's clicks through as before.

### When the screen moves while the model thinks

Seconds pass between the picture the model decides from and the click. Spor looks again right before it presses:

- **A listed button** is asked for again: where is it now, what does it say? If it moved, the click goes along. If it is gone or says something else, nothing is clicked and the model is told why. On a web page Spor also asks the browser what is at that point, and looks whether the button's words are drawn there, because Chrome can name old places. If one of the two disagrees, the button is pressed through the browser instead of with the mouse. If something new came in front of it, nothing is pressed and the model looks again.
- **A place in the picture** has nobody to ask, so the picture itself is the witness. While the model thinks, Spor keeps small gray copies of what the screen shows. They stay in this computer's memory: every look starts anew, after 90 seconds without a click they go, and nothing is left when the task is over. It follows the thing through them, checks in full size that it is the same one and not one of ten equal buttons, and clicks where it is now.
- **Something that keeps moving** is followed live, and the click goes to where it will be when the button is pressed. How far ahead that is, Spor measures by itself from its ordinary clicks: the time until the picture changes under the pointer. What it saw turn at a wall, or go around in a circle, it expects to do that again.

If it is not sure, it does not click. The model gets the reason ("several places look the same", "it looks different now") and looks again. The pictures are not compared for clicks inside a game and for clicks you ask for directly ("click 3"): the first would never stand still, the second come at once.

Tests registered in advance, on a page of moving buttons:

| Same model, same page | clicks go where the model pointed | with Spor's aiming |
|---|---|---|
| DeepSeek V4.1 Flash, still pictures | 4 of 48 | **48 of 48** |
| Gemini Live, watches video | 0 of 24 | **23 of 24** |

On 33 real websites that changed between two looks, none of its 607 clicks landed on something else; without the check it was 690 of 1,098. Every test (the failed ones too) and the limits: [docs/research/click-check.md](research/click-check.md). To try it yourself, or another agent: open [`bench/moving_test.html`](../bench/moving_test.html) in a browser and tell the agent the sentence on that page. It counts the hits by itself.

### Live mode: the model watches the screen as video

`spor start --model live` keeps a Gemini Live session open while a task runs and streams the window in front into it, one frame a second (the most Gemini Live takes), so the model also sees what happens between its steps. Every action still goes through the same questions, hidden windows and undo. Hidden windows are painted over in the video too, and the stream stops when the task ends. The sound of your voice does not go into this session.

First measurement (20 December 2026, hard tasks 1, 4 and 5 in the walled test desktop, `gemini-live-1`): **3 of 3** done right, 1 to 3 seconds per step. The same model got 2 of 3 on tasks 1 to 3 in an earlier run. These are tasks we had seen before, so this is a first look, not a score.

What it costs: Gemini bills the whole session memory again on every turn. Spor keeps only the last ~24,000 tokens (`SPOR_LIVE_KEEP`). Measured: **46,000 to 233,000 input tokens per task** (mostly the screen's text, a few thousand for the video), about 13,000 per step. At Google's paid rate for `gemini-live-1` ($0.75 per million text tokens in, $1.00 for video) that is roughly **$0.03 to $0.18 per task**. A free Gemini key ran all of these.

### Timers, reminders and "tell me when ..."

| Say or type | What happens |
|---|---|
| "set a timer for ten minutes", "a pasta timer for 12 minutes" | counts down on the island, rings, says its name |
| "how much time is left", "add five minutes to the timer", "cancel the timer", "snooze" | |
| "remind me at five to call the bank", "wake me at seven" | told by voice, on the island and as a notification; "every weekday at eight ..." comes again |
| "at six, close my browser", "every Monday at nine open the report" | the task starts by itself then; its risky steps ask as always |
| "tell me when the download is done" | watches your Downloads folder |
| "tell me when it says finished", "tell me when this changes" | reads the window in front from now on, also behind other windows; leave it open (Wayland) |
| "tell me when the command is done" | watches the program that runs in the terminal in front |
| "what timers do I have?" | the list |

No model is needed and nothing leaves your computer. Spor has to be running: what came due while it was closed, it tells you at the next start.

### Talking to it

Spor says "On it" as soon as it has your task. If a task takes longer, it says "Still working" and the step it is on, after about 20 s and again after about 55 s, unless it is waiting for your answer. If a free model is full, it says that it is waiting. Longer answers are spoken sentence by sentence: the first sentence plays while the next one is being made. Time from answer to first sound, measured with `bench/tts_first_sound.py` (CPU busy with another test): 5.4 s → 1.2 s for a 130-character answer, 2.9 s → 0.6 s for 110 characters, 1.1 s → 0.7 s for 46. Choose the voice and speed with `--voice` (af_heart, af_bella, af_nicole, am_michael, am_fenrir, am_puck, bf_emma, bm_george) and `--voice-speed 0.7-1.5`, or in settings.

Listening runs on this computer. Nothing you say leaves it as sound, unless you choose a [model server](#hosted-speech) for it; the words of a task go to the model you chose. The speech models are NVIDIA's
Parakeet TDT, in two sizes (settings: Models, *Listening*, or `--stt`); the first start downloads the one you use.

| | **Quick** (default) | **Exact** (`--stt exact`) | Whisper base.en (used until 22 December 2026) |
|---|---|---|---|
| words wrong: 400 recordings of people reading English (LibriSpeech, test-clean) | 2.4% | 1.9% | 4.9% |
| words wrong: 240 recordings of South Asian English, 28 speakers (Common Voice) | 9.0% | 5.8% | 19.7% |
| 36 spoken commands heard exactly (synthetic voices, half of them with noise) | 29 | 32 | 31 |
| time for one of those commands | 0.12 s | 0.27 s | 0.81 s |
| download, memory | 131 MB, 0.45 GB | 646 MB, 1.5 GB | 145 MB, 0.35 GB |

Measured on a Ryzen 5 3600 without a graphics card, 4 threads; the commands with `bench/stt_compare.py`. A microphone across the room does worse than
these recordings.

**Its name.** Say "Hey Spor". It is looked for in the sound itself, not only in the words that were written down. Say it alone and wait, or say
it with the task in one breath; both work. In 36 calls by six synthetic voices it was heard 36 times, also with some noise (20 dB below the voice),
and 29 times with loud noise (10 dB below). In 444 recordings of other sentences, many chosen to sound like it ("Hey, spread the word", "Hey, sports
fans"), it was heard 3 times by mistake. When you type, "Spor, ..." is enough. This was measured on 26 December 2026 with the "quick" model, and so
were the calls over a TV below; the other numbers in this chapter are from 22 December 2026, when the program had another name.

**With a key instead of the name** (KDE). Press Meta+Shift+Space, speak when the island says so, and press it again. Meta+Shift+Esc throws away what you said. With *Listen for the name* off (settings: Voice, or `--talk-key-only`) the microphone is open only between the two presses. One recording lasts 90 seconds at most.

**How soon.** The words of a plain command ("scroll down") are ready 0.33 s after you stop speaking, those of a whole task after 0.67 s (median of 36 and 20
synthetic sentences, `bench/voice_turns.py`). With a thinking pause of half a second to a second in the middle, 3 of 24 sentences were cut in two; without one, 1 of 20. Spor waits longer when the words so far cannot be the end ("send the report to ..."), so you can think in the middle of a sentence.

**"Stop"** acts while you are still speaking. Because of that a sentence such as "Hey Spor, stock prices ..." must not be cut off after its first sound: in
440 recorded sentences of real people behind a spoken "Spor", read again every 0.2 s while they were being said (4,731 readings), none was taken for a stop.

**A TV or guests.** Talk that is not for Spor holds a running task only until Spor knows better, 4 s at most. After two remarks in a row, or
one that does not end, the room counts as noisy for two minutes: then only sentences with its name count, a "yes" needs the name too, and nothing the
room says is sent anywhere or written down. With a voice from the loudspeaker 6 to 12 dB quieter than the person, it noticed 31 of 32 calls and understood
22 of them exactly, about 0.5 s after they were said. As loud as the person, it noticed 9 of 16 and understood 1 (`bench/voice_tv.py`, all voices
synthetic). To notice them it listens less strictly in a noisy room: there "Hey, spread the word" can call it too.

**The speech models are other people's work.** [Parakeet TDT](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) by NVIDIA (the small one together with
Suno.ai), CC-BY-4.0, in the ONNX form made by OpenVoiceOS and istupakov. [Silero VAD](https://github.com/snakers4/silero-vad), MIT, finds where speech begins and ends.

**Talking over it.** Without echo cancellation the microphone is muted while Spor speaks (otherwise it would hear
itself): say "stop" after it finishes, or press Stop. With PipeWire, echo cancellation keeps the microphone
open (`--echo-cancel`; settings: Voice, *Talk over Spor*). `auto` uses an echo-cancel pair that PipeWire already
has, `load` switches PipeWire's WebRTC canceller on for this session and off again when Spor ends, and `off`
mutes. `spor doctor` says which one you have. Spor then plays its voice into the canceller and listens to the
cleaned microphone. Words said over its voice make it go quiet (0.2 to 0.6 s after "No, the other one" ended, median,
in the measurement below), and "stop" acts on its first words, before the sentence is over. To tell you from what is left of its own voice, a person over it must be 2.5 times as loud as the
loudest part of that rest in the first half second of the answer, and its own words coming back are taken out of what
was heard.

Measured with `bench/fast_paths.py` on 21 December 2026 (`eval/results/bench-fast-paths.md`): synthetic voices (three
Kokoro voices) speak 2 s into Spor's own 7.8 s answer while a task runs, and that answer is mixed in, turned down,
as the echo a canceller leaves.

| | "Stop." heard over its voice | task stopped after the word ends (median) | "No, the other one" taken as a correction | stops or cut-offs from its echo alone |
|---|---|---|---|---|
| muted (before) | 0 of 3 | not heard: wait about 5 s for it to finish, then say it again | 0 of 3 | - |
| echo cancellation, no echo left | 3 of 3 | 0.99 s | 3 of 3 | 0 of 3 |
| echo cancellation, -30 dB left | 3 of 3 | 0.84 s | 3 of 3 | 0 of 3 |
| echo cancellation, -20 dB left | 3 of 3 | 0.83 s | 3 of 3 | 0 of 3 |

This measures Spor's side only. How well PipeWire's canceller works with a real microphone and speakers in a
room is not measured yet.

### A bigger model in the cloud (optional)

The local model is the default and nothing leaves your computer. If you have a DeepSeek API key, you can use their model instead:

```bash
.venv/bin/spor key                                        # asks for the key, does not show it
.venv/bin/spor start --mode drive --model deepseek        # deepseek-flash, sees the screen
.venv/bin/spor start --mode drive --model deepseek-pro    # deepseek-v4-pro, gets the text only, no pictures
```

With every step Spor then sends DeepSeek your task, the text and picture of the window in front, and the names of the files in the protected folders. Blackout rules and hidden password fields apply as usual, and your voice is still turned into text locally, unless you chose a [model server](#hosted-speech) for that. It never switches to the cloud by itself. The key is stored in `~/.config/spor/deepseek-key`, readable only by you. The results above are for the local model. One cloud model has been tried on the same 40 tasks, `deepseek-v4.1-flash-1214-free` through a reseller and without pictures: 35 of 40, median 53 s per task ([details](../eval/RESULTS.md)). DeepSeek's own API has not been tested.

If your key comes from another service with an OpenAI-style API, name its address and the model as that service writes it:

```bash
.venv/bin/spor key --api-url https://api.example.com/v1 --api-model deepseek-v4.1-flash
.venv/bin/spor start --mode drive --model deepseek
```

The key then goes only to that address. Pictures are not sent unless you add `--pictures`, because many such services do not accept them. The operator of the service can read everything Spor sends. `spor key --delete` removes the key and the address.

More than one service can be saved. Each has its own key, which goes only to its own address. When the one in use refuses for good (no balance, key refused, too many requests, not reachable), Spor says so and goes on with the next one:

```bash
.venv/bin/spor key --name numes --api-url https://api.numes.ai/api/v1 --api-model deepseek/deepseek-v4.1-flash:free
.venv/bin/spor key --list                                 # the order they are tried in
.venv/bin/spor start --model deepseek --service numes     # start with numes, the others after it
.venv/bin/spor key --name numes --delete
```

A request the service rejects as malformed is not passed on to the next one. Benchmark runs (`SPOR_SERVICE=numes`) stay on the one service they name.

#### Other model services: Claude, Gemini, OpenAI, OpenRouter and more

Pick a service, paste its key, pick a model from the list the service itself sends:

```bash
.venv/bin/spor key --providers                            # the services Spor knows
.venv/bin/spor key --provider gemini                      # asks for the key, lists Gemini's models, you pick one
.venv/bin/spor key --provider anthropic                   # Claude; press Enter at the key to use your sign-in
.venv/bin/spor key --provider ollama --api-model qwen3    # a model server on this computer, no key
.venv/bin/spor start --model cloud --service gemini       # start with it; the other saved services stay as fallbacks
.venv/bin/spor add-service                                # the same in a window (also in Spor settings)
```

Known services: Anthropic (Claude), OpenAI, Google Gemini, OpenRouter, Groq, Mistral, DeepSeek, xAI, Together, Fireworks, Ollama and LM Studio on this computer, your ChatGPT plan, runcomputer.id, numes.ai, freepi.ai, and any other address with an OpenAI-style API. Of these only runcomputer.id, numes.ai and the ChatGPT plan have run real tasks; the others are tested against stand-in servers only, and the app marks them "not tried yet". Whether pictures are sent is guessed from the model's name and can be switched.

- **Claude** goes through Anthropic's own Python SDK (`pip install anthropic`), not an OpenAI-style address. Sign in once with `ant auth login`, or set `ANTHROPIC_API_KEY`, or paste a key. Claude Opus 5.5 and Sonnet 5.5 run with Anthropic's server-side fallback switched on: a step one model declines can be answered by another Claude model. Each step asks for effort "low" to keep steps quick. Anthropic does not let other programs use a Claude Pro or Max sign-in. With such a plan it works the other way round: Claude Code uses Spor as its hands, see [Coding agents](#coding-agents-mcp).
- **Gemini** goes through Google's OpenAI-style address (`https://generativelanguage.googleapis.com/v1beta/openai`). Spor sends `reasoning_effort` ("none" for 2.5 models, "low" for Gemini 3 and 4, which always think) and does not use JSON mode there, because Google's page does not document it; replies are checked against the schema instead.
- **ChatGPT** goes through your own Codex CLI: sign in once with `codex login`, then `spor key --provider chatgpt`. Spor never reads the sign-in, and Codex may only answer with text: its shell, browser and plugins are switched off.

**Another model while Spor runs.** Say or type "use the Qwen model", "switch to ChatGPT" or "which models are there?" between two tasks. The choice is kept.

#### Your own model server

A server with an OpenAI-style API on another computer of yours works over Tailscale, also with plain `http://`. Any other address must start with `https://`.

```bash
.venv/bin/spor key --name myserver --api-url http://myserver:8000/v1 --api-model MODEL     # add --pictures if the model sees them
.venv/bin/spor speech --service myserver      # optional: a speech-to-text model there writes down what you say; --off: this computer again
.venv/bin/spor start --mode drive --model cloud --service myserver
```

| What | Goes to |
|---|---|
| With *Listen for the name*: the name, and a short "stop", "yes", "no", "pause" or "continue" | this computer only |
| What you say after the name | the service you chose for listening |
| What you say with the key or into the phone | the service you chose for listening. With *Listen for the name* off that is every word, also "stop" and "yes" |
| The names of the open programs, so that they are spelled right | the service that listens, if it is your own server |
| What Spor says aloud | the service you chose for speaking |
| The task, text and picture of the window in front | the model you picked |

When your server does not answer, or Tailscale is off, Spor says so. It never moves on from your own server to an outside service; the other way round it does.

<a id="hosted-speech"></a>**Listening and speaking on a server.** In Settings, Models, both can use a model of a saved service, for example Parakeet and Kokoro on
[oMLX](https://github.com/jundot/omlx) on a Mac. The list shows the models the service calls speech models; *Type a name…* takes any other.
Then nothing for speech runs on this computer or is downloaded to it:

- **You talk with Meta+Shift+Space or your phone.** Hearing "Hey Spor" and a spoken "stop" at any moment needs a small model that listens all the time.
  *Listen for the name* (settings: Voice) switches it on, on this computer (131 MB once). The words after the name are still written down by the service, and if
  it does not answer within 5 s, the words heard here are used. To stop without it: the Stop button, Meta+Shift+Esc, the phone, or the mouse.
- **If you talk again before the service has read your first words**, only the newer ones count. A "stop" in the first ones still works.
- **When the service cannot listen**, Spor says why and does nothing. It waits 25 s at most, because a server may have to load the model first.
- **When the service cannot speak**, Spor writes the answer on the island and says nothing. It asks again after a minute. One sentence may take 10 s.
- **The installer's answer "on a model server"** leaves both without a model until you choose one: Spor then neither listens nor speaks, and says so.

The service must be a saved one with an OpenAI-style API (`/v1/audio/transcriptions`, `/v1/audio/speech`), and it is saved with a chat model.
Claude and the ChatGPT plan cannot do it. This was tested with a stand-in for oMLX, not yet with a real server, and the limits in seconds are guesses until one is timed.

#### A demo

Five tasks in a folder of their own, `~/Spor-demo`:

```bash
scripts/contained.sh -- dbus-run-session -- .venv/bin/python demo/live.py --private    # in an invisible session, nothing on your screen moves
.venv/bin/python demo/live.py              # on your own desktop; your open windows are hidden from the model
```

## How it works

```
microphone ─ speech ──┐                       ┌─ screen: portal video, only the front window
                      ├─ agent loop ─ model ──┤  elements: accessibility tree (names, positions)
typed line ───────────┘      │                └─ windows, mouse: KWin script
                             │
        safety gate ─ you said it? screen said it? can it be undone? ─ ask / block / do
                             │
        mouse and keyboard (portal) ─ wait until the screen is still ─ check the result
```

For common jobs the model names the goal of a step ("move these files there", "replace this text", "choose Large in this list") and Spor does the clicks and keys, then checks the result. For everything else it picks elements by number from the accessibility tree and points at the picture only when something has no name. A small local model does that well (19 of 20 in `docs/research/m0/RESULTS.md`), and it keeps one step at about 3 seconds.

| File | Job |
|---|---|
| `spor/agent.py` | the loop: look, decide, gate, act, wait, check |
| `spor/hands.py`, `spor/textedit.py` | the named actions: files, text, forms |
| `spor/strokes.py` | drawing with the mouse in a program |
| `spor/safety.py` | the gate and the record of what you really said |
| `spor/brain.py`, `spor/cloud.py` | the local model and its prompts, the optional cloud model (DeepSeek or a compatible service) |
| `spor/donecheck.py`, `spor/rewind.py` | proof at the end, undo |
| `spor/aim.py`, `spor/follow.py`, `spor/lead.py` | right before a click: is the thing still there, where did it go, where will it be |
| `spor/speech.py`, `spor/voice.py` | from sound to words, and the voice |
| `spor/talk_key.py`, `spor/remote_speech.py` | talking with a key; listening and speaking with a model of a service |
| `spor/switch.py`, `spor/codex_plan.py` | another model while Spor runs, the ChatGPT plan |
| `spor/later.py` | timers, reminders and "tell me when ..." |
| `spor/backends/wayland.py`, `spor/a11y_linux.py` | eyes and hands on Wayland |
| `spor/backends/polled.py` | the pictures of the screen where it does not say when it changes (X11) |
| `spor/session.py`, `spor/voice.py`, `spor/overlay.py` | voice, interruptions, the panel |
| `spor/phone.py`, `spor/phone_page.html` | the phone link: pairing, HTTPS server, the phone page |
| `android/` | the Android app for the phone link |
| `scripts/wayland_sandbox.sh` | a private, invisible KDE session for tests |
| `scripts/contained.sh` | the wall around it: no drives, no home folder, no system bus |

## Tests

```bash
.venv/bin/python -m pytest -q tests                  # every offline test (about 2,000; nothing on your screen moves)
.venv/bin/python eval/freeze.py check 4              # what changed since the last evaluation (its code is in eval/frozen-4-code.tar.gz)

# the desktop tests start only behind the wall (needs bubblewrap)
W="scripts/contained.sh -- .venv/bin/python"
$W tests/wayland_backend.py            # real apps in a private KDE session
$W tests/blackout.py                   # what the model must never see
$W tests/moving_page.py                # a page that moves before the click, a message that comes in front of a button, a screen share that ends
$W bench/moving_targets.py firefox     # buttons that keep moving: how many clicks hit (also: chrome)
$W tests/later_live.py                 # "tell me when it says ..." with a window behind another one
$W tests/changes_window.py             # what changed after a task, line by line, and putting one file back
$W tests/rewind_user.py                # undo while you save files of your own at the same time
$W tests/everyday_desktop.py           # the everyday requests that need no model
$W tests/app_start.py                  # starting, a second start, quitting
$W tests/guide_ring.py                 # guide mode points and never clicks
$W tests/move_files.py                 # moving, copying and trashing files for real
$W tests/hands.py                      # renaming, editing text, web forms, drop-downs
$W tests/rewind_random.py 100          # 100 random edit sessions, all undone
$W tests/own_chrome.py                 # your own open Chrome, its tabs and profiles
$W tests/drawing.py                    # arrows, circles and notes sit where they should
$W tests/canvas_strokes.py             # a stick man drawn in a small paint program, stopping in the middle of a stroke, the hand on the mouse
# the phone: headless Chrome plays a phone (spoken task, question, undo, stop); needs --see for node and the voice models
scripts/contained.sh --see NODE_DIR --see ~/.cache/huggingface -- .venv/bin/python tests/phone_demo.py [shots_dir]
# the windows (welcome, settings, add a service, phone pairing), clicked through the accessibility tree
scripts/contained.sh -- .venv/bin/python tests/ui_flow.py
$W tests/sight.py                      # words read from the picture where a program tells nothing
$W tests/suggestions.py                # forms whose browser offers earlier entries over the next field
$W tests/panes.py                      # settings scrolled out of sight in KDE programs (needs designer6)
$W tests/layouts.py                    # German, French, Russian and American keyboards
$W tests/voice_session.py              # spoken task, interruption, stop, undo (add --see for the voice models and node)
$W tests/record_demo.py                # the demo recorder: picture, captions, inset, and the agent's own view stays fresh
$W tests/island_typing.py              # the island's text bar and Undo button
$W tests/tray.py                       # the tray icon: its menu, and settings that open and close from it
$W tests/numbers_live.py               # show numbers, click N, type into N and a dry run on a real window, no model
$W tests/mcp_live.py                   # the MCP server on a real window: a client cannot answer the island's question
$W tests/background_live.py            # --background: the task works in its own desktop, your pointer and window stay untouched
```

These need more than the wall, or start it themselves; the first lines of each file say how to run it: `tests/flatpaks.py`, `tests/mixed_scale.py` (two monitors),
`tests/qt_dialogs.py`, `tests/talk_key_desktop.py`, `tests/hosted_desktop.py`, `tests/speech_windows.py`, `tests/voice_recorder.py`, `tests/voice_own_server.py`, and with a real model `tests/own_server_live.py` and `tests/chatgpt_live.py`.

The Android app has its own tests, against the real phone server with a fake session: see `android/README.md`.

The MCP server, show numbers, dry runs, the island's text bar and the mouse speed also have offline tests:
`.venv/bin/python -m pytest tests/test_mcp.py tests/test_local_tools.py`. Talking over Spor, the change gate, the
direct way, grounding and the background desktop's parts: `tests/test_fast_paths.py`. The check right before a click: `tests/test_aim.py`,
`tests/test_lead.py` and `tests/test_polled.py`. Timers: `tests/test_later.py`. Their before and after numbers:
`.venv/bin/python bench/fast_paths.py`, and the capture cost behind the wall with
`scripts/contained.sh -- .venv/bin/python bench/fast_paths.py --desktop --no-voice`. Both write
`eval/results/bench-fast-paths.md`.

Do not run the test desktop in any other way. A separate home folder is not enough: KDE's file manager shows the trash of every mounted drive, and on 16 December 2026 a test run restored three of the developer's own deleted files from it.

## Limits

- Spor is for Linux and was tested on few computers, all with KDE Plasma 6. GNOME and other compositors are not supported.
- It knows file manager, text editor, browser and LibreOffice best. Other programs work as far as their accessibility tree tells what is on the screen; the rest is read from the picture, as words.
- A model that gets no pictures (the text-only cloud models) cannot judge photos or drawings.
- Moving the mouse pauses it, and on KDE Wayland typing does, too. On X11 only the mouse counts. If another window comes to the front, it stops and looks again before it types.
- Without echo cancellation it does not hear you while it is speaking. With PipeWire's echo cancellation (`--echo-cancel`) you can talk over it, but that was measured with synthetic sound only. The Stop button, the shortcut and the mouse always work.
- Undo covers files in the protected folders. It cannot take back a sent form.
- The guard lowers the risk of planted instructions; it does not remove it. Do not point an agent at accounts you cannot afford to lose.
- A 4-billion-parameter model makes mistakes that a larger one would not.

MIT license. The idea of a fast voice agent for the desktop was made popular by OpenAI's Skydive for macOS. Spor is an independent project, written from public descriptions only, and shares no code with it.
