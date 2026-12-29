# Backup and rollback

SQLite, documents and snapshots contain plaintext private data. Restrict NTFS permissions to authorised users, enable available Windows device encryption or BitLocker, keep recovery keys separately and store another verified copy on protected offline media. Avoid shared and synced folders. Keep configuration separately protected.

Pause workflows, wait for active work, stop the app and record the Git SHA. Run in the installed repository before upgrade. Substitute your actual database path if using KH_DB. Retain the printed backup path.

~~~powershell
$source = if ($env:KH_DB) { $env:KH_DB } else { '.\data\local.db' }
$backup = Join-Path $PWD "data\before-$([guid]::NewGuid()).db"
.\.venv\Scripts\python.exe scripts\snapshot.py $source $backup
if ($LASTEXITCODE) { throw 'Backup failed' }
$backup
~~~

After installation, test restore in the same shell on a new path. Disconnect from the network before starting restored copies. Manual copies retain workflow mode and pending work. Autopilot backups restore paused. Never run a restored copy alongside the original. Sessions are cleared.

~~~powershell
$copy = Join-Path $PWD "data\restore-$([guid]::NewGuid()).db"
.\.venv\Scripts\python.exe scripts\snapshot.py $backup $copy
if ($LASTEXITCODE) { throw 'Restore failed' }
$env:KH_DB = $copy
.\scripts\start.ps1
~~~

Compare IDs, approvals, document contents, pending jobs and balances. Stop before reconnecting. Ignore incomplete .partial files. Never remove an active .instance lock. If checks fail retain all originals and investigate before restarting. To roll back, use a fresh copy of the pre-upgrade backup only, run git worktree add --detach ..\bae-v080 v0.8.0 from the repository, enter that folder and repeat installation using the old code. Select the absolute restored pre-upgrade path via KH_DB before startup. Never open revision 009 with older code. Reconcile later changes manually before any cutover.

## Roll back 0.9.1 to 0.9.0

Use the retained v0.9.0 installation or create a separate checkout with git worktree add --detach ..\bae-v090 v0.9.0. Use the same procedure with a fresh restored copy of the matching pre-0.9.1 backup. Both candidates use revision 009. Do not follow the v0.8.0 example for a revision 009 file. Do not merge payment rows by hand.
