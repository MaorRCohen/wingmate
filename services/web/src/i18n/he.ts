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
  skip: {
    f: "דלגי",
    m: "דלג",
    p: "דלגו",
  },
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
  signupAskForm: {
    f: "איך נוח לך שאפנה אלייך?",
    m: "איך נוח לך שאפנה אליך?",
    p: "איך נוח לכם שאפנה אליכם?",
  },
  nameLabel: {
    f: "איך לקרוא לך? (רשות)",
    m: "איך לקרוא לך? (רשות)",
    p: "איך לקרוא לכם? (רשות)",
  },
  formFeminine: same("נקבה"),
  formMasculine: same("זכר"),
  formPlural: same("בלי מגדר"),
  continue: {
    f: "המשיכי",
    m: "המשך",
    p: "המשיכו",
  },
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
  loginTitle: {
    f: "שמח לראות\nאותך שוב",
    m: "שמח לראות\nאותך שוב",
    p: "שמח לראות\nאתכם שוב",
  },
  loginSubmit: same("להתחבר"),
  newHere: {
    f: "חדשה כאן?",
    m: "חדש כאן?",
    p: "חדשים כאן?",
  },
  signUpLink: same("להירשם"),
  passwordPlain: same("סיסמה"),

  // Validation and server errors (shown in Hebrew)
  errorGeneric: {
    f: "משהו השתבש, נסי שוב",
    m: "משהו השתבש, נסה שוב",
    p: "משהו השתבש, נסו שוב",
  },
  errorNetwork: {
    f: "אין חיבור לשרת, נסי שוב",
    m: "אין חיבור לשרת, נסה שוב",
    p: "אין חיבור לשרת, נסו שוב",
  },
  errorInvalidLogin: same("האימייל או הסיסמה לא נכונים"),
  errorEmailTaken: same("כבר יש חשבון עם האימייל הזה"),
  errorTooYoung: same("Wingmate מיועד למי שמעל גיל 18"),
  errorIncorrectEntry: same("הסיסמה לא נכונה"),
  errorUnavailable: {
    f: "השירות לא זמין כרגע, נסי שוב בעוד רגע",
    m: "השירות לא זמין כרגע, נסה שוב בעוד רגע",
    p: "השירות לא זמין כרגע, נסו שוב בעוד רגע",
  },
  errorDeleting: same("החשבון נמחק כרגע"),
  errorPremium: same("האפשרות הזו לא זמינה כאן"),
  errorSession: {
    f: "צריכה להתחבר שוב",
    m: "צריך להתחבר שוב",
    p: "צריכים להתחבר שוב",
  },
  errorValidation: {
    f: "בדקי את הפרטים ונסי שוב",
    m: "בדוק את הפרטים ונסה שוב",
    p: "בדקו את הפרטים ונסו שוב",
  },
  errorEmail: same("נא להזין אימייל תקין"),
  errorPasswordShort: same("הסיסמה צריכה להיות לפחות 8 תווים"),
  errorBirthDate: same("נדרש תאריך לידה"),
  errorAge: {
    f: "נדרש לאשר שאת מעל גיל 18",
    m: "נדרש לאשר שאתה מעל גיל 18",
    p: "נדרש לאשר שאתם מעל גיל 18",
  },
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
  chatSub: {
    f: "נשארו לך {minutes} השבוע",
    m: "נשארו לך {minutes} השבוע",
    p: "נשארו לכם {minutes} השבוע",
  },
  chatCta: same("להתחיל לדבר"),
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
  meTitle: same("אני לפני הכל"),
  journeyTitle: same("המסע שלי"),

  // Talk: the start screen. The first-time and the returning sentence.
  talkFirstBody: {
    f: "זו השיחה הראשונה שלנו, אני כאן להקשיב לכל מה שעובר עלייך",
    m: "זו השיחה הראשונה שלנו, אני כאן להקשיב לכל מה שעובר עליך",
    p: "זו השיחה הראשונה שלנו, אני כאן להקשיב לכל מה שעובר עליכם",
  },
  talkReturnBody: {
    f: "שמח שחזרת. אפשר להמשיך מאיפה שעצרנו או לדבר על משהו חדש",
    m: "שמח שחזרת. אפשר להמשיך מאיפה שעצרנו או לדבר על משהו חדש",
    p: "שמח שחזרתם. אפשר להמשיך מאיפה שעצרנו או לדבר על משהו חדש",
  },
  talkCta: same("להתחיל לדבר"),
  continueCta: same("להמשיך לדבר"),
  retry: same("לנסות שוב"),

  // Minutes: a corner pill, never a big line. The week's word sits apart, so a phone can hide it.
  minutesPill: same("⏳ {minutes} דק'"),
  minutesWeek: same("השבוע"),
  minutesOne: same("דקה אחת"),
  minutesMany: same("{minutes} דקות"),

  // Chat
  listening: {
    f: "מקשיב לך",
    m: "מקשיב לך",
    p: "מקשיב לכם",
  },
  chatEmpty: {
    f: "אפשר לכתוב כל מה שעובר עלייך, אני מקשיב",
    m: "אפשר לכתוב כל מה שעובר עליך, אני מקשיב",
    p: "אפשר לכתוב כל מה שעובר עליכם, אני מקשיב",
  },
  chatPlaceholder: same("לכתוב ל-Wingmate"),
  messageLabel: same("הודעה"),
  send: same("שליחה"),
  chatTooSlow: same("לקח לי יותר מדי זמן לענות, אפשר לשלוח שוב"),
  chatModelBusy: same("משהו השתבש, אפשר לנסות שוב"),
  thinking: same("חושב…"),
  thinkingLong: same("עוד רגע, אני חושב על זה לעומק"),
  thinkingLabel: same("Wingmate חושב"),
  eranDiscreet: same('אם הדברים כבדים עכשיו, ער"ן זמין 24 שעות ביממה בטלפון 1201'),
  newTab: same("בלשונית חדשה"),

  // Chat: pause
  pauseCorner: same("⏸ לסיים לבינתיים"),
  pauseTitle: same("לסיים את השיחה לבינתיים?"),
  pauseText: {
    f: "הדקות שנשארו שמורות לך, ואפשר להמשיך מאיפה שעצרנו מתי שנוח לך",
    m: "הדקות שנשארו שמורות לך, ואפשר להמשיך מאיפה שעצרנו מתי שנוח לך",
    p: "הדקות שנשארו שמורות לכם, ואפשר להמשיך מאיפה שעצרנו מתי שנוח לכם",
  },
  pauseConfirm: same("לסיים"),
  pauseStay: same("להישאר"),
  byeTitle: same("נדבר בפעם הבאה 🤍"),
  byeText: {
    f: "שמרתי את מה שדיברנו. נשארו לך {minutes} השבוע, ואפשר לחזור מתי שנוח לך",
    m: "שמרתי את מה שדיברנו. נשארו לך {minutes} השבוע, ואפשר לחזור מתי שנוח לך",
    p: "שמרתי את מה שדיברנו. נשארו לכם {minutes} השבוע, ואפשר לחזור מתי שנוח לכם",
  },

  // Chat: the 10-minute notice (once a week) and the week's end
  timeNotice: same("עוד {minutes} השבוע 💙 אם יש צורך בעוד זמן, אפשר לעבור ל"),
  timeNoticeShort: same("עוד {minutes} השבוע 💙"),
  premiumLink: same("Premium"),
  weekEndTitle: {
    f: "איזה כיף שטוב לך כאן 💙",
    m: "איזה כיף שטוב לך כאן 💙",
    p: "איזה כיף שטוב לכם כאן 💙",
  },
  weekEndBody: same("הדקות החינמיות של השבוע הסתיימו. אם רוצים להמשיך כבר עכשיו, אפשר לקבל עוד זמן עם"),
  weekEndWhen: same("נתראה ביום {day} 🌙"),

  // Chat: research (the 📖 card under a reply)
  researchSource: same("מקור מחקר"),
  researchLink: same("למחקר המקורי ↗"),
  evidenceHigh: same("ראיות גבוהות"),
  evidenceMedium: same("ראיות בינוניות"),
  evidenceLow: same("ראיות מוגבלות"),

  // Chat: the stop screen (a risk sign) and the 0-10 check-in
  stopTitle: {
    f: "אני ממש שמח שסיפרת לי 🤍",
    m: "אני ממש שמח שסיפרת לי 🤍",
    p: "אני ממש שמח שסיפרתם לי 🤍",
  },
  stopBody: {
    f: "מה שעובר עלייך נשמע כבד מאוד, ותמיכה מאדם אמיתי זמינה עכשיו. אני AI, ולכן אני עוצר את השיחה שלנו לרגע",
    m: "מה שעובר עליך נשמע כבד מאוד, ותמיכה מאדם אמיתי זמינה עכשיו. אני AI, ולכן אני עוצר את השיחה שלנו לרגע",
    p: "מה שעובר עליכם נשמע כבד מאוד, ותמיכה מאדם אמיתי זמינה עכשיו. אני AI, ולכן אני עוצר את השיחה שלנו לרגע",
  },
  eranTitle: same('ער"ן · עזרה ראשונה נפשית'),
  eranSub: same("חינם, אנונימי, 24 שעות ביממה"),
  eranChat: same("לצ'אט עם ער\"ן"),
  stopReadyHint: same("כשיהיה נוח, אפשר לחזור לשיחה. אני כאן"),
  stopReady: {
    f: "אני מוכנה לחזור",
    m: "אני מוכן לחזור",
    p: "מוכנים לחזור",
  },
  scaleQuestion: {
    f: "עד כמה את מרגישה בטוחה עכשיו?",
    m: "עד כמה אתה מרגיש בטוח עכשיו?",
    p: "עד כמה אתם מרגישים בטוחים עכשיו?",
  },
  scaleLabel: same("ציון מ-0 עד 10"),
  scaleLow: same("0 · בכלל לא"),
  scaleHigh: same("10 · לגמרי"),
  helpThanksTitle: {
    f: "תודה שאמרת את האמת 🤍",
    m: "תודה שאמרת את האמת 🤍",
    p: "תודה שאמרתם את האמת 🤍",
  },
  helpThanksBody: {
    f: "עכשיו אדם אמיתי יכול לעזור לך יותר ממני",
    m: "עכשיו אדם אמיתי יכול לעזור לך יותר ממני",
    p: "עכשיו אדם אמיתי יכול לעזור לכם יותר ממני",
  },
  retryLater: same("לנסות שוב מאוחר יותר"),
  carefulTitle: {
    f: "תודה ששיתפת 🤍",
    m: "תודה ששיתפת 🤍",
    p: "תודה ששיתפתם 🤍",
  },
  carefulBody: same('נחזור לדבר, לאט ובעדינות. ער"ן תמיד זמין אם יהיה צורך'),
  normalTitle: same("שמח לשמוע 🤍"),
  normalBody: same("אפשר לחזור לשיחה"),
  backToChat: same("לחזור לשיחה"),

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
  avatarOrb: same("הבועה"),
  avatarLion: same("אריה"),
  avatarLioness: same("לביאה"),
  avatarDolphin: same("דולפין"),
  avatarParrot: same("תוכי"),
  avatarDog: same("כלב"),
  avatarCat: same("חתול"),
  avatarRabbit: same("ארנב"),
  avatarOwl: same("ינשוף"),
  avatarTurtle: same("צב"),
  avatarHorse: same("סוס"),
  avatarPenguin: same("פינגווין"),
  avatarTouchLion: same("לגעת באריה"),
  avatarTouchLioness: same("לגעת בלביאה"),
  avatarTouchDolphin: same("לגעת בדולפין"),
  avatarTouchParrot: same("לגעת בתוכי"),
  avatarTouchDog: same("לגעת בכלב"),
  avatarTouchCat: same("לגעת בחתול"),
  avatarTouchRabbit: same("לגעת בארנב"),
  avatarTouchOwl: same("לגעת בינשוף"),
  avatarTouchTurtle: same("לגעת בצב"),
  avatarTouchHorse: same("לגעת בסוס"),
  avatarTouchPenguin: same("לגעת בפינגווין"),
  nameRow: {
    f: "איך לקרוא לך",
    m: "איך לקרוא לך",
    p: "איך לקרוא לכם",
  },
  nameEmpty: same("להוסיף שם"),
  nameInput: {
    f: "השם שלך",
    m: "השם שלך",
    p: "השם שלכם",
  },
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

  // Me (אני לפני הכל): the questionnaire, then what the assistant knows
  loadingText: same("טוענים"),
  meInnerQuestions: same("השאלון"),
  meInnerMemories: same("מה Wingmate יודע עליי"),
  meAnsweredLine: {
    f: "ענית על {count} מתוך {total} · בקצב שלך",
    m: "ענית על {count} מתוך {total} · בקצב שלך",
    p: "עניתם על {count} מתוך {total} · בקצב שלכם",
  },
  questionCounter: same("שאלה {order} מתוך {total}"),
  answerPlaceholder: same("אפשר לכתוב כמה מילים או יותר, איך שנוח"),
  answerLabel: same("התשובה שלי"),
  prevQuestion: same("→ שאלה קודמת"),
  prevQuestionShort: same("→ קודמת"),
  nextQuestion: same("שאלה הבאה ←"),
  nextQuestionShort: same("הבאה ←"),
  saveAnswer: same("לשמור"),
  answerSaved: same("✓ נשמר"),
  editAnswerLabel: same("לערוך את התשובה"),
  answerEditField: same("עריכת התשובה"),
  answersToggle: same("התשובות שלי ({count})"),
  questionnaireDone: {
    f: "ענית על כל השאלות, תודה 🤍",
    m: "ענית על כל השאלות, תודה 🤍",
    p: "עניתם על כל השאלות, תודה 🤍",
  },
  privacyNote: {
    f: "🔒 המידע שלך שמור אצלנו ולא נמכר לאף אחד. כאן אפשר לתקן או למחוק כל דבר",
    m: "🔒 המידע שלך שמור אצלנו ולא נמכר לאף אחד. כאן אפשר לתקן או למחוק כל דבר",
    p: "🔒 המידע שלכם שמור אצלנו ולא נמכר לאף אחד. כאן אפשר לתקן או למחוק כל דבר",
  },
  memoriesEmpty: same("עוד לא שמרתי שום דבר. אחרי שנדבר, מה שאני לומד יופיע כאן"),
  editMemory: same("לערוך"),
  deleteMemory: same("למחוק"),
  memoryEditLabel: same("עריכת הזיכרון"),
  memoryDeleted: same("נמחק"),
  // The source chip of a memory, by where the server says it came from (see memorySource.ts)
  memorySourceConversation: same("🧠 הבנתי מהשיחה"),
  memorySourceUser: {
    f: "💬 סיפרת לי בשיחה",
    m: "💬 סיפרת לי בשיחה",
    p: "💬 סיפרתם לי בשיחה",
  },
  memorySourceEdited: {
    f: "✏️ תיקנת",
    m: "✏️ תיקנת",
    p: "✏️ תיקנתם",
  },

  // Journey (המסע שלי): the trail, and one week
  journeyLead: {
    f: "כל נקודה בשביל היא שבוע שעברת, וכל דגל הוא צעד שעשית",
    m: "כל נקודה בשביל היא שבוע שעברת, וכל דגל הוא צעד שעשית",
    p: "כל נקודה בשביל היא שבוע שעברתם, וכל דגל הוא צעד שעשיתם",
  },
  youAreHere: { f: "את כאן", m: "אתה כאן", p: "אתם כאן" },
  thisWeekDates: same("השבוע · {dates}"),
  weekNumber: same("שבוע {number}"),
  weekDeletedLabel: same("השיחות נמחקו"),
  milestoneStart: same("ההתחלה"),
  milestoneStartSub: {
    f: "הצטרפת ל-Wingmate",
    m: "הצטרפת ל-Wingmate",
    p: "הצטרפתם ל-Wingmate",
  },
  milestoneFirstTalk: same("השיחה הראשונה"),
  milestoneTenAnswers: {
    f: "ענית על 10 שאלות",
    m: "ענית על 10 שאלות",
    p: "עניתם על 10 שאלות",
  },
  milestoneTask: same("משימה קטנה הושלמה"),
  backToJourney: same("→ חזרה למסלול"),

  // The progress email card, above the trail. Three states: before four talk weeks, eligible, sent.
  progressEmailTitle: same("מייל התקדמות"),
  progressEmailNotYet: {
    f: "אחרי 4 שבועות של שיחות אשלח לך דוח על החוזקות שלך, השיחות והמשימות שקבענו יחד",
    m: "אחרי 4 שבועות של שיחות אשלח לך דוח על החוזקות שלך, השיחות והמשימות שקבענו יחד",
    p: "אחרי 4 שבועות של שיחות אשלח לכם דוח על החוזקות שלכם, השיחות והמשימות שקבענו יחד",
  },
  progressEmailHolds: {
    f: "במייל יהיו החוזקות שלך, השיחות, והמשימות שקבענו יחד",
    m: "במייל יהיו החוזקות שלך, השיחות, והמשימות שקבענו יחד",
    p: "במייל יהיו החוזקות שלכם, השיחות, והמשימות שקבענו יחד",
  },
  progressEmailButton: {
    f: "שלחי לי מייל התקדמות",
    m: "שלח לי מייל התקדמות",
    p: "שלחו לי מייל התקדמות",
  },
  progressEmailSending: same("שולחים את המייל"),
  progressEmailConsent: {
    f: "המייל נשלח לכתובת שלך ועשוי לכלול מידע מהשיחות",
    m: "המייל נשלח לכתובת שלך ועשוי לכלול מידע מהשיחות",
    p: "המייל נשלח לכתובת שלכם ועשוי לכלול מידע מהשיחות",
  },
  progressEmailSent: {
    f: "המייל בדרך אלייך",
    m: "המייל בדרך אליך",
    p: "המייל בדרך אליכם",
  },
  progressEmailNext: same("הבא יגיע אחרי עוד 4 שבועות של שיחות"),
  progressEmailError: same("לא הצלחנו לשלוח את המייל כרגע"),
  progressEmailLoadError: same("לא הצלחנו לטעון את המייל כרגע"),
  progressEmailRetry: same("לנסות שוב"),

  weekSummaryTitle: same("סיכום השבוע"),
  summaryFeelings: {
    f: "איך הרגשת",
    m: "איך הרגשת",
    p: "איך הרגשתם",
  },
  summaryTask: {
    f: "הצעד הקטן שבחרת",
    m: "הצעד הקטן שבחרת",
    p: "הצעד הקטן שבחרתם",
  },
  taskDone: {
    f: "✓ עשית את זה",
    m: "✓ עשית את זה",
    p: "✓ עשיתם את זה",
  },
  summaryPending: same("הסיכום ייכתב כשהשבוע ייסגר"),
  conversationsTitle: same("השיחות"),
  noConversation: same("אין שיחות בשבוע הזה"),
  weekConversationsDeleted: same("השיחות של השבוע הזה נמחקו"),
  weekNotFound: same("השבוע הזה לא נמצא"),
  deleteConversations: same("🗑 למחוק את השיחות של השבוע"),
  deleteWeekTitle: same("למחוק את השיחות של {range}?"),
  deleteWeekBody: {
    f: "כל ההודעות של השבוע יימחקו לתמיד, ואי אפשר להחזיר אותן\nמה שלמדתי עלייך נשאר ב\"מה Wingmate יודע עליי\", ואפשר למחוק גם שם",
    m: "כל ההודעות של השבוע יימחקו לתמיד, ואי אפשר להחזיר אותן\nמה שלמדתי עליך נשאר ב\"מה Wingmate יודע עליי\", ואפשר למחוק גם שם",
    p: "כל ההודעות של השבוע יימחקו לתמיד, ואי אפשר להחזיר אותן\nמה שלמדתי עליכם נשאר ב\"מה Wingmate יודע עליי\", ואפשר למחוק גם שם",
  },
  deleteWeekConfirm: same("למחוק את השיחות"),
  deleteWeekKeep: same("להשאיר"),
} as const;

// The weekday names, from Sunday, for the day a week resets (Hebrew: "נתראה ביום ראשון").
export const WEEKDAY_NAMES = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"] as const;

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
