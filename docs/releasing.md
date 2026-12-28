# Releasing OpenRec

## Release candidate

1. Choose a semantic distribution version and remove the development suffix from `VERSION`.
2. Tag or resolve every component to an immutable full commit SHA.
3. Update `release/openrec.json` with the same distribution version and immutable refs.
4. Update user documentation, compatibility notes, migrations, and rollback instructions.
5. Run the quality workflow, standalone E2E, and cluster E2E against the exact manifest.
6. Confirm image digests, dependency scans, licenses, and sample credentials.
7. Generate the CPU bundle for the sample inputs, run `python3 model/bundle.py pack` and
   install it in a fresh directory using [the bundle guide](../model). The tag workflow
   trains from clean sources and attaches the verified ZIP and SHA-256 to the same release.
   Keep trained checkpoints, vectors and snapshots out of the source archive.

## Publish

Create an annotated tag matching `VERSION`:

```shell
version="$(cat VERSION)"
git switch "release/$version"
git tag -a "v$version" -m "OpenRec v$version"
git push origin "v$version"
```

The release workflow revalidates version consistency, rejects floating component refs, assembles the
distribution bundle, writes SHA-256 checksums, and creates a GitHub Release. Each component also publishes its reviewed `RELEASE_NOTES.md`, source archive and checksums.
Version 0.2.4 is a source release: Maven Central, PyPI and versioned OCI image publication are not
part of this workflow. If publishing images separately, record their immutable digests.

## After publication

- Run a clean install from the published archive on a machine without local component checkouts.
- Verify documentation links and release assets.
- Announce supported upgrade paths and known limitations.
- Keep the previous compatible distribution available for rollback.
- Advance `VERSION` and the manifest to the next development version.
