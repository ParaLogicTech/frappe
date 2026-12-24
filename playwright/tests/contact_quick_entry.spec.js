import { test, expect } from "../support";

test.describe("Contact and Address quick entry", () => {
	const party = "test_quick_entry_party@example.com";
	const other_party = "test_quick_entry_other@example.com";
	const titles = { Contact: "Test Quick Contact", Address: "Test Quick Address" };

	test.beforeAll(async ({ admin }) => {
		for (const email of [party, other_party]) {
			const user = { email, first_name: "Test Party", send_welcome_email: 0 };
			await admin.insert_doc("User", user, true);
		}
	});

	test.afterEach(async ({ admin }) => {
		for (const doctype of Object.keys(titles)) {
			for (const { name } of await get_records(admin, doctype)) {
				await admin.remove_doc(doctype, name, true);
			}
		}
	});

	test.afterAll(async ({ admin }) => {
		for (const email of [party, other_party]) await admin.remove_doc("User", email, true);
	});

	async function get_records(admin, doctype) {
		const field = doctype === "Contact" ? "first_name" : "address_title";
		return (await admin.get_list(doctype, ["name"], [[field, "=", titles[doctype]]])).data;
	}

	async function get_record(admin, doctype) {
		await expect.poll(async () => (await get_records(admin, doctype)).length).toBe(1);
		const [{ name }] = await get_records(admin, doctype);
		return (await admin.get_doc(doctype, name)).data;
	}

	async function open_party(page, desk) {
		await page.goto(`/desk/user/${party}`);
		await desk.ready();
		await expect.poll(() => page.evaluate(() => window.cur_frm?.doc?.name)).toBe(party);
	}

	// what the add button of a party's form does
	async function open_from_party(page, doctype) {
		await page.evaluate((doctype) => {
			frappe.dynamic_link = { doctype: "User", doc: cur_frm.doc, fieldname: "name" };
			frappe.new_doc(doctype, null, (quick_entry) => (quick_entry.source_frm = cur_frm));
		}, doctype);
		await wait_for_quick_entry(page, doctype);
	}

	// "Create a new ..." in a link field, on a form whose own party is `party`
	async function open_from_link_field(page, doctype, query = {}) {
		await page.evaluate(
			async ({ doctype, query }) => {
				frappe.dynamic_link = { doctype: "User", doc: cur_frm.doc, fieldname: "name" };
				const dialog = new frappe.ui.Dialog({
					title: "Pick",
					fields: [
						{
							fieldname: "record",
							fieldtype: "Link",
							label: "Record",
							options: doctype,
							get_query: () => query,
						},
					],
				});
				dialog.show();
				await frappe.timeout(0.5);
				dialog.fields_dict.record.new_doc();
			},
			{ doctype, query }
		);
		await wait_for_quick_entry(page, doctype);
	}

	async function wait_for_quick_entry(page, doctype) {
		await expect
			.poll(() => page.evaluate(() => window.cur_dialog?.doc?.doctype))
			.toBe(doctype);
	}

	async function save_quick_entry(page, values) {
		await page.evaluate((values) => cur_dialog.set_values(values), values);
		await page.locator(".modal:visible .btn-modal-primary").last().click();
	}

	function get_links(doc) {
		return doc.links.map((d) => [d.link_doctype, d.link_name]);
	}

	const contact = { first_name: titles.Contact };
	const address = {
		address_title: titles.Address,
		address_line1: "1 Test Street",
		city: "Lahore",
		country: "Pakistan",
	};

	test("a contact added from its party stays on the party", async ({ page, desk, admin }) => {
		await open_party(page, desk);
		await open_from_party(page, "Contact");
		for (const field of ["email_id", "mobile_no", "mobile_no_2", "phone", "tax_cnic"]) {
			await expect(
				page.locator(`.modal:visible [data-fieldname="${field}"]`).first()
			).toBeVisible();
		}

		await save_quick_entry(page, {
			...contact,
			email_id: "quick@example.com",
			mobile_no: "03001112233",
			mobile_no_2: "03001112244",
			phone: "0421112233",
		});

		const doc = await get_record(admin, "Contact");
		expect(get_links(doc)).toEqual([["User", party]]);
		expect(doc.email_ids.map((d) => [d.email_id, d.is_primary])).toEqual([
			["quick@example.com", 1],
		]);
		expect(doc.phone_nos.map((d) => d.phone).sort()).toEqual([
			"03001112233",
			"03001112244",
			"0421112233",
		]);

		await expect(page.locator(".modal:visible")).toHaveCount(0);
		expect(await page.evaluate(() => frappe.get_route().slice(0, 3))).toEqual([
			"Form",
			"User",
			party,
		]);
	});

	test("an address added from its party is linked to it", async ({ page, desk, admin }) => {
		await open_party(page, desk);
		await open_from_party(page, "Address");
		await save_quick_entry(page, address);
		expect(get_links(await get_record(admin, "Address"))).toEqual([["User", party]]);
	});

	test("the party's unsaved changes are kept", async ({ page, desk, admin }) => {
		await open_party(page, desk);
		await page.evaluate(() => cur_frm.set_value("last_name", "Unsaved"));
		await open_from_party(page, "Contact");
		await save_quick_entry(page, contact);
		await get_record(admin, "Contact");

		await expect
			.poll(() => page.evaluate(() => frappe.get_route().slice(0, 2)))
			.toEqual(["Form", "Contact"]);
		const last_name = await page.evaluate(
			(party) => frappe.get_doc("User", party).last_name,
			party
		);
		expect(last_name).toBe("Unsaved");
	});

	test("a link field's own party comes before the form's", async ({ page, desk, admin }) => {
		await open_party(page, desk);
		await open_from_link_field(page, "Address", {
			query: "frappe.contacts.doctype.address.address.address_query",
			filters: { link_doctype: "User", link_name: other_party },
		});
		await save_quick_entry(page, address);
		expect(get_links(await get_record(admin, "Address"))).toEqual([["User", other_party]]);
	});

	test("a link field without a party uses the form's", async ({ page, desk, admin }) => {
		await open_party(page, desk);
		await open_from_link_field(page, "Contact");
		await save_quick_entry(page, contact);
		expect(get_links(await get_record(admin, "Contact"))).toEqual([["User", party]]);
	});
});
