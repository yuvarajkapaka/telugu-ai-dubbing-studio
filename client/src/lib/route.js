/**
 * Address-bar routes kept in the hash, so the back button and bookmarks work
 * without a router library and without any server rewrite rules.
 *
 *   #/studio            #/history         #/transcript      #/library
 *   #/job/<id>          a job in the studio (shareable link)
 */

export const TABS = ["studio", "history", "editor", "library"];
const SLUGS = { editor: "transcript" };
const FROM_SLUG = Object.fromEntries(Object.entries(SLUGS).map(([tab, slug]) => [slug, tab]));

export function parseRoute(hash = "") {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "job" && parts[1]) return { tab: "studio", jobId: parts[1] };
  const tab = FROM_SLUG[parts[0]] || parts[0];
  return { tab: TABS.includes(tab) ? tab : "studio", jobId: null };
}

export function formatRoute({ tab = "studio", jobId = null } = {}) {
  if (tab === "studio" && jobId) return `#/job/${encodeURIComponent(jobId)}`;
  return `#/${SLUGS[tab] || tab}`;
}
