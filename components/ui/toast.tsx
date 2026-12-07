'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { Icon } from '@/components/ui/Icon';
import { cn } from '@/lib/utils';

// App-wide toast system — replaces silent action results (rule 12: outcomes
// are always surfaced). Success = green tick, error = red, neutral = context.
// Announced via aria-live="polite" without stealing focus.
// Motion (pattern 6): enters from translateY(100%) through CSS @starting-style, leaves with fade + translate
// for LEAVE_MS before removal. Reduced motion = fade only. A toast with an
// `action` link has no auto-timeout; it stays until dismissed. The timeout pauses while the pointer or keyboard
// focus is on the toast (A3, Ivan's pick A, 2026-12-07; WCAG 2.2.1).

export type Toast = {
  id: number;
  tone: 'success' | 'error' | 'neutral';
  message: string;
  action?: { label: string; href: string };
  leaving?: boolean;
};

type ToastContextValue = {
  toast: (tone: Toast['tone'], message: string, action?: Toast['action']) => void;
};

const ToastContext = createContext<ToastContextValue | null>(null);

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>');
  return ctx;
}

const TOAST_MS = 4500;
const LEAVE_MS = 200;

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);
  // Pending timers die with the provider: one firing after unmount sets state on a dead tree (and failed test runs).
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());
  const later = useCallback((fn: () => void, ms: number) => {
    const t = setTimeout(() => { timers.current.delete(t); fn(); }, ms);
    timers.current.add(t);
  }, []);
  useEffect(() => {
    const pending = timers.current;
    return () => pending.forEach(clearTimeout);
  }, []);

  const dismiss = useCallback((id: number) => {
    setToasts((t) => t.map((x) => (x.id === id ? { ...x, leaving: true } : x)));
    later(() => setToasts((t) => t.filter((x) => x.id !== id)), LEAVE_MS);
  }, [later]);

  const toast = useCallback((tone: Toast['tone'], message: string, action?: Toast['action']) => {
    const id = nextId.current++;
    setToasts((t) => [...t.slice(-3), { id, tone, message, action }]);
  }, []);

  const value = useMemo(() => ({ toast }), [toast]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-label="Notifications"
        data-toasts
        className="fixed bottom-md left-1/2 -translate-x-1/2 z-[60] flex flex-col gap-xs items-center pointer-events-none px-md w-full max-w-[30rem]"
      >
        {toasts.map((t) => (
          <ToastItem key={t.id} t={t} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

function ToastItem({ t, onDismiss }: { t: Toast; onDismiss: (id: number) => void }) {
  // Auto-dismiss lives here so it can pause: hover or focus inside stops the clock, leaving both restarts it
  // with what was left. The timer dies with the item, so an unmounted provider leaves none behind.
  const auto = !t.action && !t.leaving;
  const remaining = useRef(TOAST_MS);
  const startedAt = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const held = useRef({ pointer: false, focus: false });
  const stop = useCallback(() => {
    if (!timer.current) return;
    clearTimeout(timer.current);
    timer.current = null;
    remaining.current -= Date.now() - startedAt.current;
  }, []);
  const start = useCallback(() => {
    if (!auto || timer.current || held.current.pointer || held.current.focus) return;
    startedAt.current = Date.now();
    timer.current = setTimeout(() => {
      timer.current = null;
      onDismiss(t.id);
    }, Math.max(0, remaining.current));
  }, [auto, onDismiss, t.id]);
  useEffect(() => {
    start();
    return stop;
  }, [start, stop]);
  const hold = (key: 'pointer' | 'focus', on: boolean) => {
    held.current[key] = on;
    if (on) stop();
    else start();
  };

  return (
    <div
      role="status"
      onPointerEnter={() => hold('pointer', true)}
      onPointerLeave={() => hold('pointer', false)}
      onFocus={() => hold('focus', true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) hold('focus', false);
      }}
      className={`pointer-events-auto flex items-center gap-sm w-full rounded-control bg-[#0A0A0A] text-white shadow-lg px-md py-sm text-body-sm font-semibold transition-[opacity,translate] motion-reduce:translate-y-0 motion-reduce:starting:translate-y-0 ${
        t.leaving
          ? 'duration-200 ease-in opacity-0 translate-y-full'
          : 'duration-250 ease-[cubic-bezier(0.32,0.72,0,1)] opacity-100 translate-y-0 starting:opacity-0 starting:translate-y-full'
      }`}
    >
      <Icon name={t.tone === 'success' ? 'check_circle' : t.tone === 'error' ? 'error' : 'info'} className={cn('text-[calc(1.125rem*var(--text-scale))] shrink-0', t.tone === 'success' ? 'text-[#4ADE80]' : t.tone === 'error' ? 'text-[#F87171]' : 'text-white/60')} />
      <span className="flex-1 min-w-0">{t.message}</span>
      {t.action && (
        <Link href={t.action.href} onClick={() => onDismiss(t.id)} className="shrink-0 underline underline-offset-2 hover:text-white/80">
          {t.action.label}
        </Link>
      )}
      <button
        type="button"
        onClick={() => onDismiss(t.id)}
        aria-label="Dismiss notification"
        // 44 px target without a taller toast: the negative margins give back the row's vertical padding.
        className="-my-sm -mr-sm grid size-11 shrink-0 place-items-center rounded-control text-white/50 transition-colors hover:text-white"
      >
        <Icon name="close" className="text-[calc(1rem*var(--text-scale))]" />
      </button>
    </div>
  );
}
