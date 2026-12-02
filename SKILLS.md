# AI Usage Guide for forge-mcp

This file explains how an AI agent should choose forge-mcp tools, manage workspaces and snapshots, handle APK/native/PE workflows, use dry runs, and validate results.

## 1. Mission

`forge-mcp` provides inspection, search, dry-run-first editing, rebuild, validation, export, and diagnosis tools for authorized local game and application files. It supports APK manifest/native-library inspection, resource extraction, smali search/patch, repacking/signing, and selected Il2Cpp workflows.

It is not a complete Android build system, debugger, or runtime emulator. Do not use it for online-game anti-cheat bypass, DRM removal, or unauthorized modification.

## 2. Choose Forge or another MCP

- Use Forge for APK manifests, permissions, components, native `.so` files, resources, smali, and authorized workspace edits.
- Use `henry-mcp` for static package/SDK/ABI reports and APK + ELF/Kotlin compatibility analysis.
- For emulating a function inside an extracted `.so`, verify the library with Forge/Henry first, then use `emu-mcp`.
- Use `crash-mcp` for ELF cores/minidumps and `patchlens` for PE x64 build comparison.

Never install, run, or upload an APK as part of a normal Forge workflow. Keep the process static and local.

## 3. Workspace startup

Call `open_game` before workspace-dependent operations. Identify the workspace root and authorized files. Treat imported originals as immutable references and working copies as the only editable targets.

For every new inspection:

1. Record the input hash and size.
2. Use `inspect` to identify format and metadata.
3. Use `search` for strings, hex/AOB patterns, smali, or functions.
4. Start every mutation with `dry_run=true`.
5. Review the match count, preview, target path, and old/new pattern.
6. Confirm that a snapshot is created before writing.
7. After writing, run `inspect`, `validate`, and a hash/diff check.
8. Use `undo` if the result is wrong.

## 4. APK inspection workflow

For an APK:

1. Use the APK inspection action under `inspect`.
2. Prefer `aapt2` or `aapt` when available.
3. Prefer optional `androguard` for compiled binary AXML.
4. If only ZIP string fallback is available, mark package/SDK/component results as partial.
5. Record ZIP entry count, DEX count, native library paths, and ABIs.
6. Treat missing expected ABI directories or libraries as compatibility risks, not as proof of a runtime crash.

A reliable real-APK result should identify the package, SDK/component metadata, permissions, and native ABIs through androguard or aapt2. If regex fallback reports `parentActivity` or `foregroundService` as declared components, treat that as a parser defect and add a regression test.

## 5. External tools

- `apktool`: required for unpack/repack. Without it, do not claim unpack/repack succeeded.
- `jadx`: required for DEX/Java/Kotlin decompilation. Never invent decompiler output when it is missing.
- `aapt2`/`aapt`: preferred for APK badging.
- `androguard`: useful for binary AXML and Android metadata.
- `apksigner`/`jarsigner`: required for signing. Do not sign unless explicitly requested.
- Il2CppDumper: use only with authorized local files and matching metadata/binary inputs.

Always report missing tools, fallback mode, and the resulting confidence.

## 6. Tool groups

### `inspect`

Use it first and read-only. It covers PE, APK, native libraries, Unity/Unreal assets, archives, tables, entropy, and hex views. Do not start mutation tools when the user asked only for inspection.

### `search`

Use it for hex/AOB/string searches, binary diffs, value scans, PE function lookup, smali search, format guesses, and crash-log parsing. A match is not proof that it is the intended target; verify the file and offset.

### `edit`

Always start with `dry_run=true`. Review previews and match counts for hex, smali, table, checksum, template, archive, APK, and asset edits. Use `dry_run=false` only with explicit authorization.

### `patch_code`

Use for PE signature work, isolated function emulation, optional Ghidra, Il2Cpp dumping, or Frida script generation. A generated Frida script is not permission for runtime bypass; explain its purpose and risk.

### `rebuild`

Rebuild/repack is a mutation. Snapshot first, verify that the output is new, and separately report signing status. APK repacking normally changes or invalidates the original signature; never promise that the result is installable or trusted without validation.

### `validate`

Use for PE signatures, tables, templates, and APK tool availability. Do not imply that Forge has a general Android runtime validator. Successful manifest inspection does not prove installation or device compatibility.

### `export`, `diagnose`, `undo`

Report target paths and offsets for IPS/xdelta/Cheat Engine exports. Diagnosis is a hypothesis, not a confirmed runtime root cause. After undo, recheck hash and file size.

## 7. Security rules

- Analyze only files the user owns or is authorized to inspect.
- Do not assist with online-game cheating, anti-cheat bypass, DRM removal, or license circumvention.
- Do not install or execute APKs, inject into live processes, or make network calls on behalf of an APK.
- Treat snapshot and dry-run as mandatory before mutation.
- Stop on suspicious ZIP traversal, excessive entry counts, or oversized inputs.
- Do not sign, repack, or overwrite files unless explicitly requested.

## 8. Error and fallback policy

If an external tool is missing, use a supported fallback only when its limitations are reported. Route incomplete binary-manifest parsing to Henry or recommend installing androguard. Never report `apk_unpack` as successful when apktool is unavailable. Preserve the real return code and distinguish stderr from structured output.

## 9. Tests and quality checks

After Python changes, run:

```bash
pytest -q
ruff check src tests
mypy src
```

For APK parser changes, also run a read-only smoke test with a real authorized APK. Add regression tests for parser bugs and always run workspace, snapshot, and security tests.

## 10. Report standard

Include workspace, input hash, action, dry-run state, external tools, fallback mode, changed paths, snapshot id, validation result, and limitations. If no mutation occurred, say so explicitly. State when no APK installation or runtime test was performed.
