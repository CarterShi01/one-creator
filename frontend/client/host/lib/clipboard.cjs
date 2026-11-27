"use strict";

// Clipboard writes are a local desktop capability.  Keeping validation in a
// tiny module makes the main-process boundary independently testable.
const MAX_CLIPBOARD_TEXT = 256 * 1024;

function writeClipboard(clipboard, value) {
  if (typeof value !== "string" || value.length > MAX_CLIPBOARD_TEXT) {
    throw new TypeError("只允许复制不超过 256 KB 的文字。");
  }
  clipboard.writeText(value);
  return { written: true };
}

module.exports = { MAX_CLIPBOARD_TEXT, writeClipboard };
