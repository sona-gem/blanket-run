# Thermal Dispatch

A quiet, compact dispatch interface: cold blue means uncovered need; rows warm
as need is covered. Content is centred and capped at 680px. Status always has a
visible word or icon; colour is never the only signal.

## Tokens

| Token                                      | Value                           | Use                                       |
| ------------------------------------------ | ------------------------------- | ----------------------------------------- |
| `--canvas`                                 | `#F4F6F8`                       | Page background                           |
| `--cold`                                   | `#E3ECF3`                       | Uncovered need and info surfaces          |
| `--warm`                                   | `#FFF1D6`                       | Covered need and change/warning surfaces  |
| `--ink`                                    | `#111827`                       | Main text and primary controls            |
| `--muted`                                  | `#4B5563`                       | Supporting text                           |
| `--urgent`                                 | `#B91C1C`                       | Urgent/taken status                       |
| `--reserved`                               | `#B45309`                       | Reserved/changed status                   |
| `--delivered`                              | `#15803D`                       | Delivered status                          |
| `--surface`                                | `#FFFFFF`                       | Cards, fields and status-chip backgrounds |
| `--line`                                   | `#CBD5E1`                       | Neutral separators                        |
| `--radius-control`                         | `4px`                           | Buttons and chips                         |
| `--content-width`                          | `680px`                         | Centred content maximum                   |
| `--dur-fast`, `--dur-base`, `--dur-warmth` | `150ms`, `250ms`, `400ms`       | Motion timing                             |
| `--ease-out`                               | `cubic-bezier(0.16, 1, 0.3, 1)` | Motion easing                             |

DM Sans is requested from Google Fonts with `display=swap`; the stack falls back
to Segoe UI, system UI and sans-serif. Tabular numerals keep quantities aligned.

## Classes

| Class                                                       | Use                                                         |
| ----------------------------------------------------------- | ----------------------------------------------------------- |
| `.container`                                                | Centred, responsive 680px content column                    |
| `.panel`                                                    | Surface card with a neutral border                          |
| `.topbar`, `.badge`                                         | Responsive app header and role/name chip                    |
| `.tabs`, `.tab`, `.tab.active`                              | Wrapping, keyboard-focusable navigation                     |
| `.muted`                                                    | Supporting text                                             |
| `.picker-form`                                              | Existing responsive role-picker form                        |
| `button`, `.btn-primary`, `.btn-secondary`, `.btn-danger`   | 48px primary, secondary and destructive actions             |
| `button:disabled`, `.btn-loading`                           | Disabled and loading action states                          |
| `.field`, `.field-label`, `.field-hint`, `.field-error`     | Labelled input with supporting/error copy                   |
| `.status-chip`, `.status-urgent`, `.status-taken`           | Labelled urgent/taken status                                |
| `.status-reserved`, `.status-changed`, `.status-delivered`  | Labelled reserved/changed/delivered status                  |
| `.banner-info`, `.banner-warning`, `.banner-error`          | Informational, warning and error message                    |
| `.change-banner`, `.change-icon`                            | Mid-route request-change notice and icon                    |
| `.empty-state`                                              | Helpful empty state; include a next action                  |
| `.skeleton`, `.skeleton-line`, `.skeleton-line-short`       | Loading placeholder                                         |
| `.thermal-row`                                              | Request row with a cold-to-warm coverage tint               |
| `.coverage-0` … `.coverage-100`                             | Coverage tint in one-point steps, without inline styles     |
| `.segment-bar`, `.segment-layer`                            | Full-width layered quantity bar                             |
| `.segment-needed`, `.segment-covered`, `.segment-delivered` | Still-needed, delivered-plus-reserved, and delivered layers |
| `.overflow-cap`                                             | Separate over-allocation cap                                |
| `.bar-legend`, `.bar-legend-item`, `.legend-swatch*`        | Visible labels/patterns so bar meaning is not colour-only   |
| `.stack`, `.stack-tight`, `.card-list`, `.entity-card`      | Responsive vertical page and card layouts                   |
| `.page-heading`, `.card-heading`, `.delivery-summary`       | Section headings and the delivery count                     |
| `.item-list`, `.stock-item`, `.stock-meter`                 | Stock quantities and compact stock bars                     |
| `.request-row`, `.request-card`, `.request-facts`           | Thermal request details and quantities                      |
| `.claim-list`, `.claim-item`                                | Recent and incoming claim rows                              |
| `.inline-form`, `.button-row`, `.inline-confirmation`       | Inline edits and in-page confirmation                       |
| `.alt-strip`                                                | Alternate pickup strip with dashed border                   |
| `.num-changed`                                              | Newly changed quantity                                      |
| `.btn-shake`                                                | Brief validation/error attention on an action               |
| `.check-reveal`                                             | Delivery confirmation reveal                                |

## Coverage and bars

Use the nearest integer `.coverage-*` class for the clamped percentage
`(needed - remaining) / needed * 100`, in the range 0–100. Coverage uses
classes rather than inline styles. The stylesheet provides a three-stop
cold/cold/warm fallback before the `color-mix()` rule.
For the segmented bar, paint still-needed at 100%, delivered plus reserved at
its cumulative fraction, then delivered at its cumulative fraction. The SVG
layers share one viewBox and are painted back to front; the overflow cap is
separate from the need scale.

## Motion

All animation and transitions are inside
`@media (prefers-reduced-motion: no-preference)`. Animated properties are limited
to transform, opacity and background-color. `.num-changed` defines `num-tick`
and `num-flash`; `.change-icon` pulses three times. Keep one `.motion-region` per
screen and avoid simultaneous attention effects.

With reduced motion, `.num-changed` uses a 4px left border and an “Updated” tag.
The `useDiffFlags` state timer removes the changed flag after three seconds, so
the tag disappears without a CSS animation. Loading states retain visible text.

## Copy glossary

- **Claim:** an action that reserves stock for a shelter.
- **Claimed:** stock is reserved for a volunteer run.
- **Delivered:** the volunteer completed the delivery.
- **Still needed:** the shelter's unmet quantity.
- **Over-allocated:** claimed quantity exceeds the shelter's remaining need.

Use sentence case and active verbs. Errors say what happened and what to do next.

## Contrast

Ratios use WCAG relative luminance, rounded to two decimals. Status text uses a
white chip surface; warning/change text uses ink on warm. No listed text pair is
below 4.5:1.

| Text / foreground   | Background                               |   Ratio |
| ------------------- | ---------------------------------------- | ------: |
| Ink `#111827`       | Canvas `#F4F6F8`                         | 16.37:1 |
| Ink `#111827`       | Cold `#E3ECF3`                           | 14.83:1 |
| Ink `#111827`       | Warm `#FFF1D6`                           | 15.89:1 |
| Ink `#111827`       | Surface `#FFFFFF`                        | 17.74:1 |
| Muted `#4B5563`     | Canvas `#F4F6F8`                         |  6.98:1 |
| Muted `#4B5563`     | Cold `#E3ECF3`                           |  6.32:1 |
| Muted `#4B5563`     | Warm `#FFF1D6`                           |  6.77:1 |
| Muted `#4B5563`     | Surface `#FFFFFF`                        |  7.56:1 |
| Urgent `#B91C1C`    | Surface `#FFFFFF`                        |  6.47:1 |
| Reserved `#B45309`  | Surface `#FFFFFF`                        |  5.02:1 |
| Reserved `#B45309`  | Surface `#FFFFFF` (icon and changed tag) |  5.02:1 |
| Delivered `#15803D` | Surface `#FFFFFF`                        |  5.02:1 |
| White `#FFFFFF`     | Ink `#111827`                            | 17.74:1 |
| White `#FFFFFF`     | Urgent `#B91C1C`                         |  6.47:1 |

## Winter landscape branch

The landing screen places the role form beside an original 3D rail loop with
a blue night sky, six-armed snowflakes, mountains, and teal aurora. The
attached design reference informed the palette, frost, and branched snowflake
shape. Three.js builds the terrain, tracks, train, and atmospheric effects
from geometry and shaders. The static SVG fallback is project artwork. No
stock or dashboard reference images are bundled.

The renderer loads after the form, uses a single snow particle draw call, caps
pixel ratio at 1.35 on desktop and 1 on compact devices, and reduces particle
and scenery counts on compact devices. The pause control stops the scene,
and reduced-motion users get a still composition. Rendering pauses when
the scene is offscreen or the tab is hidden. Mouse movement only affects the
camera on a fine-pointer device. The app uses the previous 680px dashboard
column and retains labeled coverage and pickup statuses.

From `frontend/`, install with `npm ci` and run `npm run dev`. Supply
`VITE_API_URL` for the API you want the operational screens to use. A
browser without WebGL 2 shows the static landscape and can still use the form
and the rest of the app.

## Dispatch scenery

Overview, Volunteer, Shelter, Coordinator, and Map share the blue forest backdrop.
The foreground includes branched snowflakes and occasional snow releases from two
pine branches. Pause snow freezes both effects. Reduced motion shows a still
landscape, and small screens use fewer falling flakes. The backdrop is decorative
and leaves the data panels opaque and interactive.

The forest is original artwork generated with the built-in ImageGen tool and
optimized as `frontend/src/winter/dispatch-forest.webp`.

> Use case: stylized-concept. Asset: an original landscape backdrop for a winter donation dashboard, wide 16:9 horizontal, full bleed. A moonlit winter valley, the same deep indigo blue, iced cyan and soft blue-gray palette as the attached snowy design reference. Naturalistic mature spruce and fir trees with heavy white snow resting on individual realistic tiered needle branches, several prominent foreground trees along the extreme left and right edges, extending from roughly a quarter of the way down the frame to the bottom. Place a tall defined tree at x=16% and one at x=84% suitable for animated snow falling off their branches. Low, softly sculpted snow hills roll through the bottom half, fine mist makes distant snowy slopes visible. Quiet largely open center, navy sky in the upper third. Soft photographic textures and credible silhouettes, suggestive of a carefully lit winter editorial photograph, with a subtle blue-hour grade. No train, snowfall, text, humans, signage, logos, interface, panels, or watermark. Keep the loaded branches and snow drifts crisp at the outer edges.
