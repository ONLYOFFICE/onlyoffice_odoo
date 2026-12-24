/** @odoo-module **/
// Copyright (C) 2026 Ascensio System SIA

import { DocumentsAccessSettings } from "@documents/components/documents_permission_panel/documents_access_settings"
import { _t } from "@web/core/l10n/translation"
import { patch } from "@web/core/utils/patch"

/**
 * The caption of an ONLYOFFICE role, or undefined for a role of Odoo.
 * Odoo shows the caption of "none" for every role it does not know.
 * @param {String} role access_internal or access_via_link of the share panel.
 * @returns {String|undefined}
 */
const getCustomRoleHelper = (role) => {
  const roleHelpers = {
    commenter: _t("Can view and add comments."),
    reviewer: _t("Can view and suggest changes in review mode."),
    form_filling: _t("Can only fill in form fields."),
    custom_filter: _t("Can edit. Filters they apply are not shown to others."),
  }
  return roleHelpers[role]
}

patch(DocumentsAccessSettings.prototype, {
  get accessInternalHelper() {
    return getCustomRoleHelper(this.props.access.access_internal) || super.accessInternalHelper
  },

  get accessLinkHelper() {
    return getCustomRoleHelper(this.props.access.access_via_link) || super.accessLinkHelper
  },
})
