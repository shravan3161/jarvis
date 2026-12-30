# Jarvis for iPhone, Android, Mac, Linux and any other computer

This folder is a complete app. It is a web page that can be installed: it gets its own icon, fills the screen and opens
without a connection. It needs no server of its own. It only has to lie on some web space, because phones install apps
like this from an address that begins with `https://`.

**What it is:** Jarvis to talk to and to type to, in English, Hindi and Hinglish. It searches the web, looks at photos,
prepares messages, calls, emails, maps and calendar entries, runs timers, and remembers what it is told.

**What it isn't:** it can't control the computer or the phone. Only the Windows version of Jarvis does that, and only on
Windows. No phone and no browser lets a web page touch other apps by itself. So Jarvis puts one large button on the
screen, and the person touches it and presses send in the other app.

**What everybody needs:** a Claude key of their own (<https://platform.claude.com/keys/api-keys>). Claude costs money per
use, and each person pays with their own key. An ElevenLabs key is optional and gives a much better voice.

## Put it online in five minutes

Best put the whole website online, the folder `installer\out\site`: it has a page that recognises the device, this app, and the
setup file for Windows. This folder (`app`) alone works, too.

Both ways cost nothing. Choose one. Afterwards you have an address that you can send to anybody.

### Way 1: Cloudflare Pages (the shortest)

1. Go to <https://dash.cloudflare.com/sign-up> and make an account, or sign in.
2. On the left, open **Workers & Pages**. Press **Create application**, then **Get started** beside Pages, then **Drag and
   drop your files**.
3. Type a name, such as `my-jarvis`. It becomes a part of the address.
4. Drag the whole folder (`site`) into the box and press **Deploy site**.
5. The address is `https://my-jarvis.pages.dev`, with your name in it. Open it on your phone.

### Way 2: GitHub Pages

1. Go to <https://github.com/signup> and make an account, or sign in.
2. Press **+** at the top right, then **New repository**. Give it a name, such as `jarvis`, leave it on **Public**, and
   press **Create repository**.
3. Press **uploading an existing file**, open the folder `site` on your computer, select everything in it, and drag it into the
   page. Wait until all files are there, then press **Commit changes**.
4. Open **Settings**, then **Pages** on the left. Under **Build and deployment**, choose **Deploy from a branch**, then the
   branch **main** and the folder **/ (root)**, and press **Save**.
5. After a minute or two the address is `https://YOUR-NAME.github.io/jarvis/`. Open it on your phone.

### What being online means

- Anybody who knows the address can open the app. They see an empty Jarvis that asks for **their** key. Nobody can see your
  key, your conversations or anything else of yours, because none of it is in this folder: it stays on each device.
- Never write a key into one of these files. Everything in the folder is public.
- The app sends what people say to Anthropic (and to ElevenLabs, if they put in a key for it) and to nobody else.

### A new version

Upload the new folder the same way (Cloudflare: open the project, **Create deployment**; GitHub: **Add file**, **Upload
files**). Installed apps fetch it by themselves the next time they are opened with a connection.

If you change a file yourself, `sw.js` has to know: run `python tests\app_files.py` in the folder of the project. Without
that, devices that have the app already keep the old files.

## Install it

It needs a device that is up to date: iOS 16.4 or newer, macOS Sonoma or newer, or a current Chrome or Edge.

### iPhone and iPad

1. Open the address in **Safari**.
2. Touch the **three dots** beside the address, then **Share**. On older systems, touch **Share** directly: the square with
   the arrow.
3. Scroll down and touch **Add to Home Screen**. If you see **Open as Web App**, leave it on. Touch **Add**.
4. Open Jarvis from the Home Screen and put in your key **there**. The app keeps its own things, apart from Safari.

### Android

1. Open the address in **Chrome**.
2. Touch the **three dots** at the top right, then **Add to Home screen**, then **Install**.
3. Open Jarvis from its new icon and put in your key.

### Mac

1. Open the address in **Safari** (macOS Sonoma or newer).
2. In the menu at the top, choose **File**, then **Add to Dock**, then **Add**.
3. Open Jarvis from the Dock and put in your key **there**.

In Chrome on a Mac: click the install sign at the right end of the address bar.

### Linux and Chromebook

1. Open the address in **Google Chrome** or **Edge**, and click the install sign at the right end of the address bar.
2. Open Jarvis from your applications and put in your key.

Chromium and Brave can install it, too, but they have no speech recognition of their own: Jarvis hears you there only with
an ElevenLabs key. Firefox can't install it on a computer. Typing works everywhere.

### Windows

Open the address in **Edge** or **Chrome** and click the install sign at the right end of the address bar. For a Jarvis
that can control the PC, use the setup program for Windows instead.

## Good to know

- **The voice without ElevenLabs** is the one of the device, and so is the listening. That works in Chrome on Android and
  mostly in Safari. On iPhones with iOS 27, Apple's recognition sometimes stops hearing until the app is closed fully and
  opened again. The microphone key on the keyboard always works, and with an ElevenLabs key the fault doesn't matter.
- **Timers and reminders** ring only while Jarvis is open on the screen. For anything important, let Jarvis prepare an entry
  for the calendar.
- **The key** is kept on the device, inside the app. It is only as safe as the device: use a screen lock. In the Claude
  Console you can set a monthly limit, and take a key back at any time.
- **Forget everything** in the settings deletes the keys, the facts and all conversations from the device.
