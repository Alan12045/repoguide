// Works out which repository the current GitHub page belongs to.
RepoGuide.repoContext = (() => {
  const reserved = new Set(RepoGuide.config.github.reservedOwners);

  function fromPath(pathname) {
    const parts = pathname.split("/").filter(Boolean);
    if (parts.length < 2) return null;
    const [owner, name] = parts;
    if (reserved.has(owner.toLowerCase())) return null;
    return { owner, name, full: `${owner}/${name}` };
  }

  const current = () => fromPath(globalThis.location.pathname);

  // Extracts { kind, path } from a GitHub blob/tree href on this repo page, or null when the
  // link points elsewhere. Branches containing slashes are handled when the branch is known.
  function pathFromHref(href, repo, branch) {
    if (!repo) return null;
    let url;
    try {
      url = new URL(href);
    } catch {
      return null;
    }
    const parts = url.pathname.split("/").filter(Boolean);
    if (parts.length < 4 || `${parts[0]}/${parts[1]}`.toLowerCase() !== repo.full.toLowerCase()) return null;
    const marker = parts[2];
    if (marker !== "blob" && marker !== "tree") return null;
    const rest = parts.slice(3).join("/");
    let path = parts.slice(4).join("/"); // default: first segment after blob/tree is the ref
    if (branch && (rest === branch || rest.startsWith(`${branch}/`))) {
      path = rest.slice(branch.length + 1);
    }
    path = decodeURIComponent(path);
    if (!path) return null;
    return { kind: marker === "blob" ? "file" : "folder", path };
  }

  return { fromPath, current, pathFromHref };
})();
