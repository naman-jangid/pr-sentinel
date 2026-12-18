import { useSyncExternalStore } from "react";
import type { AIMode } from "@/types/api";

const KEY = "prs:ai-mode";
const EVENT = "prs:ai-mode-change";
const MODES: readonly AIMode[] = ["auto", "always", "never"];

export function isAIMode(value: unknown): value is AIMode {
  return typeof value === "string" && (MODES as readonly string[]).includes(value);
}

/**
 * In-memory choice, used when browser storage is unavailable (blocked, private mode, quota).
 * It takes precedence over storage so the switch and the submit paths always agree.
 */
let fallback: AIMode | null = null;

/** The AI mode chosen on this browser; "auto" when nothing was chosen. */
export function readAIMode(): AIMode {
  if (fallback !== null) return fallback;
  try {
    const value = window.localStorage.getItem(KEY);
    return isAIMode(value) ? value : "auto";
  } catch {
    return "auto";
  }
}

/** Remembers the choice (so a page reload keeps it) and notifies every subscriber. */
export function writeAIMode(mode: AIMode): void {
  try {
    window.localStorage.setItem(KEY, mode);
    fallback = null;
  } catch {
    // Storage unavailable: keep the choice in memory until the page reloads.
    fallback = mode;
  }
  window.dispatchEvent(new Event(EVENT));
}

/** Test helper: forget the in-memory choice. */
export function resetAIModeForTests(): void {
  fallback = null;
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function snapshot(): AIMode {
  return readAIMode();
}

/** Shared AI-mode state for the submit form and the demo cards. */
export function useAIMode(): AIMode {
  return useSyncExternalStore(subscribe, snapshot, () => "auto");
}
