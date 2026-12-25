# Generic upstream app updates

`.github/workflows/update-apps.yml` processes every app listed in `apps.json`.
It runs daily at 04:00 UTC and can be started manually with
`workflow_dispatch`. It runs the updater tests, checks registered upstreams,
builds only when a matching upstream image is unavailable, and commits changed
app manifests and Compose files to the default branch.

## Register another app

First create and review the app's Umbrel manifest and Compose file. Then add an
entry to `apps.json`, following the Anchor entry:

| Field | Purpose |
| --- | --- |
| `id` | App ID, prefixed with `bumblebeex-` |
| `upstream` | Public GitHub `owner/repository` |
| `manifest`, `compose` | Paths to the app's Umbrel files |
| `service` | Compose service whose image should be updated |
| `version_pattern` | Regex matching a SemVer tag; capture its normalized version in a named `version` group |
| `upstream_image` | Versioned upstream image template, or `null` if none is published |
| `publish_image` | Store-owned GHCR image template; supports `{owner}`, `{version}`, and `{tag}` |
| `publish_latest` | Whether a source build should also push a `latest` tag |
| `build` | Source context, Dockerfile, and supported platform list for fallback builds |

Image templates can use `{version}` (the SemVer value without a leading `v`)
or `{tag}` (the exact upstream Git ref). An app without a matching release or
SemVer tag falls back to a default-branch SHA version. Apps with a different
tag scheme need a compatible `version_pattern` that still extracts a SemVer
value; unsupported schemes should be handled explicitly rather than guessed.

Every app needs a valid `build` configuration as a fallback, even if it usually
uses an upstream image. The updater fails clearly if an upstream image is
missing and no build configuration is available. Only list architectures
supported by that app and its base images.

## What the workflow does

For each registry entry, the updater:

1. Reads the latest GitHub Release. If there is none, it selects the highest
   matching SemVer tag; if there are no matching tags, it uses the default
   branch SHA.
2. Compares the normalized version with `version:` in the app manifest and
   skips versions that are not newer. SHA fallback versions update only when
   the SHA changes.
3. Checks whether the exact configured upstream image tag is pullable. If so,
   it uses that image. Otherwise, it checks out the upstream ref, builds with
   Docker Buildx for the configured platforms, and pushes the version tag and
   optional `latest` tag to the store owner's GHCR namespace.
4. Updates the configured Compose service's `image`, plus manifest `version`
   and `releaseNotes`, while preserving other app settings.
5. Commits and pushes all updated app files to the default branch.

## Permissions and package visibility

The workflow currently declares `contents: write` to push manifest changes and
`packages: write` to publish fallback images. It authenticates to GHCR with
`GITHUB_TOKEN`; never print or commit credentials.

GHCR packages created by a workflow are not automatically public. Set each
store-owned package to **Public** so umbrelOS can pull without authentication.
The workflow verifies image availability before updating Compose, but package
visibility must be checked separately.

## Validation and deployment boundary

The workflow runs `python3 -m unittest discover -s tests` before updating apps.
For local changes, also validate modified YAML and run `git diff --check`.
After workflow changes reach the default branch, refresh/update the Community
App Store app in umbrelOS. This workflow updates the repository and publishes
images; it does not install or restart apps on an Umbrel device. Do not SSH
into or modify the Umbrel device as part of this process.
