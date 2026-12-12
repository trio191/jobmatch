import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";

export function PageSpinner() {
  return (
    <div className="grid min-h-[50vh] place-items-center text-stone-400">
      <Loader2 className="animate-spin" size={24} />
    </div>
  );
}

export function EmptyState({ title, text, action }: { title: string; text: string; action?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center px-6 py-14 text-center">
      <h3 className="font-semibold">{title}</h3>
      <p className="mt-1 max-w-sm text-sm text-stone-600">{text}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{message}</div>;
}
