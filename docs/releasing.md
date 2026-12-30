# Releasing OpenRec

## Release candidate

1. Choose a semantic distribution version and remove the development suffix from `VERSION`.
2. Tag or resolve every component to an immutable full commit SHA.
3. Update `release/openrec.json` with the same distribution version and immutable refs.
4. Update user documentation, compatibility notes, migrations, and rollback instructions.
5. Run Quality and the full E2E workflow against the exact manifest.
6. Check component pins, dependency scans, licenses and sample credentials.
7. Generate the CPU bundle for the sample inputs, run `python3 model/bundle.py pack` and
   install it in a fresh directory using [the bundle guide](../model). E2E performs this
   validation before building the workspace. Release uses the exact ZIP from that run.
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
2. Run these commands from the distribution to sync release sections and diagrams.
   Review the versioned checkout, release and validation links and both summaries.

```bash
python3 scripts/release/organization.py --write
python3 scripts/release/organization.py --distribution
git diff -- README.md
git -C ../.github diff -- profile/README.md profile/README.zh-CN.md profile/architecture.md
```

3. Push each changed component to `release/<version>` and wait for its CI.
   Pin those commits in the distribution. Push the distribution and the updated
   organization profile to their own `release/<version>` branches. Check Quality and
   both jobs in the [E2E workflow](../.github/workflows/e2e.yml) for the final distribution
   commit. A successful release push needs no extra manual run.
4. Create the annotated distribution tag **locally** on that commit. Update the
   experiment lock, commit it in the experiments checkout and push its matching
   release branch. Wait for experiment CI. Refresh the lock if the distribution
   commit changes. Keep the distribution tag local until the public candidate
   check succeeds.

```bash
version="$(cat VERSION)"
git tag -a "v$version" -m "OpenRec v$version"
(cd ../experiments && python3 -m openrec_experiments.compatibility ../openrec --update "v$version")
python3 scripts/release/organization.py
```

The write step copies the Standalone, Cluster and replicated Cluster flowcharts
from the two deployment guides to the organization architecture page. Review the
surrounding explanations and regenerate the corresponding JPEG exports when the
topology changes. Local and remote organization checks compare all three charts.

## Verify the organization

Run the following from the locally tagged checkout before publishing. The local check reads sibling
working trees. The remote check uses read-only GitHub requests and works in a
clean distribution checkout. Set `GITHUB_TOKEN` for higher API limits.

```bash
python3 scripts/release/validate_distribution.py --require-immutable
python3 scripts/release/organization.py --remote-release
```

The remote check requires each of the following.

- The active public repositories in `open-rec` match the manifest components,
  the distribution, `.github` and `experiments`. Archived repositories are excluded.
  Review new repositories and assign their release responsibility before publishing.
- The distribution release branch points at the tagged commit. Each component
  with the current version has a matching release branch at the pinned commit.
  Unchanged components may use earlier versions already included in their
  default branches. The audit reads their files at the pinned revision.
- The audit reads the organization profile and experiments lock at the resolved
  heads of their release branches so a concurrent edit cannot mix revisions.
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

After verification, publish the changed component tags and check their source
archives. Push the local annotated distribution tag from the same checkout.

```bash
git push origin "v$(cat VERSION)"
```

The tag workflow verifies the public organization, source pins, Quality and the full
E2E result for this exact release branch and commit. The workspace artifact containing both archives
must be available before publishing. The retention window is **three days**.
If an artifact expires or is missing, re-run all jobs of the full E2E workflow for
the same release commit, then retry Release. If a companion repository is stale,
correct its release branch and retry. Never move the public tag.

Release verifies the workspace and model checksums and publishes both archives
alongside the source archive and all three checksums. Confirm public downloads
and run the packaged launchers from an empty directory. Docker Compose builds
the services from the released sources on each host. The publishing job only
needs access to GitHub Actions artifacts and release contents.

## After publication

Merge the verified release branches to their respective default branches only
after the GitHub Release is public. Preserve the tagged commits in the history.
Run the separate default-branch audit from the **tagged checkout** after the
merges. It checks ancestry, public navigation, both profiles and the experiment
lock against the released distribution.

```bash
python3 scripts/release/organization.py --remote
```


- Check the release assets and perform a clean installation without local components.
- Open the [organization](https://github.com/open-rec) and its Chinese edition.
  Follow the checkout, release and validation links in each.
- Announce upgrade paths and known limitations. Keep the previous distribution
  available for rollback. Development branches can advance to a new `-dev`
  version while public quick starts continue to reference the stable release.
