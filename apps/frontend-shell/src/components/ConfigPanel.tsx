import { useState } from "react";

import { useAppStore } from "../store/appStore";
import type { ThemeMode } from "../types/contracts";

export function ConfigPanel() {
  const [open, setOpen] = useState(false);
  const theme = useAppStore((s) => s.theme);
  const setTheme = useAppStore((s) => s.setTheme);

  function onThemeChange(mode: ThemeMode) {
    setTheme(mode);
  }

  return (
    <div className="config-wrap">
      <button className="config-btn" onClick={() => setOpen((v) => !v)}>
        Config
      </button>
      {open && (
        <div className="config-popover">
          <div className="config-title">Tema</div>
          <label className="config-option">
            <input
              type="radio"
              name="theme"
              checked={theme === "dark"}
              onChange={() => onThemeChange("dark")}
            />
            Escuro
          </label>
          <label className="config-option">
            <input
              type="radio"
              name="theme"
              checked={theme === "light"}
              onChange={() => onThemeChange("light")}
            />
            Claro
          </label>
          <label className="config-option">
            <input
              type="radio"
              name="theme"
              checked={theme === "terminal"}
              onChange={() => onThemeChange("terminal")}
            />
            Dark (Bloomberg)
          </label>
        </div>
      )}
    </div>
  );
}

