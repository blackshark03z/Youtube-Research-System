# Output Parity Report - YT Input Collector

Result: PASS

- 13 R4A3C modules are source-exact after import normalization only.
- 26 workflow/prompt assets are byte-identical.
- Channel and project creation match canonical filenames, bytes, and layout under frozen time.
- Existing workspace reopen leaves `channel.json` unchanged.
- Prompt selection uses canonical registry/checksums.
- Parser retains native multi-artifact markers and filenames.
- Atomic writes, fsync, locks, revisions, transaction recovery, resume, and conflicts use the R4A3C engine.
- Help usage is stdout; deprecation is stderr only.
- Canonical ZIP SHA-256 remains `BF805F38E801AD250B89E0842883FD15B3A72CF47F9B247BE216F993D2D8BE5D`.

Dynamic timestamps and temporary roots are frozen in fixtures. Parity is not inferred from test counts.

The full canonical run produced 631 passes, 9 API-key precondition errors, and 2 skips. The affected 28 mocked tests then passed with an in-process offline placeholder. No network was called; composite effective result is 640 passes and 2 skips.
