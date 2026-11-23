/**
 * The loudness (0-1) of whatever line is playing right now, shared without
 * React re-renders: the background waves read it every frame, the playing
 * button subscribes to it. 0 when nothing plays.
 */
let level = 0;
const listeners = new Set();

export function getVoiceLevel() {
  return level;
}

export function setVoiceLevel(value) {
  level = value;
  listeners.forEach((listener) => listener(value));
}

export function subscribeVoiceLevel(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
