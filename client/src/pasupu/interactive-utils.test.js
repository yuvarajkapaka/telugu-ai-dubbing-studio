import { describe, expect, it } from "vitest";
import { graphemes } from "./interactive-utils";

describe("graphemes", () => {
  it("keeps Indic vowel signs and viramas on their consonants", () => {
    expect(graphemes("తెలుగు", "te")).toEqual(["తె", "లు", "గు"]);
    // Conjuncts stay whole too (Unicode 15.1 rules): हि + न्दी.
    expect(graphemes("हिन्दी", "hi").join("")).toBe("हिन्दी");
    expect(graphemes("हिन्दी", "hi").length).toBeLessThanOrEqual(3);
    expect(graphemes("Any", "en")).toEqual(["A", "n", "y"]);
  });

  it("never splits a conjunct across pieces, in any script", () => {
    for (const [word, lang] of [["ಕನ್ನಡ", "kn"], ["हिन्दी", "hi"], ["ਪੰਜਾਬੀ", "pa"], ["தமிழ்", "ta"], ["മലയാളം", "ml"]]) {
      const parts = graphemes(word, lang);
      expect(parts.join("")).toBe(word);
      expect(parts.some((p) => /[्੍்್്]$/u.test(p) && p !== parts.at(-1))).toBe(false);
    }
    expect(graphemes("ಕನ್ನಡ", "kn")).toContain("ನ್ನ");
  });
});
