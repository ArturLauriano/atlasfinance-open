import type { PanelSaveStatus } from "../types";

export function SaveStatusBadge(props: { status: PanelSaveStatus; error?: string }) {
  const { status, error } = props;
  let label = "Pronto";
  if (status === "dirty") label = "Alteracoes pendentes";
  if (status === "saving") label = "Salvando...";
  if (status === "saved") label = "Salvo";
  if (status === "error") label = "Erro ao salvar";
  if (status === "conflict") label = "Conflito de revisao";

  return (
    <div className={`launchpad-save-badge ${status}`}>
      <span>{label}</span>
      {error ? <small title={error}>{error}</small> : null}
    </div>
  );
}

