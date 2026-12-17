"""Opt-in runtime assembly for the existing locked source-deployment dispatcher.

Modules and the assembly template are installed by the administrator. Never run
a command, use a build instruction, or select an image supplied by a package.
"""
import base64
import hashlib
import os
import re
import shutil
import stat

REPO = "/repos/stagnantwater657/ekiden-database"
ASSEMBLY = """ARG NODE_IMAGE
FROM ${NODE_IMAGE}
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0 NODE_OPTIONS=--max-old-space-size=256
COPY --chown=1001:1001 payload/ ./
USER 1001:1001
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=6 CMD node -e "fetch('http://127.0.0.1:3000/api/health').then(async r=>{const b=await r.json();if(!r.ok||b.status!=='ok'||b.service!=='ekiden-database')process.exit(1)}).catch(()=>process.exit(1))"
CMD ["node", "server.js"]
"""


def require(ok):
    if not ok:
        raise ValueError("runtime release verification failed")


def contents(get, sha, path):
    item = get(f"{REPO}/contents/{path}?ref={sha}")
    require(item["type"] == "file" and item["path"] == path and item["encoding"] == "base64")
    data = base64.b64decode(item["content"].replace("\n", ""), validate=True)
    require(0 < len(data) == item["size"] <= 1024 * 1024)
    require(hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == item["sha"])
    return data


def identity(release):
    # Ignore download counters, signed URLs and other volatile GitHub fields.
    def item(a):
        return None if a is None else (a["id"], a["digest"], a["size_in_bytes"], a["name"])
    return (release["run_id"], release["attempt"], release["base"], release["target"],
            item(release["full"]), item(release["delta"]))


class Release:
    def __init__(self, artifact, delta, get, token, sha, node, trusted, validate_lock):
        require(token and re.fullmatch("[0-9a-f]{40}", sha))
        self.artifact, self.delta, self.token = artifact, delta, token
        require(contents(get, sha, "Dockerfile") == trusted)
        validate_lock(contents(get, sha, "package-lock.json"))
        self.args = (sha, get, node.split("@sha256:")[1], hashlib.sha256(trusted).hexdigest())
        self.selection = artifact.select_release(*self.args)

    def recheck(self):
        require(identity(self.artifact.select_release(*self.args)) == identity(self.selection))

    def fingerprint(self, path):
        return self.delta.digest(self.delta.scan(path))

    def prepare(self, state, directory):
        # This is a disposable cache, never the live container or the rollback image.
        # All callers hold the same deployment lock. Only rotate a verified cache.
        self.cache = state / "runtime-cache-v1"
        self.directory = directory
        self.prior = None
        cache = self.cache
        if os.path.lexists(cache):
            info = cache.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                    and not info.st_mode & 0o077)
            require({p.name for p in cache.iterdir()} == {"tree", "digest"})
            marker = cache / "digest"
            require(stat.S_ISREG(marker.lstat().st_mode) and marker.stat().st_size == 64)
            self.prior = marker.read_text(encoding="ascii")
            require(self.prior == self.fingerprint(cache / "tree"))

        release = self.selection
        context = directory / "assembly"
        context.mkdir()
        (context / "Dockerfile").write_text(ASSEMBLY, encoding="ascii")
        self.payload = context / "payload"
        if self.prior == release["target"]:
            mode, size = "cache", 0
            shutil.copytree(cache / "tree", self.payload)
        else:
            if release["delta"] and self.prior and self.prior == release["base"]:
                artifact, baseline = release["delta"], cache / "tree"
            else:
                # First installation or a skipped release. Never fall back from a bad delta.
                artifact, baseline = release["full"], directory / "empty"
                baseline.mkdir()
            archive = directory / "runtime.tgz"
            mode = "delta" if artifact is release["delta"] else "full"
            size = artifact["size_in_bytes"]
            self.artifact.download(artifact, self.token, archive)
            self.delta.restore(baseline, archive, self.payload, release["target"])
        require(self.fingerprint(self.payload) == release["target"])
        for name in ("server.js", "package.json", ".next/BUILD_ID"):
            require((self.payload / name).is_file())
        print(f"EKIDEN runtime source={mode} bytes={size}", flush=True)
        return context

    def remember(self):
        # The next run can reuse the latest verified build even after a build-only run.
        target = self.selection["target"]
        require(self.fingerprint(self.payload) == target)
        if self.prior == target:
            return
        new = self.directory / "verified"
        new.mkdir(mode=0o700)
        self.payload.rename(new / "tree")
        (new / "digest").write_text(target, encoding="ascii")
        if self.prior:
            self.cache.rename(self.directory / "retired-cache")
        new.rename(self.cache)
