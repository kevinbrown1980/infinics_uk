"""Offers the UK chart wherever ERPNext lists or previews charts of accounts."""

import frappe
from erpnext.accounts.doctype.account.chart_of_accounts import chart_of_accounts as erpnext_charts
from erpnext.accounts.utils import get_coa as get_erpnext_coa
from frappe import _

from infinics_uk.overrides.company import UK_CHART, get_uk_chart
from infinics_uk.setup.company import COUNTRY


@frappe.whitelist(methods=["GET", "POST"])
def get_charts_for_country(country: str, with_standard: bool | int | str = False) -> list[str]:
	charts = erpnext_charts.get_charts_for_country(country, with_standard)
	return [UK_CHART, *charts] if country == COUNTRY else charts


@frappe.whitelist(methods=["GET", "POST"])
def get_chart(chart_template: str | None = None, existing_company: str | None = None) -> dict | None:
	if chart_template == UK_CHART and not existing_company:
		return get_uk_chart()
	return erpnext_charts.get_chart(chart_template, existing_company)


@frappe.whitelist(methods=["GET", "POST"])
def get_coa(
	doctype: str, parent: str, is_root: bool | int | str | None = None, chart: str | None = None
) -> list[dict]:
	"""The chart preview in the setup wizard."""
	chart = chart or frappe.flags.chart
	if chart != UK_CHART:
		return get_erpnext_coa(doctype, parent, is_root, chart)

	frappe.flags.chart = chart
	parent = None if parent == _("All Accounts") else parent
	accounts = erpnext_charts.build_tree_from_json(chart, chart_data=get_uk_chart())
	return [account for account in accounts if account["parent_account"] == parent]
