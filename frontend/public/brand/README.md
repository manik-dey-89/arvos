# ARVOS AI Assistant – MARK I Brand Assets

All SVG assets for the ARVOS AI Assistant branding system.

## Brand Colors

| Name          | Hex       | Usage                        |
|---------------|-----------|------------------------------|
| Electric Cyan | `#00E5E8` | Primary stroke, text, emblem |
| Neon Teal     | `#00C8D2` | Beam line, secondary accents |
| Deep Navy     | `#06111F` | App icon background          |
| Obsidian      | `#03070D` | Deepest background           |
| Ice White     | `#EAFBFF` | Light theme accents          |
| Electric Blue | `#16A8FF` | Gradient accents             |

---

## Assets

### `logo-emblem.svg`
- **Dimensions/viewBox:** `0 0 100 100`
- **Purpose:** Standalone emblem — hex frame + A monogram + beam + node. Used as app icon in compact spaces.
- **Colors:** Stroke `#00E5E8`, beam `#00C8D2`, node fill `#00E5E8`, background transparent.

### `logo-horizontal.svg`
- **Dimensions/viewBox:** `0 0 260 100`
- **Purpose:** Primary horizontal lockup — emblem on left, text stack (ARVOS / AI ASSISTANT / MARK I) on right.
- **Colors:** All elements `#00E5E8` / `#00C8D2`, background transparent.

### `logo-vertical.svg`
- **Dimensions/viewBox:** `0 0 160 150`
- **Purpose:** Vertical lockup — emblem centered above text stack. Used in modals and portrait layouts.
- **Colors:** All elements `#00E5E8` / `#00C8D2`, background transparent.

### `logo-monochrome-white.svg`
- **Dimensions/viewBox:** `0 0 260 100`
- **Purpose:** Monochrome white variant of the horizontal logo for use on dark backgrounds.
- **Colors:** All strokes, fills, and text `#FFFFFF`, background transparent.

### `logo-monochrome-black.svg`
- **Dimensions/viewBox:** `0 0 260 100`
- **Purpose:** Monochrome black variant of the horizontal logo for use on light backgrounds.
- **Colors:** All strokes, fills, and text `#000000`, background transparent.

### `logo-cyan-neon.svg`
- **Dimensions/viewBox:** `0 0 260 100`
- **Purpose:** Cyan neon variant with SVG feGaussianBlur glow filter applied to emblem and text.
- **Colors:** `#00E5E8`, `#00C8D2`, background transparent.

### `favicon.svg`
- **Dimensions/viewBox:** `0 0 32 32`
- **Purpose:** Browser tab favicon. Emblem scaled to 32×32 via `scale(0.32)`.
- **Colors:** Stroke `#00E5E8`, beam `#00C8D2`, background transparent.

### `icon-1024.svg`
- **Dimensions/viewBox:** `0 0 1024 1024`
- **Purpose:** High-resolution application icon (app stores, desktop). Deep navy background with emblem centered and scaled up 10×.
- **Colors:** Background `#06111F`, stroke `#00E5E8`, beam `#00C8D2`, node `#00E5E8`.

---

## Usage in React

Use the `ArvosLogo` component (`src/components/ArvosLogo.tsx`) for all in-app logo rendering. It inlines all SVG paths and supports variants: `horizontal`, `vertical`, `emblem`, `monochrome-white`, `monochrome-black`, `cyan-neon`.

```tsx
import { ArvosLogo } from '@/components/ArvosLogo'

<ArvosLogo variant="horizontal" size={40} />
<ArvosLogo variant="emblem" size={48} showGlow />
<ArvosLogo variant="vertical" size={80} showGlow />
```
