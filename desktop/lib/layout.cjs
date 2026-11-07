"use strict";

const SIDEBAR = 240;
const HEADER = 76;
function contentBounds(width, height) {
  if (![width, height].every((value) => Number.isSafeInteger(value) && value > 0)) {
    throw new Error("Invalid native content dimensions");
  }
  return { x: Math.min(SIDEBAR, width), y: Math.min(HEADER, height),
    width: Math.max(0, width - SIDEBAR), height: Math.max(0, height - HEADER) };
}
module.exports = { contentBounds, SIDEBAR, HEADER };
