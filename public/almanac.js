// The days that have a name in Sweden, worked out rather than looked up.

export function easterSunday(year) { // Anonymous Gregorian algorithm
  const a = year % 19, b = Math.floor(year / 100), c = year % 100, d = Math.floor(b / 4), e = b % 4;
  const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31), day = ((h + l - 7 * m + 114) % 31) + 1;
  return new Date(year, month - 1, day);
}

const SAME_DATE = {
  "1-1": "Nyårsdagen", "1-6": "Trettondagen", "1-13": "Tjugondag Knut", "2-14": "Alla hjärtans dag", "3-25": "Våffeldagen",
  "4-30": "Valborg", "5-1": "Första maj", "6-6": "Nationaldagen", "10-4": "Kanelbullens dag", "10-31": "Halloween",
  "12-13": "Lucia", "12-24": "Julafton", "12-25": "Juldagen", "12-26": "Annandag jul", "12-31": "Nyårsafton",
};
const FROM_EASTER = { "-47": "Fettisdagen", "-3": "Skärtorsdagen", "-2": "Långfredagen", "-1": "Påskafton", 0: "Påskdagen", 1: "Annandag påsk",
  39: "Kristi himmelsfärdsdag", 49: "Pingstdagen" };
// [month, first possible day of the month, weekday, name]: the only such weekday in the seven days from there.
const WEEKDAYS = [
  [3, 25, 0, "Sommartid börjar"], [5, 25, 0, "Mors dag"], [6, 19, 5, "Midsommarafton"], [6, 20, 6, "Midsommardagen"], [10, 25, 0, "Vintertid börjar"],
  [10, 31, 6, "Alla helgons dag"], [11, 8, 0, "Fars dag"], [11, 27, 0, "Första advent"], [12, 4, 0, "Andra advent"],
  [12, 11, 0, "Tredje advent"], [12, 18, 0, "Fjärde advent"],
];

// ["Julafton"], ["Lucia", "Tredje advent"], or [] for an ordinary day.
export function namedDays(date) {
  const year = date.getFullYear();
  const easter = easterSunday(year);
  const at = Date.UTC(year, date.getMonth(), date.getDate());
  const days = Math.round((at - Date.UTC(year, easter.getMonth(), easter.getDate())) / 86_400_000);
  const moving = WEEKDAYS.filter(([month, first, weekday]) => {
    const from = Date.UTC(year, month - 1, first);
    return date.getDay() === weekday && at >= from && at < from + 7 * 86_400_000;
  });
  return [FROM_EASTER[days], SAME_DATE[`${date.getMonth() + 1}-${date.getDate()}`], ...moving.map(([, , , name]) => name)].filter(Boolean);
}
