import { useEffect, useState } from "react";
import { AlertTriangle, BookOpen, Check, KeyRound, LoaderCircle, Mic, Pause, Play, Plus, Trash2 } from "lucide-react";
import { apiFetch, getApiKey, mediaUrl, setApiKey } from "../lib/api";
import { languageCode } from "../lib/pipeline";
import { ArtGlossary, ArtVoices, EmptyState, PageHeader } from "../pasupu/graphics";

function Section({ title, hint, icon: Icon, children, action }) {
  return (
    <section className="pp-card space-y-4 p-5 sm:p-6">
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-night text-pasupu">
            <Icon size={17} />
          </span>
          <div>
            <h2 className="text-base font-bold">{title}</h2>
            <p className="pp-hint">{hint}</p>
          </div>
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

function ServerAccess({ onChanged }) {
  const [value, setValue] = useState(getApiKey);
  const [saved, setSaved] = useState(false);
  function save(event) {
    event.preventDefault();
    setApiKey(value.trim());
    setSaved(true);
    onChanged?.();
    setTimeout(() => setSaved(false), 1500);
  }
  return (
    <Section title="Server access" hint="Only needed when the server was started with API_KEYS set." icon={KeyRound}>
      <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row">
        <input
          type="password"
          autoComplete="off"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="API key"
          className="pp-field flex-1"
          aria-label="API key"
        />
        <button type="submit" className="pp-btn pp-btn-night">
          {saved ? <Check size={15} /> : null}
          {saved ? "Saved" : "Save key"}
        </button>
      </form>
      <p className="pp-hint">The key is kept in this browser only.</p>
    </Section>
  );
}

function GlossaryEditor({ languages }) {
  const [entries, setEntries] = useState(null);
  const [status, setStatus] = useState({ saving: false, error: "", saved: false });

  useEffect(() => {
    apiFetch("/api/glossary")
      .then((data) => setEntries(data.entries))
      .catch((err) => {
        setEntries([]);
        setStatus((s) => ({ ...s, error: err.message }));
      });
  }, []);

  function update(index, patch) {
    setEntries((current) => current.map((entry, i) => (i === index ? { ...entry, ...patch } : entry)));
    setStatus((s) => ({ ...s, saved: false }));
  }

  async function save() {
    setStatus({ saving: true, error: "", saved: false });
    try {
      const cleaned = entries.filter((entry) => entry.source.trim() || entry.target.trim());
      const data = await apiFetch("/api/glossary", { method: "PUT", json: { entries: cleaned } });
      setEntries(data.entries);
      setStatus({ saving: false, error: "", saved: true });
    } catch (err) {
      setStatus({ saving: false, error: err.message, saved: false });
    }
  }

  return (
    <Section
      title="Glossary"
      hint="Names and terms the translator must always spell your way, e.g. a brand in Telugu script. Applies to new translations and shortened lines."
      icon={BookOpen}
      action={
        <button
          type="button"
          onClick={() => setEntries((current) => [...(current || []), { source: "", target: "", language: "Telugu" }])}
          className="pp-btn pp-btn-secondary pp-btn-sm shrink-0"
        >
          <Plus size={14} />
          Add term
        </button>
      }
    >
      {entries === null ? (
        <p className="flex items-center gap-2 text-sm text-ink-muted">
          <LoaderCircle size={15} className="animate-spin" /> Loading glossary
        </p>
      ) : entries.length === 0 ? (
        <EmptyState
          className="rounded-xl bg-sunken/60 py-8"
          art={<ArtGlossary />}
          title="No terms yet"
          body="Add brand, product and people names whose spelling matters."
        />
      ) : (
        <ul className="space-y-2">
          {entries.map((entry, index) => (
            <li key={index} className="grid grid-cols-[1fr_auto] gap-2 rounded-xl bg-sunken p-2 sm:grid-cols-[1fr_1fr_9rem_auto]">
              <input
                value={entry.source}
                onChange={(event) => update(index, { source: event.target.value })}
                placeholder="As said in the video (Gekko Dub)"
                maxLength={120}
                className="pp-field col-span-2 min-h-9 py-1.5 sm:col-span-1"
                aria-label="Source term"
              />
              <input
                lang={languageCode(entry.language)}
                value={entry.target}
                onChange={(event) => update(index, { target: event.target.value })}
                placeholder="Spelling to use (గెక్కో డబ్)"
                maxLength={120}
                className="pp-field col-span-2 min-h-9 py-1.5 sm:col-span-1"
                aria-label="Spelling to use"
              />
              <select
                value={entry.language}
                onChange={(event) => update(index, { language: event.target.value })}
                className="pp-field min-h-9 py-1.5"
                aria-label="Language"
              >
                {languages.map((language) => (
                  <option key={language}>{language}</option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => setEntries((current) => current.filter((_, i) => i !== index))}
                className="rounded-md p-2 text-ink-muted hover:bg-line hover:text-kumkum"
                aria-label={`Remove ${entry.source || "term"}`}
              >
                <Trash2 size={15} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {status.error && (
        <p role="alert" className="flex items-start gap-2 text-sm text-kumkum">
          <AlertTriangle size={15} className="mt-0.5 shrink-0" /> {status.error}
        </p>
      )}
      {entries !== null && (
        <button type="button" onClick={save} disabled={status.saving} className="pp-btn pp-btn-night">
          {status.saving ? <LoaderCircle size={15} className="animate-spin" /> : status.saved ? <Check size={15} /> : null}
          {status.saved ? "Glossary saved" : "Save glossary"}
        </button>
      )}
    </Section>
  );
}

function SavedVoices({ voices, onChanged }) {
  const [playing, setPlaying] = useState(null);
  const [error, setError] = useState("");
  const [audio] = useState(() => (typeof Audio === "undefined" ? null : new Audio()));

  function toggle(voice) {
    if (!audio) return;
    if (playing === voice.voice_id) {
      audio.pause();
      setPlaying(null);
      return;
    }
    audio.src = mediaUrl(`/api/voices/${voice.voice_id}/audio`);
    audio.onended = () => setPlaying(null);
    audio.play().then(() => setPlaying(voice.voice_id)).catch(() => setPlaying(null));
  }

  async function remove(voice) {
    if (!window.confirm(`Delete the saved voice "${voice.name}"?`)) return;
    try {
      setError("");
      await apiFetch(`/api/voices/${voice.voice_id}`, { method: "DELETE" });
      onChanged();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Section
      title="Saved voices"
      hint="Voices kept from finished videos. Pick one for a speaker while reviewing a script, e.g. the same narrator across episodes."
      icon={Mic}
    >
      {voices.length === 0 ? (
        <EmptyState
          className="rounded-xl bg-sunken/60 py-8"
          art={<ArtVoices />}
          title="No saved voices yet"
          body="Open a finished video and use the bookmark next to a speaker."
        />
      ) : (
        <ul className="space-y-2">
          {voices.map((voice) => (
            <li key={voice.voice_id} className="flex items-center gap-3 rounded-xl bg-sunken px-3 py-2.5">
              <button
                type="button"
                onClick={() => toggle(voice)}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-night text-pasupu"
                aria-label={`Play ${voice.name}`}
              >
                {playing === voice.voice_id ? <Pause size={14} /> : <Play size={14} />}
              </button>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold">{voice.name}</p>
                <p className="pp-hint truncate">
                  <span className="pp-num">{voice.duration_seconds}s</span> · “{voice.transcript}”
                </p>
              </div>
              <button
                type="button"
                onClick={() => remove(voice)}
                className="rounded-md p-1.5 text-ink-muted hover:bg-line hover:text-kumkum"
                aria-label={`Delete ${voice.name}`}
              >
                <Trash2 size={15} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="text-sm text-kumkum">
          {error}
        </p>
      )}
    </Section>
  );
}

export default function LibraryPanel({ languages, voices, onVoicesChanged, onAccessChanged }) {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        eyebrow="Reusable"
        title="Library"
        description="Name spellings, saved voices and access that carry across every video."
        glyph="గ్ర"
      />
      <GlossaryEditor languages={languages} />
      <SavedVoices voices={voices} onChanged={onVoicesChanged} />
      <ServerAccess onChanged={onAccessChanged} />
    </div>
  );
}
