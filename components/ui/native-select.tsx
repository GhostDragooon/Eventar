import * as React from "react"
import { ChevronDownIcon } from "lucide-react"

import { cn } from "@/lib/utils"

// A12 (Ivan's pick A, 2026-12-06): one look for every native <select>, the Input look (h-11, rounded-lg,
// border-outline, transparent). The native arrow sits against the right edge with no way to pad it, so it is
// switched off and one chevron is drawn inside the right padding, where select.tsx draws its own.
// className goes on the wrapper: layout classes such as `mt-xs` move the whole control.
function NativeSelect({ className, children, ...props }: React.ComponentProps<"select">) {
  return (
    <div data-slot="native-select" className={cn("relative w-full", className)}>
      <select
        className="h-11 w-full min-w-0 appearance-none rounded-lg border border-outline bg-transparent py-1 pr-9 pl-2.5 text-base transition-colors outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring disabled:cursor-not-allowed disabled:border-disabled-line disabled:bg-disabled-fill disabled:text-disabled-ink user-invalid:border-destructive user-invalid:ring-3 user-invalid:ring-destructive/20 md:text-base dark:bg-input/30"
        {...props}
      >
        {children}
      </select>
      <ChevronDownIcon
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2 text-muted-foreground"
      />
    </div>
  )
}

export { NativeSelect }
