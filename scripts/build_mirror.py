#!/usr/bin/env python3
"""Build the permanent github.io mirror of roninsec.org.

The live site is GitHub Pages with the custom domain roninsec.org (CNAME).
While a custom domain is set, GitHub sends the github.io address of this repo
to the domain, so if the domain ever lapses both addresses stop working.

The mirror is a second Pages site with no custom domain. Its own repo runs
mirror/sync.yml, which checks out this repo and runs this script:

    python3 scripts/build_mirror.py OUT_DIR --base https://r0n1n9.github.io/

What it does to the copy (the source tree is never changed):
  * leaves out CNAME, the git and CI folders, the README, docs/, scripts/ and
    the Cloudflare config
  * rewrites https://roninsec.org/ links to the mirror's base URL, so the
    canonical link, share card and image URLs point at the mirror
  * when the base has a path (a project site such as /roninsec-mirror/),
    prefixes the site's root-relative links ("/", "/cti/") with that path
  * swaps the footer's permanent-address line for one that says this is the
    mirror and links back to roninsec.org

Standard library only.
"""

import argparse
import os
import re
import shutil
import sys
from urllib.parse import urlparse

DOMAIN = "roninsec.org"
SKIP_TOP = {".git", ".github", "CNAME", "README.md", "docs", "scripts", "mirror", "_mirror",
            "wrangler.jsonc", ".assetsignore", "_headers", ".wrangler"}
TEXT_EXT = {".html", ".js", ".css", ".json", ".xml", ".txt", ".webmanifest", ".svg"}
NOTE_RE = re.compile(r"<!--mirror-note-->.*?<!--/mirror-note-->", re.S)


def mirror_note(base):
    host = urlparse(base).netloc + urlparse(base).path.rstrip("/")
    return (
        '<!--mirror-note--><p class="mono mirror-note">'
        f'Permanent mirror at {host}. Main site: '
        f'<a href="https://{DOMAIN}/">{DOMAIN}</a></p><!--/mirror-note-->'
    )


def rewrite(text, base, prefix):
    # Absolute links to the domain (with or without www) -> the mirror base.
    text = re.sub(r"https?://(?:www\.)?" + re.escape(DOMAIN) + r"/", base, text)
    text = re.sub(r"https?://(?:www\.)?" + re.escape(DOMAIN) + r"(?=[\"'\s<)])", base.rstrip("/"), text)
    if prefix:
        # Root-relative links in attributes and in JS strings: "/x" or '/x',
        # but not protocol-relative "//host".
        text = re.sub(r"""(href=|src=|action=|href:\s*|=\s*)(["'])/(?!/)""",
                      lambda m: m.group(1) + m.group(2) + prefix + "/", text)
    return text


def build(src, out, base):
    if not base.endswith("/"):
        base += "/"
    if urlparse(base).scheme != "https":
        sys.exit("--base must be an https:// URL")
    prefix = urlparse(base).path.rstrip("/")  # "" for a user site

    src = os.path.abspath(src)
    out = os.path.abspath(out)
    inside = out == src or out.startswith(src + os.sep)
    if inside and os.path.relpath(out, src).split(os.sep)[0] != "_mirror":
        sys.exit("OUT_DIR must be outside the site, or under _mirror/")
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)

    notes = 0
    for name in sorted(os.listdir(src)):
        if name in SKIP_TOP:
            continue
        s = os.path.join(src, name)
        d = os.path.join(out, name)
        if os.path.isdir(s):
            shutil.copytree(s, d, ignore=shutil.ignore_patterns(".git"))
        else:
            shutil.copy2(s, d)

    for root, _dirs, files in os.walk(out):
        for f in files:
            p = os.path.join(root, f)
            if os.path.splitext(f)[1].lower() not in TEXT_EXT:
                continue
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
            new = rewrite(text, base, prefix)
            new, n = NOTE_RE.subn(lambda _m: mirror_note(base), new)
            notes += n
            if new != text:
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(new)

    if not os.path.exists(os.path.join(out, "index.html")):
        sys.exit("no index.html in the build")
    if os.path.exists(os.path.join(out, "CNAME")):
        sys.exit("CNAME leaked into the build")
    # GitHub Pages: serve files as they are, no Jekyll.
    open(os.path.join(out, ".nojekyll"), "w").close()
    return notes


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", help="output folder (replaced)")
    ap.add_argument("--base", default="https://r0n1n9.github.io/",
                    help="the mirror's public URL (default: %(default)s)")
    ap.add_argument("--src", default=os.path.join(os.path.dirname(__file__), ".."),
                    help="site source (default: this repo)")
    a = ap.parse_args()
    notes = build(a.src, a.out, a.base)
    print(f"mirror built in {a.out} for {a.base} ({notes} footer note(s) swapped)")


if __name__ == "__main__":
    main()
