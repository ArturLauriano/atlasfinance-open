const MOJIBAKE_PATTERN = /[\u00C2\u00C3]/;

export function repairMojibakeText(value: string): string {
  const raw = String(value ?? "");
  if (!raw || !MOJIBAKE_PATTERN.test(raw)) {
    return raw;
  }
  try {
    const bytes = new Uint8Array(Array.from(raw, (char) => char.charCodeAt(0) & 0xff));
    const decoded = new TextDecoder("utf-8").decode(bytes);
    if (!decoded || decoded.includes("\uFFFD")) {
      return raw;
    }
    return decoded;
  } catch {
    return raw;
  }
}
