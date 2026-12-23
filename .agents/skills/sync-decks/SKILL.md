---
name: sync-decks
description: >
  Synchronize multilingual Marp presentation decks (`ru.md` and `he.md`) from
  the canonical English source of truth (`presentations/*/en.md`), preserving
  the decoupled design-token theme (`tokens.css` + `theme.css`), local fonts,
  slide count, links, and strict RTL/BiDi isolation for Hebrew.
---

# Skill: Multilingual Presentation Sync (`sync-decks`)

## Canonical Source of Truth
- `presentations/blueprint/en.md` and `presentations/israel-legaltech/en.md` are the **only canonical masters**.
- Never edit structure or facts solely in `ru.md` or `he.md`; update `en.md` first, then run this skill.
- Visual restyling (e.g., exported from Lovable) goes exclusively into `presentations/tokens.css` and `presentations/fonts/` — never hardcode colors or font families inside `.md` slides.

## Workflow

1. **Inspect Changes:**
   - If `ru.md` or `he.md` already exist, inspect `git diff presentations/*/en.md` to apply targeted updates.
   - If they do not exist yet, translate from the complete `en.md` master.

2. **Preserve Structural Parity & Attribution:**
   - Keep the exact same number of slides (`---` separators) and `theme: case-blueprint`.
   - Preserve all external URLs (e.g., Odcanit MCP YouTube link, GitHub repository link) and technical paths verbatim.
   - Always preserve the copyright notice (`© 2026 Leonid Klimanovsky`), clickable GitHub repository link, and `CC BY 4.0` license notice in `footer:` and on Slide 6.
   - Keep `header:` and `footer:` translated cleanly in the target language.

3. **Russian (`ru.md`) Layout Rules:**
   - Russian copy tends to run 20–30% longer than English. Keep bullets crisp so no slide overflows `1280x720`.
   - Add `<!-- _class: compact -->` on dense table slides if needed.

4. **Hebrew (`he.md`) RTL & BiDi Rules (MANDATORY):**
   - Add `class: rtl` in the global YAML frontmatter so every slide renders right-to-left.
   - On Slide 1 (title slide), use `<!-- _class: lead rtl -->` (combining both classes).
   - On any compact slide, use `<!-- _class: compact rtl -->`.
   - Wrap every English technical term, filename, command, MCP endpoint, or ID in backticks (e.g., `` `AGENTS.md` ``, `` `rg` ``, `` `ai.od.co.il/mcp` ``) so `theme.css` automatically isolates LTR direction (`direction: ltr; unicode-bidi: isolate;`).
   - Keep ASCII architecture diagrams inside fenced code blocks (which stay LTR) OR rewrite diagram labels cleanly into RTL-friendly structured blocks/tables.
   - Use natural, professional Israeli legal Hebrew (`נט המשפט`, `עודכנית`, `חיסיון עורך דין-לקוח`, `גילוי דעת את/60/24`, `מידע מוגבל`, `תמליל מכונה`).

5. **Build & Verify Locally (Never Commit `dist/`):**
   - Pass BOTH theme files to Marp CLI with `--allow-local-files` so `tokens.css` and `../fonts/*.woff2` resolve properly:
     ```bash
     mkdir -p dist
     for lang in en ru he; do
       npx --yes @marp-team/marp-cli \
         --theme-set presentations/tokens.css \
         --theme-set presentations/theme.css \
         --allow-local-files --pdf \
         "presentations/blueprint/${lang}.md" \
         -o "dist/architecture-blueprint-${lang}.pdf"
       npx --yes @marp-team/marp-cli \
         --theme-set presentations/tokens.css \
         --theme-set presentations/theme.css \
         --allow-local-files --pdf \
         "presentations/israel-legaltech/${lang}.md" \
         -o "dist/israel-legaltech-boutique-${lang}.pdf"
     done
     ```
   - Verify every built PDF has **exactly 6 pages** (zero overflow). Delete `dist/` before committing.
