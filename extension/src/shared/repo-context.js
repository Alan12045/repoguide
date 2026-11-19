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

  return { fromPath, current };
})();
