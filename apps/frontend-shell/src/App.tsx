import { useEffect, useMemo, useRef, useState } from "react";

import { executeCommand } from "./api/services/commands";
import { getModules } from "./api/services/modules";
import { CommandBar } from "./components/CommandBar";
import { ConfigPanel } from "./components/ConfigPanel";
import { renderModuleById } from "./modules/registry";
import { useAppStore } from "./store/appStore";

export default function App() {
  const theme = useAppStore((s) => s.theme);
  const activeModule = useAppStore((s) => s.activeModule);
  const setActiveModule = useAppStore((s) => s.setActiveModule);
  const modules = useAppStore((s) => s.modules);
  const setModules = useAppStore((s) => s.setModules);

  const [feedback, setFeedback] = useState("");
  const commandRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    getModules()
      .then((rows) => setModules(rows))
      .catch((err) => setFeedback(`Falha ao carregar modulos: ${String(err)}`));
  }, [setModules]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    commandRef.current?.focus();
  }, [activeModule]);

  const activeTitle = useMemo(() => {
    const found = modules.find((m) => m.id === activeModule);
    return found?.title ?? activeModule;
  }, [activeModule, modules]);

  async function onExecute(cmd: string) {
    try {
      const out = await executeCommand(cmd);
      if (out.ok && out.parse.module_id) {
        setActiveModule(out.parse.module_id);
        setFeedback("");
        return;
      }
      if (!out.ok) {
        setFeedback(out.message);
      } else {
        setFeedback("");
      }
    } catch (err) {
      setFeedback(`Erro ao executar comando: ${String(err)}`);
    }
  }

  return (
    <div className={`app-shell ${theme}`}>
      <header className="topbar">
        <div className="topbar-left">
          <CommandBar ref={commandRef} modules={modules} onExecute={onExecute} />
        </div>
        <div className="topbar-right">
          <ConfigPanel />
        </div>
      </header>

      <main className="workspace">
        <div className="status-line">
          <div className="status-line-primary">
            <span>Modulo ativo: {activeTitle}</span>
            {feedback && <span>{feedback}</span>}
          </div>
          <a
            className="status-attribution"
            href="https://www.tradingview.com/"
            target="_blank"
            rel="noreferrer"
          >
            TradingView Lightweight Charts™ · Copyright © 2024 TradingView, Inc. · Plotly
          </a>
        </div>
        {renderModuleById(activeModule)}
      </main>
    </div>
  );
}
