"use strict";

const { resize } = require("pixelweave-native");

function thumbnailSize(width, height, max) {
  const scale = Math.min(1, max / Math.max(width, height));
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

function makeThumbnail(buffer, width, height, max) {
  const size = thumbnailSize(width, height, max);
  return resize(buffer, size.width, size.height);
}

module.exports = { thumbnailSize, makeThumbnail };
