import { describe, expect, it } from "vitest";
import {
  changedLines,
  DEFAULT_CHARS_PER_SECOND,
  estimateDubSeconds,
  jobTitle,
  lineFit,
  speakingRate,
  currentStepIndex,
  estimateRemaining,
  formatClock,
  formatDuration,
  languageCode,
  pipelineSteps,
  speakerName,
  speechProgress,
} from "./pipeline";

describe("pipeline steps", () => {
  it("labels steps in the job's target language", () => {
    const labels = pipelineSteps({ target_language: "Hindi" }).map((s) => s.label);
    expect(labels).toContain("Translating into Hindi");
    expect(labels).toContain("Speaking in Hindi");
  });

  it("adds the lip-sync step only when enabled", () => {
    expect(pipelineSteps({ enable_visual_lipsync: true }).at(-1).id).toBe("lipsync");
    expect(pipelineSteps({}).some((s) => s.id === "lipsync")).toBe(false);
  });

  it("finds the active step from the stage text", () => {
    const job = { status: "running", stage: "Generating Telugu speech (3/8)" };
    expect(pipelineSteps(job)[currentStepIndex(job)].id).toBe("speak");
    const tamil = { status: "running", stage: "Generating Tamil speech (1/2)", target_language: "Tamil" };
    expect(pipelineSteps(tamil)[currentStepIndex(tamil)].id).toBe("speak");
  });

  it("shows a short step list while regenerating", () => {
    const job = { status: "running", stage: "Regenerating speech (1/2)" };
    const steps = pipelineSteps(job);
    expect(steps.map((s) => s.id)).toEqual(["speak", "finish"]);
    expect(steps[currentStepIndex(job)].id).toBe("speak");
  });

  it("treats completed jobs as past the last step", () => {
    const job = { status: "completed", stage: "Completed" };
    expect(currentStepIndex(job)).toBe(pipelineSteps(job).length);
  });

  it("estimates time left only while voicing", () => {
    expect(estimateRemaining({ status: "running", stage: "Extracting audio" })).toBeNull();
    const left = estimateRemaining({ status: "running", stage: "Generating Telugu speech (7/8)" });
    expect(left).toBeGreaterThan(0);
  });
});

describe("formatting", () => {
  it("formats durations and clocks", () => {
    expect(formatDuration(65)).toBe("1m 05s");
    expect(formatDuration(9)).toBe("9s");
    expect(formatClock(125.7)).toBe("2:05");
    expect(speechProgress("Generating Telugu speech (3/8)")).toEqual({ current: 3, total: 8 });
    expect(speakerName("speaker-2")).toBe("Speaker 2");
    expect(languageCode("Malayalam")).toBe("ml");
  });
});

describe("changedLines", () => {
  const segments = [
    { id: 0, translated_text: "ఒకటి", speaker_id: "speaker-1" },
    { id: 1, translated_text: "రెండు", speaker_id: "speaker-1" },
  ];

  it("returns only the fields that changed, trimmed", () => {
    const drafts = {
      0: { translated_text: "ఒకటి", speaker_id: "speaker-1" },
      1: { translated_text: " కొత్త ", speaker_id: "speaker-2" },
    };
    expect(changedLines(segments, drafts)).toEqual([{ id: 1, translated_text: "కొత్త", speaker_id: "speaker-2" }]);
  });

  it("ignores whitespace-only differences", () => {
    const drafts = { 0: { translated_text: "ఒకటి  ", speaker_id: "speaker-1" } };
    expect(changedLines(segments, drafts)).toEqual([]);
  });
});

describe("line fit", () => {
  it("uses the job's own speaking rate once enough lines are voiced", () => {
    const voiced = [10, 20, 30].map((n, id) => ({ id, translated_text: "x".repeat(n), output_duration: n / 10 }));
    expect(speakingRate(voiced)).toBe(10);
    expect(speakingRate(voiced.slice(0, 2))).toBe(DEFAULT_CHARS_PER_SECOND);
  });

  it("flags a line that will not fit its slot", () => {
    const slot = { slot_duration: 2 };
    expect(lineFit("x".repeat(30), slot, 10).tooLong).toBe(true); // 3 s for 2 s
    expect(lineFit("x".repeat(22), slot, 10).tooLong).toBe(false); // within tolerance
  });
});

describe("tab title and estimates", () => {
  it("shows progress while running and the result when done", () => {
    expect(jobTitle({ status: "running", progress: 41.6, stage: "Translating" })).toMatch(/^42% · Translating/);
    expect(jobTitle({ status: "completed", target_language: "Tamil" })).toMatch(/Tamil video ready/);
    expect(jobTitle(null)).toBe("Telugu Dub Studio");
  });

  it("estimates longer for longer videos and lip-sync", () => {
    expect(estimateDubSeconds(60)).toBeGreaterThan(estimateDubSeconds(30));
    expect(estimateDubSeconds(30, true)).toBeGreaterThan(estimateDubSeconds(30));
    expect(estimateDubSeconds(NaN)).toBeNull();
  });
});
