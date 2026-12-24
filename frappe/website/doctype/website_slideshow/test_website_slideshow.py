# Copyright (c) 2015, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE
import frappe
from frappe.tests import IntegrationTestCase


class TestWebsiteSlideshow(IntegrationTestCase):
	def test_slides_without_images_ignore_private_folders(self):
		"""fork: a private folder has no file_url, which slides without an image used to match"""
		folder = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "_Test Private Slideshow Folder",
				"is_folder": 1,
				"is_private": 1,
			}
		).insert(ignore_permissions=True)
		self.addCleanup(folder.delete)

		slideshow = frappe.get_doc(
			{
				"doctype": "Website Slideshow",
				"slideshow_name": "_Test Slideshow Without Images",
				"slideshow_items": [{"heading": "One"}, {"heading": "Two"}],
			}
		).insert()
		self.assertEqual([d.heading for d in slideshow.slideshow_items], ["One", "Two"])
