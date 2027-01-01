# How this fork differs from Frappe v15

Differences between ParaLogic's fork and upstream [frappe/frappe](https://github.com/frappe/frappe) `version-15`, for
developers and coding agents. **Where this file contradicts upstream documentation, this file is right.** The upstream
base version is the first part of `__version__` in `frappe/__init__.py`. Paths are relative to `frappe/`.

```bash
git fetch https://github.com/frappe/frappe version-15
git diff --stat FETCH_HEAD...version-15
```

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
- **Modules blocked on Administrator** are hidden for everyone except System Managers (upstream: everyone).
  (`config/__init__.py`)
- **Prepared reports** aren't switched on automatically after 15 s. (`core/doctype/report/report.py`)
- **Assignments** set, move and clear a document's `assigned_to` only when it's a Link to User, so a field linking
  elsewhere (e.g. to an Employee) keeps its value. (`desk/form/assign_to.py`)
- **Saving a User** doesn't update the existing Contact's name or numbers. (`core/doctype/user/user.py`)
- **`/apps`** is bypassed: the default path after login is always `/app`. (`apps.py`)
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
- **Email composer** blocks Send until its content (message, signature, template) is set, so an email, such as an
  error report, can't be sent empty. (`public/js/frappe/views/communication.js`) The error
  dialog's Report button no longer fails before a message dialog has been shown. (`public/js/frappe/request.js`)
- Upstream patches `v15_0.set_contact_full_name` and `v16_0.add_app_launcher_in_navbar_settings` are commented out.

### Stricter checks

- **OAuth token requests** must send the client's `client_secret` in the body, for every grant. An app with a
  public client overrides `authenticate_client` in its own validator. (`oauth.py`)
- **Number Card** aggregates only numeric fields the user can read. (`desk/doctype/number_card/number_card.py`)
- **`order_by` / `group_by`** reject `CASE`, like `IF`. (`model/db_query.py`)
- **Session id** is read only from the `sid` cookie. (`sessions.py`) API tests log in through the cookie: when merging
  upstream tests, drop `"sid": self.sid` from request params, and commit data a test reads back through a request.
- **Uploads stay private** unless they're attached where attachments are meant to be public (the DocType's
  `make_attachments_public` or the field's `make_attachment_public`). A new upload asked for as public is stored as
  private instead, and making an existing file public is refused. System Managers, roles listed in System Settings
  → Files → "Roles That Can Upload Public Files" (`public_file_upload_roles`), and server code that skips
  permissions still choose; guests are covered too. Website settings whose images visitors see (About Us
  Settings, Blog Settings, Web Form, Website Settings, Website Slideshow: `WEBSITE_ATTACHMENT_DOCTYPES`) let
  anyone who can edit them choose too. The uploader hides the Private checkbox and "Set all
  public" in that case. Uploads start public wherever attachments may be public, including those website settings
  and a file dropped on a form; upstream starts them private there. Upstream lets anyone choose. A file sent with both
  content and a URL is a new upload, and stays private if asked for as private; upstream takes its privacy from the
  URL. (`core/doctype/file/file.py`,
  `keep_private_outside_public_attachments`; `public/js/frappe/file_uploader/file_uploader.bundle.js`)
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
- **`get_contact_number`** requires read permission on the contact and on the reference document it's given, like
  upstream v16 (frappe#41327); upstream v15 checks neither. The SMS dialog's `get_sms_defaults` (fork-only)
  requires read permission on its document. (`core/doctype/sms_settings/sms_settings.py`,
  `core/doctype/sms_template/sms_template.py`)

### Different defaults

| Setting | Fork | Upstream |
|---|---|---|
| Time zone fallback (`utils/data.py`) | `Asia/Karachi` | `Asia/Kolkata` |
| First day of the week | Monday | Sunday |
| Time format (System Settings) | `12 Hour` / `24 Hour`, default `12 Hour` | format strings |
| `link_field_results_limit`, search page length | 20 | 10 |
| PDF margins (`utils/pdf.py`) | 8 mm | 15 mm |
| `make_property_setter(is_system_generated=)` | `False` | `True` |
| `bootinfo.error_report_email` (`boot.py`) | falls back to ParaLogic's address | no fallback |
| Contact / Address names | series `CONT-.#####` / `ADDR-.#####` | person or party name |

### Changed semantics and signatures

- **Mapper** (`model/mapper.py`):
  - `get_mapped_doc(explicit_child_tables=)`, and `from_docname` may be a Document, used as it is without reloading.
  - Table-map `condition` / `filter` get `(source_d, source_doc, target_doc)`; `postprocess` gets `target_parent`;
    `table_maps["postprocess"]`.
  - `map_child_doc(target_d=)` maps into an existing row; `map_docs(method_supports_list=)`.
  - Args in `frappe.flags.args`; `frappe.flags.postprocess_after_mapping`.
- **`get_system_managers()`** (`utils/user.py`) returns plain addresses from the User's `email` field;
  `formatted_addresses=True` gives `Name <address>`. Administrator is included once its email is changed from the
  placeholder `admin@example.com`. `frappe.email.get_system_managers()` wraps it.
- **`search_widget`** (`desk/search.py`): exact name match first, relevance by match position, formatted results (`format_values=1`).
- **`import_file_by_path`** (`modules/import_file.py`) re-imports when `modified` differs at all (upstream: only when newer). DocType shows
  "newer JSON" on any difference. Report `add_total_row` syncs from JSON.
- **Roles**: `Role.remove_roles` deletes only User and Role Profile rows. Role profiles add and remove their own roles
  without wiping others (`set_role_list`).
- **Contact**: primary/secondary email and mobile are synced with the child tables, replacing upstream's "only one
  primary" validation.
- **`get_value(..., cache=True)` entries are cleared on write**, so a cached read later in the transaction returns the
  new value (upstream v15 clears only the Single doctype cache; v16 restructures `db.value_cache` instead).
  `frappe.clear_document_cache` calls `db.clear_value_cache(doctype, name)`, which covers `set_value`, `db_set`,
  saves and `delete_doc`. `db.delete` and `db.bulk_update` clear the doctype, and `frappe.clear_cache()` (no
  arguments, e.g. after a rename) clears it all.
- `get_desk_link` uses `get_url_to_form` and shows the name.
- Version diffs compare formatted values (Int with thousand separators, Percent without `.00`).
- Website home page: hooks win over role home pages. (`website/utils.py`)
- Some return type hints are removed (`-> "Document"` on `get_doc`, `new_doc`, `insert`, …).
- **Whitelisted method type checks** pass a dict, list, set or tuple argument through as the caller's object unless
  pydantic converted something in it. Upstream passes pydantic's rebuilt copy, so a `frappe._dict` arrives as a
  plain dict and changes the method makes to the argument don't reach the caller. (`utils/typing_validations.py`)
- **Empty values**: a whitelisted method argument sent as `""` (form-encoded requests send unset values that way)
  becomes `None` when its type hint takes `None` but rejects `""`, e.g. `float | None` or `bool | None`. Upstream
  raises a type error; upstream `develop` instead sends JSON request bodies, where unset values arrive as `None`.
- **JSON error responses** (`utils/response.py` `report_error`): when the response can't be serialised for any
  reason, it falls back to the error keys alone. Upstream v15 does that only for a `TypeError`; any other error
  escapes the error handler, and the client gets the server's HTML error page instead of JSON.
- **developer_mode** also lets Customize Form edit core and Single DocTypes, makes system-generated Custom Fields
  editable and renamable, and allows deleting standard navbar items.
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
  the document has only the error message. Upstream puts the full traceback in the comment and logs nothing. The user
  who started it also gets a notification. (`model/document.py`, `execute_action`)
- **Bulk submit, cancel and update in the background** (20 documents or more) tell the user the result, with the
  documents that failed. Upstream shows them to nobody. The job also stops at its time limit; upstream counts the
  document it was working on as failed and goes on. (`desk/doctype/bulk_update/bulk_update.py`)
- **Email template** (`templates/emails/standard.html`, `public/scss/email.bundle.scss`): the brand logo is 60 px
  high and isn't a link (upstream: 40 px, linked to the site URL). The email container is always full width (upstream:
  600 px with a header) with less padding, and paragraphs in it keep their normal margins (upstream: 5 px).

## Fork features

### SMS

- **SMS Queue** (+ Recipient) and **SMS Template** are new; **SMS Log** is kept (upstream removed it). The scheduler
  flushes the queue and clears it daily.
- **SMS Settings**: `number_formatter`, `response_validation`, `error_message` (safe_eval code); `promotional` flag
  on parameters.
- **`send_sms`** takes a notification key, reference and party documents, a promotional flag and queueing options
  (send later, priority), via `queue_or_send_sms`. It creates a Communication per SMS and reports status per number.
- Hook `update_sms_request_params`; site config `enable_automated_sms`, `mute_sms` (`frappe.are_sms_muted()`);
  Desk `sms_manager.js`. OTP SMS use the same gateway and formatter, and the log hides the OTP. A gateway that
  doesn't answer within 60 seconds counts as failed.

### Notifications

- **Notification Count** (new): sends per document, child row, notification key and channel (Email, SMS, System
  Notification), with last scheduled/sent times. Desk: `frappe.get_notification_count(_str)`.
- **Notification** fields: `notification_key` (defaults to the name), `use_email_template` + `email_template`,
  `send_only_once`, `timeline_field`, `with_container`; jinja `recipient` on recipient rows.
- Desk plays a sound (`notification.wav`) when a notification arrives, at most once every 10 seconds across tabs.
- **Results of background tasks** (`utils/task_notification.py`): `notify_task_result` shows a message on screen, and
  also creates a Notification Log if the task took over 60 seconds or wasn't fully done. `notify_if_task_fails` wraps a
  task to do the same for its errors.
- Controller hooks `validate_notification(notification_key, child_doctype, child_name, throw)` (block any channel) and
  `get_notification_attachment(notification_key)`; `has_notification()`.
- Child-row notifications: `doc.run_method(..., context=)`; `frappe.sendmail`, Email Queue and
  `enqueue_create_notification` carry `notification_key`, `child_doctype`, `child_name`;
  `enqueue_create_notification` also takes `enqueue_after_commit`.
  `make_notification_logs_for_role`.
- **Communication**: medium `WhatsApp`; Feedback and Automated Message on the timeline (realtime, with attachments);
  SMS delivery status; `make(timeline_doctype, timeline_name)`.
- **Activity feed**: `doc.get_feed()` → Activity Log via the `update_feed` doc event.

### Contacts, addresses and regional

- **Contact**: `email_id_2`, `mobile_no_2`, `tax_cnic`; whitespace cleaned, duplicates removed, numbers and IDs
  validated per country. Primary contact pushed to linked documents implementing `update_primary_contact`. Extended
  `get_contact_details`; `get_all_contact_nos`, `add_phone_no_to_contact`; rewritten `contact_query`.
- **Address**: whitespace clean-up, `address_title` from the first link; primary address pushed to linked documents
  implementing `update_primary_address`. `get_default_address(primary_only, shipping ordering)`, whitelisted
  `get_company_address(shipping_address)`, portal list via the user's contact links, rewritten `address_query`.
- Desk: `address_and_contact.js` (number selects and dialogs), Contact and Address quick entry.
- **`frappe.regional`** (`regional/`): mobile and tax ID formatting and validation for Pakistan and UAE; duplicate tax
  ID / mobile / email checks.

### Printing and signatures

- **Signed Document**, **Signed Document Signatory**, **Print Format Signatory**, **Digital Signature Settings**
  (`printing/doctype/`): signatures drawn in the print view and stamped into the PDF; optional digital signing
  (pyhanko). Every signatory not marked optional has to sign.
- Print Format `css_file_path`, `signatories`; hook `print_include_css`; Print Settings `print_as_primary_button`.
- PDF: wkhtmltopdf options as `.print-format` rules in CSS comments, `footer-spacing`, Custom page size fix. File names
  include the document title; multi-PDF downloads take `filename`; raw printing gets `args`.
- Templates are looked up in the print format's module first. Letter heads render with jinja in boot.
  `get_print_settings` goes through `run_method` and can show the document's fields.

### Documents and model

- **Auto Value Setter** (new; per DocType via `allow_auto_value_setter`): sets field values from conditions before
  insert and save, on parent and child rows.
- **Document**: `flags.disallow_on_submit` + `get_fields_for_disallow_on_submit()` lock allow-on-submit fields per
  document; `before_validate_links` hook; `has_method(doctype, method)`; `update_if_missing(force_fields)`;
  `round_floats_in(excluding=)`; `get_formatted(precision, negative_value)`; module-level `notify_doc_update()`;
  `db.set_value(notify=True)`.
- **Naming**: `()` allowed in series; `series_value_field` stores or reuses the number in a field; date parts from
  `doc.creation`; naming rules skip child tables.
- **Queries**: `subtree of` / `not subtree of` filters; `DatabaseQuery(additional_conditions=)`.
- `frappe.utils.status_updater.StatusUpdater` (completion %, over-allowance) for apps to share.
- Hook `additional_doctype_permissions`: permission rows added to a DocType's meta in memory, per DocType. An entry
  is a row, or the dotted path of a function that gets the meta and returns rows. Rows are cached with the meta:
  clear the DocType's cache when what the function reads changes. Not applied during patches and installs.
- Hook `update_website_list_data`; `meta.get_label(default)`;
  `frappe.catch_realtime_msgprint`; `get_fetch_values(skip_fetch_if_empty)`; workflow `update_value = "__user"`;
  ToDo `title`; Server Script event `On Change`.

### Reports, lists and Desk

- **Grouped reports**: `group_report_data`, `flatten_grouped_report_data`, `hide_columns_if_filtered`,
  `group_report_data_in_printable_format`; `with_total_row`, `_excludeFromTotal` rows.
- **Link columns with `ignore_user_permissions`**: the report's rows aren't filtered by the user's User Permissions on
  that column, and users who can't read its DocType can still run the report. Another column of the same DocType
  without it is still checked. Only the report itself can set it: in saved and custom columns it's ignored.
  (`desk/query_report.py`)
- **Export** sends the data on screen (`report_data` / `visible_columns`) instead of re-running the report; Excel gets
  number and date formats and a frozen header. Report view cells can be edited inline.
- **Dashboard Chart**: child-table charts (`parent_document_type`), group-by limit.
- **Match conditions without read**: `build_match_conditions(..., require_read=False)` (`DatabaseQuery` and
  `frappe.desk.reportview`) applies User Permissions, owner-only roles, shares and permission query conditions even
  when the user's roles can't read the doctype, for a report's own queries on it.
- **Multi-select dialog searches**: the first search waits for the filters' defaults (Link defaults are set once
  validated; `FieldGroup.defaults_set` is the promise), and the filter changes they cause don't search again. Replies
  from an older search are dropped. Upstream's `get_value() || df.default` in `get_filters_from_setters` (frappe#39419)
  isn't kept: with it, a cleared filter that has a default still filters by the default.
- **Desk UI**: grid additions (move selected rows, per-row field properties, columns on editable grids, focus
  helpers), multi-select dialog banner and filters, list paging button, standard filters from child tables and tree
  links, form indicator formatter, richer `frappe.format` options, Google Maps geolocation, signature pad, treeview
  realtime updates, and fork SCSS across Desk, print preview, dark mode and website.
- **`frm.disable_image_optimization`**: set by a form script, hides the uploader's "Optimize" checkbox for files
  uploaded to that form (sidebar, dropped on the form, Attach and Attach Image fields), for forms that read sizes
  from an image's pixels. Hides the option only: the upload API still accepts `optimize`.
  (`public/js/frappe/file_uploader/file_uploader.bundle.js`, `form/controls/attach.js`)

### Website

- **Shared Desk links** preview with the page they point to, the app name and the app logo (upstream: "Login"). The
  text comes only from the link itself, never from the document. A Website Route Meta for `login` overrides it.
  (`www/login.py`, `get_link_preview_tags`)
- **Contact Us**: query options table (Contact Query Option), map iframe/URL, confirmation email template, extra
  fields (escaped) in the forwarded email, `send_message` POST only, `process_contact_message`; settings reach every
  page via `update_website_context`.
- `google_tag_manager_id`; analytics only outside developer mode.
- Web lists: `list_count`, row `idx`, reworked `list.js` with reload/load-more events. `navbar_class` in the page
  context replaces the fixed `navbar-light`.
- Email Group `require_email_verification`; Portal Menu Item `icon`; web forms without a Website Sidebar; Blog Post
  `blogger` optional (left join).

### Integrations, security and admin

- Google Drive backups auto-delete old backups; Google Settings Maps.
- **Desk-only methods:** `@frappe.whitelist(desk_only=True)` refuses website users (logged-in users who aren't
  System Users). An app whose `hooks.py` sets `desk_only_whitelist = True` makes all its whitelisted methods
  desk-only, except those marked `allow_website=True` or `allow_guest=True`. Checked in `is_whitelisted`, so it covers
  every request route (method calls, doc methods, dropdown queries, tree methods, document mappers) but not Python
  calls. `whitelist_for_tests` passes these options on. (`__init__.py`, `is_desk_only`)
- Integration Request: `ip_address`, `url` index, empty JSON stored as NULL.
- Role `bypass_two_factor_auth`. Role "Impersonation User" may `impersonate` (not yourself, Administrator or Guest).
- Site config `allowed_embedding_domains` (CSP `frame-ancestors`), `default_cookie_samesite`; `get_url` honours
  `host_name`.
- Utils: `clean_whitespace`, `sanitize_whitespace`, `round_half_up` / `round_half_down` / `round_half_away_from_zero`, `round_up` /
  `round_down`, `combine_datetime`, `original_name` helpers, `fmt_money(force_symbol)` + DocField
  `force_currency_symbol`, `get_link_to_form(target)`, `strip_html(repl)`.
- Jinja and Server Script globals add `datetime`, `len`, `cint` / `cstr` / `flt`, `get_cached_value`, `sorted` and
  the `original_name` helpers. Templates rendered with `restrict_globals=True` keep upstream's read-only document
  helpers.
- Fixtures: `sync_fixtures(force)`, export keeps `creation`, Custom Fields exported as system generated. `migrate`
  reloads the core DocType DocTypes first.

### Packaging and patches

- Version `<upstream>+pl.<n>`; releases via the Prepare Release workflow, run by hand, which opens a release PR
  when there are unreleased changes, and Publish Release, which publishes the release once that PR is merged. Upstream's
  release workflows and `.releaserc` are deleted.
- Update check: `pyproject.toml`'s Repository and Bug Reports point at ParaLogicTech/frappe, so the weekly "New
  updates are available" popup offers the fork's releases. A newer `+pl.<n>` of the same upstream version counts as a
  patch update, and the latest release is picked by it too (`get_fork_release` in `utils/change_log.py`), since
  semantic_version doesn't compare build metadata.
- Dependencies `pyhanko`, `signature_pad`; `@paralogic/frappe-datatable` and `@paralogic/air-datepicker` replace the
  upstream packages.
- Fork patches in `patches.txt`, including the `notification_type` → `notification_key` rename.

## Backports

As close to upstream as possible. Where an entry differs, to fix a bug in upstream's code or to fit v15, it says
how under **Differs from upstream**.

- Network printing `print_by_server` (letterhead parameter, `no_letterhead` inversion, `_lang`) from develop
  `9f67e077ff`. (`printing/page/print/print.js`, `utils/print_format.py`)
- Text editor image resize and alignment in frappe (`text_editor_image_resize.js`), replacing
  `frappe-quill-image-resize`, which bundled Quill 1, from develop `31758c5aec` and `779f70f74a`. **Differs
  from upstream:** v15 icons (`es-line-align*`), `btn` classes and v15 CSS variables instead of v16's tokens.
  Upstream's Playwright test is unchanged, as of develop `61c37de19f`. (`public/js/frappe/form/controls/`,
  `public/scss/common/quill.scss`, `playwright/tests/control_text_editor_image.spec.js`)
- Switching a file between public and private, from develop `4a03c1f0a6` (#36589), `8a0a5ae07f` (#41785),
  `40049480e4` (#42397) and `4ee799b860`: a file whose name is taken in the other folder gets a new name instead of
  raising FileExistsError, and only the File being changed moves; other Files sharing its URL (found by URL alone,
  `e438e3a22f`) keep theirs (it's copied). From `9ae53512a6` and `95d6d2938c`: the move also updates the URL in a
  child-table row of the attached document, when exactly one row in that table holds the old URL. Only that part of
  `9ae53512a6`'s `file.py` change is ported: the fork already links child-table attachments to the parent its own
  way (`utils.py` `attach_files_to_document`). From `2c197b9f73` and `47493e8354`: deleting a File removes its data
  from disk only after the transaction commits. Tests use v15's `FrappeTestCase`; the child-table test class
  commits after deleting its DocTypes, since v15 rolls back after `tearDownClass`. **Differs from upstream:**
  whether another File uses the URL is checked on the exact URL (upstream ignores case, which left public copies
  behind); a file doesn't take the URL of another File whose file is missing on disk; the document's timeline links
  get the new URL; and a missing attached document doesn't block the switch.
  (`core/doctype/file/file.py`, `utils.py`)
- Private files are matched on their exact URL, from develop `4fb0101e44`, `f689148c65` and `c241b22db9`. The
  database compares `file_url` regardless of case while files on disk are case-sensitive, so a user's own File
  `/private/files/REPORT.pdf` let them download someone else's `/private/files/report.pdf`. Covers serving a
  private file, removing an attachment by URL, and the access check for a new File pointing at an existing private
  file. `c241b22db9`'s change to the Typst PDF emitter isn't ported (v15 has none).
  (`core/doctype/file/file.py`, `utils.py`)
- Full-length OAuth client secrets, from develop `561bd9925e`. (`integrations/doctype/oauth_client/oauth_client.py`)
- `run_doc_method` sends back the document without the fields the user can't read at their permlevel, from develop
  `aff1ce224c` (its `handler.py` line only; the rest of that commit is about masked fields). **Differs from
  upstream:** strips a copy (`copy_with_fieldlevel_read_permissions`, as `frappe.client` does), so webhooks queued on
  the document during the method keep its values. (`handler.py`)
- Version data sent with a form (`docinfo.versions`) leaves out changes to fields the user can't read at their
  permlevel, keeping `name` and `docstatus`, from develop `eb3c578130`, `d1cffa010a`, `ca313e2e7a`, `1ffb02a84f`,
  `dfc604807e`, `3a038dbac0` and `82e99a101e`. **Differs from upstream:** without develop's `mask_version_data` (a
  separate feature), data written with `json.dumps` (v15 has no `orjson_dumps`), and tests on `FrappeTestCase`
  using user emails as names. (`desk/form/load.py`, `core/doctype/version/version.py`, `tests/test_form_load.py`)
- Webhook tests mock the request their sample webhook sends instead of sleeping through its retries, from develop
  `e137e36180`. **Differs from upstream:** imports `timeout` from `frappe.tests.utils`, its v15 location.
  (`integrations/doctype/webhook/test_webhook.py`)
- Auto Email Report checks who may base a report on another user's permissions, on save, download and send now:
  only the user themself, or a System Manager choosing a user other than Guest or Administrator, from develop
  `b639f0336d` and `7e0b1b7901`. Tests use v15's `FrappeTestCase`. **Differs from upstream:** no "impersonate"
  permission on User, which v15 doesn't have. (`email/doctype/auto_email_report/auto_email_report.py`)
- Monthly goal results aggregate the goal field's column instead of its name as a string, which summed to 0 on
  MariaDB (the Company dashboard's sales graph in ERPNext), from develop `181f1e079d`. (`utils/goal.py`)
- PDFs read `domains` site config entries stored as dicts, which `bench setup add-domain` writes for a domain with
  an SSL certificate (upstream v15 fails every PDF on such a site with a TypeError), from version-16 `2bdd126d25`
  (#44483), and its test from `48d0f5bfbe` as version-16 has it now (calling `_pdf_bypass_proxy_hosts`).
  (`utils/pdf.py`, `tests/test_printview.py`)
- Methods called through dropdown queries, tree views and document mappers run only for the HTTP methods they allow, as
  direct calls do, from develop `cd2126089d` and its version-15 backport (`056892caaa`, `bbfa681ce0`). As on develop,
  mappers are checked with `is_whitelisted`, which upstream v15 doesn't do. (`handler.py`, `desk/search.py`,
  `desk/treeview.py`, `model/mapper.py`)
- Page menu items carry `data-label`, so adding a label that's already in the menu returns the existing item instead
  of adding it again (upstream v15 repeats "New <DocType>" in the list view menu on every refresh), from develop
  `4ce5a5bf93` (#41369; only its `data-label` lines, the rest is a dropdown redesign). It also lets
  `frm.remove_custom_button` remove the button's copy from the small-screen menu. **Differs from upstream:** an
  existing item is returned as its `<a>`, like a new one, not as its label `<span>`. (`public/js/frappe/ui/page.js`)
- The Patch workflow downloads its v13 database from docs.frappe.io, as frappeframework.com is gone, from
  version-15-hotfix `ca4d4170af` (#50005). (`.github/workflows/patch-mariadb-tests.yml`)

"(backport #…)" commits in older history are from v14 and already in upstream v15.

## Keeping this file current

- A PR that adds a fork feature, changes upstream behaviour or backports upstream code updates this file.
- After an upstream merge, remove entries upstream now has.
- No client names, client apps or client data.
