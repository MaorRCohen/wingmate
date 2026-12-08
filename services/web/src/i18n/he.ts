// The one dictionary of the app's Hebrew text. Every entry has the three address forms: f (feminine),
// m (masculine) and p (plural, the polite form, the default). The wording comes from the approved
// mockups (wingmate-signup-v3.html and wingmate-settings-ac.html). UI text never ends with a period.
//
// `same` is for text that reads the same in all three forms. It still states all three, so every
// entry is complete and the compiler checks it.

export type Form = "f" | "m" | "p";
export type Forms = Readonly<Record<Form, string>>;

export const FORMS: readonly Form[] = ["f", "m", "p"];

const same = (text: string): Forms => ({ f: text, m: text, p: text });

export const he = {
  // Shared
  brand: same("WINGMATE"),
  aiNotice: same("Wingmate הוא AI, לא מטפל מוסמך"),
  skip: same("דלג"),
  back: same("→ חזרה"),
  next: same("הבא"),
  gotIt: same("הבנתי, ממשיכים"),
  close: same("סגירה"),
  save: same("שמירה"),
  cancel: same("ביטול"),
  remove: same("מחיקה לצמיתות"),
  logout: same("התנתקות"),

  // Help (only inside the app screens)
  helpButton: {
    f: "צריכה עזרה עכשיו",
    m: "צריך עזרה עכשיו",
    p: "צריכים עזרה עכשיו",
  },
  helpTitle: {
    f: "צריכה עזרה עכשיו?",
    m: "צריך עזרה עכשיו?",
    p: "צריכים עזרה עכשיו?",
  },
  helpText: same('ער"ן, עזרה ראשונה נפשית\nאנונימי, חינם, ומתנדבים שהוכשרו להקשיב'),
  helpSite: same('לקבל עזרה באתר ער"ן'),
  helpCall: same("להתקשר ל-1201"),

  // Premium (a demo row: the dialog says there is no purchase yet)
  premiumTitle: same("Wingmate Premium ✨"),
  premiumPerk: same("יותר זמן לדבר בכל שבוע"),
  premiumSoon: same("בקרוב 🤍"),
  premiumDemo: same("כרגע זו גרסת דמו, ופרימיום עוד לא קיים באמת"),

  // Signup, step 1
  signupWelcome: {
    f: "ברוכה הבאה",
    m: "ברוך הבא",
    p: "ברוכים הבאים",
  },
  signupAskForm: same("איך נוח לך שאפנה אלייך?"),
  nameLabel: same("איך לקרוא לך? (רשות)"),
  formFeminine: same("נקבה"),
  formMasculine: same("זכר"),
  formPlural: same("בלי מגדר"),
  continue: same("המשך"),
  haveAccount: same("כבר יש לי חשבון"),
  goLogin: same("להתחבר"),

  // Signup, step 2
  signupStepTitle: same("עוד רגע מתחילים"),
  emailLabel: same("אימייל"),
  passwordLabel: same("סיסמה (לפחות 8 תווים)"),
  birthLabel: same("תאריך לידה"),
  birthDay: same("יום"),
  birthMonth: same("חודש"),
  birthYear: same("שנה"),
  birthNotChosen: same("לא נבחר"),
  showPassword: same("להציג סיסמה"),
  hidePassword: same("להסתיר סיסמה"),
  ageConfirm: same("אני מעל גיל 18"),
  agreeFirst: {
    f: "קראתי ואני מסכימה ל",
    m: "קראתי ואני מסכים ל",
    p: "קראתי ואני מסכימים ל",
  },
  terms: same("תנאי השימוש"),
  andTo: same("ול"),
  privacy: same("פרטיות"),
  reminders: same("תזכורות עדינות במייל (רשות, אפשר לכבות בכל רגע)"),
  start: same("להתחיל"),
  signupCaution: same("חשוב לזכור! Wingmate הוא AI, לא מטפל מוסמך"),

  // Login
  loginTitle: same("שמח לראות\nאותך שוב"),
  loginSubmit: same("להתחבר"),
  newHere: same("חדשים כאן?"),
  signUpLink: same("להירשם"),
  passwordPlain: same("סיסמה"),

  // Validation and server errors (shown in Hebrew)
  errorGeneric: same("משהו השתבש, נסו שוב"),
  errorNetwork: same("אין חיבור לשרת, נסו שוב"),
  errorInvalidLogin: same("האימייל או הסיסמה לא נכונים"),
  errorEmailTaken: same("כבר יש חשבון עם האימייל הזה"),
  errorTooYoung: same("Wingmate מיועד למי שמעל גיל 18"),
  errorIncorrectEntry: same("הסיסמה לא נכונה"),
  errorUnavailable: same("השירות לא זמין כרגע, נסו שוב בעוד רגע"),
  errorDeleting: same("החשבון נמחק כרגע"),
  errorPremium: same("האפשרות הזו לא זמינה כאן"),
  errorSession: same("צריך להתחבר שוב"),
  errorValidation: same("בדקו את הפרטים ונסו שוב"),
  errorEmail: same("נא להזין אימייל תקין"),
  errorPasswordShort: same("הסיסמה צריכה להיות לפחות 8 תווים"),
  errorBirthDate: same("נדרש תאריך לידה"),
  errorAge: same("נדרש לאשר שאתם מעל גיל 18"),
  errorTerms: same("נדרש לאשר את התנאים"),

  // Tutorial (after signup, skippable on every card)
  tourIntroTitle: same("נעים להכיר,\nאני Wingmate"),
  tourIntroBody: {
    f: "אני אהיה החבר והאוזן הקשבת שלך\nאהיה כאן איתך גם ברגעים הקשים, ואדאג שלא תלכי לאיבוד בתוך כל התקופה הזו 🤍",
    m: "אני אהיה החבר והאוזן הקשבת שלך\nאהיה כאן איתך גם ברגעים הקשים, ואדאג שלא תלך לאיבוד בתוך כל התקופה הזו 🤍",
    p: "אני אהיה החבר והאוזן הקשבת שלך\nאהיה כאן איתך גם ברגעים הקשים, ואדאג שלא תלכו לאיבוד בתוך כל התקופה הזו 🤍",
  },
  tourTabsTitle: same("אז איך נדבר?"),
  tabChat: same("שיחה"),
  tabMe: same("אני לפני הכל"),
  tabJourney: same("המסע שלי"),
  tabSettings: same("הגדרות"),
  mainNav: same("ניווט ראשי"),
  chatSub: same("נשארו לך 45 דקות השבוע"),
  chatCta: same("להמשיך לדבר"),
  chatTip: {
    f: 'כאן מדברים איתי, לוחצים "להתחיל לדבר" ותמיד רואים כמה דקות נשארו לך השבוע',
    m: 'כאן מדברים איתי, לוחצים "להתחיל לדבר" ותמיד רואים כמה דקות נשארו לך השבוע',
    p: 'כאן מדברים איתי, לוחצים "להתחיל לדבר" ותמיד רואים כמה דקות נשארו לכם השבוע',
  },
  meSub: same("עוד 3 שאלות להיכרות"),
  meCta: same("להמשיך את ההיכרות"),
  meTip: {
    f: 'כאן אני לומד להכיר אותך, ואת יכולה לראות כל מה שאני זוכר עלייך\nהמידע שלך שמור אצלנו ולא נמכר לאף אחד, ותמיד אפשר למחוק הכל בהגדרות',
    m: 'כאן אני לומד להכיר אותך, ואתה יכול לראות כל מה שאני זוכר עליך\nהמידע שלך שמור אצלנו ולא נמכר לאף אחד, ותמיד אפשר למחוק הכל בהגדרות',
    p: 'כאן אני לומד להכיר אתכם, ואתם יכולים לראות כל מה שאני זוכר עליכם\nהמידע שלכם שמור אצלנו ולא נמכר לאף אחד, ותמיד אפשר למחוק הכל בהגדרות',
  },
  journeySub: same("3 שבועות יחד"),
  journeyCta: same("לראות את הדרך"),
  journeyTip: {
    f: "כאן רואים את הדרך שעשית: שיחות קודמות, איך הרגשת לאורך השבועות וסיכום לכל שבוע",
    m: "כאן רואים את הדרך שעשית: שיחות קודמות, איך הרגשת לאורך השבועות וסיכום לכל שבוע",
    p: "כאן רואים את הדרך שעשיתם: שיחות קודמות, איך הרגשתם לאורך השבועות וסיכום לכל שבוע",
  },
  settingsSub: same("העולם שלי · הדמות שלי"),
  settingsCta: same("לשנות"),
  settingsTip: same("כאן בוחרים עולם, דמות, לשון פנייה ותזכורות"),
  tourQuestionsTitle: {
    f: "בואי נתחיל להכיר",
    m: "בוא נתחיל להכיר",
    p: "בואו נתחיל להכיר",
  },
  tourQuestionsSub: same("5 שאלות קצרות להיכרות ומתחילים :)"),
  tourQuestionsSeen: {
    f: 'ב"מה Wingmate יודע עליי" תוכלי לראות שאני באמת מקשיב לך 🤍',
    m: 'ב"מה Wingmate יודע עליי" תוכל לראות שאני באמת מקשיב לך 🤍',
    p: 'ב"מה Wingmate יודע עליי" תוכלו לראות שאני באמת מקשיב לכם 🤍',
  },
  tourQuestionsLoading: same("טוענים את השאלות"),
  tourQuestionsError: same("לא הצלחנו לטעון את השאלות כרגע"),

  // App screens
  greetingMorning: same("בוקר טוב"),
  greetingNoon: same("צהריים טובים"),
  greetingEvening: same("ערב טוב"),
  greetingNight: same("לילה טוב"),
  minutesLeft: same("נשארו לך {minutes} דקות השבוע"),
  noMinutesLeft: same("לא נשארו דקות השבוע"),
  talkCta: same("להתחיל לדבר"),
  soon: same("בקרוב"),
  meTitle: same("אני לפני הכל"),
  journeyTitle: same("המסע שלי"),

  // Settings
  settingsTitle: same("הגדרות"),
  worldCardLabel: same("העולם שלי"),
  worldAurora: same("זוהר צפוני"),
  worldHolographic: same("הולוגרפי"),
  worldBioluminescent: same("ביולומינסנטי"),
  worldPearlPink: same("פנינה ורודה"),
  worldLilacNebula: same("ערפילית לילך"),
  worldSkyGlass: same("זכוכית שמיים"),
  avatarTitle: same("הדמות שלי"),
  avatarSoon: same("החיות מגיעות בקרוב"),
  nameRow: same("איך לקרוא לך"),
  nameEmpty: same("להוסיף שם"),
  nameInput: same("השם שלך"),
  addressRow: same("לשון פנייה"),
  remindersRow: same("תזכורות במייל"),
  premiumRow: same("Premium ✨"),
  premiumDetails: same("לפרטים"),
  termsRow: same("תנאי שימוש ופרטיות"),
  deleteRow: same("מחיקת החשבון"),
  deleteTitle: same("למחוק את החשבון?"),
  deleteText: {
    f: "כל מה שלמדתי עלייך והשיחות שלנו יימחקו לצמיתות. להמשך, הזיני את הסיסמה",
    m: "כל מה שלמדתי עליך והשיחות שלנו יימחקו לצמיתות. להמשך, הזן את הסיסמה",
    p: "כל מה שלמדתי עליכם והשיחות שלנו יימחקו לצמיתות. להמשך, הזינו את הסיסמה",
  },

  // Terms
  termsTitle: same("תנאי שימוש ופרטיות"),
  termsLoading: same("טוענים את התנאים"),
  termsError: same("לא הצלחנו לטעון את התנאים כרגע"),
} as const;

// The month names, from January, for the birth date wheels (the same in all three forms).
export const MONTH_NAMES = [
  "ינואר",
  "פברואר",
  "מרץ",
  "אפריל",
  "מאי",
  "יוני",
  "יולי",
  "אוגוסט",
  "ספטמבר",
  "אוקטובר",
  "נובמבר",
  "דצמבר",
] as const;

export type Key = keyof typeof he;

/** The text for a key in one form. {name} placeholders are replaced by the values given. */
export function translate(key: Key, form: Form, values?: Record<string, string | number>): string {
  let text: string = he[key][form];
  if (values) {
    for (const [name, value] of Object.entries(values)) {
      text = text.replaceAll(`{${name}}`, String(value));
    }
  }
  return text;
}
