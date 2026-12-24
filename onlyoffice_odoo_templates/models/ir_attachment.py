# Copyright (C) 2026 Ascensio System SIA
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0-standalone.html).

import logging

from odoo import api, models

logger = logging.getLogger(__name__)

# Any of these changing means the underlying file content changed.
_CONTENT_FIELDS = {"datas", "raw", "db_datas", "store_fname"}


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    @api.model_create_multi
    def create(self, vals_list):
        attachments = super().create(vals_list)
        to_refresh = self.env["ir.attachment"]
        if not self.env.context.get("skip_field_keys_refresh"):
            to_refresh = attachments.filtered(lambda a: a.res_model == "onlyoffice.odoo.templates")
        if to_refresh:
            self.env.cr.postcommit.add(lambda: self._refresh_template_field_keys(to_refresh))
        return attachments

    def write(self, vals):
        to_refresh = self.env["ir.attachment"]
        if _CONTENT_FIELDS.intersection(vals.keys()) and not self.env.context.get("skip_field_keys_refresh"):
            to_refresh = self.filtered(lambda a: a.res_model == "onlyoffice.odoo.templates")
        res = super().write(vals)
        if to_refresh:
            self.env.cr.postcommit.add(lambda: self._refresh_template_field_keys(to_refresh))
        return res

    def _refresh_template_field_keys(self, attachments):
        """Eagerly (re)compute and cache the OFORM field keys for any ONLYOFFICE
        template whose PDF attachment was just created or had its content
        changed (upload, re-upload, or an ONLYOFFICE editor save).

        This is the single choke point for template PDF content changes, so
        filling a template later only ever needs to read the already-cached
        keys off ``onlyoffice.odoo.templates.field_keys`` instead of paying
        for a synchronous docbuilder round-trip per fill.
        """
        if not attachments:
            return
        # A postcommit hook runs after the commit of its cursor: what it writes there is rolled back when the cursor
        # closes, so the keys would stay stale. It writes through a cursor of its own, committed when it closes.
        attachment_ids = attachments.ids
        with self.env.registry.cursor() as cr:
            env = self.env(cr=cr)
            templates = env["onlyoffice.odoo.templates"]
            for attachment in env["ir.attachment"].browse(attachment_ids):
                template = templates.browse(attachment.res_id).exists()
                if template:
                    template._update_field_keys(attachment)
