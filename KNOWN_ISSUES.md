# Known issues

What Spor cannot do yet, or does wrong in cases we know of. Updated on 23 December 2026. What was fixed is in [CHANGELOG.md](CHANGELOG.md).
Every number of tests and seconds comes from one computer (KDE Plasma 6.7 on Wayland, one monitor at 100%), unless it says something else.

## Safety

- **Window titles.** The titles of all open windows that are not blacked out go to the model, not only the window in front.
- **What the question before an order shows.** The total, if the page says "Total" with an amount next to it, the filled-in fields, the chosen
  options and the ticked boxes of that form. A product that only stands beside the form is not in it.
- **"Confirm" with a saved card.** A plain "Confirm" or "Continue" is asked about when the page shows a masked card number and a price, or when
  Spor typed something on an earlier page of the same form. If the page shows neither, it is not asked about.
- **A plain "yes" of somebody else** in a quiet room still answers an open question. In a noisy room (a TV, other people talking) only
  "Hey Spor, yes" counts. "Stop" and "cancel" count from anybody.
- **Private text packed into a web address** is recognised as plain text, with percent signs and as Base64. Encrypted or split into pieces it is not.
- **Your main folders cannot be emptied by a terminal command**, at any access level, even if you ask for it. The file actions can: they use the trash. Spor reads the command for this, not its effect: 249 spellings are tested, but a script it did not write can still do it.
- **Questions about trash and sending** still go to you when only the wording was missed ("the folder can go"). That is safe, and one question more
  than needed.
- **What a paste contains** is known with `wl-clipboard` or `xclip` only. Without them, pasting into a page asks.
- **Your own browser.** After a yes, the model can read the open page and the names of the tabs in that window. Orders hidden in a page then meet
  an agent that is logged in as you. The safety questions are the same as in the separate browser; they have not been tested against attacks in a
  logged-in one.

- **Private text in a web form.** Spor compares what it types into a page with what it read in your files. In our own test it missed 7 of 58
  ways to hide private text, mostly split into pieces or reworded.
- **Harmless commands that ask.** 4 of 205 everyday command lines got a question they did not need. A command it does not know ("qls") runs
  under the same rules as any other unknown program.
- **"Accept all cookies"** is pressed without a question if it stands in the way.
- **Full access.** An attachment you did not name goes through if the second model agrees that your task needs it.

## Clicking

- **A click at a place in the picture** is checked and corrected right before it is made (`docs/research/click-check.md`). It is refused, and the model looks again, if the page was zoomed meanwhile, if everything around the thing changed, or if a focus ring all but touches its letters. Something that turns round for the first time right after Spor aimed is missed. Clicks inside a game are not checked.
- **Chrome's list of buttons can hold old places** for things a script or an animation moved. The click itself is put right; the list the model reads is not.

- **Only the part of a long list that is on the screen** can be clicked in some programs. Spor has to scroll first.
- **A model without eyes cannot judge pictures.** With a text-only cloud model, Spor reads the words in a picture and nothing else. "The slides
  that show people" fails (OSWorld task 76).
- **"It is not there" is not a usable answer yet** from the model that finds things by look: asked about 54 things that were missing, it noticed
  42, but it also denied 65 of 108 that were there.

## Files, pages and undo

- **Undo covers the folders you protect, and only files.** A sent message or a web form cannot be taken back.
- **What a restore point leaves out.** On drives without cheap copies (ext4) the first restore point copies your folders, up to 2 GB each: of a
  larger folder the biggest files stay out. Later ones copy only what changed. Files that cannot be read, or that are only a name for something in the
  cloud, are left out everywhere. If Spor moves, renames or bins a file that was left out, undo still brings it back. If its contents were
  overwritten, they are gone: Spor asks before it changes such a file, and undo says what it could not bring back. This was tested on btrfs and on
  RAM disks, never on ext4.
- **Deleted with the file manager's own Delete key**, a file comes back with undo, but its copy stays in the trash. What Spor itself put in the
  trash is taken out again.
- **Changing a text file directly** (without opening it) works for plain text up to 2 MB. A file with several names (hard links) becomes a file of its own.
- **Reading several pages at once** (`read_pages`) works with Chrome and Firefox only, and never ran on X11. A page that needs more than 9 s to
  show anything is left out. PDFs that the browser downloads instead of showing are not read. In Chrome, a PDF embedded in a page is read only after
  it was scrolled into view.
- **The head start** (opening the page or reading the file that your sentence names, before the model is asked) knows English only.
- **"What did you change?"** and "put the budget back" are understood in English only. The lines of a change are shown for text, Word, Excel, OpenDocument
  and CSV files; for others only size and date.

## Listening

- **With listening on a model server** "Hey Spor" and a spoken "stop" work only with *Listen for the name*, which runs a small model on this computer.
  A video is written down by a model on this computer: without one, Spor gets its pictures and no words.
- **Listening and speaking on a server** were tested with a stand-in for oMLX, not with a real one. How long a Mac needs to load a model is not measured.
  If a server answers out of order, a "stop" that arrives late also ends what you asked for after it: ask for that again.
- **The installer** was not tried on a freshly installed Arch, Debian or Fedora.
- **English only.** The speech models know no other language. For videos in other languages: `SPOR_VIDEO_STT=small` and `pip install faster-whisper`.
- **A TV as loud as you.** With a voice from the loudspeaker 6 to 12 dB quieter than the person, Spor noticed 31 of 32 calls in our test and
  understood 22 exactly. As loud as the person, it noticed 9 of 16 and understood 1. All voices were synthetic.
- **What the room says** goes to the model with the question "is this for you?" until Spor takes the room for noisy (two remarks in a row
  that are not for it, or speech that does not end, like a TV). It is not written to the log. A running task waits for that answer for 4 s at most.
- **"Step back"** can sound like "stop" in noise. A stop too many only holds the task.
- **Two microphone inputs.** Spor listens to the system default only. The panel shows its level and says when it is silent; choose another with `--mic`.
- **Talking over Spor was measured with synthetic sound only.** `bench/fast_paths.py` mixes Kokoro voices with Spor's own voice turned down to
  stand for what a canceller leaves (none, -30 dB, -20 dB). PipeWire's WebRTC canceller has not been measured with a real microphone and speakers
  in a room.
- **Over its voice, a person must be louder than its echo.** In the first half second of each answer Spor measures what is left of its voice in the
  microphone, and a person must then be 2.5 times as loud as its loudest part. Nobody can talk over it in that first half second. A person far from
  the microphone, or a canceller that leaves much of the voice, is not heard until Spor is quiet (as without echo cancellation).
- **Spor's own words are taken out of what it hears while it speaks.** A person who repeats two or more of its words in its order at that moment is
  not heard there ("... in a note" said over "Should I write them in a note?").

- **A dictation is cut when Spor's own voice begins** in the middle of it: the words before that are lost.
- **Talking to somebody else right before a request.** Said 0.7 s before "Hey Spor, ...", such words cut 3 of 12 requests; from 1.5 s on none of 12.
- **Timers and "tell me when ..." need Spor running.** What came due while it was closed is told at the next start. "Tell me when this
  changes" reacts to any change, also a clock or an advertisement, and watching a window works on Wayland only. New messages cannot be watched for.
- **Undo with very many files** takes its time: 8.9 s for 6,000 changed files.

## Taking over, and the screen

- **The first second after a task is given**, a short movement of the mouse does not count as taking over, because the hand is often still on it.
- **Typing counts as taking over** wherever Wayland reports that somebody uses the keyboard (`spor/input_watch.py`; Spor learns that a key was
  pressed, never which). That needs a small helper, built at the first start with `gcc` and `wayland-scanner`. Without them only typing that a program
  reports as new text counts, and not in terminals. On X11 only the mouse counts.
- **Several monitors** were tested in a hidden KDE desktop with two virtual monitors only: clicks, marks, a monitor that is switched off or
  scaled during a task. Not with real ones, and not with different scales.
- **Island keys and dragging were tested on KDE Wayland only.** On X11 dragging uses other code that has not run yet, and the answer keys are not
  registered there.
- **Dragging right after pointing.** The gear and the X appear when the pointer rests on the island, and the island grows to make room. A press
  within about half a second of pointing can move the island once by up to about 30 px.
- **A Chrome started while accessibility was switched off on the desktop cannot be read**, and a background Chrome ("continue running background
  apps") keeps it that way after its windows are closed. Switch accessibility on once ([guide](docs/GUIDE.md), "Your own Chrome") and restart Chrome. With it on,
  Spor asks the open Chrome for its content and can use it at once (tested with Chrome 130 and 156 and VS Code).
- **Only Chrome was tested as the user's own browser** (Chrome 156, KDE Wayland). Firefox and Edge use the same code and were not tried.

## Drawing in a program

- **Which drawing area is found.** Cloud models and models on your own server may draw only where Spor finds a drawing area between the program's
  buttons. It finds none if a sheet of one plain color fills the whole area with nothing around it (zoom out a little), for a drawing page in a browser
  without words, in a program that tells fewer than four controls, while a menu is open, and without
  the small models that read words in pictures (`spor eyes` gets them).
- **The edges of the sheet are not always known.** If the sheet reaches the side of the area, as in Drawpile's usual view, the model is told the
  area only and can draw over the edge of the sheet. A model that gets the picture can see it; a text-only one cannot.
- **A pause ends the drawing under way**, also a cough that was taken for speech. So does your hand on the mouse. The model goes on from what is there.
  Typing on the keyboard is not noticed. While another program draws through `spor mcp`, speaking does not end it: say "stop", or use any other way to stop.
- **Repeats where no drawing area is known.** Spor refuses the third time a model makes exactly the same drawing or chooses the same tool from the
  same screen, even if each stroke left ink. After a refused tool, the next stroke can be made with the wrong one.
- **Something else can pass for ink.** Spor looks whether the picture changed, leaving out a small spot around the mouse. Marks on rulers that follow the
  mouse, or a brush shown larger than about 48 pixels, look like a change, so a stroke that drew nothing can be reported as one that did.
  So can any brush shown at the mouse while the computer is very busy.
- **One drawing has at most 30 strokes and 20 seconds.** Lines, curves and circles only; more goes into the next step.
- **If Spor is killed while it draws, the mouse button stays down** (tested on a hidden KDE desktop). The next click of a new Spor lets go of it.
  Stopping it in any normal way lets go at once.
- **Tried in a small test program and in Drawpile**, on a hidden KDE desktop and with steps written by hand. How well a model plans a picture was not
  measured, nor was X11 tried, nor whether the live mode (Gemini) and oMLX accept the new action.

## The game player

- **`play` knows Tetris-like games only**: a well of coloured squares on a plain background. Boards drawn with outlines only, pictures or moving
  backgrounds are not read.
- **The bottom of the well must be on the screen.** If the page cuts it off, the player stops ("does not fit on screen"); zooming the page out helps.
- **It does not hold a piece or use the preview**, and it reads every piece from the screen. Only the speeds of the simulated game and one web game
  were tried; faster levels are untested.

## Without a model, dry runs, coding agents (MCP), background

- **The MCP server has met two real clients, in a private headless KWin only**: Claude Code 2.1.358 and Codex 0.180.0 looked, clicked by id and ran
  a task (24 December 2026). It has not run with Cursor or Kiro, nor on the user's own desktop.
- **One request at a time.** A client's `run_task` holds its other calls until the task ends or `wait_seconds` passes. Only one Spor can run: the
  app must be quit before a client uses `spor mcp`, and it can start again when the client has closed (or after `spor quit`).
- **The text bar was tested on KDE Wayland only** (headless KWin). On X11 it takes the keyboard with a grab that has not run yet.
- **Show numbers trusts the boxes a program reports.** A program that reports wrong places gets tags in the wrong places. At most 99 controls get a number.
- **A dry run sees an unchanged screen.** After the first step the plan is the model's guess. Checks that read the screen still apply: a click on
  Send after typing into an empty field is refused even on paper, because the field is still empty.
- **The gliding pointer** (balanced, deliberate) does not look at the stop key during one glide, at most 0.6 s.
- **The change gate can add up to 2.5 s to a step** on a screen that never holds still (a video, an animation), and one more wait when the model asks
  to wait and nothing changed.
- **The direct way knows English and exact sentences only.** "move the report to Documents" (no file name) and "set A1 to bold" go to the model. A file
  name must match one file only. Cells need a spreadsheet in front. The clipboard needs `wl-clipboard` or `xclip`; without them
  such a request goes to the model.
- **Grounding `local` and `verify` need `spor eyes --find`** (3.4 GB through Ollama). Without it, `local` cannot point at a thing by its look at
  all, and `verify` checks nothing.
- **Background mode (`--background`) is for `spor run` and `spor mcp` only.** It needs KWin and the programs of the test desktop
  (`scripts/wayland_sandbox.sh`). Its browser has a profile of its own with no logins. Programs there work on your real files. The question on
  the island was tested offline only, and `spor mcp --background` has not run live.

## The Android app

- **Turning a tablet while you hold the talk button** throws the recording away: Android 16 does not let an app keep a large screen from
  turning, and turning it takes the touch away. On a phone the screen stays as it is until you let go. (From Android's documentation; not tried.)
- **For 0.6 s after a question closes, Stop, Pause, Undo and Send do nothing.** The second tap of a double tap on "Do it" would land there. A
  Stop you meant in that moment needs a second tap, and so does "Tap to send".
- **Talking right after an answer.** If you hold the talk button in that 0.6 s, recording starts only when it is over: wait until the button
  is red, or the first word is cut. A finger that lands within about 0.2 s of the answer is not noticed at all (seen on the emulator).
- **"The computer did not answer."** after a typed task can also mean that only the reply was lost. Look at the log or the live screen before
  you send it again, or it may run twice. The phone page has the same weakness.
- **Pause or Continue after coming back.** The computer does not say whether a pause of yours still holds, so after you leave the app and
  return, the button can say Pause for a paused task. Pressing it lets the task go on.
- **Pasting over a part of an old address** can, rarely, mix it into the new link; then the app says "not paired". Clear the field and paste again.
- **A computer name with several dead addresses** costs 5 s for each of them the first time you pair.
