const { thumbnailSize } = require("../src/thumbnail");

test("scales the long edge", () => {
  expect(thumbnailSize(400, 200, 100)).toEqual({ width: 100, height: 50 });
});
