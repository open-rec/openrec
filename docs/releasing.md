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

## Prepare the landing pages

Keep the distribution, its seven components, `experiments` and `.github` in sibling
directories. The latter two are release documentation and research repositories.
They stay outside the installation manifest. Use the component commits tested for
this distribution, including unchanged components at their existing versions.

1. Update [highlights.json](../release/highlights.json) with the distribution
   version and one short description in each language. Keep measured results with
   the version that produced them. Update [release notes](../RELEASE_NOTES.md),
   [changelog](../CHANGELOG.md), [validation](../release/VALIDATION.md) and the
   [component table](../release/COMPONENTS.md) for the same candidate.
2. Run these commands from the distribution. Only the marked sections change.
   Review the versioned checkout, release and validation links and both summaries.

```bash
python3 scripts/release/organization.py --write
python3 scripts/release/organization.py --distribution
git diff -- README.md
git -C ../.github diff -- profile/README.md profile/README.zh-CN.md profile/architecture.md
```

3. Merge the tested component commits and distribution changes to their respective
   default branches. Recheck CI for the exact distribution commit. Create the
   annotated tag **locally** on that commit. Keep the tag local until the
   organization check succeeds.

```bash
version="$(cat VERSION)"
git tag -a "v$version" -m "OpenRec v$version"
(cd ../experiments && python3 -m openrec_experiments.compatibility ../openrec --update "v$version")
python3 scripts/release/organization.py
```

4. Review and merge the bilingual profile changes and the experiment lock in
   their own repositories. Wait for experiment CI. If the distribution SHA
   changes, refresh the lock against the final commit before proceeding.

The write step copies the Standalone, Cluster and replicated Cluster flowcharts
from the two deployment guides to the organization architecture page. Review the
surrounding explanations and regenerate the corresponding JPEG exports when the
topology changes. Local and remote organization checks compare all three charts.

## Verify the organization

Run the following from the tagged checkout. The local check reads sibling
working trees. The remote check uses read-only GitHub requests and works in a
clean distribution checkout. Set `GITHUB_TOKEN` for higher API limits.

```bash
python3 scripts/release/validate_distribution.py --require-immutable
python3 scripts/release/organization.py --remote
```

The remote check requires each of the following.

- The active public repositories in `open-rec` match the manifest components,
  the distribution, `.github` and `experiments`. Archived repositories are excluded.
  Review new repositories and assign their release responsibility before publishing.
- Each component default branch contains its pinned revision. The distribution
  default branch contains the tagged commit. Newer compatible work on those
  branches does not require retagging unchanged components.
- The distribution README and **both** public profiles show the reviewed release
  summary, command, tag and validation link. Each profile links to all projects.
- Each companion README points to the quick start and its relevant destinations.
  Components link to their release notes and changelogs, `.github` links to both
  profiles and the experiments repository links to its compatibility lock.
- The experiment lock matches the distribution SHA, algorithm revision, bootstrap
  build, feature catalog version and digest.

A missing checkout, failed request or mismatch stops the check. Resolve the
reported discrepancy and repeat the check. Neither command pushes changes.

## Publish

After verification, push the local annotated tag from the same checkout.

```bash
git push origin "v$(cat VERSION)"
```

The tag workflow validates the source and model archives, computes checksums
and repeats the public organization check immediately before creating the GitHub
Release. If it stops on a stale companion repository, merge the correction there
and rerun the failed workflow for the same tag. A tag alone does not confirm a
published release. Never move a public tag to change the distribution source.

This is a source release. Each changed component publishes its own release
notes, archive and checksums. Maven Central, PyPI and versioned OCI publication
are separate. Record immutable digests when publishing images.

## After publication

- Check the release assets and perform a clean installation without local components.
- Open the [organization](https://github.com/open-rec) and its Chinese edition.
  Follow the checkout, release and validation links in each.
- Announce upgrade paths and known limitations. Keep the previous distribution
  available for rollback. Development branches can advance to a new `-dev`
  version while public quick starts continue to reference the stable release.
