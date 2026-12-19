from django.apps import AppConfig


class AccountsConfig(AppConfig):
    # `name` is the import path. The label Django uses everywhere else
    # ("accounts", as in AUTH_USER_MODEL = "accounts.User") is derived from it.
    name = "apps.accounts"
