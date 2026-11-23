// Read-only GitHub REST API access for repository metadata. Runs in the service worker.
// Unauthenticated for public repos; the user's token (popup) unlocks private repos.
RepoGuide.githubClient = (() => {
  const { api } = RepoGuide.config.github;

  const fill = (path, repo) =>
    path.replace("{owner}", encodeURIComponent(repo.owner)).replace("{name}", encodeURIComponent(repo.name));

  // Turn raw README markdown into a short plain-text excerpt: drop badge/image/HTML lines,
  // strip inline markdown, then cut at a word boundary.
  function excerpt(text) {
    if (!text) return null;
    const lines = text
      .replace(/\r/g, "")
      .split("\n")
      .map((line) => line.trim())
      .filter((line) => line && !line.startsWith("<") && !line.startsWith("[!") && !line.startsWith("![") && !line.startsWith("#"))
      .map((line) =>
        line
          .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
          .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1") // inline links keep their text
          .replace(/\[([^\]]*)\]/g, "$1") // shortcut reference links keep their text
          .replace(/[*_`]/g, "")
      )
      .filter(Boolean);
    const joined = lines.join(" ").replace(/\s{2,}/g, " ").trim();
    if (!joined) return null;
    if (joined.length <= api.readmeMaxChars) return joined;
    return `${joined.slice(0, api.readmeMaxChars).replace(/\s+\S*$/, "")}…`;
  }

  async function summary(repo, token) {
    const auth = token ? { Authorization: `Bearer ${token}` } : {};
    const metaP = RepoGuide.http.json(api.baseUrl, fill(api.repoPath, repo), { timeoutMs: api.timeoutMs, headers: auth });
    const readmeP = RepoGuide.http
      .text(api.baseUrl, fill(api.readmePath, repo), {
        timeoutMs: api.timeoutMs,
        headers: { Accept: api.readmeAccept, ...auth },
      })
      .catch(() => null); // a missing README never fails the summary
    const [meta, readme] = await Promise.all([metaP, readmeP]);
    return {
      fullName: meta.full_name,
      defaultBranch: meta.default_branch,
      description: meta.description,
      language: meta.language,
      stars: meta.stargazers_count,
      forks: meta.forks_count,
      openIssues: meta.open_issues_count,
      topics: (meta.topics || []).slice(0, api.topicsMax),
      license: meta.license && meta.license.spdx_id !== "NOASSERTION" ? meta.license.spdx_id : null,
      updatedAt: meta.pushed_at,
      readmeExcerpt: excerpt(readme),
    };
  }

  return { summary };
})();
