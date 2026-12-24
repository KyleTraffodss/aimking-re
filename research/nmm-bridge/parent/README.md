# Audit workspace — exploratory, not accepted bridge evidence

This directory groups parent-authored exploratory bridge scripts and logs that
were preserved instead of being discarded. It is **not** a validation result,
production source, or a Miniclip/anti-ban implementation.

Some intermediate drafts changed their JSON schema, method-record hypothesis,
and verifier behavior while being audited. **Do not treat a successful
execution, a Boolean in an intermediate log, or an unverified offset in these
drafts as a proven result.** In particular, `verify_parent.py` is an attempted
additional checker, not a completed proof against every emitted schema.

Use these independently validated artifacts instead:

- [Accepted bridge report](../REPORT.md)
- [Accepted bridge validator](../validate_bridge.py)
- [Independent validation output](../independent-validation.json)
- [Final child command and exit records](../validation.txt)

The validated root bridge evidence identifies native guest loader
`IliL1.II()V`, wrapper `0x115c08`, stream `0xad494`, and sparse relocation
`record +0x8`. Neither those values nor these exploratory files establish
Java source recovery, live native cache contents, real JNI results, or any
Miniclip network/anti-ban function. Current pre-transform Java/Dalvik body
census remains **0/1,412**.

Files under this directory are kept for local investigative continuity and
hash audit. They are not wired into the production APK build. Any future
recommit/reuse must first revalidate source, input hashes, exact ELF/PT_LOAD
mappings, output schemas, and actual command exit codes against the original
APK, rather than accepting an exploratory report at face value.
