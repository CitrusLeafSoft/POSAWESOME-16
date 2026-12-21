import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	custom_fields = {
		"POS Profile": [
			{
				"fieldname": "merchant_key",
				"label": "Merchant Key",
				"fieldtype": "Data",
				"insert_after": "paytm_tid",
				"length": 0,
				"reqd": 0,
				"unique": 0,
				"read_only": 0,
				"hidden": 0,
				"print_hide": 0,
				"allow_on_submit": 0,
				"in_list_view": 0,
				"in_standard_filter": 0,
				"in_global_search": 0,
				"in_preview": 0,
				"bold": 0,
				"report_hide": 0,
				"in_import_template": 0,
				"search_index": 0,
				"allow_in_quick_entry": 0,
				"allow_bulk_edit": 0,
				"ignore_xss_filter": 0,
				"ignore_user_permissions": 0,
				"translatable": 1,
				"hide_border": 0,
				"show_dashboard": 0,
				"no_copy": 0,
				"set_only_once": 0,
				"remember_last_selected_value": 0,
				"is_virtual": 0,
				"is_system_generated": 0,
				"permlevel": 0,
				"columns": 0,
			}
		]
	}

	create_custom_fields(custom_fields, update=True)