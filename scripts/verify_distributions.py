"""Validate the archives that a caller will upload to PyPI."""
import argparse
import os
import tarfile
import zipfile
from email.parser import BytesParser
from importlib import import_module
from pathlib import Path, PurePosixPath

from packaging.utils import canonicalize_name, parse_sdist_filename, parse_wheel_filename
from packaging.version import Version


def read_distribution(path, excluded):
    wheel = path.suffix == ".whl"
    parse_name = parse_wheel_filename if wheel else parse_sdist_filename
    filename_name, filename_version, *_ = parse_name(path.name)
    archive = zipfile.ZipFile(path) if wheel else tarfile.open(path, "r:gz")
    with archive:
        entries = archive.namelist() if wheel else archive.getnames()
        metadata_paths = []
        for entry in entries:
            parts = PurePosixPath(entry).parts
            if not wheel:
                if parts[:1] != (path.name[:-7],):
                    raise ValueError(f"{path.name}: unexpected sdist root in {entry}")
                parts = parts[1:]
            if parts and parts[0] in excluded:
                raise ValueError(f"{path.name}: excluded top-level path {entry}")
            if wheel:
                if len(parts) == 2 and parts[0].endswith(".dist-info") and parts[1] == "METADATA":
                    metadata_paths.append(entry)
            elif parts == ("PKG-INFO",):
                metadata_paths.append(entry)
        if len(metadata_paths) != 1:
            raise ValueError(f"{path.name}: expected one distribution metadata file")
        if wheel:
            data = archive.read(metadata_paths[0])
        else:
            stream = archive.extractfile(metadata_paths[0])
            if stream is None:
                raise ValueError(f"{path.name}: missing PKG-INFO contents")
            with stream:
                data = stream.read()
    metadata = BytesParser().parsebytes(data, headersonly=True)
    name, version = metadata.get("Name"), metadata.get("Version")
    if not name or not version:
        raise ValueError(f"{path.name}: missing Name or Version")
    identity = canonicalize_name(name), Version(version)
    if identity != (filename_name, filename_version):
        raise ValueError(f"{path.name}: filename and metadata disagree")
    return identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument("--exclude-dirs", default=os.getenv("EXCLUDE_DIRS", "logs"))
    parser.add_argument("--tag", default=os.getenv("RELEASE_TAG", ""))
    parser.add_argument("--package", default=os.getenv("PACKAGE_NAME", ""))
    args = parser.parse_args()
    wheels = sorted(args.dist.glob("*.whl"))
    sdists = sorted(args.dist.glob("*.tar.gz"))
    if not wheels or not sdists:
        parser.error("expected at least one wheel and one .tar.gz sdist")
    excluded = {item.strip().strip("/") for item in args.exclude_dirs.split(",") if item.strip()}
    identities = {read_distribution(path, excluded) for path in [*wheels, *sdists]}
    if len(identities) != 1:
        parser.error("the distributions disagree on package name or version")
    name, version = identities.pop()
    if args.tag:
        if Version(args.tag) != version:
            parser.error(f"release tag {args.tag} differs from distribution version {version}")
        if args.package:
            source_version = getattr(import_module(args.package), "__version__", None)
            if source_version is None or Version(str(source_version)) != version:
                parser.error(f"{args.package}.__version__ differs from {version}")
    print(f"Verified {name} {version}: {len(wheels)} wheel(s), {len(sdists)} sdist(s).")


if __name__ == "__main__":
    main()
