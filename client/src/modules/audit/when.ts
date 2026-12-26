/** The day and the exact time of a line, in the user's own time zone. */
const DAY = new Intl.DateTimeFormat("en-IN", {
  day: "2-digit",
  month: "short",
  year: "numeric",
});
const TIME = new Intl.DateTimeFormat("en-IN", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

export const day = (at: number) => DAY.format(at);
export const time = (at: number) => TIME.format(at);
