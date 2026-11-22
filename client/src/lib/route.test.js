import { describe, expect, it } from "vitest";
import { formatRoute, parseRoute } from "./route";

describe("hash routes", () => {
  it("round-trips tabs and job links", () => {
    for (const route of [{ tab: "history", jobId: null }, { tab: "editor", jobId: null }, { tab: "studio", jobId: "abc123" }]) {
      expect(parseRoute(formatRoute(route))).toEqual(route);
    }
    expect(formatRoute({ tab: "editor" })).toBe("#/transcript");
  });

  it("falls back to the studio for unknown or empty hashes", () => {
    expect(parseRoute("")).toEqual({ tab: "studio", jobId: null });
    expect(parseRoute("#/nope")).toEqual({ tab: "studio", jobId: null });
  });
});
