import { forwardRef, useEffect, useMemo, useState } from "react";

import { getCommandSuggestions } from "../api/services/commands";
import type { CommandSuggestionItem, ModuleDescriptor } from "../types/contracts";

interface CommandBarProps {
  modules: ModuleDescriptor[];
  onExecute: (cmd: string) => Promise<void> | void;
}

interface SuggestionOption {
  key: string;
  value: string;
  label: string;
  description?: string;
}

function dedupeRemoteSuggestions(items: CommandSuggestionItem[]): CommandSuggestionItem[] {
  const byModuleId = new Map<string, CommandSuggestionItem>();
  for (const item of items) {
    const current = byModuleId.get(item.module_id);
    if (!current) {
      byModuleId.set(item.module_id, item);
      continue;
    }
    const currentScore = [current.kind === "module" ? 0 : 1, -(current.confidence ?? 0)];
    const nextScore = [item.kind === "module" ? 0 : 1, -(item.confidence ?? 0)];
    const shouldReplace =
      nextScore[0] < currentScore[0] || (nextScore[0] === currentScore[0] && nextScore[1] < currentScore[1]);
    if (shouldReplace) {
      byModuleId.set(item.module_id, item);
    }
  }
  return Array.from(byModuleId.values());
}

const HINTS = [
  "painel",
  "news",
  "market",
  "grafico",
  "fred",
  "fixed-income",
  "simulador",
  "comparador",
  "help"
];

export const CommandBar = forwardRef<HTMLInputElement, CommandBarProps>(function CommandBar({ modules, onExecute }, ref) {
  const [value, setValue] = useState("");
  const [focused, setFocused] = useState(false);
  const [animated, setAnimated] = useState("");
  const [hintIndex, setHintIndex] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const [pauseTicks, setPauseTicks] = useState(0);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [remoteSuggestions, setRemoteSuggestions] = useState<CommandSuggestionItem[]>([]);

  useEffect(() => {
    const current = HINTS[hintIndex % HINTS.length];
    const step = () => {
      if (pauseTicks > 0) {
        setPauseTicks((p) => p - 1);
        return;
      }
      if (!deleting) {
        const next = current.slice(0, animated.length + 1);
        setAnimated(next);
        if (next.length >= current.length) {
          setPauseTicks(8);
          setDeleting(true);
        }
      } else {
        const next = current.slice(0, Math.max(0, animated.length - 1));
        setAnimated(next);
        if (next.length === 0) {
          setDeleting(false);
          setHintIndex((n) => n + 1);
          setPauseTicks(3);
        }
      }
    };
    const id = window.setInterval(step, 90);
    return () => window.clearInterval(id);
  }, [animated.length, deleting, hintIndex, pauseTicks]);

  const localSuggestions = useMemo(() => {
    const q = value.trim().toLowerCase();
    if (!q) {
      return modules.slice(0, 8).map((m) => ({
        key: `module:${m.id}`,
        value: m.id,
        label: m.id,
        description: m.description || m.title
      }));
    }
    const found = new Map<string, SuggestionOption>();
    for (const m of modules) {
      if (m.id.includes(q) || m.title.toLowerCase().includes(q)) {
        found.set(m.id, {
          key: `module:${m.id}`,
          value: m.id,
          label: m.id,
          description: m.description || m.title
        });
        continue;
      }
      for (const alias of m.aliases) {
        if (alias.toLowerCase().includes(q)) {
          found.set(m.id, {
            key: `module:${m.id}`,
            value: m.id,
            label: m.id,
            description: m.description || m.title
          });
          break;
        }
      }
    }
    return Array.from(found.values()).slice(0, 8);
  }, [modules, value]);

  useEffect(() => {
    if (!focused) return;
    const q = value.trim();
    if (!q) {
      setRemoteSuggestions([]);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      getCommandSuggestions(q, 8, { signal: controller.signal })
        .then((out) => setRemoteSuggestions(dedupeRemoteSuggestions(out.items ?? [])))
        .catch((err) => {
          if (String(err).toLowerCase().includes("abort")) return;
          setRemoteSuggestions([]);
        });
    }, 180);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [focused, value]);

  const suggestions = useMemo<SuggestionOption[]>(() => {
    const q = value.trim();
    if (!q) return localSuggestions;
    if (remoteSuggestions.length > 0) {
      return remoteSuggestions.slice(0, 8).map((item) => ({
        key: `${item.kind}:${item.value}:${item.module_id}`,
        value: item.value,
        label: item.label,
        description: item.description ?? undefined
      }));
    }
    return localSuggestions;
  }, [localSuggestions, remoteSuggestions, value]);

  useEffect(() => {
    setActiveIndex(-1);
  }, [value, suggestions.length]);

  async function submit(raw: string) {
    const cmd = raw.trim();
    if (!cmd) return;
    setValue("");
    setActiveIndex(-1);
    setShowSuggestions(false);
    await onExecute(cmd);
  }

  return (
    <div className="command-wrap">
      <input
        className="command-input"
        value={value}
        onChange={(e) => {
          setValue(e.target.value);
          setShowSuggestions(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            if (suggestions.length === 0) return;
            e.preventDefault();
            setFocused(true);
            setShowSuggestions(true);
            setActiveIndex((prev) => (prev + 1 >= suggestions.length ? 0 : prev + 1));
            return;
          }
          if (e.key === "ArrowUp") {
            if (suggestions.length === 0) return;
            e.preventDefault();
            setFocused(true);
            setShowSuggestions(true);
            setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
            return;
          }
          if (e.key === "Escape") {
            setFocused(false);
            setActiveIndex(-1);
            setShowSuggestions(false);
            return;
          }
          if (e.key === "Enter") {
            e.preventDefault();
            if (activeIndex >= 0 && activeIndex < suggestions.length) {
              submit(suggestions[activeIndex].value);
              return;
            }
            submit(value);
          }
        }}
        onFocus={() => {
          setFocused(true);
          if (value.trim()) {
            setShowSuggestions(true);
          }
        }}
        onBlur={() =>
          window.setTimeout(() => {
            setFocused(false);
            setShowSuggestions(false);
          }, 120)
        }
        placeholder={value ? "" : animated || "simulador"}
        aria-label="Comando"
        ref={ref}
      />
      {focused && showSuggestions && suggestions.length > 0 && (
        <div className="command-suggestions">
          {suggestions.map((item, idx) => (
            <button
              key={item.key}
              className={`command-suggestion-item${activeIndex === idx ? " active" : ""}`}
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setActiveIndex(idx)}
              onClick={() => submit(item.value)}
            >
              <span>{item.label}</span>
              {item.description && <small className="muted-text">{item.description}</small>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
});

CommandBar.displayName = "CommandBar";

