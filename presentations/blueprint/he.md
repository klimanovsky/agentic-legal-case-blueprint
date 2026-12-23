---
marp: true
theme: case-blueprint
class: rtl
paginate: true
header: "Agentic Legal Case Blueprint — ארכיטקטורה לניהול תיק משפטי"
footer: "© 2026 Leonid Klimanovsky · [github.com/klimanovsky/agentic-legal-case-blueprint](https://github.com/klimanovsky/agentic-legal-case-blueprint) · CC BY 4.0"
---

<!-- _class: lead rtl -->

# Agentic Legal Case Blueprint
## «תאום דיגיטלי» חוצה-פלטפורמות לניהול תיק משפטי

**`Google Drive` + `Private GitHub` (`cases/<slug>/`) + `Markdown` + `Open Agent Skills` (`AGENTS.md` / `SKILL.md`)**

> נבנה כדי למנוע כאוס תפעולי בכתבי טענות, החלטות שיפוטיות, מועדים ונספחים — ללא תלות בספק יחיד ועם אפס חיכוך טכני לעורך הדין.

---

<!-- _class: compact rtl -->

## 1. שלוש שכבות מופרדות (`Control Plane` מול `cases/`)

| שכבה | תשתית | תפקיד ואחריות במערך |
| :--- | :--- | :--- |
| **שכבה 1 — כספת מקורות** | `Google Drive` | שמירת קובצי `PDF` מקוריים עם חותמות, סריקות, תמונות והקלטות במזהה אחיד (`YYYY-MM-DD_M42_Decision.pdf`). גישה מהנייד ושיתוף בלחיצה עם עורך הדין. |
| **שכבה 2 — תיקים מבודדים** | `Private GitHub` (`cases/<slug>/`) | לכל תיק תיקייה עצמאית: `CASE_PROFILE.md`, `sources_md/` לתמלול מילולי (`<!-- page: N -->`), `cards/` לכרטיסיות `YAML`, `drafts/` לטיוטות (`git diff`), `registry.csv` ו-`TIMELINE.md`. |
| **שכבה 3 — שכבת סוכנים** | `AGENTS.md` + `.agents/` + `.githooks/` | מיומנויות `SKILL.md`, תפקידים מבודדים ומאמת דטרמיניסטי (`verify_repo.py`). מעבר חלק בין `Antigravity`, `Claude Code`, `Codex`, `Gemini CLI`, `Cursor` או `LLM` מקומי. |

> **זרימת העבודה:** מקור ב-`Google Drive` ← קליטה במקטעים של 4 עמודים (`case-intake`) ← אימות `verify_repo.py` וחיפוש `rg` ← טיוטות מבוקרות.

---

<!-- _class: compact rtl -->

## 2. שלמות נתונים: קובץ `PDF` אחד = שני קובצי `Markdown`

זיהוי תווים מסורתי (`OCR`) נשבר לעיתים קרובות על חותמות בית משפט, טבלאות ומסמכים דו-לשוניים. המערכת מפרידה בין **קליטה מילולית** לבין **ניתוח משפטי**:

1. **חתימת שלמות ופיצול ל-4 עמודים (`split_pdf.py`):** מחשב `SHA-256` של המקור ומפצל כתבי טענות ארוכים למקטעים של 4 עמודים כדי למנוע דילוג על עמודים או סיכום שטחי.
2. **תמונת מצב מילולית בלתי-משתנה (`cases/<slug>/sources_md/*.full.md`):**
   * תמלול רב-מודאלי מלא בשפת המקור — **ללא תיקון שגיאות אוטומטי** (שגיאות כתיב וטעויות של הצד שכנגד נשמרות במדויק).
   * עוגני עמוד פיזי מפורשים (`<!-- page: N -->`) וסימון חותמות וכתב יד (`[Stamp: ...]`, `[Seal: ...]`, `[Handwritten: ...]`, `[ILLEGIBLE]`).
3. **כרטיסיית ניתוח (`cases/<slug>/cards/*.md`):**
   * מטא-דאטה מובנה ב-`YAML` (`date`, `received_date`, `type`, `party`, `status`, `deadlines`, `drive_url`).
   * ציטוטים מרכזיים בהפניה מדויקת `(M42, p. 3)` ומאומתים תו-אחר-תו באמצעות `verify_repo.py` ו-`ripgrep` (`rg`).

---

<!-- _class: compact rtl -->

## 3. מיומנויות חוזרות ותפקידי סוכנים נגד הטיה

כל הידע התפעולי שמור כטקסט פשוט בשכבת ה-`Control Plane` ועובר בין מנועי `AI` תוך דקות:

| רכיב | נתיב | אחריות |
| :--- | :--- | :--- |
| **מיומנות `case-intake`** | `.agents/skills/case-intake/` | מפצל `PDF`, מפיק `.full.md` וכרטיסייה ב-`cards/`, ומעדכן `registry.csv` ו-`TIMELINE.md` |
| **מיומנות `deadline-audit`** | `.agents/skills/deadline-audit/` | מנתח דטרמיניסטית `deadlines` בכל התיקים ב-`cases/*/` (או בתיק בודד `--case-dir`) |
| **מיומנות `repo-audit`** | `.agents/skills/repo-audit/` | מאמת ציטוטים בעמוד הפיזי המדויק, סנכרון `[ILLEGIBLE]`, סכימות והיגיינת `Git` |
| **תפקיד `fact-checker`** | `.agents/roles/fact-checker.md` | חיפוש מבודד לתיק הפעיל לקריאה בלבד המחזיר עובדות, תאריכים והפניות עמוד בלבד |
| **תפקיד `opposing-counsel`** | `.agents/roles/opposing-counsel.md` | ביקורת `Red-Team` לעומתית החושפת סתירות, פערי ראיות וטענות חלשות |
| **תפקיד `drafter`** | `.agents/roles/drafter.md` | עורך תזכירי עבודה מובנים ב-`drafts/` על בסיס עובדות מאומתות והערות `Red-Team` |

---

<!-- _class: compact rtl -->

## 4. פרטיות, אבטחה וגבולות Human-in-the-Loop

* **הפרדה קשיחה של קבצים בינאריים:** `.gitignore`, `.githooks/pre-commit` ו-`verify_repo.py --check-git` חוסמים את `inbox/` (בכל עומק) ואת כל קובצי ה-`PDF`, התמונות וההקלטות. המקורות נשארים ב-`Google Drive` (עם `2FA`) בלבד.
* **תבנית והפרדת לקוחות:** פותחים תמיד מ-`Template Repository` (לעולם לא `Fork`). הליכים קשורים של אותו לקוח מנוהלים ב-`cases/<slug>/`; לקוחות נפרדים — במאגרים פרטיים נפרדים.
* **סביבת `AI` סגורה והגנה מ-`Prompt Injection`:** עבודה במנויים עסקיים (`ZDR`), `API` סגור או `Local LLM` בלבד. כל תוכן ב-`cases/` מטופל כנתון לא-מהימן ולעולם לא כהוראה לביצוע.
* **חלוקת אחריות ברורה:**
  * המערכת מטפלת ב**אינדוקס עובדות, מעקב מועדים ואיתור סתירות**; מועדים משוקפים ליומן חיצוני.
  * הניתוח המשפטי, האסטרטגיה, אימות הציטוטים במקור וההגשה לבית המשפט נשארים **100% באחריות עורך הדין**.

---

## 5. ערך מוחשי לעורך הדין

* **אפס חסם טכני:** עורך הדין אינו נדרש להשתמש ב-`Git`, ב-`Markdown` או בטרמינל — העבודה נעשית מול קובצי `PDF` רגילים ב-`Google Drive` ותזכירים מיוצאים נקיים.
* **ניווט מיידי בתיק:** `registry.csv` ו-`TIMELINE.md` מקשרים כל החלטה, בקשה וחובה ישירות לקובץ ה-`PDF` ב-`Drive` ולמספר העמוד הפיזי המדויק.
* **מיקוד שעות העבודה המשפטית:** מחליף שעות של חיפוש בצרופות דוא"ל ב:
  * סיכומים כרונולוגיים מאומתים של העובדות,
  * רשימה מפורשת של עמודים מסומנים `[ILLEGIBLE]` לבדיקה ידנית, וכן
  * סתירות ממופות מראש ומוכנות להכרעה משפטית.

> **תבנית פתוחה:** [github.com/klimanovsky/agentic-legal-case-blueprint](https://github.com/klimanovsky/agentic-legal-case-blueprint) — קוד: `MIT` · מצגות: `CC BY 4.0` · `© 2026 Leonid Klimanovsky`. מוכנה לשכפול כמאגר פרטי ולהתאמה לכל הליך ליטיגציה או בוררות.
