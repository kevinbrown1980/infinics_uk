app_name = "infinics_uk"
app_title = "Infinics UK"
app_publisher = "Infinics Limited"
app_description = "UK chart of accounts, VAT rates and nine-box VAT report for ERPNext"
app_email = "support@infinics.co.uk"
app_license = "gpl-3.0"
app_logo_url = "/assets/infinics_uk/logo.svg"

required_apps = ["frappe/erpnext"]

add_to_apps_screen = [
	{
		"name": app_name,
		"logo": app_logo_url,
		"title": app_title,
		"route": "/desk/query-report/UK VAT Return",
		"has_permission": "infinics_uk.permissions.check_app_permission",
	}
]

after_install = "infinics_uk.setup.install.after_install"
after_migrate = "infinics_uk.setup.install.after_migrate"
before_tests = "infinics_uk.tests.utils.before_tests"
before_uninstall = "infinics_uk.setup.install.before_uninstall"

extend_doctype_class = {"Company": ["infinics_uk.overrides.company.UKCompany"]}

override_whitelisted_methods = {
	"erpnext.accounts.doctype.account.chart_of_accounts.chart_of_accounts.get_charts_for_country": "infinics_uk.overrides.chart_of_accounts.get_charts_for_country",
	"erpnext.accounts.doctype.account.chart_of_accounts.chart_of_accounts.get_chart": "infinics_uk.overrides.chart_of_accounts.get_chart",
	"erpnext.accounts.utils.get_coa": "infinics_uk.overrides.chart_of_accounts.get_coa",
}

invoice_events = {
	"before_validate": "infinics_uk.vat.invoice.before_validate",
	"validate": "infinics_uk.vat.invoice.validate",
	"before_submit": "infinics_uk.vat.invoice.before_submit",
}
order_events = {"before_validate": "infinics_uk.vat.invoice.before_validate"}

doc_events = {
	"Sales Invoice": invoice_events,
	"Purchase Invoice": invoice_events,
	"Quotation": order_events,
	"Sales Order": order_events,
	"Delivery Note": order_events,
	"Supplier Quotation": order_events,
	"Purchase Order": order_events,
	"Purchase Receipt": order_events,
}
