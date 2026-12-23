frappe.ui.form.on("UK VAT Settings", {
	setup(frm) {
		frm.set_query("company", () => ({
			filters: { country: "United Kingdom", default_currency: "GBP" },
		}));
		frm.set_query("account", "accounts", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
	},

	refresh(frm) {
		if (frm.is_new()) {
			frm.set_intro(
				__(
					"Saving this creates any missing VAT accounts, tax templates and tax rules for the company. Nothing already there is changed."
				)
			);
			return;
		}

		frm.add_custom_button(__("VAT Return"), () =>
			frappe.set_route("query-report", "UK VAT Return", { company: frm.doc.company })
		);
	},
});
