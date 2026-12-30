// Opens the part for this device, and shows the address as a code on a computer. Without this script, everything can
// still be opened by hand.
"use strict";

(() => {
  const agent = navigator.userAgent;
  const isTouched = navigator.maxTouchPoints > 1;
  const device = /iP(hone|od|ad)/.test(agent) || (/Macintosh/.test(agent) && isTouched) ? "iphone"
    : /Android/.test(agent) ? "android" : /Windows/.test(agent) ? "windows" : /Macintosh/.test(agent) ? "mac"
    : /Linux|CrOS/.test(agent) ? "linux" : null;
  if (device) {
    const part = document.getElementById(device);
    // First for a screen reader and the keyboard, too, and not only for the eye.
    part.parentElement.prepend(part);
    part.classList.add("here");
    part.open = true;
  }

  const NEONS = ["#1E9BFF", "#12E6F5", "#FF7A1F", "#29FF7A", "#A35CFF", "#FF3DAE", "#FFC02E", "#C4E6FF", "#C4FF2E", "#7484FF", "#1FFFC3"];
  document.documentElement.style.setProperty("--neon", NEONS[Math.floor(Math.random() * NEONS.length)]);

  // A phone can't reach a page that only this computer has.
  const isOnline = location.protocol === "https:";
  const squares = isOnline && !["iphone", "android"].includes(device) ? QR.squares(location.origin + location.pathname) : null;
  if (!squares) return;
  const EDGE = 4;
  const FINE = 8;
  const canvas = document.getElementById("code");
  canvas.width = canvas.height = (squares.length + 2 * EDGE) * FINE;
  const brush = canvas.getContext("2d");
  brush.fillStyle = "#FFFFFF";
  brush.fillRect(0, 0, canvas.width, canvas.height);
  brush.fillStyle = "#000000";
  squares.forEach((row, y) => row.forEach((isDark, x) => {
    if (isDark) brush.fillRect((x + EDGE) * FINE, (y + EDGE) * FINE, FINE, FINE);
  }));
  document.getElementById("phone").hidden = false;
})();
