# Infinics UK

UK set-up for ERPNext 16: a chart of accounts, VAT rates and a nine-box VAT report.

The report works out the figures for a VAT return. It does not send anything to HMRC. Have an accountant check the set-up and the first return before you rely on it.

## What you get

- "UK - Standard Chart of Accounts (Infinics)", offered when you create a United Kingdom company or run the setup wizard
- Tax templates for 20%, 5%, 0%, exempt and outside the scope
- Templates for the domestic reverse charge, exports, services to and from other countries, imports with postponed VAT or VAT paid at the border, Northern Ireland trade with the EU, and VAT you cannot reclaim
- The UK VAT Return report, with a detail report listing every document behind each box
- Checks that stop an invoice being submitted when its VAT contradicts its treatment, for example VAT on an export

## Install

It needs Frappe Framework 16.60 or later and ERPNext 16.60 or later, both on version 16. Try it on a test site first.

With Pilot, once the code is in a Git repository:

    pilot get-app https://github.com/kevinbrown1980/infinics_uk --branch version-16
    pilot install-app YOUR-SITE infinics_uk

With bench:

    bench get-app https://github.com/kevinbrown1980/infinics_uk --branch version-16
    bench --site YOUR-SITE install-app infinics_uk

## Set up a company

For a new company, choose United Kingdom and the UK chart. Everything else is created as the company is saved.

For a company you already have, installing the app changes nothing in its accounts. Open UK VAT Settings, add a record for the company and save. That adds any missing VAT accounts, tax templates and tax rules, and leaves its chart as it is. If the company keeps sales VAT and purchase VAT in separate accounts, enter those two accounts before you save.

Then set the Tax Category on customers and suppliers who need special treatment, such as "UK Domestic Reverse Charge" for a subcontractor. ERPNext picks the right template from it. Everyone else gets 20% unless the item says otherwise.

## How the boxes are worked out

Boxes 1, 2 and 4 come from the VAT accounts in the ledger. Boxes 6 to 9 come from the net value of invoice lines, following HMRC's VAT Notice 700/12. Boxes 6 to 9 drop the pence, and the exact figures are shown beside them.

Journals that only move VAT to HMRC, to the bank or between VAT accounts are left out and listed above the report. For any other journal with VAT on it, use its UK VAT Return section to choose the box and enter the net value.

## Limits

- Standard VAT accounting only. No cash accounting, flat rate, annual accounting, margin or retail schemes
- No partial exemption adjustment
- Dates are posting dates, so set the posting date to the tax point
- An advance payment does not create VAT until it is invoiced
- Import VAT at 20% of the supplier's invoice is an estimate. Correct it to your monthly statement with a journal
- "VAT not reclaimable" works at 20% only
- A return is not saved or locked. Freeze your accounts to the end of the period once you have filed

## Tests

    bench --site TEST-SITE run-tests --app infinics_uk

Use an empty test site. The tests finish its setup wizard and create companies on it.

## Licence

GNU General Public License v3.0. See license.txt.
