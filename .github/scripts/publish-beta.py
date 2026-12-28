"""Package and publish one macOS beta, keeping the Sparkle feed last."""

import argparse
import base64
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


SOURCE = "whizzkid1452/Ayotbi-v3"
DESTINATION = "whizzkid1452/ayotbi-downloads"
FEED_PATH = "macos/beta/appcast.xml"
FEED_URL = f"https://raw.githubusercontent.com/{DESTINATION}/main/{FEED_PATH}"
PUBLIC_KEY = "SxyXC6hq8UFQ6e4lcDA4PjuLxZMau8VC2SUZPmFVzvQ="
SPARKLE = "http://www.andymatuschak.org/xml-namespaces/sparkle"
TOOL_SHA256 = "1a856d2a9edb8e628de88121d7be04cf0e2167f8641650b78fca00b14244cf27"
TOOL_URL = "https://github.com/sparkle-project/Sparkle/releases/download/2.10.1/Sparkle-2.10.1.tar.xz"
SOURCE_MARKER = re.compile(r"<!-- Ayotbi source: ([0-9a-f]{40}) -->")
KST = timezone(timedelta(hours=9))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(args, **options):
    return subprocess.run(args, check=True, **options)


def release_write_window_open(now=None):
    local = (now or datetime.now(timezone.utc)).astimezone(KST)
    # Leave five minutes before the 02:00 deadline for in-flight writes.
    return local.hour >= 22 or local.hour == 0 or (local.hour == 1 and local.minute < 55)


def require_release_write_window():
    require(release_write_window_open(),
            "Release writes are allowed only from 22:00 to 01:55 KST (exclusive end)")


def run_release_write(args, **options):
    require_release_write_window()
    return run(args, timeout=300, **options)


def github_json(*args):
    return json.loads(run(["gh", "api", *args], capture_output=True).stdout)


def version_key(version):
    require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), f"Invalid version: {version}")
    return tuple(map(int, version.split(".")))


def version_field(name):
    return f"{{{SPARKLE}}}{name}"


def get_feed():
    file = github_json(f"repos/{DESTINATION}/contents/{FEED_PATH}?ref=main")
    feed = ET.ElementTree(ET.fromstring(base64.b64decode(file["content"])))
    channel = feed.getroot().find("channel")
    require(channel is not None, "Sparkle feed is missing a channel")
    items = channel.findall("item")
    versions = [item.findtext(version_field("version"), "") for item in items]
    require(versions and len(set(versions)) == len(versions), "Invalid or duplicate feed versions")
    return file["sha"], feed, channel, max(versions, key=version_key)


def get_release(version):
    result = subprocess.run(
        ["gh", "release", "view", f"v{version}", "--repo", DESTINATION,
         "--json", "isDraft,isPrerelease,body,assets"], capture_output=True, text=True,
    )
    if result.returncode == 0:
        return json.loads(result.stdout)
    require("release not found" in result.stderr.lower(), result.stderr.strip())
    return None


def plan(verify_only, source_dir):
    _, _, _, current = get_feed()
    if verify_only:
        result = {"mode": "verify", "version": current, "source_sha": ""}
    else:
        require(source_dir is not None, "An Ayotbi source checkout is required")
        commit = run(["git", "-C", source_dir, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        require(re.fullmatch(r"[0-9a-f]{40}", commit), "Invalid source commit")
        source = (source_dir / "CMakeLists.txt").read_bytes()
        match = re.search(rb"^project\(Ayotbi VERSION ([0-9]+\.[0-9]+\.[0-9]+)\b",
                          source, re.MULTILINE)
        require(match is not None, "Could not identify the Ayotbi version")
        version = match.group(1).decode("ascii")
        result = {"mode": "skip", "version": version, "source_sha": commit}
        if version_key(version) > version_key(current):
            release = get_release(version)
            result["mode"] = "build"
            if release:
                source_marker = SOURCE_MARKER.search(release["body"])
                require(release["isPrerelease"] and source_marker,
                        "The pending version already has a release outside this workflow")
                if release["isDraft"]:
                    names = {asset["name"] for asset in release["assets"]}
                    expected = {f"Ayotbi-{version}-macos-arm64.dmg", "SHA256SUMS.txt"}
                    if names == expected:
                        result.update(mode="staged", source_sha=source_marker.group(1))
                    else:
                        result["source_sha"] = source_marker.group(1)
                else:
                    result.update(mode="resume", source_sha=source_marker.group(1))

    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        for name, value in result.items():
            output.write(f"{name}={value}\n")
    print(f"Sparkle beta {result['version']}: {result['mode']}")


def stage(version, source_sha, folder):
    require_release_write_window()
    release = get_release(version)
    marker = f"<!-- Ayotbi source: {source_sha} -->"
    tag = f"v{version}"
    package = folder / f"Ayotbi-{version}-macos-arm64.dmg"
    manifest = folder / "SHA256SUMS.txt"
    if release:
        require(release["isDraft"] and release["isPrerelease"] and marker in release["body"],
                "Existing release does not match this build's draft")
        names = {asset["name"] for asset in release["assets"]}
        if package.name in names:
            require(names <= {package.name, manifest.name}, "Unexpected assets in the draft")
            if manifest.name not in names:
                with tempfile.TemporaryDirectory(prefix="ayotbi-beta-draft-") as directory:
                    run(["gh", "release", "download", tag, "--repo", DESTINATION,
                         "--dir", directory, "--pattern", package.name])
                    existing_digest = digest(Path(directory) / package.name)
                    manifest.write_text(f"{existing_digest}  {package.name}\n", encoding="utf-8")
                    run_release_write(["gh", "release", "upload", tag, "--repo", DESTINATION, manifest])
            return
        require(not names, "The draft contains an unexpected file without a DMG")
    else:
        notes = (
            f"Ayotbi {tag}은 Apple Silicon과 macOS 14 이상을 지원하는 베타입니다.\n\n"
            "Sparkle을 사용하는 기존 설치본은 업데이트를 받을 수 있습니다. 첫 설치에는 DMG를 사용하세요. "
            "Apple 공증 전 배포본입니다.\n\n"
            f"{marker}"
        )
        run_release_write(["gh", "release", "create", tag, "--repo", DESTINATION, "--target", "main",
             "--draft", "--prerelease", "--title", f"Ayotbi {tag} macOS 베타", "--notes", notes])

    run_release_write(["gh", "release", "upload", tag, "--repo", DESTINATION, package])
    run_release_write(["gh", "release", "upload", tag, "--repo", DESTINATION, manifest])


def download(url, path):
    run(["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "2",
         "--max-time", "180", "--output", path, url])


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_package(version, archive, folder):
    mount = folder / "mounted"
    mount.mkdir()
    run(["hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, archive],
        stdout=subprocess.DEVNULL)
    try:
        bundle = mount / "Ayotbi.app"
        run(["codesign", "--verify", "--deep", "--strict", bundle])
        with (bundle / "Contents/Info.plist").open("rb") as stream:
            info = plistlib.load(stream)
        require(info["CFBundleIdentifier"] == "com.ayotbi.desktop" and
                info["CFBundleVersion"] == info["CFBundleShortVersionString"] == version and
                info["SUFeedURL"] == FEED_URL and info["SUPublicEDKey"] == PUBLIC_KEY and
                info.get("SUEnableAutomaticChecks") is True and info.get("SUAutomaticallyUpdate") is True and
                info.get("SUVerifyUpdateBeforeExtraction") is True and
                info.get("LSMinimumSystemVersion") == "14.0", "Unexpected Sparkle bundle configuration")
        architecture = run(["lipo", "-archs", bundle / "Contents/MacOS/Ayotbi"],
                           capture_output=True, text=True).stdout.strip()
        require(architecture == "arm64", "The beta requires an Apple Silicon binary")
    finally:
        run(["hdiutil", "detach", mount], stdout=subprocess.DEVNULL)


def sign_archive(folder, archive, key):
    tool = folder / "sparkle.tar.xz"
    download(TOOL_URL, tool)
    require(digest(tool) == TOOL_SHA256, "Sparkle toolkit checksum mismatch")
    run(["tar", "-xJf", tool, "-C", folder, "./bin/sign_update"])
    return run([folder / "bin/sign_update", "--ed-key-file", "-", "-p", archive],
               input=key, capture_output=True, text=True).stdout.strip()


def verify_signature(archive, signature):
    require(len(base64.b64decode(signature, validate=True)) == 64, "Invalid EdDSA signature length")
    run(["swift", "-e", """
import CryptoKit
import Foundation
let arguments = CommandLine.arguments
let key = try Curve25519.Signing.PublicKey(rawRepresentation: Data(base64Encoded: arguments[1])!)
let archive = try Data(contentsOf: URL(fileURLWithPath: arguments[3]), options: .mappedIfSafe)
guard key.isValidSignature(Data(base64Encoded: arguments[2])!, for: archive) else { exit(1) }
""", PUBLIC_KEY, signature, archive])


def insert_update(channel, version, url, size, signature):
    item = ET.Element("item")
    for field, value in (
        ("title", version), ("pubDate", format_datetime(datetime.now(timezone.utc))),
        (version_field("version"), version), (version_field("shortVersionString"), version),
        (version_field("minimumSystemVersion"), "14.0"), (version_field("hardwareRequirements"), "arm64"),
    ):
        ET.SubElement(item, field).text = value
    ET.SubElement(item, "enclosure", {"url": url, "length": str(size),
                  "type": "application/octet-stream", version_field("edSignature"): signature})
    channel.insert(1, item)


def publish(mode, version, source_sha):
    if mode != "verify":
        require_release_write_window()
    key = os.environ.pop("SPARKLE_EDDSA_KEY", "")
    require(key.strip(), "The macOS beta environment is missing its Sparkle signing key")
    tag = f"v{version}"
    release = get_release(version)
    require(release and release["isPrerelease"], "Expected a macOS beta release")
    if mode != "verify":
        require(f"<!-- Ayotbi source: {source_sha} -->" in release["body"], "Release source does not match")
    require(release["isDraft"] == (mode in {"build", "staged"}), "Release publication state changed")
    feed_sha, feed, channel, latest = get_feed()
    archive_name = f"Ayotbi-{version}-macos-arm64.dmg"
    download_url = f"https://github.com/{DESTINATION}/releases/download/{tag}/{archive_name}"

    with tempfile.TemporaryDirectory(prefix="ayotbi-beta-") as directory:
        folder = Path(directory)
        run(["gh", "release", "download", tag, "--repo", DESTINATION, "--dir", folder,
             "--pattern", archive_name, "--pattern", "SHA256SUMS.txt"])
        archive = folder / archive_name
        manifest = (folder / "SHA256SUMS.txt").read_text(encoding="utf-8").split()
        require(manifest == [digest(archive), archive_name], "Release DMG checksum mismatch")
        inspect_package(version, archive, folder)
        signature = sign_archive(folder, archive, key)
        verify_signature(archive, signature)

        if mode == "verify":
            item = next(item for item in channel.findall("item") if item.findtext(version_field("version")) == version)
            enclosure = item.find("enclosure")
            require(version == latest and enclosure is not None and enclosure.get("url") == download_url and
                    enclosure.get("length") == str(archive.stat().st_size), "Published feed entry does not match the DMG")
            verify_signature(archive, enclosure.attrib[version_field("edSignature")])
            print(f"Published {tag} and the Actions signing key were verified.")
            return

        require(version_key(version) > version_key(latest), "The feed is already at this version or newer")
        if release["isDraft"]:
            run_release_write(["gh", "release", "edit", tag, "--repo", DESTINATION, "--draft=false", "--prerelease"])
        public_archive = folder / f"public-{archive_name}"
        download(download_url, public_archive)
        require(digest(public_archive) == manifest[0], "Public download does not match the tested DMG")
        insert_update(channel, version, download_url, archive.stat().st_size, signature)
        ET.register_namespace("sparkle", SPARKLE)
        ET.indent(feed, space="    ")
        payload = json.dumps({"message": f"chore(release): 어엿비 {version} 자동 업데이트 게시",
                              "branch": "main", "sha": feed_sha,
                              "content": base64.b64encode(ET.tostring(feed.getroot(), encoding="utf-8", xml_declaration=True)).decode()})
        run_release_write(["gh", "api", "--method", "PUT", f"repos/{DESTINATION}/contents/{FEED_PATH}",
             "--input", "-", "--jq", ".commit.html_url"], input=payload, text=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("check-window")
    plans = actions.add_parser("plan")
    plans.add_argument("--verify-only", action="store_true")
    plans.add_argument("--source-dir", type=Path)
    staging = actions.add_parser("stage")
    staging.add_argument("version")
    staging.add_argument("source_sha")
    staging.add_argument("folder", type=Path)
    publisher = actions.add_parser("publish")
    publisher.add_argument("mode", choices=("build", "staged", "resume", "verify"))
    publisher.add_argument("version")
    publisher.add_argument("source_sha")
    arguments = cli.parse_args()

    if arguments.action == "check-window":
        require_release_write_window()
        return

    if arguments.action == "plan":
        plan(arguments.verify_only, arguments.source_dir)
        return

    version_key(arguments.version)
    if arguments.action == "stage":
        stage(arguments.version, arguments.source_sha, arguments.folder)
    else:
        publish(arguments.mode, arguments.version, arguments.source_sha)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
