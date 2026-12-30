// An entry for the calendar: as a file that every calendar can take in, and as an address for Google's.

const LONGEST_LINE = 74;

const pad = number => String(number).padStart(2, "0");

const inUtc = time => new Date(time).toISOString().replace(/[-:]|\.\d{3}/g, "");
const asDay = time => {
  const day = new Date(time);
  return `${day.getFullYear()}${pad(day.getMonth() + 1)}${pad(day.getDate())}`;
};

const escaped = text => text.replace(/[\\;,]/g, "\\$&").replace(/\r?\n/g, "\\n");

function folded(line) {
  // No line may be longer than 75 bytes. The next ones begin with a space.
  const bytes = new TextEncoder();
  const lines = [""];
  for (const sign of line) {
    if (bytes.encode(lines.at(-1) + sign).length > LONGEST_LINE) lines.push(" ");
    lines[lines.length - 1] += sign;
  }
  return lines.join("\r\n");
}

export function calendarFile({title, start, end, isAllDay, place, notes, alarm}, now = Date.now()) {
  // start and end in milliseconds. alarm: how many minutes before it rings, or null
  const lines = [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jarvis//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "BEGIN:VEVENT",
    `UID:${crypto.randomUUID()}`, `DTSTAMP:${inUtc(now)}`,
    ...(isAllDay ? [`DTSTART;VALUE=DATE:${asDay(start)}`, `DTEND;VALUE=DATE:${asDay(end)}`]
      : [`DTSTART:${inUtc(start)}`, `DTEND:${inUtc(end)}`]),
    `SUMMARY:${escaped(title)}`,
    ...(place ? [`LOCATION:${escaped(place)}`] : []),
    ...(notes ? [`DESCRIPTION:${escaped(notes)}`] : []),
    ...(alarm == null ? [] : ["BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${escaped(title)}`, `TRIGGER:-PT${alarm}M`,
      "END:VALARM"]),
    "END:VEVENT", "END:VCALENDAR", "",
  ];
  return new File([lines.map(folded).join("\r\n")], "jarvis.ics", {type: "text/calendar"});
}

export function googleAddress({title, start, end, isAllDay, place, notes}) {
  const as = isAllDay ? asDay : inUtc;
  const parts = {action: "TEMPLATE", text: title, dates: `${as(start)}/${as(end)}`, location: place, details: notes};
  const query = Object.entries(parts).filter(([, value]) => value)
    .map(([name, value]) => `${name}=${encodeURIComponent(value)}`).join("&");
  return `https://calendar.google.com/calendar/render?${query}`;
}
