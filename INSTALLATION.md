# Windows 11

Use a private folder outside synced storage. Install Node.js 24 LTS with npm and Astral uv. Run PowerShell from the extracted repository root. uv downloads Python 3.12 if needed.

~~~powershell
node --version
uv --version
.\scripts\install.ps1
.\scripts\start.ps1
~~~

Open http://127.0.0.1:8000 on the same computer. Complete first setup immediately on a trusted account. Use Ctrl+C to stop. Start with the same command after reboot. Run one process only. The migration runs on every startup. If a port is occupied, stop the conflicting process before retrying. Do not expose a LAN address or use a public tunnel.

For another data file, set $env:KH_DB = 'data/restored.db' before startup. Keep using this variable in new terminals to use that file. See DATABASE.md.

## 0.5.0 upgrade

Stop the old process. Verify a backup using DATABASE.md before the first run. Existing owners leave Employee login blank. Create employees in Sales CRM → Team and require individual, private passwords. This installation is for local use only. Run the Windows verification steps in TESTING.md before operational use.

## 0.6.0 upgrade

Stop the server and verify a snapshot before running migration 006. The Document Studio needs no additional packages or online service. Check that your operating system encrypts the folder and restricts access to the database, backups and exports. See DATABASE.md for restore commands. A blank employee field signs in the existing owner. Test the editable documents only in a separate verification database.

## 0.7.0 upgrade

Stop all instances. Follow DATABASE.md to snapshot 006 before starting 007. Use the same local Python and Node installation steps. No new service is needed. First test A30 against a separate copy. A28 backups require free space beside the database. Windows startup is unchanged.

## 0.9.0 upgrade

Stop all instances. Follow TESTING.md for the pre-upgrade backup and Windows verification commands. Trial the migration on a copy using KH_DB as documented in DATABASE.md. Start applies 009. Compare earlier owner ledger totals and review Team permissions before use. No service or additional paid dependency is required.
Use [the acceptance steps](FOUNDER_ACCEPTANCE.md) before upgrading live records. Use local NTFS storage supporting hard links and run only one server per database.

## 0.9.1 candidate
Use [Quick start](QUICK_START.md) for verified kit extraction and setup. The 0.9.0 to 0.9.1 update retains revision 009. Back up before upgrading and install in a new folder. Keep the previous folder and original snapshot until recovery and comparison checks pass.
