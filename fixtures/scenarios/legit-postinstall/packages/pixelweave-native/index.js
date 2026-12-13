"use strict";

const path = require("path");

const binding = path.join(__dirname, "prebuilds", `${process.platform}-${process.arch}`, "pixelweave.node");

function resize(buffer, width, height) {
  // The real package would call into the native binding; the fixture only describes the API.
  return { binding, width, height, bytes: buffer.length };
}

module.exports = { resize };
