import { useEffect, useRef, useState } from "react";

import { searchAssets } from "../api/services";
import type { AssetSuggestion } from "../types/contracts";
import { repairMojibakeText } from "../utils/textEncoding";

interface AssetLookupProps {
  kind?: "all" | "stocks" | "etfs" | "fundos";
  placeholder?: string;
  onSelect: (item: AssetSuggestion) => void;
}

export function AssetLookup({ kind = "all", placeholder, onSelect }: AssetLookupProps) {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<AssetSuggestion[]>([]);
  const [activeIndex, setActiveIndex] = useState(-1);
  const boxRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function handleOutside(ev: MouseEvent) {
      if (!boxRef.current) return;
      if (!boxRef.current.contains(ev.target as Node)) {
        setOpen(false);
        setActiveIndex(-1);
      }
    }
    window.addEventListener("mousedown", handleOutside);
    return () => window.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    setActiveIndex(-1);
  }, [query, items.length]);

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setItems([]);
      setActiveIndex(-1);
      return;
    }
    let active = true;
    const timer = window.setTimeout(async () => {
      try {
        setLoading(true);
        const out = await searchAssets(q, kind, 12);
        if (!active) return;
        setItems(
          out.map((item) => ({
            ...item,
            label: repairMojibakeText(item.label),
            name: repairMojibakeText(item.name),
          }))
        );
        setOpen(true);
      } catch {
        if (!active) return;
        setItems([]);
      } finally {
        if (active) setLoading(false);
      }
    }, 220);

    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [query, kind]);

  function selectItem(item: AssetSuggestion) {
    onSelect({
      ...item,
      label: repairMojibakeText(item.label),
      name: repairMojibakeText(item.name),
    });
    setQuery("");
    setItems([]);
    setOpen(false);
    setActiveIndex(-1);
  }

  return (
    <div className="asset-lookup" ref={boxRef}>
      <input
        className="text-input"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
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
            if (items.length === 0) return;
            e.preventDefault();
            const index = activeIndex >= 0 && activeIndex < items.length ? activeIndex : 0;
            selectItem(items[index]);
          }
        }}
        placeholder={placeholder ?? "Buscar ativo (nome, ticker, ISIN)"}
      />
      {open && (query.trim().length > 0 || loading) && (
        <div className="asset-lookup-menu">
          {loading && <div className="asset-lookup-item muted-text">Buscando...</div>}
          {!loading && items.length === 0 && <div className="asset-lookup-item muted-text">Sem sugestões.</div>}
          {!loading &&
            items.map((item, idx) => (
              <button
                key={`${item.identifier}-${item.label}`}
                className={`asset-lookup-item${activeIndex === idx ? " active" : ""}`}
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActiveIndex(idx)}
                onClick={() => selectItem(item)}
              >
                <span>{repairMojibakeText(item.label)}</span>
              </button>
            ))}
        </div>
      )}
    </div>
  );
}

