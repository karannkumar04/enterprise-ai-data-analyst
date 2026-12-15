# Enterprise AI Data Analyst

Upload a CSV or Excel file, check its quality, clean it with your approval, analyse it, ask Claude questions about it, and download PDF or Excel reports.

## Run it on Windows

You need [Python 3.11+](https://www.python.org/downloads/) and [Node.js 20.19+](https://nodejs.org/).

**Double-click `RUN_APP.bat`.** The first time, it installs everything, which takes several minutes. Then it opens http://localhost:8000. Keep the black window open while you use the app.

Everything except the AI assistant works without a key. To turn the assistant on, paste your key after `ANTHROPIC_API_KEY=` in `.env` and start the app again.

## Use MySQL 8

The app starts with a small built-in database (SQLite) so it runs straight away. For real work, switch to MySQL. Datasets already uploaded are not moved across.

1. In `.env`, set `DB_ENGINE=mysql` and choose your own `MYSQL_PASSWORD` and `MYSQL_ROOT_PASSWORD`.
2. Start MySQL, in one of these ways:
   - With Docker Desktop: run `docker compose up -d` in this folder.
   - With MySQL already installed: sign in as root and run the following, using the password from `.env`.
     ```sql
     CREATE DATABASE ai_data_analyst CHARACTER SET utf8mb4;
     CREATE USER 'analyst'@'localhost' IDENTIFIED BY 'your-password';
     GRANT ALL PRIVILEGES ON ai_data_analyst.* TO 'analyst'@'localhost';
     ```
3. Run `RUN_APP.bat` again. It creates the tables.

## Sample data

Upload `sample_data/sales_orders_sample.csv`. It is invented data with deliberate mistakes in it, so every feature has something to show.

On macOS or Linux, use `sh setup.sh` and `sh start.sh` instead.

## Development

Run these in two terminals. Changes appear at http://localhost:5173.

```
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```
```
cd frontend
npm run dev
```

Run the tests:

```
cd backend
.venv\Scripts\python -m pytest
```

Tests use SQLite and need no API key. To run them on MySQL, create an empty database called `ai_data_analyst_test`, give your user access to it, and set `TEST_DB_ENGINE=mysql`. Never point the tests at a database you care about.

`npm run typecheck` checks the frontend types.

## If something goes wrong

| Message | What to do |
|---|---|
| Could not prepare the database | Check that MySQL is running and that the `MYSQL_` values in `.env` match. |
| Port 3306 is already in use (Docker) | MySQL is already installed. Use it, or set `MYSQL_PORT=3307` in `.env`. |
| Access denied, after changing the password with Docker | The first password is stored in the Docker volume. `docker compose down -v` resets it, and **deletes the app's database**. |
| The assistant needs an API key | Add `ANTHROPIC_API_KEY` to `.env` and restart. |
| The model isn't available to this API key | Change `ANTHROPIC_MODEL` in `.env`. |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how it works, the safety rules and what isn't built yet.
