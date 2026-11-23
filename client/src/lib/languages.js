/** Each supported target language written in its own script (hero headline). */
export const NATIVE_NAMES = {
  Telugu: "తెలుగు",
  Hindi: "हिन्दी",
  Tamil: "தமிழ்",
  Kannada: "ಕನ್ನಡ",
  Malayalam: "മലയാളം",
  Marathi: "मराठी",
  Bengali: "বাংলা",
  Gujarati: "ગુજરાતી",
  Odia: "ଓଡ଼ିଆ",
  Punjabi: "ਪੰਜਾਬੀ",
  Assamese: "অসমীয়া",
};

export function nativeName(language) {
  return NATIVE_NAMES[language] || language || NATIVE_NAMES.Telugu;
}
