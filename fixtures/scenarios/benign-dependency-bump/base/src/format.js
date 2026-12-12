const { formatDay } = require("calendar-fmt-kit");

function label(date) {
  return formatDay(date, "short");
}

module.exports = { label };
