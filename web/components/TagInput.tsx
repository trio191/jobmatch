"use client";

import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

interface Props {
  value: string[];
  onChange: (v: string[]) => void;
  placeholder?: string;
  max?: number;
  suggest?: (q: string) => Promise<string[]>;
}

/** Chips input: type and press Enter or comma. Optional async suggestions. */
export default function TagInput({ value, onChange, placeholder, max = 60, suggest }: Props) {
  const [text, setText] = useState("");
  const [options, setOptions] = useState<string[]>([]);
  const [active, setActive] = useState(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!suggest || text.trim().length < 1) {
      setOptions([]);
      return;
    }
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      try {
        const res = await suggest(text.trim());
        const lower = value.map((v) => v.toLowerCase());
        setOptions(res.filter((r) => !lower.includes(r.toLowerCase())).slice(0, 6));
        setActive(0);
      } catch {
        setOptions([]);
      }
    }, 150);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [text, suggest, value]);

  const add = (raw: string) => {
    const parts = raw.split(",").map((p) => p.trim()).filter(Boolean);
    const lower = value.map((v) => v.toLowerCase());
    const next = [...value];
    for (const p of parts) {
      if (!lower.includes(p.toLowerCase()) && next.length < max) {
        next.push(p);
        lower.push(p.toLowerCase());
      }
    }
    onChange(next);
    setText("");
    setOptions([]);
  };

  return (
    <div className="relative">
      <div className="flex min-h-[42px] flex-wrap items-center gap-1.5 rounded-lg border border-stone-200 bg-white px-2 py-1.5 focus-within:border-stone-400 focus-within:ring-2 focus-within:ring-stone-200">
        {value.map((v) => (
          <span key={v} className="chip bg-stone-100 text-stone-700">
            {v}
            <button type="button" onClick={() => onChange(value.filter((x) => x !== v))} className="text-stone-400 hover:text-ink">
              <X size={12} />
            </button>
          </span>
        ))}
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              if (options.length && e.key === "Enter") add(options[active]);
              else if (text.trim()) add(text);
            } else if (e.key === "ArrowDown" && options.length) {
              e.preventDefault();
              setActive((a) => (a + 1) % options.length);
            } else if (e.key === "ArrowUp" && options.length) {
              e.preventDefault();
              setActive((a) => (a - 1 + options.length) % options.length);
            } else if (e.key === "Backspace" && !text && value.length) {
              onChange(value.slice(0, -1));
            } else if (e.key === "Escape") {
              setOptions([]);
            }
          }}
          onBlur={() => setTimeout(() => setOptions([]), 120)}
          placeholder={value.length ? "" : placeholder}
          className="min-w-[140px] flex-1 bg-transparent px-1 py-1 text-sm outline-none placeholder:text-stone-400"
        />
      </div>
      {options.length > 0 && (
        <ul className="absolute z-20 mt-1 w-full overflow-hidden rounded-lg border border-stone-200 bg-white py-1 shadow-lg">
          {options.map((o, i) => (
            <li key={o}>
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  add(o);
                }}
                className={`block w-full px-3 py-1.5 text-left text-sm ${i === active ? "bg-stone-100" : "hover:bg-stone-50"}`}
              >
                {o}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
