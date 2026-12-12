const { label } = require("../src/format");

test("label returns a string", () => {
  expect(typeof label(new Date("2026-01-01"))).toBe("string");
});
