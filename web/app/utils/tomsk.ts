const TIME_ZONE = 'Asia/Tomsk'

const isoDate = new Intl.DateTimeFormat('en-CA', { timeZone: TIME_ZONE })
const isoTime = new Intl.DateTimeFormat('en-GB', {
  timeZone: TIME_ZONE, hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})

/** Дата в Томске: 2027-01-01. */
export function tomskDate(iso: string): string {
  return isoDate.format(new Date(iso))
}

/** Время в Томске: 18:00. */
export function tomskTime(iso: string): string {
  return isoTime.format(new Date(iso))
}

/** Обратно в ISO с томским смещением — то, что ждёт API. */
export function tomskIso(date: string, time: string): string {
  return `${date}T${time}:00+07:00`
}
