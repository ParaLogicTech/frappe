# How this fork differs from Frappe v16

Differences between ParaLogic's fork and upstream [frappe/frappe](https://github.com/frappe/frappe) `version-16`, for
developers and coding agents. **Where this file contradicts upstream documentation, this file is right.** The upstream
base version is the first part of `__version__` in `frappe/__init__.py`. Paths are relative to `frappe/`.

```bash
git fetch https://github.com/frappe/frappe version-16
git diff --stat FETCH_HEAD...version-16
```

version-16 started from upstream v16 with the fork's `version-15` recorded as merged (a `-s ours` merge), and the
fork's changes were ported on top of v16's code. Later `version-15` changes come over by merging `version-15` into
`version-16`; a change to code v16 rewrote has to be ported by hand in that merge.

## Changed upstream behaviour

Read this first: these differences are the most likely to surprise someone who knows stock Frappe.

### Relaxed or disabled checks

- **Deleted Document restore** doesn't require System Manager; it still requires create permission on the DocType
  and read permission on the document. Bulk restore still requires System Manager.
  (`core/doctype/deleted_document/deleted_document.py`)
- **Permission rows above level 0** don't need a level-0 row for the same role, so a role can grant field-level
  access only. Document access still comes from level-0 rows. (`core/doctype/doctype/doctype.py`)
- **`run_doc_method`** skips the docstatus-transition check on the document the client sends, so read permission is
  enough to call a whitelisted method on a submitted document (upstream also needs submit). The timestamp check stays
  and `save()` still checks transitions. (`handler.py`, `check_if_latest(check_docstatus_transition=)`)
- **Prepared reports** aren't switched on automatically after 15 s. (`core/doctype/report/report.py`)
- **Assignments** set, move and clear a document's `assigned_to` only when it's a Link to User, so a field linking
  elsewhere (e.g. to an Employee) keeps its value. (`desk/form/assign_to.py`)
- **Saving a User** doesn't update the existing Contact's name or numbers. (`core/doctype/user/user.py`)
- **After login**, System Users go straight to `/desk` (not the `/apps` launcher) unless a default app is set; website
  users keep upstream's routing. (`apps.py`, `get_default_path`)
- **Notification conditions** can also read records: `frappe.get_cached_value`, `frappe.get_list` / `get_all`,
  `frappe.db.get_value` / `get_single_value` / `exists` / `count` / `get_list` / `get_all`, and `cint` / `cstr` / `flt`.
  Upstream allows only `doc`, `nowdate` and the `frappe.utils` data helpers. In both, conditions can't write or call
  document methods other than reads. (`utils/safe_exec.py`, `expression_safe_globals_with_reads`)
- **Integration Request** logs aren't auto-cleared (upstream: 90 days). (`hooks.py`, `default_log_clearing_doctypes`)
- **Received emails** reopen an Issue only when it's Replied, like other DocTypes (upstream: from any status).
  Feedback and Automated Message communications don't update the parent at all.
  (`core/doctype/communication/communication.py`)
- **Website top bar**: a parent item may have both a URL and children. (`website/doctype/website_settings/`)
- **Query report export**: Currency columns aren't rounded to their precision, and CSV keeps ISO dates instead of the
  system date format. (`desk/query_report.py`, `format_fields`)
- **Naming-series validation** doesn't log errors. (`core/doctype/document_naming_settings/`)
- **Email composer** blocks Send until its content and signature are set, so an email, such as an error report,
  can't be sent empty. (`public/js/frappe/views/communication.js`) The error dialog's Report button no longer fails
  before a message dialog has been shown. (`public/js/frappe/request.js`)
- **Dock:** the icon of a workspace stays lit while its sidebar shows, not only on the workspace page.
  (`public/js/frappe/ui/sidebar/sidebar.js`: `stands_for_shell`)
- **DocField and Customize Form Field** have a flat field order: the main properties come first in three columns, without
  sections. A new upstream field goes next to a related one. (`core/doctype/docfield/`, `custom/doctype/customize_form_field/`)
- **Default email template** is inserted automatically in a document's first email, as in v15. Upstream shows a bar with
  an Apply button, which the fork keeps for emails that already have content. (`public/js/frappe/views/communication.js`)
- **SMS receivers** in a Notification may be fields without the Phone or Mobile option (e.g. a Data field holding a
  number); upstream refuses them. (`email/doctype/notification/notification.py`)
- Upstream patches `v15_0.set_contact_full_name` and `v16_0.add_app_launcher_in_navbar_settings` are commented out.

### Stricter checks

- **OAuth clients** sign in as their `token_endpoint_auth_method` says, as upstream develop does and v16 doesn't: a
  Basic header, the secret in the body, or no secret, which requires PKCE. This covers token, refresh and revocation
  requests. Refresh tokens and revocation work only for the client a token was issued to; authorization codes expire
  after 10 minutes and need the redirect URI they were issued for. Refreshing revokes the old token, a client uses only
  the response types of its own flow, and may have several redirect URIs. From frappe#41546, #41548, #41549, #41550,
  `2ac9b897ab`, `35c15fe4f7`, `df530256b3`, `a24aa32671`, `776bc3cbda` and `802b9d910f`.
  The patch `fork_keep_oauth_client_secret_in_body` sets existing clients to "Client Secret Post", which is how they
  had to sign in before. (`oauth.py`, `auth.py`, `integrations/oauth2.py`)
- **Number Card** aggregates only numeric fields the user can read. **Dashboard Chart** checks read permission on the
  parent DocType of a child-table chart, and limits a Group By chart of any type to its Number of Groups.
  (`desk/doctype/number_card/`, `desk/doctype/dashboard_chart/`)
- **`order_by` / `group_by`** reject `CASE`, like `IF`, in the old `DatabaseQuery` (`model/db_query.py`). v16's
  query engine, which `get_list` uses, takes plain fields only anyway.
- **Session id** is read only from the `sid` cookie, and a `sid` request parameter is removed from `form_dict`, so
  methods never get it. (`sessions.py`) API tests log in through the cookie: when merging upstream tests, drop
  `"sid": self.sid` from request params, and commit data a test reads back through a request.
- **Uploads stay private** for users who can't upload public files, unless they're attached where attachments are
  meant to be public (the DocType's `make_attachments_public` or the field's `make_attachment_public`). This applies
  when System Settings → "Only allow System Managers to upload public files" is on, which the fork makes the default
  (patch `v16_0.fork_restrict_public_uploads` turns it on for existing sites). System Managers, the roles listed
  under it (`public_file_upload_roles`) and server code that skips permissions still choose; guests are covered too.
  A new upload asked for as public is stored as private instead (upstream refuses it), and making an existing file
  public is refused. Website settings whose images visitors see (About Us Settings, Web Form, Website Settings,
  Website Slideshow: `WEBSITE_ATTACHMENT_DOCTYPES`) let anyone who can edit them choose too. For users who can't
  choose, the uploader greys out the Private checkbox and hides "Set all public", as upstream does.
  Uploads start public wherever attachments may be public, including those website settings and a file dropped on a
  form. `frappe.utils.can_upload_public_files()` reads the server's answer from boot. A file sent with both content
  and a URL is a new upload, whatever its URL says.
  (`core/doctype/file/file.py`, `keep_private_outside_public_attachments`; `public/js/frappe/file_uploader/`)
- **Print settings** give the same error for a missing document as for one the user can't read.
  (`printing/page/print/print.py`)
- **`run_doc_method`** filters request arguments like `frappe.call` and the v2 API do (`get_newargs`): it drops
  `ignore_permissions`, `flags` and arguments the method doesn't take. Upstream passes them all through. A method
  that takes `args` still gets the whole dict. A request without arguments runs the method with its defaults;
  upstream passes `None` as its first argument. (`handler.py`) The REST document-method routes (`execute_doc_method`)
  filter the same way, and check the HTTP methods the method allows. (`api/v1.py`, `api/v2.py`)
- **Renaming from a request** can't send `force`, so the DocType's "Allow Rename" setting always applies.
  `Document.rename` takes no `force` (or the unused `validate_rename`) and allows only POST; server code calls
  `_rename(force=True)`.
  `frappe.rename_doc` isn't whitelisted: requests to it go to `frappe.model.rename_doc.rename_doc_from_request`
  (`override_whitelisted_methods`), which takes `doctype`, `old`, `new` and `merge`. Python callers of
  `frappe.rename_doc(force=True)` are unchanged. Upstream takes `force` from the request in both.
  (`model/document.py`, `model/rename_doc.py`, `__init__.py`, `hooks.py`)
- **Auto Email Report** runs its report as the report's user ("Based on Permissions For User"), so the report's
  roles and the permission checks in its own code apply to that user. Upstream passes the user only to the filter
  checks and runs the report as the session user, which is Administrator in the scheduler. A report whose user
  lacks its roles now fails instead of sending. (`email/doctype/auto_email_report/auto_email_report.py`, `run_as`)
- **`get_sms_defaults`** (fork-only, SMS dialog) requires read permission on its document and, through
  `get_contact_number`, on the contact. (`core/doctype/sms_template/sms_template.py`)

### Different defaults

| Setting | Fork | Upstream |
|---|---|---|
| Time zone fallback (`utils/data.py`) | `Asia/Karachi` | `Asia/Kolkata` |
| First day of the week | Monday | Sunday |
| Time format (System Settings) | `hh:mm:ss a` (12-hour); `hh:mm a` also offered | `HH:mm:ss`, `HH:mm` only |
| "Only allow System Managers to upload public files" | on | off |
| `link_field_results_limit`, search page length | 20 | 10 |
| PDF margins (`utils/pdf.py`) | 8 mm | 15 mm |
| Alert sound volume | 0.5 | 0.2 |
| `make_property_setter(is_system_generated=)` | `False` | `True` |
| `bootinfo.error_report_email` (`boot.py`) | falls back to ParaLogic's address | no fallback |
| Contact / Address names | series `CONT-.#####` / `ADDR-.#####` | person or party name |
| Google Analytics anonymise IP (Website Settings) | off | on |
| Build, Integrations, System, Email, Automation and Printing workspaces | System Manager only | everyone |
| MCP access for AI clients (System Settings `enable_mcp`) | off; upstream's patch that turns it on is left out | on |
| Default print font (`get_font` in `www/printview.py`) | v15's list (Inter, Helvetica, Arial, …), then upstream's | Inter, then system fonts, without Helvetica and Arial |

Old sites stored the time format as "12 Hour" / "24 Hour": patch `v16_0.fork_time_format_strings` converts them,
and `frappe.locale` still maps the old values. In JS, `frappe.datetime.get_user_time_fmt()` gives the moment format
(` a` → ` A`), `get_datepicker_time_fmt()` the datepicker's, and `get_time_hour_format()` stays for apps. Excel
exports write ` a` as `AM/PM`.

### Changed semantics and signatures

- **Mapper** (`model/mapper.py`):
  - `get_mapped_doc(explicit_child_tables=)`, and `from_docname` may be a Document, used as it is without reloading.
  - Table-map `condition` / `filter` get `(source_d, source_doc, target_doc)`; `postprocess` gets `target_parent`;
    `table_maps["postprocess"]`.
  - Fields marked No Copy on the source or the target aren't copied. Upstream looks at the source only.
  - `map_child_doc(target_d=)` maps into an existing row; `map_docs(method_supports_list=)`.
  - Args in `frappe.flags.args`; `frappe.flags.postprocess_after_mapping`.
- **`get_system_managers()`** (`utils/user.py`) returns plain addresses from the User's `email` field;
  `formatted_addresses=True` gives `Name <address>`; upstream's `only_email` is accepted. Administrator is included
  once its email is changed from the placeholder `admin@example.com`. `frappe.email.get_system_managers()` wraps it.
- **`search_widget`** (`desk/search.py`): an exact name match comes first on every page (in SQL), then match
  position, then the DocType's sort field, then usage (upstream ranks usage before the sort field). Results are
  formatted except the name (`format_values=1`), never for link validation.
- **`import_file_by_path`** (`modules/import_file.py`) re-imports when `modified` differs at all (upstream: only when
  newer). DocType shows "newer JSON" on any difference. Report `add_total_row` syncs from JSON; `disabled`,
  `prepared_report` and `default_print_format` are kept from the database.
- **Roles**: `Role.remove_roles` deletes only User and Role Profile rows; `User.set_role_list` sets roles without
  wiping others. Role profiles otherwise follow upstream v16 (several per user). The User list filters by any of a user's
  profiles (`role_profile` of User Role Profile); upstream filters by the first only.
- **Contact**: primary/secondary email and mobile are synced with the child tables, replacing upstream's "only one
  primary" validation.
- **Value cache**: upstream v16 clears `db.value_cache` per doctype on writes; the fork's `db.clear_value_cache
  (doctype)` also runs for `db.delete` and `db.bulk_update`, and `frappe.clear_cache()` (no arguments, e.g. after a
  rename) clears it all. `db.set_value(notify=True)`.
- `get_desk_link` uses `get_url_to_form` and shows the name.
- Version diffs compare formatted values (Int with thousand separators, Percent without `.00`), with upstream's link
  titles.
- Website home page: hooks win over role home pages. (`website/utils.py`)
- Some return type hints are removed (`-> "Document"` on `get_doc`, `new_doc`, `insert`, …).
- **Whitelisted method type checks** pass a dict, list, set or tuple argument through as the caller's object unless
  pydantic converted something in it. Upstream passes pydantic's rebuilt copy, so a `frappe._dict` arrives as a
  plain dict and changes the method makes to the argument don't reach the caller. (`utils/typing_validations.py`)
- **Empty values**: a whitelisted method argument sent as `""` (form-encoded requests send unset values that way)
  becomes `None` when its type hint takes `None` but rejects `""`, e.g. `float | None` or `bool | None`. Upstream
  raises a type error.
- **JSON error responses** (`utils/response.py` `report_error`): when the response can't be serialised for any
  reason, it falls back to the error keys alone. Upstream does that only for a `TypeError`.
- **developer_mode** also lets Customize Form edit core and Single DocTypes and makes system-generated Custom Fields
  editable and renamable.
- **Customize Form** saves the field order only when standard fields are moved. Moved custom fields keep their place
  through `insert_after`, except where that isn't enough, e.g. a custom Section Break. Upstream saves it for any move.
- **Upload names with `#`, `%`, `?`, `/` or `\`**: a file is saved with those characters replaced by `_`, and the
  check for a name already taken now looks at that saved name. Upstream checks the name as uploaded, which is never
  on disk, so a different file uploaded under the same name overwrote the earlier one in place, at the same URL.
  (`core/doctype/file/utils.py`, `generate_file_name`)
- **Amending a document** lists the attachments that couldn't be copied from the cancelled one. Upstream only logs an
  error. (`model/document.py`)
- **Deleting a document with attachments** keeps the messages added earlier in the request. Upstream clears them all
  along with the deleted document's own "not found" messages; the fork clears only those.
  (`core/doctype/file/file.py`, `validate_protected_file`, `add_comment_in_reference_doc`)
- **Failed background actions** (`Document.queue_action`) add an Error Log linked to the document, and the comment on
  the document has only the error message. Upstream puts the full traceback in the comment and logs nothing.
  (`model/document.py`, `execute_action`)
- **Email template** (`templates/emails/standard.html`, `public/scss/email.bundle.scss`): the brand logo is 60 px
  high and isn't a link (upstream: 28 px, linked to the site URL). The email container is always full width
  (upstream: a 600 px card when there's a header).
- **`get_print_settings`** (`public/js/frappe/form/print_utils.js`) takes `orientation` as a 9th argument, after
  upstream's `can_include_filters`.
- **Discard** isn't offered on draft documents. Upstream's sets only the document's own docstatus: child rows stay drafts,
  and `on_cancel` and `on_trash` don't run. (`public/js/frappe/form/toolbar.js`)
- **Amounts in words** (`money_in_words`) use the currency's number format for million or lakh, then the system's.
  Upstream uses only the system's.
- **New documents** get user defaults in read-only Link fields that are mandatory, e.g. Company. Upstream skips all
  read-only fields. (`public/js/frappe/model/create_new.js`)
- **Empty read-only fields** are hidden on sites from version-15 too: a patch switches on System Settings
  `hide_empty_read_only_fields`, which is on by default on new sites.
- **Link filters** (lists, reports, trees, select dialogs) take any record the user can read. Upstream drops a filter on
  a record the search leaves out, e.g. a disabled one, and shows everything. (`client.py`, `form/controls/link.js`)
- **Blank route options** stay blank in the URL (`?branch=`), so they clear a filter's default. Upstream writes
  "undefined" or "null". (`public/js/frappe/router.js`)
- **Link dropdowns with a custom query** always ask the server. Upstream lets the browser reuse the list for up to 6
  minutes, which can show old stock quantities. (`form/controls/link.js`)
- **Ctrl+P** prints the form or report on screen. Upstream binds it for every page, to the form set up last.
  (`form/form.js`, `views/reports/query_report.js`)
- **Report Builder** edits and copies the plain text of Data cells, not the escaped HTML. (`views/reports/report_view.js`)
- **Lists**: clearing a filter puts its box back on its own match type, "subtree of" filters show in their box, a filter
  added while more rows load starts at the first row, the arrow keys start at the first row. (`list/`,
  `ui/filters/filter_list.js`)
- **Report print view** has "Insert Page Breaks Between Groups", read by the reports' templates.
  (`printing/page/report_print/report_print.js`)
- **Deleting a document** deletes only that one, and fails if it's still linked. Upstream offers to delete all linked
  documents: here only forms that set `frm.delete_all_linked_docs` do. (`public/js/frappe/form/form.js`)
- **Grid paste** (`form/controls/table.js`) also fills tables in dialogs, and reads dates typed in the user's order
  with any separator (`frappe.datetime.guess_to_str`).

## Fork features

### SMS

- **SMS Queue** (+ Recipient) and **SMS Template** are new; the fork's **SMS Log** replaces upstream v16's (hash
  names, Datetime `sent_on`, reference fields). The scheduler flushes the queue and clears it daily.
- **SMS Settings**: `number_formatter`, `response_validation`, `error_message` (safe_eval code); `promotional` flag
  on parameters.
- **`send_sms`** takes a notification key, reference and party documents, a promotional flag and queueing options
  (send later, priority), via `queue_or_send_sms`. It creates a Communication per SMS and reports status per number.
  Upstream's `send_sms` hook is called by `send_via_gateway`, and SMS counts as set up with it, without a gateway URL.
- Hook `update_sms_request_params`; site config `enable_automated_sms`, `mute_sms` (`frappe.are_sms_muted()`);
  Desk `sms_manager.js`. OTP SMS use the same gateway and formatter, and the log hides the OTP. A gateway that
  doesn't answer within 60 seconds counts as failed.

### Notifications

- **Notification Count** (new): sends per document, child row, notification key and channel (Email, SMS, System
  Notification), with last scheduled/sent times. Desk: `frappe.get_notification_count(_str)`.
- **Notification** fields: `notification_key` (defaults to the name), `send_only_once`, `timeline_field`,
  `with_container`; jinja `recipient` on recipient rows. `email_template` alone selects the template (upstream v16),
  which also gets the notification's context (`{{ doc.field }}`; upstream: bare fields only),
  and system notifications use the Subject and Message like upstream v16. Saving clears it on other channels than
  Email, where upstream refuses to save.
- Controller hooks `validate_notification(notification_key, child_doctype, child_name, throw)` (block any channel) and
  `get_notification_attachment(notification_key)`; `has_notification()`.
- Child-row notifications: `doc.run_method(..., context=)`; `frappe.sendmail`, Email Queue and
  `enqueue_create_notification` carry `notification_key`, `child_doctype`, `child_name`;
  `enqueue_create_notification` also takes `enqueue_after_commit`.
  `make_notification_logs_for_role`.
- **Communication**: medium `WhatsApp`; type Feedback (upstream v16 has only Communication and Automated Message);
  Feedback and Automated Message on the timeline (realtime, with attachments); SMS delivery status;
  `make(timeline_doctype, timeline_name)`.
- **Activity feed**: `doc.get_feed()` → Activity Log via the `update_feed` doc event.

### Contacts, addresses and regional

- **Contact**: `email_id_2`, `mobile_no_2`, `tax_cnic`; whitespace cleaned, duplicates removed, numbers and IDs
  validated per country. Primary contact pushed to linked documents implementing `update_primary_contact`. Extended
  `get_contact_details`; `get_all_contact_nos`, `add_phone_no_to_contact`; rewritten `contact_query`. Contact
  permissions are the fork's (no "All: create own" row).
- **Address**: whitespace clean-up, `address_title` from the first link; primary address pushed to linked documents
  implementing `update_primary_address`. `get_default_address(primary_only, shipping ordering)`, whitelisted
  `get_company_address(shipping_address)`, portal list via the user's contact links (with upstream's filters),
  rewritten `address_query`. `render_address` falls back to the standard template when there's no Address Template.
- Desk: `address_and_contact.js` (number selects and dialogs).
- **Contact and Address quick entry** extend upstream's: a new record is also linked to the party of the form it's
  created from (`frappe.dynamic_link`) when the link field isn't filtered by one, and a party's form with unsaved changes
  isn't reloaded. Contact uses the fork's own number and email fields instead of upstream's three extra ones.
  (`public/js/frappe/utils/address_quick_entry.js`, `contact_quick_entry.js`)
- **`frappe.regional`** (`regional/`): mobile and tax ID formatting and validation for Pakistan and UAE; duplicate tax
  ID / mobile / email checks.

### Printing and signatures

- **Signed Document**, **Signed Document Signatory**, **Print Format Signatory**, **Digital Signature Settings**
  (`printing/doctype/`): signatures drawn in the print view and stamped into the PDF; optional digital signing
  (pyhanko). Every signatory not marked optional has to sign.
- Print view: a Sign button; Print Settings `print_as_primary_button` (PDF is the primary button otherwise) and
  Ctrl+P runs the primary button. Print Now is in the menu when PDF is primary.
  It opens with the default print format. Upstream opens with the one the user last picked.
  Changing the format keeps the letter head on screen, unless one of the two formats has its own.
- Print Format `css_file_path`, `signatories`; hook `print_include_css` (before upstream's page-size CSS).
- PDF: wkhtmltopdf options as `.print-format` rules in CSS comments, `footer-spacing`, Custom page size fix. File names
  include the document title; multi-PDF downloads take `filename`; raw printing gets `args`.
- `pypdf` 7.2.0 (upstream: 6.21.4). `utils/pdf_generator/pdf_merge.py` adds pages to the writer before merging headers
  and footers, which `pypdf` 7 requires.
- Templates are looked up in the print format's module first. Letter heads render with jinja in boot.
  `get_print_settings` goes through `run_method`, also for the settings a print may override, and can show the
  document's fields.
- **Report printing** uses upstream's report print page; a report's `orientation` and `no_letterhead` filters set its
  defaults. (`printing/page/report_print/report_print.js`)

### Documents and model

- **Auto Value Setter** (new; per DocType via `allow_auto_value_setter`): sets field values from conditions before
  insert and save, on parent and child rows. Setters run in the order they were created (v15 fork: last edited first).
- **Document**: `flags.disallow_on_submit` + `get_fields_for_disallow_on_submit()` lock allow-on-submit fields per
  document; `before_validate_links` hook (before upstream's link prefetch); `has_method(doctype, method)`;
  `update_if_missing(force_fields)`; `round_floats_in(excluding=)`; `get_formatted(precision, negative_value)`;
  module-level `notify_doc_update()`.
- **Naming**: `()` allowed in series; `series_value_field` stores or reuses the number in a field; date parts from
  `doc.creation`; naming rules skip child tables. Series `current` is a `bigint`.
- **Queries**: `subtree of` / `not subtree of` filters in the query engine (`database/query.py`) and the filter UI;
  `Engine.get_query(require_read=False)`; `DatabaseQuery(additional_conditions=)` on the old `model/db_query.py` only.
  Time values in SQL keep microseconds.
- **`None` in filters**: `get_all` / `get_list` with `{"field": None}` also match blank text, and 0 in number and
  checkbox fields, as in v15. Upstream v16 matches only NULL. Date and time fields match only NULL, and so do
  `frappe.db.get_value` and `frappe.qb.get_query`, as upstream. (`database/query.py`)
- **SQL conditions for raw queries**: `build_match_conditions` and `get_filters_cond` put each condition in brackets, as
  in v15, so callers can join them to their own with `and`; upstream v16 leaves the brackets to the caller.
  `get_filters_cond` also keeps the caller's `conditions` when there are no filters, and doubles the `%` in `like`
  values. (`database/query.py`, `desk/reportview.py`)
- **Query values** on MariaDB: a `set` works in `in %s`, and `frappe.db.escape` takes numbers and dates, as with v15's
  PyMySQL driver. (`database/mariadb/mysqlclient.py`)
- `frappe.utils.status_updater.StatusUpdater` (completion %, over-allowance) for apps to share.
- Hook `additional_doctype_permissions`: permission rows added to a DocType's meta in memory, per DocType. An entry
  is a row, or the dotted path of a function that gets the meta and returns rows. Rows are cached with the meta:
  clear the DocType's cache when what the function reads changes. Not applied during patches and installs.
- `meta.get_label(default)`; `frappe.catch_realtime_msgprint`; `get_fetch_values(skip_fetch_if_empty)` (a fetched
  value the user can't read is skipped silently); workflow `update_value = "__user"`; ToDo `title` (the assign
  dialog's Title is saved); Server Script event `On Change`.
- **Formatters** (`utils/formatters.py`): `format_value(precision=)`, Int with thousand separators, Percent without
  `.00`, DocField `force_currency_symbol`.

### Reports, lists and Desk

- **Grouped reports**: `group_report_data`, `flatten_grouped_report_data`, `hide_columns_if_filtered`,
  `group_report_data_in_printable_format`, `print_report_groups`; `with_total_row`, `_excludeFromTotal` rows, `_bold`
  rows.
- **Link columns to a DocType the user can't read**: the report is refused, as on v15. Upstream v16 shows it.
  (`desk/query_report.py`, `get_user_match_filters`)
- **Link columns with `ignore_user_permissions`**: the report's rows aren't filtered by the user's User Permissions on
  that column, and users who can't read its DocType can still run the report. Another column of the same DocType
  without it is still checked. Only the report itself can set it, for that fieldname and DocType: in saved and custom
  columns it's ignored. (`desk/query_report.py`)
- **Export** sends the rows on screen (`report_data` / `visible_columns` / `add_total_row`) instead of re-running the
  report, except for background exports and 1M+ rows; a re-run flattens grouped results. Excel keeps upstream's
  formats and adds a frozen header (`make_xlsx(freeze_rows=)`); columns are a little wider (width / 8).
- **Query report**: cells can be edited inline (`getEditor`, `report_settings.onChange`, a column's
  `custom_editor`); `report_settings.prepare_column`; a filter's `on_change` still refreshes the report; filters
  from the route are set before a single refresh; `set_filter_value` returns a promise; the URL keeps a cleared
  filter that has a default; `print_hide` filters stay out of prints and exports.
- **Match conditions without read**: `build_match_conditions(..., require_read=False)` (`frappe.desk.reportview`)
  applies User Permissions, owner-only roles, shares and permission query conditions even when the user's roles
  can't read the doctype, for a report's own queries on it.
- **Multi-select dialog**: the first search waits for the filters' defaults (`FieldGroup.defaults_set` is the
  promise), and the filter changes they cause don't search again; replies from an older search are dropped. A cleared
  filter doesn't fall back to its default (upstream's `get_value() || df.default`); date ranges filter `between`,
  tree links `subtree of`. The dialog's filter replaces the query's on the same field, empty ones aren't sent, and
  a custom query gets its filters unchanged. Selection banner, `single_selection`, `initial_page_length`, `columns`,
  `name_label`.
- **Formatting** (`public/js/frappe/form/formatters.js`): `frappe.format` options `css`, `css_class`, `indicator`,
  `link_href` / `link_onclick` / `link_target` / `link_title`, `label`, `right_align`, `no_newlines`;
  `frappe.form.global_formatters`; `frappe.format(..., standard)` skips custom formatters; `frm.set_indicator_formatter
  (..., apply_on_all_child_tables)`. Link anchors escape the name and title.
- **Link fields**: Tab moves on without picking a suggestion; "Loading…" and "no results" rows; 20 results; 150 ms
  debounce; a reply to an older search term is dropped; picking the same value again refetches; fetched fields are
  set after the link. Dynamic Links read their DocType by route, as `cur_frm` stays set after leaving a form.
- **Lists**: standard filters from child tables (hidden without access to the table's permlevel), clicking another
  value replaces a toolbar filter, a Document Status filter on submittable DocTypes, Check filters as
  Yes / No, Link filters starting at the user's default; `settings.button.get_class`, `hide_row_button`; the count
  includes the list's `or_filters`; `?selected_page_count=` sets the page size; `frappe.views.custom_view_classes`.
- **Grids**: `move_selected_rows`, per-row field properties, Delete shows the row count, rows selectable on read-only
  grids, Shift+Tab goes to the previous row's last column, `<table>_before_row_focused` / `_row_focused` /
  `_before_row_blurred` / `_row_blurred` / `_after_bulk_upload` triggers, template rows with the check and index columns (erpnext's
  `form_grid_templates`), `do_not_refresh` on property setters, `disable_sorting`, larger default page (500).
- **Forms**: linked documents are offered for cancelling only when `frm.cancel_all_submitted_linked_docs` is set;
  email replies go to the timeline's recipient and CC (`frm.email_cc_field`); new documents made from a form set only
  the first visible, editable link to it; `frm.check_if_unsaved()`, `frm.debounced_refresh_fields`,
  `ignore_close_confirmation`, `set_disallow_on_submit_fields_read_only`; quick entry is large and static and also
  shows Bold fields.
- **Other Desk**: Google Maps in the Geolocation field when Google Settings enables it (`www/desk.html` loads the
  API, `googlemutant.js` loads after Leaflet), signature pad, tree view rebuilds on return when its records changed,
  dashboard progress titles and Ctrl-click to a new tab, Error Log names its document, `frappe.show_progress`
  hides its own dialog, Text and Image fields `max_height`, Barcode hidden when read only, Float reformats on blur,
  page menu items found again by label return the anchor.
- **Time format**: the date, time and datetime controls follow the System Settings format string (see Different
  defaults). `frappe.datetime.get_datetime_as_string` always returns the stored format (`YYYY-MM-DD HH:mm:ss`), as
  on v15; upstream uses the site's time format, so with a 12-hour one, values set from it end in "am" or "pm".
- **`frm.disable_image_optimization`**: set by a form script, hides the uploader's "Optimize" checkbox for files
  uploaded to that form (sidebar, dropped on the form, Attach and Attach Image fields), for forms that read sizes
  from an image's pixels. Hides the option only: the upload API still accepts `optimize`. Optimize starts unticked.
  (`public/js/frappe/file_uploader/`, `form/controls/attach.js`)
- Upstream's Desk styles are kept; the fork adds only what its features need (template rows, image resize overlay,
  progress titles).

### Website

- **Contact Us**: query options table (Contact Query Option), map iframe/URL, confirmation email template, extra
  fields (escaped) in the forwarded email, `send_message` POST only, `process_contact_message`; settings reach every
  page via `update_website_context`.
- `google_tag_manager_id`; Google Analytics (gtag) and Tag Manager only outside developer mode.
- `navbar_class` in the page context replaces the fixed `navbar-light`; `custom_theme_bundle` replaces the theme CSS.
- Portal Menu Item `icon`; web forms without a Website Sidebar; Website Route Meta clears its route's cache on save;
  website SCSS radii are `!default`, so a theme can set them.
- Email Group `require_email_verification` is kept, but newsletters left frappe in v16.

### Integrations, security and admin

- Google Settings: Maps for geolocation. (Google Drive backups left frappe in v16.)
- **Desk-only methods:** `@frappe.whitelist(desk_only=True)` refuses website users (logged-in users who aren't
  System Users). An app whose `hooks.py` sets `desk_only_whitelist = True` makes all its whitelisted methods
  desk-only, except those marked `allow_website=True` or `allow_guest=True`. Checked in `is_whitelisted`, so it covers
  every request route (method calls, doc methods, dropdown queries, tree methods, document mappers) but not Python
  calls. (`__init__.py`, `is_desk_only`)
- Integration Request: `ip_address`, `url` index, empty JSON stored as NULL.
- Role `bypass_two_factor_auth`. Role "Impersonation User" may impersonate (not yourself, Administrator or Guest),
  as may users with upstream's `impersonate` permission.
- Site config `allowed_embedding_domains` (CSP `frame-ancestors`), `default_cookie_samesite`; `get_url` honours
  `host_name`. Login tokens (`one_time_login_key:*`, `login_token:*`) survive cache clears. The 2FA `tmp_id` is kept
  in localStorage, not a cookie.
- Utils: `clean_whitespace`, `sanitize_whitespace`, `round_half_up` / `round_half_down` / `round_half_away_from_zero`, `round_up` /
  `round_down`, `combine_datetime`, `original_name` helpers, `fmt_money(force_symbol)`, `get_link_to_form(target)`,
  `strip_html(repl)`.
- Jinja and Server Script globals add `datetime`, `len`, `cint` / `cstr` / `flt`, `get_cached_value`, `get_single`,
  `sorted` and the `original_name` helpers. Templates rendered with `restrict_globals=True` keep upstream's read-only
  document helpers.
- Fixtures: `sync_fixtures(force)`, export keeps `creation`, Custom Fields exported as system generated.

### Packaging and patches

- Version `<upstream>+pl.<n>`; releases via the Prepare Release workflow, which opens a release PR when there are
  unreleased changes, and Publish Release, which publishes the release once that PR is merged. Tags are
  `v16.*+pl.*`. GitHub runs schedules only from the default branch, so until that branch's workflow covers
  version-16, run `gh workflow run prepare-release.yml --ref version-16`. Upstream's release and asset workflows and
  `.releaserc` are deleted.
- Update check: `pyproject.toml`'s Repository and Bug Reports point at ParaLogicTech/frappe, so the weekly "New
  updates are available" popup offers the fork's releases. A newer `+pl.<n>` of the same upstream version counts as a
  patch update, and the latest release is picked by it too (`get_fork_release` in `utils/change_log.py`), since
  semantic_version doesn't compare build metadata.
- Dependencies `pyhanko`, `signature_pad`; `@paralogic/frappe-datatable` and `@paralogic/air-datepicker` replace the
  upstream packages (same bases as upstream v16); `frappe-quill-image-resize` is dropped (see Backports).
- Fork patches in `patches.txt`, including the `notification_type` → `notification_key` rename, plus
  `v16_0.fork_restrict_public_uploads`, `v16_0.fork_time_format_strings`,
  `v16_0.fork_set_homepage_from_app_to_desk`, `v16_0.fork_update_notification_fields` (leftover Email Templates, and
  System Notification text) and `v16_0.fork_delete_welcome_workspace`, which deletes the workspace v15 leaves behind.
- **Offsite backups**: v16 moved Google Drive, S3 and Dropbox backups to the `offsite_backups` app. The first patch,
  `v16_0.fork_check_offsite_backups`, marks the app as installed when a site has one of them enabled, so the settings
  stay and migrate creates the app's DocTypes. It stops migrate, even with `--skip-failing`, when the app isn't on the
  bench. Use ParaLogic's fork of the app.

## Backports

As close to upstream as possible. Where an entry differs, to fix a bug in upstream's code or to fit the fork, it
says how under **Differs from upstream**.

- Text editor image resize and alignment in frappe (`text_editor_image_resize.js`), replacing
  `frappe-quill-image-resize`, which bundled Quill 1, from develop `31758c5aec` and `779f70f74a`. **Differs
  from upstream:** v15 icons (`es-line-align*`), `btn` classes and v15 CSS variables instead of develop's tokens.
  (`public/js/frappe/form/controls/`, `public/scss/common/quill.scss`,
  `playwright/tests/control_text_editor_image.spec.js`)
- Switching a file between public and private, from develop `4a03c1f0a6` (#36589), `8a0a5ae07f` (#41785),
  `40049480e4` (#42397) and `4ee799b860`: a file whose name is taken in the other folder gets a new name instead of
  raising FileExistsError, and only the File being changed moves; other Files sharing its URL (found by URL alone,
  `e438e3a22f`) keep theirs (it's copied). From `9ae53512a6` and `95d6d2938c`: the move also updates the URL in a
  child-table row of the attached document, when exactly one row in that table holds the old URL. Only that part of
  `9ae53512a6`'s `file.py` change is ported: the fork already links child-table attachments to the parent its own
  way (`utils.py` `attach_files_to_document`). From `2c197b9f73` and `47493e8354`: deleting a File removes its data
  from disk only after the transaction commits. **Differs from upstream:** whether another File uses the URL is
  checked on the exact URL (upstream ignores case, which left public copies behind); a file doesn't take the URL of
  another File whose file is missing on disk; the document's timeline links get the new URL; and a missing attached
  document doesn't block the switch. (`core/doctype/file/file.py`, `utils.py`)
- Private files are matched on their exact URL, from develop `4fb0101e44`, `f689148c65` and `c241b22db9`. The
  database compares `file_url` regardless of case while files on disk are case-sensitive, so a user's own File
  `/private/files/REPORT.pdf` let them download someone else's `/private/files/report.pdf`. Covers serving a
  private file, removing an attachment by URL, and the access check for a new File pointing at an existing private
  file. (`core/doctype/file/file.py`, `utils.py`)
- `run_doc_method` sends back the document without the fields the user can't read at their permlevel, from develop
  `aff1ce224c` (its `handler.py` line only). **Differs from upstream:** strips a copy
  (`copy_with_fieldlevel_read_permissions`, as `frappe.client` does), so webhooks queued on the document during the
  method keep its values. (`handler.py`)
- Version data sent with a form (`docinfo.versions`) leaves out changes to fields the user can't read at their
  permlevel, keeping `name` and `docstatus`, from develop `eb3c578130`, `d1cffa010a`, `ca313e2e7a`, `1ffb02a84f`,
  `dfc604807e`, `3a038dbac0` and `82e99a101e` (upstream v16 filters only the activity timeline). **Differs from
  upstream:** without develop's `mask_version_data` (a separate feature). (`desk/form/load.py`,
  `core/doctype/version/version.py`, `tests/test_form_load.py`)
- Auto Email Report checks who may base a report on another user's permissions, on save, download and send now:
  only the user themself, or a System Manager choosing a user other than Guest or Administrator, from develop
  `b639f0336d` and `7e0b1b7901`. (`email/doctype/auto_email_report/auto_email_report.py`)
- Methods called through dropdown queries, tree views and document mappers run only for the HTTP methods they allow, as
  direct calls do, from develop `cd2126089d`. (`handler.py`, `desk/search.py`, `desk/treeview.py`, `model/mapper.py`)

"(backport #…)" commits in older history are from v14 and v15 and already upstream.

## Keeping this file current

- A PR that adds a fork feature, changes upstream behaviour or backports upstream code updates this file.
- After an upstream merge, remove entries upstream now has.
- No client names, client apps or client data.
