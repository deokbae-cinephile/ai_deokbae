/** '2027-01-04' → '1월 4일까지' */
export const until = (due: string | null | undefined) => {
  const [, month, day] = (due ?? '').split('-').map(Number)
  return month && day ? `(${month}월 ${day}일까지)` : ''
}
