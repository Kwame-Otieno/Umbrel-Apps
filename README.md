# Bumblebeex Community App Store

Add this repository to umbrelOS from **App Store → ⋯ → Community App Stores**:

`https://github.com/Kwame-Otieno/Umbrel-Apps`

This store currently includes [Anchor](https://github.com/ZhFahim/anchor), an
offline-first, self-hosted note-taking app. Its updater checks for new upstream
releases daily and can also be run manually from the repository's Actions tab.
It uses Anchor's public GHCR image when the matching upstream tag is available;
otherwise, it builds the upstream Dockerfile and publishes the image to this
repository owner's GHCR.

## Connect the Anchor mobile app

In the Anchor mobile app, use `http://<umbrel-ip>:3001` as the server URL
(for example, `http://192.168.100.65:3001`). This direct LAN port bypasses
Umbrel's web authentication proxy; Anchor's own sign-in still applies. Keep
this port on a trusted network and do not expose it directly to the internet.

## Adding another app

1. Create a folder whose name starts with the store ID, `bumblebeex-`.
2. Add `umbrel-app.yml` with the same prefixed `id` and the app's Umbrel
   metadata.
3. Add `docker-compose.yml` with the app's services, storage, and Umbrel
   `app_proxy` configuration as required.
4. Add an updater job or entry to `.github/workflows/update-apps.yml` for that
   app's upstream repository, version detection, and image handling.

If the updater builds an image from source, set its GHCR package visibility to
**Public** so umbrelOS can pull it without authentication. The currently used
upstream Anchor package is already public.
