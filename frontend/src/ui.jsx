/**
 * Study design system — monochrome.
 *
 * Everything here is greyscale on purpose. That constraint is what makes the
 * system coherent, but it removes hue as a carrier of meaning, so state has to
 * be expressed through FORM instead:
 *
 *   positive / selected   solid fill, inverted text      (maximum contrast)
 *   negative / wrong      outline + dashed border + strike
 *   neutral               plain outline
 *   muted                 reduced opacity, no border
 *
 * Before this, `success`, `danger` and `gold` were all literally #FFFFFF, so a
 * right answer and a wrong answer rendered identically. `Option` below is the
 * fix, and the reason the state vocabulary is centralised rather than inlined.
 *
 * Components take an optional `theme` prop and otherwise read ThemeContext, so
 * they drop into the existing `theme`-passing call sites unchanged.
 */
import { createContext, useContext } from "react";

// ── Tokens ───────────────────────────────────────────────────────────────────
// Surfaces step in even luminance increments so stacked panels stay legible;
// pure #000/#fff is reserved for the accent, which is what gives the UI its
// only "loud" value.
export const THEME = {
  dark: {
    name: "dark",
    bg: "#08080A", surface: "#0E0E11", elevated: "#16161A", overlay: "#1E1E24",
    sunken: "#050506",
    line: "rgba(255,255,255,.07)", lineStrong: "rgba(255,255,255,.14)",
    lineLoud: "rgba(255,255,255,.28)",
    text: "#FAFAFA", muted: "#9A9AA4", faint: "#61616B", ghost: "#3A3A42",
    accent: "#FFFFFF", onAccent: "#08080A",
    wash: "rgba(255,255,255,.06)", washStrong: "rgba(255,255,255,.11)",
    ring: "rgba(255,255,255,.22)",
    shadow: "0 1px 2px rgba(0,0,0,.6), 0 12px 32px rgba(0,0,0,.55)",
    shadowLg: "0 2px 4px rgba(0,0,0,.6), 0 32px 80px rgba(0,0,0,.7)",
    scrim: "rgba(4,4,6,.72)",
  },
  light: {
    name: "light",
    bg: "#FFFFFF", surface: "#FAFAFA", elevated: "#F3F3F4", overlay: "#EAEAEC",
    sunken: "#F0F0F1",
    line: "rgba(0,0,0,.09)", lineStrong: "rgba(0,0,0,.16)",
    lineLoud: "rgba(0,0,0,.32)",
    text: "#0B0B0D", muted: "#5C5C66", faint: "#8E8E98", ghost: "#C4C4CC",
    accent: "#0B0B0D", onAccent: "#FFFFFF",
    wash: "rgba(0,0,0,.045)", washStrong: "rgba(0,0,0,.08)",
    ring: "rgba(0,0,0,.18)",
    shadow: "0 1px 2px rgba(0,0,0,.05), 0 12px 32px rgba(0,0,0,.07)",
    shadowLg: "0 2px 4px rgba(0,0,0,.06), 0 32px 80px rgba(0,0,0,.12)",
    scrim: "rgba(255,255,255,.7)",
  },
};

export const SPACE = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, "2xl": 24,
                       "3xl": 32, "4xl": 40, "5xl": 56, "6xl": 72 };
export const RADIUS = { sm: 8, md: 12, lg: 16, xl: 20, pill: 999 };
export const EASE = "cubic-bezier(.16,1,.3,1)";
export const DUR = { fast: "150ms", base: "250ms", slow: "400ms" };
export const FONT = {
  display: "'Outfit',system-ui,sans-serif",
  body: "'DM Sans',system-ui,sans-serif",
  mono: "'Fira Code',ui-monospace,monospace",
};
// One ramp, used everywhere. Ad-hoc font sizes are what made the old screens
// feel unrelated to each other.
export const TYPE = {
  micro: { fontSize: 10, letterSpacing: ".1em", textTransform: "uppercase",
           fontFamily: FONT.mono },
  meta: { fontSize: 11, fontFamily: FONT.mono, letterSpacing: ".02em" },
  caption: { fontSize: 12, lineHeight: 1.5 },
  body: { fontSize: 13.5, lineHeight: 1.7 },
  bodyLg: { fontSize: 15, lineHeight: 1.75 },
  title: { fontSize: 18, fontFamily: FONT.display, fontWeight: 600,
           letterSpacing: "-.01em" },
  h3: { fontSize: 22, fontFamily: FONT.display, fontWeight: 600,
        letterSpacing: "-.015em" },
  h2: { fontSize: 28, fontFamily: FONT.display, fontWeight: 600,
        letterSpacing: "-.02em" },
  h1: { fontSize: "clamp(32px,4.4vw,52px)", fontFamily: FONT.display,
        fontWeight: 700, letterSpacing: "-.03em", lineHeight: 1.08 },
};

const ThemeContext = createContext("dark");
export const ThemeProvider = ThemeContext.Provider;
// The hook must run unconditionally: `override || useContext(...)` would
// short-circuit it away and change hook order between renders.
export const useT = (override) => {
  const fromContext = useContext(ThemeContext);
  return THEME[override || fromContext] || THEME.dark;
};

// ── Global stylesheet ────────────────────────────────────────────────────────
export const injectCSS = (themeName) => {
  const t = THEME[themeName] || THEME.dark;
  const el = document.getElementById("sai-css") ||
    (() => { const s = document.createElement("style"); s.id = "sai-css";
             document.head.appendChild(s); return s; })();
  el.textContent = `
    *,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
    html,body,#root{height:100%}
    body{font-family:${FONT.body};background:${t.bg};color:${t.text};
      overflow:hidden;-webkit-font-smoothing:antialiased;
      text-rendering:optimizeLegibility;font-size:13.5px;line-height:1.7}
    ::-webkit-scrollbar{width:10px;height:10px}
    ::-webkit-scrollbar-track{background:transparent}
    ::-webkit-scrollbar-thumb{background:${t.line};border-radius:99px;
      border:3px solid transparent;background-clip:content-box}
    ::-webkit-scrollbar-thumb:hover{background:${t.lineStrong};
      border:3px solid transparent;background-clip:content-box}
    ::selection{background:${t.accent};color:${t.onAccent}}
    input,textarea,button,select{font-family:inherit;font-size:inherit;color:inherit}

    /* Focus is a ring, never an outline jump. Keyboard users get it, mouse
       users do not -- :focus-visible rather than :focus. */
    :focus{outline:none}
    :focus-visible{outline:2px solid ${t.lineLoud};outline-offset:2px;
      border-radius:${RADIUS.sm}px}

    @media (prefers-reduced-motion:reduce){
      *,*::before,*::after{animation-duration:.01ms !important;
        transition-duration:.01ms !important}
    }

    @keyframes fadeUp{from{opacity:0;transform:translateY(12px)}
      to{opacity:1;transform:none}}
    @keyframes fadeIn{from{opacity:0}to{opacity:1}}
    @keyframes slideIn{from{transform:translateX(-16px);opacity:0}
      to{transform:none;opacity:1}}
    @keyframes spin{to{transform:rotate(360deg)}}
    @keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
    @keyframes shimmer{0%{background-position:-200% 0}100%{background-position:200% 0}}
    @keyframes scoreFloat{0%{opacity:0;transform:translateX(-50%) translateY(0) scale(.9)}
      25%{opacity:1;transform:translateX(-50%) translateY(-18px) scale(1)}
      75%{opacity:1;transform:translateX(-50%) translateY(-28px) scale(1)}
      100%{opacity:0;transform:translateX(-50%) translateY(-46px) scale(.95)}}
    .fu{animation:fadeUp .5s ${EASE} both}
    .fi{animation:fadeIn .28s ease both}
    .si{animation:slideIn .35s ${EASE} both}
    .d1{animation-delay:.04s}.d2{animation-delay:.08s}
    .d3{animation-delay:.12s}.d4{animation-delay:.16s}

    input[type=range]{-webkit-appearance:none;appearance:none;width:100%;
      height:4px;border-radius:2px;outline:none;cursor:pointer;background:transparent}
    input[type=range]::-webkit-slider-runnable-track{height:4px;border-radius:2px;
      background:transparent}
    input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;
      width:16px;height:16px;border-radius:50%;background:${t.accent};
      border:3px solid ${t.bg};margin-top:-6px;cursor:pointer;
      box-shadow:0 0 0 1px ${t.lineStrong};transition:transform ${DUR.fast} ${EASE},
      box-shadow ${DUR.fast} ${EASE}}
    input[type=range]:hover::-webkit-slider-thumb{transform:scale(1.12);
      box-shadow:0 0 0 1px ${t.lineStrong},0 0 0 6px ${t.wash}}
    input[type=range]::-moz-range-thumb{width:16px;height:16px;border-radius:50%;
      background:${t.accent};border:3px solid ${t.bg};cursor:pointer}
  `;
};

// ── Layout primitives ────────────────────────────────────────────────────────
export const Stack = ({ gap = SPACE.md, children, style, ...rest }) => (
  <div style={{ display: "flex", flexDirection: "column", gap, ...style }} {...rest}>
    {children}
  </div>
);

export const Row = ({ gap = SPACE.sm, align = "center", justify, children,
                     style, ...rest }) => (
  <div style={{ display: "flex", alignItems: align, justifyContent: justify,
                gap, ...style }} {...rest}>{children}</div>
);

export const Divider = ({ theme, style }) => {
  const t = useT(theme);
  return <div style={{ height: 1, background: t.line, ...style }} />;
};

export const SectionLabel = ({ theme, children, style }) => {
  const t = useT(theme);
  return <div style={{ ...TYPE.micro, color: t.faint, ...style }}>{children}</div>;
};

// ── Surfaces ─────────────────────────────────────────────────────────────────
export const Card = ({ theme, interactive, selected, padding = SPACE.xl,
                      children, style, ...rest }) => {
  const t = useT(theme);
  return (
    <div
      {...rest}
      style={{
        background: selected ? t.wash : t.surface,
        border: `1px solid ${selected ? t.lineLoud : t.line}`,
        borderRadius: RADIUS.lg, padding,
        transition: `background ${DUR.base} ${EASE}, border-color ${DUR.base} ${EASE},
                     transform ${DUR.base} ${EASE}`,
        cursor: interactive ? "pointer" : undefined,
        ...style,
      }}
      onMouseEnter={(e) => {
        if (interactive && !selected) {
          e.currentTarget.style.background = t.elevated;
          e.currentTarget.style.borderColor = t.lineStrong;
        }
        rest.onMouseEnter?.(e);
      }}
      onMouseLeave={(e) => {
        if (interactive && !selected) {
          e.currentTarget.style.background = t.surface;
          e.currentTarget.style.borderColor = t.line;
        }
        rest.onMouseLeave?.(e);
      }}
    >
      {children}
    </div>
  );
};

export const Panel = ({ theme, title, actions, children, bodyStyle, style }) => {
  const t = useT(theme);
  return (
    <div style={{ background: t.surface, border: `1px solid ${t.line}`,
                  borderRadius: RADIUS.lg, overflow: "hidden", ...style }}>
      {(title || actions) && (
        <Row justify="space-between"
             style={{ padding: `${SPACE.md}px ${SPACE.lg}px`,
                      borderBottom: `1px solid ${t.line}`, background: t.sunken }}>
          <span style={{ ...TYPE.title, fontSize: 14 }}>{title}</span>
          {actions}
        </Row>
      )}
      <div style={{ padding: SPACE.lg, ...bodyStyle }}>{children}</div>
    </div>
  );
};

// ── Buttons ──────────────────────────────────────────────────────────────────
const BTN_SIZES = {
  sm: { padding: "6px 12px", fontSize: 12, gap: 6, height: 30 },
  md: { padding: "9px 16px", fontSize: 13, gap: 8, height: 38 },
  lg: { padding: "13px 22px", fontSize: 15, gap: 10, height: 48 },
};

export const Button = ({ theme, variant = "outline", size = "md", icon,
                        iconRight, full, disabled, children, style, ...rest }) => {
  const t = useT(theme);
  const s = BTN_SIZES[size] || BTN_SIZES.md;

  // Solid is the single loud element on a screen; everything else recedes.
  const skin = {
    solid: { background: t.accent, color: t.onAccent, border: `1px solid ${t.accent}` },
    outline: { background: "transparent", color: t.text, border: `1px solid ${t.lineStrong}` },
    ghost: { background: "transparent", color: t.muted, border: "1px solid transparent" },
    quiet: { background: t.wash, color: t.text, border: `1px solid transparent` },
  }[variant] || {};

  return (
    <button
      disabled={disabled}
      {...rest}
      style={{
        display: "inline-flex", alignItems: "center", justifyContent: "center",
        gap: s.gap, padding: s.padding, minHeight: s.height,
        fontSize: s.fontSize, fontWeight: 500, fontFamily: FONT.body,
        borderRadius: RADIUS.md, width: full ? "100%" : undefined,
        cursor: disabled ? "not-allowed" : "pointer",
        opacity: disabled ? 0.4 : 1,
        transition: `background ${DUR.fast} ${EASE}, border-color ${DUR.fast} ${EASE},
                     opacity ${DUR.fast} ${EASE}`,
        whiteSpace: "nowrap", ...skin, ...style,
      }}
      onMouseEnter={(e) => {
        if (disabled) return;
        // No lift, no glow: a 1px value shift reads as precise rather than toylike.
        if (variant === "solid") e.currentTarget.style.opacity = "0.88";
        else e.currentTarget.style.background = variant === "quiet"
          ? t.washStrong : t.wash;
        if (variant === "outline") e.currentTarget.style.borderColor = t.lineLoud;
        rest.onMouseEnter?.(e);
      }}
      onMouseLeave={(e) => {
        if (disabled) return;
        if (variant === "solid") e.currentTarget.style.opacity = "1";
        else e.currentTarget.style.background = skin.background;
        if (variant === "outline") e.currentTarget.style.borderColor = t.lineStrong;
        rest.onMouseLeave?.(e);
      }}
    >
      {icon}{children}{iconRight}
    </button>
  );
};

export const IconButton = ({ theme, label, children, size = 34, style, ...rest }) => {
  const t = useT(theme);
  return (
    <button
      aria-label={label} title={label} {...rest}
      style={{ width: size, height: size, display: "inline-flex",
               alignItems: "center", justifyContent: "center",
               borderRadius: RADIUS.md, background: "transparent",
               border: "1px solid transparent", color: t.muted, cursor: "pointer",
               transition: `background ${DUR.fast} ${EASE}, color ${DUR.fast} ${EASE}`,
               ...style }}
      onMouseEnter={(e) => { e.currentTarget.style.background = t.wash;
                             e.currentTarget.style.color = t.text;
                             rest.onMouseEnter?.(e); }}
      onMouseLeave={(e) => { e.currentTarget.style.background = "transparent";
                             e.currentTarget.style.color = t.muted;
                             rest.onMouseLeave?.(e); }}
    >{children}</button>
  );
};

// ── Indicators ───────────────────────────────────────────────────────────────
export const Badge = ({ theme, tone = "neutral", children, style }) => {
  const t = useT(theme);
  const skin = {
    neutral: { background: t.wash, color: t.muted, border: `1px solid ${t.line}` },
    solid: { background: t.accent, color: t.onAccent, border: `1px solid ${t.accent}` },
    outline: { background: "transparent", color: t.text,
               border: `1px solid ${t.lineStrong}` },
  }[tone];
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 5,
                   padding: "3px 9px", borderRadius: RADIUS.pill,
                   ...TYPE.meta, ...skin, ...style }}>{children}</span>
  );
};

export const Spinner = ({ theme, size = 16 }) => {
  const t = useT(theme);
  return <div style={{ width: size, height: size, borderRadius: "50%",
                       border: `2px solid ${t.line}`, borderTopColor: t.accent,
                       animation: "spin .7s linear infinite" }} />;
};

export const Progress = ({ theme, value = 0, height = 3, style }) => {
  const t = useT(theme);
  return (
    <div style={{ height, background: t.wash, borderRadius: RADIUS.pill,
                  overflow: "hidden", ...style }}>
      <div style={{ height: "100%", width: `${Math.min(100, Math.max(0, value))}%`,
                    background: t.accent, borderRadius: RADIUS.pill,
                    transition: `width ${DUR.slow} ${EASE}` }} />
    </div>
  );
};

export const Skeleton = ({ theme, height = 14, width = "100%", style }) => {
  const t = useT(theme);
  return <div style={{ height, width, borderRadius: RADIUS.sm,
                       background: `linear-gradient(90deg,${t.wash} 25%,${t.washStrong} 37%,${t.wash} 63%)`,
                       backgroundSize: "200% 100%",
                       animation: "shimmer 1.4s ease infinite", ...style }} />;
};

// ── Tabs ─────────────────────────────────────────────────────────────────────
export const Tabs = ({ theme, tabs, value, onChange, style }) => {
  const t = useT(theme);
  return (
    <div style={{ display: "flex", gap: 2, padding: 3, background: t.sunken,
                  border: `1px solid ${t.line}`, borderRadius: RADIUS.md,
                  overflowX: "auto", ...style }}>
      {tabs.map((tab) => {
        const active = tab.id === value;
        return (
          <button key={tab.id} onClick={() => onChange(tab.id)}
            style={{ display: "inline-flex", alignItems: "center", gap: 7,
                     padding: "7px 13px", borderRadius: RADIUS.sm, border: "none",
                     background: active ? t.accent : "transparent",
                     color: active ? t.onAccent : t.muted,
                     fontSize: 12.5, fontWeight: active ? 600 : 500,
                     cursor: "pointer", whiteSpace: "nowrap",
                     transition: `background ${DUR.fast} ${EASE}, color ${DUR.fast} ${EASE}` }}
            onMouseEnter={(e) => { if (!active) e.currentTarget.style.color = t.text; }}
            onMouseLeave={(e) => { if (!active) e.currentTarget.style.color = t.muted; }}>
            {tab.icon}{tab.label}
          </button>
        );
      })}
    </div>
  );
};

// ── Form ─────────────────────────────────────────────────────────────────────
export const Input = ({ theme, style, ...rest }) => {
  const t = useT(theme);
  return (
    <input {...rest}
      style={{ width: "100%", padding: "11px 14px", background: t.sunken,
               border: `1px solid ${t.line}`, borderRadius: RADIUS.md,
               color: t.text, fontSize: 13.5, outline: "none",
               transition: `border-color ${DUR.fast} ${EASE}`, ...style }}
      onFocus={(e) => { e.currentTarget.style.borderColor = t.lineLoud;
                        rest.onFocus?.(e); }}
      onBlur={(e) => { e.currentTarget.style.borderColor = t.line;
                       rest.onBlur?.(e); }} />
  );
};

export const Field = ({ theme, label, hint, children }) => {
  const t = useT(theme);
  return (
    <Stack gap={SPACE.sm}>
      {label && <SectionLabel theme={theme}>{label}</SectionLabel>}
      {children}
      {hint && <span style={{ ...TYPE.caption, color: t.faint }}>{hint}</span>}
    </Stack>
  );
};

// ── State-bearing option row ─────────────────────────────────────────────────
/**
 * The monochrome answer to "how is a right answer different from a wrong one".
 *
 *   correct  -> solid fill, inverted text
 *   wrong    -> dashed border, struck-through label, dimmed
 *   picked   -> loud border
 *   idle     -> quiet border, hover wash
 */
export const Option = ({ theme, state = "idle", label, prefix, suffix,
                        onClick, style }) => {
  const t = useT(theme);
  const skin = {
    correct: { background: t.accent, color: t.onAccent,
               border: `1px solid ${t.accent}`, textDecoration: "none" },
    wrong: { background: "transparent", color: t.faint,
             border: `1px dashed ${t.lineStrong}`, textDecoration: "line-through" },
    picked: { background: t.wash, color: t.text,
              border: `1px solid ${t.lineLoud}`, textDecoration: "none" },
    idle: { background: t.sunken, color: t.muted,
            border: `1px solid ${t.line}`, textDecoration: "none" },
  }[state] || {};
  const locked = state !== "idle";

  return (
    <div onClick={locked ? undefined : onClick}
      style={{ display: "flex", alignItems: "center", gap: SPACE.md,
               padding: "11px 14px", borderRadius: RADIUS.md, fontSize: 13,
               cursor: locked ? "default" : "pointer",
               transition: `background ${DUR.fast} ${EASE}, border-color ${DUR.fast} ${EASE}`,
               background: skin.background, color: skin.color,
               border: skin.border, ...style }}
      onMouseEnter={(e) => { if (!locked) e.currentTarget.style.background = t.wash; }}
      onMouseLeave={(e) => { if (!locked) e.currentTarget.style.background = t.sunken; }}>
      {prefix}
      <span style={{ flex: 1, textDecoration: skin.textDecoration }}>{label}</span>
      {suffix}
    </div>
  );
};

// ── Empty state ──────────────────────────────────────────────────────────────
export const EmptyState = ({ theme, icon, title, body, action }) => {
  const t = useT(theme);
  return (
    <Stack gap={SPACE.md} style={{ alignItems: "center", textAlign: "center",
                                   padding: `${SPACE["5xl"]}px ${SPACE.xl}px` }}>
      {icon && (
        <div style={{ width: 48, height: 48, borderRadius: RADIUS.lg,
                      background: t.wash, border: `1px solid ${t.line}`,
                      display: "flex", alignItems: "center",
                      justifyContent: "center", color: t.muted }}>{icon}</div>
      )}
      <span style={{ ...TYPE.title }}>{title}</span>
      {body && <span style={{ ...TYPE.body, color: t.muted, maxWidth: 380 }}>{body}</span>}
      {action}
    </Stack>
  );
};
