import json

import frappe
from frappe.installer import add_module_defs
from frappe.utils import cint

APP = "offsite_backups"
BACKUP_SETTINGS = {
	"Google Drive": "enable",
	"S3 Backup Settings": "enabled",
	"Dropbox Settings": "enabled",
}


def execute():
	"""Keep offsite backups running on a site that has them enabled.

	v16 moved these backups to the offsite_backups app and migrate removes their DocTypes, so without the app
	they would stop without an error. If the app is on the bench, mark it as installed: the sync that follows
	creates its DocTypes, and their settings stay. `bench install-app` fails before migrate, as it needs v16's
	tables. Otherwise stop before anything changes. A failed patch isn't recorded, so this runs again on the next
	migrate. The settings are read from the table, as their DocTypes may be gone.
	"""
	installed_apps = frappe.get_installed_apps()
	if APP in installed_apps:
		return

	enabled = get_enabled_backups()
	if not enabled:
		return

	if APP not in frappe.get_all_apps():
		frappe.throw(
			"Offsite backups are enabled on this site ({0}), but the offsite_backups app isn't on this bench. "
			"In v16 only that app takes them. Add it with `bench get-app "
			"https://github.com/ParaLogicTech/offsite_backups --branch version-16`, or turn these backups off, "
			"then migrate again.".format(", ".join(enabled))
		)

	add_module_defs(APP, ignore_if_duplicate=True)
	frappe.db.set_global("installed_apps", json.dumps([*installed_apps, APP]))
	frappe.clear_cache()
	frappe.setup_module_map(include_all_apps=False)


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
