// Facts the owner asked Jarvis to remember.

import {looksSecret} from "./secrets.js";

const MOST_FACTS = 200;
const LONGEST_FACT = 300;

export class NotRemembered extends Error {}

export class Memory {
  #facts;
  #next;
  #keep;

  constructor({facts, next, keep}) {
    this.#facts = facts;
    this.#next = next;
    this.#keep = keep;
  }

  get facts() {
    return [...this.#facts];
  }

  add(text) {
    const line = text.split(/\s+/).join(" ").trim();
    if (!line) throw new NotRemembered("The fact is empty, so there is nothing to remember.");
    if (line.length > LONGEST_FACT) throw new NotRemembered(`That is too long. Keep a fact under ${LONGEST_FACT} characters.`);
    if (looksSecret(line)) {
      throw new NotRemembered("That looks like a password, a key or a card number, and Jarvis never keeps those. Suggest a "
        + "password manager.");
    }
    const same = this.#facts.find(fact => plain(fact.text) === plain(line));
    if (same) throw new NotRemembered(`Already remembered as ${same.id}.`);
    if (this.#facts.length >= MOST_FACTS) {
      throw new NotRemembered(`Memory is full, with ${MOST_FACTS} facts. Ask the owner what to forget.`);
    }
    const fact = {id: `m${this.#next++}`, text: line, added: new Date().toISOString().slice(0, 10)};
    this.#facts.push(fact);
    this.#save();
    return fact;
  }

  remove(id) {
    const at = this.#facts.findIndex(fact => fact.id === id);
    if (at < 0) return null;
    const [fact] = this.#facts.splice(at, 1);
    this.#save();
    return fact;
  }

  #save() {
    this.#keep({facts: this.#facts, next: this.#next});
  }
}

const plain = text => text.toLowerCase().replace(/\.$/, "").trim();
