# How it works

```
frontend/             React, TypeScript, Tailwind CSS, Recharts
backend/app/
  routers/            HTTP endpoints
  services/           Datasets, cleaning plans, assistant, reports
  engine/             Parsing, profiling, quality, cleaning, filters, analytics (Pandas, no I/O apart from ingest)
backend/tests/        Automated tests
database/migrations/  MySQL schema, plus a SQLite copy for tests
storage/raw           Original uploads, written once
storage/cleaned       One new CSV per approved cleaning
storage/reports       Generated PDF and Excel files
```

## Data safety

- **Originals are never overwritten.** Files are created in exclusive mode, which fails if the file exists, and raw files are then marked read-only. Cleaning writes a new version.
- **Cleaning is preview, then approve.** A preview saves the plan but no data. Approval works once per plan. The server decides which steps are risky and refuses to run until each risky step is approved by ID, whatever the browser sends.
- **Risky steps** are: removing possible duplicates, removing rows with missing values, clearing invalid values, filling with estimates, removing identical rows when there is no ID column, dates whose day and month order is unclear, and number columns that mix currencies or percentages.
- **Every applied step is logged** with its settings, the number of cells or rows affected, and the versions before and after.
- **Estimates are declared.** Totals that include filled values say so in Analytics, reports and the assistant's context.
- **SQL values are always bound parameters.** Uploads are checked for type, size, structure and unpacked size.
- **Spreadsheet formulas in data stay as text** in Excel reports. CSV downloads put an apostrophe before such text.

## The assistant

Claude receives the question, the column names and types, and a fixed list of read-only tools. The backend runs each tool with Pandas and returns the result. There is no tool that runs code or SQL, or changes data.

Before an answer is shown, each figure in it is compared with the tool results, allowing for rounding and units. If one doesn't match, Claude is asked to correct it once. If it still doesn't match, the answer is withheld and only the calculations are shown. Whole numbers up to 10 without a unit are not checked, because phrases like "the top 3" are common.

This check catches invented figures. It can't prove that a real figure was described correctly, so the calculations are always available under the answer.

**What is sent to Anthropic:** the question and recent conversation, column details including common values, calculated results, and up to 20 example rows at a time if Claude asks for them. The file itself is not sent.

## How values are read

- A column is a number or date column when at least 80% of its filled cells can be read that way. Other cells are reported as invalid and left out of calculations.
- Dates such as 03/04/2025 are read using evidence from the same column. Without evidence, `DATE_DAYFIRST` decides and the column is flagged.
- The quality score is the average of completeness, uniqueness, validity and consistency. Possible duplicates and unusual values are reported but don't lower it.

## Limits

25 MB, 300,000 rows and 200 columns per file by default; change them in `.env`. At 300,000 rows, uploading, suggesting steps and previewing each took about 20 to 25 seconds on a two-core machine. Excel reports include up to 100,000 rows of data.

## Not built yet

- **Sign-in, users and roles.** The server only accepts requests from this computer. Don't put it on a network before adding sign-in.
- Deleting or renaming datasets
- Old `.xls` files
- Scheduled reports, and connecting directly to databases or cloud storage
- Background jobs for very large files
