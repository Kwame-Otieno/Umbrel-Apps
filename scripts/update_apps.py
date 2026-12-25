#!/usr/bin/env python3
"""Update registered Umbrel apps to newer upstream releases."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from functools import cmp_to_key
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
API_ROOT = "https://api.github.com"
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)


def parse_semver(value: str) -> tuple[tuple[int, int, int], tuple[str, ...]] | None:
    match = SEMVER.fullmatch(value)
    if not match:
        return None
    numbers = tuple(int(part) for part in match.group(1, 2, 3))
    prerelease = tuple(match.group(4).split(".")) if match.group(4) else ()
    return numbers, prerelease


def compare_semver(left: str, right: str) -> int:
    parsed_left = parse_semver(left)
    parsed_right = parse_semver(right)
    if parsed_left is None or parsed_right is None:
        raise ValueError(f"Cannot compare non-semver versions: {left!r}, {right!r}")

    left_numbers, left_pre = parsed_left
    right_numbers, right_pre = parsed_right
    if left_numbers != right_numbers:
        return 1 if left_numbers > right_numbers else -1
    if not left_pre or not right_pre:
        if len(left_pre) == len(right_pre):
            return 0
        return -1 if left_pre else 1

    for left_part, right_part in zip(left_pre, right_pre):
        if left_part == right_part:
            continue
        left_numeric = left_part.isdigit()
        right_numeric = right_part.isdigit()
        if left_numeric and right_numeric:
            return 1 if int(left_part) > int(right_part) else -1
        if left_numeric != right_numeric:
            return -1 if left_numeric else 1
        return 1 if left_part > right_part else -1
    if len(left_pre) == len(right_pre):
        return 0
    return 1 if len(left_pre) > len(right_pre) else -1


def version_from_tag(tag: str, pattern: str) -> str | None:
    match = re.fullmatch(pattern, tag)
    if match is None:
        return None
    version = match.groupdict().get("version")
    if version is None:
        version = match.group(1) if match.groups() else tag.removeprefix("v")
    version = version.removeprefix("v")
    return version if parse_semver(version) is not None else None


def github_json(url: str, token: str | None, allow_404: bool = False) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "bumblebeex-app-updater",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if allow_404 and error.code == 404:
            return None
        raise RuntimeError(f"GitHub API request failed with HTTP {error.code}: {url}") from None


def resolve_upstream(
    app: dict[str, Any], token: str | None
) -> tuple[str, str, bool]:
    owner, repo = app["upstream"].split("/", maxsplit=1)
    pattern = app["version_pattern"]
    base_url = f"{API_ROOT}/repos/{owner}/{repo}"

    release = github_json(f"{base_url}/releases/latest", token, allow_404=True)
    if release is not None:
        tag = release["tag_name"]
        version = version_from_tag(tag, pattern)
        if version is None:
            raise RuntimeError(
                f"{app['id']}: release tag {tag!r} does not match "
                "its version_pattern or SemVer."
            )
        return tag, version, False

    tags = github_json(f"{base_url}/tags?per_page=100", token)
    versions = [
        (tag["name"], version)
        for tag in tags
        if (version := version_from_tag(tag["name"], pattern)) is not None
    ]
    if versions:
        tag, version = max(versions, key=cmp_to_key(lambda a, b: compare_semver(a[1], b[1])))
        return tag, version, False

    repository = github_json(base_url, token)
    branch = urllib.parse.quote(repository["default_branch"], safe="")
    commit = github_json(f"{base_url}/branches/{branch}", token)["commit"]["sha"]
    return commit, f"0.0.0-sha.{commit[:12]}", True


def read_manifest_version(path: Path) -> str:
    match = re.search(r"(?m)^version:\s*[\"']?([^\"'\s]+)", path.read_text())
    if match is None:
        raise RuntimeError(f"Could not read version from {path.relative_to(ROOT)}")
    return match.group(1)


def repo_path(value: str) -> Path:
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError(f"Configured path escapes repository: {value}")
    return path


def replace_service_image(text: str, service: str, image: str) -> str:
    lines = text.splitlines(keepends=True)
    services_indent = None
    services_index = None
    for index, line in enumerate(lines):
        match = re.match(r"^( *)services:\s*(?:#.*)?(?:\r?\n)?$", line)
        if match:
            services_indent = len(match.group(1))
            services_index = index
            break
    if services_index is None or services_indent is None:
        raise RuntimeError("Compose file has no services mapping.")

    service_indent = services_indent + 2
    start = None
    service_pattern = re.compile(
        "^" + (" " * service_indent) + re.escape(service) + r":\s*(?:#.*)?(?:\r?\n)?$"
    )
    for index in range(services_index + 1, len(lines)):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent <= services_indent:
            break
        if service_pattern.match(line):
            start = index
            break
    if start is None:
        raise RuntimeError(f"Compose service {service!r} was not found.")

    image_indent = service_indent + 2
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent <= service_indent:
            break
        if indent != image_indent:
            continue
        match = re.match(r"^( *)image:\s*(.*?)(\r?\n)?$", line)
        if match:
            ending = match.group(3) or ""
            value = match.group(2)
            comment = ""
            comment_match = re.search(r"\s+#.*$", value)
            if comment_match:
                comment = comment_match.group(0)
            lines[index] = f"{match.group(1)}image: {image}{comment}{ending}"
            return "".join(lines)
    raise RuntimeError(f"Image entry for Compose service {service!r} was not found.")


def replace_manifest_scalar(text: str, key: str, value: str) -> str:
    lines = text.splitlines(keepends=True)
    starts = [
        index
        for index, line in enumerate(lines)
        if re.match(rf"^{re.escape(key)}:\s*", line)
    ]
    if len(starts) != 1:
        raise RuntimeError(f"Expected exactly one top-level {key!r} field.")
    start = starts[0]
    end = start + 1
    while end < len(lines):
        if re.match(r"^[A-Za-z_][A-Za-z0-9_-]*:\s*", lines[end]):
            break
        end += 1
    newline = "\r\n" if lines[start].endswith("\r\n") else "\n"
    lines[start:end] = [f"{key}: {json.dumps(value)}{newline}"]
    return "".join(lines)


def image_available(image: str) -> bool:
    result = subprocess.run(
        ["docker", "buildx", "imagetools", "inspect", image],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


def format_image(template: str, version: str, ref: str, owner: str) -> str:
    try:
        return template.format(version=version, tag=ref, owner=owner)
    except KeyError as error:
        raise ValueError(f"Unsupported image template field: {error.args[0]}") from None


def build_image(
    app: dict[str, Any], ref: str, version: str, image: str, owner: str
) -> None:
    build = app.get("build")
    if not build:
        raise RuntimeError(
            f"{app['id']}: no upstream image is available and no build config is set."
        )
    platforms = build.get("platforms", [])
    if not platforms:
        raise RuntimeError(f"{app['id']}: build config must specify platforms.")

    upstream = app["upstream"]
    with tempfile.TemporaryDirectory(prefix="umbrel-app-source-") as temporary:
        source = Path(temporary) / "source"
        source.mkdir()
        url = f"https://github.com/{upstream}.git"
        subprocess.run(["git", "init", str(source)], check=True)
        subprocess.run(["git", "-C", str(source), "remote", "add", "origin", url], check=True)
        subprocess.run(
            ["git", "-C", str(source), "fetch", "--depth=1", "origin", ref],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(source), "checkout", "--detach", "FETCH_HEAD"],
            check=True,
        )

        context = (source / build.get("context", ".")).resolve()
        dockerfile = (source / build.get("dockerfile", "Dockerfile")).resolve()
        if not context.is_relative_to(source) or not dockerfile.is_relative_to(source):
            raise ValueError(f"{app['id']}: build paths must stay inside the source checkout.")
        if not context.is_dir() or not dockerfile.is_file():
            raise RuntimeError(f"{app['id']}: configured build context or Dockerfile is missing.")

        command = [
            "docker",
            "buildx",
            "build",
            "--platform",
            ",".join(platforms),
            "--file",
            str(dockerfile),
            "--tag",
            image,
        ]
        if app.get("publish_latest", False):
            latest_image = format_image(
                app["publish_image"].rsplit(":", maxsplit=1)[0] + ":latest",
                version,
                ref,
                owner,
            )
            command.extend(["--tag", latest_image])
        command.extend(["--push", str(context)])
        subprocess.run(command, check=True)


def process_app(app: dict[str, Any], token: str | None, image_owner: str) -> bool:
    manifest_path = repo_path(app["manifest"])
    compose_path = repo_path(app["compose"])
    ref, version, from_sha = resolve_upstream(app, token)
    current = read_manifest_version(manifest_path)

    if from_sha:
        if version == current:
            print(f"{app['id']}: already at upstream SHA {version}; no update.")
            return False
    elif compare_semver(version, current) <= 0:
        print(f"{app['id']}: {current} is current (upstream {version}); no update.")
        return False

    upstream_template = app.get("upstream_image")
    upstream_image = (
        format_image(upstream_template, version, ref, image_owner)
        if upstream_template
        else None
    )
    if upstream_image and image_available(upstream_image):
        image = upstream_image
        print(f"{app['id']}: using upstream image {image}.")
    else:
        image = format_image(app["publish_image"], version, ref, image_owner)
        print(f"{app['id']}: building and publishing {image}.")
        build_image(app, ref, version, image, image_owner)

    compose = replace_service_image(
        compose_path.read_text(), app["service"], image
    )
    manifest = manifest_path.read_text()
    manifest = replace_manifest_scalar(manifest, "version", version)
    manifest = replace_manifest_scalar(
        manifest, "releaseNotes", f"Updated from {app['upstream']} ref {ref}."
    )
    compose_path.write_text(compose)
    manifest_path.write_text(manifest)
    print(f"{app['id']}: updated {current} -> {version}.")
    return True


def main() -> int:
    registry_path = ROOT / "apps.json"
    registry = json.loads(registry_path.read_text())
    apps = registry.get("apps")
    if not isinstance(apps, list) or not apps:
        raise RuntimeError("apps.json must contain a non-empty 'apps' list.")
    ids = [app["id"] for app in apps]
    if len(ids) != len(set(ids)):
        raise RuntimeError("apps.json contains duplicate app IDs.")

    token = os.environ.get("GITHUB_TOKEN")
    image_owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "kwame-otieno").lower()
    for app in apps:
        process_app(app, token, image_owner)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        raise SystemExit(f"app update failed: {error}") from error
