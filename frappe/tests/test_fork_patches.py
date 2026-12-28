from unittest.mock import patch

import frappe
from frappe.patches.v16_0 import (
	fork_check_offsite_backups,
	fork_delete_welcome_workspace,
	fork_hide_empty_read_only_fields,
	fork_keep_oauth_client_secret_in_body,
	fork_set_homepage_from_app_to_desk,
	fork_time_format_strings,
	fork_update_notification_fields,
)
from frappe.tests import IntegrationTestCase


class TestOffsiteBackupsCheck(IntegrationTestCase):
	def setUp(self):
		frappe.db.delete("Singles", {"doctype": ("in", list(fork_check_offsite_backups.BACKUP_SETTINGS))})

	def set_single(self, doctype, field, value):
		# straight into the table: these DocTypes aren't in frappe any more
		frappe.db.sql(
			"insert into `tabSingles` (doctype, field, value) values (%s, %s, %s)", (doctype, field, value)
		)

	def run_patch(self, installed=False, on_bench=False):
		app = fork_check_offsite_backups.APP
		apps = [a for a in frappe.get_installed_apps() if a != app]
		with (
			patch.object(frappe, "get_installed_apps", return_value=apps + [app] * installed),
			patch.object(frappe, "get_all_apps", return_value=apps + [app] * on_bench),
			patch.object(fork_check_offsite_backups, "add_module_defs") as add_module_defs,
			patch.object(frappe.db, "set_global") as set_global,
			patch.object(frappe, "clear_cache"),
			patch.object(frappe, "setup_module_map"),
		):
			fork_check_offsite_backups.execute()
		if not add_module_defs.called:
			set_global.assert_not_called()
			return None
		return frappe.parse_json(set_global.call_args.args[1])

	def test_stops_when_backups_are_enabled_without_the_app(self):
		self.set_single("Google Drive", "enable", "1")
		self.set_single("Dropbox Settings", "enabled", "0")
		with self.assertRaisesRegex(frappe.ValidationError, r"\(Google Drive\)"):
			self.run_patch()

	def test_installs_the_app_when_it_is_on_the_bench(self):
		self.set_single("Google Drive", "enable", "1")
		installed_apps = self.run_patch(on_bench=True)
		self.assertEqual(installed_apps[0], "frappe")
		self.assertEqual(installed_apps[-1], "offsite_backups")

	def test_does_nothing_when_backups_are_off_or_the_app_is_installed(self):
		self.set_single("S3 Backup Settings", "enabled", "0")
		self.set_single("Google Drive", "file_backup", "1")
		self.assertIsNone(self.run_patch(on_bench=True))

		self.set_single("Google Drive", "enable", "1")
		self.assertIsNone(self.run_patch(installed=True, on_bench=True))

	def test_migrate_never_skips_it(self):
		self.assertIn(
			"frappe.patches.v16_0.fork_check_offsite_backups", frappe.get_hooks("never_skip_patches")
		)


class TestTimeFormatStrings(IntegrationTestCase):
	def test_countries_get_format_strings(self):
		frappe.db.set_value("Country", "Pakistan", "time_format", "12 Hour")
		frappe.db.set_value("Country", "India", "time_format", "24 Hour")
		fork_time_format_strings.execute()
		self.assertEqual(frappe.db.get_value("Country", "Pakistan", "time_format"), "hh:mm:ss a")
		self.assertEqual(frappe.db.get_value("Country", "India", "time_format"), "HH:mm:ss")

	def test_new_country_has_a_time_format_system_settings_takes(self):
		options = frappe.get_meta("System Settings").get_field("time_format").options.split("\n")
		self.assertIn(frappe.new_doc("Country").time_format, options)


class TestEmptyReadOnlyFields(IntegrationTestCase):
	def test_hidden_after_migrate(self):
		frappe.db.set_single_value("System Settings", "hide_empty_read_only_fields", 0)
		fork_hide_empty_read_only_fields.execute()
		self.assertTrue(frappe.db.get_single_value("System Settings", "hide_empty_read_only_fields"))
		self.assertEqual(frappe.defaults.get_defaults().hide_empty_read_only_fields, "1")


class TestHomePage(IntegrationTestCase):
	def migrated(self, home_page):
		frappe.db.set_single_value("Website Settings", "home_page", home_page)
		fork_set_homepage_from_app_to_desk.execute()
		return frappe.db.get_single_value("Website Settings", "home_page")

	def test_app_becomes_desk(self):
		self.assertEqual(self.migrated("app"), "/desk")
		self.assertEqual(self.migrated("/app"), "/desk")
		self.assertEqual(self.migrated("/app/item"), "/desk/item")

	def test_other_home_pages_stay(self):
		for home_page in ("", "login", "/apply", "about/app"):
			self.assertEqual(self.migrated(home_page), home_page)

	def test_portal_and_role_home_pages(self):
		frappe.db.set_single_value("Portal Settings", "default_portal_home", "/app/todo")
		frappe.db.set_value("Role", "Desk User", "home_page", "app")
		frappe.db.set_value("Role", "Guest", "home_page", "/apply")
		fork_set_homepage_from_app_to_desk.execute()
		self.assertEqual(frappe.db.get_single_value("Portal Settings", "default_portal_home"), "/desk/todo")
		self.assertEqual(frappe.db.get_value("Role", "Desk User", "home_page"), "/desk")
		self.assertEqual(frappe.db.get_value("Role", "Guest", "home_page"), "/apply")


class TestNotificationFields(IntegrationTestCase):
	def make_notification(self, **values):
		doc = frappe.new_doc("Notification")
		doc.update(
			{"name": frappe.generate_hash(), "subject": "New subject", "message": "New message", **values}
		)
		doc.db_insert()
		return doc

	def test_email_template_stays_only_on_the_email_channel(self):
		email = self.make_notification(channel="Email", email_template="_Test Template")
		sms = self.make_notification(channel="SMS", email_template="_Test Template")
		fork_update_notification_fields.execute()
		self.assertEqual(email.db_get("email_template"), "_Test Template")
		self.assertIsNone(sms.db_get("email_template"))
		self.assertEqual(sms.db_get("subject"), "New subject")


class TestWelcomeWorkspace(IntegrationTestCase):
	def test_v15_leftover_is_deleted(self):
		frappe.get_doc(
			doctype="Workspace",
			label="Welcome Workspace",
			title="Welcome Workspace",
			module="Core",
			public=1,
			content="[]",
		).insert()
		fork_delete_welcome_workspace.execute()
		self.assertFalse(frappe.db.exists("Workspace", "Welcome Workspace"))
		fork_delete_welcome_workspace.execute()


class TestKeepOAuthClientSecretInBody(IntegrationTestCase):
	def test_public_clients_stay_public(self):
		clients = {}
		for method in ("Client Secret Basic", "None"):
			client = frappe.get_doc(
				doctype="OAuth Client",
				app_name=f"_Test {method}",
				default_redirect_uri="http://localhost",
				redirect_uris="http://localhost",
				scopes="all",
				token_endpoint_auth_method=method,
			).insert()
			clients[method] = client.name

		fork_keep_oauth_client_secret_in_body.execute()

		self.assertEqual(
			{
				method: frappe.db.get_value("OAuth Client", name, "token_endpoint_auth_method")
				for method, name in clients.items()
			},
			{"Client Secret Basic": "Client Secret Post", "None": "None"},
		)
