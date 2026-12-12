# Lensfun lens database (bundled snapshot)

`version_2.tar.bz2` is the Lensfun project's lens database, unchanged, as
published at <https://lensfun.github.io/db/version_2.tar.bz2>
(`versions.json`: timestamp 1796650163, fetched 2026-12-12).

* SHA-256: `12cac5d98513b23cb18a3732cdd199b2dc121c21c049c9f374ac7cd7866f8258`
* 56 XML files, 1,581 lenses, 1,062 cameras.
* Licence: Creative Commons Attribution-ShareAlike 3.0 (CC BY-SA 3.0),
  <https://creativecommons.org/licenses/by-sa/3.0/>. Copyright the Lensfun
  project and its contributors, <https://lensfun.github.io>,
  <https://github.com/lensfun/lensfun>.

ChromIQ reads it with `workflow/lensfun_db.py` (no Lensfun library). Users get
newer data without a ChromIQ release through "Update lens database" (into
their own lens database folder, `core/platform_paths.lens_database_dir()`),
and can add their own Lensfun XML files in its `own/` folder; both win over
this copy. To refresh the bundled copy for a release: download the archive
from the address above, replace the file, update the timestamp, SHA-256 and
counts here and in THIRD-PARTY-NOTICES.md ("Lens database").
