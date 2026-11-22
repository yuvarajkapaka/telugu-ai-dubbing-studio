import { expect, test } from "@playwright/test";

// The whole studio flow against a fake API: upload, review the script, edit a line,
// approve, then the finished screen with the transcript and subtitles.
const API = "http://api.test";
// SHOTS=dir saves a screenshot of each screen, for checking layout by eye.
const shot = (page, testInfo, name) =>
  process.env.SHOTS ? page.screenshot({ path: `${process.env.SHOTS}/${testInfo.project.name}-${name}.png`, fullPage: true }) : null;

function makeJob(overrides = {}) {
  return {
    job_id: "job-1",
    status: "queued",
    stage: "Queued",
    progress: 0,
    source_language: "en",
    target_language: "Telugu",
    segments: [],
    error: null,
    warnings: [],
    diarization_used: true,
    speaker_registry: [],
    download_url: null,
    metrics: {},
    enable_visual_lipsync: false,
    require_review: true,
    voice_overrides: {},
    queue_position: 0,
    version: 1,
    video_name: "clip.mp4",
    subtitles_url: null,
    ...overrides,
  };
}

const segments = [
  { id: 0, start: 0, end: 2, slot_duration: 2.4, original_text: "Hello there.", translated_text: "హలో.", speaker_id: "speaker-1" },
  { id: 1, start: 3, end: 5, slot_duration: 2.2, original_text: "Watch this.", translated_text: "ఇది చూడండి.", speaker_id: "speaker-2" },
];
const registry = [
  { speaker_id: "speaker-1", segment_count: 1, reference_transcript: "hello", reference_quality: "good" },
  { speaker_id: "speaker-2", segment_count: 1, reference_transcript: "watch", reference_quality: "good" },
];

async function mockApi(page, { maxUploadBytes = 500 * 1024 * 1024 } = {}) {
  const state = { job: makeJob(), patches: [], approved: false };
  const json = (route, body, status = 200) =>
    route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

  await page.route(`${API}/**`, async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === "/api/health") return json(route, { status: "healthy", checks: {} });
    if (path === "/api/languages") return json(route, { target_languages: ["Telugu", "Hindi", "Tamil"], max_upload_bytes: maxUploadBytes });
    if (path === "/api/voices") return json(route, []);
    if (path === "/api/dubbing/jobs" && method === "POST") {
      state.job = makeJob();
      return json(route, state.job, 202);
    }
    if (path === "/api/dubbing/jobs/job-1/events") {
      // Analysis finishes and the job waits for review; after approval it completes.
      state.job = state.approved
        ? makeJob({
            status: "completed", stage: "Completed", progress: 100, version: 9,
            segments: state.job.segments.map((s) => ({ ...s, output_duration: 1.8 })),
            speaker_registry: registry, download_url: "/api/dubbing/jobs/job-1/download?v=9",
            subtitles_url: "/api/dubbing/jobs/job-1/subtitles", metrics: { total_processing_time_seconds: 42 },
          })
        : makeJob({ status: "awaiting_review", stage: "Waiting for script review", progress: 50, segments, speaker_registry: registry, version: 5 });
      return route.fulfill({
        status: 200,
        contentType: "text/event-stream",
        body: `data: ${JSON.stringify(state.job)}\n\n`,
      });
    }
    if (path === "/api/dubbing/jobs/job-1/segments" && method === "PATCH") {
      const body = request.postDataJSON();
      state.patches.push(body);
      const edits = Object.fromEntries(body.segments.map((e) => [e.id, e]));
      state.job = {
        ...state.job,
        segments: state.job.segments.map((s) => (edits[s.id] ? { ...s, ...edits[s.id], edited: true } : s)),
      };
      return json(route, state.job);
    }
    if (path === "/api/dubbing/jobs/job-1/approve") {
      state.approved = true;
      state.job = { ...state.job, status: "queued", stage: "Queued for voice generation" };
      return json(route, state.job, 202);
    }
    if (path === "/api/dubbing/jobs/job-1") return json(route, state.job);
    return route.fulfill({ status: 404, body: "" });
  });
  return state;
}

test("upload, review and edit the script, approve, see the result", async ({ page }, testInfo) => {
  const state = await mockApi(page);
  await page.goto("/", { waitUntil: "domcontentloaded" });

  await expect(page.getByRole("heading", { level: 1 })).toContainText("Any video");
  await expect(page.getByRole("status")).toHaveAttribute("title", /Online/);

  await page.locator('input[type="file"]').first().setInputFiles({
    name: "clip.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from("not really a video"),
  });
  await page.getByLabel("Dub into").selectOption("Telugu");
  const review = page.getByRole("switch", { name: /review the script first/i });
  if ((await review.getAttribute("aria-checked")) !== "true") await review.click();
  await shot(page, testInfo, "1-upload");
  await page.getByRole("button", { name: "Dub into Telugu" }).click();

  // Review screen: nothing voiced yet, lines are editable.
  await expect(page.getByRole("heading", { name: "Check the Telugu script" })).toBeVisible();
  await expect(page).toHaveURL(/#\/job\/job-1$/);
  await expect(page).toHaveTitle(/Script ready to check/);
  const line = page.getByLabel("Telugu line at 0:03");
  await expect(line).toHaveValue("ఇది చూడండి.");

  // A line far longer than its 2.2 s slot is flagged; Undo restores it.
  await line.fill("ఇది చాలా పొడవైన వాక్యం, ఇది ఖచ్చితంగా ఈ చిన్న సమయంలో సరిపోదు, అందుకే హెచ్చరిక కనిపించాలి.");
  await expect(page.getByText("1 probably too long")).toBeVisible();
  await page.getByRole("button", { name: "Undo changes" }).click();
  await expect(line).toHaveValue("ఇది చూడండి.");
  await expect(page.getByText("probably too long")).toHaveCount(0);

  await line.fill("ఇప్పుడు చూడండి.");
  await expect(page.getByText("1 changed")).toBeVisible();
  await shot(page, testInfo, "2-review");

  await page.getByRole("button", { name: "Generate voices" }).click();
  await expect(page.getByRole("heading", { name: "Your Telugu video is ready" })).toBeVisible();
  expect(state.patches).toEqual([{ segments: [{ id: 1, translated_text: "ఇప్పుడు చూడండి." }] }]);

  // Finished: transcript shows the edit, subtitles are offered, lines are editable.
  await expect(page.getByText("ఇప్పుడు చూడండి.").first()).toBeVisible();
  await page.getByRole("button", { name: "Subtitles" }).click();
  await expect(page.getByRole("menuitem", { name: "Telugu · SRT" })).toHaveAttribute("href", /format=srt&track=dubbed/);
  await expect(page.getByRole("button", { name: "Edit line" }).first()).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Edit line" }).first().click();
  await expect(page.getByText(/s slot/).first()).toBeVisible();
  await shot(page, testInfo, "3-result-editing");
  await expect(page).toHaveTitle(/Telugu video ready/);

  // Tabs are links, and Back returns to where you were.
  await page.getByRole("link", { name: "History" }).click();
  await expect(page).toHaveURL(/#\/history$/);
  await page.goBack();
  await expect(page).toHaveURL(/#\/job\/job-1$/);
  await expect(page.getByRole("heading", { name: "Your Telugu video is ready" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Any video");
});

test("rejects a video over the server's size limit before uploading", async ({ page }) => {
  await mockApi(page, { maxUploadBytes: 10 });
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.getByText(/up to 0 MB/)).toBeVisible();
  await page.locator('input[type="file"]').first().setInputFiles({
    name: "big.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.alloc(64),
  });
  await expect(page.getByRole("alert")).toContainText("the limit is");
  await expect(page.getByRole("button", { name: "Dub into Telugu" })).toBeDisabled();
});

test("shows an offline message when the server is down", async ({ page }) => {
  await page.route(`${API}/**`, (route) => route.abort());
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("status")).toHaveAttribute("title", /offline/i);
});
