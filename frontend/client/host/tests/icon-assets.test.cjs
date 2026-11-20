"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const { ICON_SIZES, buildIco } = require("../scripts/render-icon.cjs");

const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

function pngSize(bytes) {
  assert(bytes.subarray(0, PNG_SIGNATURE.length).equals(PNG_SIGNATURE), "ICO image is not PNG");
  assert.equal(bytes.subarray(12, 16).toString("ascii"), "IHDR");
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
}

test("the owned Windows icon has every native size without build-time conversion", () => {
  const icon = fs.readFileSync(path.resolve(__dirname, "..", "assets", "oc.ico"));
  assert.equal(icon.readUInt16LE(0), 0);
  assert.equal(icon.readUInt16LE(2), 1);
  assert.equal(icon.readUInt16LE(4), ICON_SIZES.length);
  let expectedOffset = 6 + ICON_SIZES.length * 16;
  const found = [];
  const images = [];
  for (let index = 0; index < ICON_SIZES.length; index += 1) {
    const entry = 6 + index * 16;
    const width = icon.readUInt8(entry) || 256;
    const height = icon.readUInt8(entry + 1) || 256;
    const length = icon.readUInt32LE(entry + 8);
    const offset = icon.readUInt32LE(entry + 12);
    assert.equal(width, height);
    assert.equal(icon.readUInt16LE(entry + 4), 1);
    assert.equal(icon.readUInt16LE(entry + 6), 32);
    assert.equal(offset, expectedOffset);
    const png = icon.subarray(offset, offset + length);
    assert.deepEqual(pngSize(png), [width, height]);
    found.push(width);
    images.push({ size: width, png });
    expectedOffset += length;
  }
  assert.deepEqual(found, ICON_SIZES);
  assert.equal(expectedOffset, icon.length);
  assert(buildIco(images).equals(icon), "the checked-in icon differs from the owned generator format");
});
