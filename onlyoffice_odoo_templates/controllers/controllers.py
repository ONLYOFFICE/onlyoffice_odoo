# Copyright (C) 2026 Ascensio System SIA
import base64
import binascii
import io
import json
import logging
import re
import zipfile
from datetime import datetime
from decimal import Decimal
from urllib.parse import quote

from PIL import Image
from werkzeug.exceptions import HTTPException

from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition
from odoo.tools import (
    file_open,
    misc,
)
from odoo.tools.mimetypes import guess_mimetype

from odoo.addons.onlyoffice_odoo.controllers.main import OnlyofficeConnector, onlyoffice_request
from odoo.addons.onlyoffice_odoo.utils import config_utils, file_utils, jwt_utils, url_utils
from odoo.addons.onlyoffice_odoo_templates.utils import config_utils as templates_config_utils
from odoo.addons.onlyoffice_odoo_templates.utils import keys_utils

logger = logging.getLogger(__name__)


class Onlyoffice_Inherited_Connector(OnlyofficeConnector):
    @http.route("/onlyoffice/template/template_content/<string:path>", auth="public")
    def get_template_content(self, path):
        try:
            file_content = request.env["onlyoffice.odoo.demo.templates"].get_template_content(path.replace("_", "/"))

            return request.make_response(
                file_content,
                headers=[
                    ("Content-Type", "application/pdf"),
                    ("Content-Disposition", 'inline; filename="preview.pdf"'),
                ],
            )
        except Exception as e:
            raise request.not_found(f"Error: {str(e)}") from e

    @http.route("/onlyoffice/template/editor", auth="user", methods=["POST"], type="jsonrpc", csrf=False)
    def override_render_editor(self, attachment_id, access_token=None):
        attachment = self.get_attachment(attachment_id)
        if not attachment:
            return request.not_found()

        attachment._can_return_content(access_token=access_token)

        data = attachment.read(["id", "checksum", "public", "name", "access_token"])[0]
        filename = data["name"]

        can_read = attachment.has_access("read") and file_utils.can_view(filename)
        hasAccess = http.request.env.user.has_group("onlyoffice_odoo_templates.group_onlyoffice_odoo_templates_admin")
        can_write = hasAccess and attachment.has_access("write") and file_utils.can_edit(filename)

        if not can_read:
            raise Exception("cant read")

        prepare_editor_values = self.prepare_editor_values(attachment, access_token, can_write)
        return prepare_editor_values


def _float_precision(digits, value):
    """Decimals of a float as Odoo shows it: those of its digits, two without digits, all of them for digits=0."""
    if digits is None:
        return 2
    if digits:
        return digits[1]
    # The shortest text that gives the float back (repr, as the web client shows it): a fixed number of decimals
    # would print the binary noise (100.005 -> 100.004999999999995). Decimal also counts those of 1e-05.
    return max(0, -Decimal(repr(float(value))).normalize().as_tuple().exponent)


# The Document Server leaves out a picture whose base64 data is 64 KB or longer, and fails the whole build just under
# that size: a picture is sent with at most this many base64 characters.
FORM_PICTURE_MAX_BASE64 = 60000


def _form_picture(content):
    """Base64 of a picture a PDF form can show, or None if there is none.

    The form shows PNG and JPEG only, and only under FORM_PICTURE_MAX_BASE64. Such a picture is given as it is; any
    other is converted to PNG, or to a smaller and smaller JPEG while the PNG is too large. Odoo 20 keeps uploaded WebP
    images as WebP. None for a picture that cannot be converted (SVG, such as the generated avatars, or broken data);
    other binary data is given as it is.
    """
    try:
        raw = base64.b64decode(content)
    except (binascii.Error, ValueError):
        return content
    mimetype = guess_mimetype(raw)
    if not mimetype.startswith("image/"):
        return content
    if mimetype in ("image/png", "image/jpeg") and len(content) <= FORM_PICTURE_MAX_BASE64:
        return content
    if mimetype == "image/svg+xml":
        return None
    if mimetype == "image/webp":
        # Odoo loads only the Pillow readers it needs (BMP, GIF, JPEG, PNG, PPM) and checks for WebP before any Pillow
        # call, so loading the WebP reader here does not change how Odoo handles images.
        from PIL import WebPImagePlugin  # noqa: F401, PLC0415  # pylint: disable=import-outside-toplevel,unused-import
    try:
        with Image.open(io.BytesIO(raw)) as image:
            picture = _encode_form_picture(image, try_png=mimetype != "image/jpeg")
    except (OSError, ValueError) as e:
        logger.warning("_form_picture - cannot convert %s: %s", mimetype, e)
        return None
    if not picture:
        logger.warning("_form_picture - %s is too large even when made smaller", mimetype)
    return picture


def _encode_form_picture(image, try_png):
    """Base64 of the image under FORM_PICTURE_MAX_BASE64: as PNG if it fits, else as JPEG, smaller until it fits."""

    def encode(img, image_format, **params):
        output = io.BytesIO()
        img.save(output, format=image_format, **params)
        return base64.b64encode(output.getvalue()).decode()

    if try_png:
        picture = encode(image, "PNG")
        if len(picture) <= FORM_PICTURE_MAX_BASE64:
            return picture
    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        # JPEG has no transparency: put the image on white, as the form shows it.
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    else:
        image = image.convert("RGB")
    while True:
        picture = encode(image, "JPEG", quality=85)
        if len(picture) <= FORM_PICTURE_MAX_BASE64:
            return picture
        width, height = image.size
        if min(width, height) <= 16:
            return None
        image = image.resize((width * 3 // 4, height * 3 // 4), Image.Resampling.LANCZOS)


class OnlyofficeTemplate_Connector(http.Controller):
    @http.route("/onlyoffice/template/fill", auth="user", type="http")
    # token: added by the web client's download() helper (like for /report/download), not used here.
    def main(self, template_id, record_ids, token=None):
        logger.info("GET /onlyoffice/template/fill - template: %s, records: %s", template_id, record_ids)
        internal_jwt_secret = config_utils.get_internal_jwt_secret(request.env)
        oo_security_token = jwt_utils.encode_payload(request.env, {"id": request.env.user.id}, internal_jwt_secret)

        try:
            templates = self.fill_template(oo_security_token, record_ids, template_id)
            if len(templates) == 1:
                url = next(iter(templates.values()))
                filename = next(iter(templates)) or "document.pdf"
                response = onlyoffice_request(url=quote(url, safe="/:?=&"), method="get", env=request.env)
                if response.status_code == 200:
                    headers = [
                        ("Content-Type", "application/pdf"),
                        ("X-Content-Type-Options", "nosniff"),
                        ("Content-Length", str(len(response.content))),
                        ("Content-Disposition", content_disposition(filename)),
                    ]
                    logger.info("GET /onlyoffice/template/fill - returning single PDF: %s", filename)
                    return request.make_response(response.content, headers)
                else:
                    e = f"error while downloading the document file, status = {response.status_code}"
                    logger.warning(e)
                    raise request.not_found()
            elif len(templates) > 1:
                logger.info("GET /onlyoffice/template/fill - creating ZIP with %s files", len(templates))
                stream = io.BytesIO()
                with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
                    for filename, url in templates.items():
                        # The Document Server gives the names in the URLs as they are: "#" would cut the path.
                        response = onlyoffice_request(url=quote(url, safe="/:?=&"), method="get", env=request.env)
                        if response.status_code == 200:
                            archive.writestr(filename, response.content)
                        else:
                            e = f"error while downloading the document file to be generated zip, status = {response.status_code}"  # noqa: E501
                            logger.warning(e)
                            raise request.not_found()
                stream.seek(0)
                content = stream.read()
                stream.flush()

                filename = f"onlyoffice-templates-{datetime.now().strftime('%Y_%m_%d_%H_%M')}.zip"
                headers = [
                    ("Content-Type", "application/zip"),
                    ("X-Content-Type-Options", "nosniff"),
                    ("Content-Length", str(len(content))),
                    ("Content-Disposition", f'attachment; filename="{filename}"'),
                ]
                logger.info("GET /onlyoffice/template/fill - returning ZIP: %s", filename)
                return request.make_response(content, headers)
            else:
                logger.warning("no templates found")
                logger.debug(templates)
                raise request.not_found()
        except HTTPException:
            raise
        except Exception as e:
            logger.warning(e)
            raise request.not_found() from e

    def fill_template(self, oo_security_token, record_ids, template_id):
        logger.info("fill_template - template: %s, records: %s", template_id, record_ids)
        docserver_url = config_utils.get_doc_server_public_url(request.env)
        docserver_url = url_utils.replace_public_url_to_internal(request.env, docserver_url)
        docbuilder_url = f"{docserver_url}docbuilder"
        jwt_header = config_utils.get_jwt_header(request.env)
        jwt_secret = config_utils.get_jwt_secret(request.env)
        odoo_url = config_utils.get_base_or_odoo_url(request.env)

        docbuilder_headers = {"Content-Type": "application/json", "Accept": "application/json"}
        docbuilder_callback_url = f"{odoo_url}onlyoffice/template/callback/docbuilder/fill_template?oo_security_token={oo_security_token}&record_ids={record_ids}&template_id={template_id}"  # noqa: E501
        docbuilder_payload = {"async": False, "url": docbuilder_callback_url}

        logger.info("fill_template - docserver_url: %s", docserver_url)
        logger.info("fill_template - jwt_enabled: %s", bool(jwt_secret))

        if jwt_secret:
            docbuilder_payload["token"] = jwt_utils.encode_payload(request.env, docbuilder_payload, jwt_secret)
            docbuilder_headers[jwt_header] = "Bearer " + jwt_utils.encode_payload(
                request.env, {"payload": docbuilder_payload}, jwt_secret
            )

        try:
            if jwt_secret:
                docbuilder_response = onlyoffice_request(
                    url=docbuilder_url,
                    method="post",
                    opts={
                        "json": docbuilder_payload,
                        "headers": docbuilder_headers,
                    },
                    env=request.env,
                )
            else:
                docbuilder_response = onlyoffice_request(
                    url=docbuilder_url,
                    method="post",
                    opts={
                        "json": docbuilder_payload,
                    },
                    env=request.env,
                )
            docbuilder_json = docbuilder_response.json()
            if docbuilder_json.get("error"):
                e = self.get_docbuilder_error(docbuilder_json.get("error"))
                logger.warning("fill_template - docbuilder error: %s", e)
                raise Exception(e)

            urls = docbuilder_json.get("urls")
            logger.info("fill_template - success, got %s URLs", len(urls) if urls else 0)
            return urls
        except Exception as e:
            logger.warning("fill_template - error: %s", str(e))
            raise

    @http.route("/onlyoffice/template/callback/docbuilder/fill_template", auth="public")
    def docbuilder_fill_template(self, oo_security_token, record_ids, template_id):
        logger.info(
            "GET /onlyoffice/template/callback/docbuilder/fill_template - template: %s, records: %s",
            template_id,
            record_ids,
        )
        if not oo_security_token or not record_ids or not template_id:
            logger.warning("oo_security_token or record_ids or template_id not found")
            raise request.not_found()

        user = self.get_user_from_token(oo_security_token)
        if not user:
            logger.warning("user not found")
            raise request.not_found()

        template = self.get_record("onlyoffice.odoo.templates", template_id, user)
        if not template:
            logger.warning("template not found: %s", template_id)
            raise request.not_found()

        attachment_id = template.attachment_id.id
        if not attachment_id:
            logger.warning("attachment_id of the template was not found")
            raise request.not_found()

        model = template.template_model_model
        if not model:
            logger.warning("model of the template was not found")
            raise request.not_found()

        try:
            record_ids = [int(x) for x in record_ids.split(",")]
            logger.info(
                "GET /onlyoffice/template/callback/docbuilder/fill_template - processing %s records", len(record_ids)
            )
            url = f"{config_utils.get_base_or_odoo_url(http.request.env)}onlyoffice/template/download/{attachment_id}?oo_security_token={oo_security_token}"  # noqa: E501

            docbuilder_content = ""
            docbuilder_script_content = ""
            with file_open("onlyoffice_odoo_templates/controllers/fill_template.docbuilder", "r") as f:
                docbuilder_script_content = f.read()

            keys = self._get_cached_keys(template, oo_security_token)
            # The Document Server returns the files by name: two records with one name would give one file.
            used_names = set()
            logger.info(
                "GET /onlyoffice/template/callback/docbuilder/fill_template - got %s keys", len(keys) if keys else 0
            )
            for record_id in record_ids:
                fields = self.get_fields(keys, model, record_id, user)
                fields = json.dumps(fields, ensure_ascii=False)

                docbuilder_content += f"""
                    builder.OpenFile("{url}");
                    var fields = {fields};
                """
                docbuilder_content += docbuilder_script_content

                record = self.get_record(model, record_id, user)
                record_name = getattr(record, "display_name", getattr(record, "name", str(record_id)))
                template_name = getattr(template, "display_name", getattr(template, "name", "Filled Template"))
                # The name goes into a "..." string literal of the docbuilder script: the double quote must go too.
                filename = re.sub(r"[<>:'\"/\\|?*\x00-\x1f]", " ", f"{template_name} - {record_name}")
                # A record's display name can be a paragraph, and the name built from
                # it then overruns the filesystem's 255-byte limit. The Document
                # Server fails to save the file and reports only "Document generation
                # error", which points nowhere near the cause: the same template
                # renders fine for a record with a shorter name, and the same record
                # fails on every template.
                filename = " ".join(filename.split())[:120].strip()
                if filename.casefold() in used_names:
                    suffix = f" ({record_id})"
                    filename = filename[: 120 - len(suffix)].strip() + suffix
                used_names.add(filename.casefold())

                editable_form_fields = templates_config_utils.get_editable_form_fields(http.request.env)
                if editable_form_fields:
                    docbuilder_content += f"""
                        builder.SaveFile("pdf",  "{filename}.pdf", "<m_sJsonParams>{{&quot;isPrint&quot;:true}}</m_sJsonParams>")
                        builder.CloseFile();
                    """  # noqa: E501
                else:
                    docbuilder_content += f"""
                        builder.SaveFile("pdf", "{filename}.pdf");
                        builder.CloseFile();
                    """

            headers = {
                "Content-Disposition": "attachment; filename='fill_template.docbuilder'",
                "Content-Type": "text/plain",
            }

            logger.info("GET /onlyoffice/template/callback/docbuilder/fill_template - success")
            return request.make_response(docbuilder_content, headers)

        except Exception as e:
            logger.warning(e)
            raise request.not_found() from e

    def _get_cached_keys(self, template, oo_security_token):
        """Return the template's PDF Form field keys.

        The keys are eagerly computed and cached on ``template.field_keys``
        whenever the underlying PDF changes -- see the ``IrAttachment``
        create/write overrides in ``onlyoffice_odoo_templates.models.ir_attachment``,
        which call ``OnlyOfficeTemplate._update_field_keys``. This method just
        reads that cache, falling back to an on-demand docbuilder round-trip
        only if it is empty or corrupt (e.g. a template created before this
        caching was introduced).
        """
        if template.field_keys:
            try:
                logger.info("_get_cached_keys - cache hit for template %s", template.id)
                return json.loads(template.field_keys)
            except (ValueError, TypeError):
                logger.warning("_get_cached_keys - corrupt cache for template %s, recomputing", template.id)

        keys = self.get_keys(template.attachment_id.id, oo_security_token)
        template.sudo().write({"field_keys": json.dumps(keys)})
        logger.info("_get_cached_keys - cache refreshed for template %s", template.id)
        return keys

    def get_keys(self, attachment_id, oo_security_token):
        logger.info("get_keys - attachment: %s", attachment_id)
        try:
            keys = keys_utils.fetch_field_keys(request.env, attachment_id, oo_security_token)
            logger.info("get_keys - success")
            return keys
        except Exception as e:
            logger.warning("get_keys - error: %s", str(e))
            raise

    @http.route("/onlyoffice/template/callback/docbuilder/get_keys", auth="public")
    def docbuilder_get_keys(self, attachment_id, oo_security_token):
        logger.info("GET /onlyoffice/template/callback/docbuilder/get_keys - attachment: %s", attachment_id)
        if not attachment_id or not oo_security_token:
            logger.warning("attachment_id or oo_security_token not found")
            raise request.not_found()

        url = f"{config_utils.get_base_or_odoo_url(http.request.env)}onlyoffice/template/download/{attachment_id}?oo_security_token={oo_security_token}"  # noqa: E501
        docbuilder_content = f"""
            builder.OpenFile("{url}");
        """

        with file_open("onlyoffice_odoo_templates/controllers/get_keys.docbuilder", "r") as f:
            docbuilder_content = docbuilder_content + f.read()

        headers = {
            "Content-Disposition": "attachment; filename='get_keys.docbuilder'",
            "Content-Type": "text/plain",
        }

        logger.info("GET /onlyoffice/template/callback/docbuilder/get_keys - success")
        return request.make_response(docbuilder_content, headers)

    @http.route("/onlyoffice/template/download/<int:attachment_id>", auth="public")
    def download(self, attachment_id, oo_security_token):
        logger.info("GET /onlyoffice/template/download - attachment: %s", attachment_id)
        if not attachment_id or not oo_security_token:
            logger.warning("attachment_id or oo_security_token not found")
            raise request.not_found()

        attachment = self.get_record("ir.attachment", attachment_id, self.get_user_from_token(oo_security_token))
        if attachment:
            content = attachment.raw.content
            headers = {
                "Content-Type": "application/pdf",
                "Content-Disposition": "attachment; filename=template.pdf",
            }
            logger.info("GET /onlyoffice/template/download - success")
            return request.make_response(content, headers)
        else:
            logger.warning("attachment not found: %s", attachment_id)
            raise request.not_found()

    def get_fields(self, keys, model, record_id, user):  # noqa: C901
        logger.info("get_fields - model: %s, record: %s", model, record_id)

        def convert_keys(input_list):
            output_dict = {}
            for item in input_list:
                if " " in item:
                    keys = item.split(" ")
                    current_dict = output_dict
                    for key in keys[:-1]:
                        current_dict = current_dict.setdefault(key, {})
                    current_dict[keys[-1]] = None
                else:
                    output_dict[item] = None

            def dict_to_list(input_dict):
                output_list = []
                for key, value in input_dict.items():
                    if isinstance(value, dict):
                        output_list.append({key: dict_to_list(value)})
                    else:
                        output_list.append(key)
                return output_list

            return dict_to_list(output_dict)

        def get_related_field(keys, model, record_id):  # noqa: C901
            result = {}
            record = self.get_record(model, record_id, user)
            if not record:
                logger.warning("Record not found")
                return
            for field in keys:
                try:
                    if isinstance(field, dict):
                        related_field = list(field.keys())[0]
                        if related_field not in record._fields:
                            continue
                        field_type = record._fields[related_field].type
                        related_keys = field[related_field]
                        if field_type in ["one2many", "many2many", "many2one"]:
                            related_model = record._fields[related_field].comodel_name
                            related_record_ids = record.read([related_field])[0][related_field]
                            if not related_record_ids:
                                continue
                            if field_type == "many2one" and isinstance(related_record_ids, tuple):
                                related_data = get_related_field(related_keys, related_model, related_record_ids[0])
                            else:
                                related_data = []
                                for record_id in related_record_ids:
                                    related_data_temp = get_related_field(related_keys, related_model, record_id)
                                    if related_data_temp:
                                        related_data.append(related_data_temp)
                            if related_data:
                                result[related_field] = related_data
                    else:
                        if field not in record._fields:
                            continue
                        field_type = record._fields[field].type
                        data = record.read([field])[0][field]
                        if field_type in ["html", "json"]:
                            continue  # TODO
                        elif field_type == "boolean":
                            result[field] = str(data).lower()
                        elif isinstance(data, tuple):
                            result[field] = str(data[1])
                        elif field_type == "binary":
                            # Odoo 20 reads a binary field as {"content": <base64>, "size": ...}.
                            content = data.get("content") if isinstance(data, dict) else data
                            if isinstance(content, bytes):
                                content = content.decode()
                            content = content and _form_picture(content)
                            if content:
                                result[field] = content
                        elif data or field_type in ["integer", "float", "monetary"]:
                            if field_type in ["char", "text"]:
                                result[field] = str(data)
                            elif field_type == "float":
                                lang = request.env["res.lang"].sudo().search([("code", "=", user.lang)], limit=1)
                                precision = _float_precision(record._fields[field].get_digits(request.env), data)
                                result[field] = lang.format(percent=f"%.{precision}f", value=data)
                            elif field_type == "integer":
                                lang = request.env["res.lang"].sudo().search([("code", "=", user.lang)], limit=1)
                                result[field] = lang.format(percent="%d", value=data)
                            elif field_type == "monetary":
                                currency = None
                                currency_field_name = record._fields[field].currency_field or "currency_id"
                                if currency_field_name:
                                    currency = getattr(record, currency_field_name)
                                result[field] = misc.format_amount(
                                    env=request.env, amount=data, currency=currency, lang_code=user.lang
                                )
                            elif field_type == "date":
                                result[field] = misc.format_date(request.env, data, user.lang)
                            elif field_type == "datetime":
                                result[field] = misc.format_datetime(
                                    env=request.env, value=data, tz=user.tz or "GMT", lang_code=user.lang
                                )
                            elif field_type == "selection":
                                # As Odoo shows it: the label (translated), whether a list or a method gives them.
                                labels = record._fields[field]._description_selection(
                                    record.with_context(lang=user.lang).env
                                )
                                result[field] = str(dict(labels).get(data, data))
                except Exception as e:
                    logger.warning(e)
                    continue
            return result

        keys = convert_keys(keys)
        return get_related_field(keys, model, record_id)

    def get_record(self, model, record_id, user=None):
        logger.info("get_record - model: %s, record: %s", model, record_id)
        if not isinstance(record_id, list):
            record_id = [int(record_id)]
        model = request.env[model].sudo()
        context = {"lang": request.env.context.get("lang", "en_US")}
        if user:
            model = model.with_user(user)
            context["lang"] = user.lang
            context["uid"] = user.id
        try:
            return model.with_context(**context).browse(record_id).exists()  # TODO: Add .sudo()
        except Exception as e:
            logger.warning(e)
            raise

    def get_user_from_token(self, token):
        if not token:
            raise Exception("missing security token")
        user_id = jwt_utils.decode_token(request.env, token, config_utils.get_internal_jwt_secret(request.env))["id"]
        user = request.env["res.users"].sudo().browse(user_id).exists().ensure_one()
        logger.info("get_user_from_token - user: %s", user.name)
        return user

    @http.route("/onlyoffice/template/documents/check", auth="user", type="jsonrpc")
    def check_documents_module(self):
        """Check if the documents module is installed."""
        return bool(
            request.env["ir.module.module"].sudo().search([("name", "=", "documents"), ("state", "=", "installed")])
        )

    @http.route("/onlyoffice/template/documents/folders", auth="user", type="jsonrpc")
    def get_documents_folders(self):
        """Get folders available to the current user from the Documents module."""
        try:
            Document = request.env["documents.document"]
        except KeyError:
            return []

        folders = Document.search([("type", "=", "folder")])
        result = []
        for folder in folders:
            # The folders the user may add a file to: their own, shared with them, or editable by all users.
            if folder.user_permission != "edit":
                continue

            parts = []
            current = folder
            while current and current.type == "folder":
                parts.append(current.name)
                current = current.folder_id
            full_path = "/".join(reversed(parts))
            result.append({"id": folder.id, "display_name": full_path})

        result.sort(key=lambda f: f["display_name"])
        return result

    @http.route("/onlyoffice/template/documents/save", auth="user", type="jsonrpc")
    def save_to_documents(self, template_id, record_ids, folder_id):
        """Fill template and save the result to the specified Documents folder."""
        logger.info(
            "save_to_documents - template: %s, records: %s, folder: %s",
            template_id,
            record_ids,
            folder_id,
        )
        try:
            folder = request.env["documents.document"].browse(int(folder_id))
            if not folder.exists() or folder.type != "folder" or folder.user_permission != "edit":
                raise Exception("Access denied to the selected folder")
        except KeyError:
            raise Exception("Documents module is not installed")  # noqa: B904

        internal_jwt_secret = config_utils.get_internal_jwt_secret(request.env)
        oo_security_token = jwt_utils.encode_payload(request.env, {"id": request.env.user.id}, internal_jwt_secret)

        if isinstance(record_ids, list):
            record_ids = ",".join(str(r) for r in record_ids)
        else:
            record_ids = str(record_ids)

        templates = self.fill_template(oo_security_token, record_ids, template_id)
        saved_documents = []

        for filename, url in templates.items():
            response = onlyoffice_request(url=quote(url, safe="/:?=&"), method="get", env=request.env)
            if response.status_code == 200:
                attachment = request.env["ir.attachment"].create(
                    {
                        "name": filename,
                        "raw": response.content,
                        "mimetype": "application/pdf",
                    }
                )
                document = request.env["documents.document"].create(
                    {
                        "name": filename,
                        "folder_id": int(folder_id),
                        "attachment_id": attachment.id,
                    }
                )
                saved_documents.append(document.id)
                logger.info("save_to_documents - saved document %s to folder %s", document.id, folder_id)
            else:
                logger.warning("save_to_documents - failed to download file: %s", response.status_code)
                raise Exception(f"Failed to download generated file, status={response.status_code}")

        return {"success": True, "document_ids": saved_documents}

    def get_docbuilder_error(self, error_code):
        docbuilder_messages = {
            -1: "Unknown error.",
            -2: "Generation timeout error.",
            -3: "Document generation error.",
            -4: "Error while downloading the document file to be generated.",
            -6: "Error while accessing the document generation result database.",
            -8: "Invalid token.",
        }
        return docbuilder_messages.get(error_code, "Error code not recognized.")
