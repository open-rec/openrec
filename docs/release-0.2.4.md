# OpenRec v0.2.4 highlights

[OpenRec](../README.md)

Use **Airflow 自动化** in the Cluster console to configure daily recall,
inspect dependencies, run a workflow and follow its logs in one place.
The console and DAGs share a [workflow catalog](../deploy/cluster/airflow/README.md#workflow-catalog).
Both startup scripts check for occupied ports before preparing models.

The [benchmark](../benchmark/README.md#module-layout) and
[evaluation](../evaluation/README.md#module-layout) guides map the new Python
package layout. Existing shell commands still work. See the [validation guide](validation.md) for the versions used in performance and quality studies.

Startup builds missing sample artifacts locally. You can also install the
[verified CPU bundle](../model) from the [v0.2.4 release](https://github.com/open-rec/openrec/releases/tag/v0.2.4).
Read the [upgrade and rollback guide](https://github.com/open-rec/openrec/blob/v0.2.4/RELEASE_NOTES.md#upgrade-and-rollback)
before migrating an existing deployment.

[Release notes](https://github.com/open-rec/openrec/blob/v0.2.4/RELEASE_NOTES.md) · [Component revisions](https://github.com/open-rec/openrec/blob/v0.2.4/release/COMPONENTS.md) · [Validation](https://github.com/open-rec/openrec/blob/v0.2.4/release/VALIDATION.md) · [Changelog](https://github.com/open-rec/openrec/blob/v0.2.4/CHANGELOG.md) · [Releases](https://github.com/open-rec/openrec/releases)
