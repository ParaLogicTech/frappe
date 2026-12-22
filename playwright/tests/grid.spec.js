import { test, expect } from "../support";

test.describe("Grid", () => {
	let original_log_settings_rows;
	let contact_name;

	test.afterEach(async ({ admin }) => {
		if (!original_log_settings_rows) return;
		const rows = original_log_settings_rows;
		original_log_settings_rows = null;
		await admin.update_doc("Log Settings", "Log Settings", { logs_to_clear: rows });
	});

	test.beforeAll(async ({ admin }) => {
		await admin.call("frappe.tests.ui_test_helpers.create_contact_phone_nos_records");
		// contacts are named by a naming series
		contact_name = await admin.get_name("Contact", { first_name: "Test Contact" });
	});

	test.beforeEach(async ({ page }) => {
		await page.goto(`/app/contact/${contact_name}`);
		await page.waitForFunction(
			() =>
				window.cur_frm &&
				cur_frm.doc.first_name === "Test Contact" &&
				cur_frm.get_field("phone_nos")
		);
	});

	const get_table = (page, fieldname = "phone_nos") =>
		page.locator(`.frappe-control[data-fieldname="${fieldname}"]`);

	test("update docfield property using update_docfield_property", async ({ page }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		await page.evaluate(() =>
			cur_frm
				.get_field("phone_nos")
				.grid.update_docfield_property("is_primary_phone", "hidden", true)
		);

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(
				table_form.locator('.frappe-control[data-fieldname="is_primary_phone"]')
			).toBeHidden();
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("update docfield property using toggle_display", async ({ page }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		await page.evaluate(() =>
			cur_frm.get_field("phone_nos").grid.toggle_display("is_primary_mobile_no", false)
		);

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(
				table_form.locator('.frappe-control[data-fieldname="is_primary_mobile_no"]')
			).toBeHidden();
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("update docfield property using toggle_enable", async ({ page }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		await page.evaluate(() =>
			cur_frm.get_field("phone_nos").grid.toggle_enable("phone", false)
		);

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(
				table_form.locator('.frappe-control[data-fieldname="phone"] .control-value')
			).toHaveClass(/(^|\s)like-disabled-input(\s|$)/);
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("update docfield property using toggle_reqd", async ({ page }) => {
		const table = get_table(page);
		const table_form = page.locator(".grid-row-open");
		await page.evaluate(() => cur_frm.get_field("phone_nos").grid.toggle_reqd("phone", false));

		for (const idx of [1, 2]) {
			await table.locator(`[data-idx="${idx}"] .btn-open-row`).click();
			await expect(table_form).toBeVisible();
			// the contact has a phone field of its own
			const phone_field = table_form.locator('[data-fieldname="phone"] input:visible');
			await phone_field.focus();
			await phone_field.clear();
			await phone_field.blur();
			await expect
				.poll(() =>
					page.evaluate((idx) => cur_frm.doc.phone_nos[idx - 1].phone || "", idx)
				)
				.toBe("");
			await expect(phone_field).not.toHaveClass(/(^|\s)has-error(\s|$)/);
			await table_form.locator(".grid-footer-toolbar").click();
		}
	});

	test("keeps child table in sync after backend removes a reordered row", async ({
		page,
		desk,
	}) => {
		await page.goto("/app/log-settings");
		await page.waitForFunction(() => window.cur_frm?.doctype === "Log Settings");
		original_log_settings_rows = await page.evaluate(() => {
			const original = cur_frm.doc.logs_to_clear.map((row) => ({
				ref_doctype: row.ref_doctype,
				days: row.days,
			}));
			cur_frm.add_child("logs_to_clear", { ref_doctype: "User", days: 30 });
			const rows = cur_frm.doc.logs_to_clear;
			rows.splice(1, 0, rows.pop());
			rows.forEach((row, i) => (row.idx = i + 1));
			cur_frm.refresh_field("logs_to_clear");
			return original;
		});

		await desk.save();
		await expect(page.locator(".modal-dialog", { hasText: "not supported" })).toBeVisible();
		await page.locator(".modal-dialog:visible .modal-header .btn-modal-close").click();

		const rows = await page.evaluate(() =>
			cur_frm.doc.logs_to_clear.map((row) => row.ref_doctype)
		);
		expect(rows).not.toContain("User");
		expect(rows.every(Boolean)).toBe(true);
		await expect(
			page.locator('.frappe-control[data-fieldname="logs_to_clear"] .grid-body .grid-row')
		).toHaveCount(rows.length);
	});
});

test.describe("Grid in a dialog", () => {
	test("shows rows the dialog sets after a row was dragged", async ({ page, desk }) => {
		await page.goto("/app/website");
		await desk.ready();
		await page.evaluate(() => {
			window.dialog_rows = [{ item: "One" }, { item: "Two" }, { item: "Three" }];
			window.grid_dialog = new frappe.ui.Dialog({
				title: "Rows",
				keep_open: true, // a page that is still loading closes other dialogs
				fields: [
					{
						fieldname: "rows",
						fieldtype: "Table",
						label: "Rows",
						cannot_add_rows: true,
						get_data: () => window.dialog_rows,
						fields: [
							{
								fieldname: "item",
								fieldtype: "Data",
								label: "Item",
								in_list_view: 1,
							},
						],
					},
				],
			});
			window.grid_dialog.show();
		});
		await page.waitForFunction(() => window.grid_dialog.display);

		const rows = desk.get_open_dialog().locator(".grid-body .grid-row");
		const items = rows.locator('.grid-static-col[data-fieldname="item"]');
		await expect(items).toHaveText(["One", "Two", "Three"]);

		// what Sortable does when a row is dropped: dragging with the mouse isn't reliable in CI
		await page.evaluate(() => {
			const { grid_sortable } = window.grid_dialog.get_field("rows").grid;
			const [first, second] = grid_sortable.el.querySelectorAll(".grid-row");
			first.before(second);
			grid_sortable.option("onUpdate")({ item: second });
		});
		await expect(items).toHaveText(["Two", "One", "Three"]);
		expect(await page.evaluate(() => window.dialog_rows.map((row) => row.item))).toEqual([
			"Two",
			"One",
			"Three",
		]);

		await page.evaluate(() => {
			window.dialog_rows = [{ item: "Four" }, { item: "Five" }];
			window.grid_dialog.refresh();
		});
		await expect(items).toHaveText(["Four", "Five"]);
		expect(
			await page.evaluate(() => window.grid_dialog.get_value("rows").map((row) => row.item))
		).toEqual(["Four", "Five"]);
	});

	test("deletes only the selected row when rows come with their own idx", async ({
		page,
		desk,
	}) => {
		await page.goto("/app/website");
		await desk.ready();
		await page.evaluate(() => {
			// like the links of a workspace card, numbered by their place on the page
			const data = ["One", "Two", "Three"].map((item, i) => ({ item, idx: i + 2 }));
			window.grid_dialog = new frappe.ui.Dialog({
				title: "Rows",
				keep_open: true, // a page that is still loading closes other dialogs
				fields: [
					{
						fieldname: "rows",
						fieldtype: "Table",
						label: "Rows",
						data,
						get_data: () => data,
						fields: [
							{
								fieldname: "item",
								fieldtype: "Data",
								label: "Item",
								in_list_view: 1,
							},
						],
					},
				],
			});
			window.grid_dialog.show();
		});
		await page.waitForFunction(() => window.grid_dialog.display);

		const dialog = desk.get_open_dialog();
		const rows = dialog.locator(".grid-body .grid-row");
		await dialog.locator(".grid-add-row").click();
		await expect(rows).toHaveCount(4);

		await rows.last().locator(".grid-row-check").click();
		await dialog.locator(".grid-remove-rows").click();
		await expect(rows).toHaveCount(3);
		expect(
			await page.evaluate(() => window.grid_dialog.get_value("rows").map((row) => row.item))
		).toEqual(["One", "Two", "Three"]);
	});
});
