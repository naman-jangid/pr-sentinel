"use strict";

// Checks that a prebuilt binary exists for this platform and prints a hint otherwise.
const fs = require("fs");
const path = require("path");

const target = `${process.platform}-${process.arch}`;
const binary = path.join(__dirname, "..", "prebuilds", target, "pixelweave.node");

if (!fs.existsSync(binary)) {
  console.warn(`pixelweave-native: no prebuilt binary for ${target}; resizing will be unavailable.`);
}
