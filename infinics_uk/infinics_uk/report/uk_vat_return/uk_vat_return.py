import frappe
from frappe import _
from frappe.utils import escape_html, fmt_money, get_link_to_form

from infinics_uk.vat.vat_return import VATReturn, get_vat_return

MAX_LINKS = 10


def execute(filters: dict | None = None):
	filters = frappe._dict(filters or {})
	vat_return = get_vat_return(filters.company, filters.from_date, filters.to_date)
	boxes, exact = vat_return.get_boxes(), vat_return.get_exact_boxes()

	data = [
		{
			"box": box,
			"description": description,
			"amount": boxes[box],
			"exact_amount": exact[box],
			"currency": "GBP",
			"bold": box in "35",
		}
		for box, description in get_descriptions(boxes).items()
	]
	return get_columns(), data, get_message(vat_return), None, get_summary(boxes)


def get_descriptions(boxes: dict[str, float]) -> dict[str, str]:
	return {
		"1": _("VAT due on sales and other outputs"),
		"2": _("VAT due on goods brought into Northern Ireland from the EU"),
		"3": _("Total VAT due (boxes 1 and 2)"),
		"4": _("VAT reclaimed on purchases and other inputs"),
		"5": _("Net VAT to reclaim from HMRC") if boxes["5"] < 0 else _("Net VAT to pay to HMRC"),
		"6": _("Total sales and other outputs, excluding VAT"),
		"7": _("Total purchases and other inputs, excluding VAT"),
		"8": _("Goods supplied from Northern Ireland to the EU, excluding VAT"),
		"9": _("Goods brought into Northern Ireland from the EU, excluding VAT"),
	}


def get_columns() -> list[dict]:
	return [
		{"fieldname": "box", "label": _("Box"), "fieldtype": "Data", "width": 70},
		{"fieldname": "description", "label": _("Description"), "fieldtype": "Data", "width": 480},
		{
			"fieldname": "amount",
			"label": _("For the Return"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 170,
		},
		{
			"fieldname": "exact_amount",
			"label": _("To the Penny"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 170,
		},
		{
			"fieldname": "currency",
			"label": _("Currency"),
			"fieldtype": "Link",
			"options": "Currency",
			"hidden": 1,
		},
	]


def get_summary(boxes: dict[str, float]) -> list[dict]:
	net = boxes["5"]
	return [
		{"label": _("VAT due"), "value": boxes["3"], "datatype": "Currency", "currency": "GBP"},
		{"label": _("VAT reclaimed"), "value": boxes["4"], "datatype": "Currency", "currency": "GBP"},
		{
			"label": _("To reclaim") if net < 0 else _("To pay"),
			"value": abs(net),
			"datatype": "Currency",
			"currency": "GBP",
			"indicator": "Green" if net < 0 else "Blue",
		},
	]


def get_message(vat_return: VATReturn) -> str:
	"""Things a person should look at before relying on the figures."""
	notes = []
	drafts = vat_return.count_drafts()
	if drafts:
		notes.append(_("Draft invoices dated in this period, not included: {0}").format(drafts))

	if vat_return.unclassified:
		notes.append(
			_(
				"No VAT was charged on some lines and they have no VAT treatment. They are counted as if zero rated ({0}): {1}"
			).format(
				fmt_money(sum(vat_return.unclassified.values()), currency="GBP"),
				link_vouchers(vat_return.unclassified),
			)
		)
	if vat_return.vat_without_net:
		notes.append(
			_(
				"These have VAT on them but add no net value to box 6 or 7. On a journal, fill in the UK VAT Return section if it needs one: {0}"
			).format(link_vouchers(vat_return.vat_without_net))
		)
	if vat_return.settlements:
		notes.append(
			_("Treated as payments to or from HMRC, or transfers, and left out: {0}").format(
				link_vouchers(vat_return.settlements)
			)
		)

	basis = _(
		"Standard VAT accounting, by posting date. Not for the cash accounting, flat rate, annual, margin or retail schemes, and no partial exemption adjustment is made. Have your accountant check it before you file."
	)
	items = "".join(f"<li>{note}</li>" for note in notes)
	return f"<p>{basis}</p>" + (f"<p><b>{_('Check these first')}</b></p><ul>{items}</ul>" if items else "")


def link_vouchers(vouchers) -> str:
	vouchers = sorted(vouchers)
	links = ", ".join(
		get_link_to_form(doctype, name, escape_html(name)) for doctype, name in vouchers[:MAX_LINKS]
	)
	remaining = len(vouchers) - MAX_LINKS
	return links + (" " + _("and {0} more").format(remaining) if remaining > 0 else "")
