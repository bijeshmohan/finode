// A short buzz where the phone's browser can give one (Android Chrome; iOS Safari has none), when something is saved
// (2026-12-12). Nothing for people who ask for less motion.
export function hapticSuccess(): void {
  if (typeof navigator === "undefined" || typeof navigator.vibrate !== "function") return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  navigator.vibrate(12);
}
