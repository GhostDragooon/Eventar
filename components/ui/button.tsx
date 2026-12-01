import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

// Shape rule (2026-08-08, "one language everywhere"): ACTIONS are full-pill,
// content surfaces stay soft-rect (20px cards, shadow-sm). That is the
// documented radius system the whole product follows, so a button next to a
// card is intentional contrast rather than drift. Changed from `rounded-lg`,
// which made every button read as the pre-landing design.
const buttonVariants = cva(
  "group/button text-trim inline-flex shrink-0 items-center justify-center rounded-full border border-transparent bg-clip-padding text-base font-semibold whitespace-nowrap transition-[scale,background-color,color,border-color,box-shadow] duration-150 ease-out outline-none select-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 active:not-aria-[haspopup]:scale-[.97] disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default: "bg-primary text-on-primary [a]:hover:bg-primary/90 hover:bg-primary/90",
        outline:
          "border-border bg-background hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground dark:border-input dark:bg-input/30 dark:hover:bg-input/50",
        // The selected chip / tag look. Blue tint pair (Ivan, 2026-11-26): the old grey pair read at 2.37:1.
        secondary:
          "border-primary bg-primary-container text-on-primary-container hover:bg-primary-container/80",
        ghost:
          "hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground dark:hover:bg-muted/50",
        destructive:
          "bg-destructive/10 text-destructive hover:bg-destructive/20 focus-visible:border-destructive/40 focus-visible:ring-destructive/20 dark:bg-destructive/20 dark:hover:bg-destructive/30 dark:focus-visible:ring-destructive/40",
        link: "text-primary-ink underline-offset-4 hover:underline",
      },
      // One height for every button (Ivan, 2026-11-25): 44px. Sizes differ in padding and text only; `door` is the
      // 56px pair at the check-in desk. Do not set a height at a call site (pnpm check:ui-sizes).
      size: {
        default:
          "h-11 gap-1.5 px-4",
        xs: "h-11 gap-1 px-2 text-xs has-data-[icon=inline-end]:pr-1.5 has-data-[icon=inline-start]:pl-1.5 [&_svg:not([class*='size-'])]:size-3",
        sm: "h-11 gap-1 px-4 text-body-sm [&_svg:not([class*='size-'])]:size-3.5",
        lg: "h-11 gap-1.5 px-4",
        door: "h-14 gap-sm px-4",
        icon: "size-11",
        "icon-xs": "size-11 [&_svg:not([class*='size-'])]:size-3",
        "icon-sm": "size-11",
        "icon-lg": "size-11",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
