import { useEffect, useRef, useState } from "react";

import { suggestFixedIncomeIssuers } from "../api/services";
import type { FixedIncomeBondType, FixedIncomeIssuerSuggestion } from "../types/contracts";

interface IssuerAutocompleteProps {
  value: string;
  bondType: FixedIncomeBondType;
  placeholder?: string;
  onValueChange: (value: string) => void;
  onCommit: (issuerName: string, exact: boolean) => void;
}

export function IssuerAutocomplete({
  value,
  bondType,
  placeholder,
  onValueChange,
  onCommit
}: IssuerAutocompleteProps) {
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<FixedIncomeIssuerSuggestion[]>([]);
  const [activeIndex, setActiveIndex] = useState(-1);
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function handleOutside(ev: MouseEvent) {
      if (!wrapRef.current) return;
      if (!wrapRef.current.contains(ev.target as Node)) {
        setOpen(false);
        setActiveIndex(-1);
      }
    }
    window.addEventListener("mousedown", handleOutside);
    return () => window.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    setActiveIndex(-1);
  }, [value, items.length]);

  useEffect(() => {
    const query = value.trim();
    if (query.length < 2) {
      setItems([]);
      setLoading(false);
      return;
    }

    let mounted = true;
    const timer = window.setTimeout(async () => {
      try {
        setLoading(true);
        const out = await suggestFixedIncomeIssuers(query, { bond_type: bondType, limit: 10 });
        if (!mounted) return;
        setItems(out.items ?? []);
        setOpen(true);
      } catch {
        if (!mounted) return;
        setItems([]);
      } finally {
        if (mounted) setLoading(false);
      }
    }, 250);

    return () => {
      mounted = false;
      window.clearTimeout(timer);
    };
  }, [value, bondType]);

  function selectSuggestion(item: FixedIncomeIssuerSuggestion) {
    const label = item.issuer_name.trim();
    onValueChange(label);
    onCommit(label, true);
    setOpen(false);
    setActiveIndex(-1);
  }

  return (
    <div className="issuer-lookup" ref={wrapRef}>
      <input
        className="text-input"
        value={value}
        onChange={(e) => {
          onValueChange(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            if (items.length === 0) return;
            e.preventDefault();
            setOpen(true);
            setActiveIndex((prev) => (prev + 1 >= items.length ? 0 : prev + 1));
            return;
          }
          if (e.key === "ArrowUp") {
            if (items.length === 0) return;
            e.preventDefault();
            setOpen(true);
            setActiveIndex((prev) => (prev <= 0 ? items.length - 1 : prev - 1));
            return;
          }
          if (e.key === "Escape") {
            setOpen(false);
            setActiveIndex(-1);
            return;
          }
          if (e.key === "Enter") {
            e.preventDefault();
            if (activeIndex >= 0 && activeIndex < items.length) {
              selectSuggestion(items[activeIndex]);
              return;
            }
            onCommit(value.trim(), false);
            setOpen(false);
          }
        }}
        placeholder={placeholder ?? "Filtrar por emissor"}
      />
      {open && (
        <div className="issuer-lookup-menu">
          {loading && <div className="issuer-lookup-item muted-text">Buscando emissores...</div>}
          {!loading && value.trim().length >= 2 && items.length === 0 && (
            <div className="issuer-lookup-item muted-text">Sem sugestoes.</div>
          )}
          {!loading &&
            items.map((item, idx) => (
              <button
                key={`${item.issuer_name}-${item.bond_type ?? ""}`}
                type="button"
                className={`issuer-lookup-item${activeIndex === idx ? " active" : ""}`}
                onMouseDown={(ev) => ev.preventDefault()}
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => selectSuggestion(item)}
              >
                <span>{item.issuer_name}</span>
                <small>
                  {(item.bond_type ?? bondType).toUpperCase()} | {item.sample_count}
                </small>
              </button>
            ))}
        </div>
      )}
    </div>
  );
}


