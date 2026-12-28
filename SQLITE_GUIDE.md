# Managing BijliSamajh data

The default file is `instance/bijlisamajh.db`. Check `DATABASE_PATH` if your launch configuration overrides it. The app initializes the schema on startup. Use Register for accounts, Upload → Review → Confirm for bills and Meter tracker for dated cumulative readings. These paths maintain account ownership and keep the bill columns and JSON payload together.

## View records

For local administration, stop the app and open a backup copy in DB Browser for SQLite. Choose Browse Data and select verified_bills or meter_readings. In Execute SQL, replace 1 with the intended account ID.

```sql
SELECT id, billing_month, previous_reading, current_reading, reported_units,
       current_reading - previous_reading AS register_change, payable_amount
FROM verified_bills WHERE user_id = 1 ORDER BY billing_month DESC;

SELECT timestamp, cumulative_reading
FROM meter_readings WHERE user_id = 1 ORDER BY timestamp DESC;
```

For a solar account the register change may cover only off-peak imports. A blank reported total means unknown.

## Local dashboard monitor

In PowerShell set `$env:DATABASE_MONITOR_ADMINS = 'your-own-account@example.com'` using your registered administrator email before starting Flask in that shell. Sign in and visit /database-monitor. Restrict access to trusted administrators.

## Back up

From the project root, use a new backup filename each time. Store backups privately outside source control.

```powershell
.\.venv\Scripts\python.exe -c "import sqlite3, config, datetime; src=sqlite3.connect('file:'+config.DATABASE_PATH+'?mode=ro',uri=True); dst=sqlite3.connect('instance/backup-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.db'); src.backup(dst); dst.close(); src.close()"
```
