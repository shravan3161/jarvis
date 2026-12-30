// Draws an address as a QR code: bytes, versions 1 to 10, correction level L, as in ISO/IEC 18004.
// A script of its own, so that the address goes to nobody who would draw it for us.
"use strict";

const QR = (() => {
  // For each version from 1 to 10: check bytes in a block, and how many blocks
  const CHECKS = [7, 10, 15, 20, 26, 18, 20, 24, 30, 18];
  const BLOCKS = [1, 1, 1, 1, 1, 2, 2, 2, 2, 4];
  const EXP = [];
  const LOG = [];
  for (let n = 0, value = 1; n < 255; n++) {
    EXP[n] = value;
    LOG[value] = n;
    value = value << 1 ^ (value & 128 ? 0x11D : 0);
  }
  const times = (a, b) => a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0;

  function capacity(version) {
    // In bytes, with the check bytes: all squares without the patterns and without what says version and mask
    let bits = (16 * version + 128) * version + 64;
    if (version > 1) {
      const marks = Math.floor(version / 7) + 2;
      bits -= (25 * marks - 10) * marks - 55;
      if (version > 6) bits -= 36;
    }
    return bits >> 3;
  }

  function checkBytes(data, count) {
    let divisor = [1];
    for (let n = 0; n < count; n++) {
      const next = [...divisor, 0];
      divisor.forEach((value, at) => { next[at + 1] ^= times(value, EXP[n]); });
      divisor = next;
    }
    const rest = [...data, ...new Array(count).fill(0)];
    for (let at = 0; at < data.length; at++) {
      const factor = rest[at];
      divisor.forEach((value, n) => { rest[at + n] ^= times(value, factor); });
    }
    return rest.slice(data.length);
  }

  function encoded(bytes, version) {
    const blocks = BLOCKS[version - 1];
    const checks = CHECKS[version - 1];
    const whole = capacity(version);
    const room = whole - blocks * checks;
    const bits = [];
    const put = (value, length) => { for (let n = length - 1; n >= 0; n--) bits.push(value >> n & 1); };
    put(4, 4);
    put(bytes.length, version < 10 ? 8 : 16);
    bytes.forEach(byte => put(byte, 8));
    put(0, Math.min(4, room * 8 - bits.length));
    while (bits.length % 8) bits.push(0);
    const data = [];
    for (let at = 0; at < bits.length; at += 8) data.push(parseInt(bits.slice(at, at + 8).join(""), 2));
    for (let n = 0; data.length < room; n++) data.push(n % 2 ? 0x11 : 0xEC);

    const short = Math.floor(whole / blocks) - checks;
    const longer = whole % blocks;
    const parts = [];
    for (let n = 0, at = 0; n < blocks; n++) {
      const length = short + (n >= blocks - longer ? 1 : 0);
      parts.push(data.slice(at, at + length));
      at += length;
    }
    const mixed = [];
    for (let at = 0; at <= short; at++) for (const part of parts) if (at < part.length) mixed.push(part[at]);
    const ends = parts.map(part => checkBytes(part, checks));
    for (let at = 0; at < checks; at++) for (const end of ends) mixed.push(end[at]);
    return mixed;
  }

  const MASKS = [
    (x, y) => (x + y) % 2, (x, y) => y % 2, x => x % 3, (x, y) => (x + y) % 3, (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2,
    (x, y) => x * y % 2 + x * y % 3, (x, y) => (x * y % 2 + x * y % 3) % 2, (x, y) => ((x + y) % 2 + x * y % 3) % 2,
  ];

  function drawn(words, version, mask) {
    const size = version * 4 + 17;
    const dark = Array.from({length: size}, () => new Array(size).fill(false));
    const taken = Array.from({length: size}, () => new Array(size).fill(false));
    const set = (x, y, isDark) => {
      if (x < 0 || y < 0 || x >= size || y >= size) return;
      dark[y][x] = Boolean(isDark);
      taken[y][x] = true;
    };
    for (let n = 0; n < size; n++) {
      set(6, n, n % 2 === 0);
      set(n, 6, n % 2 === 0);
    }
    for (const [cx, cy] of [[3, 3], [size - 4, 3], [3, size - 4]]) {
      for (let dy = -4; dy <= 4; dy++) {
        for (let dx = -4; dx <= 4; dx++) {
          const far = Math.max(Math.abs(dx), Math.abs(dy));
          set(cx + dx, cy + dy, far !== 2 && far !== 4);
        }
      }
    }
    if (version > 1) {
      const count = Math.floor(version / 7) + 2;
      const step = Math.ceil((version * 4 + 4) / (count * 2 - 2)) * 2;
      const places = [6];
      for (let n = count - 2; n >= 0; n--) places.push(size - 7 - n * step);
      places.forEach((cx, i) => places.forEach((cy, j) => {
        if ((i === 0 && j === 0) || (i === 0 && j === count - 1) || (i === count - 1 && j === 0)) return;
        for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) set(cx + dx, cy + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
      }));
    }
    if (version > 6) {
      let rest = version;
      for (let n = 0; n < 12; n++) rest = rest << 1 ^ (rest >> 11) * 0x1F25;
      const bits = version << 12 | rest;
      for (let n = 0; n < 18; n++) {
        const [a, b] = [size - 11 + n % 3, Math.floor(n / 3)];
        set(a, b, bits >> n & 1);
        set(b, a, bits >> n & 1);
      }
    }
    // Level L and the mask
    let rest = 1 << 3 | mask;
    for (let n = 0; n < 10; n++) rest = rest << 1 ^ (rest >> 9) * 0x537;
    const bits = ((1 << 3 | mask) << 10 | rest) ^ 0x5412;
    const bit = n => bits >> n & 1;
    for (let n = 0; n <= 5; n++) set(8, n, bit(n));
    set(8, 7, bit(6));
    set(8, 8, bit(7));
    set(7, 8, bit(8));
    for (let n = 9; n < 15; n++) set(14 - n, 8, bit(n));
    for (let n = 0; n < 8; n++) set(size - 1 - n, 8, bit(n));
    for (let n = 8; n < 15; n++) set(8, size - 15 + n, bit(n));
    set(8, size - 8, true);

    let at = 0;
    for (let right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (let step = 0; step < size; step++) {
        const y = (right + 1 & 2) === 0 ? size - 1 - step : step;
        for (const x of [right, right - 1]) {
          if (taken[y][x]) continue;
          const isDark = at < words.length * 8 && words[at >> 3] >> 7 - (at & 7) & 1;
          at++;
          dark[y][x] = Boolean(isDark) !== (MASKS[mask](x, y) === 0);
        }
      }
    }
    return dark;
  }

  function penalty(dark) {
    const size = dark.length;
    const lines = [...dark, ...dark.map((_, x) => dark.map(row => row[x]))].map(line => line.map(Number).join(""));
    let sum = 0;
    for (const line of lines) {
      for (const run of line.match(/0{5,}|1{5,}/g) ?? []) sum += run.length - 2;
      for (const pattern of ["10111010000", "00001011101"]) {
        for (let at = line.indexOf(pattern); at >= 0; at = line.indexOf(pattern, at + 1)) sum += 40;
      }
    }
    for (let y = 1; y < size; y++) {
      for (let x = 1; x < size; x++) if (dark[y][x] === dark[y - 1][x] && dark[y][x] === dark[y][x - 1] && dark[y][x] === dark[y - 1][x - 1]) sum += 3;
    }
    const share = dark.flat().filter(Boolean).length / size ** 2 * 100;
    return sum + Math.floor(Math.abs(share - 50) / 5) * 10;
  }

  function squares(text, mask = null) {
    // Rows of true (dark) and false, or null if the text is too long
    const bytes = [...new TextEncoder().encode(text)];
    for (let version = 1; version <= 10; version++) {
      const room = capacity(version) - BLOCKS[version - 1] * CHECKS[version - 1];
      if (bytes.length + (version < 10 ? 2 : 3) > room) continue;
      const words = encoded(bytes, version);
      const tried = (mask === null ? MASKS.map((_, n) => n) : [mask]).map(n => drawn(words, version, n));
      return tried.reduce((best, one) => penalty(one) < penalty(best) ? one : best);
    }
    return null;
  }

  return {squares};
})();

if (typeof module !== "undefined") module.exports = QR;
