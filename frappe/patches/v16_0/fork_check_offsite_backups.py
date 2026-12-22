import frappe
from frappe.utils import cint

BACKUP_SETTINGS = {
	"Google Drive": "enable",
	"S3 Backup Settings": "enabled",
	"Dropbox Settings": "enabled",
}


def execute():
	"""Stop before anything changes when the site takes offsite backups but has no app to take them.

	v16 moved these backups to the offsite_backups app and migrate removes their DocTypes, so without the app
	they would stop without an error. The settings are read from the table, as their DocTypes may be gone.
	A failed patch isn't recorded, so this runs again on the next migrate.
	"""
	if "offsite_backups" in frappe.get_installed_apps():
		return

	enabled = get_enabled_backups()
	if enabled:
		frappe.throw(
			"Offsite backups are enabled on this site ({0}), but the offsite_backups app isn't installed. "
			"In v16 only that app takes them. Install it (https://github.com/ParaLogicTech/offsite_backups), or turn "
			"these backups off, then migrate again.".format(", ".join(enabled))
		)


def get_enabled_backups() -> list[str]:
	singles = frappe.qb.DocType("Singles")
	rows = (
		frappe.qb.from_(singles)
		.select(singles.doctype, singles.field, singles.value)
		.where(singles.doctype.isin(list(BACKUP_SETTINGS)))
		.run()
	)
	return sorted(
		doctype for doctype, field, value in rows if field == BACKUP_SETTINGS[doctype] and cint(value)
	)
