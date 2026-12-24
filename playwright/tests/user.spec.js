import { test, expect } from "../support";

test.describe("User", () => {
	const email = "test_add_roles@example.com";

	test.afterEach(async ({ admin }) => {
		await admin.remove_doc("User", email, true);
	});

	test("Add Roles opens the roles of a user created outside the form", async ({
		page,
		desk,
	}) => {
		await page.goto("/desk/user");
		await desk.ready();
		await page.evaluate(
			(email) =>
				frappe.xcall("frappe.client.insert", {
					doc: {
						doctype: "User",
						email,
						first_name: "Test Add Roles",
						send_welcome_email: 0,
					},
				}),
			email
		);
		await page.locator(".msgprint-dialog").getByRole("button", { name: "Add Roles" }).click();

		await expect
			.poll(() =>
				page.evaluate(() => [frappe.get_route(), cur_frm?.get_active_tab()?.df.fieldname])
			)
			.toEqual([["Form", "User", email], "roles_permissions_tab"]);
	});
});

test.describe("User list", () => {
	const profiles = ["Test List Profile A", "Test List Profile B"];
	const email = "test_role_profiles@example.com";

	test.beforeAll(async ({ admin }) => {
		for (const role_profile of profiles) {
			await admin.insert_doc(
				"Role Profile",
				{ role_profile, roles: [{ role: "Blogger" }] },
				true
			);
		}
		await admin.insert_doc(
			"User",
			{
				email,
				first_name: "Test Role Profiles",
				send_welcome_email: 0,
				role_profiles: profiles.map((role_profile) => ({ role_profile })),
			},
			true
		);
	});

	test.afterAll(async ({ admin }) => {
		await admin.remove_doc("User", email, true);
		for (const role_profile of profiles)
			await admin.remove_doc("Role Profile", role_profile, true);
	});

	test("shows and filters by all of a user's role profiles", async ({ page, desk }) => {
		await desk.go_to_list("User");
		await desk.clear_filters();

		// any profile finds the user, not only the first
		await page.evaluate(
			(value) => cur_list.page.fields_dict.role_profile.set_value(value),
			profiles[1]
		);
		await expect(page.locator(".list-row-checkbox")).toHaveCount(1);
		const cell = page.locator(".list-row-col[data-fieldname='role_profile_name']").last();
		await expect(cell).toHaveText(profiles.join(", "));

		await cell.getByText(profiles[0]).click();
		await expect
			.poll(() => page.evaluate(() => cur_list.filter_area.get().map((f) => f.slice(0, 4))))
			.toEqual([["User Role Profile", "role_profile", "=", profiles[0]]]);
	});
});
