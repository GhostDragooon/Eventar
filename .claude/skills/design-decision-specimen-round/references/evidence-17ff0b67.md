## The twelve surfaces (recommendation first; full cost lines are on the page)
1. **Unsaved state on the Publish card (F1).** 1a card follows the form (heading "Save your changes first", button marked unavailable with its reason, link to Save changes).
...
12. **Selected chip contrast (M3).** Measured today: 2.37:1 light, 2.14:1 dark (reviewer's numbers reproduced) [X]. Root cause [R, confirmed by the numbers]: `--secondary-foreground` points at `on-secondary-container` while the Button's `secondary` variant fills with `--secondary`, a mismatched pair. 12a fix the pair in the token: 7.34 / 8.13, and it repairs all four users of `variant="secondary"`

assistant: Gates still running (tests step). Found that the chip-contrast fix already has a three-option round waiting for your pick; I will reuse it.