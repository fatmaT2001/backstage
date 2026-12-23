const DAY = 24 * 60 * 60 * 1000;

/** "Today", "Yesterday" or a short date such as "Dec 20". */
export function dayLabel(at: string) {
  const startOfToday = new Date().setHours(0, 0, 0, 0);
  const time = new Date(at).getTime();
  if (time >= startOfToday) return "Today";
  if (time >= startOfToday - DAY) return "Yesterday";
  return new Date(at).toLocaleDateString([], { month: "short", day: "numeric" });
}

// Time only for today's messages; the date as well for older ones.
export function messageTime(at: string) {
  const date = new Date(at);
  const today = date.toDateString() === new Date().toDateString();
  return date.toLocaleString([], today ? { hour: "numeric", minute: "2-digit" } : { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export function durationLabel(seconds: number) {
  if (seconds < 60) return "Under a minute";
  return `${Math.floor(seconds / 60)} min`;
}

/** Minutes and seconds, such as "4:05". */
export function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
