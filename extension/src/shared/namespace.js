// Single global namespace shared by every extension script (content, popup, service worker).
// Classic scripts are used because MV3 content scripts cannot be ES modules.
globalThis.RepoGuide = globalThis.RepoGuide || {};
