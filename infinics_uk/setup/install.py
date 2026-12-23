from infinics_uk.setup.custom_fields import delete_custom_fields, make_custom_fields


def after_install():
	make_custom_fields()


def after_migrate():
	make_custom_fields()


def before_uninstall():
	delete_custom_fields()
