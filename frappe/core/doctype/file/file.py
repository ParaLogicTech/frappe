# Copyright (c) 2022, Frappe Technologies Pvt. Ltd. and Contributors
# License: MIT. See LICENSE

import io
import mimetypes
import os
import posixpath
import re
import shutil
import zipfile
from urllib.parse import quote, unquote

import filetype

import frappe
from frappe import _
from frappe.database.schema import SPECIAL_CHAR_PATTERN
from frappe.exceptions import DoesNotExistError
from frappe.model.db_query import requires_owner_constraint
from frappe.model.document import Document
from frappe.permissions import SYSTEM_USER_ROLE, get_doctypes_with_read, get_role_permissions
from frappe.utils import (
	call_hook_method,
	cint,
	cstr,
	get_files_path,
	get_hook_method,
	get_table_name,
	get_url,
)
from frappe.utils.file_manager import is_safe_path
from frappe.utils.html_utils import escape_html

from .exceptions import (
	AttachmentLimitReached,
	FileTypeNotAllowed,
	FolderNotEmpty,
	MaxFileSizeReachedError,
)
from .utils import *

exclude_from_linked_with = True

URL_PREFIXES = ("http://", "https://", "/api/method/")
FILE_ENCODING_OPTIONS = ("utf-8-sig", "utf-8", "windows-1250", "windows-1252")
# OLE2 Compound File Binary signature, used by legacy .xls/.doc/.ppt files
OLE_FILE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


# Website settings whose images (logos, favicons, banners) visitors see without logging in.
# Uploads there may be public for any user who can edit them; other DocTypes use "Make Attachments Public".
WEBSITE_ATTACHMENT_DOCTYPES = (
	"About Us Settings",
	"Blog Settings",
	"Web Form",
	"Website Settings",
	"Website Slideshow",
)


class File(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		attached_to_doctype: DF.Link | None
		attached_to_field: DF.Data | None
		attached_to_name: DF.Data | None
		content_hash: DF.Data | None
		file_name: DF.Data | None
		file_size: DF.Int
		file_type: DF.Data | None
		file_url: DF.Code | None
		folder: DF.Link | None
		is_attachments_folder: DF.Check
		is_folder: DF.Check
		is_home_folder: DF.Check
		is_private: DF.Check
		old_parent: DF.Data | None
		original_file_name: DF.Data | None
		thumbnail_url: DF.SmallText | None
		uploaded_to_dropbox: DF.Check
		uploaded_to_google_drive: DF.Check
	# end: auto-generated types

	no_feed_on_delete = True

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		# if content is set, file_url will be generated
		# decode comes in the picture if content passed has to be decoded before writing to disk

		self.content = self.get("content") or b""
		self.decode = self.get("decode", False)

	@property
	def is_remote_file(self):
		if self.file_url:
			return self.file_url.startswith(URL_PREFIXES)
		return not self.content

	@property
	def stores_content(self) -> bool:
		"""Whether this is a new upload: a file sent with content, even if a URL comes with it."""
		return bool(self.content) and not self.is_remote_file

	def autoname(self):
		"""Set name for folder"""
		if self.is_folder:
			if self.folder:
				self.name = self.get_name_based_on_parent_folder()
			else:
				# home
				self.name = self.file_name
		else:
			self.name = frappe.generate_hash(length=10)

	def before_insert(self):
		if self.attached_to_doctype and not self.attached_to_name:
			self.attached_to_doctype = None
			self.attached_to_field = None
		# Ensure correct formatting and type
		self.file_url = unquote(self.file_url) if self.file_url else ""
		self.normalize_file_url()

		self.set_folder_name()
		self.set_is_private()
		self.keep_private_outside_public_attachments()
		self.discard_public_url_of_private_upload()
		self.set_file_name()
		self.validate_attachment_limit()
		self.set_file_type()
		self.validate_file_extension()
		self.validate_private_file_access()

		if self.is_folder:
			if self.file_url:
				frappe.throw(_("A folder cannot have a File URL"))
			return

		if self.flags.copy_from_existing_file:
			# Preserve the normal insert lifecycle for hooks and validations, but skip
			# reprocessing an existing blob that is already referenced by `file_url`.
			if not self.file_url:
				frappe.throw(
					_("File URL is required when copying an existing attachment."),
					exc=frappe.MandatoryError,
				)
			return

		if self.is_remote_file:
			# a remote file has no local blob to hash
			self.content_hash = None
			self.validate_remote_file()
		else:
			self.save_file(content=self.get_content())
			self.flags.new_file = True
			frappe.db.after_rollback.add(self.on_rollback)

		if not self.is_remote_file:
			self.validate_duplicate_entry()  # Hash is generated in save_file

	def after_insert(self):
		if not self.is_folder:
			self.create_attachment_record()

	def create_attachment_copy(
		self,
		attached_to_doctype: str,
		attached_to_name: str,
		attached_to_field: str | None = None,
		ignore_permissions: bool = False,
	):
		"""Efficiently copy an attachment from one document to another by reusing `file_url`."""
		if self.is_folder:
			frappe.throw(_("Cannot attach a folder to a document"))

		attachment = frappe.copy_doc(self)
		attachment.update(
			{
				"attached_to_doctype": attached_to_doctype,
				"attached_to_name": attached_to_name,
				"attached_to_field": attached_to_field,
			}
		)
		attachment.folder = None
		attachment.flags.copy_from_existing_file = True
		return attachment.insert(ignore_permissions=ignore_permissions)

	def before_validate(self):
		# here, not in validate(): a File subclass may skip super().validate()
		self.validate_attachment_change()

	def validate(self):
		if self.is_folder:
			if self.file_url:
				frappe.throw(_("A folder cannot have a File URL"))
			return

		if self.is_remote_file:
			self.content_hash = None

		self.validate_attachment_references()
		self.validate_making_file_public()
		self.enforce_public_file_restrictions()

		# must run before handle_is_private_changed, which legitimately rewrites file_url
		if not self.is_new() and self.has_value_changed("file_url"):
			self.file_url = unquote(self.file_url) if self.file_url else ""
			self.normalize_file_url()
			self.validate_private_file_access()

		# when dict is passed to get_doc for creation of new_doc, is_new returns None
		# this case is handled inside handle_is_private_changed
		if not self.is_new() and self.has_value_changed("is_private"):
			self.handle_is_private_changed()

		self.validate_file_path()
		self.validate_file_url()
		self.validate_file_on_disk()
		self.file_size = frappe.form_dict.file_size or self.file_size

	def validate_attachment_change(self):
		"""Apply the stored row's permission and protection before its document or content changes."""
		doc_before_save = self.get_doc_before_save()
		if not doc_before_save or self.flags.ignore_permissions or frappe.flags.in_install:
			return

		is_moved = any(
			cstr(self.get(fieldname)) != cstr(doc_before_save.get(fieldname))
			for fieldname in ("attached_to_doctype", "attached_to_name")
		)
		if is_moved:
			doc_before_save.check_permission("write")

		if is_moved or self.has_value_changed("file_url"):
			doc_before_save.validate_protected_file()

	def validate_attachment_references(self):
		if not self.attached_to_doctype:
			return

		if not self.attached_to_name or not isinstance(self.attached_to_name, str | int):
			frappe.throw(
				_("Attached To Name must be a string or an integer"),
				frappe.ValidationError,
			)

		if self.attached_to_field and SPECIAL_CHAR_PATTERN.search(self.attached_to_field):
			frappe.throw(_("The fieldname you've specified in Attached To Field is invalid"))

		if self.flags.ignore_permissions or frappe.flags.in_install:
			return

		from frappe.handler import check_write_permission

		check_write_permission(self.attached_to_doctype, self.attached_to_name)

	def keep_private_outside_public_attachments(self):
		"""Store a new upload as private unless it's attached where attachments are meant to be public.

		Public files can be read by anyone without logging in, and users made them public by mistake.
		A file that only points to an existing file's URL keeps that file's privacy. One sent with content is a
		new upload, whatever URL comes with it.
		"""
		if self.is_private or (self.file_url and not self.stores_content):
			return

		if not self.decides_own_privacy() and not self.is_public_attachment():
			self.is_private = 1

	def discard_public_url_of_private_upload(self):
		"""Saving the content sets the private URL."""
		if not self.file_url or not self.is_private or not self.stores_content:
			return

		if not self.file_url.startswith("/private"):
			self.set_file_name()  # it may come from the URL
			self.file_url = ""

	def validate_making_file_public(self):
		if self.is_new() or cint(self.is_private) or not self.has_value_changed("is_private"):
			return

		if not self.decides_own_privacy() and not self.is_public_attachment():
			frappe.throw(_("You are not allowed to make this file public."), frappe.PermissionError)

	def decides_own_privacy(self) -> bool:
		"""Users who may upload public files, and server code that skips permissions, choose."""
		if self.flags.ignore_permissions and frappe.session.user != "Guest":
			return True

		return can_upload_public_files()

	def is_public_attachment(self) -> bool:
		"""Whether attachments here may be public: by the DocType's or field's setting, or as website settings."""
		if not self.attached_to_doctype:
			return False

		meta = frappe.get_meta(self.attached_to_doctype)
		if self.attached_to_field:
			df = meta.get_field(self.attached_to_field)
			if df and df.make_attachment_public:
				return True

		return bool(meta.make_attachments_public or self.attached_to_doctype in WEBSITE_ATTACHMENT_DOCTYPES)

	def enforce_public_file_restrictions(self):
		"""v16 refuses a public upload when the setting is on. The fork keeps such an upload private instead
		(keep_private_outside_public_attachments), and refuses making an existing file public
		(validate_making_file_public); a file that only points to a URL keeps that file's privacy."""
		return

	def normalize_file_url(self):
		"""Collapse `.` and `//` segments in a local file URL; reject `..`.

		The private-file access check matches `file_url` literally, but the path is
		resolved on disk after normalization. Without this, `/private/files/./secret.pdf`
		slips past the check as a new URL while still reading `secret.pdf` from disk.
		Pinning every row to the canonical URL keeps the two views in step.
		"""
		if not self.file_url:
			return

		site_url = self.get_site_url_prefix()
		url = self.file_url[len(site_url) :]
		if not site_url and self.is_remote_file:
			return

		if ".." in url.split("/"):
			frappe.throw(_("The File URL you've entered is incorrect"), title=_("Invalid File URL"))

		for prefix in ("/private/files/", "/files/"):
			if not url.startswith(prefix):
				continue
			name = posixpath.normpath("/" + url[len(prefix) :].lstrip("/")).lstrip("/")
			if not name or name == ".":
				frappe.throw(_("The File URL you've entered is incorrect"), title=_("Invalid File URL"))
			self.file_url = site_url + prefix + name
			return

	def get_site_url_prefix(self) -> str:
		"""This site's URL if file_url starts with it (it is stripped later), else an empty string."""
		site_url = get_url()
		return site_url if self.file_url.startswith(site_url + "/") else ""

	def validate_private_file_access(self):
		"""Validate that the user has permission to access an existing private file."""
		if not self.file_url:
			return

		filters = {"file_url": self.file_url[len(self.get_site_url_prefix()) :], "is_private": 1}
		if not self.is_new():
			filters["name"] = ["!=", self.name]

		private_files = frappe.get_all("File", filters=filters, fields=["name", "owner", "file_url"])
		# the database collation ignores case and the filesystem may not;
		# when some rows match exactly, only those point at this file
		private_files = [
			file for file in private_files if file.file_url == filters["file_url"]
		] or private_files
		if not private_files:
			return

		user = frappe.session.user
		if user == "Administrator":
			return

		# a file can be attached to multiple documents; access to any one of them is enough
		for private_file in private_files:
			if user == private_file.owner:
				return

			if has_permission(frappe.get_doc("File", private_file.name), "read", user=user):
				return

		frappe.throw(
			_("You do not have permission to access this file"),
			frappe.PermissionError,
		)

	def after_rename(self, *args, **kwargs):
		for successor in self.get_successors():
			setup_folder_path(successor, self.name)

	def on_trash(self):
		if self.is_home_folder or self.is_attachments_folder:
			frappe.throw(_("Cannot delete Home and Attachments folders"))
		self.validate_empty_folder()
		self.validate_protected_file()
		frappe.db.after_commit.add(self._delete_file_on_disk)
		if not self.is_folder:
			self.add_comment_in_reference_doc("Attachment Removed", self.file_name)

	def on_rollback(self):
		rollback_flags = ("new_file", "original_content", "original_path")

		def pop_rollback_flags():
			for flag in rollback_flags:
				self.flags.pop(flag, None)

		# following condition is only executed when an insert has been rolledback
		if self.flags.new_file:
			self._delete_file_on_disk()
			pop_rollback_flags()
			return

		# if original_content flag is set, this rollback should revert the file to its original state
		if self.flags.original_content:
			file_path = self.get_full_path()

			if isinstance(self.flags.original_content, bytes):
				mode = "wb+"
			elif isinstance(self.flags.original_content, str):
				mode = "w+"

			with open(file_path, mode) as f:
				f.write(self.flags.original_content)
				os.fsync(f.fileno())
				pop_rollback_flags()

		# used in case file path (File.file_url) has been changed
		if self.flags.original_path:
			target = self.flags.original_path["old"]
			source = self.flags.original_path["new"]
			shutil.move(source, target)
			pop_rollback_flags()

	def get_name_based_on_parent_folder(self) -> str | None:
		if self.folder:
			return os.path.join(self.folder, self.file_name)

	def get_successors(self):
		return frappe.get_all("File", filters={"folder": self.name}, pluck="name")

	def validate_file_path(self):
		if self.is_remote_file:
			return

		if self.file_url and ".." in self.file_url.split("/"):
			frappe.throw(_("The File URL you've entered is incorrect"), title=_("Invalid File URL"))

		base_path = os.path.realpath(get_files_path(is_private=self.is_private))
		file_path = os.path.realpath(self.get_full_path())
		if os.path.commonpath((base_path, file_path)) != base_path:
			frappe.throw(
				_("The File URL you've entered is incorrect"),
				title=_("Invalid File URL"),
			)

	def validate_file_url(self):
		if self.is_remote_file or not self.file_url:
			return

		if not self.file_url.startswith(("/files/", "/private/files/")):
			# Probably an invalid URL since it doesn't start with http either
			frappe.throw(
				_("URL must start with http:// or https://"),
				title=_("Invalid URL"),
			)

	def handle_is_private_changed(self):
		if self.is_remote_file:
			return

		from pathlib import Path

		old_file_url = self.file_url
		file_name = self.file_url.split("/")[-1]
		private_file_path = Path(frappe.get_site_path("private", "files", file_name))
		public_file_path = Path(frappe.get_site_path("public", "files", file_name))

		if cint(self.is_private):
			source = public_file_path
			target = private_file_path
			url_starts_with = "/private/files/"
		else:
			source = private_file_path
			target = public_file_path
			url_starts_with = "/files/"
		updated_file_url = f"{url_starts_with}{file_name}"

		# if a file document is created by passing dict throught get_doc and __local is not set,
		# handle_is_private_changed would be executed; we're checking if updated_file_url is same
		# as old_file_url to avoid a FileNotFoundError for this case.
		if updated_file_url == old_file_url:
			return

		if not source.exists():
			frappe.throw(
				_("Cannot find file {} on disk").format(source),
				exc=FileNotFoundError,
			)
		if target.exists():
			target_file_name = generate_file_name(
				name=file_name,
				is_private=cint(self.is_private),
			)
			target = Path(
				frappe.get_site_path(
					"private" if cint(self.is_private) else "public", "files", target_file_name
				)
			)
			updated_file_url = f"{url_starts_with}{target_file_name}"

		if self.url_used_by_other_files(updated_file_url):
			# another File claims that URL although its file is missing on disk; taking the URL would give that
			# File this file's content
			target_file_name = generate_file_name(
				name=get_file_name(file_name), is_private=cint(self.is_private)
			)
			target = Path(
				frappe.get_site_path(
					"private" if cint(self.is_private) else "public", "files", target_file_name
				)
			)
			updated_file_url = f"{url_starts_with}{target_file_name}"

		if self.url_used_by_other_files():
			shutil.copy2(source, target)
		else:
			shutil.move(source, target)
		self.flags.original_path = {"old": source, "new": target}
		frappe.db.after_rollback.add(self.on_rollback)

		self.file_url = updated_file_url
		self.update_attachment_comments(old_file_url)
		self.update_attached_to_field(old_file_url)

	def update_attached_to_field(self, old_file_url):
		if (
			not self.attached_to_doctype
			or not self.attached_to_name
			or not self.fetch_attached_to_field(old_file_url)
		):
			return

		parent_meta = frappe.get_meta(self.attached_to_doctype)

		if parent_meta.issingle:
			if (
				parent_meta.has_field(self.attached_to_field)
				and frappe.db.get_single_value(self.attached_to_doctype, self.attached_to_field)
				== old_file_url
			):
				frappe.db.set_single_value(
					self.attached_to_doctype,
					self.attached_to_field,
					self.file_url,
				)
		elif parent_meta.has_field(self.attached_to_field) and frappe.db.exists(
			self.attached_to_doctype,
			{"name": self.attached_to_name, self.attached_to_field: old_file_url},
		):
			frappe.db.set_value(
				self.attached_to_doctype,
				self.attached_to_name,
				self.attached_to_field,
				self.file_url,
			)

		for table_df in parent_meta.get_table_fields():
			child_meta = frappe.get_meta(table_df.options)
			if not child_meta.has_field(self.attached_to_field):
				continue

			match_filters = {
				"parent": self.attached_to_name,
				"parentfield": table_df.fieldname,
				self.attached_to_field: old_file_url,
			}
			matching_rows = frappe.get_all(table_df.options, filters=match_filters, pluck="name")
			if not matching_rows:
				continue
			if len(matching_rows) > 1:
				continue

			frappe.db.set_value(table_df.options, matching_rows[0], self.attached_to_field, self.file_url)

	def fetch_attached_to_field(self, old_file_url):
		if self.attached_to_field:
			return True

		try:
			reference_dict = frappe.get_doc(self.attached_to_doctype, self.attached_to_name).as_dict()
		except DoesNotExistError:
			# the document was deleted, or its name was stored wrongly: there's no field to update
			frappe.clear_last_message()
			return False

		for key, value in reference_dict.items():
			if value == old_file_url:
				self.attached_to_field = key
				return True

	def validate_attachment_limit(self):
		attachment_limit = 0
		if self.attached_to_doctype and self.attached_to_name:
			attachment_limit = cint(frappe.get_meta(self.attached_to_doctype).max_attachments)

		if attachment_limit:
			current_attachment_count = len(
				frappe.get_all(
					"File",
					filters={
						"attached_to_doctype": self.attached_to_doctype,
						"attached_to_name": self.attached_to_name,
					},
					limit=attachment_limit + 1,
				)
			)

			if current_attachment_count >= attachment_limit:
				frappe.throw(
					_("Maximum Attachment Limit of {0} has been reached for {1} {2}.").format(
						frappe.bold(attachment_limit),
						self.attached_to_doctype,
						self.attached_to_name,
					),
					exc=AttachmentLimitReached,
					title=_("Attachment Limit Reached"),
				)

	def validate_remote_file(self):
		"""Validates if file uploaded using URL already exist"""
		site_url = get_url()
		if self.file_url and "/files/" in self.file_url and self.file_url.startswith(site_url):
			self.file_url = self.file_url.split(site_url, 1)[1]

	def set_folder_name(self):
		"""Make parent folders if not exists based on reference doctype and name"""
		if self.folder:
			return

		if self.attached_to_doctype:
			self.folder = frappe.db.get_value("File", {"is_attachments_folder": 1})

		elif not self.is_home_folder:
			self.folder = "Home"

	def set_file_type(self):
		if self.is_folder:
			return

		file_type = mimetypes.guess_type(self.file_name)[0]
		if not file_type:
			return

		file_extension = mimetypes.guess_extension(file_type)
		self.file_type = file_extension.lstrip(".").upper() if file_extension else None

	def validate_file_on_disk(self):
		"""Validates existence file"""
		full_path = self.get_full_path()

		if full_path.startswith(URL_PREFIXES):
			return True

		if not os.path.exists(full_path):
			frappe.throw(_("File {0} does not exist").format(self.file_url), IOError)

	def validate_file_extension(self):
		# Only validate uploaded files, not generated by code/integrations.
		if self.is_folder or not frappe.request:
			return

		allowed_extensions = frappe.get_system_settings("allowed_file_extensions")
		if not allowed_extensions:
			return

		file_extension = os.path.splitext(self.file_name)[1].lstrip(".").upper()
		if file_extension not in allowed_extensions.splitlines():
			frappe.throw(
				_("File type of {0} is not allowed").format(file_extension),
				exc=FileTypeNotAllowed,
			)

	def check_content(self):
		from frappe.utils.pdf import pdf_contains_js

		if self.file_type == "PDF" and self._content and pdf_contains_js(self._content):
			frappe.throw(_("This PDF cannot be uploaded as it contains unsafe content."))

	def validate_duplicate_entry(self):
		if not self.flags.ignore_duplicate_entry_error and not self.is_folder:
			if not self.content_hash:
				self.generate_content_hash()

			# check duplicate name
			# check duplicate assignment
			filters = {
				"content_hash": self.content_hash,
				"is_private": self.is_private,
			}

			if self.name:
				filters.update({"name": ("!=", self.name)})

			if self.attached_to_doctype and self.attached_to_name:
				filters.update(
					{
						"attached_to_doctype": self.attached_to_doctype,
						"attached_to_name": self.attached_to_name,
					}
				)
			duplicate_file = frappe.db.get_value("File", filters, ["name", "file_url"], as_dict=1)

			if duplicate_file:
				duplicate_file_doc = frappe.get_cached_doc("File", duplicate_file.name)
				if duplicate_file_doc.exists_on_disk():
					# just use the url, to avoid uploading a duplicate
					self.file_url = duplicate_file.file_url

	def set_file_name(self):
		if not self.file_name and not self.file_url:
			frappe.throw(
				_("Fields `file_name` or `file_url` must be set for File"),
				exc=frappe.MandatoryError,
			)
		elif not self.file_name and self.file_url:
			stem, ext = os.path.splitext(self.file_url.split("/")[-1].split("?")[0])
			self.file_name = stem[: max(0, frappe.db.VARCHAR_LEN - len(ext))] + ext[: frappe.db.VARCHAR_LEN]
		else:
			self.file_name = re.sub(r"/", "", self.file_name)

	def generate_content_hash(self):
		if self.content_hash or not self.file_url or self.is_remote_file:
			return
		file_name = self.file_url.split("/")[-1]
		try:
			file_path = get_files_path(file_name, is_private=self.is_private)
			with open(file_path, "rb") as f:
				self.content_hash = get_content_hash(f.read())
		except OSError:
			frappe.throw(_("File {0} does not exist").format(file_path))

	def make_thumbnail(
		self,
		set_as_thumbnail: bool = True,
		width: int = 300,
		height: int = 300,
		suffix: str = "small",
		crop: bool = False,
	) -> str:
		from requests.exceptions import HTTPError, SSLError

		from frappe.utils.image import Image, ImageOps

		if not self.file_url:
			return

		try:
			if self.file_url.startswith(("/files", "/private/files")):
				image, filename, extn = get_local_image(self.file_url)
			else:
				image, filename, extn = get_web_image(self.file_url)
		except (HTTPError, SSLError, OSError, TypeError):
			return

		size = width, height
		if crop:
			image = ImageOps.fit(image, size, Image.Resampling.LANCZOS)
		else:
			image.thumbnail(size, Image.Resampling.LANCZOS)

		thumbnail_url = f"{filename}_{suffix}.{extn}"
		path = os.path.abspath(frappe.get_site_path("public", thumbnail_url.lstrip("/")))

		# Convert RGBA to RGB if JPEG
		mimetype = mimetypes.guess_type(thumbnail_url)[0]
		if mimetype == "image/jpeg" and image.mode == "RGBA":
			image = image.convert("RGB")

		try:
			image.save(path)
			if set_as_thumbnail:
				self.db_set("thumbnail_url", thumbnail_url)

		except OSError:
			frappe.msgprint(_("Unable to write file format for {0}").format(path))
			return

		return thumbnail_url

	def validate_empty_folder(self):
		"""Throw exception if folder is not empty"""
		if self.is_folder and frappe.get_all("File", filters={"folder": self.name}, limit=1):
			frappe.throw(_("Folder {0} is not empty").format(self.name), FolderNotEmpty)

	def validate_protected_file(self):
		"""Throw an exception if this file is attached to a doctype that protects files.

		Allows deleting the attached file if the linked document is in draft. If submitted,
		deletion is not allowed. If canceled, requires delete permissions on the linked document.
		"""
		if not (self.attached_to_doctype and self.attached_to_name):
			return

		try:
			ref_doc = frappe.get_doc(self.attached_to_doctype, self.attached_to_name)
		except DoesNotExistError:
			frappe.clear_last_message()
			return
		except ImportError:
			if (
				frappe.db.exists("DocType", self.attached_to_doctype)
				and frappe.get_meta(self.attached_to_doctype).protect_attached_files
			):
				raise
			return

		if ref_doc.docstatus == 0:
			# If the document is not submitted yet, users can correct wrong attachments
			return

		if not ref_doc.meta.protect_attached_files:
			return

		if ref_doc.docstatus == 2 and ref_doc.has_permission("delete"):
			# Deletion must still be possible if users have the permission to delete the linked document
			return

		frappe.throw(
			msg=_("This file is attached to a protected document and cannot be changed or deleted."),
			title=_("Protected File"),
		)

	def update_attachment_comments(self, old_file_url: str):
		"""Point the document's timeline entries ("... attached file.pdf") at the file's new URL."""
		if not self.attached_to_doctype or not self.attached_to_name:
			return

		# create_attachment_record writes the URL percent-encoded
		replacements = {
			quote(frappe.safe_encode(old_file_url), safe="/:"): quote(
				frappe.safe_encode(self.file_url), safe="/:"
			),
			old_file_url: self.file_url,
		}
		comments = frappe.get_all(
			"Comment",
			filters={
				"comment_type": "Attachment",
				"reference_doctype": self.attached_to_doctype,
				"reference_name": self.attached_to_name,
			},
			or_filters=[["content", "like", f"%{old}%"] for old in replacements],
			fields=["name", "content"],
		)
		for comment in comments:
			content = comment.content
			for old, new in replacements.items():
				# match the URL only as a whole quoted href, so a longer URL that starts with it is left alone
				content = re.sub(
					rf"([\"']){re.escape(old)}\1", lambda m, new=new: f"{m[1]}{new}{m[1]}", content
				)
			if content != comment.content:
				frappe.db.set_value("Comment", comment.name, "content", content, update_modified=False)

	def url_used_by_other_files(self, file_url: str | None = None) -> bool:
		"""Whether another File points to this exact URL (this File's own by default).

		The database compares text without case, but URLs that differ only in case are different files.
		"""
		from pypika.functions import Cast

		file_url = file_url or self.file_url
		File = frappe.qb.DocType("File")
		query = (
			frappe.qb.from_(File)
			.select(File.name)
			.where(File.file_url == file_url)
			.where(File.name != self.name)
			.limit(1)
		)
		if frappe.db.db_type == "mariadb":
			query = query.where(Cast(File.file_url, "BINARY") == file_url)
		return bool(query.run())

	def _delete_file_on_disk(self):
		"""If no other row references this specific physical file, delete it."""
		on_disk_file_not_shared = self.content_hash and not self.url_used_by_other_files()
		if on_disk_file_not_shared:
			self.delete_file_data_content()
		else:
			self.delete_file_data_content(only_thumbnail=True)

	def unzip(self) -> list["File"]:
		"""Unzip current file and replace it by its children"""
		from frappe.core.api.file import get_max_extract_members, get_max_extract_size

		if not self.file_url.endswith(".zip"):
			frappe.throw(_("{0} is not a zip file").format(self.file_name))

		self.check_permission("read")

		zip_path = self.get_full_path()
		max_extracted_size = get_max_extract_size()

		files = []
		total_extracted_size = 0
		with zipfile.ZipFile(zip_path) as z:
			# skip directories, macos hidden directory & hidden files
			members = [
				file
				for file in z.filelist
				if not (file.is_dir() or file.filename.startswith("__MACOSX/"))
				and not os.path.basename(file.filename).startswith(".")
			]

			if len(members) > get_max_extract_members():
				frappe.throw(
					_("Zip file contains more than the maximum allowed {0} files").format(
						get_max_extract_members()
					)
				)

			# Reject on declared (central directory) sizes before reading any member,
			# so a small, highly compressible archive can't force large reads/writes.
			declared_total_size = sum(file.file_size for file in members)
			if declared_total_size > max_extracted_size:
				frappe.throw(
					_("Zip file extracts to more than the maximum allowed size of {0} MB").format(
						max_extracted_size // 1048576
					)
				)

			try:
				for file in members:
					filename = os.path.basename(file.filename)

					file_doc = frappe.new_doc("File")
					try:
						content = z.read(file.filename)
					except zipfile.BadZipFile:
						frappe.throw(_("{0} is a not a valid zip file").format(self.file_name))

					total_extracted_size += len(content)
					if total_extracted_size > max_extracted_size:
						frappe.throw(
							_("Zip file extracts to more than the maximum allowed size of {0} MB").format(
								max_extracted_size // 1048576
							)
						)

					file_doc.content = content
					file_doc.file_name = filename
					file_doc.folder = self.folder
					file_doc.is_private = self.is_private
					file_doc.attached_to_doctype = self.attached_to_doctype
					file_doc.attached_to_name = self.attached_to_name
					file_doc.save()
					files.append(file_doc)
			except Exception:
				# roll back any children already persisted before the failure
				for file_doc in files:
					frappe.delete_doc("File", file_doc.name, ignore_permissions=True, force=True)
				raise

		frappe.delete_doc("File", self.name)
		return files

	def exists_on_disk(self):
		return os.path.exists(self.get_full_path())

	def get_content(self, encodings=None) -> bytes | str:
		if self.is_folder:
			frappe.throw(_("Cannot get file contents of a Folder"))

		self.validate_file_path()
		# if doc was just created, content field is already populated, return it as-is
		if self.get("content"):
			self._content = self.content
			if self.decode:
				self._content = decode_file_content(self._content)
				self.decode = False
			# self.content = None # TODO: This needs to happen; make it happen somehow
			return self._content

		if self.file_url:
			self.validate_file_url()
		file_path = self.get_full_path()

		if encodings is None:
			encodings = FILE_ENCODING_OPTIONS
		with open(file_path, mode="rb") as f:
			self._content = f.read()
			# Only decode if not a binary file
			kind = filetype.guess(self._content)
			if not kind and not self._content.startswith(OLE_FILE_SIGNATURE):
				# looping will not result in slowdown, as the content is usually utf-8 or utf-8-sig
				# encoded so the first iteration will be enough most of the time
				for encoding in encodings:
					try:
						# read file with proper encoding
						self._content = self._content.decode(encoding)
						break
					except UnicodeDecodeError:
						# for .png, .jpg, etc
						continue

		return self._content

	def get_full_path(self):
		"""Return file path using the set file name."""

		file_path = self.file_url or self.file_name

		site_url = get_url()
		if "/files/" in file_path and file_path.startswith(site_url):
			file_path = file_path.split(site_url, 1)[1]

		if "/" not in file_path:
			if self.is_private:
				file_path = f"/private/files/{file_path}"
			else:
				file_path = f"/files/{file_path}"

		if file_path.startswith("/private/files/"):
			file_path = get_files_path(*file_path.split("/private/files/", 1)[1].split("/"), is_private=1)

		elif file_path.startswith("/files/"):
			file_path = get_files_path(*file_path.split("/files/", 1)[1].split("/"))

		elif file_path.startswith(URL_PREFIXES):
			pass

		elif not self.file_url:
			frappe.throw(_("There is some problem with the file url: {0}").format(file_path))

		if not is_safe_path(file_path):
			frappe.throw(_("Cannot access file path {0}").format(file_path))

		if os.path.sep in self.file_name:
			frappe.throw(_("File name cannot have {0}").format(os.path.sep))

		return file_path

	def write_file(self):
		"""write file to disk with a random name (to compare)"""
		if self.is_remote_file:
			return

		file_path = self.get_full_path()

		if isinstance(self._content, str):
			self._content = self._content.encode()
		self.check_content()
		with open(file_path, "wb+") as f:
			f.write(self._content)
			os.fsync(f.fileno())

		frappe.db.after_rollback.add(self.on_rollback)

		return file_path

	def save_file(
		self,
		content: bytes | str | None = None,
		decode=False,
		ignore_existing_file_check=False,
		overwrite=False,
	):
		if self.is_remote_file:
			return

		if not self.flags.new_file:
			self.flags.original_content = self.get_content()

		if content:
			self.content = content
			self.decode = decode
			self.get_content()

		if not self._content:
			return

		file_exists = False
		duplicate_file = None

		self.is_private = cint(self.is_private)
		self.content_type = mimetypes.guess_type(self.file_name)[0]

		# transform file content based on site settings
		if (
			not self.flags.is_amended
			and not self.flags.is_copied
			and self.content_type
			and self.content_type == "image/jpeg"
			and frappe.get_system_settings("strip_exif_metadata_from_uploaded_images")
		):
			from frappe.utils.image import strip_exif_data

			self._content = strip_exif_data(self._content, self.content_type)

		self.file_size = self.check_max_file_size()
		self.content_hash = get_content_hash(self._content)

		# check if a file exists with the same content hash and is also in the same folder (public or private)
		if not ignore_existing_file_check and not overwrite:
			duplicate_file = frappe.get_value(
				"File",
				{"content_hash": self.content_hash, "is_private": self.is_private},
				["file_url", "name"],
				as_dict=True,
			)

		if duplicate_file:
			file_doc: File = frappe.get_cached_doc("File", duplicate_file.name)
			if file_doc.exists_on_disk():
				if self.exists_on_disk():
					if not self.file_url:
						self.file_url = duplicate_file.file_url
				else:
					self.file_url = duplicate_file.file_url
				file_exists = True

		if not file_exists:
			# rewrite in place only the file this record alone points to; file_name can differ from file_url
			in_place = (
				overwrite
				and self.file_url
				and not frappe.db.exists("File", {"file_url": self.file_url, "name": ("!=", self.name)})
			)
			if not in_place:
				self.flags.pop("original_content", None)
				self.original_file_name = self.file_name
				self.file_name = generate_file_name(
					name=self.file_name,
					suffix=self.content_hash[-6:],
					is_private=self.is_private,
					content_hash=self.content_hash,
				)
			call_hook_method("before_write_file", file_size=self.file_size)
			write_file_method = get_hook_method("write_file")
			if write_file_method:
				return write_file_method(self)
			if in_place:
				self.write_file()
				return {"file_name": self.file_name, "file_url": self.file_url}
			return self.save_file_on_filesystem()

	def save_file_on_filesystem(self):
		safe_file_name = get_safe_file_name(self.file_name)
		if self.is_private:
			self.file_url = f"/private/files/{safe_file_name}"
		else:
			self.file_url = f"/files/{safe_file_name}"

		fpath = self.write_file()

		return {"file_name": os.path.basename(fpath), "file_url": self.file_url}

	def check_max_file_size(self):
		from frappe.core.api.file import get_max_file_size

		max_file_size = get_max_file_size()
		file_size = len(self._content or b"")

		if not self.flags.skip_file_size_check and file_size > max_file_size:
			msg = _("File size exceeded the maximum allowed size of {0} MB").format(max_file_size / 1048576)
			if frappe.has_permission("System Settings", "write"):
				msg += ".<br>" + _("You can increase the limit from System Settings.")
			frappe.throw(msg, exc=MaxFileSizeReachedError)

		return file_size

	def delete_file_data_content(self, only_thumbnail=False):
		method = get_hook_method("delete_file_data_content")
		if method:
			method(self, only_thumbnail=only_thumbnail)
		else:
			self.delete_file_from_filesystem(only_thumbnail=only_thumbnail)

	def delete_file_from_filesystem(self, only_thumbnail=False):
		"""Delete file, thumbnail from File document"""
		if only_thumbnail:
			delete_file(self.thumbnail_url)
		else:
			delete_file(self.file_url)
			delete_file(self.thumbnail_url)

	def is_downloadable(self):
		return has_permission(self, "read")

	def get_extension(self):
		"""Split and return filename and extension for the set `file_name`."""
		return os.path.splitext(self.file_name)

	def create_attachment_record(self):
		if self.flags.is_copied or self.flags.is_amended:
			return

		icon = ' <i class="fa fa-lock text-warning"></i>' if self.is_private else ""
		file_url = quote(frappe.safe_encode(self.file_url), safe="/:") if self.file_url else self.file_name
		file_name = escape_html(self.file_name or self.file_url)

		self.add_comment_in_reference_doc(
			"Attachment",
			f"<a href='{file_url}' target='_blank'>{file_name}</a>{icon}",
		)

	def add_comment_in_reference_doc(self, comment_type, text):
		if self.attached_to_doctype and self.attached_to_name:
			try:
				doc = frappe.get_doc(self.attached_to_doctype, self.attached_to_name)
				doc.add_comment(comment_type, text)
			except frappe.DoesNotExistError:
				frappe.clear_last_message()

	def set_is_private(self):
		self.is_private = cint(self.is_private)  # the API may send it as text
		if self.is_private:
			return

		if self.file_url:
			self.is_private = cint(self.file_url.startswith("/private"))

	def validate_file_url_matches_record(self):
		"""Ensure file_url actually resolves back to an existing File record with this name."""
		if not self.file_url:
			return

		actual_file_url = frappe.db.get_value("File", self.name, "file_url") if self.name else None
		if actual_file_url != self.file_url:
			frappe.throw(_("The File URL does not belong to this File record"), frappe.PermissionError)

	@frappe.whitelist()
	def optimize_file(self):
		frappe.has_permission(self.doctype, "write", self.name, throw=True)
		if self.is_folder:
			raise TypeError("Folders cannot be optimized")

		self.validate_file_url_matches_record()

		content_type = mimetypes.guess_type(self.file_name)[0]
		is_local_image = content_type.startswith("image/") and self.file_size > 0
		is_svg = content_type == "image/svg+xml"

		if not is_local_image:
			raise NotImplementedError("Only local image files can be optimized")

		if is_svg:
			raise TypeError("Optimization of SVG images is not supported")

		from frappe.utils.image import optimize_image

		original_content = self.get_content()
		optimized_content = optimize_image(
			content=original_content,
			content_type=content_type,
		)

		if original_content == optimized_content:
			# optimization failed, don't resave it
			return

		self.save_file(content=optimized_content, overwrite=True)
		self.save()

	@property
	def unique_url(self) -> str:
		"""Unique URL contains file ID in URL to speed up permisison checks."""
		from urllib.parse import urlencode

		if self.is_private and self.file_url.startswith("/private/files/"):
			return quote(self.file_url) + "?" + urlencode({"fid": self.name})
		else:
			return self.file_url

	@staticmethod
	def zip_files(files):
		requested, added = set(), set()
		zip_file = io.BytesIO()
		zf = zipfile.ZipFile(zip_file, "w", zipfile.ZIP_DEFLATED)
		for _file in files:
			if isinstance(_file, str):
				if _file in requested:
					continue
				requested.add(_file)
				_file = frappe.get_doc("File", _file)
			if not isinstance(_file, File):
				continue
			if _file.is_folder or _file.name in added:
				continue
			if not has_permission(_file, "read"):
				continue
			added.add(_file.name)
			zf.writestr(_file.file_name, _file.get_content())
		zf.close()
		return zip_file.getvalue()


def on_doctype_update():
	frappe.db.add_index("File", ["attached_to_doctype", "attached_to_name"])
	frappe.db.add_index("File", ["file_url(500)"])


def public_uploads_are_restricted() -> bool:
	"""System Settings → "Only allow System Managers to upload public files" (on by default in the fork)."""
	return bool(frappe.get_system_settings("only_allow_system_managers_to_upload_public_files"))


def can_upload_public_files(user: str | None = None) -> bool:
	"""System Managers, and the roles listed in System Settings, choose whether their uploads are public.
	Everyone chooses when System Settings doesn't restrict public uploads."""
	if not public_uploads_are_restricted():
		return True

	roles = set(frappe.get_roles(user))
	if "System Manager" in roles:
		return True

	# .get(): before migrate adds the field, System Settings has no such attribute
	allowed_roles = {
		d.role for d in frappe.get_cached_doc("System Settings").get("public_file_upload_roles") or []
	}
	return bool(roles & allowed_roles)


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user

	if user == "Administrator":
		return True

	if not doc.is_private and ptype in ("read", "select"):
		return True

	if user != "Guest" and doc.owner == user:
		return True
	if (
		user != "Guest"
		and ptype in ["read", "write", "share", "submit"]
		and frappe.share.get_shared(
			"File", filters=[["share_name", "=", doc.name]], rights=[ptype], user=user
		)
	):
		return True

	if doc.attached_to_doctype and doc.attached_to_name:
		attached_to_doctype = doc.attached_to_doctype
		attached_to_name = doc.attached_to_name

		try:
			ref_doc = frappe.get_lazy_doc(attached_to_doctype, attached_to_name)
		except (ModuleNotFoundError, ImportError):
			return False
		except frappe.DoesNotExistError:
			frappe.clear_last_message()
			return False

		if ptype in ["write", "create", "delete"]:
			return ref_doc.has_permission("write", debug=debug, user=user)
		else:
			return ref_doc.has_permission("read", debug=debug, user=user)

	return False


def get_permission_query_conditions(user: str | None = None) -> str:
	user = user or frappe.session.user
	if user == "Administrator":
		return ""

	if SYSTEM_USER_ROLE not in frappe.get_roles(user):
		return f""" `tabFile`.`owner` = {frappe.db.escape(user)} """

	# Custom DocPerm rows can outlive their DocType, drop those
	# before frappe.get_meta() below assumes the doctype still exists.
	candidate_doctypes = get_doctypes_with_read(user)
	existing_doctypes = set(
		frappe.get_all("DocType", filters={"name": ["in", candidate_doctypes]}, pluck="name")
	)
	readable_doctypes = [dt for dt in candidate_doctypes if dt in existing_doctypes]

	openly_readable_doctypes, owner_restricted_doctypes = _split_doctypes_by_owner_constraint(
		readable_doctypes, user
	)
	# a doctype that requires an owner constraint is never additionally scoped by User
	# Permissions here - same "if_owner takes priority, else check user permissions" rule
	# used for normal list queries (see database/query.py::get_permission_conditions)
	openly_readable_doctypes, user_perm_restricted_doctypes = _split_doctypes_by_user_permissions(
		openly_readable_doctypes, user
	)

	conditions = [
		"(`tabFile`.`is_private` = 0)",
		f"(`tabFile`.`attached_to_doctype` IS NULL AND `tabFile`.`owner` = {frappe.db.escape(user)})",
	]

	if openly_readable_doctypes:
		readable_doctypes = ", ".join(repr(dt) for dt in openly_readable_doctypes)
		conditions.append(f"(`tabFile`.`attached_to_doctype` IN ({readable_doctypes}))")

	# these doctypes only grant "read" to their owner (if_owner), so a File attached to one
	# of them may only be listed if the requesting user owns the referenced document or it
	# was individually shared with them.
	for doctype in owner_restricted_doctypes:
		table = get_table_name(doctype, wrap_in_backticks=True)
		conditions.append(
			_scoped_attachment_condition(doctype, user, f"{table}.`owner` = {frappe.db.escape(user)}")
		)

	# these doctypes grant unconditional role-level read, but this user is scoped by one or
	# more User Permissions (e.g. restricted to a specific Company) - only list a file if the
	# referenced record falls within that scope, or it was individually shared with them
	for doctype, field_conditions in user_perm_restricted_doctypes.items():
		conditions.append(_scoped_attachment_condition(doctype, user, " AND ".join(field_conditions)))

	return "(" + " OR ".join(conditions) + ")"


def _scoped_attachment_condition(doctype: str, user: str, exists_condition: str) -> str:
	"""Build `(attached_to_doctype = X AND (EXISTS(...) OR individually shared))`."""
	table = get_table_name(doctype, wrap_in_backticks=True)
	shared_names = frappe.share.get_shared(doctype, user)
	shared_condition = ""
	if shared_names:
		shared_list = ", ".join(frappe.db.escape(name, percent=False) for name in shared_names)
		shared_condition = f" OR `tabFile`.`attached_to_name` IN ({shared_list})"

	return f"""(`tabFile`.`attached_to_doctype` = {frappe.db.escape(doctype)}
		AND (
			EXISTS (
				SELECT 1 FROM {table}
				WHERE {table}.`name` = `tabFile`.`attached_to_name`
				AND {exists_condition}
			){shared_condition}
		))"""


def _split_doctypes_by_owner_constraint(doctypes, user):
	"""Split doctypes into those the user can read unconditionally vs. only as owner ("if_owner").

	Single doctypes have no per-record table (their fields live in `tabSingles`), so they can't
	be scoped with a `SELECT ... FROM tab<Doctype>` check and are always treated as openly readable.
	"""
	openly_readable, owner_restricted = [], []
	for doctype in doctypes:
		if frappe.get_meta(doctype).issingle:
			openly_readable.append(doctype)
			continue
		role_permissions = get_role_permissions(doctype, user=user)
		if requires_owner_constraint(role_permissions):
			owner_restricted.append(doctype)
		else:
			openly_readable.append(doctype)
	return openly_readable, owner_restricted


def _split_doctypes_by_user_permissions(doctypes, user):
	"""Split doctypes into those unaffected by User Permissions vs. those scoped by them.

	Mirrors the simplified, non-recursive semantics list queries already use for their own
	doctype (db_query.py::add_user_permissions / database/query.py::get_user_permission_conditions)
	- not the full has_user_permission() used for single-document checks, which additionally
	does tree traversal and isn't expressible as a flat SQL condition.
	"""
	user_permissions = frappe.permissions.get_user_permissions(user)
	if not user_permissions:
		return doctypes, {}

	strict_user_permissions = frappe.get_system_settings("apply_strict_user_permissions")

	unrestricted, restricted = [], {}
	for doctype in doctypes:
		if frappe.get_meta(doctype).issingle:
			unrestricted.append(doctype)
			continue
		field_conditions = _get_user_permission_field_conditions(
			doctype, user_permissions, strict_user_permissions
		)
		if field_conditions:
			restricted[doctype] = field_conditions
		else:
			unrestricted.append(doctype)
	return unrestricted, restricted


def _get_user_permission_field_conditions(doctype, user_permissions, strict_user_permissions) -> list[str]:
	"""SQL conditions (to be AND'd) restricting `doctype` rows to those permitted by `user_permissions`."""
	link_fields = [{"options": doctype, "fieldname": "name"}, *frappe.get_meta(doctype).get_link_fields()]
	table = get_table_name(doctype, wrap_in_backticks=True)

	conditions = []
	for df in link_fields:
		if df.get("ignore_user_permissions"):
			continue

		permitted = user_permissions.get(df.get("options"))
		if not permitted:
			continue

		docs = [
			p.get("doc")
			for p in permitted
			if not p.get("applicable_for") or p.get("applicable_for") == doctype
		]
		if not docs:
			continue

		field = f"{table}.`{df.get('fieldname')}`"
		docs_list = ", ".join(frappe.db.escape(doc, percent=False) for doc in docs)
		if strict_user_permissions:
			conditions.append(f"{field} IN ({docs_list})")
		else:
			conditions.append(f"(ifnull({field}, '') = '' OR {field} IN ({docs_list}))")

	return conditions


# Note: kept at the end to not cause circular, partial imports & maintain backwards compatibility
from frappe.core.api.file import *
