import type { PanelLinkGroup, PanelLinkedAssetContext, PanelWidgetType } from "./types";

export function widgetSupportsLinkGroup(type: PanelWidgetType): boolean {
  return type !== "news_tv";
}

export function canWidgetConsumeContext(type: PanelWidgetType, context: PanelLinkedAssetContext | null): boolean {
  if (!context) return false;
  if (type === "news_tv") return false;
  if (type === "fixed_income") return context.asset_type === "fixed_income";
  if (type === "chart") return true;
  if (type === "news_list") return true;
  if (type === "markets") return true;
  return false;
}

export function canWidgetPublishContext(type: PanelWidgetType): boolean {
  return type === "chart" || type === "markets" || type === "fixed_income";
}

export function isLinkGroupEnabled(group: PanelLinkGroup): group is Exclude<PanelLinkGroup, "off"> {
  return group !== "off";
}

export function sameLinkedAsset(a: PanelLinkedAssetContext | null | undefined, b: PanelLinkedAssetContext | null | undefined): boolean {
  if (!a && !b) return true;
  if (!a || !b) return false;
  return (
    a.asset_type === b.asset_type &&
    String(a.identifier || "").toUpperCase() === String(b.identifier || "").toUpperCase() &&
    String(a.bond_type || "") === String(b.bond_type || "")
  );
}

