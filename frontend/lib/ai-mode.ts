import { useSyncExternalStore } from "react";
import type { AIMode } from "@/types/api";

const KEY = "prs:ai-mode";
const EVENT = "prs:ai-mode-change";
const MODES: readonly AIMode[] = ["auto", "always", "never"];

export function isAIMode(value: unknown): value is AIMode {
  return typeof value === "string" && (MODES as readonly string[]).includes(value);
}

/** The AI mode chosen on this browser; "auto" when unset or storage is unavailable. */
export function readAIMode(): AIMode {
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
  } catch {
    // Storage unavailable: keep the choice in memory until the page reloads.
    fallback = mode;
  }
  window.dispatchEvent(new Event(EVENT));
}

let fallback: AIMode | null = null;

function subscribe(onChange: () => void): () => void {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function snapshot(): AIMode {
  return fallback ?? readAIMode();
}

/** Shared AI-mode state for the submit form and the demo cards. */
export function useAIMode(): AIMode {
  return useSyncExternalStore(subscribe, snapshot, () => "auto");
}
