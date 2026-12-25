# Agent instructions: add and deploy apps

Use these instructions for any upstream application added to the Bumblebeex
Umbrel Community App Store. Each app needs its own reviewed manifest, Compose
configuration, image source, and update automation; do not assume another
app's settings will work for it.

## Inspect the upstream project

Before editing, identify the upstream GitHub owner/repository and inspect its
README, release/tag history, Dockerfile, Compose files, and published container
images. Establish the app's container port, persistent data paths, required
environment, authentication model, supported CPU architectures, and license.

Do not blindly copy upstream Compose files: remove host-side `build:` directives,
`container_name`, and named volumes when adapting for Umbrel. Do not invent
credentials, environment values, ports, or data locations. Ask the user when an
essential deployment detail cannot be established safely.

## Add the Umbrel app

- Create a folder named `bumblebeex-<slug>` and set the matching
  `umbrel-app.yml` ID to `bumblebeex-<slug>`. Check that both are unique.
- Populate `manifestVersion`, name, tagline, description, developer, website,
  repository, support, category, release notes, version, port, path, and any
  required gallery/default credential fields. Use the upstream release version
  without a leading `v` when appropriate.
- In `docker-compose.yml`, use a versioned registry image; do not build on the
  Umbrel host. Map persistent data under `${APP_DATA_DIR}` and use
  `restart: unless-stopped` or `on-failure`.
- Use the Umbrel `app_proxy` pattern when appropriate. Set its `APP_HOST` to
  `<app-id>_<service-name>_1` and `APP_PORT` to the service's container port.
  Omit `container_name`. When a native client cannot use Umbrel's auth proxy,
  consider a separate direct LAN port only after checking availability; document
  that it bypasses Umbrel SSO and must not be exposed publicly.

## Select, build, and publish the image

1. Prefer an upstream prebuilt image if the exact release tag exists and is
   publicly pullable. Pin that image tag in Compose.
2. Otherwise, check out the upstream source at the selected release tag (or
   documented fallback ref) and build with Docker Buildx. Use `linux/amd64`
   and `linux/arm64` only when the app and its base images support both;
   otherwise build for a supported platform.
3. Publish the versioned image to the store owner's GHCR namespace
   (`ghcr.io/kwame-otieno/<app>`), and optionally publish `latest` as a
   convenience tag. Lowercase the GHCR owner/repository path.
4. Use GitHub Actions with `packages: write` and `GITHUB_TOKEN` where possible.
   Never print, paste into files, or commit credentials.
5. Make any store-owned GHCR package **Public** so umbrelOS can pull without
   authentication. `packages: write` does not change package visibility.
6. Update the app's Compose image, manifest `version`, and `releaseNotes`
   together. Keep app and image versions aligned.

## Keep updates app-specific

`.github/workflows/update-apps.yml` currently updates **Anchor only**. Adding
another app does not automatically enroll it. Add a job/registry entry and
version/image handling for that upstream, or refactor the workflow into a
generic updater before relying on automatic updates.

An updater should check the latest release, fall back to tags and then the
default-branch SHA if needed, compare versions, prefer an available upstream
image, and build/publish only when necessary. Give it `contents: write` if it
commits manifest changes and `packages: write` if it publishes GHCR images.
Commit and push to the default branch only when the user has authorized
publishing.

## Validate and hand off

- Validate every edited YAML file, inspect the final diff, and verify that
  referenced image tags and gallery URLs exist.
- Verify public images can be pulled without authentication. For built images,
  inspect the published manifest and supported platforms.
- Tell the user to refresh/update the Community App Store app in umbrelOS after
  the repository changes are pushed. Do not SSH into or modify the Umbrel
  device as part of this repository deployment.
