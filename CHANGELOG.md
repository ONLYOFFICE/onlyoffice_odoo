# Change Log

## Unreleased

## Fixed

- form gallery: load the templates from the new ONLYOFFICE templates API
- form gallery: show only the templates of the chosen category
- form gallery: name the languages and open in the language of the user

## 6.4.0

## Added

- shardkey param to url for requests to Docs

## Changed

- support tsv

## Fixed

- receiving session info error
- change odoo url with demo mode enabled
- warnings message in log about missing access rules and anomalous backslash in the URL validator
- replace the deprecated check_access method

## 6.3.0

## Added

- compatible with Odoo 19

## 5.3.0

## Added

- disable certificate verification option
- opening a preview of documents in the ONLYOFFICE editor
- About panel and update the texts in the settings
- open to view vsdx, vssx, vstx, vsdm, vssm, vstm diagram formats
- open to view odg, md
- edit xlsb
- Catalan, Danish, Hungarian, Indonesian, Romanian empty file templates

## 5.2.0

## Changed

- fix saving internal secret
- increased timeout

## 5.1.0

## Added

- goback from editor to file location
- setting to open the editor in the same tab
- shardkey in querystring
- jwt lifetime
- default document template for unsupported language
- Basque, Finnish, Galician, Hebrew, Norwegian, Turkish, Chinese (Traditional) empty file templates

## Changed

- demo server address changed

## 5.0.0

## Added

- compatible with Odoo 18

## 4.0.0

## Added

- advanced server settings for specifying internal addresses
- validation of server settings on the settings page
- trial period of 30 days for the demo server
- link to docs cloud

## Changed

- replace docxf with pdf as a form template

## 2.1.0

## Added

- compatible with Odoo 17

## 2.0.0

## Added

- support Documents module

## 1.0.0

## Added

- edit option for DOCX, DOCXF, XLSX, PPTX
- view option for DJVU, DOC, DOCM, DOT, DOTM, DOTX, EPUB, FB2, FODT, HTML, MHT, ODT, OFORM, OTT, OXPS, PDF, RTF, TXT,
  XPS, XML, CSV, FODS, ODS, OTS, XLS, XLSB, XLSM, XLT, XLTM, XLTX, FODP, ODP, OTP, POT, POTM, POTX, PPS, PPSM, PPSX,
  PPT, PPTM
- collaboration editing
- configuration page
- Translations for DE, EN, ES, FR, IT, PT-BR, RU, ZH-CN
