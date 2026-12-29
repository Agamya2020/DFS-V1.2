# BFS investigation workspace

Use the project virtual environment. Install requirements, run migrations and build the React app before starting. On Windows run the following from the project folder.

    .\.venv\Scripts\python.exe investigation_web.py

Open the loopback address it prints (default port 8010). The local launcher stores a separate signing secret under %LOCALAPPDATA%\BFS. Preserve it when moving the project. For a fresh installation, follow the first administrator setup in README.md. Self-registration stays disabled. This uses the BFS project database by default. The desktop launcher maintains a separate per-user database. Local acquisition is for eligible users on a private workstation. Disable it on shared servers.

## Case workflow

Open Cases, choose a case and select **Investigation workspace**. Plan checks and organization boundaries still apply.

1. In **Evidence**, label each file by device and profile, check duplicates and verify SHA-256. Duplicates refer to identical primary bytes. WAL and journal digests are separate. Upload one matching companion per database name. Ambiguous manually uploaded companions are skipped. Preserve a separate read-only source. Record actual handoffs with recipients and purpose.
2. In **Activity**, filter by evidence, type, risk, UTC dates, domain or keyword. Regex matches individual fields with a timeout. Click a bar, domain or source to filter results. UTC dates are inclusive. Blank dates are excluded when filtering by date. Counts include inferred URL query hints. Host overlap alone does not establish identity. Timestamps may describe last use or observation.
3. Annotate an event or save a bookmark or finding in **Notebook**. Case-wide notes are visible to all case members. Link sensitive notes to their evidence item. Deleting an item removes its linked notes.
4. In **Review**, administrators assign investigators, collaborators and viewer access. Restricted evidence is administrator-only. Other users see filtered workspace results. Combined endpoints including legacy reports and exports are blocked when evidence is hidden. Submission and approval require distinct accounts. Archive approved cases to make them read-only. An administrator can reopen them.
5. **Custody** checks a separate HMAC-SHA256 ledger covering new application case events. Legacy events remain unsigned. Preserve chain heads externally to detect database rollback. Retain the deployment secret independently. Switching keys or using the insecure development default undermines verification. An operator with both signing key and database access can rewrite the chain.
6. **Report** includes selectable sections. Filters apply to activity only. The Section 63 worksheet gathers facts for parties and experts. Compare it with the [official Schedule](https://www.indiacode.nic.in/indiacode/bitstream/123456789/20063/1/aa202347.pdf#page=52) before use. It is unsigned and does not establish admissibility.

## Supplementary inputs

Choose the file type for each batch. Supplementary analysis uses working copies and limits files to 128 MiB and 25,000 results.

- Chromium History supports keyword_search_terms. URL parameters appear as hints. Autofill supports Chromium Web Data and Firefox formhistory.sqlite field names, counts and timestamps. Local storage supports Firefox webappsstore2 and per-origin data tables. Use JSON exports such as [{"origin":"https://example.org","key":"theme"}] for Chromium storage. Raw LevelDB blocks are unsupported. Stored values are excluded from projected records, but original files can contain sensitive data.
- PCAP and PCAPNG inputs support Ethernet or raw IP, UDP DNS questions and addresses, HTTP Host fields and common web connection metadata. No TLS decryption or stream reassembly. Network logs accept JSON lines with query, host, domain or id.resp_h and optional ts, id.orig_h and id.resp_h. Example {"ts":1700000000,"query":"example.org"}.
- Select Downloaded file to inspect a supplied binary offline with three bundled YARA rules. History does not contain downloaded bytes. Rules cover a test marker, script download indicators and Office auto-run with shell markers. Extension checks review permissions and installation source. The limit is 256 entries per permission group. Browser download flags, filename patterns and URL heuristics are leads for manual review.
- Browser Recovery optionally registers a separate History copy. Profiles can change between reads. Cache and log inventories remain metadata. Rollback pre-images alone do not prove deletion. Invalid and stale WAL frames are excluded. [SQLite format reference](https://sqlite.org/fileformat.html).
- Search scans up to 100,000 projected events or approximately 12 seconds and marks partial results. Report activity is capped at 500 rows. Use evidence filters to narrow large cases.
