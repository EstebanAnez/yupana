# Yupana brand kit

The mark is a Y built from counters, like the stones on a yupana (an Inca counting board). Five counters are the inputs; the larger gold counter below a wider gap is the checked answer. Size and spacing set the answer apart as well as color, so the mark still reads in one color.

## Colors

| Name | Hex | Use |
|---|---|---|
| Indigo | `#2A2470` | Mark, wordmark, icon tile |
| Night | `#17153A` | Dark backgrounds |
| Gold | `#F5B700` | The answer counter on dark backgrounds |
| Gold on light | `#E3A500` | The answer counter on light backgrounds |
| Cream | `#F6F3EA` | Counters and wordmark on dark, warm light background |

Gold is an accent only: one counter, never large areas. The app keeps its own status colors (red, orange, green, gray from docs/UI.md).

## Files

| File | Use |
|---|---|
| `yupana-lockup.svg` / `.png` | Mark and wordmark on light backgrounds (README header) |
| `yupana-lockup-reversed.svg` / `.png` | On dark backgrounds |
| `yupana-lockup-mono.svg` | One color, black |
| `yupana-lockup-animated.svg` | README header that builds once; respects reduced motion |
| `yupana-mark.svg`, `-reversed.svg`, `-mono.svg` | Mark alone (mono uses currentColor) |
| `yupana-icon.svg`, `yupana-icon-512/192/180/64.png` | App icon tile |
| `yupana-icon-small.svg`, `yupana-icon-48/32/16.png` | Small cut: same Y, bigger counters, for 48 px and below |
| `favicon.ico` | 16, 32 and 48 px |
| `yupana-social-preview.png` | GitHub social preview, 1280 x 640 |
| `yupana-intro.mp4` | 3 second intro for the demo video, 1920 x 1080 |

The wordmark is Space Grotesk Bold (SIL Open Font License), converted to outlines, tracking -3%.

## Rules

- Keep clear space around the lockup equal to the height of one counter pair.
- Don't recolor single counters, rotate the mark, or add effects.
- Below 48 px use the small cut files.
