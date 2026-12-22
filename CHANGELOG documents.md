# Change Log

## 7.0.0

## Added

- converting documents to other formats
- converting "spreadsheet documents" to XLSX format with support for Odoo functions
- support custom roles for groups in the share dialog

## Fixed

- per-user ONLYOFFICE roles ignored when converting a document and when opening or saving it through a share link
- creating a document in a folder without write access left the document behind
- ODOO.\* formulas of a spreadsheet saved by an older version were not converted to ONLYOFFICE functions
- changing only the link or the members in the Share dialog reset the ONLYOFFICE role of internal users to none
- converting an Odoo spreadsheet to XLSX and opening it in ONLYOFFICE failed with an export error
- ODOO.\* formulas of a converted spreadsheet could stay as text in cells formatted as Text
- the ONLYOFFICE link and internal roles of files and folders stayed after their parent folder changed their right in
  Odoo
- the Share dialog said "No one on the internet can access" for the Commenter, Reviewer, Form Filling and Custom Filter
  roles
- converting a spreadsheet whose name has a double quote or a backslash to XLSX failed
- the "Convert with ONLYOFFICE" item of the New menu had no icon, no hover highlight and no keyboard navigation, and did
  not close the menu

## 6.3.1

## Added

- desktop editor support

## Fixed

- opening a PDF from preview mode
- create a document from Form Template
- create and upload documents to system folders (my, company, etc.)
- upload documents
- move a document between directories
- user permission check in the documents module
- opening folders for external users

## 6.2.1

## Added

- compatible with Odoo 19

## 5.2.1

## Added

- opening documents in the ONLYOFFICE editor via a share link
- form gallery
- saves the history of document changes
- advanced sharing permissions

## Changed

- updated format icons

## 5.1.1

## Added

- setting to open the editor in the same tab
- added creation of pdf forms

## Changed

- deny opening/editing locked files
- deny opening files for viewing without access
- use same tab parameter on create document
- access to demo mode and same tab parameters for users without access to system parameters
- pointer cursor for list of created documents
- open documents with file extensions in capital letters

## 5.0.1

## Added

- compatible with Odoo 18

## 4.0.1

## Changed

- replace docxf with pdf as a form template

## 2.0.1

## Added

- support Documents module
- opening file from Documents module
- creating file in Document module

## 1.0.0

## Added

- edit option for DOCX, DOCXF, XLSX, PPTX
- view option for DJVU, DOC, DOCM, DOT, DOTM, DOTX, EPUB, FB2, FODT, HTML, MHT, ODT, OFORM, OTT, OXPS, PDF, RTF, TXT,
  XPS, XML, CSV, FODS, ODS, OTS, XLS, XLSB, XLSM, XLT, XLTM, XLTX, FODP, ODP, OTP, POT, POTM, POTX, PPS, PPSM, PPSX,
  PPT, PPTM
- collaboration editing
- Translations for DE, EN, ES, FR, IT, PT-BR, RU, ZH-CN
