"use client";

import { FileText, Loader2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { api, type CVParse } from "@/lib/api";

export default function CVUpload({ onParsed, compact = false }: { onParsed: (p: CVParse) => void; compact?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  const handle = async (file: File | undefined) => {
    if (!file) return;
    setError("");
    setDone("");
    if (file.size > 5 * 1024 * 1024) {
      setError("File is larger than 5 MB.");
      return;
    }
    setBusy(true);
    try {
      const parsed = await api.uploadCV(file);
      setDone(
        `Read ${file.name}: found ${parsed.skills.length} skills${parsed.parsed_with === "llm" ? " (AI parsed)" : ""}. Check the fields below.`,
      );
      onParsed(parsed);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          handle(e.dataTransfer.files?.[0]);
        }}
        className={`flex w-full items-center gap-4 rounded-xl border-2 border-dashed text-left transition-colors ${
          compact ? "p-4" : "p-6"
        } ${drag ? "border-accent bg-emerald-50" : "border-stone-300 bg-white hover:border-stone-400"}`}
      >
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-lg bg-stone-100 text-stone-600">
          {busy ? <Loader2 className="animate-spin" size={20} /> : done ? <FileText size={20} /> : <Upload size={20} />}
        </span>
        <span>
          <span className="block text-sm font-medium">{busy ? "Reading your CV..." : "Upload your CV to fill the form"}</span>
          <span className="block text-xs text-stone-500">PDF, DOCX or TXT, up to 5 MB. Drop it here or click.</span>
        </span>
      </button>
      <input
        ref={input}
        type="file"
        accept=".pdf,.docx,.txt"
        className="hidden"
        onChange={(e) => {
          handle(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      {done && <p className="mt-2 text-sm text-emerald-700">{done}</p>}
    </div>
  );
}
