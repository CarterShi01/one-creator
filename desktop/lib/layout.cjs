"use strict";

const SIDEBAR = 224;
const HEADER = 48;
function contentBounds(width, height) {
  if (![width, height].every((value) => Number.isSafeInteger(value) && value > 0)) {
    throw new Error("Invalid native content dimensions");
  }
  return { x: 0, y: Math.min(HEADER, height),
    width, height: Math.max(0, height - HEADER) };
}
module.exports = { contentBounds, SIDEBAR, HEADER };
