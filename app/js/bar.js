// Where the owner types, and the photos that go along with the next message.

import {isAndroid} from "./device.js";
import {get, make, makeButton} from "./dom.js";
import {readPhoto} from "./photo.js";
import {closeButton} from "./view.js";

const MOST_PHOTOS = 4;

export class Bar {
  #box = get("say");
  #photos = [];
  #calls;
  #isForNow = false;

  constructor(calls) {
    // calls: onSend(text, photos), onStop(), onTrouble(text)
    this.#calls = calls;
    const box = this.#box;
    box.addEventListener("input", () => this.refresh());
    box.addEventListener("keydown", event => {
      // While Hindi or another script is being put together, Enter belongs to the keyboard.
      if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229) return;
      event.preventDefault();
      this.send();
    });
    // The field would lose the keyboard of the phone if the button took the focus.
    get("send").addEventListener("pointerdown", event => event.preventDefault());
    get("send").addEventListener("click", () => this.send());
    get("stop").addEventListener("click", () => calls.onStop());
    get("photo").addEventListener("click", () => this.#askWhichPhoto());
    for (const id of ["from-camera", "from-pictures"]) {
      get(id).addEventListener("change", async ({target}) => {
        const files = [...target.files];
        target.value = "";
        await this.addPhotos(files);
        if (this.#isForNow && this.#photos.length) this.#calls.onSend("Here is the photo.", this.#takePhotos());
        this.#isForNow = false;
      });
    }
    document.addEventListener("paste", event => this.#takeFrom(event, event.clipboardData));
    document.addEventListener("dragover", event => { if (event.dataTransfer?.types.includes("Files")) event.preventDefault(); });
    document.addEventListener("drop", event => this.#takeFrom(event, event.dataTransfer));
  }

  get text() {
    return this.#box.value;
  }

  set text(words) {
    this.#box.value = words;
    this.refresh();
  }

  get isEmpty() {
    return !this.#box.value.trim() && !this.#photos.length;
  }

  send() {
    if (this.isEmpty) return;
    const words = this.#box.value.trim();
    this.text = "";
    // The keyboard of a phone would hide the answer.
    if (matchMedia("(pointer: coarse)").matches) this.#box.blur();
    this.#calls.onSend(words, this.#takePhotos());
  }

  pick(from, isForNow = true) {
    // from: "camera", "pictures" or "any". isForNow: Jarvis has asked for it, so it goes off as soon as it is there.
    this.#isForNow = isForNow;
    get(from === "camera" ? "from-camera" : "from-pictures").click();
    return true;
  }

  async addPhotos(files) {
    for (const file of files) {
      if (this.#photos.length === MOST_PHOTOS) {
        this.#calls.onTrouble(`No more than ${MOST_PHOTOS} photos go along with a message.`);
        break;
      }
      try {
        this.#photos.push(await readPhoto(file));
      } catch {
        this.#calls.onTrouble("This browser can't open that picture. Try a screenshot of it, or another format such as JPEG.");
      }
    }
    this.#drawPhotos();
  }

  refresh() {
    const box = this.#box;
    // As high as the text, up to a limit that the style sheet sets
    box.style.height = "auto";
    box.style.height = `${box.scrollHeight + box.offsetHeight - box.clientHeight}px`;
    get("send").disabled = this.isEmpty;
    this.onChange?.();
  }

  #takePhotos() {
    const photos = this.#photos;
    this.#photos = [];
    this.#drawPhotos();
    return photos;
  }

  #drawPhotos() {
    const list = get("photos");
    list.replaceChildren(...this.#photos.map((photo, n) => {
      const line = make("li");
      const picture = make("img");
      picture.src = photo.thumb;
      picture.alt = `Photo ${n + 1}`;
      line.append(picture, closeButton(`Leave photo ${n + 1} out`, () => {
        this.#photos.splice(this.#photos.indexOf(photo), 1);
        this.#drawPhotos();
      }));
      return line;
    }));
    list.hidden = !this.#photos.length;
    this.refresh();
  }

  #askWhichPhoto() {
    // Android shows either the camera or the pictures. Other systems ask by themselves.
    if (!isAndroid) return this.pick("any", false);
    const old = get("photo-choice");
    if (old) return old.remove();
    const box = make("div");
    box.id = "photo-choice";
    for (const [label, from] of [["Take a photo", "camera"], ["Choose a photo", "pictures"]]) {
      box.append(makeButton("", label, () => {
        box.remove();
        this.pick(from, false);
      }));
    }
    get("bar").before(box);
    box.firstChild.focus();
  }

  #takeFrom(event, data) {
    const pictures = [...data?.files ?? []].filter(file => file.type.startsWith("image/"));
    if (!pictures.length || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    this.addPhotos(pictures);
  }
}
