frappe.query_reports["UK VAT Return"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "from_date",
			label: __("From"),
			fieldtype: "Date",
			// the last three whole months
			default: frappe.datetime.add_months(frappe.datetime.month_start(), -3),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To"),
			fieldtype: "Date",
			default: frappe.datetime.add_days(frappe.datetime.month_start(), -1),
			reqd: 1,
		},
	],

	formatter(value, row, column, data, default_formatter) {
		const formatted = default_formatter(value, row, column, data);
		if (!data) return formatted;

		if (column.fieldname === "box" && !["3", "5"].includes(data.box)) {
			const query = new URLSearchParams({
				company: frappe.query_report.get_filter_value("company"),
				from_date: frappe.query_report.get_filter_value("from_date"),
				to_date: frappe.query_report.get_filter_value("to_date"),
				box: data.box,
			});
			return `<a class="underline" title="${__("See what is in this box")}" href="/desk/query-report/UK VAT Return Detail?${query}">${formatted}</a>`;
		}
		return data.bold ? `<b>${formatted}</b>` : formatted;
	},
};
