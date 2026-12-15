# Change Log

## Unreleased

## Fixed

- cache template form field keys when loading/editing a template
- report a failed document generation instead of silently omitting the record
- cap the generated document's file name so a long record name cannot fail the build
- a failed conversion of an uploaded PDF into a form ended with an internal error instead of its message
- a picture in WebP (as Odoo 20 keeps the employee photos) or of about 45 KB or more was missing from the generated PDF;
  it is now converted to PNG, or to a smaller JPEG when needed

## 4.5.2

## Fixed

- Unauthorized access to local files

## 4.4.2

## Added

- list view for templates
- new type of reports "onlyoffice-pdf"
- save filled template to documents
- scroll to field when clicked

## Fixed

- convert PDF to PDF form
- field value localization for report generation (date/monetary fields)

## 4.3.2

## Added

- compatible with Odoo 19

## 3.3.2

## Added

- help section
- setting to disable form fields editing
- form gallery
- converting pdf to form when creating/modifying a template
- new template files

## 3.2.2

## Changed

- support for the textForm element type from Document Server v9.0

## 3.1.2

## Added

- preview of the template before filling
- new interface for the creation of templates
- settings menu for demo template installation
- batch print in list view

## 3.0.2

## Added

- compatible with Odoo 18

## 2.0.2

## Added

- new templates module
- creating and editing templates in editor
- print with template
- access rights to templates module
