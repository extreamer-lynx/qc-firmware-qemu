# Contributing

Keep changes reproducible without sharing firmware. Describe the host, toolchain, QEMU version, CorOS version, launch mode and expected behavior. Use synthetic data for examples. Mark whether a result comes from a static check, an offline simulation or a physical device.

## Before a pull request

1. Run `./verify.sh` on the host. It rebuilds local guest libraries.
2. Stage only intended source and documentation. Run `git diff --cached --check` and `python3 check-public.py`.
3. Review the actual diff for private material. Automated pattern checks are limited.
4. For runtime changes, test offline using a disposable overlay and record the observable result. Leave the raw logs on your machine.

Do not attach device images, account data, firmware, proprietary libraries, presets, model catalogs or unredacted logs. Check screenshots for identifying information. Report any accidental exposure privately to the repository owner.

## Release checklist

- Confirm the branch, repository visibility, authorship and distribution permissions.
- Decide the source license before inviting reuse. This snapshot does not specify a license.
- Run the source checks from a clean checkout and review the GitHub Actions result after pushing.
- Build a source archive from committed files with `git archive --format=zip --prefix=qc-qemu/ -o ../qc-qemu-source.zip HEAD`.
- Inspect the archive file list before attaching it to a release. Never package a working directory containing local boot inputs.
