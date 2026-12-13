"""Prints the Homebrew formula for a dotkeep version that is on PyPI.

Resources come from the locked runtime dependencies. Homebrew's pydantic formula provides
pydantic and its own dependencies as a bottle, so those are left out and no Rust build is needed.
"""

import json
import subprocess
import sys
import time
import urllib.request

FROM_PYDANTIC = {
    "pydantic",
    "pydantic-core",
    "annotated-types",
    "typing-extensions",
    "typing-inspection",
}

FORMULA = """class Dotkeep < Formula
  include Language::Python::Virtualenv

  desc "Back up this machine's config to Git, and restore it on another machine"
  homepage "https://github.com/rdyv/dotkeep"
  url "{url}"
  sha256 "{sha256}"
  license "MIT"

  depends_on "chezmoi"
  depends_on "gitleaks"
  depends_on "pydantic"
  depends_on "python@3.14"

{resources}

  def install
    virtualenv_install_with_resources
  end

  test do
    assert_match "dotkeep #{{version}}", shell_output("#{{bin}}/dotkeep version")
  end
end
"""

RESOURCE = """  resource "{name}" do
    url "{url}"
    sha256 "{sha256}"
  end"""


def sdist(name: str, version: str) -> dict[str, str]:
    """The sdist's url and sha256. A new upload can take a minute to show in the JSON API."""
    for attempt in range(10):
        try:
            with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json") as response:
                files = json.load(response)["urls"]
            found = next(f for f in files if f["packagetype"] == "sdist")
            return {"url": found["url"], "sha256": found["digests"]["sha256"]}
        except Exception:
            if attempt == 9:
                raise
            time.sleep(30)
    raise AssertionError


def runtime_dependencies() -> list[tuple[str, str]]:
    exported = subprocess.run(
        ["uv", "export", "--no-dev", "--no-hashes", "--no-emit-project", "--quiet"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    found = []
    for line in exported.splitlines():
        if not line or line.startswith((" ", "#")) or "win32" in line:
            continue
        name, _, version = line.split(";")[0].strip().partition("==")
        if name not in FROM_PYDANTIC:
            found.append((name, version))
    return sorted(found)


def main() -> None:
    version = sys.argv[1]
    resources = [RESOURCE.format(name=n, **sdist(n, v)) for n, v in runtime_dependencies()]
    print(FORMULA.format(resources="\n\n".join(resources), **sdist("dotkeep", version)), end="")


main()
