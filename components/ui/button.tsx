import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"
import { Icon } from "@/components/ui/Icon"

// `disabled:text-disabled-ink!` is important on purpose: 14 call sites force their label colour with `text-on-primary!` (tailwind-merge evicts it
// next to `text-label-md`, see app/error.tsx), and an important label must not survive into the disabled state.
// Shape rule (2026-08-08, "one language everywhere"): ACTIONS are full-pill,
// content surfaces stay soft-rect (20px cards, shadow-sm). That is the
// documented radius system the whole product follows, so a button next to a
// card is intentional contrast rather than drift. Changed from `rounded-lg`,
// which made every button read as the pre-landing design.
const buttonVariants = cva(
  "group/button text-trim inline-flex shrink-0 items-center justify-center rounded-full border border-transparent bg-clip-padding text-base font-semibold whitespace-nowrap transition-[scale,background-color,color,border-color,box-shadow] duration-150 ease-out outline-none select-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-solid focus-visible:outline-ring active:not-aria-[haspopup]:not-aria-disabled:scale-[.97] disabled:pointer-events-none disabled:text-disabled-ink! aria-disabled:cursor-not-allowed aria-disabled:text-disabled-ink! aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-[1.125rem]",
  {
    variants: {
      variant: {
        default: "bg-primary text-on-primary not-aria-disabled:hover:bg-[color-mix(in_oklab,var(--primary),var(--state-pole)_8%)] not-aria-disabled:active:bg-[color-mix(in_oklab,var(--primary),var(--state-pole)_16%)] disabled:bg-disabled-fill aria-disabled:bg-disabled-fill",
        outline:
          "border-border bg-background disabled:border-disabled-line disabled:bg-transparent aria-disabled:border-disabled-line aria-disabled:bg-transparent not-aria-disabled:hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground dark:border-input dark:bg-input/30 dark:hover:bg-input/50 dark:disabled:bg-transparent dark:aria-disabled:bg-transparent",
        // The selected chip / tag look. Blue tint pair (Ivan, 2026-11-26): the old grey pair read at 2.37:1.
        secondary:
          "border-primary bg-primary-container text-on-primary-container not-aria-disabled:hover:bg-primary-container/80 disabled:border-transparent disabled:bg-disabled-fill aria-disabled:border-transparent aria-disabled:bg-disabled-fill",
        ghost:
          "not-aria-disabled:hover:bg-muted not-aria-disabled:hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground dark:not-aria-disabled:hover:bg-muted/50",
        destructive:
          "bg-destructive/10 text-destructive not-aria-disabled:hover:bg-destructive/20 disabled:bg-disabled-fill aria-disabled:bg-disabled-fill dark:bg-destructive/20 dark:not-aria-disabled:hover:bg-destructive/30",
        link: "text-primary-ink underline-offset-4 not-aria-disabled:hover:underline",
      },
      // One height for every button (Ivan, 2026-11-25): 44px. Sizes differ in padding and text only; `door` is the
      // 56px pair at the check-in desk. Do not set a height at a call site (pnpm check:ui-sizes).
      size: {
        default:
          "h-11 gap-2 px-5",
        xs: "h-11 gap-1 px-2 text-xs has-data-[icon=inline-end]:pr-1.5 has-data-[icon=inline-start]:pl-1.5 [&_svg:not([class*='size-'])]:size-3",
        sm: "h-11 gap-1 px-5 text-body-sm [&_svg:not([class*='size-'])]:size-3.5",
        lg: "h-11 gap-2 px-5",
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

// `pending` (A10, Ivan's pick A, 2026-12-06): the label stays, a spinner joins it, and the button reads as
// aria-busy + aria-disabled while it keeps keyboard focus (a natively disabled button drops focus).
function Button({
  className,
  variant = "default",
  size = "default",
  pending,
  disabled,
  children,
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants> & { pending?: boolean }) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn(buttonVariants({ variant, size, className }))}
      disabled={disabled || pending}
      focusableWhenDisabled={pending ? true : undefined}
      aria-busy={pending ? true : undefined}
      {...props}
    >
      {pending && (
        <Icon name="progress_activity" className="animate-spin leading-none text-[calc(1.125rem*var(--text-scale))] motion-reduce:animate-none" />
      )}
      {children}
    </ButtonPrimitive>
  )
}

export { Button, buttonVariants }
