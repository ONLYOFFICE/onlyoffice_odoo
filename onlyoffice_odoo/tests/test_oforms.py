# Copyright (C) 2026 Ascensio System SIA
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0-standalone.html).

import json
from unittest.mock import MagicMock, patch

import requests

from odoo.tests import tagged
from odoo.tests.common import HttpCase

REQUESTS_GET = "odoo.addons.onlyoffice_odoo.controllers.main.requests.get"


@tagged("post_install", "-at_install")
class TestOformsProxy(HttpCase):
    """The /onlyoffice/oforms* routes behind the form gallery: they map the public forms API; the API is mocked."""

    def setUp(self):
        super().setUp()
        self.env["res.users"].create({"name": "OO Gallery", "login": "_oo_gallery", "password": "_oo_gallery_pass"})
        self.authenticate("_oo_gallery", "_oo_gallery_pass")

    def _call(self, route, api_response=None, side_effect=None, json_error=None, **params):
        api = MagicMock()
        api.json.return_value = api_response
        api.json.side_effect = json_error
        with patch(REQUESTS_GET, return_value=api, side_effect=side_effect) as get:
            body = {"jsonrpc": "2.0", "method": "call", "params": params}
            response = self.url_open(route, data=json.dumps(body), headers={"Content-Type": "application/json"})
        return response.json(), get

    def test_locales_take_their_names_from_the_odoo_languages(self):
        """The API sends only locale codes: each one is named after its Odoo language, installed or not."""
        api = [{"code": "en", "isDefault": True}, {"code": "de"}, {"code": "pt-BR"}, {"code": "ar"}, {"code": "xx"}, {}]
        data, get = self._call("/onlyoffice/oforms/locales", api)
        self.assertTrue(get.call_args.args[0].endswith("/i18n/locales"))
        langs = self.env["res.lang"].with_context(active_test=False)
        names = {code: langs.search([("code", "=", code)]).name for code in ("en_US", "de_DE", "pt_BR", "ar_001")}
        self.assertEqual(
            data["result"]["data"],
            [
                {"code": "en", "name": names["en_US"]},
                {"code": "de", "name": names["de_DE"]},
                {"code": "pt-BR", "name": names["pt_BR"]},
                {"code": "ar", "name": names["ar_001"]},
                {"code": "xx", "name": "xx"},  # no Odoo language: the code itself
            ],
        )

    def test_default_locale_follows_the_user_language(self):
        """The gallery opens in the locale of the user language, its region or only its language, else in English."""
        api = [{"code": code} for code in ("en", "de", "pt-BR", "ar", "zh-CN")]
        user = self.env["res.users"].search([("login", "=", "_oo_gallery")])
        for lang, expected in (
            ("en_US", "en"),
            ("de_CH", "de"),  # no Swiss German forms: the German ones
            ("pt_BR", "pt-BR"),
            ("ar_001", "ar"),
            ("zh_CN", "zh-CN"),
            ("zh_TW", "en"),  # only simplified Chinese forms
            ("nl_NL", "en"),
        ):
            with self.subTest(lang=lang):
                self.env["res.lang"]._activate_lang(lang)
                user.lang = lang
                data, _get = self._call("/onlyoffice/oforms/locales", api)
                self.assertEqual(data["result"]["default"], expected)

    def test_categories_keep_only_categories_with_forms(self):
        """Categories are listed by purpose, without their subcategories, and only when they hold forms of the type."""

        def category(document_id, name, count):
            # As the API answers: the forms are counted on the only subcategory, a copy of the category.
            subcategory = {"id": document_id, "documentId": document_id, "name": name, "oforms": {"count": count}}
            return {"id": document_id, "documentId": document_id, "name": name, "subcategories": [subcategory]}

        api = {
            "data": [
                {
                    "key": "business",
                    "name": "Geschäftlich",
                    "parent_categories": [
                        category("contracts-legal", "Verträge & Recht", 24),
                        category("real-estate", "Immobilien", 0),
                        {"documentId": "finance", "name": "Finanzen", "subcategories": []},
                    ],
                },
                {"key": "personal", "name": "Privat", "parent_categories": [category("leisure", "Freizeit", 0)]},
            ]
        }
        data, get = self._call("/onlyoffice/oforms/categories", api, ext="docx", locale="de")
        self.assertEqual(
            data["result"]["data"],
            [
                {
                    "key": "business",
                    "name": "Geschäftlich",
                    "categories": [{"id": "contracts-legal", "name": "Verträge & Recht"}],
                }
            ],
        )
        self.assertTrue(get.call_args.args[0].endswith("/purposes"))
        api_params = get.call_args.kwargs["params"]
        self.assertEqual(api_params["locale"], "de")
        ext_filter = (
            "populate[parent_categories][populate][subcategories][populate][oforms][filters][form_exts][ext][$eq]"
        )
        self.assertEqual(api_params[ext_filter], "docx")

    def test_forms_request_maps_the_gallery_filters(self):
        """The gallery filters become the API filters; a category is sent in the only form the API applies."""
        params = {"ext": "docx", "search": "lease", "category": "contracts-legal", "purpose": "business", "page": 2}
        _data, get = self._call("/onlyoffice/oforms", {"data": []}, **params)
        self.assertTrue(get.call_args.args[0].endswith("/oforms"))
        api_params = get.call_args.kwargs["params"]
        self.assertEqual(api_params["filters[form_exts][ext][$eq]"], "docx")
        self.assertEqual(api_params["populate[file_oform][filters][url][$endsWith]"], ".docx")
        self.assertEqual(api_params["filters[name_form][$containsi]"], "lease")
        self.assertEqual(api_params["filters[subcategories][parent_categories][documentId][$in][0]"], "contracts-legal")
        self.assertEqual(api_params["filters[subcategories][parent_categories][purpose][key][$eq]"], "business")
        self.assertEqual(api_params["pagination[page]"], 2)
        # The API ignores a filter by subcategory: with it a category would show every form
        self.assertFalse([key for key in api_params if key.startswith("filters[subcategories][documentId]")])

    def test_forms_request_without_filters(self):
        """Without a gallery filter only the type and the locale filter the forms."""
        _data, get = self._call("/onlyoffice/oforms", {"data": []})
        api_params = get.call_args.kwargs["params"]
        self.assertEqual(api_params["filters[form_exts][ext][$eq]"], "pdf")
        self.assertEqual(api_params["locale"], "en")
        self.assertFalse([key for key in api_params if "name_form][$containsi" in key or "subcategories" in key])

    def test_api_failure_is_reported_to_the_gallery(self):
        data, _get = self._call("/onlyoffice/oforms/locales", side_effect=requests.exceptions.ConnectionError("down"))
        self.assertIn("Failed to connect to Forms API", data["error"]["data"]["message"])

    def test_a_response_that_is_not_json_is_reported_to_the_gallery(self):
        # An HTML page instead of JSON; older requests raise a plain ValueError for it
        data, _get = self._call("/onlyoffice/oforms/categories", json_error=ValueError("Expecting value"))
        self.assertIn("Failed to connect to Forms API", data["error"]["data"]["message"])
