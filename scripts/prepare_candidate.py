"""Stage an unsigned local candidate. Never publish or claim reviewed provenance."""

from email.parser import BytesParser
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib
from uuid import uuid4
import zipfile

from packaging.utils import canonicalize_name
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    project_version = project["version"]
    subprocess.run([sys.executable, "-I", "-m", "build", "--sdist", "--wheel", "--no-isolation"],
                   cwd=ROOT, check=True)
    destination = ROOT / "dist" / "candidate" / project_version
    wheelhouse = destination / "wheelhouse"
    wheelhouse.mkdir(parents=True, exist_ok=True)
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    expected = {canonicalize_name(name): version for name, version in
                re.findall(r"(?m)^([a-zA-Z0-9_-]+)==([^\s\\;]+)", lock)}
    components = []
    inventory = []
    actual = {}
    dependency_edges = []
    for wheel in sorted((ROOT / "dist" / "wheelhouse").glob("*.whl")):
        with zipfile.ZipFile(wheel) as archive:
            metadata_path = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
            metadata = BytesParser().parsebytes(archive.read(metadata_path))
            name, version = metadata["Name"], metadata["Version"]
            normalized = canonicalize_name(name)
            if normalized not in expected or expected[normalized] != version or normalized in actual:
                raise RuntimeError("Unexpected or duplicate wheel in staging wheelhouse")
            # Every downloaded wheel must be among the original lock's accepted hashes.
            sha = digest(wheel)
            block = re.search(rf"(?ms)^{re.escape(normalized)}==[^\n]+.*?(?=^[a-zA-Z0-9_-]+==|\Z)", lock)
            if not block or f"sha256:{sha}" not in block.group():
                raise RuntimeError("Wheel hash is absent from dependency lock")
            actual[normalized] = version
            licenses = [n for n in archive.namelist() if any(part in n.casefold()
                        for part in ("license", "copying", "notice")) and not n.endswith("/")]
            component = {"type": "library", "name": name, "version": version,
                "bom-ref": f"pkg:pypi/{normalized}@{version}",
                "purl": f"pkg:pypi/{normalized}@{version}",
                "hashes": [{"alg": "SHA-256", "content": sha}]}
            expression = metadata.get("License-Expression")
            if expression:
                component["licenses"] = [{"expression": expression}]
            components.append(component)
            children = []
            for raw in metadata.get_all("Requires-Dist", []):
                requirement = Requirement(raw)
                child = canonicalize_name(requirement.name)
                if child in expected and (not requirement.marker or requirement.marker.evaluate({"extra": ""})):
                    children.append(f"pkg:pypi/{child}@{expected[child]}")
            dependency_edges.append({"ref": component["bom-ref"], "dependsOn": sorted(set(children))})
            inventory.append({"name": name, "version": version, "wheel": wheel.name,
                "sha256": sha, "license_expression": expression,
                "license_metadata": metadata.get("License"), "notice_files": licenses,
                "project_urls": metadata.get_all("Project-URL", [])})
            shutil.copy2(wheel, wheelhouse / wheel.name)
    if actual != expected:
        raise RuntimeError("Download all locked runtime wheels before staging")
    project_wheel = ROOT / "dist" / f"secure_obs_mcp-{project_version}-py3-none-any.whl"
    shutil.copy2(project_wheel, wheelhouse / project_wheel.name)
    shutil.copy2(ROOT / "dist" / f"secure_obs_mcp-{project_version}.tar.gz", destination)
    shutil.copy2(ROOT / "requirements.lock", destination)
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", destination)
    project_requirement = f"\nsecure-obs-mcp=={project_version} --hash=sha256:{digest(project_wheel)}\n"
    (destination / "install.lock").write_text(lock + project_requirement, encoding="utf-8")
    (destination / "dependency-inventory.json").write_text(json.dumps(inventory, indent=2), encoding="utf-8")
    project_ref = f"pkg:pypi/secure-obs-mcp@{project_version}"
    direct = [canonicalize_name(Requirement(raw).name) for raw in project["dependencies"]
              if not Requirement(raw).marker or Requirement(raw).marker.evaluate()]
    bom = {"bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
        "serialNumber": f"urn:uuid:{uuid4()}",
        "metadata": {"component": {"type": "application", "name": "secure-obs-mcp",
                                     "version": project_version, "bom-ref": project_ref}},
        "components": components,
        "dependencies": [{"ref": project_ref,
                          "dependsOn": [f"pkg:pypi/{name}@{expected[name]}" for name in direct]},
                         *dependency_edges]}
    (destination / "sbom.cdx.json").write_text(json.dumps(bom, indent=2), encoding="utf-8")
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                               text=True, capture_output=True).stdout.strip()
    provenance = {"status": "UNSIGNED_LOCAL_BUILD_NOT_RELEASE_PROVENANCE",
        "base_revision": revision, "reviewed_commit": None, "dirty_worktree": True,
        "python": sys.version.split()[0], "live_acceptance": "NOT_RUN",
        "release_permitted": False}
    (destination / "local-build.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
    files = [p for p in destination.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"]
    (destination / "SHA256SUMS.txt").write_text("".join(
        f"{digest(p)}  {p.relative_to(destination).as_posix()}\n" for p in sorted(files)), encoding="utf-8")
    print(f"Staged {len(components)} runtime wheels plus project; release remains blocked.")


if __name__ == "__main__":
    main()
