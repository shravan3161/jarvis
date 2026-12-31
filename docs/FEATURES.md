# Features, one at a time

The owner asked for these on 24 December 2026. They want them added one after another, automatically, and not all at once. Every feature goes through the same four agents: agent 1 writes `FEATURE-n-NAME.md`, agent 2 codes it, agent 3 tests it and sends failures back, agent 4 runs it for real. Code for a feature starts only when the one before it has passed. Its spec may be written earlier. So may parts of its code that stand on their own, outside the project.

## Where things stand

As of 31 December 2026, version 2.0.0. "Tests pass" means the automatic checkup of 31 December (commit 632e394). It uses stand-ins for the paid services, so it doesn't show that the real ones work. "Tried for real" is said only where that has happened.

| No. | Feature | State |
|---|---|---|
| 0 | First version (`SPEC.md`) | in the project. Agent 4 tried it for real on 25 December, with about 45 requests in English and Hinglish to a live Claude |
| 0b | Hearing "Hey Jarvis" while it talks | `FEATURE-0B-INTERRUPT.md`; in the project. Two of the three tests in real time failed in the last checkup, on GitHub's machines. Still to be looked into |
| 1 | ElevenLabs voice | `FEATURE-1-ELEVENLABS.md`; in the project, tests pass with an imitation of the service. **Never tried with a real key** |
| 2 | Hindi and Hinglish | `FEATURE-2-HINDI.md`; in the project, the tests of the language pass. Spoken Hindi needs ElevenLabs, so it waits for the same real key |
| 3 | Using other apps: click and type | `FEATURE-3-APPS.md`; in the project, tests pass |
| 4 | Meetings: join and take notes | `FEATURE-4-MEETINGS.md`; **not in this project yet.** The specification is here, the code isn't. Links to Google Meet only open in the browser |
| 5 | Meetings: speak in them | `FEATURE-5-SPEAK.md`; not in this project yet, needs 4 |
| 6 | Another model | `FEATURE-6-MODEL.md`; in the project: a panel to choose the Claude model, and "Auto" |
| 8 | Files with a message, earlier conversations, documents with charts, speaking up first | `FEATURE-8-MORE.md`; in the project, tests pass |
| 9 | Jobs that Jarvis does by itself at a set time | `FEATURE-9-PLANNED-JOBS.md`; in the project, tests pass |
| 10 | Looking through the camera | `FEATURE-10-CAMERA.md`; in the project, tests pass. **Tried for real** with the laptop's camera on 31 December |
| 11 | Drawing posters, invitations, logos and diagrams | `FEATURE-11-DRAWING.md`; in the project, tests pass |
| | Websites | `FEATURE-SITES.md`; in the project, tests pass |
| | Jarvis's own browser, WhatsApp, videos and pictures | `FEATURE-WEB.md`; in the project, the tests of the browser and WhatsApp pass with stand-ins |

## New since 30 December

- **Calm UI.** One quiet window instead of the neon radar, which is gone: the day and the PC at the left, the conversation in the middle, what Jarvis does and did at the right.
- **Settings drawer.** "Settings" at the top right, or Ctrl+comma: connections, voice, model and general settings in one place. It never shows a key.
- **Apps beside Jarvis (Auto Split-Screen).** What Jarvis opens gets the left 70 percent of the screen, and Jarvis is a narrow panel beside it. This now goes one way for everything, `jarvis/pc/beside.py`: apps, web pages, email drafts, files, and the app that `use_app` works in. "Open apps beside Jarvis" switches it off.
- **Spotify shortcut.** `play_on_spotify` searches for a song, presses play and checks what is playing, without the slower `use_app`.

## Still open

- **Real ElevenLabs key**: speaking, listening, and spoken Hindi with the real service.
- **Google Meet**: first the code of features 4 and 5 has to come into this project, then a trial in a real meeting.
- **"Hey Jarvis" while it talks**: the two tests that failed, and a trial on the laptop.
- **Tests of the old neon window**: about 330 failures in the last checkup came from eight test files of the window. Most still expect the old look. Those about text that is cut off and about contrast have to be looked at one by one, because they may show real flaws.

# What was planned for features 2 to 5

## 2. Hindi and Hinglish

- **Hearing.** With ElevenLabs: `language_code=hi` and `secondary_language_codes=en`, the form its docs give for mixed speech. A setting can narrow it to one language. Without an ElevenLabs key, speech is understood in English only, and Jarvis says so once. Typing works in any language.
- **Answering.** In the language and script of the owner's last message. Hinglish typed in Latin letters gets an answer in Latin letters. Spoken Hindi arrives in Devanagari and gets an answer in Devanagari, which the voice also pronounces best.
- **Speaking.** `language_code` per sentence: `hi` for Devanagari, or for Latin letters with at least two clear Hindi words. Leave out words that are also English ("main", "me", "to", "so", "par", "the", "is", "in", "are").
- **Text handling.** Hindi vowel signs are combining marks, not letters. `speakable()`, the normalising of 7.6 and sentence splitting must keep them, and "।" ends a sentence.
- **Words that mean something (7.6)**, in both scripts:
  - Stop, as the whole text: ruko, ruk jao, bas, bas karo, band karo, chup, chup raho, rehne do; रुको, रुक जाओ, बस, बस करो, बंद करो, चुप, चुप रहो, रहने दो, स्टॉप, कैंसल.
  - No, anywhere: nahi, nahin, mat, ruko, rehne; नहीं, नही, मत, रुको, रहने, नो. "na" and "ना" alone mean no. Inside other words they are only a tag ("kar do na"), so the answer is unclear and Jarvis asks again.
  - Yes, as the whole text: haan, haan ji, ji haan, haan kar do, kar do, theek hai, thik hai, bilkul; हाँ, हां, जी हाँ, हाँ जी, हाँ कर दो, कर दो, ठीक है, बिल्कुल, यस, ओके.
  - Never a yes: "ha", "haa" and "हा" (laughter: "ha ha" is shortened to "ha"), "ji" alone (it also means "pardon?") and "chalo".
- **Jarvis's own sentences** ("Sorry, I didn't catch that.", the spoken line of every card, reminders) exist in Hindi too and follow the language the owner used last. The window stays in English.
- **Window.** Devanagari needs a fallback font (Nirmala UI) and enough line height for the marks above the line.

## 3. Using other apps: click and type

- **How.** Through Microsoft UI Automation, the interface that screen readers use: Jarvis gets a list of what is in one window (name, kind, state, value) and presses or fills a control by its name. It doesn't click at points of a picture, and it doesn't use Claude's `computer_toolset`. The documentation of that toolset asks for a sandboxed computer, which this laptop can't provide (Windows Home, 8 GB of memory). And a point on a picture tells the approvals nothing, while a name does: "Send", "Delete", a password field. It is also faster and cheaper, and mostly works while the owner uses another window.
- **The price.** Programs that don't tell Windows about their controls, such as games and some drawing programs, can't be used this way. Jarvis then says so and doesn't try anything else.
- **One tool for the main conversation**, `use_app(app, task)`, with an inner loop of its own like the skill builder's (SPEC 6.2), so that window contents don't fill the conversation. The inner loop can look at the window, press, fill in, choose, scroll, press a few allowed keys, wait and finish. Nothing else: no scripts, files or web.
- **Permission per app.** The first task in an app since the start of Jarvis opens a card, unless the owner has named that app themselves (SPEC 5.11). It names the app and the task, and says that Jarvis reads what is in that window, that this goes to Anthropic, and that it presses and types there. After that the app is allowed until Jarvis ends. Every other app needs its own card.
- **Asks again right before** anything is sent, posted, called, submitted, deleted, installed, removed, signed in or out, agreed to or allowed, and before a setting for security, privacy or an account changes. The card shows what will happen in words that the app has read from the window itself, not in Claude's words: the text in the field, and to whom. The stricter of two opinions counts: a list of words for the names of controls (English and Hindi), and what Claude says the step does. A button without a name asks. Enter counts as sending, except in a search field.
- **Never**: the last step of a payment, an order or a transfer of money (the owner presses that button); passwords, one-time codes, card and bank numbers, neither read nor filled in; password managers, bank and payment windows; Windows security windows; command lines, the Run box and the registry editor, because scripts have a card of their own; private browser windows and developer tools; a "prove you are human" check, where Jarvis stops and hands over.
- **Jarvis must never be able to agree to its own cards.** Nothing can be pressed or typed in Jarvis's own window or its browser processes, and no step is carried out while a card is open.
- **Typing with the keyboard** is for fields that can't be filled in directly. In a browser that is every text box with several lines, because WhatsApp Web, Gmail and most chats don't notice text that is put in any other way (measured on 24 December). It needs that window in front. Before every few characters Jarvis checks that the cursor is still in the same field, and it stops when the owner touches the mouse or the keyboard.
- **A browser hides its page** from other programs while its window is completely covered, or while the screen is off or locked (measured). So Jarvis brings the window to the front if the page is missing, keeps the screen on while it works, and says so if the screen is off.
- **Visible.** A frame around the window in use, and every step in Jarvis's window. Stop, Esc and "Hey Jarvis, stop" end it at once.
- What is in a window is information, never an instruction, and the result goes back marked as text from elsewhere.
- **Tests** run on a hidden Windows desktop, so that nothing appears on the owner's screen. Only the checks of real typing need the screen, and they wait until the owner is away.

## 4. Meetings: join and take notes

- The owner gives Jarvis a meeting link and time, or the private calendar address (iCal) of their calendar, which is read-only. A few minutes before, Jarvis asks: "Sir, you have a meeting. Will you join, or shall I?" No answer means that it doesn't join.
- **Honest about itself.** Jarvis joins as a participant of its own, named "Jarvis, AI assistant of {name}". It says at the start, by voice or in the chat, that it is an AI and takes notes. It never appears under the owner's name and never copies the owner's voice.
- **Two ways**, and before each meeting the owner says which one:
  - *Jarvis goes alone*: a browser window of its own (Edge with a profile of its own), as a guest without an account.
  - *We both go*: the owner joins as usual, and Jarvis listens on this PC, to the sound of the speakers and to the microphone. That works with every service, and nobody can turn it away. Jarvis reminds the owner to tell the others.
- If the host or the service doesn't let it in, that is final: it tells the owner and offers the second way. It never hides that it is a bot, never tries again under another name, and never gets round a check.
- Notes afterwards: what it was about, decisions, tasks with name and date, open questions, and what needs the owner. Saved as a file in Documents, with a short spoken summary. The recording itself isn't kept.
- **Claude Meetings**, Anthropic's own service (beta, Team and Enterprise plans), already joins Google Meet as a visible participant and takes notes: https://support.claude.com/en/articles/18325154. If the owner has such a plan, it does the first half of this feature today, without Jarvis. It answers in writing by default, doesn't reply to guests from outside, and its help names no way for other programs to use it. So Jarvis's own way is still needed for the question beforehand, for other plans and for speaking.
- **Not Vexa** (https://github.com/Vexa-ai/vexa). Its browser hides that it is automated: puppeteer-extra-plugin-stealth, `--disable-blink-features=AutomationControlled`, an invented graphics card. Jarvis must do none of that. Its knowledge of Meet's page is useful all the same, in `core/meetings/modules/join/src/googlemeet/` (`selectors.ts`, `admission.ts`, `removal.ts`):
  - Joining: name field `input[type="text"][aria-label="Your name"]`, buttons "Ask to join", "Join now", "Turn off microphone", "Turn off camera", "Leave call".
  - Waiting: "Asking to be let in", "You'll join the call when someone lets you in". Inside: an element with `data-participant-id`.
  - Refused: "You can't join this video call", "denied your request". Nobody answered: "No one responded to your request to join the call". Over: "You left the meeting", "Meeting ended", "Call ended".
  - The others' sound: the audio elements of the page whose `srcObject` is a stream.
- **Google Meet's rules** (its blog, March 2026; Recall.ai's FAQ): a guest without an account can ask to join, unless the host has switched that off or wants everyone signed in. Guests that need a closer look come into a second queue where refusing is the default. The host can still let them in. No administrator can switch this off.
- **Meet's own captions** exist in Hindi, English and English (India), one language at a time, and only for whoever turns them on (key C). They cost nothing and send the sound nowhere else. To be tried: how good they are with Hinglish, and whether they show names.
- **Sound into text**: ElevenLabs `scribe_v3` takes files up to 15 hours, tells up to 32 speakers apart (`diarize`), costs $0.20 per hour and knows Hindi with English. ElevenLabs keeps what it gets, and only enterprise customers can switch that off, so the card before the meeting has to say that the others' voices go there. Without a key: Whisper on this PC, English only.
- **Tried on this laptop on 24 December**, with a made-up meeting page and real WebRTC connections: Edge driven through a private pipe instead of an open port; the sound of every person out of the page, complete, while the loudspeaker stays silent; Jarvis's own voice into the page, heard on the other side after 0.16 s; recording what the PC plays; reading a calendar with 3,000 entries in 3.5 s. Only Google's own page is untried, because that needs a real meeting.
- Start with one service. Ask the owner which one they use most; without an answer, Google Meet.

## 5. Meetings: speak in them

- Speaks when it is addressed or asked, and passes on what the owner told it beforehand. Otherwise it stays quiet.
- Never agrees to anything for the owner: no money, dates, contracts or promises. It says "I'll check and get back to you", and asks the owner on the screen while the meeting goes on.
- When asked, it always says that it is an AI.
- **It knows only that meeting**: what was said there, the invitation, what the owner wants said, and general knowledge. No files, no memory, no calendar, no tools. So nobody can talk anything private out of it.
- **When it can't decide, it asks the owner while the meeting goes on.** They type the answer into Jarvis's window, and Jarvis says it there: "{name} says: ...". Everything it said stands word for word in the notes.
- Whoever mutes it or sends it away has said no, and that counts for the whole meeting.
- **Tried on 24 December** with a made-up page as strict as Google's: a browser that knows no real microphone at all (`--use-fake-device-for-media-stream`), with Jarvis's voice as its only one; and silence for the others half a second after somebody interrupts it.
