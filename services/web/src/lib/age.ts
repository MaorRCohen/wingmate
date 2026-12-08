export const MINIMUM_AGE = 18;
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

/**
 * Whether someone born on `birthDate` (YYYY-MM-DD) is 18 or older on `today`. The same rule as the
 * server's: the age in whole years, counted on the UTC date, and the birthday itself starts the age.
 */
export function isAtLeast18(birthDate: string, today: Date): boolean {
  const match = ISO_DATE.exec(birthDate);
  if (match === null) return false;
  const [birthYear, birthMonth, birthDay] = match.slice(1).map(Number);
  const todayMonth = today.getUTCMonth() + 1;
  const todayDay = today.getUTCDate();
  const birthdayReached =
    todayMonth > birthMonth || (todayMonth === birthMonth && todayDay >= birthDay);
  const age = today.getUTCFullYear() - birthYear - (birthdayReached ? 0 : 1);
  return age >= MINIMUM_AGE;
}
